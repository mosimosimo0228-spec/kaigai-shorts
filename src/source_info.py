"""Wikimedia Commons のページ名から、台本の source 欄に入れる情報を表示する。

使い方: python src/source_info.py "File:xxx.webm"
"""
import json
import sys

from discover import plain
from web import get_json

title = sys.argv[1]
data = get_json("https://commons.wikimedia.org/w/api.php", {
    "action": "query", "format": "json", "titles": title, "prop": "videoinfo",
    "viprop": "url|size|extmetadata|derivatives"})
page = next(iter(data["query"]["pages"].values()))
info = page["videoinfo"][0]
meta = {k: plain(str(v.get("value"))) for k, v in info["extmetadata"].items()}
files = [d for d in info["derivatives"] if d.get("type", "").startswith("video/webm") and min(d["height"], d["width"]) <= 1080]
print(json.dumps({"id": f"commons-{page['pageid']}", "page": info["descriptionurl"], "author": meta.get("Artist"),
                  "license": meta.get("LicenseShortName"), "license_url": meta.get("LicenseUrl", ""),
                  "download": max(files, key=lambda d: d["height"])["src"], "description": meta.get("ImageDescription"),
                  "credit": meta.get("Credit"), "terms": meta.get("UsageTerms")}, ensure_ascii=False, indent=1))
