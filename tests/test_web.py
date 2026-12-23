import http.server
import os
import pathlib
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "src"))
import web  # noqa: E402

BODY = b"x" * 3_000_000


class Handler(http.server.BaseHTTPRequestHandler):
    hits = []

    def do_GET(self):
        Handler.hits.append((time.monotonic(), self.headers["User-Agent"]))
        if self.path.startswith("/busy") and len(Handler.hits) == 1:
            self.send_response(429); self.send_header("Retry-After", "2"); self.end_headers()
            return
        body = BODY if self.path == "/big" else b'{"ok": 1}'
        self.send_response(200); self.send_header("Content-Length", str(len(body))); self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


class Web(unittest.TestCase):
    def setUp(self):
        Handler.hits = []
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.server.server_port}"

    def tearDown(self):
        self.server.shutdown(); self.server.server_close()

    @mock.patch.dict(os.environ, {"BOT_CONTACT": "https://example.com/bot"})
    def test_waits_as_told_and_identifies_itself(self):
        self.assertEqual(web.get_json(self.base + "/busy", {}), {"ok": 1})
        (a, ua), (b, _) = Handler.hits
        self.assertGreaterEqual(b - a, 2)
        self.assertIn("https://example.com/bot", ua)

    @mock.patch.dict(os.environ, {"BOT_CONTACT": "https://example.com/bot"})
    def test_download_is_throttled_and_complete(self):
        with tempfile.TemporaryDirectory() as t:
            out, start = pathlib.Path(t) / "v.webm", time.monotonic()
            web.download(self.base + "/big", out)
            self.assertEqual(out.read_bytes(), BODY)
            self.assertGreaterEqual(time.monotonic() - start, len(BODY) / web.MAX_BYTES_PER_SEC * 0.95)

    @mock.patch.dict(os.environ, {"BOT_CONTACT": ""})
    def test_refuses_without_contact(self):
        with self.assertRaises(SystemExit):
            web.get_json(self.base, {})
        self.assertEqual(Handler.hits, [])


if __name__ == "__main__":
    unittest.main()
