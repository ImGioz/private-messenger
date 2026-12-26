#!/usr/bin/env bash
# Поднимает частный сервер. Использование: server/start.sh [IP-адрес этого компьютера]
set -euo pipefail
export KIT_SERVER_DIR; KIT_SERVER_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
kit=$(dirname "$KIT_SERVER_DIR"); src="$KIT_SERVER_DIR/gramsrv"; env="$src/deploy/docker/.env"
commit=cafaed764ccc1eb6e17cbd5f68b0aadd4b3d1be9
for c in git docker curl openssl python3; do command -v $c >/dev/null || { echo "Не найдено: $c"; exit 1; }; done
mkdir -p "$KIT_SERVER_DIR/official-gifts"
touch "$KIT_SERVER_DIR/brand.env"    # название сервера, см. name.py
chmod 644 "$KIT_SERVER_DIR/otp.py"  # контейнер читает файл от имени другого пользователя
docker info >/dev/null 2>&1 || { echo "Запустите Docker Desktop и повторите."; exit 1; }

if ! docker compose version >/dev/null 2>&1 || ! docker buildx version >/dev/null 2>&1; then
  # Плагины не подключены к Docker: подключаем их только для этого проекта, не меняя ~/.docker.
  DOCKER_HOST=${DOCKER_HOST:-$(docker context inspect --format '{{.Endpoints.docker.Host}}')}
  DOCKER_CONFIG="$KIT_SERVER_DIR/.docker"; export DOCKER_HOST DOCKER_CONFIG
  mkdir -p "$DOCKER_CONFIG/cli-plugins"
  for n in docker-compose docker-buildx; do
    plugin=$(command -v $n) || { echo "Установите $n: brew install $n"; exit 1; }
    ln -sf "$plugin" "$DOCKER_CONFIG/cli-plugins/$n"
  done
  docker compose version && docker buildx version || { echo "Обновите: brew upgrade docker-compose docker-buildx"; exit 1; }
fi

ip=${1:-}
if [[ -z "$ip" && -f "$env" ]]; then ip=$(sed -n 's/^TELESRV_ADVERTISE_IP=//p' "$env"); fi
if [[ -z "$ip" ]]; then ip=$(ipconfig getifaddr en0 2>/dev/null || ipconfig getifaddr en1 2>/dev/null || hostname -I 2>/dev/null | awk '{print $1}'); fi
[[ -n "$ip" ]] || { echo "Укажите IP: server/start.sh 192.168.1.20"; exit 1; }

if [[ ! -d "$src/.git" ]]; then
  git init -q "$src"; git -C "$src" remote add origin https://github.com/iamxvbaba/gramsrv.git
  git -C "$src" fetch -q --depth 1 origin "$commit"; git -C "$src" checkout -q FETCH_HEAD
fi
# Доработки сервера из папки patches накладываются заново на чистые исходники. Настройки и данные это не трогает.
git -C "$src" checkout -q -f "$commit" -- cmd internal
git -C "$src" clean -fdq -- cmd internal
for p in "$KIT_SERVER_DIR"/patches/*.patch; do
  git -C "$src" apply "$p" || { echo "Не применилась доработка: $p"; exit 1; }
done
tag="${commit:0:12}-$(cat "$KIT_SERVER_DIR"/patches/*.patch | git hash-object --stdin | cut -c1-8)"
if [[ ! -f "$env" ]]; then
  "$src/scripts/new-docker-env.sh" --advertise-ip "$ip" --public-base-url "http://$ip:2401" \
    --bridge-network --otp-webhook-url http://otp:2800/v1/otp/deliveries
  python3 - "$env" <<'P'
import pathlib, sys
p = pathlib.Path(sys.argv[1]); p.write_text(p.read_text().replace("TELESRV_DEFAULT_COUNTRY_CODE=CN", "TELESRV_DEFAULT_COUNTRY_CODE=UA"))
import re
# Docker не всегда может занять конкретный адрес Wi-Fi, поэтому страница ссылок слушает все интерфейсы.
p.write_text(re.sub(r"(?m)^TELESRV_LOCAL_BIND_IP=.*$", "TELESRV_LOCAL_BIND_IP=0.0.0.0", p.read_text()))
P
elif ! grep -qx "TELESRV_ADVERTISE_IP=$ip" "$env"; then
  old=$(sed -n 's/^TELESRV_ADVERTISE_IP=//p' "$env")
  echo "Адрес изменился: $old -> $ip. Данные сохраняются, но приложение нужно пересобрать."
  OLD=$old NEW=$ip python3 - "$env" <<'P'
import os, pathlib, sys
p = pathlib.Path(sys.argv[1]); p.write_text(p.read_text().replace(os.environ["OLD"], os.environ["NEW"]))
P
fi

# Готовые образы в реестре отстают от исходников и не понимают текущий клиент, поэтому собираем свои.
IMG_TAG=$tag python3 - "$env" <<'P'
import os, pathlib, re, sys
p = pathlib.Path(sys.argv[1]); s = p.read_text()
for k, v in (("TELESRV_IMAGE_PREFIX", "private-messenger"), ("TELESRV_IMAGE_TAG", os.environ["IMG_TAG"])):
    s = re.sub(rf"(?m)^{k}=.*$", f"{k}={v}", s)
p.write_text(s)
P

dc=(docker compose --progress plain --project-directory "$src/deploy/docker" --env-file "$env" -f "$src/deploy/docker/compose.yaml"
    -f "$src/deploy/docker/compose.bridge-network.yaml" -f "$KIT_SERVER_DIR/compose.otp.yaml")
"${dc[@]}" pull --ignore-buildable
for n in server admin; do
  docker image inspect "private-messenger/$n:$tag" >/dev/null 2>&1 && continue
  echo "Собираю $n из исходников (один раз для каждой версии, это несколько минут)..."
  "${dc[@]}" build "$n"
done
"${dc[@]}" up -d --no-build --wait --wait-timeout 900 || { "${dc[@]}" logs --tail 80; exit 1; }

info=$(curl -fsS --noproxy '*' "http://$ip:2398/owpengram/server-info")
INFO=$info IP=$ip python3 - "$kit/ios/server.json" <<'P'
import json, os, pathlib, sys
p = pathlib.Path(sys.argv[1]); old = json.loads(p.read_text()) if p.exists() else {}
p.write_text(json.dumps({"host": os.environ["IP"], "port": 2398, "app_name": old.get("app_name", "MyGram"),
    "rsa_public_key_pem": json.loads(os.environ["INFO"])["rsa_public_key_pem"]}, ensure_ascii=False, indent=2) + "\n")
P
cat <<T

Сервер работает: $ip:2398
Админ-панель:   http://127.0.0.1:2600  (логин admin, пароль: python3 server/owner.py password)
Коды входа:     docker logs -f gramsrv-main-otp-1
Bot API:        http://127.0.0.1:2402
Настройки приложения записаны в ios/server.json
T
