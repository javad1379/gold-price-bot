import json, os, threading, unittest, urllib.parse
from datetime import date, datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest import mock
import bot

TGJU = {"current": {
    "geram18": {"p": "100,000,000", "dp": "1.2", "dt": "high", "t": "12:01:00", "ts": "2026-03-21 12:01:00"},
    "price_dollar_rl": {"p": "2,897,100", "dp": 0.5, "dt": "low", "t": "۲۹ اسفند", "ts": "2026-03-20 00:00:00"}}}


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
        self.assertEqual(lines[1], "شنبه ۱۴۰۵/۰۱/۰۱")
        self.assertEqual(lines[-1], "🔄 آخرین به‌روزرسانی: ۰۹:۱۷")
        self.assertIn("▫️ طلای ۱۸ عیار (گرم): ۱۰٬۰۰۰٬۰۰۰ تومان 🟢 +۱٫۲۰٪", lines)
        self.assertIn("▫️ دلار: ۲۸۹٬۷۱۰ تومان 🔴 −۰٫۵۰٪ (قیمت ۲۹ اسفند)", lines)

    def test_failures(self):
        with fake(error=OSError("down")):
            self.assertIsNone(bot.build_report(self.now))
        with fake({"current": {}}):
            self.assertIsNone(bot.build_report(self.now))

    def run_publish(self, pinned=None, errors=None):
        calls = []

        def api(method, **p):
            calls.append(method)
            if method in (errors or {}):
                raise bot.TelegramError(errors[method])
            return {"getChat": {"pinned_message": pinned} if pinned else {},
                    "sendMessage": {"message_id": 9}}.get(method, True)
        with mock.patch.object(bot, "telegram", api):
            try:
                bot.publish("1", "x", self.now)
            except bot.TelegramError:
                calls.append("ERROR")
        return calls[1:]

    def test_publish(self):
        def pin(*when, text=bot.TITLE + " ..."):
            return {"message_id": 3, "text": text,
                    "date": int(datetime(*when, tzinfo=bot.TEHRAN).timestamp())}
        today, yesterday = pin(2026, 3, 21, 9, 2), pin(2026, 3, 21, 8, 50)
        new = ["sendMessage", "pinChatMessage"]
        self.assertEqual(self.run_publish(), new)
        self.assertEqual(self.run_publish(today), ["editMessageText"])
        self.assertEqual(self.run_publish(yesterday), new + ["unpinChatMessage"])
        self.assertEqual(self.run_publish(pin(2026, 3, 21, 9, 2, text="other")), new)
        self.assertEqual(self.run_publish(today, {"editMessageText": "message is not modified"}),
                         ["editMessageText"])
        self.assertEqual(self.run_publish(today, {"editMessageText": "Too Many Requests"}),
                         ["editMessageText", "ERROR"])
        self.assertEqual(self.run_publish(None, {"pinChatMessage": "no rights"}),
                         new + ["deleteMessage", "ERROR"])

    def test_http(self):
        got = []

        class H(BaseHTTPRequestHandler):
            def do_POST(self):
                body = self.rfile.read(int(self.headers["Content-Length"])).decode()
                got.append((self.path, urllib.parse.parse_qs(body)))
                self.send_response(200); self.end_headers()
                self.wfile.write(json.dumps({"ok": True, "result": {"message_id": 7}}).encode())

            def log_message(self, *a): pass
        s = HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        env = {"BOT_TOKEN": "T", "CHAT_ID": "1, 2", "no_proxy": "127.0.0.1",
               "TELEGRAM_API": f"http://127.0.0.1:{s.server_port}"}
        with fake(), mock.patch.dict(os.environ, env), mock.patch("sys.argv", ["bot.py"]):
            bot.main()
        s.shutdown(); s.server_close()
        self.assertEqual([p for p, _ in got],
                         [f"/botT/{m}" for m in ("getChat", "sendMessage", "pinChatMessage")] * 2)
        self.assertEqual(got[4][1]["chat_id"], ["2"])


if __name__ == "__main__":
    unittest.main()
