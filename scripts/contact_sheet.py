"""Birden fazla görseli etiketli bir karşılaştırma sayfasında birleştirir.

  python scripts/contact_sheet.py out.png "Etiket A=yol/a.png" "Etiket B=yol/b.png" --cols 2 --w 540
"""
import argparse
import html
from pathlib import Path

from playwright.sync_api import sync_playwright


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("items", nargs="+")
    ap.add_argument("--cols", type=int, default=2)
    ap.add_argument("--w", type=int, default=540)
    ap.add_argument("--round", action="store_true", help="görselleri daire kırp (profil foto önizlemesi)")
    args = ap.parse_args()
    cells = []
    for it in args.items:
        label, path = it.split("=", 1)
        uri = Path(path).resolve().as_uri()
        cells.append(f'<figure><img src="{uri}"><figcaption>{html.escape(label)}</figcaption></figure>')
    radius = "50%" if args.round else "6px"
    doc = f"""<!doctype html><meta charset="utf-8"><style>
body{{margin:0;padding:24px;background:#e9e6df;font:600 22px system-ui,sans-serif;color:#222}}
.g{{display:grid;grid-template-columns:repeat({args.cols},{args.w}px);gap:24px}}
figure{{margin:0}} img{{width:{args.w}px;display:block;border-radius:{radius};box-shadow:0 2px 10px rgba(0,0,0,.15)}}
figcaption{{margin-top:10px;text-align:center}}</style><div class="g">{''.join(cells)}</div>"""
    tmp = Path(args.out).resolve().with_suffix(".html")
    tmp.write_text(doc, encoding="utf-8")
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": args.cols * (args.w + 24) + 24, "height": 400})
        pg.goto(tmp.as_uri(), wait_until="load")
        pg.screenshot(path=args.out, full_page=True)
        b.close()
    tmp.unlink()
    print(args.out)


if __name__ == "__main__":
    main()
