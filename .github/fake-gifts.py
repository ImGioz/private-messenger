"""Пробный каталог из собственных анимаций, чтобы проверить импорт без аккаунта Telegram."""
import hashlib, json, pathlib, sys
src, out = map(pathlib.Path, sys.argv[1:])
(out / "documents").mkdir(parents=True, exist_ok=True)
docs = []
for i, name in enumerate(("heart", "star", "gem", "cup"), 1):
    data = (src / f"{name}.tgs").read_bytes()
    (out / f"documents/{i}.tgs").write_bytes(data)
    docs.append({"id": i, "file_name": f"{name}.tgs", "animation_validated": True,
                 "file": {"path": f"documents/{i}.tgs", "size": len(data), "sha256": hashlib.sha256(data).hexdigest()}})
r = lambda n: {"kind": "permille", "permille": n}
json.dump({"schema": 2, "gift_count": 1, "documents": docs,
    "gifts": [{"index": 0, "kind": "regular", "id": 5100000000000000001, "title": "Test NFT", "stars": 100, "convert_stars": 50,
               "upgrade_stars": 25, "limited": True, "availability_total": 1000, "document_ids": [1]}],
    "upgrade_attribute_sets": [{"gift_id": 5100000000000000001, "attribute_count": 4,
        "models": [{"name": "Red", "document_id": 2, "rarity": r(500)}, {"name": "Blue", "document_id": 3, "rarity": r(500)}],
        "patterns": [{"name": "Dots", "document_id": 4, "rarity": r(1000)}],
        "backdrops": [{"name": "Night", "backdrop_id": 1, "center_color": 0x334455, "edge_color": 0x112233,
                       "pattern_color": 0x556677, "text_color": 0xffffff, "rarity": r(1000)}]}]}, open(out / "manifest.json", "w"))
