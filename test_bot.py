import json, os, threading, unittest, urllib.parse
from datetime import date, datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest import mock
import bot

TGJU = {"current": {
    "geram18": {"p": "100,000,000", "dp": "1.2", "dt": "high", "t": "12:01:00", "ts": "2026-03-21 12:01:00"},
    "sekee": {"p": "2,516,200,000", "dp": 0.5, "dt": "low", "t": "۲۹ اسفند", "ts": "2026-03-20 00:00:00"},
    "ons": {"p": "4,100.5", "dp": 0, "dt": ""}}}


def fake(data=TGJU, error=None):
    return mock.patch.object(bot, "get_json", return_value=data, side_effect=error)


class T(unittest.TestCase):
    now = datetime(2026, 3, 21, 9, 17, tzinfo=bot.TEHRAN)

    def test_jalali(self):
        for g, j in {(2026, 3, 21): (1405, 1, 1), (2025, 3, 20): (1403, 12, 30),
                     (2025, 3, 21): (1404, 1, 1), (2026, 12, 25): (1405, 10, 4)}.items():
            self.assertEqual(bot.jalali(date(*g)), j)

    def test_report(self):
        with fake():
            lines = bot.build_report(self.now).splitlines()
        self.assertEqual(lines[1], "شنبه ۱۴۰۵/۰۱/۰۱، ساعت ۰۹:۱۷")
        self.assertIn("▫️ طلای ۱۸ عیار (گرم): ۱۰٬۰۰۰٬۰۰۰ تومان 🟢 +۱٫۲۰٪", lines)
        self.assertIn("▫️ سکه امامی: ۲۵۱٬۶۲۰٬۰۰۰ تومان 🔴 −۰٫۵۰٪ (قیمت ۲۹ اسفند)", lines)

    def test_failures(self):
        with fake(error=OSError("down")):
            self.assertIsNone(bot.build_report(self.now))
        with fake({"current": {}}):
            self.assertIsNone(bot.build_report(self.now))

    def test_send(self):
        got = []

        class H(BaseHTTPRequestHandler):
            def do_POST(self):
                body = self.rfile.read(int(self.headers["Content-Length"])).decode()
                got.append((self.path, urllib.parse.parse_qs(body)))
                self.send_response(200); self.end_headers()
                self.wfile.write(json.dumps({"ok": True, "result": {}}).encode())

            def log_message(self, *a): pass
        s = HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        env = {"BOT_TOKEN": "T", "CHAT_ID": "1, 2", "no_proxy": "127.0.0.1",
               "TELEGRAM_API": f"http://127.0.0.1:{s.server_port}"}
        with fake(), mock.patch.dict(os.environ, env), mock.patch("sys.argv", ["bot.py"]):
            bot.main()
        s.shutdown(); s.server_close()
        self.assertEqual([g[1]["chat_id"] for g in got], [["1"], ["2"]])
        self.assertEqual(got[0][0], "/botT/sendMessage")


if __name__ == "__main__":
    unittest.main()
