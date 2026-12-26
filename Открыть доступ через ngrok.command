#!/bin/bash
# Двойной щелчок: сервер доступен из интернета, пока открыто это окно.
cd "$(dirname "$0")" || exit 1
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
end() { echo; read -r -p "Нажмите Enter, чтобы закрыть окно."; exit; }
if ! command -v ngrok >/dev/null; then
  command -v brew >/dev/null || { echo "Установите ngrok с сайта https://ngrok.com/download и откройте этот файл снова."; end; }
  echo "Устанавливаю ngrok..."; brew install ngrok || brew install --cask ngrok || end
fi
if ! ngrok config check >/dev/null 2>&1; then
  echo "Сначала подключите аккаунт ngrok. На странице https://dashboard.ngrok.com/get-started/your-authtoken"
  echo "скопируйте команду «ngrok config add-authtoken ...», выполните её в Терминале и откройте этот файл снова."; end
fi
ip=$(python3 -c 'import json;print(json.load(open("ios/server.json"))["host"])')
curl -fsS -m 5 --noproxy '*' "http://$ip:2398/owpengram/server-info" >/dev/null || { echo "Сервер не отвечает. Сначала откройте «Запустить сервер.command»."; end; }
log=$(mktemp)
ngrok tcp "$ip:2398" --log=stdout --log-format=logfmt > "$log" 2>&1 & pid=$!
trap 'kill $pid 2>/dev/null' EXIT
for _ in $(seq 30); do
  url=$(grep -oE 'url=tcp://[^ ]+' "$log" | tail -1 | sed 's#url=tcp://##')
  [ -n "$url" ] && break
  kill -0 $pid 2>/dev/null || break
  sleep 1
done
if [ -z "$url" ]; then echo "ngrok не запустился:"; grep -oE 'err="[^"]+"|ERR_NGROK_[0-9]+' "$log" | sort -u | tail -5; echo "Если ошибка ERR_NGROK_8013: добавьте карту в https://dashboard.ngrok.com/settings#id-verification"; end; fi
host=${url%:*}; port=${url##*:}
num=$(python3 -c 'import socket,sys;print(socket.gethostbyname(sys.argv[1]))' "$host" 2>/dev/null)
if curl -fsS -m 10 "http://$url/owpengram/server-info" >/dev/null; then echo; echo "ДОСТУП ОТКРЫТ, проверка через интернет прошла."; else echo; echo "Туннель запущен, но проверка через интернет не прошла."; fi
cat <<T

Отправьте знакомому (OwpenGram -> выбор сервера -> Add Server):
  Адрес: $host
  Порт:  $port
Если с таким адресом не подключается, вместо него: $num

Коды входа: docker logs -f gramsrv-main-otp-1
Не закрывайте это окно. Закрыть доступ: Ctrl + C
T
wait $pid
