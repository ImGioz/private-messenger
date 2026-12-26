#!/usr/bin/env python3
"""Переключает исходники Telegram-iOS на свой сервер.

python3 ios/apply.py ПАПКА_TELEGRAM_IOS ios/server.json
Каждая замена обязана найтись ровно столько раз, сколько ожидается, иначе скрипт
останавливается: так обновление исходников не приведёт к тихо недоделанной сборке.
"""
import base64, datetime, ipaddress, json, pathlib, plistlib, re, subprocess, sys, tempfile
from xml.sax.saxutils import escape

root, cfg = pathlib.Path(sys.argv[1]), json.loads(pathlib.Path(sys.argv[2]).read_text())
HERE = pathlib.Path(__file__).resolve().parent
host = str(ipaddress.ip_address(cfg["host"]))          # клиенту нужен IP, не домен
port = int(cfg["port"])
name = cfg["app_name"].strip()
assert 0 < port < 65536, "неверный порт"
assert re.fullmatch(r"[\w .\-]{1,30}", name), "имя: буквы, цифры, пробел, . _ -"
assert "telegram" not in name.lower(), "Telegram просит не использовать своё имя в форках"
m = re.fullmatch(r"-----BEGIN RSA PUBLIC KEY-----\s+([A-Za-z0-9+/=\s]+?)\s+-----END RSA PUBLIC KEY-----\s*", cfg["rsa_public_key_pem"])
assert m, "нужен ключ в формате BEGIN RSA PUBLIC KEY (PKCS#1)"
body = "".join(m[1].split())
assert len(base64.b64decode(body, validate=True)) > 250, "ключ короче 2048 бит"
lines = [body[i:i + 64] for i in range(0, len(body), 64)]


def sub(path, pattern, repl, count, flags=re.S):
    p = root / path
    text, n = re.subn(pattern, lambda _: repl if isinstance(repl, str) else repl(_), p.read_text(), flags=flags)
    if n != count:
        sys.exit(f"{path}: ожидалось замен {count}, найдено {n}: {pattern[:60]}")
    p.write_text(text)


NET = "submodules/TelegramCore/Sources/Network/Network.swift"
sub(NET, r"let seedAddressList: \[Int: \[String\]\]\s+if testingEnvironment \{.*?\} else \{.*?\n            \}\n",
    "// Все номера дата-центров ведут на один частный сервер.\n"
    f'            let seedAddressList: [Int: [String]] = Dictionary(uniqueKeysWithValues: (1 ... 5).map {{ ($0, ["{host}"]) }})\n', 1)
sub(NET, r"MTDatacenterAddress\(ip: \$0, port: 443,", f"MTDatacenterAddress(ip: $0, port: {port},", 1)

key = '@"-----BEGIN RSA PUBLIC KEY-----\\n"\n' + "".join(f'             "{l}\\n"\n' for l in lines) + '             "-----END RSA PUBLIC KEY-----"'
sub("submodules/MtProtoKit/Sources/MTDatacenterAuthMessageService.m",
    r'@"-----BEGIN RSA PUBLIC KEY-----.*?-----END RSA PUBLIC KEY-----"', key, 2)

# Запасные адреса берутся из DNS и iCloud настоящего Telegram; частному клиенту туда нельзя.
sub("submodules/MtProtoKit/Sources/MTBackupAddressSignals.m",
    r"(\+ \(MTSignal \* _Nonnull\)fetchBackupIps:[^{]*\{)\n.*?\n\}\n",
    lambda x: x[1] + "\n    return [MTSignal complete];\n}\n", 1)

APP = "submodules/TelegramUI/Sources/AppDelegate.swift"
sub(APP, r"        let maybeAppGroupUrl = FileManager\.default\.containerURL\(forSecurityApplicationGroupIdentifier: appGroupName\)\n",
    """        // После переподписи личным Apple ID общей группы может не быть: храним данные внутри приложения.
        let maybeAppGroupUrl: URL? = FileManager.default.containerURL(forSecurityApplicationGroupIdentifier: appGroupName) ?? {
            guard let documents = FileManager.default.urls(for: .documentDirectory, in: .userDomainMask).first else {
                return nil
            }
            let url = documents.appendingPathComponent("app-group", isDirectory: true)
            try? FileManager.default.createDirectory(at: url, withIntermediateDirectories: true, attributes: nil)
            return url
        }()
""", 1)

B, xml = "Telegram/BUILD", escape(name)
sub(B, r"(<key>CFBundleDisplayName</key>\s*<string>)Telegram(</string>)", lambda x: x[1] + xml + x[2], 2)
sub(B, r"(    <string>\{telegram_bundle_id\}</string>\n    <key>CFBundleName</key>\n    <string>)Telegram(</string>)", lambda x: x[1] + xml + x[2], 1)
sub(B, r"(    <key>NSCameraUsageDescription</key>\n)", lambda x:
    f"    <key>NSLocalNetworkUsageDescription</key>\n    <string>{xml} подключается к вашему серверу в локальной сети.</string>\n" + x[1], 1)
# Без расширений приложению хватает одного App ID, поэтому его проще подписать.
sub(B, r'"//conditions:default": \[\n(            ":ShareExtension",.*?\n        \] \+ \(\[":WidgetRuntimeExtension"\] if telegram_has_widget_runtime_extension else \[\]\)),',
    lambda x: '"//conditions:default": [] if True else [\n' + x[1] + ",", 1)
for p in root.glob("Telegram/Telegram-iOS/*.lproj/InfoPlist.strings"):
    raw = p.read_bytes()
    enc = "utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8"
    p.write_bytes(raw.decode(enc).replace("Telegram", name).encode(enc))

# Домены t.me, Apple Pay, CarPlay и подобные права выданы самому Telegram; личной подписи они недоступны.
sub(B, r'(name = "TelegramEntitlements",\n    extension = "entitlements",\n    template = "".join\(\[\n).*?(    \]\))', lambda x: x[1] + "        app_groups_fragment,\n" + x[2], 1)


def renew_profiles():
    """Тестовые профили из репозитория истекли 30.10.2026. Продлеваем их и подписываем тем же
    самоподписанным тестовым сертификатом: Apple ему не доверяет, IPA всё равно переподписывается."""
    fake = root / "build-system/fake-codesigning"

    def ssl(*args):
        return subprocess.run(["openssl", *map(str, args)], check=True, capture_output=True).stdout

    with tempfile.TemporaryDirectory() as tmp:
        pem = pathlib.Path(tmp) / "identity.pem"
        p12 = ("pkcs12", "-in", fake / "certs/SelfSigned.p12", "-passin", "pass:", "-nodes")
        try:
            pem.write_bytes(ssl(*p12, "-legacy"))
        except subprocess.CalledProcessError:      # LibreSSL не знает -legacy и обходится без него
            pem.write_bytes(ssl(*p12))
        for f in sorted((fake / "profiles").glob("*.mobileprovision")):
            data = plistlib.loads(ssl("smime", "-inform", "der", "-verify", "-noverify", "-in", f))
            data.pop("DER-Encoded-Profile", None)
            data["ExpirationDate"] = datetime.datetime(2030, 1, 1)
            plain = pathlib.Path(tmp) / "profile.plist"
            plain.write_bytes(plistlib.dumps(data))
            ssl("smime", "-sign", "-binary", "-nodetach", "-md", "sha256", "-outform", "der",
                "-signer", pem, "-inkey", pem, "-in", plain, "-out", f)


renew_profiles()

icon = root / "Telegram/Telegram-iOS/Telegram.icon"
(icon / "Assets/Plane.svg").write_text((HERE / "icon-mark.svg").read_text())
sub("Telegram/Telegram-iOS/Telegram.icon/icon.json", r"display-p3:0\.21569,0\.68627,0\.89020,1\.00000", "srgb:0.98000,0.55000,0.30000,1.00000", 1)
sub("Telegram/Telegram-iOS/Telegram.icon/icon.json", r"srgb:0\.11373,0\.57647,0\.82353,1\.00000", "srgb:0.85000,0.22000,0.36000,1.00000", 1)
sub("Telegram/Telegram-iOS/Telegram.icon/icon.json", r"srgb:0\.00000,0\.47843,1\.00000,1\.00000", "srgb:0.85000,0.22000,0.36000,1.00000", 1)

# Отладочные символы занимают гигабайты на диске раннера, а для установки не нужны.
sub("build-system/Make/Make.py", r"                # Generate DSYM files when building\.\n                '--apple_generate_dsym',\n\n                # Require DSYM files as build output\.\n                '--output_groups=\+dsyms',\n(            \] \+ self\.common_release_args)",
    lambda x: x[1], 1)

# bundle_id и team_id совпадают с тестовой подписью из репозитория; при установке их заменит ваш Apple ID.
(root / "build-system/private-configuration.json").write_text(json.dumps({
    "bundle_id": "ph.telegra.Telegraph", "api_id": str(cfg.get("api_id", "1")), "api_hash": cfg.get("api_hash", "private"),
    "team_id": "C67CF9S4VU", "is_internal_build": "false", "is_appstore_build": "false", "appstore_id": "0",
    "app_specific_url_scheme": "telesrv", "premium_iap_product_id": "", "enable_siri": False, "enable_icloud": False}, indent=1))
print(f"Готово: «{name}» подключается к {host}:{port}")
