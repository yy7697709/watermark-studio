// debug: node _dbg_cdp.js <page.html> [port]
const { spawn } = require('child_process');
const path = require('path');
const { pathToFileURL } = require('url');

const PAGE_URL = pathToFileURL(path.resolve(process.argv[2])).href;
const PORT = Number(process.argv[3] || 9377);
const EDGE = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const TMP = 'C:\\Users\\yy\\AppData\\Local\\Temp\\wm_page';
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

(async () => {
  const proc = spawn(EDGE, ['--headless=new', '--disable-gpu', '--no-sandbox', '--no-first-run',
    `--user-data-dir=${path.join(TMP, 'profile_dbg_' + PORT)}`, `--remote-debugging-port=${PORT}`, 'about:blank'], { stdio: 'ignore' });
  let ws;
  for (let i = 0; i < 60; i++) {
    try { const r = await fetch(`http://127.0.0.1:${PORT}/json/version`); ws = new WebSocket((await r.json()).webSocketDebuggerUrl); break; }
    catch { await sleep(250); }
  }
  let id = 0; const pending = new Map(); const listeners = [];
  await new Promise((r) => ws.addEventListener('open', r));
  ws.addEventListener('message', (ev) => {
    const m = JSON.parse(ev.data);
    if (m.id && pending.has(m.id)) { const p = pending.get(m.id); pending.delete(m.id); m.error ? p.reject(new Error(JSON.stringify(m.error))) : p.resolve(m.result); }
    else if (m.method) listeners.forEach((f) => f(m));
  });
  const send = (method, params = {}, sessionId) => new Promise((res, rej) => { const mid = ++id; pending.set(mid, { resolve: res, reject: rej }); ws.send(JSON.stringify({ id: mid, method, params, sessionId })); });
  const { targetId } = await send('Target.createTarget', { url: 'about:blank' });
  const { sessionId } = await send('Target.attachToTarget', { targetId, flatten: true });
  await send('Page.enable', {}, sessionId);
  await send('Runtime.enable', {}, sessionId);
  await send('Log.enable', {}, sessionId);
  listeners.push((m) => {
    if (m.method === 'Runtime.exceptionThrown') console.log('EXC', JSON.stringify(m.params.exceptionDetails.text), JSON.stringify(m.params.exceptionDetails.exception && m.params.exceptionDetails.exception.description));
    if (m.method === 'Log.entryAdded') console.log('LOG', m.params.entry.level, m.params.entry.text, m.params.entry.url || '');
    if (m.method === 'Runtime.consoleAPICalled') console.log('CONSOLE', m.params.args.map((a) => a.value).join(' '));
  });
  await send('Page.navigate', { url: PAGE_URL }, sessionId);
  await sleep(6000);
  for (const expr of ["document.querySelectorAll('mjx-container').length",
                      "!!window.MathJax", "document.querySelectorAll('script[src]').length",
                      "document.title"]) {
    const r = await send('Runtime.evaluate', { expression: expr, returnByValue: true }, sessionId);
    console.log('EVAL', expr.slice(0, 40), '=>', JSON.stringify(r.result && r.result.value));
  }
  const sc = await send('Runtime.evaluate', { expression: "Array.from(document.scripts).map(s=>s.src||'(inline)').join(' | ')", returnByValue: true }, sessionId);
  console.log('SCRIPTS', sc.result.value);
  ws.close(); proc.kill();
})();
