#!/bin/bash
# Двойной щелчок: запустить бота поддержки. Он работает, пока открыто это окно.
cd "$(dirname "$0")" || exit 1
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH" PYTHONIOENCODING=utf-8
python3 bot/support.py
