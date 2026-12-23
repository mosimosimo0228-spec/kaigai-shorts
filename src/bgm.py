"""BGMを計算で作る。assets/bgm/<名前>.mp3 などがあれば、そちらを優先して使う。"""
import pathlib

import numpy as np

from sfx import RATE

ASSETS = pathlib.Path(__file__).resolve().parent.parent / "assets/bgm"
# テンポ, 4小節のコード(根音からの構成), メロディ(16分音符, None=休み)。数字はMIDIノート番号
MOODS = {
    "comic": (132, [(48, 4, 7), (45, 3, 7), (41, 4, 7), (43, 4, 7)],
              [0, None, 7, None, 4, None, 7, 12, None, 7, None, 4, 0, None, 4, None], 1.0),
    "tense": (112, [(45, 3, 7), (45, 3, 7), (41, 4, 7), (40, 4, 7)],
              [0, None, None, 0, 3, None, None, 0, 7, None, None, 3, 2, None, 0, None], 0.8),
    "happy": (124, [(48, 4, 7), (43, 4, 7), (45, 3, 7), (41, 4, 7)],
              [12, None, 7, 4, None, 7, 12, None, 16, None, 12, 7, None, 4, 7, None], 1.0),
    "chill": (92, [(41, 4, 7), (43, 4, 7), (40, 3, 7), (45, 3, 7)],
              [0, None, None, 7, None, None, 12, None, None, None, 7, None, 4, None, None, None], 0.5),
}


def _noise(n, seed=1):
    return np.random.default_rng(seed).uniform(-1, 1, n)


def _tone(note, sec, decay, bright):
    t = np.arange(int(RATE * sec)) / RATE
    f = 440 * 2 ** ((note - 69) / 12)
    wave = np.sin(2 * np.pi * f * t) + bright * np.sin(4 * np.pi * f * t) * np.exp(-t * 12) + 0.3 * bright * np.sin(8 * np.pi * f * t) * np.exp(-t * 30)
    return wave * np.exp(-t * decay) * np.minimum(1, t * 400)


def make(mood, seconds):
    bpm, chords, melody, drums = MOODS[mood]
    step = 60 / bpm / 4
    bar = np.zeros(int(RATE * (step * 16 * len(chords) + 2)))

    def put(sound, at, gain):
        i = int(at * RATE)
        n = min(len(sound), len(bar) - i)
        bar[i:i + n] += sound[:n] * gain

    t = np.arange(int(RATE * 0.2)) / RATE
    kick = np.sin(2 * np.pi * (50 * t + 6 * (1 - np.exp(-t * 30)))) * np.exp(-t * 18)
    snare = _noise(len(t), 7) * np.exp(-t * 28) + 0.5 * np.sin(2 * np.pi * 190 * t) * np.exp(-t * 25)
    hat = np.diff(_noise(len(t) + 1, 9)) * np.exp(-t * 90)
    for b, (root, third, fifth) in enumerate(chords):
        base = b * 16 * step
        scale = {0: 0, 2: 2, 3: third, 4: third, 7: fifth, 12: 12, 16: 12 + third}
        for s in range(16):
            at = base + s * step
            if melody[s] is not None:
                put(_tone(root + 24 + scale[melody[s]], 0.6, 7, 0.6), at, 0.30)        # 木琴ふう
            if s % 8 == 0 or (s % 8 == 6 and drums == 1.0):
                put(_tone(root - 12 + (fifth if s == 8 else 0), 0.5, 5, 0.5), at, 0.55)   # ベース
            if s % 4 == 2:
                for n in (0, third, fifth):
                    put(_tone(root + 12 + n, 0.25, 14, 0.4), at, 0.13)                  # 裏拍の和音
            if s % 8 == 0:
                put(kick, at, 0.6 * drums)
            if s % 8 == 4:
                put(snare, at, 0.22 * drums)
            if s % 2 == 0:
                put(hat, at, 0.10 * drums)
    size = int(RATE * step * 16 * len(chords))
    bar[:len(bar) - size] += bar[size:]          # 余韻を先頭へ回し、つなぎ目なく繰り返す
    loop = bar[:size]
    n = round(seconds * RATE)
    out = np.tile(loop, n // size + 1)[:n]
    return out / np.sqrt(np.mean(out**2)) * 0.1


def custom(mood):
    return next((p for p in sorted(ASSETS.glob(f"{mood}.*")) if p.suffix in (".mp3", ".wav", ".m4a", ".ogg")), None)


def duck(music, voice, down=0.5):
    """声が出ている間だけBGMを下げる。"""
    win = int(RATE * 0.25)
    pad = np.pad((np.abs(voice) > 0.03).astype(float), (win // 2 + 1, win - win // 2 - 1))
    total = np.cumsum(pad)                       # 移動平均。長い動画でも一瞬で終わる
    level = (total[win:] - total[:-win])[:len(voice)] / win
    return music * (1 - (1 - down) * np.clip(level * 2, 0, 1))
