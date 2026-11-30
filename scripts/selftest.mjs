// Interactive self-test for China Arrival Guide (optional quality gate).
//
// Two modes, both driving headless Chrome over CDP (no Python needed; Chrome
// must be installed). Test mode serves the tree itself via the built-in Node
// server; scan mode can run against either that local server or a deployed
// site with --base:
//
//   node scripts/selftest.mjs [test] [httpPort] [cdpPort]
//       Drives the three tools with realistic input events and scans key
//       breakpoints for horizontal overflow. Defaults: http :8899, CDP :9797.
//
//   node scripts/selftest.mjs scan [httpPort] [cdpPort]
//   node scripts/selftest.mjs scan --base https://host.example/ [cdpPort]
//       Loads every page once (each directory's index.html + 404.html),
//       waiting for load completion plus a settle beat, and flags any console
//       error, uncaught exception, failed request, non-200 document, or
//       broken page chrome (missing h1 / footer / nav / last-verified stamp).
//       With --base the page list still comes from the local tree, so the
//       deployed copy is checked against what was just built; caching is
//       disabled so the CDN cannot mask a bad deploy.
//
// Exit code 0 when every assertion passes. This is not part of check-site.py
// because it needs a browser; run it after tool or layout changes.

import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import { spawn } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const ROOT = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const _argv = process.argv.slice(2);
const MODE = ['test', 'scan'].includes(_argv[0]) ? _argv.shift() : 'test';
let REMOTE_BASE = '';
const bi = _argv.indexOf('--base');
if (bi !== -1) { REMOTE_BASE = _argv.splice(bi, 2)[1] || ''; }
const _nums = _argv.map(Number).filter((n) => Number.isFinite(n) && n > 0);
const HTTP_PORT = _nums.length ? _nums[0] : 8899;
// in remote scans there is no local server, so the first number is the CDP port
const CDP_PORT = _nums.length > 1 ? _nums[1] : (REMOTE_BASE && _nums.length ? _nums[0] : 9797);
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

// True when anything is already listening on 127.0.0.1:port (another project's
// Chrome/CDP or web server). Binding fails silently otherwise and the run
// dies with confusing JSON parse errors, so check before spawning Chrome.
function portBusy(port) {
  return new Promise((resolve) => {
    const req = http.get({ host: '127.0.0.1', port, path: '/json/version', timeout: 1500 }, (r) => {
      r.resume();
      resolve(true);
    });
    req.on('error', () => resolve(false));
    req.on('timeout', () => { req.destroy(); resolve(true); });
  });
}

// Every servable page: each directory's index.html as a URL path, plus 404.html.
function pageList() {
  const out = [];
  (function walk(dir) {
    for (const e of fs.readdirSync(dir, { withFileTypes: true })) {
      if (e.name.startsWith('.') || e.name === 'node_modules') continue;
      const full = path.join(dir, e.name);
      if (e.isDirectory()) walk(full);
      else if (e.name === 'index.html') {
        out.push('/' + path.relative(ROOT, full).replace(/\\/g, '/').replace(/index\.html$/, ''));
      }
    }
  })(ROOT);
  if (fs.existsSync(path.join(ROOT, '404.html'))) out.push('/404.html');
  return out.sort();
}

async function getPageWs() {
  // generous window: on a busy machine (many concurrent Chrome instances) a
  // headless cold start can take well over 20s before DevTools answers.
  for (let i = 0; i < 240; i++) {
    try {
      const list = await (await fetch(`http://127.0.0.1:${CDP_PORT}/json/list`)).json();
      const page = Array.isArray(list) && list.find((t) => t.type === 'page' && t.webSocketDebuggerUrl);
      if (page) return page.webSocketDebuggerUrl;
    } catch {}
    await sleep(250);
  }
  throw new Error('no CDP page target (Chrome did not expose DevTools in 60s)');
}
let sink = {}; // active CDP event handlers, set per phase (used by scan)
const CDP_TIMEOUT_MS = 30000;
function cdp(ws) {
  let id = 0; const pending = new Map();
  ws.addEventListener('message', (ev) => {
    const m = JSON.parse(ev.data);
    if (m.id && pending.has(m.id)) {
      const { resolve, reject } = pending.get(m.id); pending.delete(m.id);
      m.error ? reject(new Error(m.error.message)) : resolve(m.result);
    } else if (m.method && sink[m.method]) sink[m.method](m.params || {});
  });
  return (method, params = {}) => new Promise((resolve, reject) => {
    const mid = ++id;
    const timer = setTimeout(() => {
      if (pending.has(mid)) { pending.delete(mid); reject(new Error(`CDP command timed out: ${method}`)); }
    }, CDP_TIMEOUT_MS);
    pending.set(mid, {
      resolve: (v) => { clearTimeout(timer); resolve(v); },
      reject: (e) => { clearTimeout(timer); reject(e); },
    });
    ws.send(JSON.stringify({ id: mid, method, params }));
  });
}

const results = [];
function check(name, ok, detail) {
  results.push([name, !!ok]);
  console.log(`${ok ? 'PASS' : 'FAIL'}  ${name}${detail ? '  :: ' + detail : ''}`);
}

if (await portBusy(CDP_PORT)) {
  console.error(`ERROR: CDP port ${CDP_PORT} is already in use; pass another port.`);
  process.exit(2);
}
if (!REMOTE_BASE && await portBusy(HTTP_PORT)) {
  console.error(`ERROR: local http port ${HTTP_PORT} is already in use; pass another port.`);
  process.exit(2);
}
const server = REMOTE_BASE ? null : await serve();
const base = REMOTE_BASE ? REMOTE_BASE.replace(/\/+$/, '') : `http://127.0.0.1:${HTTP_PORT}`;
const proc = spawn(CHROME, [
  '--headless=new', '--disable-gpu', '--no-first-run', '--no-default-browser-check',
  `--user-data-dir=${udd}`, `--remote-debugging-port=${CDP_PORT}`, 'about:blank',
], { stdio: 'ignore' });

try {
  const ws = new WebSocket(await getPageWs());
  await new Promise((res, rej) => {
  const timer = setTimeout(() => rej(new Error('CDP socket open timed out')), CDP_TIMEOUT_MS);
  ws.addEventListener('open', () => { clearTimeout(timer); res(); });
  ws.addEventListener('error', (e) => { clearTimeout(timer); rej(e); });
});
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
  // Poll until the document finishes loading, then let scripts settle. Fixed
  // sleeps race page scripts (observed as false "loading…" stamps / empty h1).
  const waitSettled = async (maxMs = 4000, settle = 500) => {
    const t0 = Date.now();
    while (Date.now() - t0 < maxMs) {
      let st = '';
      try { st = await ev('document.readyState'); } catch {}
      if (st === 'complete') break;
      await sleep(150);
    }
    await sleep(settle);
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

  // Only the interactive suite asserts rate figures; scan mode must not abort
  // on a flaky edge response from a deployed CDN.
  let rates = null;
  if (MODE !== 'scan') {
    try { rates = await (await fetch(base + '/assets/data/rates.json')).json(); } catch { rates = null; }
  }
  const fmt = (v, code) => v.toLocaleString('en-US', { maximumFractionDigits: /^(JPY|KRW)$/.test(code) ? 0 : 2 });
  const fmtUnit = (v) => v.toLocaleString('en-US', { maximumFractionDigits: Math.abs(v) >= 100 ? 2 : 4 });

  // ---------------- site-wide runtime smoke scan ----------------
  if (MODE === 'scan') {
    await send('Network.enable');
    await send('Log.enable');
    if (REMOTE_BASE) await send('Network.setCacheDisabled', { cacheDisabled: true });
    const consoleErrors = [];
    const netBad = [];
    sink['Runtime.consoleAPICalled'] = (p) => {
      if (p.type !== 'error') return;
      consoleErrors.push((p.args || []).map((a) => a.value || a.description || '').join(' ').slice(0, 160));
    };
    sink['Runtime.exceptionThrown'] = (p) => {
      consoleErrors.push('EXCEPTION: ' + (((p.exceptionDetails || {}).text) || '').slice(0, 160));
    };
    sink['Log.entryAdded'] = (p) => {
      if (p.entry && p.entry.level === 'error') consoleErrors.push('LOG: ' + String(p.entry.text || '').slice(0, 160));
    };
    sink['Network.responseReceived'] = (p) => {
      const url = String(p.response.url);
      if (p.type === 'Document' && p.response.status !== 200) {
        netBad.push(`DOC ${p.response.status} ${url.replace(base, '')}`);
      }
      if (p.response.status >= 400 && !/favicon\.ico/i.test(url)) {
        netBad.push(`${p.response.status} ${url.replace(base, '')}`);
      }
    };
    sink['Network.loadingFailed'] = (p) => { netBad.push(`FAILED ${p.errorText} ${p.type}`); };

    const pages = pageList();
    console.log(`\n-- scan${REMOTE_BASE ? ` remote ${REMOTE_BASE}` : ''}: ${pages.length} pages --`);
    let inflight = 0; // network requests in flight; wait for quiet before judging
    sink['Network.requestWillBeSent'] = () => { inflight++; };
    sink['Network.loadingFinished'] = () => { inflight = Math.max(0, inflight - 1); };
    sink['Network.loadingFailed'] = () => { inflight = Math.max(0, inflight - 1); };
    const waitQuiet = async () => {
      await waitSettled();
      const t0 = Date.now();
      while (inflight > 0 && Date.now() - t0 < 3000) await sleep(100);
      await sleep(150);
    };
    let flagged = 0, totalErrs = 0, totalBad = 0;
    for (const p of pages) {
      const markE = consoleErrors.length, markB = netBad.length;
      await send('Page.navigate', { url: base + p });
      await waitQuiet();
      let info = JSON.parse(await ev(`JSON.stringify({
        h1: document.querySelectorAll('h1').length,
        footer: !!document.querySelector('.site-footer'),
        nav: !!document.querySelector('.site-nav'),
        atom: !!document.querySelector('link[type="application/atom+xml"]'),
        rss: !!document.querySelector('link[type="application/rss+xml"]'),
        skip: !!document.querySelector('.skip-link'),
        lv: (document.getElementById('last-verified') ? document.getElementById('last-verified').textContent.trim() : '-')
      })`));
      if (info.lv === 'loading…') { // data script still fetching on a slow edge
        await sleep(2500);
        info.lv = String(await ev('(document.getElementById("last-verified") || {}).textContent || ""')).trim();
      }
      const nErr = consoleErrors.length - markE, nBad = netBad.length - markB;
      totalErrs += nErr; totalBad += nBad;
      const ok = info.h1 === 1 && info.footer && info.nav && info.skip &&
        (p !== '/404.html' ? (info.atom && info.rss) : true) &&
        (info.lv === '-' || /^\d{4}-\d{2}-\d{2}$/.test(info.lv)) && nErr === 0 && nBad === 0;
      if (!ok) flagged++;
      console.log(`PAGE ${p}  h1=${info.h1} footer=${info.footer ? 1 : 0} nav=${info.nav ? 1 : 0} skip=${info.skip ? 1 : 0} atom=${info.atom ? 1 : 0} rss=${info.rss ? 1 : 0} lv=${info.lv}  errs=${nErr} bad=${nBad}${ok ? '' : '  ANOMALY'}`);
    }
    check(`scan: all ${pages.length} pages clean (no errors, structure intact)`, flagged === 0,
      `${flagged} flagged · ${totalErrs} console errors · ${totalBad} failed requests`);
    if (consoleErrors.length) console.log('  console: ' + consoleErrors.slice(0, 5).join(' | '));
    if (netBad.length) console.log('  network: ' + netBad.slice(0, 5).join(' | '));

    // ---------------- deployment surfaces ----------------
    const contentPages = pages.filter((p) => p !== '/404.html').length;
    const surfaces = JSON.parse(await ev(`Promise.all([
      window.fetch('/robots.txt').then(r => r.ok ? r.text() : ''),
      window.fetch('/sitemap.xml').then(r => r.ok ? r.text() : ''),
      window.fetch('/atom.xml').then(r => r.ok ? r.text() : ''),
      window.fetch('/rss.xml').then(r => r.ok ? r.text() : '')
    ]).then(([robots, sm, atom, rss]) => JSON.stringify({
      robotsOk: /Sitemap:[^\\n]*sitemap\\.xml/.test(robots),
      sm: (sm.match(/<loc>/g) || []).length,
      atom: (atom.match(/<entry>/g) || []).length,
      rss: (rss.match(/<item>/g) || []).length
    })).catch(e => JSON.stringify({ err: String(e) }))`));
    check('deployment: robots/sitemap/atom/rss serve the full inventory',
      !surfaces.err && surfaces.robotsOk && surfaces.sm === contentPages &&
      surfaces.atom === contentPages && surfaces.rss === contentPages,
      JSON.stringify(surfaces) + ` (content pages=${contentPages})`);
  } else {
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

  // ---------------- site search ----------------
  await nav('/search/', 2500);
  const idxOk = await ev(`window.fetch('/assets/data/search-index.json').then(r => r.ok).catch(() => false)`);
  check('search: index endpoint responds', idxOk === true);
  await sleep(1600); // give the page's own fetch time to populate
  setVal('#q', 'visa free');
  await ev(`document.getElementById('q').dispatchEvent(new Event('input', { bubbles: true }))`);
  await sleep(500);
  const nRes = Number(await ev(`document.querySelectorAll('#results a.result-link').length`));
  const firstHref = String(await ev(`(function(){ var a = document.querySelector('#results a.result-link'); return a ? a.getAttribute('href') : 'none'; })()`));
  check('search: query returns ranked results', nRes > 0 && firstHref.startsWith('/'), `${nRes} results, first=${firstHref}`);
  setVal('#q', 'qzxjvkqzxjvk'); // one made-up token: no real words to match
  await ev(`document.getElementById('q').dispatchEvent(new Event('input', { bubbles: true }))`);
  await sleep(400);
  const noMsg = String(await ev(`document.getElementById('search-status').textContent`));
  check('search: unknown term reports no match', /No pages matched/.test(noMsg), noMsg.slice(0, 60));
  setVal('#q', '<img src=x onerror="window.__xss=1"><b>bold</b>');
  await ev(`document.getElementById('q').dispatchEvent(new Event('input', { bubbles: true }))`);
  await sleep(400);
  const xssProbe = JSON.parse(await ev(`JSON.stringify({ xss: !!window.__xss, tags: document.querySelectorAll('#results img, #results b').length })`));
  check('search: markup query cannot inject nodes', !xssProbe.xss && xssProbe.tags === 0, JSON.stringify(xssProbe));

  // ---------------- shareable search URLs ----------------
  await nav('/search/?q=visa', 2500);
  const urlQ = JSON.parse(await ev(`JSON.stringify({
    v: document.getElementById('q').value,
    n: document.querySelectorAll('#results a.result-link').length,
    status: (document.getElementById('search-status').textContent || '').trim(),
    url: location.search
  })`));
  check('search: ?q= prefills the box and renders results',
    urlQ.v === 'visa' && urlQ.n > 0 && /found/.test(urlQ.status), JSON.stringify(urlQ));
  const submitUrl = JSON.parse(await ev(`(function(){ document.getElementById('q').value='hainan'; document.querySelector('#search-form button[type=submit]').click(); return JSON.stringify({url: location.search}); })()`));
  await sleep(300);
  check('search: submitting updates the URL to a shareable ?q=',
    /[?&]q=hainan/.test(submitUrl.url), JSON.stringify(submitUrl));

  // ---------------- rss feed ----------------
  const rssHead = await ev(`!!document.querySelector('link[type="application/rss+xml"]')`);
  check('rss: page head advertises the feed', rssHead === true);
  const feedCounts = await ev(`Promise.all([window.fetch('/rss.xml').then(r=>r.text()), window.fetch('/sitemap.xml').then(r=>r.text())]).then(([rss,sm])=>({items:(rss.match(/<item>/g)||[]).length, urls:(sm.match(/<loc>/g)||[]).length})).catch(e=>({err:String(e)}))`);
  check('rss: item count matches sitemap url count',
    feedCounts.items > 0 && feedCounts.items === feedCounts.urls, JSON.stringify(feedCounts));

  // ---------------- accessible names & skip link ----------------
  const acc = JSON.parse(await ev(`JSON.stringify((() => {
    const bad = [];
    document.querySelectorAll('a[href], button').forEach(el => {
      const name = (el.textContent || '').trim() || el.getAttribute('aria-label')
        || el.getAttribute('title') || '';
      if (!name) bad.push(el.tagName + ':' + (el.getAttribute('href') || el.id || '?'));
    });
    document.querySelectorAll('input:not([type=hidden]), select, textarea').forEach(el => {
      const lab = el.closest('label');
      const name = (el.getAttribute('aria-label') || '')
        || (lab ? lab.textContent.trim() : '') || el.getAttribute('placeholder') || '';
      if (!name) bad.push(el.tagName + '#' + (el.id || el.name || '?'));
    });
    return { bad,
      skip: !!document.querySelector('.skip-link'),
      imgsNoAlt: [...document.images].filter(i => !i.hasAttribute('alt')).length };
  })())`));
  check('a11y: interactive elements have accessible names', acc.bad.length === 0, JSON.stringify(acc.bad));
  check('a11y: skip link present and images carry alt', acc.skip && acc.imgsNoAlt === 0,
    `skip=${acc.skip} imgsNoAlt=${acc.imgsNoAlt}`);

  // ---------------- keyboard focus order ----------------
  await nav('/', 2000);
  const focus = JSON.parse(await ev(`JSON.stringify((() => {
    const sel = 'a[href], button, input:not([type=hidden]), select, textarea, [tabindex]';
    const els = [...document.querySelectorAll(sel)].filter(e => e.tabIndex >= 0 || !e.hasAttribute('tabindex'));
    const skip = document.querySelector('.skip-link');
    const href = skip ? skip.getAttribute('href') : '';
    return {
      firstIsSkip: els[0] === skip,
      skipTarget: !!(href && href.startsWith('#') && document.querySelector(href)),
      negTab: [...document.querySelectorAll('[tabindex="-1"]')].length,
      total: els.length
    };
  })())`));
  check('a11y: first tab stop is the skip link', focus.firstIsSkip,
    `first=${focus.firstIsSkip} total=${focus.total}`);
  check('a11y: skip target exists and no negative tabindex',
    focus.skipTarget && focus.negTab === 0,
    JSON.stringify(focus));
  }

  ws.close();
} catch (e) {
  console.error('HARNESS ERROR:', e.message);
  process.exitCode = 2;
} finally {
  const fails = results.filter((r) => !r[1]).length;
  console.log(`\n==== ${results.length - fails}/${results.length} passed, ${fails} failed ====`);
  if (fails > 0) process.exitCode = 1;
  proc.kill();
  if (server) server.close();
  await sleep(400);
}
