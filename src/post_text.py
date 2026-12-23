"""投稿タイトルと説明文を台本から作る。出典とライセンスの表記漏れを防ぐため、必ずここを通す。"""

import sfx


def build(script, voice_credit):
    src = script["source"]
    lic = src["license"] + (f" ({src['license_url']})" if src.get("license_url") else "")
    tags = " ".join("#" + t.lstrip("#") for t in script.get("hashtags", []))
    lines = [script.get("description", ""), "", "【出典】", f"撮影者: {src['author']}", f"元動画: {src['page']}",
             f"ライセンス: {lic}", "※元動画を切り抜き、日本語の字幕・解説・効果音を加えています。",
             f"音声: {voice_credit}", f"効果音: {sfx.CREDIT}", "", tags]
    return {"title": "".join(script["title"])[:90], "description": "\n".join(lines).strip(),
            "tiktok_text": f"{''.join(script['title'])} {tags}\n出典: {src['author'][:80]} / {src['license']} / {voice_credit} / 効果音 OtoLogic (CC BY 4.0)"}
