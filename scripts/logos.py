"""SelsebilDaily profil fotoğrafı logo taslakları (1080x1080 PNG).
Instagram profili daire kırptığı için tüm içerik merkezdeki dairenin içinde tutulur.

  python scripts/logos.py
"""
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
FONTS = (ROOT / "assets" / "fonts").as_uri()
OUT = ROOT / "Logo" / "taslaklar"

CSS = f"""
@font-face {{ font-family: Cormorant; src: url("{FONTS}/CormorantGaramond.ttf"); font-weight: 300 700; }}
@font-face {{ font-family: Cormorant; src: url("{FONTS}/CormorantGaramond-Italic.ttf"); font-weight: 300 700; font-style: italic; }}
@font-face {{ font-family: Amiri; src: url("{FONTS}/Amiri-Bold.ttf"); font-weight: 700; }}
html, body {{ margin: 0; width: 1080px; height: 1080px; overflow: hidden; background: #0b2e20; }}
svg {{ display: block; }}
"""

DEFS = """
<defs>
  <radialGradient id="bg" cx="50%" cy="42%" r="70%">
    <stop offset="0" stop-color="#145a3c"/><stop offset=".55" stop-color="#0c3a27"/><stop offset="1" stop-color="#061c13"/>
  </radialGradient>
  <linearGradient id="gold" x1="0" y1="0" x2="1" y2="1">
    <stop offset="0" stop-color="#f3dfa2"/><stop offset=".45" stop-color="#c9a259"/><stop offset=".75" stop-color="#e8cd87"/><stop offset="1" stop-color="#a7803d"/>
  </linearGradient>
  <linearGradient id="water" x1="0" y1="0" x2="0" y2="1">
    <stop offset="0" stop-color="#f6e6b4"/><stop offset="1" stop-color="#c39a50"/>
  </linearGradient>
</defs>
<rect width="1080" height="1080" fill="url(#bg)"/>
"""

RING = """
<circle cx="540" cy="540" r="486" fill="none" stroke="url(#gold)" stroke-width="7"/>
<circle cx="540" cy="540" r="466" fill="none" stroke="url(#gold)" stroke-width="2" opacity=".7"/>
"""


def drop(cx, cy, h, fill="url(#gold)"):
    w = h * 0.62
    top = cy - h / 2
    r = w / 2
    by = cy + h / 2 - r
    return (f'<path d="M{cx} {top} C{cx} {top} {cx - r} {by - r * .55} {cx - r} {by} '
            f'A{r} {r} 0 0 0 {cx + r} {by} C{cx + r} {by - r * .55} {cx} {top} {cx} {top}Z" fill="{fill}"/>')


def waves(y, x0=330, x1=750, amp=16, n=4, sw=6, op=1.0):
    seg = (x1 - x0) / n
    d = f"M{x0} {y}"
    for i in range(n):
        d += f" q{seg / 2} {-amp if i % 2 == 0 else amp} {seg} 0"
    return f'<path d="{d}" fill="none" stroke="url(#gold)" stroke-width="{sw}" stroke-linecap="round" opacity="{op}"/>'


ARCH = ("M370 800 V560 C370 455 455 410 500 360 C525 332 540 300 540 262 "
        "C540 300 555 332 580 360 C625 410 710 455 710 560 V800")

LOGOS = {
    "1_kemer_damla": f"""{RING}
<path d="{ARCH}" fill="none" stroke="url(#gold)" stroke-width="12" stroke-linejoin="round"/>
<circle cx="540" cy="238" r="12" fill="url(#gold)"/>
{drop(540, 560, 230, "url(#water)")}
{waves(720, 410, 670, 12, 4, 7)}
{waves(762, 440, 640, 10, 4, 5, .7)}
<line x1="330" y1="800" x2="750" y2="800" stroke="url(#gold)" stroke-width="6" stroke-linecap="round"/>
""",
    "2_s_monogram": f"""{RING}
<text x="540" y="790" text-anchor="middle" font-family="Cormorant" font-weight="600" font-size="640" fill="#f5ecd6">S</text>
{drop(540, 205, 92)}
<path d="M430 262 C480 238 510 262 540 262 C570 262 600 238 650 262" fill="none" stroke="url(#gold)" stroke-width="6" stroke-linecap="round"/>
<line x1="400" y1="880" x2="680" y2="880" stroke="url(#gold)" stroke-width="4"/>
<text x="540" y="935" text-anchor="middle" font-family="Cormorant" font-weight="600" font-size="44" letter-spacing="14" fill="url(#gold)">DAILY</text>
""",
    "3_arapca_hat": f"""{RING}
{drop(540, 250, 110)}
<text x="540" y="625" text-anchor="middle" font-family="Amiri" font-weight="700" font-size="300" fill="url(#gold)" direction="rtl">سلسبيل</text>
<line x1="330" y1="775" x2="490" y2="775" stroke="url(#gold)" stroke-width="3"/>
<line x1="590" y1="775" x2="750" y2="775" stroke="url(#gold)" stroke-width="3"/>
<rect x="526" y="761" width="28" height="28" transform="rotate(45 540 775)" fill="none" stroke="url(#gold)" stroke-width="3"/>
<text x="540" y="880" text-anchor="middle" font-family="Cormorant" font-weight="600" font-size="72" letter-spacing="18" fill="#f5ecd6">SELSEBIL</text>
""",
    "4_mushaf_pinar": f"""{RING}
{drop(540, 360, 200, "url(#water)")}
<path d="M540 560 C470 515 375 510 290 535 V715 C375 692 470 698 540 745 Z" fill="#0e4430" stroke="url(#gold)" stroke-width="9" stroke-linejoin="round"/>
<path d="M540 560 C610 515 705 510 790 535 V715 C705 692 610 698 540 745 Z" fill="#0e4430" stroke="url(#gold)" stroke-width="9" stroke-linejoin="round"/>
<path d="M330 590 C390 572 450 575 505 600 M330 635 C390 617 450 620 505 645 M330 680 C390 662 450 665 505 690" stroke="url(#gold)" stroke-width="3" fill="none" opacity=".6"/>
<path d="M750 590 C690 572 630 575 575 600 M750 635 C690 617 630 620 575 645 M750 680 C690 662 630 665 575 690" stroke="url(#gold)" stroke-width="3" fill="none" opacity=".6"/>
{waves(810, 330, 750, 16, 6, 7)}
{waves(855, 380, 700, 12, 4, 5, .7)}
""",
    "5_yazi_logo": f"""{RING}
{drop(540, 300, 80)}
<path d="M410 360 C470 335 505 360 540 360 C575 360 610 335 670 360" fill="none" stroke="url(#gold)" stroke-width="6" stroke-linecap="round"/>
<text x="540" y="560" text-anchor="middle" font-family="Cormorant" font-weight="600" font-size="230" fill="#f5ecd6">Selsebil</text>
<line x1="200" y1="640" x2="390" y2="640" stroke="url(#gold)" stroke-width="3"/>
<line x1="690" y1="640" x2="880" y2="640" stroke="url(#gold)" stroke-width="3"/>
<text x="540" y="672" text-anchor="middle" font-family="Cormorant" font-style="italic" font-weight="600" font-size="120" fill="url(#gold)">Daily</text>
<rect x="524" y="744" width="32" height="32" transform="rotate(45 540 760)" fill="none" stroke="url(#gold)" stroke-width="4"/>
<circle cx="540" cy="760" r="6" fill="url(#gold)"/>
""",
}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 1080, "height": 1080})
        for name, body in LOGOS.items():
            doc = (f'<!doctype html><meta charset="utf-8"><style>{CSS}</style>'
                   f'<svg width="1080" height="1080" viewBox="0 0 1080 1080" xmlns="http://www.w3.org/2000/svg">{DEFS}{body}</svg>')
            tmp = OUT / "_tmp.html"
            tmp.write_text(doc, encoding="utf-8")
            pg.goto(tmp.as_uri(), wait_until="load")
            pg.evaluate("document.fonts.ready.then(() => true)")
            pg.wait_for_timeout(150)
            pg.screenshot(path=str(OUT / f"{name}.png"))
            print(name)
        (OUT / "_tmp.html").unlink(missing_ok=True)
        b.close()


if __name__ == "__main__":
    main()
