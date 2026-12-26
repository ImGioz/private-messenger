#!/bin/bash
# Двойной щелчок: новое название и иконка для готового App.ipa, без пересборки.
cd "$(dirname "$0")" || exit 1
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH" PYTHONIOENCODING=utf-8
{ python3 tools/change_ipa.py || { echo; echo "Не получилось. Если непонятно почему, пришлите текст из этого окна."; }; } 2>&1 | tee ипа.log
