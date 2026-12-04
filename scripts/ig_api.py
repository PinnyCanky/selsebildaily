"""Instagram API yardımcıları. Token .env dosyasından okunur; asla ekrana yazdırılmaz.

  python scripts/ig_api.py check     # bağlantıyı test eder
"""
import os
import sys
from pathlib import Path

import requests
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


def cfg():
    token = os.getenv("IG_ACCESS_TOKEN", "").strip()
    user_id = os.getenv("IG_USER_ID", "").strip()
    ver = os.getenv("GRAPH_VERSION", "v23.0").strip()
    if not token:
        sys.exit("IG_ACCESS_TOKEN boş. .env dosyasına token'ı yapıştır.")
    # Instagram Login token'ları "IG" ile başlar -> graph.instagram.com; Facebook token'ları graph.facebook.com
    host = "https://graph.instagram.com" if token.startswith("IG") else "https://graph.facebook.com"
    return token, user_id, f"{host}/{ver}"


def api(method: str, path: str, **params):
    token, _, base = cfg()
    params["access_token"] = token
    url = f"{base}/{path.lstrip('/')}"
    if method.upper() == "POST":
        r = requests.post(url, data=params, timeout=120)  # uzun açıklamalar URL'ye sığmaz
    else:
        r = requests.request(method, url, params=params, timeout=60)
    try:
        data = r.json()
    except ValueError:
        data = {"raw": r.text[:300]}
    if r.status_code >= 400 or "error" in data:
        err = data.get("error", data)
        usage = r.headers.get("x-app-usage") or r.headers.get("x-business-use-case-usage") or ""
        code = f"(#{err.get('code')}) " if isinstance(err, dict) and err.get("code") else ""
        msg = err.get("message", err) if isinstance(err, dict) else err
        raise RuntimeError(f"API hatası ({r.status_code}): {code}{msg}" + (f" | kullanım: {usage[:200]}" if usage else ""))
    return data


def check():
    token, user_id, base = cfg()
    print(f"Sunucu: {base}  | token türü: {'Instagram Login' if token.startswith('IG') else 'Facebook'}")
    target = user_id or "me"
    if token.startswith("IG"):
        info = api("GET", "me", fields="user_id,username,account_type,media_count")
    else:
        info = api("GET", target, fields="id,username,name,media_count,followers_count")
    print("Bağlantı başarılı:", {k: v for k, v in info.items()})
    try:
        lim = api("GET", f"{user_id or 'me'}/content_publishing_limit", fields="config,quota_usage")
        print("Paylaşım kotası:", lim.get("data", lim))
    except RuntimeError as e:
        print("Kota bilgisi alınamadı:", e)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "check":
        check()
    else:
        print(__doc__)
