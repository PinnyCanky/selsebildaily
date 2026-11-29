"""Günlük iş: sıradaki ayeti üret -> görselleri GitHub'a yükle -> Instagram'da carousel paylaş -> sırayı ilerlet.

  python scripts/daily.py              # tam akış
  python scripts/daily.py --dry-run    # yalnızca üret (paylaşma, git'e gönderme)

Aynı ayet iki kez paylaşılmaz: media/<klasör>/meta.json içinde "published" tutulur.
Paylaşım başarısız olursa sıra ilerlemez; bir sonraki çalıştırma aynı ayeti tekrar dener.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
from make_post import caption, read_state, STATE  # noqa: E402
from render import ROOT, Renderer, load_data, render_ayah, render_story  # noqa: E402
import ig_api  # noqa: E402
from reel import make_reel, reel_caption  # noqa: E402

MEDIA = ROOT / "media"
MAX_CAROUSEL = 10  # Instagram API carousel sınırı


def git(*args, check=True) -> str:
    r = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
    if check and r.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} başarısız: {r.stderr.strip()}")
    return r.stdout.strip()


def commit_push(paths: list[str], msg: str):
    git("add", *paths)
    if git("status", "--porcelain", *paths):
        git("commit", "-m", msg)
    git("push")


def repo_slug() -> str:
    slug = os.getenv("GITHUB_REPOSITORY")
    if slug:
        return slug
    url = git("remote", "get-url", "origin")
    m = re.search(r"github\.com[:/](.+?)(?:\.git)?$", url)
    if not m:
        raise RuntimeError(f"GitHub deposu bulunamadı: {url}")
    return m.group(1)


def wait_public(url: str, timeout=120):
    end = time.time() + timeout
    while time.time() < end:
        try:
            r = requests.head(url, timeout=20, allow_redirects=True)
            if r.status_code == 200:
                return
        except requests.RequestException:
            pass
        time.sleep(5)
    raise RuntimeError(f"Görsel herkese açık değil: {url}")


def publish_carousel(user_id: str, urls: list[str], text: str) -> str:
    children = []
    for u in urls:
        c = ig_api.api("POST", f"{user_id}/media", image_url=u, is_carousel_item="true")
        children.append(c["id"])
    box = ig_api.api("POST", f"{user_id}/media", media_type="CAROUSEL",
                     children=",".join(children), caption=text)
    return finish(user_id, box["id"])


def finish(user_id: str, container_id: str) -> str:
    """Konteyner hazır olana kadar bekler ve yayınlar."""
    for _ in range(60):
        st = ig_api.api("GET", container_id, fields="status_code").get("status_code")
        if st == "FINISHED":
            break
        if st in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"Medya hazırlanamadı: {st}")
        time.sleep(5)
    else:
        raise RuntimeError("Medya hazırlama zaman aşımı")
    pub = ig_api.api("POST", f"{user_id}/media_publish", creation_id=container_id)
    return pub["id"]


def publish_reel(user_id: str, url: str, text: str, share_to_feed: bool = False) -> str:
    box = ig_api.api("POST", f"{user_id}/media", media_type="REELS", video_url=url, caption=text,
                     share_to_feed="true" if share_to_feed else "false")
    return finish(user_id, box["id"])


def publish_story(user_id: str, url: str) -> str:
    box = ig_api.api("POST", f"{user_id}/media", media_type="STORIES", image_url=url)
    return finish(user_id, box["id"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    state = read_state()
    data = load_data()
    id_ = state["next_id"]
    if id_ > 6236:
        print("Tüm ayetler paylaşıldı. Elhamdülillah.")
        return
    a = data["ayahs"][id_ - 1]
    folder = MEDIA / f"{id_:04d}_{a['surah']:03d}-{a['ayah']:03d}"
    meta_p = folder / "meta.json"
    meta = json.loads(meta_p.read_text(encoding="utf-8")) if meta_p.exists() else {}

    if meta.get("published"):
        print(f"{id_} zaten paylaşılmış; sıra ilerletiliyor.")
    else:
        want_story = state.get("story", True)
        need_story = want_story and not meta.get("stories")
        want_reel = state.get("reel", True)
        need_reel = want_reel and not meta.get("reel")
        if not meta.get("slides") or need_story or need_reel:
            theme = state.get("theme", "modern")
            with Renderer() as r:
                if not meta.get("slides"):
                    paths = render_ayah(a, data, theme, folder, r.page)
                    meta = {"id": id_, "ref": f"{a['surah']}:{a['ayah']}", "slides": [p.name for p in paths], "published": False}
                    (folder / "caption.txt").write_text(caption(a, data), encoding="utf-8")
                if need_story:
                    meta["stories"] = [p.name for p in render_story(a, data, theme, folder / "story.jpg", r.page)]
                if need_reel:
                    try:
                        meta["reel"] = make_reel(a, data, theme, folder / "reel.mp4", r.page)
                    except Exception as e:  # noqa: BLE001  (video üretilemezse post yine paylaşılır)
                        meta["reel_error"] = str(e)[:300]
                        print("UYARI: Reels videosu üretilemedi:", e)
            meta_p.write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
        reel_info = (f", Reels {meta['reel']['duration_ms'] / 1000:.1f} sn (ses: {meta['reel'].get('audio', '?')})"
                     if meta.get("reel") else "")
        print(f"{id_} ({meta['ref']}): {len(meta['slides'])} slayt, {len(meta.get('stories', []))} hikâye karesi{reel_info}")
        if args.dry_run:
            print("Deneme modu: paylaşılmadı ->", folder)
            return

        rel = folder.relative_to(ROOT).as_posix()
        commit_push([rel], f"Görseller: {meta['ref']}")
        sha = git("rev-parse", "HEAD")
        base = f"https://raw.githubusercontent.com/{repo_slug()}/{sha}/{rel}"
        urls = [f"{base}/{s}" for s in meta["slides"]]
        wait_public(urls[0])

        _, user_id, _ = ig_api.cfg()
        text = (folder / "caption.txt").read_text(encoding="utf-8")
        n_groups = -(-len(urls) // MAX_CAROUSEL)  # yukarı yuvarla; gruplar eşit dağıtılır (tek slaytlık grup kalmaz)
        size = -(-len(urls) // n_groups)
        groups = [urls[i:i + size] for i in range(0, len(urls), size)]
        media_ids = meta.get("media_ids", [])
        for gi, g in enumerate(groups):
            if gi < len(media_ids):
                continue  # bu parça önceki denemede paylaşılmış
            t = text if len(groups) == 1 else f"({gi + 1}/{len(groups)}) {text}"
            media_ids.append(publish_carousel(user_id, g, t))
            meta["media_ids"] = media_ids
            meta_p.write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
        meta["published"] = True
        meta["published_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
        try:
            meta["permalink"] = ig_api.api("GET", media_ids[0], fields="permalink").get("permalink")
        except RuntimeError:
            pass
        meta_p.write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
        print("Paylaşıldı:", meta.get("permalink", media_ids))

        # Hikâye: post paylaşıldıktan sonra; başarısız olursa post etkilenmez, sıra yine ilerler
        if want_story and meta.get("stories"):
            story_ids = meta.get("story_ids", [])
            try:
                for i, name in enumerate(meta["stories"]):
                    if i < len(story_ids):
                        continue  # önceki denemede paylaşılmış
                    story_ids.append(publish_story(user_id, f"{base}/{name}"))
                    meta["story_ids"] = story_ids
                print(f"Hikâye paylaşıldı: {len(story_ids)} kare")
            except Exception as e:  # noqa: BLE001
                meta["story_error"] = str(e)[:300]
                print("UYARI: hikâye paylaşılamadı:", e)
            meta_p.write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")

        # Reels: yalnızca Arapça + tilavet; başarısız olursa post etkilenmez
        if want_reel and meta.get("reel") and not meta.get("reel_id"):
            try:
                meta["reel_id"] = publish_reel(user_id, f"{base}/{meta['reel']['file']}", reel_caption(a))
                print("Reels paylaşıldı:", meta["reel_id"])
            except Exception as e:  # noqa: BLE001
                meta["reel_error"] = str(e)[:300]
                print("UYARI: Reels paylaşılamadı:", e)
            meta_p.write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")

    state["next_id"] = id_ + 1
    STATE.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
    commit_push([folder.relative_to(ROOT).as_posix(), "state.json"], f"Paylaşıldı: {a['surah']}:{a['ayah']}")


if __name__ == "__main__":
    main()
