"""Генерирует брендинг: python tools/make_brand.py  → assets/brand/*.png"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.bot import banner

out = Path(__file__).resolve().parent.parent / "assets" / "brand"
out.mkdir(parents=True, exist_ok=True)
banner.make_avatar().save(out / "avatar.png")
banner.make_banner().save(out / "banner.png")
banner.make_profile_banner("zloy liberal", "nothold777", None, 30.56, 87, -2.12, 8.71, 6.59,
                           premium=True).save(out / "profile_example.png")
print("ok")
