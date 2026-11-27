"""Arapça metni, okunuşu ve mealleri alquran.cloud'dan (Tanzil verisi) data/raw klasörüne indirir.
Dosya zaten varsa tekrar indirmez.
"""
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
EDITIONS = ["quran-uthmani", "tr.diyanet", "tr.yazir", "tr.ates", "tr.bulac", "tr.transliteration"]


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    for e in EDITIONS:
        p = RAW / f"{e}.json"
        if p.exists() and p.stat().st_size > 100_000:
            continue
        r = requests.get(f"https://api.alquran.cloud/v1/quran/{e}", timeout=120)
        r.raise_for_status()
        p.write_bytes(r.content)
        print("indirildi:", e)


if __name__ == "__main__":
    main()
