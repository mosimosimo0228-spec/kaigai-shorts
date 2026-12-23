"""候補動画をダウンロードし、時刻つきの一覧画像 data/sheets/<id>.jpg を作る。台本担当のAIはこの画像を見て書く。"""
import json
import pathlib
import subprocess
import tempfile

from PIL import Image, ImageDraw, ImageFont

from web import download

ROOT = pathlib.Path(__file__).resolve().parent.parent
COLS, ROWS, TILE = 6, 5, 320


def sheet(video, seconds, out, tmp):
    n = COLS * ROWS
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(video), "-vf", f"fps={n / seconds:.6f}:round=up,scale={TILE}:{TILE}:force_original_aspect_ratio=decrease",
                    "-frames:v", str(n), str(tmp / "f%03d.jpg")], check=True)
    canvas = Image.new("RGB", (COLS * TILE, ROWS * TILE))
    draw, f = ImageDraw.Draw(canvas), ImageFont.load_default(30)
    for i, p in enumerate(sorted(tmp.glob("f*.jpg"))[:n]):
        x, y = i % COLS * TILE, i // COLS * TILE
        canvas.paste(Image.open(p), (x, y))
        draw.text((x + 6, y + 4), f"{i * seconds / n:.1f}s", font=f, fill="yellow", stroke_width=3, stroke_fill="black")
    canvas.save(out, quality=78)


def main():
    path = ROOT / "data/candidates.json"
    data = json.loads(path.read_text("utf-8"))
    sheets = ROOT / "data/sheets"
    sheets.mkdir(parents=True, exist_ok=True)
    for old in sheets.glob("*.jpg"):
        old.unlink()
    ready = []
    for c in data["items"]:
        with tempfile.TemporaryDirectory() as t:
            tmp = pathlib.Path(t)
            try:
                download(c["preview"], tmp / "v.webm")   # 確認用なので小さい版で十分
                sheet(tmp / "v.webm", c["duration"], sheets / f"{c['id']}.jpg", tmp)
                ready.append(c)
            except (OSError, subprocess.CalledProcessError) as e:
                print(f"取得できず除外: {c['title']}: {e}")
    if not ready:
        raise SystemExit("使える候補がありません")
    data["items"] = ready
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1), "utf-8")
    print(f"一覧画像 {len(ready)} 件")


if __name__ == "__main__":
    main()
