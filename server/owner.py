#!/usr/bin/env python3
"""Команды владельца сервера.

  password                          показать пароль админ-панели
  owner ТЕЛЕФОН                     галочка, Premium на 12 месяцев и 100000 звёзд себе
  users [ПОИСК]                     список аккаунтов
  gifts                             загрузить подарки из server/gifts
  give ТЕЛЕФОН|ID "ПОДАРОК" [ТЕКСТ] подарить
  import-nft                        добавить подарки, скачанные через «Скачать NFT.command»
  models "ПОДАРОК"                  список моделей NFT-версии
  nft ТЕЛЕФОН|ID "ПОДАРОК" ["МОДЕЛЬ"] подарить NFT-версию (без модели — случайная)
  badge ТЕЛЕФОН|ID on|off           галочка пользователю
  badge-channel ID on|off           галочка каналу или группе
  premium ТЕЛЕФОН|ID МЕСЯЦЕВ        выдать Premium
  stars ТЕЛЕФОН|ID СКОЛЬКО          выдать звёзды
  bot ТЕЛЕФОН|ID "ИМЯ" USERNAME     создать бота для этого владельца
  bot-users ID_БОТА ЧИСЛО|auto      число пользователей в месяц; auto возвращает настоящий счётчик
  org "НАЗВАНИЕ" ["ОПИСАНИЕ"] [ФАЙЛ] включить верификацию от организации; значок .tgs или .webp
                                    (по умолчанию server/icons/custom.webp, а если его нет, badge.tgs)
  org-icon [ФАЙЛ]                   одноцветный значок в цвет темы, в том числе у уже проверенных;
                                    файл белый на прозрачном фоне (по умолчанию server/icons/custom-white.webp)
  requests                          заявки на такую верификацию
  approve НОМЕР|all                 одобрить заявку или все сразу
"""
import hashlib, http.cookiejar, json, os, pathlib, subprocess, sys, time, urllib.error, urllib.parse, urllib.request, uuid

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
        out = json.load(web.open(req, timeout=600))
    except urllib.error.HTTPError as e:
        if e.code == 429 and path == "/api/login":
            print("Панель просит подождать минуту: слишком много входов подряд...", file=sys.stderr)
            time.sleep(int(e.headers.get("Retry-After") or 60) + 1)
            return call(path, body, ctype)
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


def find_gift(title):
    found = [g for g in gifts() if g["Title"].lower() == title.lower()]
    if not found:
        sys.exit("Нет такого подарка. Доступны: " + ", ".join(g["Title"] for g in gifts()))
    return found[0]


def import_nft():
    have, failed = {g["Title"] for g in gifts()}, []
    for g in call("/api/official-gifts")["gifts"]:
        g["title"] = g["title"] or "Official gift " + g["source_gift_id"]    # старые подарки в каталоге без названия
        if g["title"] in have:
            print("уже есть:", g["title"])
            continue
        slug = "".join(c for c in g["title"].lower() if c.isascii() and c.isalnum())[:40] or "gift" + g["source_gift_id"]
        try:
            act("import-official-gift", source_gift_id=g["source_gift_id"], gift_id="0", title=g["title"], stars=g["stars"],
                convert_stars=g["convert_stars"], enabled=True, include_collectible=g["can_upgrade"], slug_prefix=slug)
        except SystemExit as e:    # один неподходящий подарок не должен мешать остальным
            failed.append(g["title"] or g["source_gift_id"])
            print("пропущен:", failed[-1], "-", e)
            continue
        print("добавлен:", g["title"], f"(моделей: {g['model_count']})" if g["can_upgrade"] else "(без NFT-версии)")
    if failed:
        print(f"Не добавлено подарков: {len(failed)}")


def models(title):
    return call(f"/api/gifts/{find_gift(title)['GiftID']}/attributes")["models"]


def give_nft(ref, title, model):
    uid, gift, extra = user(ref), find_gift(title), {}
    if model:
        match = [m for m in models(title) if m["name"].lower() == model.lower()]
        if not match:
            sys.exit(f'Нет такой модели. Список: python3 server/owner.py models "{title}"')
        extra["model_attribute_id"] = str(match[0]["id"])
    act("give-gift", user_id=uid, gift_id=gift["GiftID"], upgrade=True, **extra)
    print("Подарена NFT-версия:", gift["Title"], model or "(случайная модель)")


def upload(name, info, path):
    b = uuid.uuid4().hex
    body = (f'--{b}\r\nContent-Disposition: form-data; name="metadata"\r\n\r\n{json.dumps(info, ensure_ascii=False)}\r\n'
            f'--{b}\r\nContent-Disposition: form-data; name="file"; filename="{path.name}"\r\n'
            f'Content-Type: {"image/webp" if path.suffix == ".webp" else "application/x-tgsticker"}\r\n\r\n').encode() + path.read_bytes() + f"\r\n--{b}--\r\n".encode()
    return call("/api/actions/" + name, body, "multipart/form-data; boundary=" + b)


VERIFIER_BOT = 1250000013    # встроенный @verifierbot


def psql(sql):
    run = subprocess.run(["docker", "exec", "gramsrv-main-postgres-1", "psql", "-U", "telesrv", "-d", "telesrv_main",
                          "-v", "ON_ERROR_STOP=1", "-qtA", "-1", "-c", sql], capture_output=True, text=True)
    if run.returncode:
        raise RuntimeError(run.stderr.strip())
    return run.stdout.strip()


def verifier():
    return next((v for v in call("/api/botverification/verifiers")["rows"] or [] if v["BotID"] == str(VERIFIER_BOT)), None)


def theme_icon(icon):
    """Признак text_color говорит приложению красить эмодзи в цвет темы. Админка его не задаёт,
    а сервер помнит файлы в памяти, поэтому меняем базу, пока он остановлен."""
    old = verifier()
    if not old:
        sys.exit('Сначала включите верификацию: python3 server/owner.py org "НАЗВАНИЕ"')
    server = "gramsrv-main-server-1"
    doc = int(icon_document(icon))
    print("Останавливаю сервер на минуту...", flush=True)
    subprocess.run(["docker", "stop", server], check=True, capture_output=True)
    try:
        marks = psql(f"""
UPDATE sticker_sets SET text_color = true WHERE short_name = '{icon_name(icon)}';
UPDATE documents SET attributes = (SELECT jsonb_agg(CASE WHEN x->>'kind' = 'custom_emoji'
  THEN jsonb_set(x, '{{text_color}}', 'true'::jsonb, true) ELSE x END ORDER BY n)
  FROM jsonb_array_elements(attributes) WITH ORDINALITY AS t(x, n)) WHERE id = {doc};
WITH m AS (UPDATE custom_verifications SET icon_document_id = {doc}, version = version + 1, updated_at = now()
  WHERE verifier_bot_id = {VERIFIER_BOT} RETURNING 1) SELECT count(*) FROM m;""")
    except RuntimeError as error:
        sys.exit(f"Не получилось, значок остался прежним: {error}")
    finally:
        subprocess.run(["docker", "start", server], check=True, capture_output=True)
        for _ in range(100):
            state = subprocess.run(["docker", "inspect", "-f", "{{.State.Health.Status}}", server], capture_output=True, text=True)
            if state.stdout.strip() == "healthy":
                break
            time.sleep(3)
    grant_verifier(doc, old["CompanyName"], old["DefaultDescription"])
    print(f"ГОТОВО. Значок теперь в цвет темы, обновлено проверенных: {marks}.\nЗакройте приложение на телефоне и откройте снова.")


def icon_name(icon):
    return "org_" + hashlib.sha256(icon.read_bytes()).hexdigest()[:12]


def icon_document(icon):
    if icon.suffix not in (".tgs", ".webp") or not icon.is_file():
        sys.exit(f"Нужен файл .tgs или .webp: {icon}")
    # Имя набора зависит от содержимого: новый значок создаёт новый набор, старый используется повторно.
    short = icon_name(icon)

    def icon_set():
        return next((r for r in call("/api/stickers?kind=emoji")["rows"] or [] if r["ShortName"] == short), None)
    pack = icon_set()
    if not pack:
        upload("create-sticker-set", meta(title="Значок организации", short_name=short, kind="emoji", emoji="⭐"), icon)
        pack = icon_set()
    return call(f"/api/stickers/{pack['ID']}/documents")["document_ids"][0]


def grant_verifier(doc, company, description):
    doc = str(doc)
    act("upsert-verification-icon", document_id=doc, name=company, owner_bot_id=0)
    old = verifier()
    act("grant-bot-verifier", bot_id=VERIFIER_BOT, icon_document_id=doc, company_name=company,
        default_description=description, can_modify_custom_description=False, version=old["Version"] if old else 0)


def setup_org(company, description, icon):
    grant_verifier(icon_document(icon), company, description)
    print(f"Готово: @verifierbot выдаёт значок от «{company}».\nТеперь напишите ему /verify в приложении.")


def bot_users(ref, value):
    if not ref.isdigit() or not (value == "auto" or value.isdigit() and int(value) < 2**31):
        sys.exit("Пример: bot-users 123456789 125000   или   bot-users 123456789 auto")
    if value == "auto":
        sql = f"DELETE FROM private_bot_monthly_users WHERE bot_user_id = {int(ref)}"
    else:
        sql = (f"INSERT INTO private_bot_monthly_users SELECT bot_user_id, {int(value)} FROM bots WHERE bot_user_id = {int(ref)} "
               "ON CONFLICT (bot_user_id) DO UPDATE SET users = EXCLUDED.users RETURNING users")
    run = subprocess.run(["docker", "exec", "gramsrv-main-postgres-1", "psql", "-U", "telesrv", "-d", "telesrv_main",
                          "-v", "ON_ERROR_STOP=1", "-qtAc", sql], capture_output=True, text=True)
    if run.returncode:
        sys.exit("Не получилось: " + run.stderr.strip())
    if value != "auto" and not run.stdout.strip():
        sys.exit(f"Бота с ID {ref} нет. ID указан в админ-панели, в карточке бота.")
    print("Готово. Число обновится в течение минуты; если нет, перезапустите приложение.")


def pending():
    return call("/api/botverification/requests?status=pending&limit=100")["rows"] or []


def import_gifts():
    have = {g["Title"] for g in gifts()}
    for i, g in enumerate(json.loads((HERE / "gifts/gifts.json").read_text())):
        if g["title"] in have:
            print("уже есть:", g["title"])
            continue
        upload("import-gift", meta(gift_id="0", title=g["title"], stars=str(g["stars"]), convert_stars=str(g["stars"] // 2),
                                   enabled=True, sort_order=i), HERE / "gifts" / g["file"])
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
        uid, gift = user(a[0]), find_gift(a[1])
        act("give-gift", user_id=uid, gift_id=gift["GiftID"], message=" ".join(a[2:]))
        print("Подарено:", gift["Title"])
    elif cmd == "import-nft":
        import_nft()
    elif cmd == "models":
        print("\n".join(m["name"] for m in models(a[0])) or "У этого подарка нет NFT-версии")
    elif cmd == "nft":
        give_nft(a[0], a[1], a[2] if len(a) > 2 else "")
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
    elif cmd == "org":
        custom = HERE / "icons/custom.webp"
        icon = pathlib.Path(a[2]).expanduser() if len(a) > 2 else custom if custom.exists() else HERE / "icons/badge.tgs"
        setup_org(a[0], a[1] if len(a) > 1 else f"Проверено: {a[0]}", icon)
    elif cmd == "org-icon":
        theme_icon(pathlib.Path(a[0]).expanduser() if a else HERE / "icons/custom-white.webp")
    elif cmd == "bot-users":
        bot_users(a[0], a[1])
    elif cmd == "requests":
        rows = pending()
        for r in rows:
            print(f"№{r['ID']}  {r['PeerTitle']} @{r['PeerUsername']}  от @{r['ApplicantUsername'] or r['ApplicantUserID']}: {r['Reason']}")
        print("Одобрить: python3 server/owner.py approve НОМЕР" if rows else "Новых заявок нет")
    elif cmd == "approve":
        rows = [r for r in pending() if a[0] in ("all", r["ID"])]
        if not rows:
            sys.exit("Такой заявки нет. Список: python3 server/owner.py requests")
        for r in rows:
            call(f"/api/botverification/requests/{r['ID']}/approve", meta(version=r["Version"], internal_note=""))
            print("Одобрено:", r["PeerTitle"])
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except IndexError:
        sys.exit("Не хватает параметров.\n" + __doc__)
