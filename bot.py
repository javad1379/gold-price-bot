#!/usr/bin/env python3
"""ربات گزارش روزانهٔ قیمت طلا و سکه در تلگرام (بدون نیاز به نصب کتابخانه).

    python bot.py --print     نمایش گزارش، بدون ارسال
    python bot.py --chat-id   پیدا کردن شناسهٔ چت (بعد از فرستادن یک پیام به ربات)
    python bot.py             ارسال گزارش به تلگرام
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
GOLD = [
    ("geram18", "طلای ۱۸ عیار (گرم)", "تومان"),
    ("mesghal", "مثقال طلا", "تومان"),
    ("sekee", "سکه امامی", "تومان"),
    ("nim", "نیم‌سکه", "تومان"),
    ("rob", "ربع‌سکه", "تومان"),
    ("ons", "انس جهانی", "دلار"),
]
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
    for key, title, unit in GOLD:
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
    stamp = f"{WEEKDAYS[now.weekday()]} {y}/{m:02}/{d:02}، ساعت {now:%H:%M}".translate(FA)
    return "\n".join(["🥇 قیمت طلا و سکه", stamp, ""] + lines)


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
        sys.exit(f"تلگرام خطا داد ({e.code}): {e.read().decode(errors='replace')}")
    except OSError as e:
        sys.exit(f"اتصال به تلگرام برقرار نشد: {e}")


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
    report = build_report()
    if report is None:
        sys.exit("قیمتی از tgju دریافت نشد؛ گزارشی ارسال نشد.")
    if dry:
        print(report)
        return
    for cid in chat_ids:
        telegram("sendMessage", chat_id=cid, text=report)
    print("گزارش ارسال شد.")


if __name__ == "__main__":
    main()
