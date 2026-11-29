"""Ayet Reels videosu: yalnızca Arapça metin + tilavet sesi; okunan kelimenin altında ok ilerler.

Ses ve kelime zamanlamaları: Quran.com (Mishary Rashid Alafasy, murattal).
  python scripts/reel.py --ref 1:1            # output/preview/reel_001_001.mp4
"""
import argparse
import html
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

import requests

from render import AR_DIGITS, AR_PAUSE, ROOT, Renderer, find_ayah, load_data, page_html

RECITER_ID = 7
RECITER_NAME = "Mishary Rashid Alafasy"
AUDIO = ROOT / "data" / "audio"
FPS = 30
MIN_SEC = 3.2      # Instagram Reels en az 3 sn
TAIL_MS = 700      # ayet bitince kısa bekleme
BES_GAP_MS = 400   # besmele ile ayet arasındaki kısa sessizlik
FONT = (104, 58)   # Arapça yazı boyutu (max, min); min'de sığmazsa sayfalara bölünür

esc = html.escape

JS = """
window.setup = (maxFs, minFs) => {
  const t = document.getElementById('t'), fit = document.querySelector('.fit');
  let fs = maxFs; t.style.fontSize = fs + 'px';
  while (t.scrollHeight > fit.clientHeight && fs > minFs) { fs -= 2; t.style.fontSize = fs + 'px'; }
  const spans = [...t.querySelectorAll('span.tok')];
  const t0 = t.getBoundingClientRect().top;
  const tops = spans.map(s => Math.round(s.getBoundingClientRect().top - t0));
  const lines = [...new Set(tops)].sort((a, b) => a - b);
  const lh = parseFloat(getComputedStyle(t).lineHeight);
  const pageOfLine = {}; let page = 0, pageTop = lines[0];
  for (const L of lines) {
    if (L + lh - pageTop > fit.clientHeight) { page++; pageTop = L; }
    pageOfLine[L] = page;
  }
  window._spans = spans; window._pageOf = tops.map(tp => pageOfLine[tp]);
  return { fs, pages: page + 1 };
};
window.arrowAt = (el) => {
  const ar = document.getElementById('arrow');
  if (!el) { ar.style.display = 'none'; return; }
  const r = el.getBoundingClientRect();
  ar.style.display = 'block';
  ar.style.left = (r.left + r.width / 2 - 20) + 'px';
  ar.style.top = (r.bottom + 6) + 'px';
};
// wi >= 0: ayet kelimesi; wi === -1: ayet henüz başlamadı (ilk sayfa, tüm kelimeler soluk)
window.show = (wi) => {
  const spans = window._spans, pageOf = window._pageOf;
  document.querySelectorAll('.btok').forEach(s => s.classList.remove('cur', 'up'));
  let ti = spans.findIndex(s => s.dataset.i == String(wi));
  const p = ti >= 0 ? pageOf[ti] : (wi === -1 ? 0 : pageOf[pageOf.length - 1]);
  spans.forEach((s, k) => {
    s.style.display = pageOf[k] === p ? '' : 'none';
    if (s.dataset.i !== undefined) {
      const i = +s.dataset.i;
      s.classList.toggle('cur', i === wi);
      s.classList.toggle('up', wi === -1 || (wi >= 0 && i > wi));
    }
  });
  window.arrowAt(ti >= 0 ? spans[ti] : null);
};
// besmele okunurken: ayet soluk bekler, ok besmele kelimesinin altında
window.showB = (bi) => {
  window.show(-1);
  const b = [...document.querySelectorAll('.btok')];
  b.forEach((s, k) => { s.classList.toggle('cur', k === bi); s.classList.toggle('up', k > bi); });
  window.arrowAt(b[bi]);
};
"""


def ffmpeg() -> str:
    p = shutil.which("ffmpeg")
    if not p:
        raise RuntimeError("ffmpeg bulunamadı")
    return p


def check_loud(path: Path, what: str, min_db: float = -45.0) -> float:
    """Sesin gerçekten duyulabilir olduğunu doğrular; sessizse hata verir (sessiz Reels paylaşılmaz)."""
    r = subprocess.run([ffmpeg(), "-hide_banner", "-i", str(path), "-map", "0:a", "-af", "volumedetect",
                        "-f", "null", "-"], capture_output=True, text=True, encoding="utf-8", errors="replace")
    import re
    m = re.search(r"max_volume:\s*(-?[\d.]+) dB", r.stderr)
    if not m:
        raise RuntimeError(f"{what}: ses kanalı bulunamadı")
    db = float(m.group(1))
    if db < min_db:
        raise RuntimeError(f"{what}: ses sessiz görünüyor (en yüksek {db} dB)")
    return db


def chapter_info(surah: int) -> dict:
    AUDIO.mkdir(parents=True, exist_ok=True)
    p = AUDIO / f"timings_{surah:03d}.json"
    if not p.exists():
        r = requests.get(f"https://api.qurancdn.com/api/qdc/audio/reciters/{RECITER_ID}/audio_files",
                         params={"chapter": surah, "segments": "true"}, timeout=60)
        r.raise_for_status()
        p.write_text(json.dumps(r.json()["audio_files"][0], ensure_ascii=False), encoding="utf-8")
    return json.loads(p.read_text(encoding="utf-8"))


def chapter_audio(surah: int, info: dict) -> Path:
    p = AUDIO / f"{surah:03d}.mp3"
    if not p.exists():
        r = requests.get(info["audio_url"], timeout=300)
        r.raise_for_status()
        p.write_bytes(r.content)
    return p


def tokens(arabic: str) -> list[tuple[str, int | None]]:
    """(metin, kelime_no) listesi; vakıf işaretlerinin kelime numarası yoktur."""
    out, n = [], 0
    for tok in arabic.split():
        if all(c in AR_PAUSE for c in tok):
            out.append((tok, None))
        else:
            out.append((tok, n))
            n += 1
    return out


def word_starts(a: dict, info: dict) -> tuple[list[int], int, int, str]:
    """Her kelimenin ayet sesinin başından itibaren başlangıç ms'si; (starts, from_ms, to_ms, yöntem)."""
    vt = next(v for v in info["verse_timings"] if v["verse_key"] == f"{a['surah']}:{a['ayah']}")
    t_from, t_to = vt["timestamp_from"], vt["timestamp_to"]
    toks = tokens(a["arabic"])
    n = sum(1 for _, i in toks if i is not None)
    segs = {s[0]: s[1] for s in vt.get("segments", []) if len(s) == 3}
    if segs and max(segs) <= n and len(segs) >= n * 0.6:
        starts, last = [], 0
        for k in range(1, n + 1):
            if k in segs:
                last = max(last, segs[k] - t_from)
                starts.append(max(0, last))
            else:
                starts.append(None)
        # eksik kelimeleri komşular arasında doğrusal doldur
        dur = t_to - t_from
        for i, s in enumerate(starts):
            if s is None:
                prev = next((starts[j] for j in range(i - 1, -1, -1) if starts[j] is not None), 0)
                nxt = next(((j, starts[j]) for j in range(i + 1, n) if starts[j] is not None), (n, dur))
                starts[i] = prev + (nxt[1] - prev) // (nxt[0] - i + 1)
        return starts, t_from, t_to, "kelime zamanlaması"
    # yedek: harf sayısına göre eşit dağıt
    words = [t for t, i in toks if i is not None]
    total = sum(len(w) for w in words)
    starts, acc = [], 0
    for w in words:
        starts.append(int((t_to - t_from) * acc / total))
        acc += len(w)
    return starts, t_from, t_to, "eşit dağıtım"


def reel_html(a: dict, data: dict, theme: str) -> str:
    spans = []
    for tok, i in tokens(a["arabic"]):
        cls = "tok w" if i is not None else "tok pm"
        di = f' data-i="{i}"' if i is not None else ""
        spans.append(f'<span class="{cls}"{di}>{esc(tok)} </span>')
    spans.append(f'<span class="tok pm">۝{str(a["ayah"]).translate(AR_DIGITS)}</span>')
    bes = ""
    if a["besmele_header"]:
        btoks = "".join(f'<span class="btok">{esc(w)} </span>' for w in data["besmele"].split())
        bes = f'<div class="besmele">{btoks}</div>'
    body = (f'{bes}<div class="fit"><div class="content"><div class="arabic reel-text" id="t">{"".join(spans)}</div>'
            f'</div></div><div class="arrow" id="arrow"></div>'
            f'<div class="reciter">Kâri: <span>{RECITER_NAME}</span></div>')
    doc = page_html(theme, a, body, "story", "story reel")
    return doc.replace("</body>", f"<script>{JS}</script></body>")


BACKUP_AUDIO = [
    ("Quran.com ayet kaydı", "https://verses.quran.com/Alafasy/mp3/{s:03d}{a:03d}.mp3"),
    ("EveryAyah ayet kaydı", "https://everyayah.com/data/Alafasy_128kbps/{s:03d}{a:03d}.mp3"),
]


def probe_ms(path: Path) -> int:
    ffprobe = shutil.which("ffprobe") or ffmpeg().replace("ffmpeg", "ffprobe")
    r = subprocess.run([ffprobe, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                       capture_output=True, text=True, check=True)
    return int(float(r.stdout.strip()) * 1000)


def encode_audio(src: Path, dst: Path, start_ms: int | None = None, end_ms: int | None = None) -> int:
    """Sesi (gerekirse keserek) AAC'ye çevirir, sonuna kısa fade ekler, duyulabilir olduğunu doğrular; süreyi döner."""
    dur = (end_ms - start_ms) if start_ms is not None else probe_ms(src)
    # atrim + asetpts: zaman damgaları ayetin başından sıfırlanır; afade bu yüzden ayete göre doğru zamanda başlar
    trim = f"atrim=start={start_ms / 1000:.3f}:end={end_ms / 1000:.3f},asetpts=PTS-STARTPTS," if start_ms is not None else ""
    af = f"{trim}afade=t=out:st={max(0, dur / 1000 - 0.25):.3f}:d=0.25"
    subprocess.run([ffmpeg(), "-y", "-loglevel", "error", "-i", str(src), "-af", af,
                    "-c:a", "aac", "-b:a", "160k", str(dst)], check=True)
    check_loud(dst, "ayet sesi")
    return dur


def even_starts(a: dict, dur: int) -> list[int]:
    words = [t for t, i in tokens(a["arabic"]) if i is not None]
    total = sum(len(w) for w in words)
    starts, acc = [], 0
    for w in words:
        starts.append(int(dur * acc / total))
        acc += len(w)
    return starts


def get_audio(a: dict, td: Path) -> dict:
    """Sesi sırayla dener: sure kaydı -> sure kaydını yeniden indir -> Quran.com ayet kaydı -> EveryAyah ayet kaydı.
    Hiçbiri olmazsa ses=None döner (video sessiz üretilir ama yine paylaşılır)."""
    errors: list[str] = []
    aud = td / "a.m4a"
    base = None  # sure kaydının kelime zamanlaması (yedek kayıtlarda oranlanarak kullanılır)
    for attempt in ("sure kaydı", "sure kaydı (yeniden indirildi)"):
        try:
            if attempt.endswith("indirildi)"):
                for p in (AUDIO / f"{a['surah']:03d}.mp3", AUDIO / f"timings_{a['surah']:03d}.json"):
                    p.unlink(missing_ok=True)
            info = chapter_info(a["surah"])
            starts, t_from, t_to, method = word_starts(a, info)
            base = (starts, t_to - t_from, method)
            mp3 = chapter_audio(a["surah"], info)
            dur = encode_audio(mp3, aud, t_from, t_to)
            return {"path": aud, "starts": starts, "ms": dur, "source": attempt, "timing": method, "errors": errors}
        except Exception as e:  # noqa: BLE001
            errors.append(f"{attempt}: {str(e)[:150]}")
    for name, tpl in BACKUP_AUDIO:
        try:
            src = td / "backup.mp3"
            r = requests.get(tpl.format(s=a["surah"], a=a["ayah"]), timeout=120)
            r.raise_for_status()
            src.write_bytes(r.content)
            dur = encode_audio(src, aud)
            if base:  # aynı kâri: sure kaydındaki kelime zamanlarını yeni süreye oranla
                starts = [int(s * dur / base[1]) for s in base[0]]
                method = base[2] + " (oranlandı)"
            else:
                starts, method = even_starts(a, dur), "eşit dağıtım"
            return {"path": aud, "starts": starts, "ms": dur, "source": name, "timing": method, "errors": errors}
        except Exception as e:  # noqa: BLE001
            errors.append(f"{name}: {str(e)[:150]}")
    # Son çare: sessiz video
    if base:
        starts, dur, method = base
    else:
        dur = max(int(MIN_SEC * 1000), 700 * len(even_starts(a, 1)))
        starts, method = even_starts(a, dur), "eşit dağıtım"
    return {"path": None, "starts": starts, "ms": dur, "source": "yok (sessiz)", "timing": method, "errors": errors}


def make_reel(a: dict, data: dict, theme: str, out: Path, page) -> dict:
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        # 1) sesi bul (yedekli)
        au = get_audio(a, td)
        aud, starts, audio_ms, method = au["path"], au["starts"], au["ms"], au["timing"]
        if au["errors"]:
            print("UYARI: ses denemeleri:", " | ".join(au["errors"]))
        # 1b) videoda besmele yazıyorsa besmele sesini de başa ekle (Fâtiha 1 = besmele kaydı)
        bes_info, offset = None, 0
        if a["besmele_header"] and aud:
            bd = td / "bes"
            bd.mkdir()
            ba = get_audio(data["ayahs"][0], bd)
            if ba["path"]:
                both = td / "ab.m4a"
                norm = "aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo"
                subprocess.run([ffmpeg(), "-y", "-loglevel", "error", "-i", str(ba["path"]), "-i", str(aud),
                                "-filter_complex",
                                f"[0:a]{norm},apad=pad_dur={BES_GAP_MS / 1000}[b];[1:a]{norm}[v];[b][v]concat=n=2:v=0:a=1",
                                "-c:a", "aac", "-b:a", "160k", str(both)], check=True)
                check_loud(both, "besmele + ayet sesi")
                offset = ba["ms"] + BES_GAP_MS
                bes_info = {"source": ba["source"], "ms": ba["ms"], "starts": ba["starts"]}
                aud = both
            else:
                print("UYARI: besmele sesi bulunamadı, yalnızca ayet sesi kullanılacak")
        total_ms = max(offset + audio_ms + TAIL_MS, int(MIN_SEC * 1000))
        # 2) her kelime için bir kare: (js durumu, başlangıç ms)
        states = []
        if bes_info:
            states += [(f"window.showB({k})", s) for k, s in enumerate(bes_info["starts"])]
        states += [(f"window.show({i})", offset + s) for i, s in enumerate(starts)]
        html_p = td / "reel.html"
        html_p.write_text(reel_html(a, data, theme), encoding="utf-8")
        page.set_viewport_size({"width": 1080, "height": 1920})
        try:
            page.goto(html_p.as_uri(), wait_until="load")
            page.evaluate("Promise.all([...document.fonts].map(f => f.load())).then(() => document.fonts.ready).then(() => true)")
            layout = page.evaluate(f"window.setup({FONT[0]}, {FONT[1]})")
            frames = []
            for k, (js, s) in enumerate(states):
                page.evaluate(js)
                f = td / f"f{k:04d}.png"
                page.screenshot(path=str(f))
                end = states[k + 1][1] if k + 1 < len(states) else total_ms
                frames.append((f, max(1, end - (s if k else 0))))
        finally:
            page.set_viewport_size({"width": 1080, "height": 1350})
        # 3) kareler + ses -> mp4
        lst = td / "list.txt"
        lines = []
        for f, d in frames:
            lines += [f"file '{f.as_posix()}'", f"duration {d / 1000:.3f}"]
        lines.append(f"file '{frames[-1][0].as_posix()}'")
        lst.write_text("\n".join(lines), encoding="utf-8")
        # ses yoksa sessiz bir ses kanalı eklenir (Instagram'ın videoyu sorunsuz işlemesi için)
        audio_in = ["-i", str(aud)] if aud else ["-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo"]
        subprocess.run([ffmpeg(), "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst),
                        *audio_in, "-map", "0:v", "-map", "1:a", "-af", "apad",
                        "-vf", f"fps={FPS},format=yuv420p", "-c:v", "libx264", "-preset", "medium", "-crf", "20",
                        "-profile:v", "high", "-c:a", "aac", "-b:a", "160k", "-t", f"{total_ms / 1000:.3f}",
                        "-movflags", "+faststart", str(out)], check=True)
    max_db = check_loud(out, "Reels videosu") if aud else None
    return {"audio": au["source"], "audio_errors": au["errors"], "max_volume_db": max_db, "file": out.name,
            "besmele_audio": bes_info["source"] if bes_info else None,
            "duration_ms": total_ms, "words": len(starts), "pages": layout["pages"],
            "font_px": layout["fs"], "timing": method, "reciter": RECITER_NAME if aud else None}


def reel_caption(a: dict) -> str:
    from make_post import BASE_TAGS, tagify, TOTAL
    head = (f"🎧 {a['surah_tr']} Suresi, {a['ayah']}. ayet ({a['surah']}:{a['ayah']})\n"
            f"Kâri: {RECITER_NAME} · Ayet {a['id']}/{TOTAL}")
    tags = " ".join("#" + t for t in BASE_TAGS + ["reels", "kuranreels", "tilavet", tagify(a["surah_tr"]) + "suresi"])
    foot = "Mealler (Diyanet, Elmalılı, S. Ateş, A. Bulaç) günün gönderisinde."
    full = f"{head}\n\n﴿ {a['arabic']} ﴾\n🔸 Okunuşu: {a['okunus']}\n\n{foot}\n\n{tags}"
    if len(full) <= 2200:
        return full
    return f"{head}\n\n🔸 Okunuşu: {a['okunus']}\n\n{foot}\n\n{tags}" if len(a["okunus"]) < 1500 else f"{head}\n\n{foot}\n\n{tags}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ref", required=True)
    ap.add_argument("--out", default=str(ROOT / "output" / "preview"))
    args = ap.parse_args()
    data = load_data()
    s, n = map(int, args.ref.split(":"))
    a = find_ayah(data, (s, n))
    out = Path(args.out).resolve() / f"reel_{s:03d}_{n:03d}.mp4"
    with Renderer() as r:
        info = make_reel(a, data, "modern", out, r.page)
    print(json.dumps(info, ensure_ascii=False), "->", out)


if __name__ == "__main__":
    main()
