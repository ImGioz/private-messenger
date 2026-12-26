#!/usr/bin/env python3
"""Команды владельца сервера.

  password                          показать пароль админ-панели
  owner ТЕЛЕФОН                     галочка, Premium на 12 месяцев и 100000 звёзд себе
  users [ПОИСК]                     список аккаунтов
  gifts                             загрузить подарки из server/gifts
  give ТЕЛЕФОН|ID "ПОДАРОК" [ТЕКСТ] подарить
  badge ТЕЛЕФОН|ID on|off           галочка пользователю
  badge-channel ID on|off           галочка каналу или группе
  premium ТЕЛЕФОН|ID МЕСЯЦЕВ        выдать Premium
  stars ТЕЛЕФОН|ID СКОЛЬКО          выдать звёзды
  bot ТЕЛЕФОН|ID "ИМЯ" USERNAME     создать бота для этого владельца
"""
import http.cookiejar, json, os, pathlib, sys, urllib.error, urllib.parse, urllib.request, uuid

HERE = pathlib.Path(__file__).resolve().parent
BASE = os.environ.get("ADMIN_URL", "http://127.0.0.1:2600")
jar = http.cookiejar.CookieJar()
web = urllib.request.build_opener(urllib.request.ProxyHandler({}), urllib.request.HTTPCookieProcessor(jar))
csrf = ""


def password():
    if os.environ.get("ADMIN_PASSWORD"):
        return os.environ["ADMIN_PASSWORD"]
    for line in (HERE / "gramsrv/deploy/docker/.env").read_text().splitlines():
        if line.startswith("TELESRV_ADMIN_UI_PASSWORD="):
            return line.split("=", 1)[1]
    sys.exit("Пароль не найден: сначала запустите server/start.sh")


def call(path, body=None, ctype="application/json"):
    data = body if isinstance(body, (bytes, type(None))) else json.dumps(body).encode()
    req = urllib.request.Request(BASE + path, data, {"Content-Type": ctype, "X-CSRF-Token": csrf})
    try:
        out = json.load(web.open(req, timeout=60))
    except urllib.error.HTTPError as e:
        text = e.read().decode(errors="replace")
        try:
            text = json.loads(text).get("error") or text
        except ValueError:
            pass
        sys.exit(f"Ошибка {e.code} в {path}: {text}")
    except urllib.error.URLError as e:
        sys.exit(f"Админ-панель недоступна ({e.reason}). Запустите server/start.sh")
    return out


def login():
    global csrf
    csrf = call("/api/login", {"username": "admin", "secret": password()})["csrf_token"]


def meta(**kw):
    return {"command_id": f"kit-{uuid.uuid4()}", "reason": "команда владельца", "confirm": True, **kw}


def act(action, **kw):
    return call("/api/actions/" + action, meta(**kw))


def users(q=""):
    return call("/api/accounts?" + urllib.parse.urlencode({"q": q, "limit": 50}))["rows"] or []


def user(ref):
    digits = "".join(c for c in ref if c.isdigit())
    found = [u for u in users(ref) if digits and (u["Phone"].lstrip("+") == digits or str(u["ID"]) == ref)]
    if len(found) != 1:
        sys.exit(f"Аккаунт {ref} не найден. Сначала войдите с этим номером в приложении.")
    return found[0]["ID"]


def gifts():
    return call("/api/gifts")["Gifts"] or []


def import_gifts():
    have = {g["Title"] for g in gifts()}
    for i, g in enumerate(json.loads((HERE / "gifts/gifts.json").read_text())):
        if g["title"] in have:
            print("уже есть:", g["title"])
            continue
        b = uuid.uuid4().hex
        info = json.dumps(meta(gift_id="0", title=g["title"], stars=str(g["stars"]), convert_stars=str(g["stars"] // 2),
                               enabled=True, sort_order=i), ensure_ascii=False)
        body = (f'--{b}\r\nContent-Disposition: form-data; name="metadata"\r\n\r\n{info}\r\n'
                f'--{b}\r\nContent-Disposition: form-data; name="file"; filename="{g["file"]}"\r\n'
                f'Content-Type: application/x-tgsticker\r\n\r\n').encode() + (HERE / "gifts" / g["file"]).read_bytes() + f"\r\n--{b}--\r\n".encode()
        call("/api/actions/import-gift", body, "multipart/form-data; boundary=" + b)
        print("загружен:", g["title"])


def on(v):
    if v not in ("on", "off"):
        sys.exit("Нужно on или off")
    return v == "on"


def main(a):
    if not a or a[0] in ("-h", "--help", "help"):
        return print(__doc__)
    cmd, a = a[0], a[1:]
    if cmd == "password":
        return print(password())
    login()
    if cmd == "owner":
        uid = user(a[0])
        act("set-verified", user_id=uid, verified=True)
        act("grant-premium", user_id=uid, months=12)
        act("grant-stars", user_id=uid, amount=100000)
        print(f"Готово: аккаунт {uid} с галочкой, Premium и звёздами")
    elif cmd == "users":
        for u in users(" ".join(a)):
            print(u["ID"], u["Phone"], "@" + u["Username"] if u["Username"] else "-", u["FirstName"], u["LastName"], "[галочка]" if u["Verified"] else "")
    elif cmd == "gifts":
        import_gifts()
    elif cmd == "give":
        uid, match = user(a[0]), [g for g in gifts() if g["Title"].lower() == a[1].lower()]
        if not match:
            sys.exit("Нет такого подарка. Доступны: " + ", ".join(g["Title"] for g in gifts()))
        act("give-gift", user_id=uid, gift_id=match[0]["GiftID"], message=" ".join(a[2:]))
        print("Подарено:", match[0]["Title"])
    elif cmd == "badge":
        act("set-verified", user_id=user(a[0]), verified=on(a[1])); print("Готово")
    elif cmd == "badge-channel":
        act("set-channel-verified", channel_id=int(a[0]), verified=on(a[1])); print("Готово")
    elif cmd == "premium":
        act("grant-premium", user_id=user(a[0]), months=int(a[1])); print("Готово")
    elif cmd == "stars":
        act("grant-stars", user_id=user(a[0]), amount=int(a[1])); print("Готово")
    elif cmd == "bot":
        r = act("create-bot", owner_user_id=user(a[0]), name=a[1], username=a[2])
        print("Бот создан. ID:", (r.get("details") or {}).get("bot_user_id"), "\nТокен можно посмотреть в админ-панели: Bots")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except IndexError:
        sys.exit("Не хватает параметров.\n" + __doc__)
