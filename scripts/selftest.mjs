// Interactive self-test for China Arrival Guide (optional quality gate).
//
// Drives the three tools and the page shell in headless Chrome over CDP with
// realistic input events, and scans key breakpoints for horizontal overflow.
// Static files are served by a tiny built-in Node server (no Python needed);
// Chrome must be installed. Run from the repository root:
//
//   node scripts/selftest.mjs            # serves on :8899, CDP on :9797
//   node scripts/selftest.mjs 8899 9797  # explicit ports
//
// Exit code 0 when every assertion passes. This is not part of check-site.py
// because it needs a browser; run it after tool or layout changes.

import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import { spawn } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const ROOT = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const HTTP_PORT = Number(process.argv[2] || 8899);
const CDP_PORT = Number(process.argv[3] || 9797);
const CHROME = process.env.CHROME_PATH || 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe';
const udd = path.join(process.env.TEMP || 'C:\\Windows\\Temp', `chr-selftest-${CDP_PORT}`);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const MIME = {
  '.html': 'text/html; charset=utf-8', '.css': 'text/css; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8', '.json': 'application/json; charset=utf-8',
  '.txt': 'text/plain; charset=utf-8', '.xml': 'application/xml; charset=utf-8',
  '.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg',
  '.webp': 'image/webp', '.svg': 'image/svg+xml', '.woff2': 'font/woff2',
};

function serve() {
  return new Promise((resolve) => {
    const server = http.createServer((req, res) => {
      let p;
      try { p = decodeURIComponent(new URL(req.url, 'http://x').pathname); } catch { p = '/'; }
      if (p.endsWith('/')) p += 'index.html';
      const file = path.join(ROOT, p);
      if (!file.startsWith(ROOT) || !fs.existsSync(file) || !fs.statSync(file).isFile()) {
        res.writeHead(404); res.end('not found'); return;
      }
      res.writeHead(200, { 'content-type': MIME[path.extname(file)] || 'application/octet-stream' });
      fs.createReadStream(file).pipe(res);
    });
    server.listen(HTTP_PORT, '127.0.0.1', () => resolve(server));
  });
}

async function getPageWs() {
  for (let i = 0; i < 80; i++) {
    try {
      const list = await (await fetch(`http://127.0.0.1:${CDP_PORT}/json/list`)).json();
      const page = list.find((t) => t.type === 'page' && t.webSocketDebuggerUrl);
      if (page) return page.webSocketDebuggerUrl;
    } catch {}
    await sleep(250);
  }
  throw new Error('no CDP page target');
}
function cdp(ws) {
  let id = 0; const pending = new Map();
  ws.addEventListener('message', (ev) => {
    const m = JSON.parse(ev.data);
    if (m.id && pending.has(m.id)) {
      const { resolve, reject } = pending.get(m.id); pending.delete(m.id);
      m.error ? reject(new Error(m.error.message)) : resolve(m.result);
    }
  });
  return (method, params = {}) => new Promise((resolve, reject) => {
    const mid = ++id; pending.set(mid, { resolve, reject });
    ws.send(JSON.stringify({ id: mid, method, params }));
  });
}

const results = [];
function check(name, ok, detail) {
  results.push([name, !!ok]);
  console.log(`${ok ? 'PASS' : 'FAIL'}  ${name}${detail ? '  :: ' + detail : ''}`);
}

const server = await serve();
const base = `http://127.0.0.1:${HTTP_PORT}`;
const proc = spawn(CHROME, [
  '--headless=new', '--disable-gpu', '--no-first-run', '--no-default-browser-check',
  `--user-data-dir=${udd}`, `--remote-debugging-port=${CDP_PORT}`, 'about:blank',
], { stdio: 'ignore' });

try {
  const ws = new WebSocket(await getPageWs());
  await new Promise((res, rej) => { ws.addEventListener('open', res); ws.addEventListener('error', rej); });
  const send = cdp(ws);
  await send('Page.enable');
  await send('Runtime.enable');

  const ev = async (expr) => {
    const r = await send('Runtime.evaluate', { expression: expr, returnByValue: true, awaitPromise: true });
    if (r.exceptionDetails) throw new Error(r.exceptionDetails.text || 'eval error');
    return r.result.value;
  };
  const nav = async (p, wait = 2000) => {
    await send('Page.navigate', { url: base + p }); await sleep(wait);
    const loc = await ev('location.href');
    if (!String(loc).startsWith(base)) throw new Error(`bad location ${loc}`);
  };
  const q = (sel) => ev(`(()=>{const e=document.querySelector(${JSON.stringify(sel)});return e?e.textContent:null;})()`);
  const setVal = (sel, val) => ev(`(()=>{
    const el=document.querySelector(${JSON.stringify(sel)});
    const proto=el instanceof HTMLSelectElement?HTMLSelectElement.prototype:HTMLInputElement.prototype;
    Object.getOwnPropertyDescriptor(proto,'value').set.call(el, ${JSON.stringify(val)});
    el.dispatchEvent(new Event('input',{bubbles:true}));
    el.dispatchEvent(new Event('change',{bubbles:true}));
    return el.value;})()`);
  const click = (sel) => ev(`(()=>{document.querySelector(${JSON.stringify(sel)}).click();return 1;})()`);

  const rates = await (await fetch(base + '/assets/data/rates.json')).json();
  const fmt = (v, code) => v.toLocaleString('en-US', { maximumFractionDigits: /^(JPY|KRW)$/.test(code) ? 0 : 2 });
  const fmtUnit = (v) => v.toLocaleString('en-US', { maximumFractionDigits: Math.abs(v) >= 100 ? 2 : 4 });

  // ---------------- visa checker ----------------
  await nav('/tools/visa-checker/', 3000);
  const optCount = await ev('document.querySelectorAll("#country-list option").length');
  check('visa: datalist built from policy.json', optCount > 50, `${optCount} options`);
  const lv = await q('#last-verified');
  check('visa: last-verified stamped', /^\d{4}-\d{2}-\d{2}$/.test(lv || ''), lv);

  await setVal('#nationality', 'Germany');
  await click('#checker-form button[type=submit]'); await sleep(300);
  let txt = await q('#result');
  const cls = await ev('[...document.querySelectorAll("#result .notice")].map(n=>n.className).join("|")');
  check('visa: Germany+tourism -> unilateral waiver', /without a visa/i.test(txt) && /notice ok/.test(cls), (txt || '').slice(0, 60).replace(/\s+/g, ' '));

  await click('#transit');
  await click('#checker-form button[type=submit]'); await sleep(300);
  check('visa: transit checkbox adds 240-hour notice', /transiting China to a third country/i.test(await q('#result') || ''));
  await click('#transit');

  await setVal('#nationality', 'USA');
  await click('#checker-form button[type=submit]'); await sleep(300);
  check('visa: alias USA resolves to united states', /without a visa/i.test(await q('#result') || ''));

  await setVal('#nationality', 'Atlantis');
  await click('#checker-form button[type=submit]'); await sleep(300);
  check('visa: unknown country -> no-match warning', /No general visa-free entry found/i.test(await q('#result') || ''));

  await click('#group');
  await click('#checker-form button[type=submit]'); await sleep(300);
  check('visa: group checkbox adds regional schemes', /organised tour group/i.test(await q('#result') || ''));
  await click('#group');

  await click('#live');
  await setVal('#nationality', ''); await sleep(180);
  check('visa: live mode re-renders on clear', /Enter your country/i.test(await q('#result') || ''));
  await setVal('#nationality', 'Japan'); await sleep(250);
  check('visa: live mode matches Japan without submit', /without a visa/i.test(await q('#result') || ''));
  await click('#live');

  await setVal('#nationality', '<img src=x onerror="window.__xss=1">');
  await click('#checker-form button[type=submit]'); await sleep(300);
  const xss = await ev('window.__xss === undefined');
  check('visa: markup input rendered as text, no script exec', xss && /No general visa-free entry found/i.test(await q('#result') || ''), `xssFlag=${xss}`);

  await setVal('#nationality', 'x'.repeat(200));
  await click('#checker-form button[type=submit]'); await sleep(250);
  check('visa: 200-char input handled', /No general visa-free entry found/i.test(await q('#result') || ''));

  await setVal('#nationality', '  gErMaNy  ');
  await click('#checker-form button[type=submit]'); await sleep(250);
  check('visa: case/space-insensitive match still hits', /without a visa/i.test(await q('#result') || ''));

  // ---------------- currency converter ----------------
  await nav('/tools/currency-converter/', 2400);
  let out = await q('#fx-result');
  check('currency: default 100 CNY -> USD rendered', /100\s*CNY/.test(out || '') && /USD/.test(out || ''), (out || '').slice(0, 80).replace(/\s+/g, ' '));
  check('currency: default figure correct', (out || '').includes(fmt(100 * rates.rates.USD, 'USD')), `expect ${fmt(100 * rates.rates.USD, 'USD')}`);

  await setVal('#amount', 'abc'); await sleep(150);
  check('currency: non-numeric amount clears stale result', (await q('#fx-result') || '').trim() === '');

  await setVal('#amount', '200'); await sleep(150);
  out = await q('#fx-result');
  check('currency: amount 200 updates result', (out || '').includes(fmt(200 * rates.rates.USD, 'USD')), `expect ${fmt(200 * rates.rates.USD, 'USD')}`);

  await setVal('#to', 'EUR'); await sleep(150);
  out = await q('#fx-result');
  check('currency: switch to EUR converts', (out || '').includes(fmt(200 * rates.rates.EUR, 'EUR')), `expect ${fmt(200 * rates.rates.EUR, 'EUR')}`);

  await setVal('#to', 'JPY'); await sleep(150);
  out = await q('#fx-result');
  check('currency: JPY shows whole numbers', (out || '').includes(fmt(200 * rates.rates.JPY, 'JPY')), `expect ${fmt(200 * rates.rates.JPY, 'JPY')}`);

  await setVal('#amount', '0'); await setVal('#to', 'EUR'); await sleep(150);
  out = await q('#fx-result');
  const unitLine = (out || '').match(/1 CNY = ([\d.,]+) EUR/);
  const unitExpect = fmtUnit(rates.rates.EUR);
  check('currency: unit rate stays truthful at amount 0', !!unitLine && unitLine[1] === unitExpect, `expect "1 CNY = ${unitExpect} EUR" got "${unitLine ? unitLine[0] : 'none'}"`);

  await setVal('#amount', '-10'); await sleep(150);
  out = await q('#fx-result');
  check('currency: negative amount converts without error', /-10\s*CNY/.test(out || '') && /EUR/.test(out || ''), (out || '').slice(0, 60).replace(/\s+/g, ' '));

  await setVal('#amount', '1e15'); await sleep(150);
  out = await q('#fx-result');
  check('currency: huge amount renders', /EUR/.test(out || '') && out.length > 20, (out || '').slice(0, 60).replace(/\s+/g, ' '));

  for (const [f, t] of [['USD', 'EUR'], ['JPY', 'KRW'], ['CNY', 'USD']]) { await setVal('#from', f); await setVal('#to', t); }
  await sleep(150);
  out = await q('#fx-result');
  check('currency: rapid from/to switches stay consistent', /CNY/.test(out || '') && /USD/.test(out || ''), (out || '').slice(0, 70).replace(/\s+/g, ' '));

  await setVal('#amount', '200');
  await click('#currency-form button[type=submit]'); await sleep(150);
  check('currency: submit button still converts', (await q('#fx-result') || '').includes(fmt(200 * rates.rates.USD, 'USD')));

  // ---------------- packing checklist ----------------
  await nav('/tools/packing-checklist/', 1800);
  await ev('localStorage.clear()');
  await nav('/tools/packing-checklist/', 1500);
  check('checklist: initial count 0 / 18', (await q('#pack-count')) === '0 / 18');
  const lv2 = await q('#last-verified');
  check('checklist: last-verified stamped', /^\d{4}-\d{2}-\d{2}$/.test(lv2 || ''), lv2);

  await click('#pack-form input[type=checkbox]'); await sleep(120);
  const w1 = await ev('document.getElementById("pack-bar").style.width');
  check('checklist: tick -> 1 / 18 and bar width', (await q('#pack-count')) === '1 / 18' && /^6%$/.test(w1), `count=${await q('#pack-count')} bar=${w1}`);

  await nav('/tools/packing-checklist/', 1500);
  check('checklist: survives reload (localStorage)', (await q('#pack-count')) === '1 / 18');

  await ev('localStorage.setItem("cag-packing-v1","not json")');
  await nav('/tools/packing-checklist/', 1500);
  check('checklist: corrupted localStorage -> clean empty state', (await q('#pack-count')) === '0 / 18');

  await ev('localStorage.setItem("cag-packing-v1", JSON.stringify({items:["__nope__"]}))');
  await nav('/tools/packing-checklist/', 1500);
  check('checklist: unknown stored ids filtered out', (await q('#pack-count')) === '0 / 18');

  await ev('localStorage.removeItem("cag-packing-v1")');
  await nav('/tools/packing-checklist/', 1500);
  await click('#pack-all'); await sleep(120);
  check('checklist: tick all works after bad-storage recovery', (await q('#pack-count')) === '18 / 18');

  await click('#pack-reset'); await sleep(120);
  check('checklist: reset -> 0 / 18', (await q('#pack-count')) === '0 / 18');

  // ---------------- breakpoint overflow scan ----------------
  const widths = [390, 560, 767, 768, 820, 900, 1024, 1440];
  const offenderJs = `(()=>{
    const vw=document.documentElement.clientWidth, out=[];
    document.querySelectorAll('body *').forEach(el=>{
      if(el.closest('.site-nav')||el.classList.contains('skip-link')||el.closest('.diagram')) return;
      const r=el.getBoundingClientRect();
      if(r.width===0&&r.height===0) return;
      if(r.right>vw+1||r.left<-1){
        const cls=(typeof el.className==='string'&&el.className.trim())?'.'+el.className.trim().split(/\\s+/).join('.'):'';
        out.push(el.tagName.toLowerCase()+(el.id?'#'+el.id:'')+cls+' L'+Math.round(r.left)+' R'+Math.round(r.right));
      }
    });
    return JSON.stringify(out.slice(0,6));
  })()`;
  console.log('\n-- breakpoint scan (home) --');
  let overflowSeen = false;
  for (const w of widths) {
    await send('Emulation.setDeviceMetricsOverride', { width: w, height: 900, deviceScaleFactor: 1, mobile: w < 500 });
    await nav('/', 1400);
    const meta = JSON.parse(await ev('JSON.stringify({iw:document.documentElement.clientWidth,sw:document.documentElement.scrollWidth})'));
    const off = await ev(offenderJs);
    const flag = meta.sw <= w + 1 ? 'OK ' : 'OVERFLOW';
    if (meta.sw > w + 1) overflowSeen = true;
    console.log(`  w=${w}  ${flag} iw=${meta.iw} sw=${meta.sw}  offenders=${off}`);
  }
  await send('Emulation.clearDeviceMetricsOverride');
  check('layout: no horizontal overflow at 8 breakpoints', !overflowSeen);

  // ---------------- reduced motion & print ----------------
  await send('Emulation.setDeviceMetricsOverride', { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
  await send('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-reduced-motion', value: 'reduce' }] });
  await nav('/', 2000);
  const rm = JSON.parse(await ev(`JSON.stringify({noMotion:document.documentElement.classList.contains('no-motion'),mq:window.matchMedia('(prefers-reduced-motion: reduce)').matches,reveals:document.querySelectorAll('[data-reveal]').length})`));
  check('a11y: reduced-motion disables reveal and flags no-motion', rm.noMotion && rm.mq && rm.reveals === 0, JSON.stringify(rm));
  await send('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-reduced-motion', value: 'no-preference' }] });
  await nav('/', 2000);
  const nm = JSON.parse(await ev(`JSON.stringify({noMotion:document.documentElement.classList.contains('no-motion'),reveals:document.querySelectorAll('[data-reveal]').length})`));
  check('motion: normal mode arms reveal blocks', !nm.noMotion && nm.reveals > 0, JSON.stringify(nm));

  await nav('/guides/transit-visa/', 2200);
  let printOk = false, printDetail = 'emulation unsupported';
  try {
    await send('Emulation.setEmulatedMedia', { media: 'print' });
    await sleep(400);
    printDetail = await ev(`JSON.stringify({
      nav:getComputedStyle(document.querySelector('.site-nav')).display,
      footer:getComputedStyle(document.querySelector('.site-footer')).display,
      breadcrumbs:(document.querySelector('.breadcrumbs')?getComputedStyle(document.querySelector('.breadcrumbs')).display:'absent') })`);
    const p = JSON.parse(printDetail);
    printOk = p.nav === 'none' && p.footer === 'none';
    await send('Emulation.setEmulatedMedia', { media: 'screen' });
  } catch (e) { printDetail = String(e.message); }
  check('print: nav and footer hidden in print media', printOk, printDetail);

  ws.close();
} catch (e) {
  console.error('HARNESS ERROR:', e.message);
  process.exitCode = 2;
} finally {
  const fails = results.filter((r) => !r[1]).length;
  console.log(`\n==== ${results.length - fails}/${results.length} passed, ${fails} failed ====`);
  if (fails > 0 && process.exitCode === 0) process.exitCode = 1;
  proc.kill();
  server.close();
  await sleep(400);
}
