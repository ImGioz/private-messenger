#!/usr/bin/env bash
# Скачивает выбранные официальные подарки Telegram вместе с NFT-версиями и добавляет их на ваш сервер.
set -euo pipefail
dir=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd); src="$dir/gramsrv"; out="$dir/official-gifts"
commit=$(sed -n 's/^commit=//p' "$dir/start.sh"); image=golang:1.26.12-alpine; vol=private-messenger-giftfetch
[[ -d "$src/.git" ]] || { echo "Сначала запустите сервер."; exit 1; }
docker info >/dev/null 2>&1 || { echo "Docker не запущен. Сначала запустите сервер."; exit 1; }

git -C "$src" checkout -q -f "$commit" -- cmd/giftfetch
git -C "$src" clean -fdq -- cmd/giftfetch
git -C "$src" apply "$dir/tools/giftfetch.patch"
echo "Готовлю программу загрузки (в первый раз несколько минут)..."
docker run --rm -v "$src:/src:ro" -v "$vol:/data" -v private-messenger-gomod:/go/pkg/mod -v private-messenger-gocache:/root/.cache/go-build \
  -w /src -e CGO_ENABLED=0 "$image" go build -buildvcs=false -o /data/giftfetch ./cmd/giftfetch
[[ "${1:-}" != build ]] || exit 0

fetch() { docker run --rm "$@"; }
tool=(-v "$vol:/data" -v "$out:/out" -e SESSION=/data/tg.session "$image" /data/giftfetch)
logout() {
  echo "Выхожу из вашего аккаунта Telegram..."
  if fetch "${tool[@]}" -logout; then
    fetch -v "$vol:/data" "$image" sh -c 'rm -f /data/tg.session*'
  else
    echo "ВНИМАНИЕ: выйти не удалось. Завершите сеанс сами: Telegram -> Настройки -> Устройства."
  fi
}
trap logout EXIT
mkdir -p "$out"

echo; echo "Откройте Telegram на телефоне: Настройки -> Устройства -> Подключить устройство, и наведите камеру на код."
fetch -it "${tool[@]}" -login-qr
echo; echo "Подарки, у которых есть NFT-версия:"
fetch -e GIFT_ONLY='?' "${tool[@]}" -out /out | grep -v '^\['
echo; read -r -p "Какие скачать? Названия через запятую, лучше 1-3: " names
case "$names" in
  ""|"?") echo "Ничего не выбрано."; exit 1 ;;
  все|Все|ВСЕ|all|All|ALL) names=""; echo "Скачиваю весь каталог. Это может идти до 4 часов, не закрывайте окно." ;;
esac
get() { fetch -e GIFT_ONLY="$names" "${tool[@]}" -out /out -skip-thumbs -workers 3 "$@"; }
done_ok=0
for i in $(seq 1 40); do
  # Telegram часто обрывает длинную загрузку. Скачанные файлы повторно не качаются.
  # Каждый третий раз список берём заново: ссылки на файлы со временем устаревают.
  if (( i % 3 == 1 )); then get && done_ok=1 || true; else get -reuse-metadata && done_ok=1 || true; fi
  (( done_ok )) && break
  echo; echo "Загрузка прервалась, файлов уже есть: $(ls "$out/documents" 2>/dev/null | wc -l | tr -d ' '). Продолжу через 20 секунд (попытка $i из 40)."
  sleep 20
done
(( done_ok )) || { echo "Telegram не отдаёт часть файлов. Попробуйте позже: скачанное сохранится."; exit 1; }
fetch -v "$out:/out" "$image" chmod -R a+rX /out

echo; echo "Перезапускаю сервер, чтобы он увидел подарки..."
"$dir/start.sh" >/dev/null
docker restart gramsrv-main-server-1 >/dev/null
for _ in $(seq 1 120); do [[ "$(docker inspect -f '{{.State.Health.Status}}' gramsrv-main-server-1)" = healthy ]] && break; sleep 3; done
python3 "$dir/owner.py" import-nft
