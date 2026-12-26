#!/bin/bash
# Двойной щелчок: своё название вместо Telesrv. Сервер перезапустится, данные сохранятся.
cd "$(dirname "$0")" || exit 1
export PATH="$HOME/.homebrew/bin:/opt/homebrew/bin:/usr/local/bin:/Applications/Docker.app/Contents/Resources/bin:$PATH" PYTHONIOENCODING=utf-8
if python3 server/name.py; then
  echo "Перезапускаю сервер, это около минуты..."
  if server/start.sh > название.log 2>&1; then echo; echo "ГОТОВО. Закройте приложение и откройте снова."
  else tail -15 название.log; echo; echo "Не получилось. Журнал в файле название.log"; fi
fi
