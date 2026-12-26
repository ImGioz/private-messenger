#!/bin/bash
# Двойной щелчок: проверяет Docker, поднимает сервер и загружает подарки.
cd "$(dirname "$0")" || exit 1
export PATH="$HOME/.homebrew/bin:/opt/homebrew/bin:/usr/local/bin:/Applications/Docker.app/Contents/Resources/bin:$PATH"
LOG="$PWD/запуск.log"
finish() { echo; echo "$1"; echo "Окно можно закрыть."; exit "$2"; }

run() {
  echo "== $(date)"
  sw_vers; uname -m; xcodebuild -version 2>&1 | head -2
  for c in brew docker colima git python3; do printf '%s: ' "$c"; command -v "$c" || echo "нет"; done

  if ! docker info >/dev/null 2>&1; then
    if [ -d /Applications/Docker.app ]; then
      echo "Открываю Docker Desktop. Если он попросит принять условия, решите это в его окне."
      open -a Docker
    elif command -v colima >/dev/null; then
      echo "Запускаю Colima..."; colima start
    else
      echo "DOCKER_НЕ_УСТАНОВЛЕН"; return 2
    fi
    for _ in $(seq 1 90); do docker info >/dev/null 2>&1 && break; sleep 2; done
  fi
  docker info >/dev/null 2>&1 || { echo "Docker не ответил за 3 минуты"; return 3; }
  for n in compose buildx; do
    docker $n version >/dev/null 2>&1 || docker-$n version >/dev/null 2>&1 && continue
    command -v brew >/dev/null || { echo "Нет docker-$n и Homebrew"; return 4; }
    echo "Устанавливаю docker-$n через Homebrew..."
    brew install docker-$n || return 4
    hash -r
  done
  # Сборке сервера мало 2 ГБ, которые Colima выделяет по умолчанию.
  if [ "$(docker context show)" = colima ] && [ "$(docker info --format '{{.MemTotal}}')" -lt 5000000000 ]; then
    if docker ps --format '{{.Names}}' | grep -qv '^gramsrv-main-'; then
      echo "В Colima работают другие контейнеры, поэтому не перезапускаю её. Увеличьте память сами: colima stop && colima start --memory 6"; return 5
    fi
    gb=$(( $(sysctl -n hw.memsize) / 1073741824 )); mem=$(( gb / 2 )); cpu=$(( $(sysctl -n hw.ncpu) / 2 ))
    [ "$mem" -gt 8 ] && mem=8; [ "$mem" -lt 4 ] && mem=4; [ "$cpu" -lt 2 ] && cpu=2
    echo "На Mac $gb ГБ памяти. Перезапускаю Colima: $mem ГБ и $cpu ядра."
    colima stop && colima start --memory "$mem" --cpu "$cpu" || return 5
  fi
  server/start.sh && python3 server/owner.py gifts
}

run 2>&1 | tee "$LOG"; code=${PIPESTATUS[0]}
if [ "$code" = 2 ]; then
  if command -v brew >/dev/null; then
    read -r -p "Docker не установлен. Установить Docker Desktop через Homebrew? [y/N] " a
    if [ "$a" = y ] || [ "$a" = Y ]; then
      brew install --cask docker-desktop && { run 2>&1 | tee -a "$LOG"; code=${PIPESTATUS[0]}; }
    fi
  else
    echo "Установите Docker Desktop (Mac with Intel chip): https://www.docker.com/products/docker-desktop/"
    echo "Затем откройте этот файл ещё раз."
  fi
fi
[ "$code" = 0 ] && finish "ГОТОВО: сервер работает." 0
finish "Сервер не запущен (код $code). Журнал сохранён в файле запуск.log" "$code"
