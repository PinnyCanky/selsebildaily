"""data/raw altındaki indirilmiş metinleri tek bir data/quran.json dosyasında birleştirir.

Kaynak: alquran.cloud API (metin ve mealler Tanzil Projesi'nden).
Meal metinlerine DOKUNULMAZ; yalnızca baş/son boşluk ve BOM temizlenir.
Arapça metinde her surenin ilk ayetinin başına eklenmiş besmele ayrılır
(Fatiha 1 hariç: orada besmele ayetin kendisidir).
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
OUT = ROOT / "data" / "quran.json"

MEALS = {
    "diyanet": ("tr.diyanet", "Diyanet İşleri"),
    "elmalili": ("tr.yazir", "Elmalılı Hamdi Yazır"),
    "ates": ("tr.ates", "Süleyman Ateş"),
    "bulac": ("tr.bulac", "Ali Bulaç"),
}

SURAH_TR = [
    "Fâtiha", "Bakara", "Âl-i İmrân", "Nisâ", "Mâide", "En'âm", "A'râf", "Enfâl", "Tevbe", "Yûnus",
    "Hûd", "Yûsuf", "Ra'd", "İbrâhîm", "Hicr", "Nahl", "İsrâ", "Kehf", "Meryem", "Tâhâ",
    "Enbiyâ", "Hac", "Mü'minûn", "Nûr", "Furkân", "Şuarâ", "Neml", "Kasas", "Ankebût", "Rûm",
    "Lokmân", "Secde", "Ahzâb", "Sebe'", "Fâtır", "Yâsîn", "Sâffât", "Sâd", "Zümer", "Mü'min",
    "Fussilet", "Şûrâ", "Zuhruf", "Duhân", "Câsiye", "Ahkâf", "Muhammed", "Fetih", "Hucurât", "Kâf",
    "Zâriyât", "Tûr", "Necm", "Kamer", "Rahmân", "Vâkıa", "Hadîd", "Mücâdele", "Haşr", "Mümtehine",
    "Saf", "Cuma", "Münâfikûn", "Teğâbün", "Talâk", "Tahrîm", "Mülk", "Kalem", "Hâkka", "Meâric",
    "Nûh", "Cin", "Müzzemmil", "Müddessir", "Kıyâme", "İnsân", "Mürselât", "Nebe'", "Nâziât", "Abese",
    "Tekvîr", "İnfitâr", "Mutaffifîn", "İnşikâk", "Bürûc", "Târık", "A'lâ", "Gâşiye", "Fecr", "Beled",
    "Şems", "Leyl", "Duhâ", "İnşirâh", "Tîn", "Alak", "Kadir", "Beyyine", "Zilzâl", "Âdiyât",
    "Kâria", "Tekâsür", "Asr", "Hümeze", "Fîl", "Kureyş", "Mâûn", "Kevser", "Kâfirûn", "Nasr",
    "Tebbet", "İhlâs", "Felak", "Nâs",
]
assert len(SURAH_TR) == 114

# Besmele: ilk dört kelime (harekelerdeki küçük farklara toleranslı)
BESMELE_RE = re.compile(r"^\s*ب\S*سْمِ\s+\S+\s+\S+\s+\S+\s+")
BESMELE_TEXT = "بِسْمِ ٱللَّهِ ٱلرَّحْمَٰنِ ٱلرَّحِيمِ"


def clean(t: str) -> str:
    return t.replace("﻿", "").strip()


def clean_meal(t: str) -> str:
    """Kaynakta dipnotu olmayan dipnot işaretlerini (*, {*}) kaldırır; kelimelere dokunmaz."""
    t = clean(t).replace("{*}", " ").replace("*", "")
    return re.sub(r"\s{2,}", " ", t).strip()


def load(name):
    return json.loads((RAW / f"{name}.json").read_text(encoding="utf-8"))["data"]["surahs"]


def main():
    ar = load("quran-uthmani")
    meals = {k: load(ed) for k, (ed, _) in MEALS.items()}
    translit = load("tr.transliteration")

    ayahs = []
    stripped = 0
    for si, s in enumerate(ar):
        sno = si + 1
        for ai, a in enumerate(s["ayahs"]):
            text = clean(a["text"])
            has_besmele_header = False
            if ai == 0 and sno not in (1, 9):
                m = BESMELE_RE.match(text)
                if not m:
                    sys.exit(f"Besmele bulunamadı: {sno}:1 -> {text[:40]!r}")
                text = text[m.end():].strip()
                has_besmele_header = True
                stripped += 1
            item = {
                "id": len(ayahs) + 1,
                "surah": sno,
                "ayah": a["numberInSurah"],
                "surah_tr": SURAH_TR[si],
                "surah_ar": s["name"],
                "revelation": "Mekkî" if s["revelationType"] == "Meccan" else "Medenî",
                "surah_ayah_count": len(s["ayahs"]),
                "juz": a["juz"],
                "page": a["page"],
                "sajda": bool(a["sajda"]),
                "besmele_header": has_besmele_header,
                "arabic": text,
                "okunus": clean(translit[si]["ayahs"][ai]["text"]),
                "meals": {},
            }
            for k in MEALS:
                ma = meals[k][si]["ayahs"][ai]
                assert ma["numberInSurah"] == a["numberInSurah"], (k, sno, ai)
                item["meals"][k] = clean_meal(ma["text"])
            ayahs.append(item)

    assert len(ayahs) == 6236, len(ayahs)
    assert stripped == 112, stripped
    out = {
        "source": "Arapça metin, okunuş ve mealler: Tanzil Projesi (tanzil.net) / alquran.cloud",
        "okunus_source": "Çeviriyazı: Muhammet Abay",
        "besmele": BESMELE_TEXT,
        "meal_names": {k: v[1] for k, v in MEALS.items()},
        "ayahs": ayahs,
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"OK: {len(ayahs)} ayet, {stripped} besmele ayrıldı -> {OUT}")


if __name__ == "__main__":
    main()
