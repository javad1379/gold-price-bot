/**
 * قیمت زندهٔ طلا و دلار در تلگرام — برای Google Apps Script
 *
 * یک پیام در روز می‌فرستد و همان پیام را هر ۳ دقیقه به‌روز می‌کند.
 * BOT_TOKEN و CHAT_ID را در Project Settings > Script Properties بگذارید،
 * بعد تابع setup را یک بار اجرا کنید. برای توقف، تابع stop را اجرا کنید.
 */
const ITEMS = [
  ['geram18', 'طلای ۱۸ عیار (گرم)'],
  ['price_dollar_rl', 'دلار'],
];
const EVERY_MINUTES = 3;
const NEW_MESSAGE_HOUR = 9; // هر روز از این ساعت (تهران) پیام تازه شروع می‌شود
const TGJU_URL = 'https://call1.tgju.org/ajax.json';
const WEEKDAYS = ['یکشنبه', 'دوشنبه', 'سه‌شنبه', 'چهارشنبه', 'پنجشنبه', 'جمعه', 'شنبه'];

function setup() {
  stop();
  PropertiesService.getScriptProperties().deleteProperty('LAST_RUN');
  update(); // اگر توکن یا شناسه اشتباه باشد، همین‌جا خطا می‌دهد
  // Apps Script بازهٔ ۳ دقیقه‌ای ندارد؛ هر دقیقه بیدار می‌شود و update فاصله را رعایت می‌کند
  ScriptApp.newTrigger('update').timeBased().everyMinutes(1).create();
}

function stop() {
  ScriptApp.getProjectTriggers()
    .filter(t => t.getHandlerFunction() === 'update')
    .forEach(t => ScriptApp.deleteTrigger(t));
}

function update() {
  const lock = LockService.getScriptLock();
  if (!lock.tryLock(1000)) return;
  try {
    const props = PropertiesService.getScriptProperties();
    const now = Date.now();
    // ۳۰ ثانیه ارفاق، چون زمان بیدار شدن دقیق نیست
    if (now - Number(props.getProperty('LAST_RUN') || 0) < EVERY_MINUTES * 60000 - 30000) return;
    props.setProperty('LAST_RUN', String(now));

    const token = (props.getProperty('BOT_TOKEN') || '').trim();
    const chats = (props.getProperty('CHAT_ID') || '').split(',').map(c => c.trim()).filter(Boolean);
    if (!token || !chats.length) throw new Error('BOT_TOKEN یا CHAT_ID در Script Properties نیست');

    const text = buildReport(fetchPrices(), now);
    if (!text) return; // tgju پاسخ نداد؛ پیام قبلی با ساعت خودش می‌ماند

    const day = tehran(now - NEW_MESSAGE_HOUR * 3600000).date;
    let state = JSON.parse(props.getProperty('STATE') || '{}');
    if (state.day !== day) state = { day: day, ids: {} };
    const errors = [];
    chats.forEach(chat => {
      try {
        state.ids[chat] = show(token, chat, state.ids[chat], text);
      } catch (e) {
        errors.push(e.message);
      }
    });
    props.setProperty('STATE', JSON.stringify(state));
    if (errors.length) throw new Error(errors.join(' | '));
  } finally {
    lock.releaseLock();
  }
}

/** پیام را ویرایش می‌کند؛ اگر پیامی نبود یا پاک شده بود، پیام تازه می‌فرستد. */
function show(token, chat, messageId, text) {
  if (messageId) {
    const r = telegram(token, 'editMessageText', { chat_id: chat, message_id: messageId, text: text });
    if (r.ok || /not modified/i.test(r.description)) return messageId;
    if (!/message to edit not found|can't be edited|MESSAGE_ID_INVALID/i.test(r.description)) {
      throw new Error('تلگرام: ' + r.description);
    }
  }
  const sent = telegram(token, 'sendMessage', { chat_id: chat, text: text });
  if (!sent.ok) throw new Error('تلگرام: ' + sent.description);
  return sent.result.message_id;
}

function telegram(token, method, payload) {
  const r = UrlFetchApp.fetch('https://api.telegram.org/bot' + token + '/' + method, {
    method: 'post', contentType: 'application/json',
    payload: JSON.stringify(payload), muteHttpExceptions: true,
  });
  return JSON.parse(r.getContentText());
}

function fetchPrices() {
  try {
    const r = UrlFetchApp.fetch(TGJU_URL, { muteHttpExceptions: true });
    return JSON.parse(r.getContentText()).current;
  } catch (e) {
    console.error('خطا در دریافت از tgju: ' + e.message);
    return null;
  }
}

function buildReport(current, now) {
  if (!current) return null;
  const t = tehran(now);
  const lines = [];
  ITEMS.forEach(([key, title]) => {
    const row = current[key];
    const price = row ? Number(String(row.p).replace(/,/g, '')) / 10 : NaN; // ریال به تومان
    if (!(price > 0)) return;
    const pct = Math.abs(Number(row.dp)) || 0;
    const mark = !pct ? '⚪️' : (row.dt === 'low' ? '🔴 −' : '🟢 +') + pct.toFixed(2).replace('.', '٫') + '٪';
    const old = String(row.ts || '').slice(0, 10);
    const note = old && old < t.date ? ' (قیمت ' + (row.t || old) + ')' : '';
    const amount = String(Math.round(price)).replace(/\B(?=(\d{3})+$)/g, '٬');
    lines.push('▫️ ' + title + ': ' + fa(amount) + ' تومان ' + fa(mark) + note);
  });
  if (!lines.length) return null;
  return ['🥇 قیمت طلا و دلار', fa(t.weekday + ' ' + t.jalali), ''].concat(
    lines, ['', '🔄 آخرین به‌روزرسانی: ' + fa(t.time)]).join('\n');
}

function fa(s) {
  return String(s).replace(/\d/g, d => '۰۱۲۳۴۵۶۷۸۹'[d]);
}

function tehran(ms) {
  const d = new Date(ms + 3.5 * 3600000);
  const iso = d.toISOString();
  return {
    date: iso.slice(0, 10), time: iso.slice(11, 16), weekday: WEEKDAYS[d.getUTCDay()],
    jalali: jalali(d.getUTCFullYear(), d.getUTCMonth() + 1, d.getUTCDate()),
  };
}

function jalali(y, m, d) {
  const div = (a, b) => Math.floor(a / b);
  const before = [0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334];
  const y2 = m > 2 ? y + 1 : y;
  let days = 355666 + 365 * y + div(y2 + 3, 4) - div(y2 + 99, 100) + div(y2 + 399, 400) + d + before[m - 1];
  let jy = -1595 + 33 * div(days, 12053);
  days %= 12053;
  jy += 4 * div(days, 1461);
  days %= 1461;
  if (days > 365) { jy += div(days - 1, 365); days = (days - 1) % 365; }
  const jm = days < 186 ? 1 + div(days, 31) : 7 + div(days - 186, 30);
  const jd = 1 + (days < 186 ? days % 31 : (days - 186) % 30);
  return [jy, String(jm).padStart(2, '0'), String(jd).padStart(2, '0')].join('/');
}
