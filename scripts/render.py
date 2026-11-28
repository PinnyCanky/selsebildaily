"""Bir ayet için Instagram carousel slaytlarını (1080x1350 PNG) üretir.

Kullanım:
  python scripts/render.py --ref 1:2 --theme both
  python scripts/render.py --id 8 --theme classic --out output/preview
"""
import argparse
import html
import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
TEMPLATES = ROOT / "templates"
FONTS_URI = (ROOT / "assets" / "fonts").as_uri()

HANDLE = "@selsebildaily"
TOTAL = 6236
MEAL_ORDER = ["diyanet", "elmalili", "ates", "bulac"]
AR_DIGITS = str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")
AR_PAUSE = set("ۖۗۘۙۚۛۜ")
MAX_PARTS = 8
LABEL_STYLE = "lbl-a"  # meal başlığı stili: "", "lbl-a", "lbl-b", "lbl-c", "lbl-d"

# (max, min) yazı boyutu px
SIZES = {"arabic": (96, 46), "meal": (58, 31), "story": (60, 27)}

CORNER = ('<svg viewBox="0 0 100 100"><g stroke="currentColor" stroke-width="3">'
          '<rect x="22" y="22" width="56" height="56"/>'
          '<rect x="22" y="22" width="56" height="56" transform="rotate(45 50 50)"/></g>'
          '<circle cx="50" cy="50" r="9" fill="currentColor"/></svg>')

FIT_JS = """() => {
  const fit = document.querySelector('.fit'), c = document.querySelector('.content'),
        t = document.querySelector('.fit-target');
  let s = +t.dataset.max; const min = +t.dataset.min;
  t.style.fontSize = s + 'px';
  while (c.getBoundingClientRect().height > fit.clientHeight && s > min) {
    s -= 1; t.style.fontSize = s + 'px';
  }
  return { size: s, ok: c.getBoundingClientRect().height <= fit.clientHeight };
}"""

esc = html.escape


def load_data():
    return json.loads((ROOT / "data" / "quran.json").read_text(encoding="utf-8"))


def split_text(text: str, n: int, arabic: bool) -> list[str]:
    """Metni kelime sınırından n parçaya böler; noktalama/vakıf işaretlerinde bölmeyi tercih eder."""
    if n <= 1:
        return [text]
    words = text.split()
    if len(words) < n:
        return [text]
    cum, c = [], 0
    for w in words:
        c += len(w) + 1
        cum.append(c)
    total = c
    window = total * 0.12
    cuts: list[int] = []
    for k in range(1, n):
        target = total * k / n
        lo = cuts[-1] + 1 if cuts else 0
        best, best_score = None, float("inf")
        for i in range(lo, len(words) - 1):
            if arabic and words[i + 1] in AR_PAUSE:
                continue  # parça vakıf işaretiyle başlamasın
            d = abs(cum[i] - target)
            if d > window:
                continue
            w = words[i]
            score = d
            if arabic and w[-1] in AR_PAUSE:
                score -= window * 0.8
            elif not arabic and w.endswith((".", "!", "?", ";", ":")):
                score -= window * 0.9
            elif not arabic and w.endswith(","):
                score -= window * 0.5
            if score < best_score:
                best, best_score = i, score
        if best is None:
            best = min(range(lo, len(words) - 1), key=lambda i: abs(cum[i] - target))
        cuts.append(best)
    parts, start = [], 0
    for cut in cuts:
        parts.append(" ".join(words[start:cut + 1]))
        start = cut + 1
    parts.append(" ".join(words[start:]))
    return parts


def page_html(theme: str, a: dict, body: str, size_key: str, html_class: str = "") -> str:
    base = (TEMPLATES / "base.css").read_text(encoding="utf-8")
    css = (TEMPLATES / f"{theme}.css").read_text(encoding="utf-8")
    css = (base + "\n" + css).replace("{{FONTS}}", FONTS_URI)
    mx, mn = SIZES[size_key]
    meta = f"Ayet {a['ayah']} / {a['surah_ayah_count']} · {a['revelation']}"
    if a["sajda"]:
        meta += " · ۩ Secde ayeti"
    corners = "".join(f'<div class="corner {p}">{CORNER}</div>' for p in ("tl", "tr", "bl", "br"))
    return f"""<!doctype html><html lang="tr" class="{html_class}"><head><meta charset="utf-8"><style>{css}</style></head>
<body class="{LABEL_STYLE}"><div class="frame">{corners}</div>
<div class="slide">
  <div class="head">
    <div class="left"><div class="sura-tr">{esc(a['surah_tr'])} Suresi</div><div class="meta">{esc(meta)}</div></div>
    <div class="sura-ar">{esc(a['surah_ar'])}</div>
  </div>
  <div class="rule"><span class="ar-ui">۞</span></div>
  {body.replace('FIT_ATTRS', f'data-max="{mx}" data-min="{mn}"')}
  <div class="foot"><span>Kur'an-ı Kerim · {a['id']}/{TOTAL}</span><span class="mid ar-ui">۞</span><span class="handle">{HANDLE}</span></div>
</div></body></html>"""


def arabic_body(a: dict, part: str, i: int, n: int, besmele: str, translit: str | None = None) -> str:
    bes = f'<div class="besmele">{besmele}</div>' if (i == 0 and a["besmele_header"]) else ""
    end = f' <span class="end">۝{str(a["ayah"]).translate(AR_DIGITS)}</span>' if i == n - 1 else " …"
    tr = f'<div class="translit">{esc(translit)}</div>' if translit else ""
    return (f'{bes}<div class="fit"><div class="content"><div class="fit-target" FIT_ATTRS>'
            f'<div class="arabic">{esc(part)}{end}</div>{tr}</div></div></div>')


def translit_body(a: dict, part: str, i: int, n: int) -> str:
    sub = f"{a['surah_tr']} Suresi, {a['ayah']}. ayet"
    if n > 1:
        sub += f" · {i + 1}/{n}"
    text = ("… " if i > 0 else "") + esc(part) + (" …" if i < n - 1 else "")
    return (f'<div class="fit"><div class="content translit-only"><div class="meal-label"><span class="name">Okunuşu</span><small>{esc(sub)}</small></div>'
            f'<div class="meal-text fit-target" FIT_ATTRS>{text}</div></div></div>')


def meal_body(a: dict, name: str, part: str, i: int, n: int) -> str:
    sub = f"{a['surah_tr']} Suresi, {a['ayah']}. ayet"
    if n > 1:
        sub += f" · {i + 1}/{n}"
    text = esc(part)
    if i > 0:
        text = "… " + text
    if i < n - 1:
        text += " …"
    return (f'<div class="fit"><div class="content"><div class="meal-label"><span class="name">{esc(name)} Meali</span><small>{esc(sub)}</small></div>'
            f'<div class="meal-text fit-target" FIT_ATTRS>{text}</div></div></div>')


def shoot(page, html_doc: str, tmp: Path) -> tuple[bytes, bool]:
    tmp.write_text(html_doc, encoding="utf-8")
    page.goto(tmp.as_uri(), wait_until="load")
    page.evaluate("Promise.all([...document.fonts].map(f => f.load())).then(() => document.fonts.ready).then(() => true)")
    res = page.evaluate(FIT_JS)
    # Instagram API yalnızca JPEG kabul eder
    return page.screenshot(type="jpeg", quality=95), res["ok"]


def render_group(page, tmp, theme, a, text, make_body, size_key, max_parts=None):
    for n in range(1, (max_parts or MAX_PARTS) + 1):
        parts = split_text(text, n, size_key == "arabic")
        n_eff = len(parts)
        shots, all_ok = [], True
        for i, p in enumerate(parts):
            png, ok = shoot(page, page_html(theme, a, make_body(p, i, n_eff), size_key), tmp)
            shots.append(png)
            if not ok:
                all_ok = False
                break
        if all_ok or n_eff < n:
            return shots
    if max_parts:
        return None
    raise RuntimeError(f"{a['surah']}:{a['ayah']} sığdırılamadı")


def render_ayah(a: dict, data: dict, theme: str, outdir: Path, page) -> list[Path]:
    outdir.mkdir(parents=True, exist_ok=True)
    tmp = outdir / "_render.html"
    slides: list[bytes] = []
    # Önce Arapça + okunuş tek slaytta denenir; sığmazsa okunuş ayrı slayt(lar)a geçer.
    combined = render_group(page, tmp, theme, a, a["arabic"],
                            lambda p, i, n: arabic_body(a, p, i, n, data["besmele"], a["okunus"]),
                            "arabic", max_parts=1)
    if combined:
        slides += combined
    else:
        slides += render_group(page, tmp, theme, a, a["arabic"],
                               lambda p, i, n: arabic_body(a, p, i, n, data["besmele"]), "arabic")
        slides += render_group(page, tmp, theme, a, a["okunus"],
                               lambda p, i, n: translit_body(a, p, i, n), "meal")
    for k in MEAL_ORDER:
        name = data["meal_names"][k]
        slides += render_group(page, tmp, theme, a, a["meals"][k],
                               lambda p, i, n, name=name: meal_body(a, name, p, i, n), "meal")
    tmp.unlink(missing_ok=True)
    if len(slides) > 20:
        raise RuntimeError(f"{a['surah']}:{a['ayah']} için {len(slides)} slayt çıktı (Instagram sınırı 20)")
    paths = []
    for idx, png in enumerate(slides, 1):
        p = outdir / f"{a['surah']:03d}_{a['ayah']:03d}_{idx:02d}.jpg"
        p.write_bytes(png)
        paths.append(p)
    return paths


CTA_OTHERS = "<span>Elmalılı, S. Ateş ve A. Bulaç</span> mealleri gönderide"


def story_body(a: dict, besmele: str, arabic: str | None, last_part: bool, first_part: bool,
               translit: bool, meal: str | None, truncated: bool, cta: str) -> str:
    bes = f'<div class="besmele">{besmele}</div>' if (arabic and first_part and a["besmele_header"]) else ""
    ar = ""
    if arabic:
        end = (f' <span class="end">۝{str(a["ayah"]).translate(AR_DIGITS)}</span>' if last_part else " …")
        ar = f'<div class="arabic">{"… " if not first_part else ""}{esc(arabic)}{end}</div>'
    tr = f'<div class="translit">{esc(a["okunus"])}</div>' if translit else ""
    ml = ""
    if meal:
        m = esc(meal) + (" …" if truncated else "")
        cls = "story-meal" if arabic else "story-meal solo"
        ml = (f'<div class="{cls}"><div class="meal-label"><span class="name">Diyanet İşleri Meali</span></div>'
              f'<div class="meal-text">{m}</div></div>')
    return (f'{bes}<div class="fit"><div class="content"><div class="fit-target" FIT_ATTRS>{ar}{tr}{ml}'
            f'</div></div></div><div class="story-cta">{cta}</div>')


def sentences(text: str) -> list[str]:
    import re
    return [s for s in re.split(r"(?<=[.!?;:])\s+", text) if s]


def render_story(a: dict, data: dict, theme: str, out: Path, page) -> list[Path]:
    """Dikey hikâye kare(ler)i. Hepsi tek kareye sığarsa 1 kare;
    sığmazsa: Arapça (+okunuş) ayrı kare(ler)de, Diyanet meali ayrı karede.
    Dosyalar: story.jpg, story_2.jpg, ..."""
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.parent / "_render.html"
    bes = data["besmele"]
    meal = a["meals"]["diyanet"]

    def try_frame(body):
        return shoot(page, page_html(theme, a, body, "story", "story"), tmp)

    page.set_viewport_size({"width": 1080, "height": 1920})
    try:
        frames: list[bytes] = []
        png, ok = try_frame(story_body(a, bes, a["arabic"], True, True, True, meal, False, CTA_OTHERS))
        if ok:
            frames = [png]
        else:
            # 1) Arapça kare(ler)i: önce okunuşla tek kare, sonra okunuşsuz, sonra 2-3 parçaya bölerek
            nxt = "Meali <span>bir sonraki karede</span>"
            ar_frames = None
            for with_tr in (True, False):
                png, ok = try_frame(story_body(a, bes, a["arabic"], True, True, with_tr, None, False, nxt))
                if ok:
                    ar_frames = [png]
                    break
            if ar_frames is None:
                for n in (2, 3, 4):
                    parts = split_text(a["arabic"], n, True)
                    shots = []
                    for i, p in enumerate(parts):
                        png, ok = try_frame(story_body(a, bes, p, i == len(parts) - 1, i == 0, False, None, False,
                                                       nxt if i == len(parts) - 1 else "Devamı <span>sonraki karede</span>"))
                        shots.append(png)
                        if not ok:
                            break
                    if ok:
                        ar_frames = shots
                        break
                ar_frames = ar_frames or shots
            # 2) Meal karesi: tamamı; sığmazsa cümle cümle kısalt
            meal_png = None
            png, ok = try_frame(story_body(a, bes, None, True, True, False, meal, False, CTA_OTHERS))
            if ok:
                meal_png = png
            else:
                sents = sentences(meal)
                for k in range(len(sents) - 1, 0, -1):
                    png, ok = try_frame(story_body(a, bes, None, True, True, False, " ".join(sents[:k]), True,
                                                   "<span>Mealin devamı</span> ve diğer 3 meal gönderide"))
                    if ok:
                        break
                meal_png = png
            frames = ar_frames + [meal_png]
        paths = []
        for i, f in enumerate(frames):
            p = out if i == 0 else out.with_name(f"{out.stem}_{i + 1}{out.suffix}")
            p.write_bytes(f)
            paths.append(p)
        return paths
    finally:
        tmp.unlink(missing_ok=True)
        page.set_viewport_size({"width": 1080, "height": 1350})


def find_ayah(data, ref=None, id_=None):
    for a in data["ayahs"]:
        if id_ is not None and a["id"] == id_:
            return a
        if ref is not None and (a["surah"], a["ayah"]) == ref:
            return a
    sys.exit("Ayet bulunamadı")


class Renderer:
    """Tek tarayıcı açıp çok sayıda ayet üretmek için."""

    def __enter__(self):
        self._pw = sync_playwright().start()
        self._browser = self._pw.chromium.launch()
        self.page = self._browser.new_page(viewport={"width": 1080, "height": 1350})
        return self

    def __exit__(self, *exc):
        self._browser.close()
        self._pw.stop()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ref", help="sure:ayet, örn. 2:255")
    ap.add_argument("--id", type=int, help="1-6236 arası sıra no")
    ap.add_argument("--theme", default="both", choices=["classic", "modern", "both"])
    ap.add_argument("--out", default=str(ROOT / "output" / "preview"))
    ap.add_argument("--label", default=None, help="meal başlığı stili: lbl-a/lbl-b/lbl-c/lbl-d")
    ap.add_argument("--story", action="store_true", help="yalnızca hikâye görseli üret")
    args = ap.parse_args()
    global LABEL_STYLE
    if args.label is not None:
        LABEL_STYLE = args.label
    data = load_data()
    ref = tuple(map(int, args.ref.split(":"))) if args.ref else None
    a = find_ayah(data, ref, args.id if args.id else (None if ref else 1))
    themes = ["classic", "modern"] if args.theme == "both" else [args.theme]
    with Renderer() as r:
        for t in themes:
            if args.story:
                ps = render_story(a, data, t, Path(args.out).resolve() / t / f"story_{a['surah']:03d}_{a['ayah']:03d}.jpg", r.page)
                print(f"{t}: hikâye {len(ps)} kare -> {[p.name for p in ps]}")
                continue
            paths = render_ayah(a, data, t, Path(args.out).resolve() / t, r.page)
            print(f"{t}: {len(paths)} slayt -> {paths[0].parent}")


if __name__ == "__main__":
    main()
