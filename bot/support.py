#!/usr/bin/env python3
"""Бот поддержки: люди пишут боту, вы отвечаете им через бота.
Токен спрашивает при первом запуске и хранит в bot/.token, переписку-привязку — в bot/support.db."""
import json, os, pathlib, sqlite3, sys, time, urllib.error, urllib.request

ADMIN = int(os.environ.get("ADMIN_ID", "1780243201"))    # ваш ID: сюда приходят сообщения
FIRST = "Є контакт! Відтепер ви можете писати тут ваші питання нашим операторам! 🇺🇦"
AGAIN = "Будь ласка, поставте своє запитання, ми обовʼязково вам допоможемо 🦄"
HELP = ("Вы оператор. Сюда приходят сообщения пользователей.\n\n"
        "• Нажмите «Открыть чат» под сообщением, и всё, что вы напишете дальше, уйдёт этому человеку.\n"
        "• Или ответьте на его сообщение свайпом: ответ уйдёт ему, открытый чат не изменится.\n\n"
        "/chats — список людей\n/close — закрыть открытый чат")

API = os.environ.get("BOT_API", "http://127.0.0.1:2402")
HERE = pathlib.Path(__file__).resolve().parent
FILE = HERE / ".token"
web = urllib.request.build_opener(urllib.request.ProxyHandler({}))
db = sqlite3.connect(os.environ.get("BOT_DB", HERE / "support.db"), isolation_level=None)
db.executescript("""
CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY, name TEXT, seen REAL, started INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS links (msg INTEGER PRIMARY KEY, user INTEGER);
CREATE TABLE IF NOT EXISTS state (key TEXT PRIMARY KEY, value INTEGER);
""")


class ApiError(Exception):
    pass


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
        raise ApiError(f"{method}: {text}")


def one(sql, *args):
    row = db.execute(sql, args).fetchone()
    return row[0] if row else None


def name_of(uid):
    return one("SELECT name FROM users WHERE id = ?", uid) or str(uid)


def opened():
    return one("SELECT value FROM state WHERE key = 'open'")


def open_button(uid):
    return {"inline_keyboard": [[{"text": "💬 Открыть чат", "callback_data": f"open:{uid}"}]]}


def to_admin(uid, text, m=None):
    """Отправить оператору и запомнить, чьё это сообщение, чтобы на него можно было ответить."""
    extra = {} if opened() == uid else {"reply_markup": open_button(uid)}
    if m:
        r = call("copyMessage", chat_id=ADMIN, from_chat_id=uid, message_id=m)
    else:
        r = call("sendMessage", chat_id=ADMIN, text=text, **extra)
    db.execute("INSERT OR REPLACE INTO links VALUES (?, ?)", (r["message_id"], uid))


def from_user(m):
    who, uid, text = m["from"], m["from"]["id"], m.get("text", "")
    name = " ".join(filter(None, (who.get("first_name"), who.get("last_name")))) or str(uid)
    label = f"{name} (@{who['username']})" if who.get("username") else name
    db.execute("INSERT INTO users (id, name, seen) VALUES (?, ?, ?) ON CONFLICT (id) DO UPDATE SET name = excluded.name, seen = excluded.seen",
               (uid, label, time.time()))
    if text.split(" ")[0].split("@")[0] == "/start":
        again = one("SELECT started FROM users WHERE id = ?", uid)
        call("sendMessage", chat_id=uid, text=AGAIN if again else FIRST)
        if not again:
            db.execute("UPDATE users SET started = 1 WHERE id = ?", (uid,))
            to_admin(uid, f"🆕 {label} запустил бота\nID: {uid}")
        return
    head = f"👤 {label}"
    if text and not m.get("entities") and len(text) < 3900:
        to_admin(uid, f"{head}\n{text}")
    else:                                   # фото, файлы, голосовые и текст с оформлением копируем как есть
        to_admin(uid, head + ":")
        to_admin(uid, "", m["message_id"])


def open_chat(uid):
    db.execute("INSERT OR REPLACE INTO state VALUES ('open', ?)", (uid,))
    call("sendMessage", chat_id=ADMIN, text=f"💬 Открыт чат: {name_of(uid)}\nПишите, всё уйдёт этому человеку. Закрыть: /close")


def from_admin(m):
    text = m.get("text", "")
    if text in ("/start", "/help"):
        return call("sendMessage", chat_id=ADMIN, text=HELP)
    if text == "/close":
        db.execute("DELETE FROM state WHERE key = 'open'")
        return call("sendMessage", chat_id=ADMIN, text="Чат закрыт.")
    if text == "/chats":
        rows = db.execute("SELECT id, name FROM users ORDER BY seen DESC LIMIT 30").fetchall()
        keys = [[{"text": name[:40], "callback_data": f"open:{uid}"}] for uid, name in rows]
        extra = {"reply_markup": {"inline_keyboard": keys}} if keys else {}
        return call("sendMessage", chat_id=ADMIN, text="Кому написать?" if keys else "Пока никто не писал.", **extra)
    reply = (m.get("reply_to_message") or {}).get("message_id")
    uid = (one("SELECT user FROM links WHERE msg = ?", reply) if reply else None) or opened()
    if not uid:
        return call("sendMessage", chat_id=ADMIN, text="Не понял, кому отправить. Нажмите «Открыть чат» под сообщением или выберите человека: /chats")
    try:
        call("copyMessage", chat_id=uid, from_chat_id=ADMIN, message_id=m["message_id"])
    except ApiError as e:
        print("Ошибка:", e, flush=True)
        call("sendMessage", chat_id=ADMIN, text=f"⚠️ Не доставлено: {name_of(uid)}. Возможно, человек заблокировал бота.")


def handle(u):
    if "callback_query" in u:
        q = u["callback_query"]
        call("answerCallbackQuery", callback_query_id=q["id"])
        action, _, uid = q.get("data", "").partition(":")
        if q["from"]["id"] == ADMIN and action == "open" and uid.isdigit():
            open_chat(int(uid))
        return
    m = u.get("message")
    if m and m["chat"].get("type") == "private":
        from_admin(m) if m["from"]["id"] == ADMIN else from_user(m)


def main():
    global TOKEN
    if not FILE.exists():
        token = input("Вставьте токен бота с вашего сервера и нажмите Enter: ").strip()
        FILE.touch(mode=0o600)
        FILE.write_text(token)
    TOKEN = FILE.read_text().strip()
    try:
        me = call("getMe")
    except (urllib.error.URLError, OSError):
        sys.exit("Bot API не отвечает. Сначала откройте «Запустить сервер.command».")
    print(f"Бот поддержки @{me['username']} работает. Сообщения приходят на ID {ADMIN}.\nОстановить: Ctrl + C", flush=True)
    offset = 0
    while True:
        try:
            for u in call("getUpdates", offset=offset, timeout=25):
                offset = u["update_id"] + 1
                try:
                    handle(u)
                except ApiError as e:
                    print("Ошибка:", e, flush=True)
        except (OSError, ApiError) as e:
            print("Нет связи, повторяю:", e, flush=True)
            time.sleep(3)


try:
    main()
except KeyboardInterrupt:
    print("\nБот остановлен.")
