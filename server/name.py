#!/usr/bin/env python3
"""Название сервера вместо Telesrv. Без параметров спрашивает; иначе: name.py "Название" username"""
import pathlib, re, sys

FILE = pathlib.Path(__file__).resolve().parent / "brand.env"
APPS = {"DESKTOP_APP": "Desktop", "ANDROID_APP": "Android", "IOS_APP": "iOS", "MACOS_APP": "macOS",
        "WEB_A_APP": "Web A", "WEB_K_APP": "Web K", "PREMIUM": "Premium", "STARS": "Stars"}


def problem(name, user):
    if not re.fullmatch(r"[\w .\-]{1,40}", name) or not name.strip(" ."):
        return "Название: до 40 символов, буквы, цифры, пробел, точка, дефис, подчёркивание."
    if not re.fullmatch(r"[a-z][a-z0-9_]{4,31}", user):
        return "Username: 5–32 символа, латинские буквы, цифры и _, первой идёт буква."
    if "telegram" in (name + user).lower():
        return "Именем Telegram назвать нельзя: сообщения сервера будут похожи на официальные."


def main():
    if len(sys.argv) == 3:
        name, user = sys.argv[1:]
    else:
        name = input("Название сервера: ")
        user = input("Username служебного аккаунта латиницей (сейчас telesrv): ")
    name, user = name.strip(), user.strip().lstrip("@").lower()
    if problem(name, user):
        sys.exit(problem(name, user))
    lines = [f'TELESRV_BRAND_PRODUCT_NAME="{name}"', f'TELESRV_BRAND_PRODUCT_USERNAME="{user}"']
    lines += [f'TELESRV_BRAND_{key}_NAME="{name} {tail}"' for key, tail in APPS.items()]
    FILE.write_text("\n".join(lines) + "\n")
    print(f"Сохранено: «{name}», @{user}")


main()
