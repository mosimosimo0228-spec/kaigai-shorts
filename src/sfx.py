"""効果音を計算で作る。素材を借りないので、権利の心配がない。"""
import numpy as np

RATE = 48000


def _t(sec):
    return np.arange(int(RATE * sec)) / RATE


def _noise(n, seed=1):
    return np.random.default_rng(seed).uniform(-1, 1, n)


def _sweep(f):
    return np.sin(2 * np.pi * np.cumsum(f) / RATE)


def _notes(freqs, step, decay, tail=0.5):
    out = np.zeros(int(RATE * (step * len(freqs) + tail)))
    for i, f in enumerate(freqs):
        t = _t(len(out) / RATE - i * step)
        tone = (np.sin(2 * np.pi * f * t) + 0.4 * np.sin(4 * np.pi * f * t)) * np.exp(-t * decay)
        out[len(out) - len(tone):] += tone
    return out


def pop():
    t = _t(0.12)
    return np.sin(2 * np.pi * (500 * t + 2600 * t**2)) * np.exp(-t * 32)


def don():
    t = _t(0.7)
    body = np.sin(2 * np.pi * (48 * t + 7 * (1 - np.exp(-t * 18)))) * np.exp(-t * 6)
    return body + 0.35 * _noise(len(t)) * np.exp(-t * 60)


def dodon():
    d = don()
    out = np.zeros(len(d) + int(0.17 * RATE))
    out[:len(d)] += d * 0.7
    out[-len(d):] += d
    return out


def whoosh():
    t = _t(0.38)
    n = np.convolve(_noise(len(t)), np.ones(14) / 14, "same")
    return n * np.sin(np.pi * t / 0.38) ** 2


def ding():
    t = _t(0.9)
    return (np.sin(2 * np.pi * 1318 * t) + 0.6 * np.sin(2 * np.pi * 1976 * t)) * np.exp(-t * 6)


def fall():
    t = _t(0.6)
    return _sweep(900 * np.exp(-t * 2.6)) * np.sin(np.pi * t / 0.6) ** 0.5


def shakin():
    t = _t(0.7)
    ring = sum(np.sin(2 * np.pi * f * t) for f in (3150, 4210, 5480, 7330)) / 4
    return ring * np.exp(-t * 8) + _noise(len(t)) * np.exp(-t * 45) * 0.7


def boing():
    t = _t(0.55)
    return _sweep(210 + 90 * np.sin(2 * np.pi * 13 * t) * np.exp(-t * 4) + 160 * t) * np.exp(-t * 5)


def shock():
    t = _t(0.55)
    return np.sign(_sweep(np.full(len(t), 98.0))) * np.exp(-t * 7) * 0.5 + _noise(len(t), 3) * np.exp(-t * 28)


def hatena():
    return _notes([659, 880, 1175], 0.09, 14, 0.3)


def pinpon():
    return _notes([1319, 1047], 0.17, 6)


def buzzer():
    t = _t(0.5)
    return (np.sign(np.sin(2 * np.pi * 155 * t)) + np.sign(np.sin(2 * np.pi * 164 * t))) * np.minimum(1, (0.5 - t) * 25)


def riser():
    t = _t(0.8)
    return (_sweep(250 + 1400 * (t / 0.8) ** 2) * 0.5 + _noise(len(t)) * 0.3) * (t / 0.8) ** 2


def drumroll():
    out, hit = np.zeros(int(RATE * 1.1)), _noise(int(RATE * 0.05), 5) * np.exp(-_t(0.05) * 70)
    for i in range(20):
        a = int(i * 0.05 * RATE)
        out[a:a + len(hit)] += hit * (0.4 + 0.6 * i / 20)
    return out


def chanchan():
    return _notes([784, 784, 659, 523], 0.13, 9, 0.6)


SOUNDS = {f.__name__: f for f in (pop, don, dodon, whoosh, ding, fall, shakin, boing, shock, hatena, pinpon,
                                  buzzer, riser, drumroll, chanchan)}


def make(name):
    s = SOUNDS[name]()
    return s / np.abs(s).max()


def parse(value, chunks):
    """ "don" や ["don", "ding@2"] を [(名前, 字幕の番号)] に直す。@2 は3つ目の字幕に合わせる意味。"""
    out = []
    for item in [value] if isinstance(value, str) else value or []:
        name, _, at = item.partition("@")
        at = str(chunks) if at == "end" else at          # @end は読み終わった直後（落ちの一発に使う）
        if name not in SOUNDS or (at and not (at.isdigit() and int(at) <= chunks)) or (at == str(chunks) and not item.endswith("@end")):
            raise SystemExit(f"効果音の指定が不正です: {item}（使えるもの: {', '.join(SOUNDS)}）")
        out.append((name, int(at or 0)))
    return out
