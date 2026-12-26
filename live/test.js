// node live/test.js [ajax.json] — اجرای Code.gs با سرویس‌های ساختگی گوگل
const fs = require('fs'), vm = require('vm'), assert = require('assert'), path = require('path');
let now = Date.parse('2026-12-26T06:00:00Z'), calls = [], reply = {}, tgju, nextId = 1, triggers = [];
const store = { BOT_TOKEN: 'T', CHAT_ID: '5' };
const good = { current: {
  geram18: { p: '249,314,000', dp: 1.2, dt: 'high', ts: '2026-12-26 09:29:00', t: '09:29' },
  price_dollar_rl: { p: '2,897,100', dp: 0.5, dt: 'low', ts: '2026-12-24 00:00:00', t: '۳ دی' } } };
tgju = JSON.stringify(good);
class FakeDate extends Date { static now() { return now; } }
const ctx = { console: { error() {} }, Date: FakeDate,
  LockService: { getScriptLock: () => ({ tryLock: () => true, releaseLock() {} }) },
  PropertiesService: { getScriptProperties: () => ({ getProperty: k => store[k] ?? null,
    setProperty: (k, v) => { store[k] = v; }, deleteProperty: k => { delete store[k]; } }) },
  ScriptApp: { getProjectTriggers: () => [...triggers],
    deleteTrigger: t => { triggers = triggers.filter(x => x !== t); },
    newTrigger: f => ({ timeBased: () => ({ everyMinutes: n => ({ create: () => triggers.push({ n, getHandlerFunction: () => f }) }) }) }) },
  UrlFetchApp: { fetch: (url, o) => { let body = tgju;
    if (url.includes('telegram')) { const m = url.split('/').pop(); calls.push([m, JSON.parse(o.payload)]);
      body = JSON.stringify(reply[m] || { ok: true, result: { message_id: nextId++ } }); }
    return { getContentText: () => body }; } } };
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(path.join(__dirname, 'Code.gs'), 'utf8'), ctx);
const tick = min => { now += min * 60000; calls = []; ctx.update(); return calls.map(c => c[0]).join(); };

calls = []; ctx.setup(); ctx.setup();
assert.equal(triggers.length, 1); assert.equal(triggers[0].n, 5);
assert.deepEqual(calls.map(c => c[0]), ['sendMessage', 'editMessageText']);
const text = calls[0][1].text;
assert(text.includes('شنبه ۱۴۰۵/۱۰/۰۵'));
assert(text.includes('۲۴٬۹۳۱٬۴۰۰ تومان 🟢 +۱٫۲۰٪\n'));
assert(text.includes('دلار: ۲۸۹٬۷۱۰ تومان 🔴 −۰٫۵۰٪ (قیمت ۳ دی)'));
assert(text.includes('به‌روزرسانی: ۰۹:۳۰'));
assert.deepEqual([tick(2), tick(3), tick(1), tick(4)], ['', 'editMessageText', '', 'editMessageText']);
tgju = '<html>'; assert.equal(tick(5), ''); tgju = JSON.stringify(good);
reply.editMessageText = { ok: false, description: 'Bad Request: message to edit not found' };
assert.equal(tick(5), 'editMessageText,sendMessage');
reply.editMessageText = { ok: false, description: 'Too Many Requests' };
assert.throws(() => tick(5), /Too Many/); assert.deepEqual(calls.map(c => c[0]), ['editMessageText']);
reply = {}; assert.equal(tick(14 * 60 + 30), 'editMessageText'); // نیمه‌شب: همان پیام
assert.equal(tick(10 * 60), 'sendMessage'); // بعد از ۹ صبح: پیام تازه
ctx.stop(); assert.equal(triggers.length, 0);
if (process.argv[2]) console.log(ctx.buildReport(JSON.parse(fs.readFileSync(process.argv[2])).current, new Date().getTime()));
console.log('OK');
