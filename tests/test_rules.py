import json
import pathlib
import tempfile
import sys
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
import numpy as np  # noqa: E402

import bgm, ci_render, discover, post_text, render, sfx, tts  # noqa: E402

CFG = json.loads((ROOT / "config.json").read_text("utf-8"))
CREDIT = CFG["styles"]["classic"]["credit"]
SCRIPT = json.loads((ROOT / "scripts/sample-bear.json").read_text("utf-8"))


class Rules(unittest.TestCase):
    def test_license(self):
        ok = ["CC0", "Public domain", "CC BY 4.0", "CC BY 3.0 us", "cc-by-2.0"]
        ng = ["CC BY-SA 4.0", "CC BY-NC 4.0", "CC BY-ND 2.0", "CC BY-NC-SA 3.0", "GFDL", "", None, "Copyrighted free use"]
        for name in ok:
            self.assertTrue(discover.license_ok(name, CFG["allowed_licenses"]), name)
        for name in ng:
            self.assertFalse(discover.license_ok(name, CFG["allowed_licenses"]), name)

    def test_queries_rotate_through_everything(self):
        first = {(g, q) for d in range(5) for g, qs in discover.todays_queries(CFG, d).items() for q in qs[:CFG["queries_per_genre"]]}
        self.assertEqual(first, {(g, q) for g, qs in CFG["queries"].items() for q in qs})

    def test_thin_genre_gets_more_searches(self):
        asked = []

        def fake(genre, q, limit):
            asked.append(genre)
            n = 5 if genre != "動物" or asked.count("動物") >= 4 else 0
            return [{"id": f"{q}{i}", "license": "CC0", "duration": 20, "height": 1080, "width": 1080, "description": ""} for i in range(n)]

        found, _ = discover.collect(CFG, 0, {"skip"}, fake)
        self.assertEqual({g: asked.count(g) for g in CFG["queries"]}, {"動物": 4, "驚き": 2, "海外文化": 2, "職人・技術": 2})
        self.assertEqual(len(found), 5 * 7)

    def test_error_reply_is_not_zero_results(self):
        for reply in ({"error": {"code": "ratelimited"}}, {}):
            with mock.patch.object(discover, "get_json", return_value=reply), self.assertRaises(discover.urllib.error.URLError):
                discover.commons_query("動物", "otter", 50)
        with mock.patch.object(discover, "get_json", return_value={"batchcomplete": ""}):
            self.assertEqual(discover.commons_query("動物", "otter", 50), [])

    def test_shortlist_mixes_genres(self):
        items = [{"id": f"{g}{q}{n}", "genre": g, "query": q, "score": n} for g in "AB" for q in "xy" for n in range(5)]
        picks = discover.shortlist(items, 6)
        self.assertEqual(len({p["id"] for p in picks}), 6)
        self.assertEqual({p["genre"] for p in picks}, {"A", "B"})

    def test_edited_script_is_rendered_again(self):
        with tempfile.TemporaryDirectory() as d:
            d = pathlib.Path(d); script = d / "a.json"; ready = d / "ready"; ready.mkdir()
            script.write_text('{"x": 1, "y": 2}', "utf-8")
            self.assertFalse(ci_render.is_done(script, ready))
            (ready / "a.json").write_text("{}", "utf-8")                       # 印のない古い記録
            self.assertFalse(ci_render.is_done(script, ready))
            (ready / "a.json").write_text(json.dumps({"script": ci_render.fingerprint(script)}), "utf-8")
            script.write_text('{"y": 2,\n "x": 1}', "utf-8")
            self.assertTrue(ci_render.is_done(script, ready))
            script.write_text('{"x": 1, "y": 3}', "utf-8")
            self.assertFalse(ci_render.is_done(script, ready))

    def test_post_always_has_credit(self):
        t = post_text.build(SCRIPT, CREDIT)
        for part in ("OtoLogic", SCRIPT["source"]["page"], SCRIPT["source"]["author"], SCRIPT["source"]["license"], CREDIT):
            self.assertIn(part, t["description"])

    def test_voice_and_credit_must_match(self):
        voices = [{"name": "暁記ミタマ", "styles": [{"id": 122}]}, {"name": "ずんだもん", "styles": [{"id": 3}]}]
        tts.check_credit(voices, 122, "VOICEVOX:暁記ミタマ")
        for speaker, credit in ((3, "VOICEVOX:暁記ミタマ"), (122, "暁記ミタマ"), (999, "VOICEVOX:暁記ミタマ")):
            with self.assertRaises(SystemExit):
                tts.check_credit(voices, speaker, credit)

    def test_bad_scripts_stop(self):
        render.check(SCRIPT)
        for change in ({"source": {**SCRIPT["source"], "license": ""}}, {"title": ["一行だけ"]},
                       {"scenes": [{"clip": [3, 2], "narration": "あ"}]},
                       {"scenes": [{"clip": [0, 2], "narration": "あ" * 17}]},
                       {"scenes": [{"clip": [0, 2], "narration": "あ", "sfx": "nope"}]},
                       {"scenes": [{"clip": [0, 2], "line": "あ"}]},
                       {"scenes": [{"clip": [0, 2], "line": "あ", "narration": "あ", "seconds": 2}]}):
            with self.assertRaises(SystemExit):
                render.check({**SCRIPT, **change})

    def test_every_sound_is_clean(self):
        for name in sfx.SOUNDS:
            x = sfx.make(name)
            self.assertTrue(np.isfinite(x).all() and 0.2 <= np.abs(x).max() <= 1.01 and len(x) <= 5 * sfx.RATE, name)
        self.assertEqual(sfx.parse(["don", "chin@2"], 3), [("don", 0), ("chin", 2)])
        self.assertEqual(sfx.parse("deden@end", 2), [("deden", 2)])
        with self.assertRaises(SystemExit):
            sfx.parse("chin@3", 3)

    def test_bgm_fills_the_video_and_ducks(self):
        for mood in bgm.MOODS:
            x = bgm.make(mood, 12)
            self.assertEqual(len(x), 12 * sfx.RATE)
            self.assertTrue(np.isfinite(x).all() and np.abs(x).max() < 1, mood)
        for n in (931199, 931200, 931201):       # 端数で長さがずれて止まった不具合の再発防止
            self.assertEqual(len(bgm.make("comic", n / sfx.RATE)), n)
        voice = np.zeros(len(x)); voice[5 * sfx.RATE:7 * sfx.RATE] = 0.5
        y = bgm.duck(x, voice)
        self.assertTrue(np.allclose(y[6 * sfx.RATE], x[6 * sfx.RATE] * 0.5) and np.allclose(y[:sfx.RATE], x[:sfx.RATE]))


if __name__ == "__main__":
    unittest.main()
