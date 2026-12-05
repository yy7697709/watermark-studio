// node render_cdp.js <page.html(file url or path)> <out.pdf> [port]
const { spawn } = require('child_process');
const fs = require('fs');
const path = require('path');
const { pathToFileURL } = require('url');

const arg = process.argv[2];
const OUT = path.resolve(process.argv[3]);
const PORT = Number(process.argv[4] || 9341);
const PAGE_URL = arg.startsWith('file:') ? arg : pathToFileURL(path.resolve(arg)).href;
const EDGE = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const TMP = 'C:\\Users\\yy\\AppData\\Local\\Temp\\wm_page';

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function main() {
  const proc = spawn(EDGE, [
    '--headless=new', '--disable-gpu', '--no-sandbox', '--no-first-run',
    '--hide-scrollbars', '--mute-audio',
    `--user-data-dir=${path.join(TMP, 'profile_cdp_' + PORT)}`,
    `--remote-debugging-port=${PORT}`,
    'about:blank',
  ], { stdio: 'ignore' });

  let ws = null;
  for (let i = 0; i < 60; i++) {
    try {
      const res = await fetch(`http://127.0.0.1:${PORT}/json/version`);
      ws = new WebSocket((await res.json()).webSocketDebuggerUrl);
      break;
    } catch (e) { await sleep(250); }
  }
  if (!ws) throw new Error('devtools not reachable');

  let id = 0;
  const pending = new Map();
  const listeners = [];
  await new Promise((r) => ws.addEventListener('open', r));
  ws.addEventListener('message', (ev) => {
    const msg = JSON.parse(ev.data);
    if (msg.id && pending.has(msg.id)) {
      const { resolve, reject, method } = pending.get(msg.id);
      pending.delete(msg.id);
      msg.error ? reject(new Error(method + ' -> ' + JSON.stringify(msg.error))) : resolve(msg.result);
    } else if (msg.method) listeners.forEach((f) => f(msg));
  });
  const send = (method, params = {}, sessionId) => new Promise((resolve, reject) => {
    const mid = ++id;
    pending.set(mid, { resolve, reject, method });
    ws.send(JSON.stringify({ id: mid, method, params, sessionId }));
  });
  const once = (method, sessionId) => new Promise((resolve) => {
    const f = (msg) => {
      if (msg.method === method && msg.sessionId === sessionId) {
        listeners.splice(listeners.indexOf(f), 1);
        resolve(msg.params);
      }
    };
    listeners.push(f);
  });

  const { targetId } = await send('Target.createTarget', { url: 'about:blank' });
  const { sessionId } = await send('Target.attachToTarget', { targetId, flatten: true });
  await send('Page.enable', {}, sessionId);
  await send('Runtime.enable', {}, sessionId);
  const loaded = once('Page.loadEventFired', sessionId);
  await send('Page.navigate', { url: PAGE_URL }, sessionId);
  await loaded;

  const count = async () => {
    const r = await send('Runtime.evaluate', {
      expression: "document.querySelectorAll('mjx-container').length", returnByValue: true,
    }, sessionId);
    return (r.result && r.result.value) || 0;
  };

  // 没有公式的文档（比如英语题册）不该卡在 MathJax 轮询上
  const mathExpected = async () => {
    if (process.env.SKIP_MATHJAX === '1') return false;
    if (process.env.SKIP_MATHJAX === '0') return true;
    const r = await send('Runtime.evaluate', {
      expression: `(function(){
        var hasScript = Array.from(document.scripts).some(function(s){
          return /mathjax|tex-svg/i.test(s.src || '');
        });
        // 习题册那两份把 MathJax 整个内联打包进 <script>，没有 src、
        // 正文里也未必有字面量 \(，只能看全局对象在不在（见交接文档 §6.19）
        var hasMJ = !!(window.MathJax && (window.MathJax.typesetPromise || window.MathJax.startup));
        var hasDelim = /\\\\\\(|\\\\\\[/.test(document.body.innerText || '');
        return hasScript || hasMJ || hasDelim;
      })()`, returnByValue: true,
    }, sessionId);
    return !!(r.result && r.result.value);
  };

  const wantsMath = await mathExpected();
  let n = 0;
  if (wantsMath) {
    for (let i = 0; i < 60; i++) {
      n = await count();
      if (n > 20) break;
      await sleep(500);
    }
    if (n <= 20) {
      await send('Runtime.evaluate', {
        expression: `new Promise((res)=>{const s=document.createElement('script');
          s.src='https://cdn.jsdelivr.net/npm/mathjax@3/es5/tex-svg.js';
          s.onload=()=>res(1); s.onerror=()=>res(0); document.head.appendChild(s);})`,
        awaitPromise: true, returnByValue: true,
      }, sessionId).catch(() => {});
      for (let i = 0; i < 40 && n <= 20; i++) { await sleep(500); n = await count(); }
    }
    console.log('mjx containers', n);
    if (n <= 20) throw new Error('MathJax 未完成排版');
  } else {
    console.log('mjx containers 0 (无公式，跳过等待)');
    await sleep(600);
  }
  await sleep(1500);

  const res = await send('Page.printToPDF', {
    printBackground: true, preferCSSPageSize: true, displayHeaderFooter: false,
  }, sessionId);
  fs.writeFileSync(OUT, Buffer.from(res.data, 'base64'));
  console.log('pdf', OUT, fs.statSync(OUT).size);
  ws.close();
  proc.kill();
}

main().catch((e) => { console.error('ERR', e.message); process.exit(1); });
