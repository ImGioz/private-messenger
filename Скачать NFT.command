#!/bin/bash
# Двойной щелчок: выбрать официальные подарки Telegram и добавить их на свой сервер.
cd "$(dirname "$0")" || exit 1
export PATH="$HOME/.homebrew/bin:/opt/homebrew/bin:/usr/local/bin:/Applications/Docker.app/Contents/Resources/bin:$PATH"
if server/nft.sh; then echo; echo "ГОТОВО. Окно можно закрыть."; else echo; echo "Не получилось. Пришлите текст из этого окна, но без QR-кода."; fi
