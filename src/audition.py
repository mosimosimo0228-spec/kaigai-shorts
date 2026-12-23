"""VOICEVOXの全員に同じセリフを読ませ、声の高さが目標に近い順に並べる。

使い方: python src/audition.py 190     (目標の高さHz)
結果は out/voices/ と out/voices/ranking.json
"""
import io
import json
import pathlib
import sys
import urllib.request
import wave
from concurrent.futures import ThreadPoolExecutor

import numpy as np

import tts

ROOT = pathlib.Path(__file__).resolve().parent.parent
LINE = "拾ったのは人ではなく、まさかのグリズリー。しかも電池が残っていて、池の中で自撮りが始まってしまう。"
PLAIN = ("ノーマル", "ふつう", "普通", "平静", "人間ver.")


def pitch(x, rate):
    """有声部分の声の高さ(Hz)の中央値と、ばらつき(10〜90%)。"""
    step = rate // 8000
    y = x[:len(x) // step * step].reshape(-1, step).mean(1)
    fs, size, out = rate / step, 400, []
    lags = np.arange(int(fs / 400), int(fs / 70) + 1)
    for p in range(0, len(y) - size * 2, 200):
        a = y[p:p + size]
        if np.mean(a**2) < 1e-4:
            continue
        c = np.array([np.dot(a, y[p + k:p + k + size]) / (np.linalg.norm(a) * np.linalg.norm(y[p + k:p + k + size]) + 1e-9) for k in lags])
        if c.max() > 0.75:
            out.append(fs / lags[np.flatnonzero(c > c.max() * 0.93)[0]])
    return [round(float(v)) for v in np.percentile(out, (50, 10, 90))] if out else [0, 0, 0]


def main(target):
    out = ROOT / "out/voices"
    out.mkdir(parents=True, exist_ok=True)
    speakers = json.load(urllib.request.urlopen(tts.HOST + "/speakers", timeout=30))
    chosen, rows = [], []
    for sp in speakers:
        talk = [s for s in sp["styles"] if s.get("type", "talk") in ("talk", "streaming_talk")]   # 歌用は除く
        style = next((s for s in talk if s["name"] in PLAIN), talk[0] if talk else None)
        if style:
            chosen.append((sp, style, out / f"{style['id']}.wav"))
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(lambda c: c[2].exists() or tts.speak(LINE, c[2], {"speaker": c[1]["id"], "speed": 1.25, "pitch": 0, "intonation": 1.2}, "voicevox"), chosen))
    for sp, style, path in chosen:
        with wave.open(io.BytesIO(path.read_bytes())) as w:
            rate, ch = w.getframerate(), w.getnchannels()
            x = np.frombuffer(w.readframes(w.getnframes()), "<i2").reshape(-1, ch).mean(1) / 32768
        mid, low, high = pitch(x, rate)
        rows.append({"name": sp["name"], "style": style["name"], "id": style["id"], "hz": mid, "range": [low, high],
                     "seconds": round(len(x) / rate, 1), "distance": round(abs(12 * np.log2(mid / target)), 2) if mid else 99})
    rows.sort(key=lambda r: r["distance"])
    (out / "ranking.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), "utf-8")
    for r in rows:
        print(f"{r['distance']:5.2f}半音差 {r['hz']}Hz {r['range']} {r['seconds']}秒 id={r['id']} {r['name']}({r['style']})")


if __name__ == "__main__":
    main(float(sys.argv[1]))
