#!/usr/bin/env python3
"""Меняет название и иконку в готовом IPA без пересборки (macOS).
Без параметров спрашивает всё в окнах; иначе: change_ipa.py App.ipa "Название" [картинка]"""
import pathlib, plistlib, re, subprocess, sys, tempfile

MARK = "MGOriginalName"
SIZES = [("20x20", 40, "@2x"), ("20x20", 60, "@3x"), ("29x29", 58, "@2x"), ("29x29", 87, "@3x"), ("40x40", 80, "@2x"),
         ("40x40", 120, "@3x"), ("60x60", 120, "@2x"), ("60x60", 180, "@3x"), ("76x76", 152, "@2x~ipad"), ("83.5x83.5", 167, "@2x~ipad")]


def run(*args, **kw):
    r = subprocess.run([str(a) for a in args], capture_output=True, text=True, **kw)
    if r.returncode:
        sys.exit(f"Ошибка {args[0]}: {(r.stderr or r.stdout).strip()[-500:]}")
    return r.stdout.strip()


def ask(script):
    r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True)
    if r.returncode:
        if "-128" in r.stderr:
            return None
        sys.exit("Не удалось показать окно: " + r.stderr.strip())
    return r.stdout.strip()


def check_name(name):
    if not re.fullmatch(r"[\w .\-]{1,30}", name) or not name.strip(" ."):
        return "Можно до 30 символов: буквы, цифры, пробел, точка, дефис, подчёркивание."
    if "telegram" in name.lower():
        return "Telegram просит не использовать своё имя в других клиентах."


def make_icons(app, picture, tmp):
    size = run("sips", "-g", "pixelWidth", "-g", "pixelHeight", picture)
    found = [int(n) for n in re.findall(r"pixel(?:Width|Height): (\d+)", size)]
    if len(found) != 2:
        sys.exit("Это не картинка. Подойдёт PNG, JPG или HEIC.")
    side = min(found)
    if side < 180:
        sys.exit(f"Картинка слишком маленькая ({found[0]}×{found[1]}). Нужна от 180×180, лучше 1024×1024.")
    # JPEG не хранит прозрачность, а iOS её в иконках не допускает.
    flat = tmp / "flat.jpg"
    run("sips", "-s", "format", "jpeg", "-s", "formatOptions", "100", picture, "--out", flat)
    run("sips", "--cropToHeightWidth", side, side, flat)
    for old in app.glob("CustomIcon*.png"):
        old.unlink()
    for base, px, suffix in SIZES:
        run("sips", "-s", "format", "png", "-z", px, px, flat, "--out", app / f"CustomIcon{base}{suffix}.png")


def change(ipa, name, picture):
    out = ipa.with_name(name.strip().replace(" ", "_") + ".ipa")
    if out.resolve() == ipa.resolve() or out.exists():
        out = ipa.with_name(name.strip().replace(" ", "_") + "-new.ipa")
    with tempfile.TemporaryDirectory() as t:
        tmp = pathlib.Path(t)
        box = tmp / "ipa"
        print("Распаковываю...", flush=True)
        run("unzip", "-q", ipa, "-d", box)
        apps = list(box.glob("Payload/*.app"))
        if len(apps) != 1:
            sys.exit("Это не IPA: внутри нет приложения.")
        app = apps[0]
        info = plistlib.loads((app / "Info.plist").read_bytes())
        if MARK in info:
            sys.exit("Этот файл уже изменён. Возьмите исходный App.ipa.")
        old = info["CFBundleDisplayName"]
        info[MARK] = old
        info["CFBundleDisplayName"] = info["CFBundleName"] = name
        for key, value in info.items():
            if key.endswith("UsageDescription"):
                info[key] = value.replace(old, name)

        print("Меняю название...", flush=True)
        word = re.compile(r"(?<![\w./@])Telegram(?!\w|\.\w)")
        changed = 0
        for path in app.glob("*.lproj/*.strings"):
            if path.name not in ("InfoPlist.strings", "Localizable.strings"):
                continue
            try:
                data = plistlib.loads(path.read_bytes())
            except Exception:      # текстовый вид .strings переводим в обычный plist
                data = plistlib.loads(run("plutil", "-convert", "xml1", "-o", "-", path).encode())
            new = {}
            for key, value in data.items():
                if isinstance(value, str):
                    value = value.replace(old, name) if path.name == "InfoPlist.strings" else word.sub(name, value)
                new[key] = value
            changed += sum(new[k] != data[k] for k in data)
            path.write_bytes(plistlib.dumps(new, fmt=plistlib.FMT_BINARY))
        print(f"Исправлено текстов: {changed}")

        if picture:
            print("Меняю иконку...", flush=True)
            make_icons(app, picture, tmp)
            phone = ["CustomIcon" + s for s in ("20x20", "29x29", "40x40", "60x60")]
            info.pop("CFBundleIconName", None)
            info.pop("CFBundleIconFiles", None)
            for key, files in (("CFBundleIcons", phone), ("CFBundleIcons~ipad", phone + ["CustomIcon76x76", "CustomIcon83.5x83.5"])):
                # Без CFBundleIconName система берёт PNG, а не прежнюю иконку из Assets.car.
                info.setdefault(key, {})["CFBundlePrimaryIcon"] = {"CFBundleIconFiles": files}
        (app / "Info.plist").write_bytes(plistlib.dumps(info, fmt=plistlib.FMT_BINARY))

        print("Собираю новый IPA...", flush=True)
        ready = tmp / "ready.ipa"
        run("zip", "-qry", ready, ".", cwd=box)
        out.write_bytes(ready.read_bytes())
    return out


def main():
    if len(sys.argv) > 1:
        ipa, name = pathlib.Path(sys.argv[1]), sys.argv[2]
        picture = sys.argv[3] if len(sys.argv) > 3 else None
        if check_name(name):
            sys.exit(check_name(name))
        print("Готово:", change(ipa, name, picture))
        return
    ipa = ask('POSIX path of (choose file with prompt "1 из 3. Выберите App.ipa")')
    if not ipa:
        sys.exit("Отменено.")
    if not ipa.lower().endswith(".ipa"):
        sys.exit("Нужен файл .ipa. Если скачался App-ipa.zip, сначала распакуйте его.")
    note = "2 из 3. Название приложения:"
    while True:
        name = ask(f'text returned of (display dialog "{note}" default answer "")')
        if name is None:
            sys.exit("Отменено.")
        problem = check_name(name)
        if not problem:
            break
        note = problem
    picture = None
    if ask('button returned of (display dialog "3 из 3. Поменять иконку?" buttons {"Оставить", "Выбрать картинку"} default button 2)') == "Выбрать картинку":
        picture = ask('POSIX path of (choose file with prompt "Квадратная картинка, лучше 1024×1024" of type {"public.image"})')
        if not picture:
            sys.exit("Отменено.")
    out = change(pathlib.Path(ipa), name, picture)
    print(f"\nГОТОВО: {out}\nПеретащите этот файл в Sideloadly.")
    subprocess.run(["open", "-R", str(out)])


main()
