"""Sıradaki ayetin postunu (slaytlar + açıklama) üretir ve state.json'u ilerletir.

  python scripts/make_post.py              # sıradaki ayet, state ilerler
  python scripts/make_post.py --count 7    # 7 günlük paket
  python scripts/make_post.py --id 8 --no-advance
"""
import argparse
import json
import unicodedata
from pathlib import Path

from render import MEAL_ORDER, ROOT, TOTAL, Renderer, load_data, render_ayah

STATE = ROOT / "state.json"
POSTS = ROOT / "output" / "posts"
CAPTION_LIMIT = 2200
BASE_TAGS = ["kuran", "kuranıkerim", "ayet", "meal", "gününayeti", "hergünbirayet", "selsebil", "islam", "dua", "allah"]


def tagify(s: str) -> str:
    s = unicodedata.normalize("NFKD", s.replace("İ", "i").replace("I", "ı").lower())
    s = "".join(c for c in s if not unicodedata.combining(c) or c == "̇")
    s = s.replace("i̇", "i").replace("̇", "")
    return "".join(c for c in s if c.isalnum())


def caption(a: dict, data: dict) -> str:
    head = (f"📖 {a['surah_tr']} Suresi, {a['ayah']}. ayet ({a['surah']}:{a['ayah']})\n"
            f"{a['revelation']} · {a['juz']}. cüz · Ayet {a['id']}/{TOTAL}")
    if a["sajda"]:
        head += "\n۩ Secde ayeti"
    meals = "\n\n".join(f"🔹 {data['meal_names'][k]}:\n{a['meals'][k]}" for k in MEAL_ORDER)
    tags = " ".join("#" + t for t in BASE_TAGS + [tagify(a["surah_tr"]) + "suresi"])
    foot = "Arapça metin, okunuş ve mealler: Tanzil Projesi (tanzil.net)"
    full = f"{head}\n\n﴿ {a['arabic']} ﴾\n🔸 Okunuşu: {a['okunus']}\n\n{meals}\n\n{foot}\n\n{tags}"
    if len(full) <= CAPTION_LIMIT:
        return full
    full = f"{head}\n\n﴿ {a['arabic']} ﴾\n\n{meals}\n\n{foot}\n\n{tags}"
    if len(full) <= CAPTION_LIMIT:
        return full
    short = f"{head}\n\n{meals}\n\n{foot}\n\n{tags}"
    if len(short) <= CAPTION_LIMIT:
        return short
    return f"{head}\n\nMealler (Diyanet, Elmalılı, S. Ateş, A. Bulaç) görsellerde ➡️\n\n{foot}\n\n{tags}"


def read_state() -> dict:
    if STATE.exists():
        return json.loads(STATE.read_text(encoding="utf-8"))
    return {"next_id": 1, "theme": "modern"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--id", type=int)
    ap.add_argument("--count", type=int, default=1)
    ap.add_argument("--theme", choices=["classic", "modern"])
    ap.add_argument("--no-advance", action="store_true")
    args = ap.parse_args()

    state = read_state()
    data = load_data()
    theme = args.theme or state.get("theme", "modern")
    start = args.id or state["next_id"]
    with Renderer() as r:
        for id_ in range(start, min(start + args.count, TOTAL + 1)):
            a = data["ayahs"][id_ - 1]
            outdir = POSTS / f"{id_:04d}_{a['surah']:03d}-{a['ayah']:03d}"
            paths = render_ayah(a, data, theme, outdir, r.page)
            (outdir / "caption.txt").write_text(caption(a, data), encoding="utf-8")
            (outdir / "meta.json").write_text(json.dumps(
                {"id": id_, "ref": f"{a['surah']}:{a['ayah']}", "theme": theme,
                 "slides": [p.name for p in paths], "published": False}, ensure_ascii=False, indent=1), encoding="utf-8")
            print(f"{id_} ({a['surah']}:{a['ayah']}): {len(paths)} slayt -> {outdir.name}")
            if not args.no_advance and not args.id:
                state["next_id"] = id_ + 1
    STATE.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
