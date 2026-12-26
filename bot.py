#!/usr/bin/env python3
"""ربات گزارش روزانهٔ قیمت طلا و دلار در تلگرام (بدون نیاز به نصب کتابخانه).

    python bot.py --print     نمایش گزارش، بدون ارسال
    python bot.py --chat-id   پیدا کردن شناسهٔ چت (بعد از فرستادن یک پیام به ربات)
    python bot.py             به‌روز کردن پیام امروز (یا ارسال آن، اگر هنوز نیست)
"""
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

# ---- برای کم یا زیاد کردن موارد، همین فهرست را تغییر دهید ----
# (شناسه در tgju، عنوان، واحد). قیمت‌های ریالی tgju به تومان تبدیل می‌شوند.
ITEMS = [
    ("geram18", "طلای ۱۸ عیار (گرم)", "تومان"),
    ("price_dollar_rl", "دلار", "تومان"),
]
TITLE = "🥇 قیمت طلا و دلار"
NEW_MESSAGE_HOUR = 9  # هر روز از این ساعت (تهران) پیام تازه شروع می‌شود
TGJU_URL = "https://call1.tgju.org/ajax.json"
TEHRAN = timezone(timedelta(hours=3, minutes=30))
WEEKDAYS = ["دوشنبه", "سه‌شنبه", "چهارشنبه", "پنجشنبه", "جمعه", "شنبه", "یکشنبه"]
FA = str.maketrans("0123456789,.", "۰۱۲۳۴۵۶۷۸۹٬٫")


def get_json(url, tries=3):
    for attempt in range(tries):
        try:
            req = urllib.request.Request(
                url, headers={"User-Agent": "Mozilla/5.0 price-bot", "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=20) as r:
                return json.load(r)
        except (OSError, ValueError):
            if attempt == tries - 1:
                raise
            time.sleep(2 * (attempt + 1))


def num(value):
    return float(str(value).replace(",", ""))


def fmt(value):
    text = f"{value:,.0f}" if abs(value) >= 1000 else f"{value:,.2f}".rstrip("0").rstrip(".")
    return text.translate(FA)


def change(pct):
    if pct is None:
        return ""
    if abs(pct) < 0.005:
        return " ⚪️"
    sign = "🟢 +" if pct > 0 else "🔴 −"
    return f" {sign}{abs(pct):.2f}".translate(FA) + "٪"


def jalali(d):
    """تبدیل تاریخ میلادی به شمسی."""
    days_before = [0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334]
    gy2 = d.year + 1 if d.month > 2 else d.year
    days = (355666 + 365 * d.year + (gy2 + 3) // 4 - (gy2 + 99) // 100
            + (gy2 + 399) // 400 + d.day + days_before[d.month - 1])
    jy = -1595 + 33 * (days // 12053)
    days %= 12053
    jy += 4 * (days // 1461)
    days %= 1461
    if days > 365:
        jy += (days - 1) // 365
        days = (days - 1) % 365
    if days < 186:
        return jy, 1 + days // 31, 1 + days % 31
    return jy, 7 + (days - 186) // 30, 1 + (days - 186) % 30


def price_lines(current, today):
    lines = []
    for key, title, unit in ITEMS:
        try:
            row = current[key]
            price = num(row["p"])
        except (KeyError, TypeError, ValueError):
            print(f"هشدار: «{key}» در پاسخ tgju نبود", file=sys.stderr)
            continue
        try:
            pct = abs(num(row["dp"])) * (-1 if row.get("dt") == "low" else 1)
        except (KeyError, TypeError, ValueError):
            pct = None
        if unit == "تومان":
            price /= 10
        # وقتی بازار بسته است tgju قیمت روز قبل را می‌دهد؛ تاریخ آن را نشان بده
        old = str(row.get("ts", ""))[:10]
        note = f" (قیمت {row.get('t') or old})" if old and old < today else ""
        lines.append(f"▫️ {title}: {fmt(price)} {unit}{change(pct)}{note}")
    return lines


def build_report(now=None):
    now = now or datetime.now(TEHRAN)
    try:
        lines = price_lines(get_json(TGJU_URL)["current"], now.strftime("%Y-%m-%d"))
    except Exception as e:
        print(f"خطا در دریافت از tgju: {e}", file=sys.stderr)
        return None
    if not lines:
        return None
    y, m, d = jalali(now)
    day = f"{WEEKDAYS[now.weekday()]} {y}/{m:02}/{d:02}".translate(FA)
    clock = f"🔄 آخرین به‌روزرسانی: {now:%H:%M}".translate(FA)
    return "\n".join([TITLE, day, ""] + lines + ["", clock])


class TelegramError(Exception):
    pass


def telegram(method, **params):
    token = os.environ.get("BOT_TOKEN", "").strip()
    if not token:
        sys.exit("متغیر BOT_TOKEN تنظیم نشده است.")
    base = os.environ.get("TELEGRAM_API", "https://api.telegram.org").rstrip("/")
    try:
        with urllib.request.urlopen(f"{base}/bot{token}/{method}",
                                    urllib.parse.urlencode(params).encode(), timeout=30) as r:
            return json.load(r)["result"]
    except urllib.error.HTTPError as e:
        raise TelegramError(f"تلگرام خطا داد ({e.code}): {e.read().decode(errors='replace')}")
    except OSError as e:
        raise TelegramError(f"اتصال به تلگرام برقرار نشد: {e}")


def publish(chat_id, text, now):
    """پیام امروز را ویرایش می‌کند؛ اگر نبود، پیام تازه می‌فرستد و سنجاق می‌کند.

    پیام سنجاق‌شده نقش حافظه را دارد، پس بین اجراها فایلی ذخیره نمی‌شود.
    """
    def day(t):
        return (t - timedelta(hours=NEW_MESSAGE_HOUR)).date()

    pinned = telegram("getChat", chat_id=chat_id).get("pinned_message") or {}
    if not pinned.get("text", "").startswith(TITLE):
        pinned = {}
    if pinned and day(datetime.fromtimestamp(pinned["date"], TEHRAN)) == day(now):
        try:
            telegram("editMessageText", chat_id=chat_id, message_id=pinned["message_id"], text=text)
            return "به‌روز شد"
        except TelegramError as e:
            if "not modified" in str(e):
                return "تغییری نداشت"
            if "message to edit not found" not in str(e) and "can't be edited" not in str(e):
                raise
    sent = telegram("sendMessage", chat_id=chat_id, text=text)
    try:
        telegram("pinChatMessage", chat_id=chat_id, message_id=sent["message_id"],
                 disable_notification="true")
    except TelegramError:
        # بدون سنجاق، هر اجرا یک پیام تازه می‌فرستاد
        telegram("deleteMessage", chat_id=chat_id, message_id=sent["message_id"])
        raise
    if pinned:
        try:
            telegram("unpinChatMessage", chat_id=chat_id, message_id=pinned["message_id"])
        except TelegramError as e:
            print(f"هشدار: {e}", file=sys.stderr)
    return "پیام تازه ارسال شد"


def main():
    if "--chat-id" in sys.argv:
        chats = {}
        for u in telegram("getUpdates"):
            msg = u.get("message") or u.get("channel_post")
            if msg:
                chats[msg["chat"]["id"]] = msg["chat"].get("title") or msg["chat"].get("first_name", "")
        for cid, name in chats.items():
            print(cid, name)
        if not chats:
            print("پیامی پیدا نشد. اول در تلگرام به ربات پیام بدهید.")
        return
    dry = "--print" in sys.argv
    chat_ids = [c.strip() for c in os.environ.get("CHAT_ID", "").split(",") if c.strip()]
    if not dry and not chat_ids:
        sys.exit("متغیر CHAT_ID تنظیم نشده است.")
    now = datetime.now(TEHRAN)
    report = build_report(now)
    if report is None:
        sys.exit("قیمتی از tgju دریافت نشد؛ گزارشی ارسال نشد.")
    if dry:
        print(report)
        return
    failed = False
    for i, cid in enumerate(chat_ids, 1):
        try:
            print(f"گیرندهٔ {i}: {publish(cid, report, now)}")
        except TelegramError as e:
            failed = True
            print(f"گیرندهٔ {i}: {e}", file=sys.stderr)
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    try:
        main()
    except TelegramError as error:
        sys.exit(str(error))
