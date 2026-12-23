"""台本(JSON)と元動画から、縦型ショート動画を作る。

使い方: python src/render.py scripts/xxx.json
"""
import functools
import json
import pathlib
import subprocess
import sys
import wave
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

import bgm
import sfx
import tts
import web

ROOT = pathlib.Path(__file__).resolve().parent.parent
W, H, FPS, RATE = 1080, 1920, 30, sfx.RATE
# classic=見出し帯+心の声 / skit=黒い額縁+黄色いセリフ字幕。top・bottom は映像を置く範囲
LAYOUT = {"classic": {"top": 400, "bottom": 1920, "sub_y": 1330}, "skit": {"top": 470, "bottom": 1720, "sub_y": 1365}}
INNER_Y = 1130         # 心の声テロップの中心
SAFE = 960             # 文字を置く最大幅
GLOW = {"yellow": ((60, 30, 0), (255, 196, 0)), "red": ((70, 0, 0), (255, 60, 50)), "blue": ((0, 20, 80), (70, 170, 255))}
FONTS = [("C:/Windows/Fonts/NotoSansJP-VF.ttf", 0),
         ("/usr/share/fonts/opentype/noto/NotoSansCJK-Black.ttc", 0),
         ("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc", 0)]


def run(*args):
    p = subprocess.run([str(a) for a in args], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode:
        raise RuntimeError(f"{args[0]} failed:\n{p.stderr[-3000:]}")
    return p.stdout


def style_of(script):
    return script.get("style", "classic")


def voice_of(cfg, script):
    return cfg["styles"][style_of(script)]


@functools.lru_cache(None)
def font(size):
    for path, index in FONTS:
        if pathlib.Path(path).exists():
            f = ImageFont.truetype(path, size, index=index)
            if path.endswith("VF.ttf"):
                f.set_variation_by_axes([900])
            return f
    raise SystemExit("日本語フォントが見つかりません (fonts-noto-cjk-extra を入れてください)")


def fitted(text, size):
    while size > 30 and font(size).getlength(text) > SAFE:
        size -= 2
    return font(size)


def text_layer(text, y, size, fill, stroke, width, glow=None):
    img = Image.new("RGBA", (W, H))
    f = fitted(text, size)
    if glow:
        halo = Image.new("RGBA", (W, H))
        ImageDraw.Draw(halo).text((W / 2, y), text, font=f, fill=glow, stroke_width=width + 8, stroke_fill=glow, anchor="mm")
        img = halo.filter(ImageFilter.GaussianBlur(9))
    ImageDraw.Draw(img).text((W / 2, y), text, font=f, fill=fill, stroke_width=width, stroke_fill=stroke, anchor="mm")
    return img


def line_layer(text, y):
    """登場人物のセリフ。黄緑の字に細い黒ふち。/ で改行し、下端をそろえて上へ積む。"""
    img = Image.new("RGBA", (W, H))
    d, lines = ImageDraw.Draw(img), text.split("/")
    f = min((fitted(t, 74) for t in lines), key=lambda f: f.size)
    for i, t in enumerate(reversed(lines)):
        d.text((W / 2, y - i * (f.size + 14)), t, font=f, fill=(222, 255, 60), stroke_width=6, stroke_fill="black", anchor="mm")
    return img


def rec_layer(box):
    """録画映像の見返しに見せる枠。隅のかぎ線と赤い丸の REC。"""
    img = Image.new("RGBA", (W, H))
    d, m, n = ImageDraw.Draw(img), 44, 90
    for x, sx in ((m, 1), (W - m, -1)):
        for y, sy in ((box["top"] + m, 1), (box["bottom"] - m, -1)):
            d.line((x + sx * n, y, x, y, x, y + sy * n), fill="white", width=8)
    y = box["top"] + 110
    d.ellipse((90, y - 20, 130, y + 20), fill=(255, 40, 40))
    d.text((150, y), "REC", font=font(56), fill="white", stroke_width=4, stroke_fill="black", anchor="lm")
    return img


def skit_header(script):
    """黒い額縁に、丸く太らせた黄色と赤の見出し。左下に引用元。"""
    img, box = Image.new("RGBA", (W, H)), LAYOUT["skit"]
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, W, box["top"]), fill="black")
    d.rectangle((0, box["bottom"], W, H), fill="black")
    for text, y, color in zip(script["title"], (286, 404), ((255, 226, 38), (240, 72, 38))):
        d.text((W / 2, y), text, font=fitted(text, 104), fill=color, stroke_width=1, stroke_fill=color, anchor="mm")
    d.text((70, 1530), script["credit_on_screen"], font=font(40), fill=(255, 255, 255, 235), stroke_width=2, stroke_fill=(0, 0, 0, 150), anchor="lm")
    return img


def header(script):
    """常に出しておく見出し。2行目を強調し、国名ラベルと出典も添える。"""
    if style_of(script) == "skit":
        return skit_header(script)
    TITLE_H = LAYOUT["classic"]["top"]
    img = Image.new("RGBA", (W, H))
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, W, TITLE_H), fill=(10, 10, 10, 255))
    first, second = script["title"]
    d.text((W / 2, 185), first, font=fitted(first, 100), fill="white", anchor="mm")
    d.text((W / 2, 310), second, font=fitted(second, 108), fill=(255, 225, 0), anchor="mm")
    if script.get("place"):
        f = font(46)
        w = f.getlength(script["place"])
        d.rounded_rectangle((36, TITLE_H + 24, 36 + w + 48, TITLE_H + 100), 14, fill=(0, 0, 0, 190))
        d.text((60, TITLE_H + 62), script["place"], font=f, fill="white", anchor="lm")
    credit = script["credit_on_screen"]
    d.text((W - 30, TITLE_H + 40), credit, font=font(26), fill=(255, 255, 255, 220), stroke_width=2, stroke_fill="black", anchor="rm")
    return img


def read_audio(path):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-f", "f32le", "-ac", "1", "-ar", str(RATE), "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32).copy()


def trim(x):
    loud = np.flatnonzero(np.abs(x) > 0.01)
    return x[max(0, loud[0] - 480):loud[-1] + 1440] if len(loud) else x


def add(track, sound, at, gain):
    i = int(at * RATE)
    n = min(len(sound), len(track) - i)
    if n > 0:
        track[i:i + n] += sound[:n] * gain


def check(script):
    """投稿事故につながる台本の誤りを、作る前に止める。"""
    src = script["source"]
    need = [k for k in ("id", "page", "author", "license", "download") if not src.get(k)]
    if need:
        raise SystemExit(f"出典情報が足りません: {need}")
    if script.get("bgm", "comic") not in bgm.MOODS and not bgm.custom(script["bgm"]):
        raise SystemExit(f"bgm は {list(bgm.MOODS)} から選んでください")
    if len(script["title"]) != 2:
        raise SystemExit("title は2行で書いてください")
    for n, s in enumerate(script["scenes"], 1):
        a, b = s["clip"]
        if not 0 <= a < b:
            raise SystemExit(f"scene {n}: clip の範囲が不正です")
        if ("narration" in s) == ("line" in s):
            raise SystemExit(f"scene {n}: narration か line のどちらか一方を書いてください")
        if "line" in s and not 0.5 <= s.get("seconds", 0) <= 8:
            raise SystemExit(f"scene {n}: line には seconds（0.5〜8秒）が必要です")
        chunks = s.get("narration", s.get("line")).split("/")
        sfx.parse(s.get("sfx"), len(chunks))
        for chunk in chunks:
            if len(chunk) > 16:
                raise SystemExit(f"scene {n}: 字幕が長すぎます（16文字まで）: {chunk}")


def fetch(src, work):
    local = ROOT / src["file"] if src.get("file") else work / "source.webm"
    if not local.exists():
        web.download(src["download"], local)
    return local


def scene_video(src, scene, length, out, box, crop=None):
    a, b = scene["clip"]
    speed = min(1.0, (b - a) / length)      # 素材が短い場面はスローで埋める
    speed = max(speed, 0.5)
    zoom = scene.get("zoom", 1.0)
    focus = scene.get("focus", 0.5)         # 横長動画のどこを見せるか (0=左 1=右)
    area = box["bottom"] - box["top"]
    cut = "crop={}:{}:{}:{},".format(*crop) if crop else ""   # 元動画に焼き込まれた黒帯を外す
    if scene.get("fit") == "full":          # 横長のまま見せ、背景はぼかす
        vf = (f"split[a][b];[a]scale={W}:{area}:force_original_aspect_ratio=increase,crop={W}:{area},boxblur=30:2,eq=brightness=-0.25[bg];"
              f"[b]scale={W}:-2[fg];[bg][fg]overlay=0:{'(H-h)*0.38'}")
    else:
        vf = (f"scale={int(W * zoom)}:{int(area * zoom)}:force_original_aspect_ratio=increase,"
              f"crop={W}:{area}:(iw-{W})*{focus}:(ih-{area})*{scene.get('focus_y', 0.5)}")
    run("ffmpeg", "-v", "error", "-y", "-ss", a, "-t", b - a, "-i", src, "-an", "-filter_complex",
        f"[0:v]setpts=(PTS-STARTPTS)/{speed},{cut}{vf},fps={FPS},tpad=stop_mode=clone:stop_duration=20,"
        f"pad={W}:{H}:0:{box['top']},setsar=1,format=yuv420p",
        "-t", f"{length:.4f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", 17, out)


def main(path):
    path = pathlib.Path(path)
    script = json.loads(path.read_text("utf-8"))
    check(script)
    cfg = json.loads((ROOT / "config.json").read_text("utf-8"))
    work = ROOT / "work" / path.stem
    work.mkdir(parents=True, exist_ok=True)
    (ROOT / "out").mkdir(exist_ok=True)
    voice, box = voice_of(cfg, script), LAYOUT[style_of(script)]
    src = fetch(script["source"], work)
    probe = json.loads(run("ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", src))
    total_src = float(probe["format"]["duration"])
    has_audio = any(s["codec_type"] == "audio" for s in probe["streams"])
    for n, s in enumerate(script["scenes"], 1):
        if s["clip"][1] > total_src + 0.1:
            raise SystemExit(f"scene {n}: clip が元動画の長さ {total_src:.1f} 秒を超えています")

    engine = tts.engine()
    if engine == "voicevox":
        tts.verify_credit(voice["speaker"], voice["credit"])
    voices, lengths = [], []
    for n, s in enumerate(script["scenes"]):
        if "line" in s:
            voices.append(np.zeros(0))
            lengths.append(round(s["seconds"] * FPS) / FPS)
            continue
        wav = work / f"v{n}.wav"
        tts.speak(s.get("reading") or s["narration"].replace("/", ""), wav, voice, engine)
        v = trim(read_audio(wav))
        voices.append(v / max(0.01, np.abs(v).max()))
        frames = round((len(v) / RATE + s.get("pause", 0.12)) * FPS)
        lengths.append(frames / FPS)
    starts = np.concatenate([[0], np.cumsum(lengths)])
    total = float(starts[-1])

    with ThreadPoolExecutor(3) as pool:
        list(pool.map(lambda n: scene_video(src, script["scenes"][n], lengths[n], work / f"s{n}.mp4", box, script["source"].get("crop")), range(len(lengths))))
    (work / "list.txt").write_text("".join(f"file 's{n}.mp4'\n" for n in range(len(lengths))), "utf-8")

    layers = [(header(script), 0, total)]
    track = np.zeros(int(total * RATE) + RATE)
    voice_track, effects = np.zeros_like(track), np.zeros_like(track)
    last = len(voices) - 1
    for n, s in enumerate(script["scenes"]):
        at, voiced = starts[n], len(voices[n]) / RATE
        add(voice_track, voices[n], at, 0.8)
        chunks = s.get("narration", s.get("line")).split("/")
        voiced = voiced or lengths[n]
        edges = np.concatenate([[0], np.cumsum([len(c) for c in chunks])]) / sum(map(len, chunks)) * voiced
        chosen = sfx.parse(s.get("sfx"), len(chunks))
        for name, i in chosen:
            x = sfx.make(name)
            begin = at + edges[i] - (len(x) / RATE if name in sfx.ENDS_AT else 0)
            add(effects, x, max(0, begin), cfg["sfx_volume"])
        if n and not any(i == 0 for _, i in chosen):
            add(effects, sfx.make("whoosh"), max(0, at - 0.12), cfg["sfx_volume"] * 0.7)   # 場面転換には必ず音をつける
        if n == last and style_of(script) == "classic":
            add(effects, sfx.make("chin"), at + voiced + 0.05, cfg["sfx_volume"])
        if s.get("rec"):
            layers.append((rec_layer(box), at, starts[n + 1]))
        if "line" in s:
            layers.append((line_layer(s["line"], box["sub_y"]), at, starts[n + 1]))
        for i, c in enumerate(chunks if "narration" in s else []):
            end = at + edges[i + 1] if i + 1 < len(chunks) else starts[n + 1]
            shown = c.strip("、。 ")
            layers.append((text_layer(shown, box["sub_y"], 84, "white", "black", 9), at + edges[i], end))
        if s.get("inner"):
            dark, light = GLOW[s.get("inner_color", "yellow")]
            layers.append((text_layer(s["inner"], INNER_Y, 66, "white", dark, 7, light), at + 0.15, starts[n + 1]))
            tone = {"yellow": "pop", "red": "bikkuri", "blue": "myon"}[s.get("inner_color", "yellow")]
            add(effects, sfx.make(tone), at + 0.15, cfg["sfx_volume"] * 0.8)
        if has_audio:
            a, b = s["clip"]
            piece = work / f"a{n}.wav"
            run("ffmpeg", "-v", "error", "-y", "-ss", a, "-t", min(b - a, lengths[n]), "-i", src, "-vn", piece)
            add(track, read_audio(piece), at, s.get("original_volume", cfg["original_audio_volume"]))

    mood = script.get("bgm", "comic")
    own = bgm.custom(mood)
    music = bgm.make(mood, len(track) / RATE)
    if own:
        x = read_audio(own)
        music = np.resize(x, len(track)) / max(1e-6, np.sqrt(np.mean(x**2))) * 0.1
    music = bgm.duck(music[:len(track)], voice_track) * cfg["bgm_volume"]
    for n, s in enumerate(script["scenes"]):
        if s.get("bgm_stop"):                   # 間を作るためにBGMを止める
            music[int(starts[n] * RATE):int(starts[n + 1] * RATE)] = 0
    end = int(total * RATE)
    music[end - RATE // 2:end] *= np.linspace(1, 0, RATE // 2)
    track = track + voice_track + effects + music
    if len(sys.argv) > 2 and sys.argv[2] == "--levels":
        db = lambda x: 20 * np.log10(np.sqrt(np.mean(x[:end] ** 2)) + 1e-9)
        print(f"音量(dB) 声{db(voice_track):.1f} BGM{db(music):.1f} 効果音{db(effects):.1f}")
    track = np.tanh(track[:end])
    with wave.open(str(work / "mix.wav"), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(RATE)
        w.writeframes((track * 32000).astype("<i2").tobytes())

    # 文字は1本の透過映像にまとめてから重ねる
    cuts = sorted({0.0, total, *(float(t) for _, a, b in layers for t in (a, b))})
    listing = []
    for i, (a, b) in enumerate(zip(cuts, cuts[1:])):
        if b - a < 0.004:
            continue
        img = Image.new("RGBA", (W, H))
        for layer, s, e in layers:
            if s <= a + 0.001 and e >= b - 0.001:
                img = Image.alpha_composite(img, layer)
        img.save(work / f"t{i}.png", compress_level=1)
        listing.append(f"file 't{i}.png'\nduration {b - a:.4f}\n")
    listing.append(listing[-1].split("\n")[0] + "\n")
    (work / "text.txt").write_text("".join(listing), "utf-8")

    out = ROOT / "out" / f"{path.stem}.mp4"
    run("ffmpeg", "-v", "error", "-y", "-f", "concat", "-i", work / "list.txt", "-f", "concat", "-i", work / "text.txt",
        "-i", work / "mix.wav", "-filter_complex",
        f"[1:v]fps={FPS},format=rgba[t];[0:v][t]overlay=eof_action=repeat,format=yuv420p[v];[2:a]loudnorm=I=-14:TP=-1.5:LRA=11[a]",
        "-map", "[v]", "-map", "[a]", "-t", f"{total:.3f}", "-r", FPS, "-c:v", "libx264", "-preset", "medium", "-crf", 20,
        "-c:a", "aac", "-b:a", "192k", "-ar", RATE, "-movflags", "+faststart", out)
    sheet = ROOT / "out" / f"{path.stem}.jpg"
    run("ffmpeg", "-v", "error", "-y", "-i", out, "-vf", f"fps=12/{total:.3f},scale=270:-1,tile=6x2", "-frames:v", 1, "-q:v", 4, sheet)
    print(f"{out.name}: {total:.1f}秒 音声={engine}")


if __name__ == "__main__":
    main(sys.argv[1])
