import copy
import http.server
import json
import pathlib
import sys
import threading
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
import backup_writer as bw  # noqa: E402

ITEM = {"id": "commons-1", "genre": "動物", "title": "Fox", "description": "A fox.", "author": "Someone", "date": "2025", "license": "CC BY 4.0",
        "license_url": "https://creativecommons.org/licenses/by/4.0", "page": "https://example.org/p", "download": "https://example.org/v.webm", "duration": 40.0}
GOOD = {"id": "commons-1", "name": "Fox Play!", "title": ["庭に来たキツネが", "まさかの一人遊び"], "place": "アメリカ", "bgm": "happy",
        "scenes": [{"clip": [2 + 5 * i, 6 + 5 * i], "narration": "庭にやってきたのは/一匹の赤いキツネです", "sfx": ["don", "nope", "shakin@9"]} for i in range(7)],
        "hashtags": ["#動物", "bad tag"], "description": "キツネが遊ぶ映像です。"}
for s in GOOD["scenes"][:3]:
    s["inner"] = "(キツネ)たのしい"


def changed(**kw):
    return {**copy.deepcopy(GOOD), **kw}


def scene(i, **kw):
    raw = copy.deepcopy(GOOD)
    raw["scenes"][i].update(kw)
    return raw


class Backup(unittest.TestCase):
    def setUp(self):
        for p in (mock.patch.object(bw, "picture", lambda path: {"type": "text", "text": "画像"}), mock.patch("builtins.print")):
            p.start(); self.addCleanup(p.stop)

    def test_source_is_copied_not_invented(self):
        s = bw.finish(changed(source={"license": "CC0"}, license="CC0"), [ITEM])
        self.assertEqual(s["source"], {k: ITEM[k] for k in ("id", "page", "author", "license", "license_url", "download")})
        self.assertIn("CC BY 4.0", s["credit_on_screen"])
        self.assertEqual(s["hashtags"], ["海外の反応", "動物", "shorts"])
        self.assertEqual([x["sfx"] for x in s["scenes"]], [["don"], ["don"]] + [[]] * 5)

    def test_bad_answers_are_refused(self):
        for raw in (changed(id="commons-2"), changed(title=["長すぎる見出しは十二文字を超える", "あ"]), changed(scenes=GOOD["scenes"][:4]), changed(description=""),
                    scene(0, clip=[0, 3]), scene(6, clip=[36, 40]), scene(1, clip=[2, 6]), scene(0, clip=[2, 2.5]), scene(0, clip="2-6"), scene(0, narration="あ" * 17),
                    scene(0, narration="見てね/https://x.y"), scene(0, narration=None), changed(scenes=[{**x, "inner": "(キ)え"} for x in GOOD["scenes"]]),
                    changed(scenes=[{**x, "narration": "短い"} for x in GOOD["scenes"]])):
            with self.assertRaises(bw.Bad):
                bw.finish(raw, [ITEM])

    def test_reviewer_can_send_it_back(self):
        replies = ["これはJSONではない", json.dumps(GOOD), '{"problems": ["場面1: 根拠なし"]}', "```json\n" + json.dumps(GOOD) + "\n```", '{"problems": []}']
        seen = []

        def fake(model, messages):
            seen.append(messages)
            return replies[len(seen) - 1]

        script, name = bw.write([ITEM], fake, 1, 0)
        self.assertEqual((name, script["written_by"], len(seen)), ("fox-play", bw.MODELS[0], 5))
        self.assertIn("根拠なし", seen[3][-1]["content"])

    def test_busy_model_moves_on_and_skip_is_respected(self):
        tried = []

        def fake(model, messages):
            tried.append(model)
            if model != bw.MODELS[-1]:
                raise bw.Busy(model)
            return '{"skip": "良い素材なし"}'

        self.assertEqual(bw.write([ITEM], fake, 1, 0), (None, "良い素材なし"))
        self.assertEqual(tried, bw.MODELS)
        with self.assertRaises(SystemExit):
            bw.write([ITEM], lambda m, t: (_ for _ in ()).throw(bw.Busy(m)), 2, 0)

    def test_never_approved_means_no_script(self):
        def fake(model, messages):
            return '{"problems": ["だめ"]}' if messages[0]["content"] == bw.REVIEW else json.dumps(GOOD)
        with self.assertRaises(SystemExit):
            bw.write([ITEM], fake, 1, 0)

    def test_only_google_and_shared_rules(self):
        self.assertTrue(all(m.startswith("gemini-") for m in bw.MODELS))
        self.assertIn("素材を選ぶ", bw.rules())
        self.assertNotIn("Metricool", bw.rules())

    def test_nothing_happens_when_today_exists(self):
        with mock.patch.object(bw, "git"), mock.patch.object(bw.pathlib.Path, "glob", return_value=[1]), mock.patch.object(bw, "api_key") as key:
            bw.main(False, False)
        key.assert_not_called()

    def test_http(self):
        got = []

        class H(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                got.append((self.path, self.headers["Authorization"], body["model"]))
                code = {"busy": 503, "key": 401}.get(body["model"], 200)
                self.send_response(code); self.end_headers()
                self.wfile.write(json.dumps({"choices": [{"message": {"content": "はい"}}]}).encode())

            def log_message(self, *a):
                pass

        srv = http.server.HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close); self.addCleanup(srv.shutdown)
        with mock.patch.object(bw, "URL", f"http://127.0.0.1:{srv.server_port}/v1"):
            self.assertEqual(bw.ask("ok", [], "K"), "はい")
            self.assertRaises(bw.Busy, bw.ask, "busy", [], "K")
            self.assertRaises(SystemExit, bw.ask, "key", [], "K")
        self.assertEqual(got[0], ("/v1/chat/completions", "Bearer K", "ok"))


if __name__ == "__main__":
    unittest.main()
