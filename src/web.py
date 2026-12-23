"""素材サイトへの通信はすべてここを通す。Wikimedia の Robot policy に合わせている。
https://wikitech.wikimedia.org/wiki/Robot_policy
同時接続1本 / 25Mbps未満 / 429 の Retry-After に従う / User-Agent に連絡先を書く
"""
import gzip
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request

MAX_BYTES_PER_SEC = 2_000_000   # 16Mbps
GAP = 1.0
_last = 0.0


def user_agent():
    contact = os.environ.get("BOT_CONTACT", "").strip()
    if not contact:
        raise SystemExit("環境変数 BOT_CONTACT に連絡先のURLを入れてください（素材サイトの規定で必須。GitHub上では自動で入ります）")
    return f"KaigaiShortsBot/0.1 ({contact})"


def _open(url, headers):
    global _last
    req = urllib.request.Request(url, headers={"User-Agent": user_agent(), **headers})
    for attempt in range(4):
        time.sleep(max(0, _last + GAP - time.monotonic()))
        try:
            return urllib.request.urlopen(req, timeout=60)
        except urllib.error.HTTPError as e:
            if e.code not in (429, 503) or attempt == 3:
                raise
            wait = e.headers.get("Retry-After", "")
            wait = int(wait) if wait.isdigit() else 15 * 2 ** attempt
            if wait > 300:
                raise
            time.sleep(wait)
        finally:
            _last = time.monotonic()


def get_json(url, params):
    with _open(url + "?" + urllib.parse.urlencode(params), {"Accept-Encoding": "gzip"}) as r:
        body = r.read()
        return json.loads(gzip.decompress(body) if r.headers.get("Content-Encoding") == "gzip" else body)


def download(url, path):
    part = path.with_suffix(".part")
    with _open(url, {}) as r, open(part, "wb") as f:
        start, done = time.monotonic(), 0
        while chunk := r.read(256 * 1024):
            f.write(chunk)
            done += len(chunk)
            time.sleep(max(0, done / MAX_BYTES_PER_SEC - (time.monotonic() - start)))
    part.replace(path)
