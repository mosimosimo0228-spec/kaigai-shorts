"""まだ動画になっていない台本と、書き出した後に直された台本をすべて書き出し、GitHub Releases で公開して data/ready/<名前>.json を残す。"""
import hashlib
import json
import os
import pathlib
import re
import shutil
import subprocess

import render
from post_text import build

ROOT = render.ROOT


def fingerprint(path):
    """台本の中身を表す値。改行や並びの違いでは変わらない。"""
    return hashlib.sha256(json.dumps(json.loads(path.read_text("utf-8")), sort_keys=True).encode()).hexdigest()[:16]


def is_done(path, ready):
    info = ready / f"{path.stem}.json"
    return info.exists() and json.loads(info.read_text("utf-8")).get("script") == fingerprint(path)


def main():
    repo = os.environ["GITHUB_REPOSITORY"]
    cfg = json.loads((ROOT / "config.json").read_text("utf-8"))
    ready = ROOT / "data/ready"
    ready.mkdir(parents=True, exist_ok=True)
    used_path = ROOT / "data/used.json"
    used = json.loads(used_path.read_text("utf-8")) if used_path.exists() else []
    failed = []
    for path in sorted((ROOT / "scripts").glob("*.json")):
        name = path.stem
        if not re.fullmatch(r"[a-z0-9-]{1,60}", name):
            failed.append(f"{name}: ファイル名は英小文字・数字・ハイフンだけにしてください")
            continue
        try:
            if is_done(path, ready):
                continue
            render.main(path)
        except (SystemExit, Exception) as e:
            failed.append(f"{name}: {e}")
            continue
        script = json.loads(path.read_text("utf-8"))
        tag = f"video-{name}"
        exists = subprocess.run(["gh", "release", "view", tag], cwd=ROOT, capture_output=True).returncode == 0
        subprocess.run(["gh", "release", "upload", tag, f"out/{name}.mp4", "--clobber"] if exists else
                       ["gh", "release", "create", tag, f"out/{name}.mp4", "--title", name, "--notes", script["source"]["page"]],
                       check=True, cwd=ROOT)
        shutil.copy(ROOT / f"out/{name}.jpg", ready / f"{name}.jpg")
        info = build(script, render.voice_of(cfg, script)["credit"])
        info["video_url"] = f"https://github.com/{repo}/releases/download/video-{name}/{name}.mp4"
        info["script"] = fingerprint(path)
        (ready / f"{name}.json").write_text(json.dumps(info, ensure_ascii=False, indent=1), "utf-8")
        if not any(u["script"] == name for u in used):
            used.append({"id": script["source"]["id"], "script": name})
        used_path.write_text(json.dumps(used, ensure_ascii=False, indent=1), "utf-8")
    (ready / "errors.txt").write_text("\n".join(failed), "utf-8")
    print("\n".join(failed) or "完了")


if __name__ == "__main__":
    main()
