"""素材候補を探して data/candidates.json に書き出す。

自動で使うのは、改変と商用利用が許可されたライセンスの動画だけ。
YOUTUBE_API_KEY があれば、海外で伸びているショートも data/watchlist.json に
リストアップする（許可を取る相手を探すためのリストで、ダウンロードはしない）。
"""
import datetime as dt
import html
import json
import os
import pathlib
import re
import urllib.error

from web import get_json

ROOT = pathlib.Path(__file__).resolve().parent.parent


def load(path, default):
    p = ROOT / path
    return json.loads(p.read_text("utf-8")) if p.exists() else default


def save(path, value):
    (ROOT / path).parent.mkdir(parents=True, exist_ok=True)
    (ROOT / path).write_text(json.dumps(value, ensure_ascii=False, indent=1), "utf-8")


def plain(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def license_ok(name, allowed):
    n = re.sub(r"[-_\s]+", " ", (name or "").lower()).strip()
    if re.search(r"\b(sa|nc|nd)\b", n):  # 継承・非営利・改変禁止は使わない
        return False
    return any(n == a or n.startswith(a + " ") for a in allowed)


def commons_query(genre, q, limit):
    data = get_json("https://commons.wikimedia.org/w/api.php", {
        "action": "query", "format": "json", "generator": "search",
        "gsrnamespace": 6, "gsrsearch": f"filetype:video {q}", "gsrlimit": limit,
        "prop": "videoinfo", "viprop": "url|size|mime|extmetadata|derivatives",
        "viextmetadatafilter": "LicenseShortName|LicenseUrl|Artist|ImageDescription|DateTimeOriginal",
    })
    # 200番で返ってくるエラーや空の返事を「0件」と取り違えない（本当に0件なら batchcomplete が付く）
    if "error" in data or ("query" not in data and "batchcomplete" not in data):
        raise urllib.error.URLError(str(data.get("error", "空の応答"))[:200])
    out = []
    for page in data.get("query", {}).get("pages", {}).values():
        info = (page.get("videoinfo") or [None])[0]
        if not info:
            continue
        meta = {k: plain(str(v.get("value"))) for k, v in info.get("extmetadata", {}).items()}
        files = [d for d in info.get("derivatives", []) if d.get("type", "").startswith("video/webm")]
        if info.get("mime", "").startswith("video/"):
            files.append({"src": info["url"], "height": info["height"], "width": info["width"]})   # 縦動画は元の版がいちばん鮮明
        files = [d for d in files if 480 <= min(d.get("height") or 0, d.get("width") or 0) <= 1080]
        if not files:
            continue
        files.sort(key=lambda d: d["height"])
        out.append({
            "id": f"commons-{page['pageid']}", "genre": genre, "query": q,
            "title": page["title"].removeprefix("File:"),
            "description": meta.get("ImageDescription", "")[:600],
            "author": meta.get("Artist", "")[:120], "date": meta.get("DateTimeOriginal", "")[:20],
            "license": meta.get("LicenseShortName", ""), "license_url": meta.get("LicenseUrl", ""),
            "page": info["descriptionurl"], "download": files[-1]["src"], "preview": files[0]["src"],
            "duration": float(info.get("duration") or 0),
            "width": info["width"], "height": info["height"],
        })
    return out


def todays_queries(cfg, day):
    """ジャンルごとに検索語を日替わりの順番で並べる。毎日ちがう素材に出会うため。"""
    out = {}
    for genre, qs in cfg["queries"].items():
        start = day * cfg["queries_per_genre"] % len(qs)
        out[genre] = qs[start:] + qs[:start]
    return out


def usable(c, cfg, skip):
    return (c["id"] not in skip and license_ok(c["license"], cfg["allowed_licenses"])
            and cfg["min_seconds"] <= c["duration"] <= cfg["max_seconds"]
            and min(c["height"], c["width"]) >= cfg["min_height"])


def collect(cfg, day, skip, search=commons_query):
    """使える動画を集める。少ないジャンルは、上限まで次の検索語も試す。"""
    found, total, tried, failed = {}, 0, 0, 0
    for genre, qs in todays_queries(cfg, day).items():
        hits = 0
        for n, q in enumerate(qs[:cfg["max_queries_per_genre"]]):
            if n >= cfg["queries_per_genre"] and hits >= cfg["min_hits_per_genre"]:
                break
            tried += 1
            try:
                items = search(genre, q, cfg["per_query"])
            except (urllib.error.URLError, TimeoutError) as e:
                failed += 1
                print(f"検索失敗: {q}: {e}")
                continue
            total += len(items)
            before = hits
            for c in items:
                if c["id"] not in found and usable(c, cfg, skip):
                    found[c["id"]] = {**c, "score": score(c)}
                    hits += 1
            print(f"  {q}: 検索 {len(items)} 件 / 使用可能 {hits - before} 件")
        print(f"{genre}: 使用可能 {hits} 件")
    if failed == tried:
        raise SystemExit("すべての検索に失敗しました")
    return list(found.values()), total


def score(c):
    s = 3 if c["height"] >= c["width"] else 0
    s += min(c["height"], 1080) / 540
    s += 2 if 12 <= c["duration"] <= 90 else 0
    s += min(len(c["description"]), 300) / 150  # 説明が詳しいほど、正確な解説を書ける
    return round(s, 2)


def shortlist(items, size):
    """ジャンルと検索語が偏らないように、上から順番に選ぶ。"""
    groups = {}
    for c in sorted(items, key=lambda c: -c["score"]):
        groups.setdefault((c["genre"], c["query"]), []).append(c)
    day = dt.date.today().toordinal()
    keys = sorted(groups)
    keys = keys[day % len(keys):] + keys[:day % len(keys)] if keys else []
    by_genre = {}
    for k in keys:
        by_genre.setdefault(k[0], []).append(k)
    out, depth = [], 0
    while len(out) < size and depth < size * 4:
        for ks in by_genre.values():
            k = ks[depth % len(ks)]
            i = depth // len(ks)
            if i < len(groups[k]) and len(out) < size:
                out.append(groups[k][i])
        depth += 1
    return out


def watchlist(key):
    since = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=7)).strftime("%Y-%m-%dT%H:%M:%SZ")
    api = "https://www.googleapis.com/youtube/v3/"
    ids = []
    for q in ["funny moments #shorts", "unexpected #shorts", "culture shock #shorts", "amazing skill #shorts"]:
        r = get_json(api + "search", {"key": key, "part": "id", "type": "video", "q": q, "order": "viewCount",
                                      "videoDuration": "short", "publishedAfter": since,
                                      "relevanceLanguage": "en", "maxResults": 25})
        ids += [i["id"]["videoId"] for i in r.get("items", [])]
    ids, out = list(dict.fromkeys(ids)), []
    for n in range(0, len(ids), 50):
        r = get_json(api + "videos", {"key": key, "part": "snippet,statistics,status,contentDetails",
                                      "id": ",".join(ids[n:n + 50])})
        for v in r.get("items", []):
            age = dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(v["snippet"]["publishedAt"])
            views = int(v["statistics"].get("viewCount", 0))
            out.append({"url": "https://www.youtube.com/shorts/" + v["id"], "title": v["snippet"]["title"],
                        "channel": v["snippet"]["channelTitle"], "views": views,
                        "views_per_hour": round(views / max(1, age.total_seconds() / 3600)),
                        "license": v["status"].get("license"), "permission": "未確認"})
    return sorted(out, key=lambda v: -v["views_per_hour"])[:40]


def main():
    cfg = load("config.json", {})
    used = {u["id"] for u in load("data/used.json", [])}
    found, total = collect(cfg, dt.date.today().toordinal(), used)
    picks = shortlist(found, cfg["shortlist_size"])
    save("data/candidates.json", {"date": dt.date.today().isoformat(), "found": total,
                                  "usable": len(found), "items": picks})
    print(f"検索 {total} 件 / 使用可能 {len(found)} 件 / 候補 {len(picks)} 件")
    if os.environ.get("YOUTUBE_API_KEY"):
        old = {v["url"]: v["permission"] for v in load("data/watchlist.json", [])}
        items = watchlist(os.environ["YOUTUBE_API_KEY"])
        for v in items:
            v["permission"] = old.get(v["url"], "未確認")
        save("data/watchlist.json", items)
        print(f"許可を取る候補 {len(items)} 件")


if __name__ == "__main__":
    main()
