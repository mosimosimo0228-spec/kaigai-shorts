"""効果音。OtoLogic (https://otologic.jp, CC BY 4.0) の素材を使う。出典は assets/sfx/CREDITS.md。"""
import functools
import pathlib
import subprocess

import numpy as np

RATE = 48000
CREDIT = "OtoLogic (https://otologic.jp) CC BY 4.0"
FOLDER = pathlib.Path(__file__).resolve().parent.parent / "assets" / "sfx"
# 名前: 使う長さ(秒)
SOUNDS = {"pop": 0.5, "don": 1.4, "shakin": 1.5, "deden": 1.8, "bikkuri": 0.8, "chin": 2.2, "fanfan": 5.0,
          "whoosh": 0.5, "myon": 1.3, "riser": 1.5}
ENDS_AT = {"riser"}         # 指定した瞬間に「鳴り終わる」音。次の衝撃へつなぐ


@functools.lru_cache(None)
def make(name):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(FOLDER / f"{name}.mp3"), "-ac", "1", "-ar", str(RATE), "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    x = np.frombuffer(raw, "<f4").astype(float)
    loud = np.flatnonzero(np.abs(x) > 0.01 * np.abs(x).max())
    x = x[loud[0]:loud[-1] + 1]                     # 前後の無音を落とし、字幕とぴったり合わせる
    n = int(SOUNDS[name] * RATE)
    x = (x[-n:] if name in ENDS_AT else x[:n]).copy()
    fade = min(len(x), int(0.25 * RATE))
    if name in ENDS_AT:
        x[:fade] *= np.linspace(0, 1, fade)
    elif len(x) == n:
        x[-fade:] *= np.linspace(1, 0, fade)
    w = RATE // 10                                  # いちばん大きい0.1秒の音量をそろえる
    power = np.convolve(x[::16] ** 2, np.ones(w // 16) / (w // 16), "same")
    return x * min(0.3 / np.sqrt(power.max()), 1 / np.abs(x).max())


def parse(value, chunks):
    """ "don" や ["don", "chin@2"] を [(名前, 字幕の番号)] に直す。@2 は3つ目の字幕に合わせる意味。"""
    out = []
    for item in [value] if isinstance(value, str) else value or []:
        name, _, at = item.partition("@")
        if name not in SOUNDS or (at and at != "end" and not (at.isdigit() and int(at) < chunks)):
            raise SystemExit(f"効果音の指定が不正です: {item}（使えるもの: {', '.join(SOUNDS)}）")
        out.append((name, chunks if at == "end" else int(at or 0)))     # @end は読み終わった直後（落ちの一発に使う）
    return out
