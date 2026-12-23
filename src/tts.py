"""ナレーション音声。VOICEVOX が動いていれば使い、なければ Windows 内蔵音声で代用する。"""
import json
import os
import pathlib
import subprocess
import sys
import urllib.parse
import urllib.request

HOST = os.environ.get("VOICEVOX_URL", "http://127.0.0.1:50021")


def _post(path, params, body=b""):
    req = urllib.request.Request(f"{HOST}{path}?{urllib.parse.urlencode(params)}", data=body,
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read()


def engine():
    if os.environ.get("TTS"):
        return os.environ["TTS"]
    try:
        urllib.request.urlopen(HOST + "/version", timeout=3).read()
        return "voicevox"
    except OSError:
        if sys.platform == "win32":
            return "windows"
        raise SystemExit("VOICEVOX エンジンに接続できません")


def check_credit(speakers, speaker, credit):
    """クレジットの名前が、実際に使う声と違っていたら止める（表記まちがいは規約違反になる）。"""
    name = next((s["name"] for s in speakers if any(x["id"] == speaker for x in s["styles"])), None)
    if not name or not credit.startswith(f"VOICEVOX:{name}"):
        raise SystemExit(f"声({speaker}: {name})とクレジット({credit})が一致しません。config.json を直してください")


def verify_credit(speaker, credit):
    with urllib.request.urlopen(HOST + "/speakers", timeout=30) as r:
        check_credit(json.load(r), speaker, credit)


def speak(text, path, voice, name):
    path = pathlib.Path(path)
    if name == "voicevox":
        q = json.loads(_post("/audio_query", {"text": text, "speaker": voice["speaker"]}))
        q.update(speedScale=voice["speed"], pitchScale=voice["pitch"], intonationScale=voice["intonation"], prePhonemeLength=0.03, postPhonemeLength=0.05)
        path.write_bytes(_post("/synthesis", {"speaker": voice["speaker"]}, json.dumps(q).encode()))
        return
    # 原稿は環境変数で渡し、PowerShell のコードとして解釈されないようにする
    code = ("Add-Type -AssemblyName System.Speech;"
            "$s=New-Object System.Speech.Synthesis.SpeechSynthesizer;"
            "$s.SelectVoice('Microsoft Haruka Desktop');$s.Rate=3;"
            "$s.SetOutputToWaveFile($env:TTS_OUT);$s.Speak($env:TTS_TEXT);$s.Dispose()")
    subprocess.run(["powershell", "-NoProfile", "-Command", code], check=True,
                   env={**os.environ, "TTS_TEXT": text, "TTS_OUT": str(path.resolve())})
