#!/usr/bin/env python3
"""Пробный бот для своего сервера: отвечает на /start, на кнопку и повторяет сообщения.
Токен спрашивает при первом запуске и хранит в bot/.token. Меняйте функцию answer()."""
import json, os, pathlib, sys, time, urllib.error, urllib.request

API = os.environ.get("BOT_API", "http://127.0.0.1:2402")
FILE = pathlib.Path(__file__).resolve().parent / ".token"
web = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def call(method, **params):
    req = urllib.request.Request(f"{API}/bot{TOKEN}/{method}", json.dumps(params).encode(), {"Content-Type": "application/json"})
    try:
        with web.open(req, timeout=60) as r:
            return json.load(r)["result"]
    except urllib.error.HTTPError as e:
        text = e.read().decode(errors="replace")
        if e.code == 401:
            FILE.unlink(missing_ok=True)
            sys.exit("Токен не подошёл. Запустите ещё раз и вставьте токен заново.")
        raise RuntimeError(f"{method}: {text}")


def answer(update):
    if "callback_query" in update:
        q = update["callback_query"]
        call("answerCallbackQuery", callback_query_id=q["id"], text="Работает!")
        return
    m = update.get("message")
    if not m:
        return
    chat, text = m["chat"]["id"], m.get("text", "")
    if text.startswith("/start"):
        call("sendMessage", chat_id=chat, text=f"Привет, {m['from'].get('first_name', '')}! Бот работает.",
             reply_markup={"inline_keyboard": [[{"text": "Нажми меня", "callback_data": "test"}]]})
    elif text:
        call("sendMessage", chat_id=chat, text="Вы написали: " + text)


def main():
    global TOKEN
    if not FILE.exists():
        token = input("Вставьте токен бота с вашего сервера и нажмите Enter: ").strip()
        FILE.touch(mode=0o600)
        FILE.write_text(token)
    TOKEN = FILE.read_text().strip()
    try:
        me = call("getMe")
    except urllib.error.URLError:
        sys.exit("Bot API не отвечает. Сначала откройте «Запустить сервер.command».")
    print(f"Бот @{me['username']} работает. Напишите ему /start. Остановить: Ctrl + C", flush=True)
    offset = 0
    while True:
        try:
            for u in call("getUpdates", offset=offset, timeout=25):
                offset = u["update_id"] + 1
                try:
                    answer(u)
                except RuntimeError as e:
                    print("Ошибка:", e, flush=True)
        except (OSError, RuntimeError) as e:
            print("Нет связи, повторяю:", e, flush=True)
            time.sleep(3)


try:
    main()
except KeyboardInterrupt:
    print("\nБот остановлен.")
