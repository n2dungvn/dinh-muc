// Zero-dependency end-to-end test using Chrome DevTools Protocol (CDP) on Node 22+.
const assert = require('node:assert/strict');
const { spawn } = require('node:child_process');
const fs = require('node:fs');
const http = require('node:http');
const os = require('node:os');
const path = require('node:path');
const { pathToFileURL } = require('node:url');

const ROOT = path.resolve(__dirname, '..');
const STANDALONE = path.join(ROOT, 'Dinh_muc_TT85_Mobile.html');
const CHROME = [
  'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
  'C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe',
].find((p) => fs.existsSync(p));

const MIME = {
  '.html': 'text/html; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.js': 'application/javascript; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.webmanifest': 'application/manifest+json; charset=utf-8',
  '.svg': 'image/svg+xml',
  '.png': 'image/png',
};

function startStaticServer() {
  return new Promise((resolve) => {
    const server = http.createServer((req, res) => {
      const clean = (req.url || '/').split('?')[0];
      const rel = clean === '/' ? '/mobile.html' : clean;
      const full = path.resolve(ROOT, '.' + rel);
      if (!full.startsWith(ROOT) || !fs.existsSync(full) || fs.statSync(full).isDirectory()) {
        res.writeHead(404);
        res.end();
        return;
      }
      res.writeHead(200, { 'Content-Type': MIME[path.extname(full)] || 'application/octet-stream' });
      fs.createReadStream(full).pipe(res);
    });
    server.listen(0, '127.0.0.1', () => {
      const { port } = server.address();
      resolve({ server, url: `http://127.0.0.1:${port}/mobile.html` });
    });
  });
}

async function launchChrome() {
  const userDataDir = fs.mkdtempSync(path.join(os.tmpdir(), 'dm-mobile-cdp-'));
  const port = 9222 + Math.floor(Math.random() * 500);
  const proc = spawn(CHROME, [
    '--headless=new',
    '--disable-gpu',
    '--no-first-run',
    '--no-default-browser-check',
    '--allow-file-access-from-files',
    `--remote-debugging-port=${port}`,
    `--user-data-dir=${userDataDir}`,
    'about:blank',
  ], { stdio: 'ignore' });

  let wsUrl = null;
  for (let i = 0; i < 60; i += 1) {
    try {
      const list = await (await fetch(`http://127.0.0.1:${port}/json`)).json();
      const target = list.find((t) => t.type === 'page' && t.webSocketDebuggerUrl);
      if (target) { wsUrl = target.webSocketDebuggerUrl; break; }
    } catch {}
    await new Promise((r) => setTimeout(r, 150));
  }
  if (!wsUrl) throw new Error('Could not connect to Chrome CDP');

  const ws = new WebSocket(wsUrl);
  await new Promise((res, rej) => { ws.onopen = res; ws.onerror = rej; });
  let nextId = 1;
  const pending = new Map();
  const events = [];
  ws.onmessage = (ev) => {
    const msg = JSON.parse(ev.data);
    if (msg.id && pending.has(msg.id)) {
      const { res, rej } = pending.get(msg.id);
      pending.delete(msg.id);
      if (msg.error) rej(new Error(msg.error.message));
      else res(msg.result);
    } else if (msg.method) {
      events.push(msg);
    }
  };
  const send = (method, params = {}) => new Promise((res, rej) => {
    const id = nextId++;
    pending.set(id, { res, rej });
    ws.send(JSON.stringify({ id, method, params }));
  });
  const evalJs = async (expression) => {
    const r = await send('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true });
    if (r.exceptionDetails) throw new Error(r.exceptionDetails.text || JSON.stringify(r.exceptionDetails));
    return r.result?.value;
  };
  const waitFor = async (expr, timeout = 8000) => {
    const deadline = Date.now() + timeout;
    while (Date.now() < deadline) {
      if (await evalJs(expr)) return;
      await new Promise((r) => setTimeout(r, 60));
    }
    throw new Error(`Timed out waiting for: ${expr}`);
  };
  const close = () => {
    try { ws.close(); } catch {}
    try { proc.kill(); } catch {}
    setTimeout(() => { try { fs.rmSync(userDataDir, { recursive: true, force: true }); } catch {} }, 400);
  };
  return { send, evalJs, waitFor, events, close };
}

async function tapElement(cdp, selector) {
  const rect = await cdp.evalJs(`(() => {
    const el = ${selector};
    if (!el) return null;
    el.scrollIntoView({ block: 'center', inline: 'nearest' });
    const r = el.getBoundingClientRect();
    return { x: r.left + r.width / 2, y: r.top + r.height / 2, w: r.width, h: r.height };
  })()`);
  assert.ok(rect && rect.w > 0 && rect.h > 0, `Element not visible to tap: ${selector}`);
  await cdp.send('Input.dispatchMouseEvent', { type: 'mousePressed', x: rect.x, y: rect.y, button: 'left', clickCount: 1 });
  await cdp.send('Input.dispatchMouseEvent', { type: 'mouseReleased', x: rect.x, y: rect.y, button: 'left', clickCount: 1 });
}

async function runInteractiveSuite(cdp, url, label) {
  await cdp.send('Emulation.setScriptExecutionDisabled', { value: false });
  await cdp.send('Emulation.setDeviceMetricsOverride', { width: 390, height: 844, deviceScaleFactor: 2, mobile: true });
  cdp.events.length = 0;

  await cdp.send('Page.navigate', { url });
  await cdp.waitFor(`document.getElementById('mLoading')?.classList.contains('hidden')`);

  const overflowHome = await cdp.evalJs(`document.documentElement.scrollWidth <= window.innerWidth + 1`);
  assert.ok(overflowHome, `${label}: horizontal overflow on home`);

  // Type "ac43210" (NO dot!) -> instant search
  await cdp.evalJs(`(() => { const q = document.getElementById('q'); q.focus(); q.value = 'ac43210'; q.dispatchEvent(new Event('input', { bubbles: true })); })()`);
  await cdp.waitFor(`[...document.querySelectorAll('.res-card .res-code')].some(e => e.textContent.includes('AC.43210'))`);

  // Tap result -> opens detail sheet with 3.798
  await tapElement(cdp, `[...document.querySelectorAll('.res-card')].find(e => e.textContent.includes('AC.43210'))`);
  await cdp.waitFor(`!document.getElementById('detailSheet').hidden && document.getElementById('detailBody').innerText.includes('3.798')`);
  assert.ok(await cdp.evalJs(`document.documentElement.scrollWidth <= window.innerWidth + 1`), `${label}: overflow on AC.43210`);
  await tapElement(cdp, `document.getElementById('detailBack')`);
  await cdp.waitFor(`document.getElementById('detailSheet').hidden`);

  // Type "cat nghien" (Vietnamese without accents)
  await cdp.evalJs(`(() => { const q = document.getElementById('q'); q.value = 'cat nghien'; q.dispatchEvent(new Event('input', { bubbles: true })); })()`);
  await cdp.waitFor(`Number(document.getElementById('resCount').textContent.replace(/\\D/g,'')) > 5`);

  // Filter Chỉ TT85 + PL7 + "1114111"
  await tapElement(cdp, `document.getElementById('qClear')`);
  await tapElement(cdp, `document.getElementById('pillChanges')`);
  await tapElement(cdp, `document.querySelector('#filterPills button[data-app="PL7"]')`);
  await cdp.evalJs(`(() => { const q = document.getElementById('q'); q.value = '1114111'; q.dispatchEvent(new Event('input', { bubbles: true })); })()`);
  await cdp.waitFor(`[...document.querySelectorAll('.res-card')].some(e => e.textContent.includes('11.14111'))`);
  await tapElement(cdp, `[...document.querySelectorAll('.res-card')].find(e => e.textContent.includes('11.14111'))`);
  await cdp.waitFor(`document.getElementById('detailBody').innerText.includes('215') && document.getElementById('detailBody').innerText.includes('0,526')`);
  await tapElement(cdp, `document.getElementById('detailBack')`);
  await tapElement(cdp, `document.getElementById('pillReset')`);

  // Search "2.7" -> Bảng 2.7 + guidance
  await cdp.evalJs(`(() => { const q = document.getElementById('q'); q.value = '2.7'; q.dispatchEvent(new Event('input', { bubbles: true })); })()`);
  await cdp.waitFor(`[...document.querySelectorAll('.res-card')].some(e => e.textContent.includes('Bảng 2.7'))`);
  await tapElement(cdp, `[...document.querySelectorAll('.res-card')].find(e => e.textContent.includes('Bảng 2.7'))`);
  await cdp.waitFor(`document.getElementById('detailBody').innerText.includes('55%') && document.getElementById('detailBody').innerText.includes('k = 1,2')`);
  await tapElement(cdp, `document.getElementById('detailBack')`);

  // Switch TT38 gốc -> AF88410
  await tapElement(cdp, `document.getElementById('ed38')`);
  await cdp.evalJs(`(() => { const q = document.getElementById('q'); q.value = 'AF88410'; q.dispatchEvent(new Event('input', { bubbles: true })); })()`);
  await cdp.waitFor(`[...document.querySelectorAll('.res-card')].some(e => e.textContent.includes('AF.88410'))`);
  await tapElement(cdp, `[...document.querySelectorAll('.res-card')].find(e => e.textContent.includes('AF.88410'))`);
  await cdp.waitFor(`document.getElementById('detailBody').innerText.includes('TT38') && document.getElementById('detailBody').innerText.includes('470')`);
  await tapElement(cdp, `document.getElementById('detailBack')`);
  await tapElement(cdp, `document.getElementById('ed85')`);

  // TT85 tab search
  await tapElement(cdp, `document.querySelector('.m-tab[data-tab="changes"]')`);
  await cdp.evalJs(`(() => { const q = document.getElementById('noteQ'); q.value = 'ham duong sat'; q.dispatchEvent(new Event('input', { bubbles: true })); })()`);
  await cdp.waitFor(`document.querySelectorAll('#mChangeNotes details').length === 1`);

  const exceptions = cdp.events.filter((e) => e.method === 'Runtime.exceptionThrown');
  assert.equal(exceptions.length, 0, `${label}: runtime exceptions found`);
  console.log(`  [PASS] ${label}`);
}

async function runNoJsQuickLookSuite(cdp, fileUrl) {
  const html = fs.readFileSync(STANDALONE, 'utf8');
  assert.ok(!html.includes('href="#'), 'Standalone mobile HTML must not contain #anchor links');
  assert.ok(!html.includes('class="kb'), 'Standalone mobile HTML must not contain virtual keyboard');

  await cdp.send('Emulation.setScriptExecutionDisabled', { value: true });
  await cdp.send('Emulation.setDeviceMetricsOverride', { width: 390, height: 844, deviceScaleFactor: 2, mobile: true });
  await cdp.send('Page.navigate', { url: fileUrl });
  await new Promise((r) => setTimeout(r, 800));

  // Verify no-JS book visible, zero virtual keyboard
  const state1 = await cdp.evalJs(`({
    hasJs: document.documentElement.classList.contains('has-js'),
    bookVisible: getComputedStyle(document.querySelector('.book')).display !== 'none',
    kbCount: document.querySelectorAll('.kb').length,
    vols: [...document.querySelectorAll('.mb-vol')].filter(e => getComputedStyle(e).display !== 'none').length,
  })`);
  assert.equal(state1.hasJs, false);
  assert.equal(state1.bookVisible, true);
  assert.equal(state1.kbCount, 0);
  assert.equal(state1.vols, 9);

  // Tap "Chỉ TT85" -> PL2 -> AC -> AC.43210 -> verify sheet opens with 3.798!
  await tapElement(cdp, `document.querySelector('label[for="mb_changes"]')`);
  await tapElement(cdp, `document.querySelectorAll('.mb-vol')[1].querySelector(':scope > summary')`);
  await tapElement(cdp, `[...document.querySelectorAll('.mb-vol')[1].querySelectorAll('.mb-fam')].find(f => f.querySelector('summary > b')?.textContent === 'AC').querySelector(':scope > summary')`);
  const hasRange = await cdp.evalJs(`(() => {
    const ac = [...document.querySelectorAll('.mb-vol')[1].querySelectorAll('.mb-fam')].find(f => f.querySelector('summary > b')?.textContent === 'AC');
    const row = [...ac.querySelectorAll('.mb-row.new')].find(r => r.textContent.includes('AC.43210'));
    return Boolean(row?.closest('details.mb-range'));
  })()`);
  if (hasRange) {
    await tapElement(cdp, `(() => {
      const ac = [...document.querySelectorAll('.mb-vol')[1].querySelectorAll('.mb-fam')].find(f => f.querySelector('summary > b')?.textContent === 'AC');
      const row = [...ac.querySelectorAll('.mb-row.new')].find(r => r.textContent.includes('AC.43210'));
      return row.closest('details.mb-range').querySelector(':scope > summary');
    })()`);
  }
  await tapElement(cdp, `(() => {
    const ac = [...document.querySelectorAll('.mb-vol')[1].querySelectorAll('.mb-fam')].find(f => f.querySelector('summary > b')?.textContent === 'AC');
    return [...ac.querySelectorAll('.mb-row.new')].find(r => r.textContent.includes('AC.43210'));
  })()`);
  await new Promise((r) => setTimeout(r, 200));

  const sheetState = await cdp.evalJs(`(() => {
    const sheet = document.querySelector('.mb-sheet');
    const visibleArticles = [...sheet.querySelectorAll('.mb-view')].filter(v => getComputedStyle(v).display !== 'none');
    return {
      sheetVisible: getComputedStyle(sheet).display !== 'none',
      browseHidden: getComputedStyle(document.querySelector('.mb-browse')).display === 'none',
      count: visibleArticles.length,
      text: visibleArticles[0]?.innerText || '',
      fits: document.documentElement.scrollWidth <= window.innerWidth + 1,
    };
  })()`);
  assert.equal(sheetState.sheetVisible, true, 'Sheet must open when tapping result in no-JS mode');
  assert.equal(sheetState.browseHidden, true, 'Browse view must hide when sheet opens');
  assert.equal(sheetState.count, 1, 'Exactly one detail article should be visible');
  assert.match(sheetState.text, /3\.798/, 'Sheet must show AC.43210 table data');
  assert.ok(sheetState.fits, 'No-JS detail sheet must fit mobile viewport');

  // Tap Back button -> returns to browse view
  await tapElement(cdp, `document.querySelector('.mb-back')`);
  await new Promise((r) => setTimeout(r, 150));
  assert.equal(await cdp.evalJs(`getComputedStyle(document.querySelector('.mb-browse')).display !== 'none'`), true);

  // Tap Topics tab -> open first topic -> tap first visible row -> sheet opens!
  await tapElement(cdp, `document.querySelector('label[for="mb_tab_top"]')`);
  await tapElement(cdp, `[...document.querySelectorAll('.mb-pane-top .mb-topic')].find(t => getComputedStyle(t).display !== 'none').querySelector(':scope > summary')`);
  await tapElement(cdp, `[...document.querySelectorAll('.mb-pane-top .mb-topic[open] .mb-row')].find(r => getComputedStyle(r).display !== 'none')`);
  await new Promise((r) => setTimeout(r, 150));
  assert.equal(await cdp.evalJs(`getComputedStyle(document.querySelector('.mb-sheet')).display !== 'none'`), true);

  console.log('  [PASS] No-JS QuickLook / HTML Viewer (0 virtual keyboard, tap opens sheet cleanly!)');
}

(async () => {
  assert.ok(CHROME, 'Chrome not found');
  const { server, url } = await startStaticServer();
  const cdp = await launchChrome();
  try {
    await cdp.send('Page.enable');
    await cdp.send('Runtime.enable');
    console.log('Running Mobile CDP Verification (390x844 iPhone viewport)...');
    await runInteractiveSuite(cdp, url, 'PWA HTTP mode (mobile.html)');
    await runInteractiveSuite(cdp, pathToFileURL(STANDALONE).href, 'Standalone Offline JS mode (Dinh_muc_TT85_Mobile.html)');
    await runNoJsQuickLookSuite(cdp, pathToFileURL(STANDALONE).href);
    console.log('ALL MOBILE CDP TESTS PASSED!');
  } finally {
    cdp.close();
    server.close();
  }
})().catch((err) => {
  console.error(err);
  process.exitCode = 1;
});
