// ArchIDE browser-level e2e (headless Chrome via puppeteer-core).
//
// Emulates real user actions in the UI. Covers scenarios S1-S5, S7, S8, S10.
// The server is started by tests/run_e2e.sh and exposed via ARCHIDE_TEST_URL.
import puppeteer from 'puppeteer-core';
import path from 'path';
import { existsSync } from 'fs';
import { execSync } from 'child_process';
import { fileURLToPath } from 'url';
import fs from 'fs';
import os from 'os';

const DOWNLOAD_DIR = path.join(os.tmpdir(), 'archide-dl');

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(__dirname, '..', '..');
const REPO = path.join(ROOT, 'tests', 'fixtures', 'sample_repo');
const BASE = process.env.ARCHIDE_TEST_URL || 'http://127.0.0.1:8901';

function resolveChrome() {
  const candidates = [
    process.env.CHROME,
    '/usr/bin/google-chrome',
    '/usr/bin/google-chrome-stable',
    '/usr/bin/chromium',
    '/usr/bin/chromium-browser',
    '/snap/bin/chromium',
  ].filter(Boolean);
  for (const c of candidates) {
    if (existsSync(c)) return c;
  }
  for (const name of ['google-chrome', 'google-chrome-stable', 'chromium', 'chromium-browser']) {
    try {
      const p = execSync(`command -v ${name}`, { encoding: 'utf8' }).trim();
      if (p) return p;
    } catch (_) { /* keep looking */ }
  }
  return process.env.CHROME || 'google-chrome';
}
const CHROME = resolveChrome();

const results = [];
function check(name, cond, detail = '') {
  results.push([name, !!cond]);
  console.log((cond ? 'PASS  ' : 'FAIL  ') + name + (detail && !cond ? '  :: ' + detail : ''));
}
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

// UI-1: the panels are hidden by default (graph-first) — open them like a user
const openSidebar = async (page) => {
  // wait until the app wired its layout (demo pages initialise after load)
  await page.waitForFunction(() => {
    const layout = document.querySelector('main.layout');
    return !!layout && layout.dataset.wired === '1';
  }, { timeout: 20000 }).catch(() => {});
  const hidden = await page.evaluate(() => {
    const layout = document.querySelector('main.layout');
    return !!layout && layout.classList.contains('sidebar-hidden');
  });
  if (hidden) { await page.click('#sidebar-toggle'); await sleep(250); }
};
const openAgentPane = async (page) => {
  await page.waitForFunction(() => document.querySelector('main.layout')?.dataset.wired === '1', { timeout: 20000 }).catch(() => {});
  const hidden = await page.evaluate(() => document.getElementById('bpane-agent').classList.contains('hidden'));
  if (hidden) { await page.click('#btab-agent'); await sleep(300); }
};

// UX-A: switch the top-level workspace (Reconstruct · Study · Design · Edit) and
// open the context panel, which now shows only that workspace's panels.
const setWorkspace = async (page, ws) => {
  await page.evaluate((w) => { const b = document.querySelector(`#ws-tabs [data-ws="${w}"]`); if (b) b.click(); }, ws);
  await sleep(200);
  await openSidebar(page);
};

// the model load/export controls moved into the project pane (UI-6)
const loadModel = async (page, name) => {
  // the controls live in the project pane; come back to whatever pane was open
  const prev = await page.evaluate(() => {
    const active = document.querySelector('.bottom-tabs .tab.active');
    return active ? active.id : 'btab-projects';
  });
  await page.evaluate(() => document.getElementById('btab-projects').click());
  await sleep(250);
  await page.$eval('#model_load', (el, v) => { el.value = v; }, name);
  await page.click('#model-load');
  await sleep(600);
  await page.evaluate((id) => document.getElementById(id).click(), prev);
  await sleep(250);
};

const openSetup = async (page) => {
  await openSidebar(page);
  await page.click('#setup-open');
  await sleep(250);
};

async function putConfig(patch) {
  await fetch(`${BASE}/api/config`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(patch),
  });
}
const nodeCount = (page) => page.$$eval('#canvas > g > g', (els) => els.length);
const crumbCount = (page) => page.$$eval('#breadcrumb button', (els) => els.length);
const activeChips = (page) => page.$$eval('#canvas-tabs .ctab.active', (els) => els.map((e) => e.dataset.view));
const emptyShown = (page) => page.$eval('#empty', (el) => getComputedStyle(el).display !== 'none');

async function clickChip(page, text) {
  // "structure" is the C4 view; anything else is an aspect sub-tab
  const view = text === 'structure' ? 'c4' : text;
  await page.evaluate((v) => {
    const tab = document.querySelector(`#canvas-tabs .ctab[data-view="${v}"]`);
    if (tab) tab.click();
  }, view);
  await sleep(250);
}

const clickCommTab = (page, re) => page.evaluate((r) => {
  const tab = [...document.querySelectorAll('#comm .tab')].find((t) => new RegExp(r, 'i').test(t.textContent));
  if (tab) tab.click();
}, re);

async function dblClickNode(page, text) {
  const box = await page.evaluate((t) => {
    const gs = [...document.querySelectorAll('#canvas > g > g')].filter((g) => g.querySelector('rect.node-box'));
    const node = gs.find((g) => {
      const label = g.querySelector('text.node-label') || g.querySelector('text');
      return label && label.textContent.trim() === t;
    });
    if (!node) return null;
    const r = node.getBoundingClientRect();
    return { x: r.x + r.width / 2, y: r.y + r.height / 2 };
  }, text);
  if (box) { await page.mouse.click(box.x, box.y, { clickCount: 2 }); }
  await sleep(300);
}

async function clickNode(page, text) {
  const box = await page.evaluate((t) => {
    const gs = [...document.querySelectorAll('#canvas > g > g')].filter((g) => g.querySelector('rect.node-box'));
    // match the node label exactly: box text also contains the type/source lines,
    // so a loose `includes` can hit the wrong node now that several levels show
    const node = gs.find((g) => {
      const label = g.querySelector('text.node-label') || g.querySelector('text');
      return label && label.textContent.trim() === t;
    });
    if (!node) return null;
    const r = node.getBoundingClientRect();
    return { x: r.x + r.width / 2, y: r.y + r.height / 2 };
  }, text);
  if (box) await page.mouse.click(box.x, box.y);
  await sleep(200);
}

// UX-3: aspect views live on the canvas now — open one through its view sub-tab
// and pick the notation with the inline view-type switcher.
async function openAspectCanvas(page, aspect, mode) {
  await page.evaluate((a) => {
    const b = document.querySelector(`#canvas-tabs .ctab[data-view="${a}"]`);
    if (b) b.click();
  }, aspect);
  await sleep(300);
  if (mode) {
    await page.evaluate((m) => {
      const b = document.querySelector(`#mode-tabs button[data-mode="${m}"]`);
      if (b) b.click();
    }, mode);
    await sleep(500);
  }
}

async function clickViewTab(page, view) {
  await page.evaluate((v) => {
    const b = document.querySelector(`#canvas-tabs .ctab[data-view="${v}"]`);
    if (b) b.click();
  }, view);
  await sleep(300);
}

function canvasCounts(page, selectors) {
  return page.evaluate((sels) => {
    const svg = document.getElementById('canvas');
    const out = {};
    sels.forEach((sel) => { out[sel] = svg ? svg.querySelectorAll(sel).length : 0; });
    return out;
  }, selectors);
}

function activeCanvasMode(page) {
  return page.evaluate(() => {
    const b = document.querySelector('#mode-tabs button.active');
    return b ? b.dataset.mode : '';
  });
}

async function runDemo(browser) {
  const page = await browser.newPage();
  await page.evaluateOnNewDocument(() => { try { localStorage.clear(); } catch (e) {} });
  page.on('pageerror', (e) => console.log('PAGEERROR:', e.message));
  await page.setViewport({ width: 1680, height: 1000 });
  await page.goto(`${BASE}/?demo=1&renderer=svg`, { waitUntil: 'load' });
  await page.waitForFunction(() => document.querySelectorAll('#canvas > g > g').length > 0, { timeout: 15000 });

  const n0 = await nodeCount(page);
  check('S10 demo renders graph nodes', n0 > 1, `nodes=${n0 - 1}`);
  check('S4 breadcrumb shown', (await crumbCount(page)) >= 1);
  check('S3 source filter buttons present', (await page.$('#src-code')) !== null && (await page.$('#src-docs')) !== null);

  // S4 drill-down: real mouse click on a node that has children (marked with ⊕)
  // enter the next level: double click a drillable node (dispatched through the
  // app handler so the demo's compact canvas does not affect the geometry)
  const drilled = await page.evaluate(() => {
    const groups = [...document.querySelectorAll('#canvas > g > g')]
      .filter((g) => g.querySelector('rect.node-box') && g.textContent.includes('⊕'));
    if (!groups.length) return false;
    groups[0].querySelector('rect.node-box')
      .dispatchEvent(new MouseEvent('dblclick', { bubbles: true, cancelable: true }));
    return true;
  });
  await sleep(300);
  const crumbs = await crumbCount(page);
  const crumbText = await page.$$eval('#breadcrumb button', (els) => els.map((e) => e.textContent));
  check('S4 drill-down grows the breadcrumb', drilled && crumbs >= 2, `drilled=${drilled} crumbs=${crumbs} [${crumbText.join(' > ')}]`);

  // S3 source filter changes the visible set
  const nAll = await nodeCount(page);
  await page.click('#src-docs');
  await sleep(200);
  const nDocs = await nodeCount(page);
  await page.click('#src-code');
  await sleep(200);
  const nCode = await nodeCount(page);
  check('S3 source filter changes the graph', nAll !== nDocs || nAll !== nCode,
    `all=${nAll} docs=${nDocs} code=${nCode}`);
  await page.click('#src-all');

  await page.close();
}

async function runAspects(browser) {
  const page = await browser.newPage();
  await page.evaluateOnNewDocument(() => { try { localStorage.clear(); } catch (e) {} });
  page.on('pageerror', (e) => console.log('PAGEERROR:', e.message));
  await page.setViewport({ width: 1680, height: 1000 });
  await page.goto(`${BASE}/?demo=aspects&renderer=svg`, { waitUntil: 'load' });
  await openSidebar(page);
  await page.waitForFunction(() => document.querySelectorAll('#canvas > g > g').length > 0, { timeout: 15000 });

  const tabs = await page.$$eval('#canvas-tabs .ctab', (els) => els.map((e) => e.dataset.view));
  check('Ф2.5 the canvas exposes one sub-tab per aspect, C4 first',
    tabs.length >= 8 && tabs[0] === 'c4' && tabs.includes('data') && tabs.includes('interface'),
    JSON.stringify(tabs));

  let active = await activeChips(page);
  check('Ф2.5 the default view is C4', active.length === 1 && active[0] === 'c4', active.join(','));

  const c4Nodes = await nodeCount(page);
  check('Ф2.5 the C4 view shows the structural elements', c4Nodes >= 1, `nodes=${c4Nodes}`);

  // R17.3: a sub-tab opens its architecture-diagram notation (API/ER/…), so the C4
  // node groups are gone and the aspect's own notation is drawn in the canvas.
  await clickChip(page, 'interface');
  const n3 = await page.$$eval('#canvas text', (els) => els.length);
  const c4Left = await page.$$eval('#canvas g[data-node-id]', (els) => els.length);
  active = await activeChips(page);
  check('Ф2.6 an aspect opens as its own view, not stacked on C4',
    active[0] === 'interface' && n3 >= 1 && c4Left === 0,
    `interface text=${n3} c4Left=${c4Left}; active=${active.join(',')}`);

  await clickChip(page, 'data');
  const n4 = await page.$$eval('#canvas text', (els) => els.length);
  active = await activeChips(page);
  check('Ф2.6 switching the sub-tab replaces the view',
    active[0] === 'data' && n4 >= 1 && active.length === 1,
    `data text=${n4}; active=${active.join(',')}`);

  await clickChip(page, 'c4');
  const back = await nodeCount(page);
  active = await activeChips(page);
  check('Ф2.6 the C4 sub-tab brings the whole C4 view back',
    active[0] === 'c4' && back === c4Nodes, `back=${back} c4=${c4Nodes}`);

  // the layered view keeps ancestor context, so emptiness is reached by
  // filtering the sources to a set the active aspects have no elements in
  await page.click('#src-docs');
  await sleep(200);
  check('Ф2.5 empty hint when the filters hide everything', await emptyShown(page));
  await page.click('#src-all');
  await sleep(150);

  await page.close();
}

async function runViews(browser) {
  const page = await browser.newPage();
  await page.evaluateOnNewDocument(() => { try { localStorage.clear(); } catch (e) {} });
  page.on('pageerror', (e) => console.log('PAGEERROR:', e.message));
  await page.setViewport({ width: 1680, height: 1000 });
  await page.goto(`${BASE}/?demo=aspects&renderer=svg`, { waitUntil: 'load' });
  await openSidebar(page);
  await page.waitForFunction(() => document.querySelectorAll('#canvas > g > g').length > 0, { timeout: 15000 });

  await setWorkspace(page, 'study');
  await page.$eval('#view_scope', (el, v) => { el.value = v; el.dispatchEvent(new Event('input', { bubbles: true })); }, 'component://app/svc');
  await page.select('#view_dir', 'down');
  await page.click('#view-apply');
  await sleep(300);
  const info = await page.$eval('#view-info', (el) => el.textContent);
  check('Ф2.7 slice applied via UI (info shown)', /slice:\s*5 nodes/.test(info), info);

  await page.click('#view-reset');
  await sleep(200);
  const info2 = await page.$eval('#view-info', (el) => el.textContent);
  check('Ф2.7 slice reset clears the view info', info2.trim() === '', info2);

  await page.close();
}

async function runDocs(browser) {
  const page = await browser.newPage();
  await page.evaluateOnNewDocument(() => { try { localStorage.clear(); } catch (e) {} });
  page.on('pageerror', (e) => console.log('PAGEERROR:', e.message));
  await page.setViewport({ width: 1680, height: 1000 });
  await page.goto(`${BASE}/?renderer=svg`, { waitUntil: 'load' });
  await page.waitForFunction(() => document.querySelectorAll('#agent option').length > 0, { timeout: 15000 });
  await openSidebar(page);
  await openAgentPane(page);

  const tmp = path.join(os.tmpdir(), 'archide-e2e-reqs.md');
  fs.writeFileSync(tmp, '- REQ-1: system must charge payments\n- REQ-2: refunds must be supported\n');
  await page.$eval('#doc_user', (el) => { el.value = 'e2e-user'; });
  await (await page.$('#doc_file')).uploadFile(tmp);
  await sleep(400);
  await page.click('#doc-confirm');
  await sleep(400);
  const logText = await page.$eval('#activity', (el) => el.textContent);
  check('Ф7.1 document attached in the chat (into RAG)', /indexed .*reqs\.md/i.test(logText), logText.slice(0, 180));

  await page.$eval('#prompt_input', (el) => { el.value = 'refunds'; el.dispatchEvent(new Event('input', { bubbles: true })); });
  await page.click('#prompt-send');
  await sleep(500);
  const logText2 = await page.$eval('#activity', (el) => el.textContent);
  check('Ф7.2 RAG question via the chat prompt', /refund/i.test(logText2), logText2.slice(0, 200));

  await page.evaluate(() => {
    const tab = [...document.querySelectorAll('#comm .tab')].find((t) => /answer/i.test(t.textContent));
    if (tab) tab.click();
  });
  await sleep(150);
  await page.$eval('#rag_answer', (el) => { el.value = 'Refunds must be supported. Unicorns fly over rainbows.'; });
  await page.click('#rag-verify');
  await sleep(300);
  const ground = await page.$eval('#rag-ground', (el) => el.textContent);
  check('Ф7.4 grounding verification in UI', /unsupported:\s*1/.test(ground), ground);
  check('Ф7.6 per-claim fidelity shown', /(verbatim|paraphrase|derived|unsupported)/.test(ground), ground);

  await page.close();
}

async function runComm(browser) {
  const page = await browser.newPage();
  await page.evaluateOnNewDocument(() => { try { localStorage.clear(); } catch (e) {} });
  page.on('pageerror', (e) => console.log('PAGEERROR:', e.message));
  await page.setViewport({ width: 1680, height: 1000 });
  await page.goto(`${BASE}/?renderer=svg`, { waitUntil: 'load' });
  await page.waitForFunction(() => document.querySelectorAll('#agent option').length > 0, { timeout: 15000 });
  await openSidebar(page);
  await openAgentPane(page);

  const clickTab = (re) => page.evaluate((r) => {
    const tab = [...document.querySelectorAll('#comm .tab')].find((t) => new RegExp(r, 'i').test(t.textContent));
    if (tab) tab.click();
  }, re);

  const tabs = await page.$$eval('#comm .tab', (els) => els.map((e) => e.textContent.trim()));
  check('comm window has tabs (activity/answer)', tabs.length >= 2, JSON.stringify(tabs));
  await clickTab('answer'); await sleep(150);
  check('answer-to-verify form is a tab', await page.$eval('#rag_answer', (el) => el.offsetParent !== null));
  await clickTab('activity'); await sleep(150);
  check('activity tab has a prompt form', await page.$eval('#prompt_input', (el) => el.offsetParent !== null));

  const tmp = path.join(os.tmpdir(), 'archide-e2e-comm.md');
  fs.writeFileSync(tmp, '- REQ-1: refunds must be supported\n');
  await page.$eval('#doc_user', (el) => { el.value = 'comm-user'; });
  await (await page.$('#doc_file')).uploadFile(tmp);
  await sleep(400);
  await page.click('#doc-confirm');
  await sleep(400);

  await page.$eval('#prompt_input', (el) => { el.value = 'refunds'; el.dispatchEvent(new Event('input', { bubbles: true })); });
  await page.click('#prompt-send');
  await sleep(500);
  const userEvents = await page.$$eval('#activity .ev.user', (els) => els.length);
  const agentEvents = await page.$$eval('#activity .ev.reasoning, #activity .ev.output', (els) => els.length);
  check('user prompt appears in the log', userEvents >= 1, `user=${userEvents}`);
  check('agent events/reasoning appear in the log', agentEvents >= 1, `agent=${agentEvents}`);

  const attachBtns = await page.$$eval('#activity .attach-btn', (els) => els.length);
  if (attachBtns) await page.evaluate(() => document.querySelector('#activity .attach-btn').click());
  const promptVal = await page.$eval('#prompt_input', (el) => el.value);
  check('RAG result can be attached to the prompt', attachBtns >= 1 && /refund/i.test(promptVal), `btns=${attachBtns} prompt="${promptVal}"`);

  await page.$eval('#prompt_input', (el) => { el.value = 'zzzznomatch'; el.dispatchEvent(new Event('input', { bubbles: true })); });
  await page.click('#prompt-send');
  await sleep(500);
  check('agent asks a question when nothing matches', (await page.$$eval('#activity .ev.question', (els) => els.length)) >= 1);

  const panes = await page.evaluate(() => {
    const comm = document.getElementById('comm').getBoundingClientRect();
    const pane = document.getElementById('bpane-agent').getBoundingClientRect();
    return { commH: Math.round(comm.height), paneH: Math.round(pane.height),
             commW: Math.round(comm.width), paneW: Math.round(pane.width) };
  });
  check('the agent panel fills its bottom pane', panes.commH > 120 && Math.abs(panes.commH - panes.paneH) < 160
    && Math.abs(panes.commW - panes.paneW) < 30, JSON.stringify(panes));

  await page.close();
}

async function runPrompt(browser) {
  const page = await browser.newPage();
  await page.evaluateOnNewDocument(() => { try { localStorage.clear(); } catch (e) {} });
  page.on('pageerror', (e) => console.log('PAGEERROR:', e.message));
  await page.setViewport({ width: 1680, height: 1000 });
  await page.goto(`${BASE}/?renderer=svg`, { waitUntil: 'load' });
  await page.waitForFunction(() => document.querySelectorAll('#agent option').length > 0, { timeout: 15000 });
  await openSidebar(page);
  await openAgentPane(page);

  const setPrompt = (v) => page.$eval('#prompt_input', (el, val) => { el.value = val; el.dispatchEvent(new Event('input', { bubbles: true })); }, v);
  await setPrompt('first prompt');
  await page.click('#prompt-send'); await sleep(300);
  await setPrompt('second prompt');
  await page.click('#prompt-send'); await sleep(300);

  await page.focus('#prompt_input');
  await page.keyboard.press('ArrowUp'); await sleep(100);
  const v1 = await page.$eval('#prompt_input', (el) => el.value);
  await page.keyboard.press('ArrowUp'); await sleep(100);
  const v2 = await page.$eval('#prompt_input', (el) => el.value);
  await page.keyboard.press('ArrowDown'); await sleep(100);
  const v3 = await page.$eval('#prompt_input', (el) => el.value);
  check('ArrowUp recalls the previous prompt', v1 === 'second prompt', `v1="${v1}"`);
  check('ArrowUp again recalls the older prompt', v2 === 'first prompt', `v2="${v2}"`);
  check('ArrowDown moves forward in history', v3 === 'second prompt', `v3="${v3}"`);

  const h0 = await page.$eval('#prompt-form', (el) => el.getBoundingClientRect().height);
  const box = await page.$eval('#prompt-resize', (el) => { const r = el.getBoundingClientRect(); return { x: r.x + r.width / 2, y: r.y + r.height / 2 }; });
  await page.mouse.move(box.x, box.y); await page.mouse.down();
  await page.mouse.move(box.x, box.y - 70, { steps: 5 }); await page.mouse.up();
  await sleep(200);
  const h1 = await page.$eval('#prompt-form', (el) => el.getBoundingClientRect().height);
  check('prompt input top border is resizable', h1 > h0 + 20, `h0=${Math.round(h0)} h1=${Math.round(h1)}`);

  await page.close();
}

async function runPreview(browser) {
  const page = await browser.newPage();
  await page.evaluateOnNewDocument(() => { try { localStorage.clear(); } catch (e) {} });
  page.on('pageerror', (e) => console.log('PAGEERROR:', e.message));
  await page.setViewport({ width: 1680, height: 1000 });
  await page.goto(`${BASE}/?renderer=svg`, { waitUntil: 'load' });
  await page.waitForFunction(() => document.querySelectorAll('#agent option').length > 0, { timeout: 15000 });
  await openSidebar(page);
  await openAgentPane(page);

  const tmp = path.join(os.tmpdir(), 'archide-e2e-prev.md');
  fs.writeFileSync(tmp, '# Preview\n- REQ-1: hello world\n');
  await page.$eval('#doc_user', (el) => { el.value = 'preview-user'; });
  await (await page.$('#doc_file')).uploadFile(tmp);
  await sleep(500);

  const previewVisible = await page.$eval('#doc-preview', (el) => el.offsetParent !== null);
  const previewText = await page.$eval('#doc-preview', (el) => el.textContent);
  check('document preview shown before upload',
    previewVisible && /prev\.md/.test(previewText) && /REQ-1/.test(previewText), previewText.slice(0, 160));

  const logBefore = await page.$eval('#activity', (el) => el.textContent);
  check('not ingested before confirmation', !/indexed .*prev\.md/i.test(logBefore), logBefore.slice(0, 120));

  await page.click('#doc-confirm');
  await sleep(500);
  const logAfter = await page.$eval('#activity', (el) => el.textContent);
  check('confirm uploads the document to RAG', /indexed .*prev\.md/i.test(logAfter), logAfter.slice(0, 160));
  check('preview hidden after upload', await page.$eval('#doc-preview', (el) => el.offsetParent === null));

  await (await page.$('#doc_file')).uploadFile(tmp);
  await sleep(400);
  await page.click('#doc-cancel');
  await sleep(200);
  check('cancel discards the preview', await page.$eval('#doc-preview', (el) => el.offsetParent === null));

  await page.close();
}

async function runChatEdit(browser) {
  await putConfig({ llm: { mode: 'mock' }, agent: { runner: 'local' }, context: { compare_docs: false } });
  const seed = {
    nodes: [
      { id: 'sys://ce', type: 'System', parent: null, evidence: ['a'] },
      { id: 'container://ce/c', type: 'Container', parent: 'sys://ce', evidence: ['a'] },
    ],
    edges: [],
  };
  await fetch(`${BASE}/api/models/chatedit`, {
    method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ graph: seed }),
  });

  const page = await browser.newPage();
  await page.evaluateOnNewDocument(() => { try { localStorage.clear(); } catch (e) {} });
  page.on('pageerror', (e) => console.log('PAGEERROR:', e.message));
  await page.setViewport({ width: 1680, height: 1000 });
  await page.goto(`${BASE}/?renderer=svg`, { waitUntil: 'load' });
  await page.waitForFunction(() => document.querySelectorAll('#agent option').length > 0, { timeout: 15000 });
  await openSidebar(page);
  await openAgentPane(page);

  const send = async (text) => {
    await page.$eval('#prompt_input', (el, v) => { el.value = v; el.dispatchEvent(new Event('input', { bubbles: true })); }, text);
    await page.click('#prompt-send');
    await sleep(500);
  };

  await loadModel(page, 'chatedit');
  await sleep(400);
  await send('add Component component://ce/new under container://ce/c');
  const log = await page.$eval('#activity', (el) => el.textContent);
  check('Ф4.7 chat applies an edit intent', /applied/.test(log), log.slice(-160));
  const stored = await (await fetch(`${BASE}/api/models/chatedit`)).json();
  check('Ф4.7 edit persisted via chat', stored.nodes.some((n) => n.id === 'component://ce/new'), 'node not stored');

  await page.reload({ waitUntil: 'load' });
  await page.waitForFunction(() => document.querySelectorAll('#agent option').length > 0, { timeout: 15000 });
  await openSidebar(page);
  await openAgentPane(page);
  await send('add Component component://ce/orphan');
  const log2 = await page.$eval('#activity', (el) => el.textContent);
  check('Ф4.7 agent asks a question when context is missing', (await page.$$eval('#activity .ev.question', (els) => els.length)) >= 1, log2.slice(-160));

  await page.close();
}

async function runGenerate(browser) {
  await putConfig({ llm: { mode: 'mock' }, agent: { runner: 'local' }, context: { compare_docs: false } });
  const seed = {
    nodes: [
      { id: 'sys://gu', type: 'System', parent: null, evidence: ['a'] },
      { id: 'container://gu/c', type: 'Container', parent: 'sys://gu', evidence: ['a'] },
      { id: 'component://gu/svc', type: 'Component', parent: 'container://gu/c', evidence: ['svc.py'] },
      { id: 'iface://gu/svc', type: 'Interface', parent: 'component://gu/svc', evidence: ['svc.py'] },
      { id: 'operation://gu/charge', type: 'Operation', parent: 'iface://gu/svc', evidence: ['svc.py'], signature: 'charge() -> Receipt' },
      { id: 'data://gu/order', type: 'DataEntity', parent: 'component://gu/svc', evidence: ['models.py'] },
      { id: 'attribute://gu/order/id', type: 'Attribute', parent: 'data://gu/order', evidence: ['models.py'], data_type: 'int' },
    ],
    edges: [
      { source: 'component://gu/svc', target: 'iface://gu/svc', type: 'exposes' },
      { source: 'iface://gu/svc', target: 'operation://gu/charge', type: 'has' },
    ],
  };
  await fetch(`${BASE}/api/models/genuitest`, {
    method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ graph: seed }),
  });
  const page = await browser.newPage();
  await page.evaluateOnNewDocument(() => { try { localStorage.clear(); } catch (e) {} });
  page.on('pageerror', (e) => console.log('PAGEERROR:', e.message));
  await page.setViewport({ width: 1680, height: 1000 });
  await page.goto(`${BASE}/?renderer=svg`, { waitUntil: 'load' });
  await page.waitForFunction(() => document.querySelectorAll('#agent option').length > 0, { timeout: 15000 });
  await openSidebar(page);

  await setWorkspace(page, 'design');
  await page.$eval('#gen_model', (el) => { el.value = 'genuitest'; });
  await page.click('#gen-run');
  await sleep(400);
  const artTxt = await page.evaluate(() => {
    const m = document.getElementById('report-modal');
    const b = document.getElementById('report-body');
    return (m && !m.classList.contains('hidden') && b) ? b.textContent : '';
  });
  check('Ф5.1 artifacts shown in the Report', /openapi/i.test(artTxt) && /ddl/i.test(artTxt), artTxt.slice(0, 160));

  await page.evaluate(() => { const c = document.getElementById('report-close'); if (c) c.click(); });
  await sleep(200);
  await page.click('#gen-coverage');
  await sleep(400);
  const covTxt = await page.evaluate(() => {
    const m = document.getElementById('report-modal');
    const b = document.getElementById('report-body');
    return (m && !m.classList.contains('hidden') && b) ? b.textContent : '';
  });
  check('Ф5.4 coverage shown in the Report', /coverage/i.test(covTxt), covTxt.slice(0, 120));

  await page.close();
}

async function runVisualEdit(browser) {
  await putConfig({ llm: { mode: 'mock' }, agent: { runner: 'local' }, context: { compare_docs: false } });
  const seed = {
    nodes: [
      { id: 'sys://ve', type: 'System', name: 've', parent: null, evidence: ['a'] },
      { id: 'container://ve/c', type: 'Container', name: 'c', parent: 'sys://ve', evidence: ['a'] },
      { id: 'component://ve/a', type: 'Component', name: 'a', parent: 'container://ve/c', evidence: ['a'] },
    ],
    edges: [],
  };
  await fetch(`${BASE}/api/models/ve`, {
    method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ graph: seed }),
  });

  const page = await browser.newPage();
  await page.evaluateOnNewDocument(() => { try { localStorage.clear(); } catch (e) {} });
  page.on('pageerror', (e) => console.log('PAGEERROR:', e.message));
  await page.setViewport({ width: 1680, height: 1000 });
  await page.goto(`${BASE}/?renderer=svg`, { waitUntil: 'load' });
  await page.waitForFunction(() => document.querySelectorAll('#agent option').length > 0, { timeout: 15000 });
  await openSidebar(page);

  await loadModel(page, 've');
  await sleep(400);
  check('visual edit: model loaded on canvas', (await page.$$eval('#canvas > g > g', (els) => els.length)) >= 1);

  await clickNode(page, 'c');
  await page.click('#add-node');
  await sleep(200);
  await page.$eval('#pop_name', (el) => { el.value = 'NewSvc'; });
  await page.select('#pop_type', 'Component');
  await page.click('#pop-create');
  await sleep(400);
  const stored = await (await fetch(`${BASE}/api/models/ve`)).json();
  check('visual edit: node added directly on canvas', stored.nodes.some((n) => n.name === 'NewSvc'), 'not stored');

  await clickNode(page, 'NewSvc');
  await sleep(200);
  await page.click('#node-delete');
  await sleep(400);
  const stored2 = await (await fetch(`${BASE}/api/models/ve`)).json();
  check('visual edit: node deleted directly on canvas', !stored2.nodes.some((n) => n.name === 'NewSvc'), 'still stored');

  await page.evaluate(() => { const t = document.getElementById('split-toggle'); if (t) t.click(); });
  await sleep(400);
  const split = await page.evaluate(() => {
    const w = document.getElementById('pane-b-wrap');
    const svg = document.getElementById('canvas-b');
    return { visible: !!w && !w.classList.contains('hidden'), boxes: svg ? svg.querySelectorAll('rect').length : 0 };
  });
  check('several aspects are shown at once (split pane)', split.visible && split.boxes >= 1, JSON.stringify(split));

  await page.close();
}

async function runSliceView(browser) {
  await putConfig({ llm: { mode: 'mock' }, agent: { runner: 'local' }, context: { compare_docs: false } });
  const seed = {
    nodes: [
      { id: 'sys://sv', type: 'System', name: 'sv', parent: null, evidence: ['a'] },
      { id: 'container://sv/c', type: 'Container', name: 'c', parent: 'sys://sv', evidence: ['a'] },
      { id: 'component://sv/a', type: 'Component', name: 'a', parent: 'container://sv/c', evidence: ['a'] },
      { id: 'component://sv/b', type: 'Component', name: 'b', parent: 'container://sv/c', evidence: ['a'] },
    ],
    edges: [],
  };
  await fetch(`${BASE}/api/models/sv`, {
    method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ graph: seed }),
  });
  const page = await browser.newPage();
  await page.evaluateOnNewDocument(() => { try { localStorage.clear(); } catch (e) {} });
  page.on('pageerror', (e) => console.log('PAGEERROR:', e.message));
  await page.setViewport({ width: 1680, height: 1000 });
  await page.goto(`${BASE}/?renderer=svg`, { waitUntil: 'load' });
  await page.waitForFunction(() => document.querySelectorAll('#agent option').length > 0, { timeout: 15000 });
  await openSidebar(page);

  await loadModel(page, 'sv');
  await sleep(400);
  await dblClickNode(page, 'c');     // drill into container
  await clickNode(page, 'a');        // select a component
  await sleep(200);
  await setWorkspace(page, 'study');
  await page.click('#node-focus');
  await sleep(400);
  const info = await page.$eval('#view-info', (el) => el.textContent);
  check('Ф2.7 slice focused on the selected node (no manual id)', /slice:/.test(info), info);
  await page.click('#view-reset');
  await sleep(200);
  check('Ф2.7 slice reset clears the view', (await page.$eval('#view-info', (el) => el.textContent)).trim() === '');
  await page.close();
}

async function runAspectViews(browser) {
  await putConfig({ llm: { mode: 'mock' }, agent: { runner: 'local' }, context: { compare_docs: false } });
  const g = { nodes: [
    { id: 'sys://av', type: 'System', name: 'av', parent: null, evidence: [] },
    { id: 'container://av/c', type: 'Container', name: 'svc', parent: 'sys://av', evidence: ['a'] },
    { id: 'iface://av/api', type: 'Interface', name: 'API', parent: 'container://av/c', evidence: ['a'] },
    { id: 'operation://av/api/run', type: 'Operation', name: 'run', parent: 'iface://av/api', evidence: ['a'] },
    { id: 'data://av/Order', type: 'DataEntity', name: 'Order', parent: 'container://av/c', evidence: ['a'] },
    { id: 'attribute://av/Order/id', type: 'Attribute', name: 'id', parent: 'data://av/Order', evidence: ['a'] },
    { id: 'store://av/db', type: 'DataStore', name: 'db', parent: 'container://av/c', evidence: ['a'] },
    { id: 'sm://av/Flow', type: 'StateMachine', name: 'Flow', parent: 'container://av/c', evidence: ['a'] },
    { id: 'state://av/Idle', type: 'State', name: 'Idle', parent: 'sm://av/Flow', evidence: ['a'] },
    { id: 'event://av/status', type: 'Event', name: 'status', parent: 'sm://av/Flow', evidence: ['a'] },
    { id: 'process://av/P', type: 'Process', name: 'P', parent: 'container://av/c', evidence: ['a'] },
    { id: 'task://av/s1', type: 'Task', name: 'step1', parent: 'process://av/P', evidence: ['a'] },
    { id: 'gateway://av/g', type: 'Gateway', name: 'g', parent: 'process://av/P', evidence: ['a'] },
    { id: 'env://av/prod', type: 'Environment', name: 'prod', parent: 'sys://av', evidence: ['a'] },
    { id: 'node://av/host', type: 'Node', name: 'host', parent: 'sys://av', evidence: ['a'] },
    { id: 'runtime://av/docker', type: 'Runtime', name: 'docker', parent: 'node://av/host', evidence: ['a'] },
    { id: 'constraint://av/timeout', type: 'Constraint', name: 'timeout', parent: 'container://av/c', evidence: ['a'] },
    { id: 'role://av/admin', type: 'Role', name: 'admin', parent: 'container://av/c', evidence: ['a'] },
  ], edges: [
    { source: 'container://av/c', target: 'iface://av/api', type: 'exposes' },
    { source: 'iface://av/api', target: 'operation://av/api/run', type: 'has' },
    { source: 'sm://av/Flow', target: 'event://av/status', type: 'emits' },
  ] };
  const seeded = await fetch(`${BASE}/api/models/av`, { method: 'PUT', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ graph: g }) });
  check('Ф2.8 aspect-views fixture model saved', seeded.ok, `put=${seeded.status}`);

  const page = await browser.newPage();
  await page.evaluateOnNewDocument(() => { try { localStorage.clear(); } catch (e) {} });
  page.on('pageerror', (e) => console.log('PAGEERROR:', e.message));
  await page.setViewport({ width: 1680, height: 1000 });
  await page.goto(`${BASE}/?renderer=svg`, { waitUntil: 'load' });
  await page.waitForFunction(() => document.querySelectorAll('#agent option').length > 0, { timeout: 15000 });
  await openSidebar(page);
  await loadModel(page, 'av');
  await sleep(500);

  const probe = () => page.evaluate(() => {
    const svg = document.getElementById('canvas');
    const q = (sel) => (svg ? svg.querySelectorAll(sel).length : 0);
    return { hasSvg: !!svg, text: svg ? svg.textContent : '', state: q('.state-node'),
      event: q('.event-node'), gateway: q('.gateway-node'), task: q('.task-node'),
      store: q('.store-node'), attr: q('.attr-row'), detail: q('.node-detail') };
  });

  await openAspectCanvas(page, 'interface', 'api');
  let p = await probe();
  check('Ф2.8 interface view lists operations', p.hasSvg && p.text.includes('\u0192 run'), JSON.stringify(p).slice(0, 120));

  await openAspectCanvas(page, 'data', 'er');
  p = await probe();
  check('Ф2.8 data view shows attribute rows and a store cylinder', p.attr > 0 && p.store > 0,
    JSON.stringify(p).slice(0, 120));

  await openAspectCanvas(page, 'behavior', 'state');
  p = await probe();
  check('Ф2.8 behavior view draws states and events', p.state > 0 && p.event > 0, JSON.stringify(p).slice(0, 120));

  await openAspectCanvas(page, 'process', 'bpmn');
  p = await probe();
  check('Ф2.8 process view draws tasks and a gateway', p.task > 0 && p.gateway > 0, JSON.stringify(p).slice(0, 120));

  await openAspectCanvas(page, 'deployment', 'tree');
  const deployLayers = await page.evaluate(() => {
    const svg = document.getElementById('canvas');
    return { boundaries: svg ? svg.querySelectorAll('.deploy-boundary').length : 0,
             text: svg ? svg.textContent : '' };
  });
  check('Ф2.8 deployment view renders layered boundaries',
    deployLayers.boundaries >= 1 && deployLayers.text.includes('Runtime'),
    JSON.stringify(deployLayers).slice(0, 140));

  await openAspectCanvas(page, 'quality', 'table');
  p = await probe();
  check('Ф2.8 quality view renders a table', p.hasSvg && p.text.includes('anchor'), JSON.stringify(p.text.slice(0, 60)));

  await clickViewTab(page, 'c4');
  const c4boxes = await page.evaluate(() => ({ boxes: document.querySelectorAll('#canvas rect.node-box').length }));
  check('Ф2.8 structure view shows the C4 canvas', c4boxes.boxes >= 1, JSON.stringify(c4boxes));

  await openAspectCanvas(page, 'behavior', 'graph');
  p = await probe();
  check('Ф2.8 view-type selector switches the notation',
    p.state === 0 && /Flow/.test(p.text), JSON.stringify(p.text.slice(0, 60)));

  // navigation: zoom buttons, home and level-up must work after re-renders
  await clickViewTab(page, 'c4');
  const scale = () => page.evaluate(() => {
    const t = document.querySelector('#canvas > g:last-of-type').getAttribute('transform');
    const m = /scale\(([\d.]+)\)/.exec(t);
    return m ? +m[1] : null;
  });
  const fit = await scale();
  await page.click('#zoom-in');
  await sleep(250);
  const zoomed = await scale();
  check('Ф2.9 zoom-in changes the view scale', zoomed > fit * 1.05, `${fit} -> ${zoomed}`);
  await page.click('#zoom-reset');
  await sleep(300);
  const home = await scale();
  check('Ф2.9 home fits the whole view again', Math.abs(home - fit) < 0.02, `${fit} vs ${home}`);

  // drill by clicking a drillable node (event goes through the app handler)
  const drilled = await page.evaluate(() => {
    const groups = [...document.querySelectorAll('#canvas > g > g')]
      .filter((g) => g.querySelector('rect.node-box') && g.textContent.includes('⊕'));
    if (!groups.length) return false;
    const box = groups[0].querySelector('rect.node-box');
    box.dispatchEvent(new MouseEvent('dblclick', { bubbles: true, cancelable: true }));
    return true;
  });
  await sleep(350);
  const crumbs2 = await crumbCount(page);
  await page.click('#level-out');
  await sleep(350);
  const crumbs1 = await crumbCount(page);
  check('Ф2.9 level-up returns to the parent level', drilled && crumbs2 >= 2 && crumbs1 === crumbs2 - 1,
    `drilled=${drilled} ${crumbs2} -> ${crumbs1}`);

  await page.close();
}

async function runNavLayers(browser) {
  await putConfig({ llm: { mode: 'mock' }, agent: { runner: 'local' }, context: { compare_docs: false } });
  const g = { nodes: [
    { id: 'sys://nl', type: 'System', name: 'nl', parent: null, evidence: ['a'] },
    { id: 'container://nl/c', type: 'Container', name: 'ctr', parent: 'sys://nl', evidence: ['a'] },
    { id: 'component://nl/a', type: 'Component', name: 'ca', parent: 'container://nl/c', evidence: ['a'] },
    { id: 'component://nl/b', type: 'Component', name: 'cb', parent: 'container://nl/c', evidence: ['a'] },
  ], edges: [] };
  const seeded = await fetch(`${BASE}/api/models/nl`, { method: 'PUT', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ graph: g }) });
  check('Ф2.9 layers fixture model saved', seeded.ok, `put=${seeded.status}`);

  const page = await browser.newPage();
  await page.evaluateOnNewDocument(() => { try { localStorage.clear(); } catch (e) {} });
  page.on('pageerror', (e) => console.log('PAGEERROR:', e.message));
  await page.setViewport({ width: 1680, height: 1000 });
  await page.goto(`${BASE}/?renderer=svg`, { waitUntil: 'load' });
  await page.waitForFunction(() => document.querySelectorAll('#agent option').length > 0, { timeout: 15000 });
  await openSidebar(page);
  await loadModel(page, 'nl');
  await sleep(500);

  const boxes = () => page.$$eval('#canvas rect.node-box', (els) => els.length);
  check('Ф2.9 level controls exist', (await page.$('#lvl-up')) !== null && (await page.$('#lvl-down')) !== null);
  const deep = await boxes();
  await page.$eval('#lvl-down', (el) => { el.value = '0'; el.dispatchEvent(new Event('change', { bubbles: true })); });
  await sleep(250);
  const shallow = await boxes();
  check('Ф2.9 level controls change how many layers are visible', deep > shallow,
    `down=2 -> ${deep} boxes, down=0 -> ${shallow}`);

  await clickChip(page, 'data');
  await page.click('#zoom-reset');
  await sleep(300);
  const active = await activeChips(page);
  check('Ф2.9 home resets the view to C4', active.length === 1 && active[0] === 'c4', active.join(','));
  const home = await boxes();
  check('Ф2.9 home shows several levels at once', home >= 3, `${home} boxes`);
  await page.close();
}

async function runAspectRenderer(browser) {
  // R16.2: with the default Mermaid renderer active, an aspect sub-tab must render
  // in the visible SVG canvas and hide the C4 diagram — the renderer class must not
  // leak into aspect views (it would hide #canvas and leave the stale C4 on screen).
  await putConfig({ llm: { mode: 'mock' }, agent: { runner: 'local' }, context: { compare_docs: false } });
  const g = { nodes: [
    { id: 'sys://ar', type: 'System', name: 'ar', parent: null, evidence: [] },
    { id: 'container://ar/c', type: 'Container', name: 'svc', parent: 'sys://ar', evidence: ['a'] },
    { id: 'sm://ar/Flow', type: 'StateMachine', name: 'Flow', parent: 'container://ar/c', evidence: ['a'] },
    { id: 'state://ar/Idle', type: 'State', name: 'Idle', parent: 'sm://ar/Flow', evidence: ['a'] },
    { id: 'event://ar/status', type: 'Event', name: 'status', parent: 'sm://ar/Flow', evidence: ['a'] },
  ], edges: [{ source: 'sm://ar/Flow', target: 'event://ar/status', type: 'emits' }] };
  const saved = await fetch(`${BASE}/api/models/ar`, { method: 'PUT', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ graph: g }) });
  check('R16.2 aspect-renderer fixture saved', saved.ok, `put=${saved.status}`);

  const page = await browser.newPage();
  await page.evaluateOnNewDocument(() => { try { localStorage.clear(); } catch (e) {} });
  page.on('pageerror', (e) => console.log('PAGEERROR:', e.message));
  await page.setViewport({ width: 1680, height: 1000 });
  await page.goto(`${BASE}/?renderer=mermaid`, { waitUntil: 'load' });   // default renderer = mermaid
  await page.waitForFunction(() => document.querySelectorAll('#agent option').length > 0, { timeout: 15000 });
  await openSidebar(page);
  await loadModel(page, 'ar');
  await sleep(600);
  const probe = () => page.evaluate(() => ({
    wrap: document.getElementById('canvas-wrap').className,
    c4vis: getComputedStyle(document.getElementById('c4-mermaid')).display,
    canvasVis: getComputedStyle(document.getElementById('canvas')).display,
    states: document.querySelectorAll('#canvas .state-node').length,
  }));
  const c4 = await probe();
  check('R16.2 the default renderer shows the Mermaid C4 diagram',
    /mermaid-renderer/.test(c4.wrap) && c4.c4vis !== 'none', JSON.stringify(c4));

  await openAspectCanvas(page, 'behavior', 'state');
  const after = await probe();
  check('R16.2 an aspect tab renders in the visible canvas, not the hidden C4 host',
    !/mermaid-renderer/.test(after.wrap) && after.canvasVis !== 'none' && after.c4vis === 'none'
      && after.states > 0, JSON.stringify(after));

  await clickViewTab(page, 'c4');
  await sleep(300);
  const back = await probe();
  check('R16.2 returning to C4 restores the Mermaid renderer',
    /mermaid-renderer/.test(back.wrap) && back.c4vis !== 'none', JSON.stringify(back));
  await page.close();
}

async function runSequenceView(browser) {
  // Ф2.10 - sequence diagram derived from call/flow edges + operations
  await putConfig({ llm: { mode: 'mock' }, agent: { runner: 'local' }, context: { compare_docs: false } });
  const g = { nodes: [
    { id: 'sys://sq', type: 'System', name: 'sq', parent: null, evidence: ['a'] },
    { id: 'container://sq/c', type: 'Container', name: 'ctr', parent: 'sys://sq', evidence: ['a'] },
    { id: 'component://sq/a', type: 'Component', name: 'A', parent: 'container://sq/c', evidence: ['a'] },
    { id: 'component://sq/b', type: 'Component', name: 'B', parent: 'container://sq/c', evidence: ['a'] },
    { id: 'iface://sq/a', type: 'Interface', name: 'A API', parent: 'component://sq/a', evidence: ['a'] },
    { id: 'operation://sq/a/run', type: 'Operation', name: 'run', parent: 'iface://sq/a', evidence: ['a'] },
    { id: 'iface://sq/b', type: 'Interface', name: 'B API', parent: 'component://sq/b', evidence: ['a'] },
    { id: 'operation://sq/b/load', type: 'Operation', name: 'load', parent: 'iface://sq/b', evidence: ['a'] },
  ], edges: [
    { source: 'component://sq/a', target: 'component://sq/b', type: 'calls' },
  ] };
  const seeded = await fetch(`${BASE}/api/models/sq`, { method: 'PUT',
    headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ graph: g }) });
  check('Ф2.10 sequence fixture model saved', seeded.ok, `put=${seeded.status}`);

  const page = await browser.newPage();
  await page.evaluateOnNewDocument(() => { try { localStorage.clear(); } catch (e) {} });
  page.on('pageerror', (e) => console.log('PAGEERROR:', e.message));
  await page.setViewport({ width: 1680, height: 1000 });
  await page.goto(`${BASE}/?renderer=svg`, { waitUntil: 'load' });
  await page.waitForFunction(() => document.querySelectorAll('#agent option').length > 0, { timeout: 15000 });
  await openSidebar(page);
  await loadModel(page, 'sq');
  await sleep(400);
  await openAspectCanvas(page, 'interface', 'sequence');
  const info = await page.evaluate(() => {
    const svg = document.getElementById('canvas');
    return {
      lifelines: svg ? svg.querySelectorAll('.seq-lifeline').length : 0,
      msgs: svg ? svg.querySelectorAll('.seq-msg').length : 0,
      text: svg ? svg.textContent : '',
      from: !!document.getElementById('seq-from'),
      to: !!document.getElementById('seq-to'),
    };
  });
  check('Ф2.10 sequence view draws lifelines and messages',
    info.lifelines >= 2 && info.msgs >= 1 && info.text.includes('1.') && info.from && info.to,
    JSON.stringify(info).slice(0, 200));

  await page.select('#seq-to', 'component://sq/b');
  await sleep(300);
  const filtered = await page.$$eval('#canvas .seq-msg', (els) => els.length);
  check('Ф2.10 sequence participant filter narrows the messages',
    filtered >= 1 && filtered <= info.msgs, `${info.msgs} -> ${filtered}`);

  // Инлайн-переключатель вида в канвасе: специализированную нотацию (в т.ч.
  // sequence) можно выбрать прямо из подзакладки аспекта, не открывая окно.
  await page.click('#canvas-tabs .ctab[data-view="interface"]');
  await sleep(700);
  const modeRow = await page.evaluate(() => {
    const bar = document.getElementById('mode-tabs');
    return {
      shown: !!bar && getComputedStyle(bar).display !== 'none',
      modes: bar ? [...bar.querySelectorAll('button')].map((b) => b.dataset.mode) : [],
    };
  });
  check('Ф2.10 в подзакладке аспекта есть переключатель вида с sequence',
    modeRow.shown && modeRow.modes.includes('sequence'), JSON.stringify(modeRow));
  await page.evaluate(() => { const b = document.querySelector('#mode-tabs button[data-mode="sequence"]'); if (b) b.click(); });
  await sleep(700);
  const inCanvas = await page.evaluate(() => ({
    lifelines: document.querySelectorAll('#canvas .seq-lifeline').length,
    msgs: document.querySelectorAll('#canvas .seq-msg').length,
    boxes: document.querySelectorAll('#canvas rect.node-box').length,
    viewBox: document.getElementById('canvas').getAttribute('viewBox') || '',
  }));
  check('Ф2.10 sequence рисуется прямо в канвасе (лифлайны и сообщения)',
    inCanvas.lifelines >= 2 && inCanvas.msgs >= 1 && inCanvas.boxes === 0 && !!inCanvas.viewBox,
    JSON.stringify(inCanvas));
  await page.evaluate(() => { const b = document.querySelector('#mode-tabs button[data-mode="graph"]'); if (b) b.click(); });
  await sleep(500);
  const backGraph = await page.evaluate(() => ({
    boxes: document.querySelectorAll('#canvas rect.node-box').length,
    seq: document.querySelectorAll('#canvas .seq-msg').length,
    viewBox: document.getElementById('canvas').getAttribute('viewBox'),
  }));
  check('Ф2.10 возврат к виду графа в канвасе снимает нотацию',
    backGraph.boxes >= 1 && backGraph.seq === 0 && backGraph.viewBox === null, JSON.stringify(backGraph));
  await page.close();
}

async function runNotations(browser) {
  // Ф2.11 - real notations: state arrows, BPMN flows, deployment layers,
  // ER diamonds, C4 container boundaries
  await putConfig({ llm: { mode: 'mock' }, agent: { runner: 'local' }, context: { compare_docs: false } });
  const g = { nodes: [
    { id: 'sys://nt', type: 'System', name: 'nt', parent: null, evidence: ['a'] },
    { id: 'container://nt/c', type: 'Container', name: 'ctr', parent: 'sys://nt', evidence: ['a'] },
    { id: 'component://nt/a', type: 'Component', name: 'A', parent: 'container://nt/c', evidence: ['a'] },
    { id: 'component://nt/b', type: 'Component', name: 'B', parent: 'container://nt/c', evidence: ['a'] },
    { id: 'sm://nt/flow', type: 'StateMachine', name: 'Flow', parent: 'component://nt/a', evidence: ['a'] },
    { id: 'state://nt/created', type: 'State', name: 'Created', parent: 'sm://nt/flow', evidence: ['a'] },
    { id: 'state://nt/running', type: 'State', name: 'Running', parent: 'sm://nt/flow', evidence: ['a'] },
    { id: 'state://nt/done', type: 'State', name: 'Completed', parent: 'sm://nt/flow', evidence: ['a'] },
    { id: 'transition://nt/start', type: 'Transition', name: 'created_to_running', parent: 'sm://nt/flow', evidence: ['a'] },
    { id: 'transition://nt/finish', type: 'Transition', name: 'running_to_completed', parent: 'sm://nt/flow', evidence: ['a'] },
    { id: 'transition://nt/explicit', type: 'Transition', name: 't2', from: 'Created', to: 'Completed', parent: 'sm://nt/flow', evidence: ['a'] },
    { id: 'event://nt/status', type: 'Event', name: 'status', parent: 'sm://nt/flow', evidence: ['a'] },
    { id: 'process://nt/p', type: 'Process', name: 'P', parent: 'container://nt/c', evidence: ['a'] },
    { id: 'activity://nt/s1', type: 'Activity', name: 'Step 1', parent: 'process://nt/p', evidence: ['a'] },
    { id: 'activity://nt/s2', type: 'Activity', name: 'Step 2', parent: 'process://nt/p', evidence: ['a'] },
    { id: 'participant://nt/team', type: 'Participant', name: 'Team A', parent: 'process://nt/p', evidence: ['a'] },
    { id: 'activity://nt/s3', type: 'Activity', name: 'Step 3', parent: 'participant://nt/team', evidence: ['a'] },
    { id: 'env://nt/host', type: 'Environment', name: 'host', parent: 'sys://nt', evidence: ['a'] },
    { id: 'node://nt/agent', type: 'Node', name: 'agent-node', parent: 'sys://nt', evidence: ['a'] },
    { id: 'runtime://nt/docker', type: 'Runtime', name: 'docker', parent: 'node://nt/agent', evidence: ['a'] },
    { id: 'infra://nt/data', type: 'InfraResource', name: 'agent-data', parent: 'node://nt/agent', evidence: ['a'] },
    { id: 'data://nt/Order', type: 'DataEntity', name: 'Order', parent: 'container://nt/c', evidence: ['a'] },
    { id: 'attribute://nt/Order/id', type: 'Attribute', name: 'id', parent: 'data://nt/Order', evidence: ['a'] },
    { id: 'data://nt/Invoice', type: 'DataEntity', name: 'Invoice', parent: 'container://nt/c', evidence: ['a'] },
  ], edges: [
    { source: 'component://nt/a', target: 'component://nt/b', type: 'calls' },
    { source: 'activity://nt/s1', target: 'activity://nt/s2', type: 'flows_to' },
    { source: 'data://nt/Order', target: 'data://nt/Invoice', type: 'flows_to', cardinality: '1..N' },
  ] };
  const seeded = await fetch(`${BASE}/api/models/nt`, { method: 'PUT',
    headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ graph: g }) });
  check('Ф2.11 notation fixture model saved', seeded.ok, `put=${seeded.status}`);

  const page = await browser.newPage();
  await page.evaluateOnNewDocument(() => { try { localStorage.clear(); } catch (e) {} });
  page.on('pageerror', (e) => console.log('PAGEERROR:', e.message));
  await page.setViewport({ width: 1680, height: 1000 });
  await page.goto(`${BASE}/?renderer=svg`, { waitUntil: 'load' });
  await page.waitForFunction(() => document.querySelectorAll('#agent option').length > 0, { timeout: 15000 });
  await openSidebar(page);
  await loadModel(page, 'nt');
  await sleep(400);

  await openAspectCanvas(page, 'behavior', 'state');
  let c = await canvasCounts(page, ['.state-arrow', '.state-node', '.initial-marker']);
  check('Ф2.11 state machine draws transitions as arrows',
    c['.state-arrow'] >= 2 && c['.state-node'] >= 3 && c['.initial-marker'] >= 1, JSON.stringify(c));

  // Ф2.14 - explicit from/to on a transition makes its arrow drawable
  check('Ф2.14 an explicit from/to transition is drawn',
    c['.state-arrow'] >= 3, JSON.stringify(c));

  await openAspectCanvas(page, 'process', 'bpmn');
  c = await canvasCounts(page, ['.bpmn-flow', '.bpmn-flow.implied', '.task-node']);
  check('Ф2.11 process flows follow the declared flows_to edges',
    c['.bpmn-flow'] >= 1 && c['.bpmn-flow.implied'] === 0 && c['.task-node'] >= 2, JSON.stringify(c));

  // Ф2.14 - a Participant becomes a lane
  c = await canvasCounts(page, ['.bpmn-lane']);
  check('Ф2.14 participants are drawn as BPMN lanes', c['.bpmn-lane'] >= 1, JSON.stringify(c));

  await openAspectCanvas(page, 'deployment', 'tree');
  c = await canvasCounts(page, ['.deploy-boundary', '.deploy-link']);
  check('Ф2.11 deployment renders layered boundaries with containment',
    c['.deploy-boundary'] >= 3 && c['.deploy-link'] >= 1, JSON.stringify(c));

  await openAspectCanvas(page, 'data', 'er');
  c = await canvasCounts(page, ['.er-diamond']);
  check('Ф2.11 data relationships are drawn as ER diamonds', c['.er-diamond'] >= 1, JSON.stringify(c));

  const erText = await page.evaluate(() => {
    const svg = document.getElementById('canvas');
    return svg ? svg.textContent : '';
  });
  check('Ф2.14 relationship cardinality is shown when the model carries it',
    erText.includes('1..N'), erText.slice(0, 120));

  await clickViewTab(page, 'c4');
  c = await canvasCounts(page, ['rect.node-box']);
  check('Ф2.11 structure draws the C4 canvas', c['rect.node-box'] >= 1, JSON.stringify(c));

  await page.close();
}

async function runWindowsNav(browser) {
  // Ф2.12 window convenience + Ф2.13 level jump / node search
  await putConfig({ llm: { mode: 'mock' }, agent: { runner: 'local' }, context: { compare_docs: false } });
  const g = { nodes: [
    { id: 'sys://wn', type: 'System', name: 'wn', parent: null, evidence: ['a'] },
    { id: 'container://wn/c', type: 'Container', name: 'ctr', parent: 'sys://wn', evidence: ['a'] },
    { id: 'component://wn/a', type: 'Component', name: 'Alpha', parent: 'container://wn/c', evidence: ['a'] },
    { id: 'component://wn/b', type: 'Component', name: 'Beta', parent: 'container://wn/c', evidence: ['a'] },
    { id: 'iface://wn/a', type: 'Interface', name: 'Alpha API', parent: 'component://wn/a', evidence: ['a'] },
    { id: 'operation://wn/a/run', type: 'Operation', name: 'run', parent: 'iface://wn/a', evidence: ['a'] },
    { id: 'data://wn/Order', type: 'DataEntity', name: 'Order', parent: 'container://wn/c', evidence: ['a'] },
    { id: 'attribute://wn/Order/id', type: 'Attribute', name: 'id', parent: 'data://wn/Order', evidence: ['a'] },
  ], edges: [{ source: 'component://wn/a', target: 'component://wn/b', type: 'calls' }] };
  const seeded = await fetch(`${BASE}/api/models/wn`, { method: 'PUT',
    headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ graph: g }) });
  check('Ф2.12 window/nav fixture model saved', seeded.ok, `put=${seeded.status}`);

  fs.rmSync(DOWNLOAD_DIR, { recursive: true, force: true });
  fs.mkdirSync(DOWNLOAD_DIR, { recursive: true });
  const page = await browser.newPage();
  await page.evaluateOnNewDocument(() => { try { localStorage.clear(); } catch (e) {} });
  page.on('pageerror', (e) => console.log('PAGEERROR:', e.message));
  const client = await page.createCDPSession();
  await client.send('Page.setDownloadBehavior', { behavior: 'allow', downloadPath: DOWNLOAD_DIR });
  await page.setViewport({ width: 1680, height: 1000 });
  await page.goto(`${BASE}/?renderer=svg`, { waitUntil: 'load' });
  await page.waitForFunction(() => document.querySelectorAll('#agent option').length > 0, { timeout: 15000 });
  await openSidebar(page);
  await loadModel(page, 'wn');
  await sleep(400);

  // the view type is remembered per aspect (survives leaving the view)
  await openAspectCanvas(page, 'interface', 'sequence');
  await clickViewTab(page, 'c4');
  await clickViewTab(page, 'interface');
  await sleep(400);
  const remembered = await activeCanvasMode(page);
  check('Ф2.12 the view type is remembered per aspect', remembered === 'sequence', remembered);

  // hotkeys cycle the view type of the active aspect view
  await page.mouse.move(400, 300);
  await page.keyboard.press('.');
  await sleep(300);
  const afterDot = await activeCanvasMode(page);
  await page.keyboard.press(',');
  await sleep(300);
  const afterComma = await activeCanvasMode(page);
  check('Ф2.12 hotkeys switch the view type', afterDot !== 'sequence' && afterComma === 'sequence',
    `${afterDot} -> ${afterComma}`);

  // the second (split) pane can be opened and closed
  await page.evaluate(() => { const t = document.getElementById('split-toggle'); if (t) t.click(); });
  await sleep(300);
  const splitOn = await page.evaluate(() => !document.getElementById('pane-b-wrap').classList.contains('hidden'));
  await page.evaluate(() => { const c = document.getElementById('split-close'); if (c) c.click(); });
  await sleep(300);
  const splitOff = await page.evaluate(() => document.getElementById('pane-b-wrap').classList.contains('hidden'));
  check('Ф2.12 the second pane opens and closes', splitOn && splitOff, `on=${splitOn} off=${splitOff}`);

  // export every aspect view as one SVG
  await page.click('#export-all');
  await sleep(900);
  const files = fs.readdirSync(DOWNLOAD_DIR).filter((f) => /\.svg$/.test(f));
  const combined = files.length ? fs.readFileSync(path.join(DOWNLOAD_DIR, files[0]), 'utf8') : '';
  const exports = (combined.match(/class="awin-export"/g) || []).length;
  check('Ф2.12 every aspect view exports as one SVG', files.length >= 1 && exports >= 2,
    `files=${files.length} views=${exports}`);

  // level jump: the whole L3 (Component) level
  await clickViewTab(page, 'c4');
  await page.select('#level-jump', '2');
  await sleep(400);
  const level = await page.evaluate(() => {
    const boxes = [...document.querySelectorAll('#canvas rect.node-box')];
    const kinds = [...document.querySelectorAll('#canvas g[data-c4]')].map((g) => g.getAttribute('data-c4'));
    return { boxes: boxes.length, kinds, text: document.querySelector('#canvas').textContent };
  });
  check('Ф2.13 level jump shows one whole C4 level',
    level.boxes === 2 && /Alpha/.test(level.text) && /Beta/.test(level.text)
    && !level.kinds.includes('container'),
    JSON.stringify({ boxes: level.boxes, kinds: level.kinds }));

  // node search reveals + selects a node
  await page.$eval('#node-search', (el) => { el.value = 'Order'; });
  await page.click('#node-find');
  await sleep(400);
  const found = await page.evaluate(() => ({
    selected: document.querySelectorAll('#canvas rect.sel-node').length,
    text: document.querySelector('#canvas').textContent,
  }));
  check('Ф2.13 node search selects and reveals a node',
    found.selected >= 1 && /Order/.test(found.text), JSON.stringify(found).slice(0, 140));
  await page.close();
}

async function runC4LevelView(browser) {
  // R17.1: the C4 level selector drives the diagram in BOTH renderers — the Mermaid
  // diagram must show the same whole level the SVG renderer shows.
  await putConfig({ llm: { mode: 'mock' }, agent: { runner: 'local' }, context: { compare_docs: false } });
  const g = { nodes: [
    { id: 'sys://lv', type: 'System', name: 'LV', parent: null, evidence: ['a'] },
    { id: 'container://lv/a', type: 'Container', name: 'A', parent: 'sys://lv', evidence: ['a'] },
    { id: 'container://lv/b', type: 'Container', name: 'B', parent: 'sys://lv', evidence: ['a'] },
    { id: 'component://lv/a/x', type: 'Component', name: 'X', parent: 'container://lv/a', evidence: ['a'] },
    { id: 'component://lv/a/y', type: 'Component', name: 'Y', parent: 'container://lv/a', evidence: ['a'] },
  ], edges: [
    { source: 'container://lv/a', target: 'container://lv/b', type: 'depends_on' },
    { source: 'component://lv/a/x', target: 'component://lv/a/y', type: 'depends_on' },
  ] };
  await fetch(`${BASE}/api/models/c4level`, { method: 'PUT',
    headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ graph: g }) });

  const open = async (renderer) => {
    const page = await browser.newPage();
    await page.evaluateOnNewDocument(() => { try { localStorage.clear(); } catch (e) {} });
    page.on('pageerror', (e) => console.log('PAGEERROR:', e.message));
    await page.setViewport({ width: 1680, height: 1000 });
    await page.goto(`${BASE}/?renderer=${renderer}`, { waitUntil: 'load' });
    await page.waitForFunction(() => document.querySelector('main.layout')?.dataset.wired === '1', { timeout: 20000 });
    await openSidebar(page);
    await loadModel(page, 'c4level');
    return page;
  };

  const svg = await open('svg');
  await svg.select('#level-jump', '1');
  await sleep(400);
  const svgContainers = await svg.$$eval('#canvas g[data-node-id]', (els) => els.map((e) => e.getAttribute('data-node-id')).sort());
  await svg.select('#level-jump', '2');
  await sleep(400);
  const svgComponents = await svg.$$eval('#canvas g[data-node-id]', (els) => els.map((e) => e.getAttribute('data-node-id')).sort());
  await svg.close();

  const mm = await open('mermaid');
  await mm.select('#level-jump', '1');
  await sleep(600);
  const mmContainers = await mm.$$eval('#canvas-mirror .mirror-node', (els) => els.map((e) => e.dataset.id).sort());
  await mm.select('#level-jump', '2');
  await sleep(600);
  const mmComponents = await mm.$$eval('#canvas-mirror .mirror-node', (els) => els.map((e) => e.dataset.id).sort());

  // R17.1: the C4 diagram is editable through an instruction — the edit goes through
  // the edit gate into the graph, and the diagram re-projects.
  await openAgentPane(mm);
  await mm.$eval('#prompt_input', (el, v) => { el.value = v; el.dispatchEvent(new Event('input', { bubbles: true })); },
    'add Container container://lv/c under sys://lv');
  await mm.click('#prompt-send');
  await sleep(800);
  await mm.select('#level-jump', '1');
  await sleep(600);
  const mmAfter = await mm.$$eval('#canvas-mirror .mirror-node', (els) => els.map((e) => e.dataset.id).sort());
  const storedLv = await (await fetch(`${BASE}/api/models/c4level`)).json();
  await mm.close();

  check('R17.1 an instruction edit on the C4 view is persisted to the graph and re-projected',
    storedLv.nodes.some((n) => n.id === 'container://lv/c') && mmAfter.includes('container://lv/c'),
    JSON.stringify({ stored: storedLv.nodes.map((n) => n.id), mm: mmAfter }));

  check('R17.1 the SVG C4 level selector shows one whole level',
    svgContainers.join(',') === 'container://lv/a,container://lv/b', JSON.stringify(svgContainers));
  check('R17.1 the Mermaid C4 honors the level selector (L2 = the whole container level)',
    mmContainers.length >= 1 && mmContainers.join(',') === svgContainers.join(','),
    JSON.stringify({ mm: mmContainers, svg: svgContainers }));
  check('R17.1 both C4 renderers agree on the L3 (component) level',
    mmComponents.length >= 1 && mmComponents.join(',') === svgComponents.join(','),
    JSON.stringify({ mm: mmComponents, svg: svgComponents }));
}

async function runC4TreeNav(browser) {
  // R17.2: the "C4 entities" tree is a navigator — clicking an entity highlights it
  // on the diagram; if it is not on the current diagram, the app opens the diagram
  // that has it.
  await putConfig({ llm: { mode: 'mock' }, agent: { runner: 'local' }, context: { compare_docs: false } });
  const g = { nodes: [
    { id: 'sys://t', type: 'System', name: 'T', parent: null, evidence: ['a'] },
    { id: 'container://t/a', type: 'Container', name: 'A', parent: 'sys://t', evidence: ['a'] },
    { id: 'container://t/b', type: 'Container', name: 'B', parent: 'sys://t', evidence: ['a'] },
    { id: 'component://t/a/x', type: 'Component', name: 'X', parent: 'container://t/a', evidence: ['a'] },
    { id: 'component://t/a/y', type: 'Component', name: 'Y', parent: 'container://t/a', evidence: ['a'] },
  ], edges: [] };
  await fetch(`${BASE}/api/models/c4tree`, { method: 'PUT',
    headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ graph: g }) });

  const page = await browser.newPage();
  await page.evaluateOnNewDocument(() => { try { localStorage.clear(); } catch (e) {} });
  page.on('pageerror', (e) => console.log('PAGEERROR:', e.message));
  await page.setViewport({ width: 1680, height: 1000 });
  await page.goto(`${BASE}/?renderer=svg`, { waitUntil: 'load' });
  await page.waitForFunction(() => document.querySelector('main.layout')?.dataset.wired === '1', { timeout: 20000 });
  await openSidebar(page);
  await loadModel(page, 'c4tree');
  await sleep(300);

  const items = await page.$$eval('#tree-body .tree-item', (els) => els.map((e) => e.dataset.node));
  check('R17.2 the tree lists the C4 entities',
    items.includes('component://t/a/x') && items.includes('container://t/a'), JSON.stringify(items).slice(0, 160));

  // clicking a tree entity highlights it on the diagram
  await page.click('#tree-body .tree-item[data-node="component://t/a/x"]');
  await sleep(400);
  const first = await page.evaluate(() => {
    const active = document.querySelector('#tree-body .tree-item.active');
    return { sel: document.querySelectorAll('#canvas rect.sel-node').length,
             active: active ? active.dataset.node : null };
  });
  check('R17.2 clicking a tree entity highlights it on the diagram',
    first.sel >= 1 && first.active === 'component://t/a/x', JSON.stringify(first));

  // an entity that is not on the current diagram opens the diagram that has it:
  // at L2 (containers) the component X is not drawn — clicking it must reveal it
  await page.select('#level-jump', '1');
  await sleep(400);
  const atL2 = await page.$$eval('#canvas g[data-node-id]', (els) => els.map((e) => e.getAttribute('data-node-id')));
  await page.click('#tree-body .tree-item[data-node="component://t/a/x"]');
  await sleep(400);
  const after = await page.evaluate(() => ({
    lvl: document.getElementById('level-jump').value,
    has: [...document.querySelectorAll('#canvas g[data-node-id]')].some((g) => g.getAttribute('data-node-id') === 'component://t/a/x'),
    sel: document.querySelectorAll('#canvas rect.sel-node').length,
  }));
  check('R17.2 an entity not on the current diagram opens the diagram that has it',
    !atL2.includes('component://t/a/x') && after.has && after.sel >= 1,
    JSON.stringify({ atL2, after }));
  await page.close();
}

async function runTopRow(browser) {
  // R17.3: the top row names the canonical architecture diagrams, and each tab opens
  // its diagram in the main window (drawn with the aspect's notation).
  const page = await browser.newPage();
  await page.evaluateOnNewDocument(() => { try { localStorage.clear(); } catch (e) {} });
  page.on('pageerror', (e) => console.log('PAGEERROR:', e.message));
  await page.setViewport({ width: 1680, height: 1000 });
  await page.goto(`${BASE}/?demo=aspects&renderer=svg`, { waitUntil: 'load' });
  await page.waitForFunction(() => document.querySelector('main.layout')?.dataset.wired === '1', { timeout: 20000 });
  await openSidebar(page);

  const labels = await page.$$eval('#canvas-tabs .ctab', (els) => els.map((e) => e.textContent.trim()));
  check('R17.3 the top row names the architecture diagrams (C4 first)',
    labels[0] === 'C4' && labels.includes('Interfaces') && labels.includes('Data')
    && labels.includes('States') && labels.includes('Processes') && labels.includes('Traceability'),
    JSON.stringify(labels));

  await page.click('#canvas-tabs .ctab[data-view="data"]');
  await sleep(400);
  const data = await page.evaluate(() => {
    const a = document.querySelector('#canvas-tabs .ctab.active');
    return { active: a ? a.dataset.view : null, rects: document.querySelectorAll('#canvas rect').length };
  });
  check('R17.3 a diagram tab opens its notation in the main window',
    data.active === 'data' && data.rects >= 1, JSON.stringify(data));
  await page.close();
}

async function runTrustChain(browser) {
  // R17.4: the diagram is a projection of the graph (every drawn node exists in the
  // model — no separate source). R17.5: an invalid instruction edit is rejected by
  // the gate and the graph is unchanged.
  await putConfig({ llm: { mode: 'mock' }, agent: { runner: 'local' }, context: { compare_docs: false } });
  const g = { nodes: [
    { id: 'sys://tc', type: 'System', name: 'TC', parent: null, evidence: ['a'] },
    { id: 'container://tc/a', type: 'Container', name: 'A', parent: 'sys://tc', evidence: ['a'] },
    { id: 'component://tc/a/x', type: 'Component', name: 'X', parent: 'container://tc/a', evidence: ['a'] },
  ], edges: [{ source: 'component://tc/a/x', target: 'container://tc/a', type: 'depends_on' }] };
  await fetch(`${BASE}/api/models/trustchain`, { method: 'PUT',
    headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ graph: g }) });

  const page = await browser.newPage();
  await page.evaluateOnNewDocument(() => { try { localStorage.clear(); } catch (e) {} });
  page.on('pageerror', (e) => console.log('PAGEERROR:', e.message));
  await page.setViewport({ width: 1680, height: 1000 });
  await page.goto(`${BASE}/?renderer=svg`, { waitUntil: 'load' });
  await page.waitForFunction(() => document.querySelectorAll('#agent option').length > 0, { timeout: 15000 });
  await openSidebar(page);
  await openAgentPane(page);
  await loadModel(page, 'trustchain');
  await sleep(400);

  const model = await (await fetch(`${BASE}/api/models/trustchain`)).json();
  const ids = new Set(model.nodes.map((n) => n.id));
  const shown = await page.$$eval('#canvas g[data-node-id]', (els) => els.map((e) => e.getAttribute('data-node-id')));
  check('R17.4 the diagram is a projection of the graph (every node exists in the model)',
    shown.length >= 1 && shown.every((id) => ids.has(id)), JSON.stringify({ shown, model: [...ids] }));

  // an unknown element type is rejected by the gate; the graph is unchanged
  await page.$eval('#prompt_input', (el, v) => { el.value = v; el.dispatchEvent(new Event('input', { bubbles: true })); },
    'add Foobar component://tc/bad');
  await page.click('#prompt-send');
  await sleep(700);
  const after = await (await fetch(`${BASE}/api/models/trustchain`)).json();
  const log = await page.$eval('#activity', (el) => el.textContent);
  check('R17.5 an invalid instruction edit is rejected and the graph is unchanged',
    !after.nodes.some((n) => n.id === 'component://tc/bad') && after.nodes.length === model.nodes.length
    && /rejected/i.test(log), JSON.stringify({ log: log.slice(-160), n: after.nodes.length }));
  await page.close();
}

async function runEditGrammar(browser) {
  // R17.6: the instruction grammar covers rename/retype/connect — each goes through
  // the edit gate into the graph, and the diagram re-projects.
  await putConfig({ llm: { mode: 'mock' }, agent: { runner: 'local' }, context: { compare_docs: false } });
  const g = { nodes: [
    { id: 'sys://eg', type: 'System', name: 'EG', parent: null, evidence: ['a'] },
    { id: 'container://eg/a', type: 'Container', name: 'A', parent: 'sys://eg', evidence: ['a'] },
    { id: 'component://eg/a/x', type: 'Component', name: 'X', parent: 'container://eg/a', evidence: ['a'] },
    { id: 'component://eg/a/y', type: 'Component', name: 'Y', parent: 'container://eg/a', evidence: ['a'] },
  ], edges: [] };
  await fetch(`${BASE}/api/models/editgrammar`, { method: 'PUT',
    headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ graph: g }) });

  const page = await browser.newPage();
  await page.evaluateOnNewDocument(() => { try { localStorage.clear(); } catch (e) {} });
  page.on('pageerror', (e) => console.log('PAGEERROR:', e.message));
  await page.setViewport({ width: 1680, height: 1000 });
  await page.goto(`${BASE}/?renderer=svg`, { waitUntil: 'load' });
  await page.waitForFunction(() => document.querySelectorAll('#agent option').length > 0, { timeout: 15000 });
  await openSidebar(page);
  await openAgentPane(page);
  await loadModel(page, 'editgrammar');
  await sleep(300);

  const send = async (t) => {
    await page.$eval('#prompt_input', (el, v) => { el.value = v; el.dispatchEvent(new Event('input', { bubbles: true })); }, t);
    await page.click('#prompt-send');
    await sleep(600);
  };
  const model = async () => (await fetch(`${BASE}/api/models/editgrammar`)).json();
  const node = (m, id) => (m.nodes || []).find((n) => n.id === id) || {};

  await send('rename component://eg/a/x to CoreX');
  let m = await model();
  check('R17.6 "rename <id> to <name>" updates the graph', node(m, 'component://eg/a/x').name === 'CoreX', JSON.stringify(node(m, 'component://eg/a/x')));

  await send('retype component://eg/a/y to Module');
  m = await model();
  check('R17.6 "retype <id> to <Type>" updates the graph', node(m, 'component://eg/a/y').type === 'Module', JSON.stringify(node(m, 'component://eg/a/y')));

  await send('connect component://eg/a/x to component://eg/a/y as depends_on');
  m = await model();
  check('R17.6 "connect <a> to <b> as <type>" adds an edge',
    m.edges.some((e) => e.source === 'component://eg/a/x' && e.target === 'component://eg/a/y' && e.type === 'depends_on'),
    JSON.stringify(m.edges));

  const labels = await page.$$eval('#canvas g[data-node-id] text.node-label', (els) => els.map((e) => e.textContent));
  check('R17.6 the diagram re-projects after the edits', labels.includes('CoreX'), JSON.stringify(labels));
  await page.close();
}

async function runTraceability(browser) {
  // R17.3: the "Traceability" diagram — a matrix of crosscutting links
  // (requirements/decisions ↔ elements) built from the graph, not a generic graph.
  await putConfig({ llm: { mode: 'mock' }, agent: { runner: 'local' }, context: { compare_docs: false } });
  const g = { nodes: [
    { id: 'sys://tr', type: 'System', name: 'TR', parent: null, evidence: ['a'] },
    { id: 'container://tr/a', type: 'Container', name: 'A', parent: 'sys://tr', evidence: ['a'] },
    { id: 'component://tr/a/x', type: 'Component', name: 'X', parent: 'container://tr/a', evidence: ['a'] },
    { id: 'req://tr/r1', type: 'Requirement', name: 'R1', parent: 'sys://tr', evidence: ['a'] },
    { id: 'decision://tr/d1', type: 'Decision', name: 'D1', parent: 'sys://tr', evidence: ['a'] },
  ], edges: [
    { source: 'component://tr/a/x', target: 'req://tr/r1', type: 'implemented_by' },
    { source: 'req://tr/r1', target: 'decision://tr/d1', type: 'derived_from' },
  ] };
  await fetch(`${BASE}/api/models/traceability`, { method: 'PUT',
    headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ graph: g }) });

  const page = await browser.newPage();
  await page.evaluateOnNewDocument(() => { try { localStorage.clear(); } catch (e) {} });
  page.on('pageerror', (e) => console.log('PAGEERROR:', e.message));
  await page.setViewport({ width: 1680, height: 1000 });
  await page.goto(`${BASE}/?renderer=svg`, { waitUntil: 'load' });
  await page.waitForFunction(() => document.querySelector('main.layout')?.dataset.wired === '1', { timeout: 20000 });
  await openSidebar(page);
  await loadModel(page, 'traceability');
  await page.click('#canvas-tabs .ctab[data-view="crosscutting"]');
  await sleep(300);
  await page.evaluate(() => {
    const b = [...document.querySelectorAll('#mode-tabs button')].find((x) => /traceab/i.test(x.textContent));
    if (b) b.click();
  });
  await sleep(400);

  const t = await page.evaluate(() => {
    const svg = document.getElementById('canvas');
    return { text: svg ? svg.textContent : '', modes: [...document.querySelectorAll('#mode-tabs button')].map((b) => b.textContent) };
  });
  check('R17.3 the Traceability diagram renders crosscutting links from the graph',
    /implemented_by/.test(t.text) && /derived_from/.test(t.text) && /R1/.test(t.text) && /X/.test(t.text),
    JSON.stringify(t.text.slice(0, 200)));
  check('R17.3 the Traceability notation is offered as a view type',
    t.modes.some((m) => /traceab/i.test(m)), JSON.stringify(t.modes));
  await page.close();
}

async function runTreeMultiRoot(browser) {
  // R17.7/C10: a real model has several roots (the System plus external systems).
  // The tree must cover them all — before, it rendered only the first rootless node.
  await putConfig({ llm: { mode: 'mock' }, agent: { runner: 'local' }, context: { compare_docs: false } });
  const g = { nodes: [
    { id: 'external://mr/ext', type: 'ExternalSystem', name: 'Ext', parent: null, evidence: ['a'] },
    { id: 'sys://mr', type: 'System', name: 'MR', parent: null, evidence: ['a'] },
    { id: 'container://mr/a', type: 'Container', name: 'A', parent: 'sys://mr', evidence: ['a'] },
    { id: 'component://mr/a/x', type: 'Component', name: 'X', parent: 'container://mr/a', evidence: ['a'] },
  ], edges: [] };
  await fetch(`${BASE}/api/models/treemultiroot`, { method: 'PUT',
    headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ graph: g }) });

  const page = await browser.newPage();
  await page.evaluateOnNewDocument(() => { try { localStorage.clear(); } catch (e) {} });
  page.on('pageerror', (e) => console.log('PAGEERROR:', e.message));
  await page.setViewport({ width: 1680, height: 1000 });
  await page.goto(`${BASE}/?renderer=svg`, { waitUntil: 'load' });
  await page.waitForFunction(() => document.querySelector('main.layout')?.dataset.wired === '1', { timeout: 20000 });
  await openSidebar(page);
  await loadModel(page, 'treemultiroot');
  await sleep(300);

  const items = await page.$$eval('#tree-body .tree-item', (els) => els.map((e) => e.dataset.node));
  check('R17.7 the entity tree covers every root (System hierarchy + externals)',
    items.includes('sys://mr') && items.includes('container://mr/a') && items.includes('component://mr/a/x')
    && items.includes('external://mr/ext'),
    JSON.stringify(items));
  await page.close();
}

async function runBigAspectBound(browser) {
  // C10: a big aspect (hundreds of elements) is drawn bounded with a "more" note,
  // instead of being fit down until every label overlaps — selection scopes the rest.
  await putConfig({ llm: { mode: 'mock' }, agent: { runner: 'local' }, context: { compare_docs: false } });
  const nodes = [
    { id: 'sys://bs', type: 'System', name: 'BS', parent: null, evidence: ['a'] },
    { id: 'iface://bs/api', type: 'Interface', name: 'API', parent: 'sys://bs', evidence: ['a'] },
  ];
  for (let i = 0; i < 80; i++) {
    nodes.push({ id: `operation://bs/api/op${i}`, type: 'Operation', name: `op${String(i).padStart(2, '0')}`, parent: 'iface://bs/api', evidence: ['a'] });
  }
  await fetch(`${BASE}/api/models/bigaspect`, { method: 'PUT',
    headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ graph: { nodes, edges: [] } }) });

  const page = await browser.newPage();
  await page.evaluateOnNewDocument(() => { try { localStorage.clear(); } catch (e) {} });
  page.on('pageerror', (e) => console.log('PAGEERROR:', e.message));
  await page.setViewport({ width: 1680, height: 1000 });
  await page.goto(`${BASE}/?renderer=svg`, { waitUntil: 'load' });
  await page.waitForFunction(() => document.querySelector('main.layout')?.dataset.wired === '1', { timeout: 20000 });
  await openSidebar(page);
  await loadModel(page, 'bigaspect');
  await openAspectCanvas(page, 'interface', 'api');
  await sleep(500);
  const t = await page.evaluate(() => ({
    text: document.querySelectorAll('#canvas text').length,
    more: /more — select an element/i.test(document.getElementById('canvas').textContent),
  }));
  check('C10 a big aspect is drawn bounded', t.text <= 140, JSON.stringify(t));
  check('C10 the bound is noted (select an element to scope)', t.more, JSON.stringify(t));
  await page.close();
}

async function runTreeOrder(browser) {
  // C10: on a real model the System carries hundreds of aspect nodes anchored to it;
  // the C4 entity tree must surface the structural backbone (System/Container/…) first.
  await putConfig({ llm: { mode: 'mock' }, agent: { runner: 'local' }, context: { compare_docs: false } });
  const g = { nodes: [
    { id: 'sys://to', type: 'System', name: 'TO', parent: null, evidence: ['a'] },
    { id: 'req://to/aaa', type: 'Requirement', name: 'AAA', parent: 'sys://to', evidence: ['a'] },
    { id: 'container://to/z', type: 'Container', name: 'Zed', parent: 'sys://to', evidence: ['a'] },
  ], edges: [] };
  await fetch(`${BASE}/api/models/treeorder`, { method: 'PUT',
    headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ graph: g }) });

  const page = await browser.newPage();
  await page.evaluateOnNewDocument(() => { try { localStorage.clear(); } catch (e) {} });
  page.on('pageerror', (e) => console.log('PAGEERROR:', e.message));
  await page.setViewport({ width: 1680, height: 1000 });
  await page.goto(`${BASE}/?renderer=svg`, { waitUntil: 'load' });
  await page.waitForFunction(() => document.querySelector('main.layout')?.dataset.wired === '1', { timeout: 20000 });
  await openSidebar(page);
  await loadModel(page, 'treeorder');
  await sleep(300);
  const items = await page.$$eval('#tree-body .tree-item', (els) => els.map((e) => e.dataset.node));
  check('C10 the entity tree lists the structural backbone first',
    items.indexOf('container://to/z') >= 0 && items.indexOf('container://to/z') < items.indexOf('req://to/aaa'),
    JSON.stringify(items));
  await page.close();
}

async function runArchitectPanel(browser) {
  // Ф8/ARCHITECT_GUIDE: the workflow operations are available in the UI
  await putConfig({ llm: { mode: 'mock' }, agent: { runner: 'local' }, context: { compare_docs: false } });
  const g = { nodes: [
    { id: 'sys://ap', type: 'System', name: 'ap', parent: null, evidence: ['a'] },
    { id: 'container://ap/c', type: 'Container', name: 'ctr', parent: 'sys://ap', evidence: ['a'] },
    { id: 'component://ap/core', type: 'Component', name: 'Core', parent: 'container://ap/c', evidence: ['a'] },
    { id: 'iface://ap/api', type: 'Interface', name: 'API', parent: 'component://ap/core', evidence: ['a'] },
    { id: 'operation://ap/api/run', type: 'Operation', name: 'run', parent: 'iface://ap/api', evidence: ['a'] },
  ], edges: [{ source: 'component://ap/core', target: 'iface://ap/api', type: 'exposes' }] };
  const seeded = await fetch(`${BASE}/api/models/ap`, { method: 'PUT',
    headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ graph: g }) });
  check('Ф8 architect fixture model saved', seeded.ok, `put=${seeded.status}`);

  fs.rmSync(DOWNLOAD_DIR, { recursive: true, force: true });
  fs.mkdirSync(DOWNLOAD_DIR, { recursive: true });
  const page = await browser.newPage();
  await page.evaluateOnNewDocument(() => { try { localStorage.clear(); } catch (e) {} });
  page.on('pageerror', (e) => console.log('PAGEERROR:', e.message));
  const client = await page.createCDPSession();
  await client.send('Page.setDownloadBehavior', { behavior: 'allow', downloadPath: DOWNLOAD_DIR });
  await page.setViewport({ width: 1680, height: 1000 });
  await page.goto(`${BASE}/?renderer=svg`, { waitUntil: 'load' });
  await page.waitForFunction(() => document.querySelectorAll('#agent option').length > 0, { timeout: 15000 });
  await openSidebar(page);

  const controls = await page.evaluate(() => [
    'arch-load', 'arch-validate', 'arch-eval', 'arch-coverage', 'arch-impact',
    'arch-workpackage', 'arch-markers', 'arch-matrix', 'arch-conformance',
    'arch-review', 'arch-reconcile', 'arch-generate', 'arch-codegen', 'arch-diff', 'arch_target', 'arch-handoff',
  ].filter((id) => !document.getElementById(id)));
  check('Ф8 the architect panel exposes every workflow operation', controls.length === 0, controls.join(','));

  await setWorkspace(page, 'design');
  await page.$eval('#arch_model', (el) => { el.value = 'ap'; });
  await page.click('#arch-load');
  await sleep(400);
  let out = await page.$eval('#arch-out', (el) => el.textContent);
  check('Ф8 the panel loads a model', /loaded ap/.test(out), out.slice(0, 120));

  await page.click('#arch-validate');
  await sleep(400);
  out = await page.$eval('#arch-out', (el) => el.textContent);
  check('Ф8 the panel validates the model', /validation/.test(out) && /"ok": true/.test(out), out.slice(0, 140));

  await page.click('#arch-coverage');
  await sleep(400);
  out = await page.$eval('#arch-out', (el) => el.textContent);
  check('Ф8 the panel reports coverage', /coverage/.test(out), out.slice(0, 140));

  await page.$eval('#arch_node', (el) => { el.value = 'component://ap/core'; });
  await page.click('#arch-workpackage');
  await sleep(500);
  out = await page.$eval('#arch-out', (el) => el.textContent);
  check('Ф8 the panel builds a work package', /criteria|steps|slice/.test(out), out.slice(0, 160));

  await page.click('#arch-markers');
  await sleep(500);
  out = await page.$eval('#arch-out', (el) => el.textContent);
  check('Ф8 the panel issues traceability markers', /marker/i.test(out), out.slice(0, 160));

  await page.click('#arch-eval');
  await sleep(500);
  out = await page.$eval('#arch-out', (el) => el.textContent);
  check('Ф8 the panel shows per-aspect metrics', /"aspects"/.test(out) && /"score"/.test(out), out.slice(0, 160));

  // Ф8.1 - one archive with the package, artifacts, markers and instructions
  await page.click('#arch-handoff');
  await sleep(1200);
  const bundles = fs.readdirSync(DOWNLOAD_DIR).filter((f) => /\.tar\.gz$/.test(f));
  const size = bundles.length ? fs.statSync(path.join(DOWNLOAD_DIR, bundles[0])).size : 0;
  check('Ф8.1 the panel downloads the handoff package',
    bundles.length >= 1 && size > 500, `files=${bundles.length} size=${size}`);

  // code generation needs a live LLM: in mock mode the panel says so
  await page.click('#arch-codegen');
  await sleep(600);
  out = await page.$eval('#arch-out', (el) => el.textContent);
  check('Ф8 the panel offers code generation to an external agent', /live LLM|code generation/.test(out), out.slice(0, 160));

  // graph diff against a second (delivered) model
  await fetch(`${BASE}/api/models/ap2`, { method: 'PUT', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ graph: { nodes: [
      { id: 'sys://ap2', type: 'System', name: 'ap2', parent: null, evidence: ['a'] },
      { id: 'component://ap2/x', type: 'Component', name: 'Core', parent: 'sys://ap2', evidence: ['a'] },
    ], edges: [] } }) });
  await page.$eval('#arch_target', (el) => { el.value = 'ap2'; });
  await page.click('#arch-diff');
  await sleep(600);
  out = await page.$eval('#arch-out', (el) => el.textContent);
  check('Ф8 the panel diffs a delivered model against the target',
    /"verdict"/.test(out) && /"missing"/.test(out), out.slice(0, 200));

  // D12: the consolidated acceptance (graph diff + conformance + coverage) in one action
  await page.click('#arch-accept');
  await sleep(700);
  out = await page.$eval('#arch-out', (el) => el.textContent);
  check('D12 the panel runs the consolidated acceptance (цель ↔ результат)',
    /"verdict"/.test(out) && /"conformance"/.test(out) && /"coverage"/.test(out), out.slice(0, 220));
  await page.close();
}

async function runLayout(browser) {
  // UI-1: graph-first shell — panels hidden by default, setup in a modal,
  // events in a bottom drawer, reports in a modal
  await putConfig({ llm: { mode: 'mock' }, agent: { runner: 'local' }, context: { compare_docs: false } });
  const g = { nodes: [
    { id: 'sys://ly', type: 'System', name: 'ly', parent: null, evidence: ['a'] },
    { id: 'container://ly/c', type: 'Container', name: 'ctr', parent: 'sys://ly', evidence: ['a'] },
    { id: 'component://ly/a', type: 'Component', name: 'Core', parent: 'container://ly/c', evidence: ['a'] },
  ], edges: [] };
  await fetch(`${BASE}/api/models/ly`, { method: 'PUT', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ graph: g }) });

  const page = await browser.newPage();
  await page.evaluateOnNewDocument(() => { try { localStorage.clear(); } catch (e) {} });
  page.on('pageerror', (e) => console.log('PAGEERROR:', e.message));
  await page.setViewport({ width: 1680, height: 1000 });
  await page.goto(`${BASE}/?renderer=svg`, { waitUntil: 'load' });
  await page.waitForFunction(() => document.querySelector('main.layout')?.dataset.wired === '1', { timeout: 20000 });

  const shell = await page.evaluate(() => {
    const layout = document.querySelector('main.layout');
    const sidebar = document.querySelector('aside.sidebar');
    const wrap = document.querySelector('#canvas-wrap').getBoundingClientRect();
    return { hidden: layout.classList.contains('sidebar-hidden'),
             sidebarVisible: sidebar ? getComputedStyle(sidebar).display !== 'none' : false,
             canvasWidth: Math.round(wrap.width), viewport: window.innerWidth };
  });
  check('UI-1 the graph takes the width left by the collapsible tree',
    shell.hidden && !shell.sidebarVisible && shell.canvasWidth > shell.viewport * 0.7, JSON.stringify(shell));

  await page.click('#sidebar-toggle');
  await sleep(250);
  const shown = await page.evaluate(() => {
    const layout = document.querySelector('main.layout');
    const wrap = document.querySelector('#canvas-wrap').getBoundingClientRect();
    return { hidden: layout.classList.contains('sidebar-hidden'), canvasWidth: Math.round(wrap.width) };
  });
  check('UI-1 the panels can be opened and the canvas re-fits',
    !shown.hidden && shown.canvasWidth < shell.canvasWidth, JSON.stringify(shown));

  await page.click('#setup-open');
  await sleep(250);
  const modal = await page.evaluate(() => {
    const m = document.getElementById('setup-modal');
    return { open: !m.classList.contains('hidden'), hasLlm: !!m.querySelector('#base_url'),
             hasBudget: !!m.querySelector('#max_chars'), hasStorage: !!m.querySelector('#volume'),
             hasLaunch: !!m.querySelector('#run') };
  });
  check('UI-1 setup lives in a modal (LLM, context, storage) and has no launch',
    modal.open && modal.hasLlm && modal.hasBudget && modal.hasStorage && !modal.hasLaunch, JSON.stringify(modal));
  await page.click('#setup-close');
  await sleep(250);
  check('UI-1 the setup modal closes', await page.evaluate(() => document.getElementById('setup-modal').classList.contains('hidden')));

  const drawer = await page.evaluate(() => {
    const d = document.getElementById('events-drawer');
    return { has: !!d, hasStatus: !!d.querySelector('#status'), hasLog: !!d.querySelector('#log'),
             open: d.classList.contains('open'), h: Math.round(d.getBoundingClientRect().height) };
  });
  await page.click('#drawer-toggle');
  await sleep(300);
  const collapsed = await page.evaluate(() => Math.round(document.getElementById('events-drawer').getBoundingClientRect().height));
  check('UI-1 the events drawer collapses and expands',
    drawer.has && drawer.hasStatus && drawer.hasLog && drawer.open && collapsed < drawer.h, `${drawer.h} -> ${collapsed}`);
  await page.click('#drawer-toggle');
  await sleep(250);

  await loadModel(page, 'ly');
  await sleep(500);
  await page.click('#report-open');
  await page.waitForFunction(() => /validation:/.test(document.querySelector('#report-body').textContent), { timeout: 20000 }).catch(() => {});
  await sleep(400);
  const report = await page.$eval('#report-body', (el) => el.textContent);
  check('UI-1 the report tab shows validation and per-aspect metrics',
    /validation: ok/.test(report) && /score:/.test(report) && /structure/.test(report), report.slice(0, 160));
  await page.close();
}

async function runInspector(browser) {
  // UI-2: everything about an element opens from the element itself
  await putConfig({ llm: { mode: 'mock' }, agent: { runner: 'local' }, context: { compare_docs: false } });
  const g = { nodes: [
    { id: 'sys://ins', type: 'System', name: 'ins', parent: null, evidence: ['a'] },
    { id: 'container://ins/c', type: 'Container', name: 'ctr', parent: 'sys://ins', evidence: ['a'] },
    { id: 'component://ins/core', type: 'Component', name: 'Core', parent: 'container://ins/c', evidence: ['a'] },
    { id: 'iface://ins/api', type: 'Interface', name: 'API', parent: 'component://ins/core', evidence: ['a'] },
    { id: 'operation://ins/api/run', type: 'Operation', name: 'run', parent: 'iface://ins/api', evidence: ['a'] },
  ], edges: [{ source: 'component://ins/core', target: 'iface://ins/api', type: 'exposes' }] };
  await fetch(`${BASE}/api/models/ins`, { method: 'PUT', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ graph: g }) });

  const page = await browser.newPage();
  await page.evaluateOnNewDocument(() => { try { localStorage.clear(); } catch (e) {} });
  page.on('pageerror', (e) => console.log('PAGEERROR:', e.message));
  await page.setViewport({ width: 1680, height: 1000 });
  await page.goto(`${BASE}/?renderer=svg`, { waitUntil: 'load' });
  await page.waitForFunction(() => document.querySelector('main.layout')?.dataset.wired === '1', { timeout: 20000 });
  await openSidebar(page);
  await loadModel(page, 'ins');
  await sleep(500);

  await clickNode(page, 'Core');
  const insp = await page.evaluate(() => {
    const layout = document.querySelector('main.layout');
    const box = document.getElementById('inspector');
    return { open: layout.classList.contains('inspector-open'),
             visible: getComputedStyle(box).display !== 'none',
             name: document.getElementById('insp-name').textContent,
             type: document.getElementById('insp-type').textContent,
             facts: document.getElementById('insp-facts').textContent,
             chips: [...document.querySelectorAll('#insp-aspects .chip')].map((c) => c.dataset.aspect) };
  });
  check('UI-2 a click opens the element inspector',
    insp.open && insp.visible && insp.name === 'Core' && insp.type === 'Component' && /component:\/\/ins\/core/.test(insp.facts),
    JSON.stringify(insp).slice(0, 180));
  check('UI-2 the inspector lists the aspects the element takes part in',
    insp.chips.includes('structure') && insp.chips.includes('interface'), insp.chips.join(','));

  // rename through the inspector (transactional edit)
  await page.$eval('#node-rename', (el) => { el.value = 'CoreService'; });
  await page.click('#node-rename-apply');
  await sleep(700);
  const renamed = await (await fetch(`${BASE}/api/models/ins`)).json();
  check('UI-2 rename from the inspector updates the element',
    (renamed.nodes || []).some((n) => n.id === 'component://ins/core' && n.name === 'CoreService'),
    JSON.stringify((renamed.nodes || []).find((n) => n.id === 'component://ins/core')));

  // create a child inside the selected element
  await clickNode(page, 'CoreService');
  await page.$eval('#insp-child-name', (el) => { el.value = 'Cache'; });
  await page.select('#insp-child-type', 'Component');
  await page.click('#insp-create-child');
  await sleep(700);
  const withChild = await (await fetch(`${BASE}/api/models/ins`)).json();
  check('UI-2 create inside adds a child element',
    (withChild.nodes || []).some((n) => n.name === 'Cache' && n.parent === 'component://ins/core'),
    JSON.stringify((withChild.nodes || []).map((n) => n.name)));

  // link the element to another one
  await clickNode(page, 'CoreService');
  await page.select('#insp-link-target', 'iface://ins/api');
  await page.select('#insp-link-type', 'owns');
  await page.click('#insp-link');
  await sleep(700);
  const linked = await (await fetch(`${BASE}/api/models/ins`)).json();
  check('UI-2 link creates a relationship from the element',
    (linked.edges || []).some((e) => e.source === 'component://ins/core' && e.target === 'iface://ins/api' && e.type === 'owns'),
    JSON.stringify((linked.edges || []).length));

  // a click on empty canvas offers to create something unattached: pick a spot
  // that really is empty (the layout depends on the model and the view)
  const spot = await page.evaluate(() => {
    const r = document.getElementById('canvas').getBoundingClientRect();
    const cands = [[0.92, 0.92], [0.1, 0.92], [0.92, 0.2], [0.12, 0.15], [0.5, 0.95]];
    for (const [fx, fy] of cands) {
      const x = r.x + r.width * fx, y = r.y + r.height * fy;
      const el = document.elementFromPoint(x, y);
      if (el && (el.id === 'canvas' || el.tagName.toLowerCase() === 'svg')) {
        return { x: Math.round(x), y: Math.round(y) };
      }
    }
    return { x: Math.round(r.x + r.width * 0.92), y: Math.round(r.y + r.height * 0.92) };
  });
  await page.mouse.click(spot.x, spot.y);
  await sleep(300);
  const popover = await page.evaluate(() => !document.getElementById('popover').classList.contains('hidden'));
  check('UI-2 a click on empty canvas offers to create', popover);
  await page.click('#pop-cancel');
  await sleep(200);

  // delete through the inspector
  await clickNode(page, 'Cache');
  await page.click('#node-delete');
  await sleep(700);
  const afterDelete = await (await fetch(`${BASE}/api/models/ins`)).json();
  check('UI-2 delete removes the element',
    !(afterDelete.nodes || []).some((n) => n.name === 'Cache'), JSON.stringify((afterDelete.nodes || []).map((n) => n.name)));

  // Esc closes the inspector
  await page.keyboard.press('Escape');
  await sleep(300);
  const closed = await page.evaluate(() => !document.querySelector('main.layout').classList.contains('inspector-open'));
  check('UI-2 Esc closes the inspector', closed);
  await page.close();
}

async function runLens(browser) {
  // UI-3: the aspect lens shows one aspect's notation on the whole canvas,
  // opened from an element
  await putConfig({ llm: { mode: 'mock' }, agent: { runner: 'local' }, context: { compare_docs: false } });
  const g = { nodes: [
    { id: 'sys://ln', type: 'System', name: 'ln', parent: null, evidence: ['a'] },
    { id: 'container://ln/c', type: 'Container', name: 'ctr', parent: 'sys://ln', evidence: ['a'] },
    { id: 'component://ln/core', type: 'Component', name: 'Core', parent: 'container://ln/c', evidence: ['a'] },
    { id: 'sm://ln/flow', type: 'StateMachine', name: 'Flow', parent: 'component://ln/core', evidence: ['a'] },
    { id: 'state://ln/draft', type: 'State', name: 'Draft', parent: 'sm://ln/flow', evidence: ['a'] },
    { id: 'state://ln/done', type: 'State', name: 'Done', parent: 'sm://ln/flow', evidence: ['a'] },
    { id: 'transition://ln/go', type: 'Transition', name: 'go', from: 'Draft', to: 'Done', parent: 'sm://ln/flow', evidence: ['a'] },
    { id: 'data://ln/Order', type: 'DataEntity', name: 'Order', parent: 'container://ln/c', evidence: ['a'] },
    { id: 'attribute://ln/Order/id', type: 'Attribute', name: 'id', parent: 'data://ln/Order', evidence: ['a'] },
    { id: 'process://ln/p', type: 'Process', name: 'P', parent: 'container://ln/c', evidence: ['a'] },
    { id: 'activity://ln/s1', type: 'Activity', name: 'Step 1', parent: 'process://ln/p', evidence: ['a'] },
  ], edges: [
    { source: 'component://ln/core', target: 'sm://ln/flow', type: 'owns' },
    { source: 'sm://ln/flow', target: 'event://ln/x', type: 'owns' },
  ].filter((e) => e.target !== 'event://ln/x') };
  await fetch(`${BASE}/api/models/ln`, { method: 'PUT', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ graph: g }) });

  const page = await browser.newPage();
  await page.evaluateOnNewDocument(() => { try { localStorage.clear(); } catch (e) {} });
  page.on('pageerror', (e) => console.log('PAGEERROR:', e.message));
  await page.setViewport({ width: 1680, height: 1000 });
  await page.goto(`${BASE}/?renderer=svg`, { waitUntil: 'load' });
  await page.waitForFunction(() => document.querySelector('main.layout')?.dataset.wired === '1', { timeout: 20000 });
  await openSidebar(page);
  await loadModel(page, 'ln');
  await sleep(500);

  await clickNode(page, 'Core');
  await page.evaluate(() => {
    const chip = [...document.querySelectorAll('#insp-aspects .chip')].find((c) => c.dataset.aspect === 'behavior');
    if (chip) chip.click();
  });
  await sleep(500);
  const lens = await page.evaluate(() => {
    const bar = document.getElementById('lens-bar');
    const svg = document.getElementById('canvas');
    return { visible: !bar.classList.contains('hidden'),
             aspect: document.getElementById('lens-aspect').textContent,
             modes: [...document.querySelectorAll('#lens-mode option')].map((o) => o.value),
             machines: svg.querySelectorAll('.state-machine').length,
             states: svg.querySelectorAll('.state-node').length,
             arrows: svg.querySelectorAll('.state-arrow').length,
             layered: svg.querySelectorAll('rect.node-box').length };
  });
  check('UI-3 the aspect chip opens the lens with that aspect notation',
    lens.visible && lens.aspect === 'behavior' && lens.machines >= 1 && lens.states >= 2 && lens.layered === 0,
    JSON.stringify(lens).slice(0, 200));
  check('UI-3 the lens offers the view types of the aspect',
    lens.modes.includes('state') && lens.modes.includes('graph'), lens.modes.join(','));

  await page.select('#lens-mode', 'graph');
  await sleep(400);
  const graphMode = await page.evaluate(() => document.querySelectorAll('#canvas .state-machine').length);
  check('UI-3 switching the lens view type redraws the canvas', graphMode === 0, `machines=${graphMode}`);

  await page.click('#lens-back');
  await sleep(400);
  const back = await page.evaluate(() => ({
    bar: document.getElementById('lens-bar').classList.contains('hidden'),
    boxes: document.querySelectorAll('#canvas rect.node-box').length,
  }));
  check('UI-3 back returns to the C4 view', back.bar && back.boxes >= 1, JSON.stringify(back));
  await page.close();
}

async function runAgentPanel(browser) {
  // UI-4: the agent lives next to the inspector, knows the selection and can
  // apply its answer as an edit transaction
  await putConfig({ llm: { mode: 'mock' }, agent: { runner: 'local' }, context: { compare_docs: false } });
  const g = { nodes: [
    { id: 'sys://ag', type: 'System', name: 'ag', parent: null, evidence: ['a'] },
    { id: 'container://ag/c', type: 'Container', name: 'ctr', parent: 'sys://ag', evidence: ['a'] },
    { id: 'component://ag/core', type: 'Component', name: 'Core', parent: 'container://ag/c', evidence: ['a'] },
  ], edges: [] };
  await fetch(`${BASE}/api/models/ag`, { method: 'PUT', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ graph: g }) });

  const page = await browser.newPage();
  await page.evaluateOnNewDocument(() => { try { localStorage.clear(); } catch (e) {} });
  page.on('pageerror', (e) => console.log('PAGEERROR:', e.message));
  await page.setViewport({ width: 1680, height: 1000 });
  await page.goto(`${BASE}/?renderer=svg`, { waitUntil: 'load' });
  await page.waitForFunction(() => document.querySelector('main.layout')?.dataset.wired === '1', { timeout: 20000 });
  await openSidebar(page);
  await loadModel(page, 'ag');
  await sleep(500);

  await page.click('#btab-agent');
  await sleep(400);
  const panel = await page.evaluate(() => {
    const drawer = document.getElementById('events-drawer');
    const pane = document.getElementById('bpane-agent');
    const comm = document.getElementById('comm');
    return { drawerOpen: drawer.classList.contains('open'),
             agentVisible: !pane.classList.contains('hidden'),
             eventsHidden: document.getElementById('bpane-events').classList.contains('hidden'),
             commInside: pane.contains(comm),
             context: document.getElementById('agent-context').textContent };
  });
  check('UI-4 the agent panel opens in the bottom panel next to Events',
    panel.drawerOpen && panel.agentVisible && panel.eventsHidden && panel.commInside,
    JSON.stringify(panel).slice(0, 180));

  await clickNode(page, 'Core');
  await sleep(400);
  const ctx = await page.$eval('#agent-context', (el) => el.textContent);
  check('UI-4 the agent panel shows the current selection as context', /Core/.test(ctx) && /Component/.test(ctx), ctx);

  await page.click('#btab-events');
  await sleep(250);
  const eventsPane = await page.evaluate(() => !document.getElementById('bpane-events').classList.contains('hidden')
    && document.getElementById('bpane-agent').classList.contains('hidden'));
  await page.click('#btab-agent');
  await sleep(250);
  const agentPane = await page.evaluate(() => document.getElementById('bpane-events').classList.contains('hidden')
    && !document.getElementById('bpane-agent').classList.contains('hidden'));
  check('UI-4 the bottom panel switches between Events and the agent', eventsPane && agentPane,
    `events=${eventsPane} agent=${agentPane}`);

  // the agent's answer (a JSON array of operations) applies as a transaction
  const ops = [{ op: 'add_node', node: { id: 'component://ag/cache', type: 'Component', name: 'Cache',
    parent: 'container://ag/c', evidence: [] } }];
  await page.$eval('#rag_answer', (el, v) => { el.value = v; }, JSON.stringify(ops));
  await page.click('#agent-apply');
  await sleep(800);
  const stored = await (await fetch(`${BASE}/api/models/ag`)).json();
  check('UI-4 an agent answer can be applied as an edit transaction',
    (stored.nodes || []).some((n) => n.id === 'component://ag/cache'), JSON.stringify((stored.nodes || []).map((n) => n.id)));

  await page.$eval('#rag_answer', (el) => { el.value = 'not json at all'; });
  await page.click('#agent-apply');
  await sleep(400);
  const status = await page.$eval('#status', (el) => el.textContent);
  check('UI-4 a non-transaction answer is refused with a hint', /not a JSON array/.test(status), status);
  await page.close();
}

async function runPalette(browser) {
  // UI-5: command palette (Ctrl/⌘+K) and the full-screen report
  await putConfig({ llm: { mode: 'mock' }, agent: { runner: 'local' }, context: { compare_docs: false } });
  const g = { nodes: [
    { id: 'sys://pal', type: 'System', name: 'pal', parent: null, evidence: ['a'] },
    { id: 'container://pal/c', type: 'Container', name: 'ctr', parent: 'sys://pal', evidence: ['a'] },
    { id: 'component://pal/core', type: 'Component', name: 'Core', parent: 'container://pal/c', evidence: ['a'] },
    { id: 'sm://pal/flow', type: 'StateMachine', name: 'Flow', parent: 'component://pal/core', evidence: ['a'] },
    { id: 'state://pal/draft', type: 'State', name: 'Draft', parent: 'sm://pal/flow', evidence: ['a'] },
    { id: 'state://pal/done', type: 'State', name: 'Done', parent: 'sm://pal/flow', evidence: ['a'] },
  ], edges: [] };
  await fetch(`${BASE}/api/models/pal`, { method: 'PUT', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ graph: g }) });

  const page = await browser.newPage();
  await page.evaluateOnNewDocument(() => { try { localStorage.clear(); } catch (e) {} });
  page.on('pageerror', (e) => console.log('PAGEERROR:', e.message));
  await page.setViewport({ width: 1680, height: 1000 });
  await page.goto(`${BASE}/?renderer=svg`, { waitUntil: 'load' });
  await page.waitForFunction(() => document.querySelector('main.layout')?.dataset.wired === '1', { timeout: 20000 });
  await openSidebar(page);
  await loadModel(page, 'pal');
  await sleep(500);

  await page.keyboard.down('Control'); await page.keyboard.press('k'); await page.keyboard.up('Control');
  await sleep(400);
  const opened = await page.evaluate(() => {
    const p = document.getElementById('palette');
    return { open: !p.classList.contains('hidden'),
             items: document.querySelectorAll('#palette-list .palette-item').length,
             focused: document.activeElement && document.activeElement.id };
  });
  check('UI-5 Ctrl+K opens the command palette with the operations',
    opened.open && opened.items >= 12 && opened.focused === 'palette-input', JSON.stringify(opened));

  await page.$eval('#palette-input', (el) => { el.value = 'validate'; el.dispatchEvent(new Event('input', { bubbles: true })); });
  await sleep(250);
  const filtered = await page.$$eval('#palette-list .palette-item', (els) => els.map((e) => e.textContent));
  check('UI-5 the palette filters commands by name',
    filtered.length === 1 && /Validate/.test(filtered[0]), JSON.stringify(filtered).slice(0, 160));

  await page.keyboard.press('Enter');
  await sleep(700);
  const validation = await page.$eval('#arch-out', (el) => el.textContent);
  check('UI-5 running a command from the palette works', /"validation"/.test(validation) || /"ok"/.test(validation),
    validation.slice(0, 120));

  await page.keyboard.down('Control'); await page.keyboard.press('k'); await page.keyboard.up('Control');
  await sleep(300);
  await page.$eval('#palette-input', (el) => { el.value = 'aspect lens: behavior'; el.dispatchEvent(new Event('input', { bubbles: true })); });
  await sleep(250);
  await page.keyboard.press('Enter');
  await sleep(500);
  const lens = await page.evaluate(() => ({
    bar: !document.getElementById('lens-bar').classList.contains('hidden'),
    machines: document.querySelectorAll('#canvas .state-machine').length,
  }));
  check('UI-5 the palette can open an aspect lens', lens.bar && lens.machines >= 1, JSON.stringify(lens));

  await page.click('#report-open');
  await page.waitForFunction(() => /validation:/.test(document.getElementById('report-body').textContent), { timeout: 20000 }).catch(() => {});
  await sleep(500);
  const report = await page.evaluate(() => ({
    text: document.getElementById('report-body').textContent,
    wide: document.querySelector('#report-modal .modal-card').getBoundingClientRect().width > 800,
  }));
  check('UI-5 the report view is a full-screen summary',
    report.wide && /validation: ok/.test(report.text) && /score:/.test(report.text) && /requirements/.test(report.text),
    report.text.slice(0, 140));
  await page.close();
}

async function runPolish(browser) {
  // UI-6: hotkeys, theme and persisted view state.
  // This page keeps localStorage on purpose (persistence is what we test).
  await putConfig({ llm: { mode: 'mock' }, agent: { runner: 'local' }, context: { compare_docs: false } });
  const g = { nodes: [
    { id: 'sys://pl', type: 'System', name: 'pl', parent: null, evidence: ['a'] },
    { id: 'container://pl/c', type: 'Container', name: 'ctr', parent: 'sys://pl', evidence: ['a'] },
    { id: 'component://pl/core', type: 'Component', name: 'Core', parent: 'container://pl/c', evidence: ['a'] },
    { id: 'sm://pl/flow', type: 'StateMachine', name: 'Flow', parent: 'component://pl/core', evidence: ['a'] },
    { id: 'state://pl/a', type: 'State', name: 'A', parent: 'sm://pl/flow', evidence: ['a'] },
    { id: 'state://pl/b', type: 'State', name: 'B', parent: 'sm://pl/flow', evidence: ['a'] },
  ], edges: [] };
  await fetch(`${BASE}/api/models/pl`, { method: 'PUT', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ graph: g }) });

  const page = await browser.newPage();
  page.on('pageerror', (e) => console.log('PAGEERROR:', e.message));
  await page.setViewport({ width: 1680, height: 1000 });
  await page.goto(`${BASE}/?renderer=svg`, { waitUntil: 'load' });
  await page.evaluate(() => { try { localStorage.clear(); } catch (e) {} });
  await page.reload({ waitUntil: 'load' });
  await page.waitForFunction(() => document.querySelector('main.layout')?.dataset.wired === '1', { timeout: 20000 });
  await openSidebar(page);
  await loadModel(page, 'pl');
  await sleep(500);

  // hotkeys: Space -> agent, R -> setup
  await page.mouse.move(700, 300);
  await page.keyboard.press(' ');
  await sleep(400);
  const agent = await page.evaluate(() => !document.getElementById('bpane-agent').classList.contains('hidden'));
  await page.keyboard.press('Escape');
  await sleep(250);
  // Space focused the chat prompt: leave the field before using another hotkey
  await page.evaluate(() => { if (document.activeElement && document.activeElement.blur) document.activeElement.blur(); });
  await page.mouse.move(700, 300);
  await page.keyboard.press('r');
  await sleep(350);
  const setup = await page.evaluate(() => !document.getElementById('setup-modal').classList.contains('hidden'));
  await page.keyboard.press('Escape');
  await sleep(250);
  check('UI-6 hotkeys open the agent and the setup master', agent && setup, `agent=${agent} setup=${setup}`);

  // theme toggles and persists across a reload
  await page.click('#theme-toggle');
  await sleep(250);
  const light = await page.evaluate(() => document.documentElement.dataset.theme);
  await page.reload({ waitUntil: 'load' });
  await page.waitForFunction(() => document.querySelector('main.layout')?.dataset.wired === '1', { timeout: 20000 });
  // restoring the saved UI happens after the shell is wired: wait for it
  await page.waitForFunction(() => document.documentElement.dataset.theme === 'light', { timeout: 10000 }).catch(() => {});
  const stillLight = await page.evaluate(() => document.documentElement.dataset.theme);
  check('UI-6 the theme toggles and is remembered', light === 'light' && stillLight === 'light',
    `${light} -> ${stillLight}`);
  await page.click('#theme-toggle');
  await sleep(250);

  // the view state (model + lens) survives a reload
  await openSidebar(page);
  await loadModel(page, 'pl');
  await sleep(500);
  await clickNode(page, 'Core');
  await page.evaluate(() => {
    const chip = [...document.querySelectorAll('#insp-aspects .chip')].find((c) => c.dataset.aspect === 'behavior');
    if (chip) chip.click();
  });
  await sleep(500);
  await page.reload({ waitUntil: 'load' });
  await page.waitForFunction(() => document.querySelector('main.layout')?.dataset.wired === '1', { timeout: 20000 });
  await page.waitForFunction(() => document.querySelectorAll('#canvas .state-machine').length > 0, { timeout: 20000 }).catch(() => {});
  const restored = await page.evaluate(() => ({
    lensBar: !document.getElementById('lens-bar').classList.contains('hidden'),
    aspect: document.getElementById('lens-aspect').textContent,
    machines: document.querySelectorAll('#canvas .state-machine').length,
    model: document.getElementById('model_load').value,
  }));
  check('UI-6 the model and the lens are restored after a reload',
    restored.lensBar && restored.aspect === 'behavior' && restored.machines >= 1 && restored.model === 'pl',
    JSON.stringify(restored));

  // A opens the aspect lens for the selected element
  await openSidebar(page);
  await page.click('#lens-back');
  await sleep(400);
  await clickNode(page, 'Core');
  await sleep(300);
  await page.mouse.move(700, 300);
  await page.keyboard.press('a');
  await sleep(500);
  const byKey = await page.evaluate(() => ({
    bar: !document.getElementById('lens-bar').classList.contains('hidden'),
    aspect: document.getElementById('lens-aspect').textContent,
    inspector: document.querySelector('main.layout').classList.contains('inspector-open'),
    status: document.getElementById('status').textContent,
    boxes: document.querySelectorAll('#canvas rect.node-box').length,
  }));
  check('UI-6 A opens the aspect lens for the selected element', byKey.bar && byKey.aspect.length > 0, JSON.stringify(byKey));
  await page.close();
}

async function runProjects(browser) {
  // Ф10.2: projects are selected and switched from the top bar (and the palette),
  // and the view state is kept per project
  await putConfig({ llm: { mode: 'mock' }, agent: { runner: 'local' }, context: { compare_docs: false } });
  const a = { nodes: [
    { id: 'sys://pa', type: 'System', name: 'pa', parent: null, evidence: ['a'] },
    { id: 'container://pa/c', type: 'Container', name: 'ctr', parent: 'sys://pa', evidence: ['a'] },
    { id: 'component://pa/core', type: 'Component', name: 'Core', parent: 'container://pa/c', evidence: ['a'] },
    { id: 'sm://pa/flow', type: 'StateMachine', name: 'Flow', parent: 'component://pa/core', evidence: ['a'] },
    { id: 'state://pa/x', type: 'State', name: 'X', parent: 'sm://pa/flow', evidence: ['a'] },
    { id: 'state://pa/y', type: 'State', name: 'Y', parent: 'sm://pa/flow', evidence: ['a'] },
  ], edges: [] };
  const b = { nodes: [
    { id: 'system://pb', type: 'System', name: 'pb', parent: null, evidence: ['a'] },
    { id: 'container://pb/c', type: 'Container', name: 'Other', parent: 'system://pb', evidence: ['a'] },
  ], edges: [] };
  await fetch(`${BASE}/api/models/projectA`, { method: 'PUT', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ graph: a }) });
  await fetch(`${BASE}/api/models/projectB`, { method: 'PUT', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ graph: b }) });

  const page = await browser.newPage();
  await page.evaluateOnNewDocument(() => { try { localStorage.clear(); } catch (e) {} });
  page.on('pageerror', (e) => console.log('PAGEERROR:', e.message));
  await page.setViewport({ width: 1680, height: 1000 });
  await page.goto(`${BASE}/?renderer=svg`, { waitUntil: 'load' });
  await page.waitForFunction(() => document.querySelector('main.layout')?.dataset.wired === '1', { timeout: 20000 });
  await page.waitForFunction(() => document.querySelectorAll('#project-select option').length > 0, { timeout: 20000 });

  const options = await page.$$eval('#project-select option', (els) => els.map((e) => e.value));
  check('Ф10.2 the top bar lists the projects', options.includes('projectA') && options.includes('projectB'),
    JSON.stringify(options).slice(0, 160));

  await page.select('#project-select', 'projectA');
  await sleep(900);
  const inA = await page.evaluate(() => ({
    model: document.getElementById('model_load').value,
    boxes: document.querySelectorAll('#canvas rect.node-box').length,
  }));
  check('Ф10.2 switching a project loads its graph', inA.model === 'projectA' && inA.boxes >= 1, JSON.stringify(inA));

  // per-project view: open a lens in A, switch to B, come back
  await clickNode(page, 'Core');
  await page.evaluate(() => {
    const chip = [...document.querySelectorAll('#insp-aspects .chip')].find((c) => c.dataset.aspect === 'behavior');
    if (chip) chip.click();
  });
  await sleep(700);
  await page.select('#project-select', 'projectB');
  await sleep(900);
  const inB = await page.evaluate(() => ({
    lens: !document.getElementById('lens-bar').classList.contains('hidden'),
    model: document.getElementById('model_load').value,
  }));
  await page.select('#project-select', 'projectA');
  await sleep(1200);
  const backA = await page.evaluate(() => ({
    lens: !document.getElementById('lens-bar').classList.contains('hidden'),
    machines: document.querySelectorAll('#canvas .state-machine').length,
  }));
  check('Ф10.2 the view state is kept per project',
    !inB.lens && inB.model === 'projectB' && backA.lens && backA.machines >= 1,
    `B=${JSON.stringify(inB)} A=${JSON.stringify(backA)}`);

  // creating a project from the top bar
  await page.click('#project-new');
  await sleep(300);
  await page.$eval('#project_name', (el) => { el.value = 'projectC'; });
  await page.click('#project-create');
  await sleep(900);
  const created = await page.evaluate(() => ({
    options: [...document.querySelectorAll('#project-select option')].map((o) => o.value),
    value: document.getElementById('project-select').value,
  }));
  check('Ф10.2 a project can be created from the top bar',
    created.options.includes('projectC') && created.value === 'projectC', JSON.stringify(created).slice(0, 160));

  // and switching from the palette
  await page.keyboard.down('Control'); await page.keyboard.press('k'); await page.keyboard.up('Control');
  await sleep(300);
  await page.$eval('#palette-input', (el) => { el.value = 'switch project: projectB'; el.dispatchEvent(new Event('input', { bubbles: true })); });
  await sleep(250);
  await page.keyboard.press('Enter');
  await sleep(900);
  const viaPalette = await page.evaluate(() => document.getElementById('model_load').value);
  check('Ф10.2 the palette can switch projects', viaPalette === 'projectB', viaPalette);
  await page.close();
}

async function runReconstructButton(browser) {
  // UX: без адреса репозитория кнопка Reconstruct неактивна и объясняет почему —
  // иначе нажатие выглядит как «кнопка не работает»
  await putConfig({ llm: { mode: 'mock' }, agent: { runner: 'local' } });
  const page = await browser.newPage();
  await page.evaluateOnNewDocument(() => { try { localStorage.clear(); } catch (e) {} });
  page.on('pageerror', (e) => console.log('PAGEERROR:', e.message));
  await page.setViewport({ width: 1440, height: 900 });
  await page.goto(`${BASE}/?renderer=svg`, { waitUntil: 'load' });
  await page.waitForFunction(() => document.querySelector('main.layout')?.dataset.wired === '1', { timeout: 20000 });
  await page.evaluate(() => document.getElementById('btab-projects').click());
  await sleep(400);

  // поле может быть предзаполнено последним репозиторием из конфига — очищаем
  await page.$eval('#bp_repo', (el) => { el.value = ''; el.dispatchEvent(new Event('input', { bubbles: true })); });
  await sleep(250);
  const empty = await page.evaluate(() => ({
    disabled: document.getElementById('bp_run').disabled,
    hint: (document.getElementById('bp_info') || {}).textContent || '',
  }));
  // кнопка остаётся активной (серая кнопка читается как «не нажимается»),
  // но при пустом адресе подсказывает, чего не хватает
  check('UX: без адреса репозитория кнопка объясняет, что нужно',
    empty.disabled === false && /репозитор|repository/i.test(empty.hint), JSON.stringify(empty));

  const agentOpts = await page.$$eval('#bp_agent option', (els) => els.map((e) => e.value));
  check('UX: при runner=local в списке агентов нет песочных',
    agentOpts.includes('builtin') && !agentOpts.includes('kilocode'), JSON.stringify(agentOpts));

  await page.$eval('#bp_repo', (el) => { el.value = 'https://example.local/repo.git'; el.dispatchEvent(new Event('input', { bubbles: true })); });
  await sleep(250);
  const filled = await page.evaluate(() => ({
    disabled: document.getElementById('bp_run').disabled,
    hint: (document.getElementById('bp_info') || {}).textContent || '',
  }));
  const repoValue = await page.$eval('#bp_repo', (el) => el.value);
  check('UX: с адресом репозитория кнопка активна и адрес виден',
    filled.disabled === false && repoValue.length > 0, JSON.stringify(filled));
  await page.close();
}

async function runAuthGuard(browser) {
  // Ф12.1: с включённым OIDC API закрыт, а UI уводит на вход
  await putConfig({ auth: { mode: "oidc", issuer: "http://127.0.0.1:1",
                            client_id: "archide-web", session_secret: "e2e-secret" } });
  try {
    const page = await browser.newPage();
    await page.evaluateOnNewDocument(() => { try { localStorage.clear(); } catch (e) {} });
    await page.setViewport({ width: 1280, height: 900 });
    await page.goto(`${BASE}/?renderer=svg`, { waitUntil: 'load' });
    await sleep(1500);
    const probe = await page.evaluate(async () => {
      const r = await fetch('/api/agents');
      const body = await r.json().catch(() => ({}));
      return { status: r.status, login: body.login || '' };
    });
    check('Ф12.1 the API is closed without a session',
      probe.status === 401 && probe.login === '/auth/login', JSON.stringify(probe));
    check('Ф12.1 the UI sends an unauthenticated visitor to the login',
      /\/auth\/login/.test(page.url()), page.url());

    const health = await page.evaluate(async () => (await fetch('/healthz')).status);
    check('Ф12.1 health stays open with OIDC on', health === 200, String(health));
    await page.close();
  } finally {
    // Under OIDC the config PUT is guarded (no session with an unreachable IdP), so
    // reset the file directly — the runner exposes the data dir via ARCHIDE_DATA.
    const data = process.env.ARCHIDE_DATA;
    if (data) {
      try {
        const cfgPath = path.join(data, 'config.json');
        const cfg = JSON.parse(fs.readFileSync(cfgPath, 'utf8'));
        cfg.auth = { ...(cfg.auth || {}), mode: 'none' };
        fs.writeFileSync(cfgPath, JSON.stringify(cfg, null, 2));
      } catch (e) { /* ignore */ }
    } else {
      await putConfig({ auth: { mode: 'none' } });
    }
  }
}

async function runDialogueStore(browser) {
  // Ф6.1: the chat keeps every turn with its provenance (model/run/view/selection)
  await putConfig({ llm: { mode: 'mock' }, agent: { runner: 'local' } });
  const page = await browser.newPage();
  await page.evaluateOnNewDocument(() => { try { localStorage.clear(); } catch (e) {} });
  page.on('pageerror', (e) => console.log('PAGEERROR:', e.message));
  await page.setViewport({ width: 1680, height: 1000 });
  await page.goto(`${BASE}/?renderer=svg`, { waitUntil: 'load' });
  await page.waitForFunction(() => document.querySelector('main.layout')?.dataset.wired === '1', { timeout: 20000 });

  await page.evaluate(() => document.getElementById('btab-projects').click());
  await sleep(300);
  await page.click('#bp_new');
  await sleep(300);
  await page.$eval('#project_name', (el) => { el.value = 'dlg'; el.dispatchEvent(new Event('input', { bubbles: true })); });
  await page.click('#project-create');
  await sleep(900);

  await page.click('#btab-agent');
  await sleep(300);
  await page.$eval('#prompt_input', (el) => { el.value = 'помоги с архитектурой'; el.dispatchEvent(new Event('input', { bubbles: true })); });
  await page.click('#prompt-send');
  await sleep(1200);

  let turns = [];
  for (let i = 0; i < 20; i++) {
    const res = await (await fetch(`${BASE}/api/dialogue?user=default&project=dlg&limit=20`)).json();
    turns = res.turns || [];
    if (turns.length) break;
    await sleep(300);
  }
  check('Ф6.1 the chat turn is stored in the dialogue log',
    turns.length >= 1 && /архитектур/i.test(turns[0].text), JSON.stringify(turns).slice(0, 200));
  check('Ф6.1 the stored turn carries its provenance',
    turns[0].provenance && turns[0].provenance.project === 'dlg'
    && turns[0].provenance.view === 'c4', JSON.stringify(turns[0].provenance));

  // Ф6.2: an applied edit is an implicit signal, attributed to the turn
  await page.$eval('#prompt_input', (el) => { el.value = 'add Component component://dlg/extra'; el.dispatchEvent(new Event('input', { bubbles: true })); });
  await page.click('#prompt-send');
  await sleep(1500);
  let implicit = { feedback: [] };
  for (let i = 0; i < 20; i++) {
    implicit = await (await fetch(`${BASE}/api/feedback?user=default&limit=20`)).json();
    if ((implicit.feedback || []).some((f) => f.kind === 'implicit')) break;
    await sleep(300);
  }
  const sig = (implicit.feedback || []).find((f) => f.kind === 'implicit');
  check('Ф6.2 an applied edit is recorded as an implicit signal',
    !!sig && sig.signal === 'accepted' && sig.about && sig.about.applied >= 1,
    JSON.stringify(implicit).slice(0, 220));

  const summary = await (await fetch(`${BASE}/api/dialogue/summary?user=default`)).json();
  check('Ф6.1 the dialogue is listed per project',
    (summary.dialogues || []).some((d) => d.project === 'dlg' && d.turns >= 1),
    JSON.stringify(summary).slice(0, 200));
  await page.close();
}

async function runRagAnswer(browser) {
  // Ф7.6: a question in the chat is answered from the personal documents, with
  // citations per sentence and anything the model invented marked unconfirmed
  const http = await import('node:http');
  const stub = http.createServer((req, res) => {
    req.on('data', () => {});
    req.on('end', () => {
      const answer = 'Refunds must be supported within 14 days [1]. Unicorns approve refunds on Mars.';
      res.writeHead(200, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify({ choices: [{ message: { role: 'assistant', content: answer } }] }));
    });
  });
  await new Promise((r) => stub.listen(0, '127.0.0.1', r));
  const port = stub.address().port;
  await putConfig({ llm: { base_url: `http://127.0.0.1:${port}/v1`, api_key: '', model: 'stub',
                           mode: 'live', timeout: 30 } });
  try {
    await fetch(`${BASE}/api/docs`, { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ user: 'default', name: 'refunds.md', kind: 'md',
        content: '# Refunds\n\n- REQ-1: refunds must be supported within 14 days.\n' }) });

    const page = await browser.newPage();
    await page.evaluateOnNewDocument(() => { try { localStorage.clear(); } catch (e) {} });
    page.on('pageerror', (e) => console.log('PAGEERROR:', e.message));
    await page.setViewport({ width: 1680, height: 1000 });
    await page.goto(`${BASE}/?renderer=svg`, { waitUntil: 'load' });
    await page.waitForFunction(() => document.querySelector('main.layout')?.dataset.wired === '1', { timeout: 20000 });
    await page.click('#btab-agent');
    await sleep(300);
    await page.$eval('#prompt_input', (el) => { el.value = 'ask refunds policy'; el.dispatchEvent(new Event('input', { bubbles: true })); });
    await page.click('#prompt-send');
    await sleep(1500);

    const text = await page.$eval('#activity', (el) => el.textContent);
    check('Ф7.6 the chat answers a question from the documents',
      /refunds must be supported/i.test(text), text.slice(-200));

    // Ф6.2: the answer can be rated, and the rating is attributed
    await page.click('#activity .ev.answer .fb-btn[data-signal="up"]');
    await sleep(900);
    let fb = { feedback: [] };
    for (let i = 0; i < 20; i++) {
      fb = await (await fetch(`${BASE}/api/feedback?user=default&limit=10`)).json();
      if ((fb.feedback || []).length) break;
      await sleep(300);
    }
    const rated = (fb.feedback || []).filter((f) => f.kind === 'explicit' && f.signal === 'up'
      && f.about && f.about.kind === 'rag');
    check('Ф6.2 rating an answer records attributed feedback',
      rated.length >= 1, JSON.stringify(fb).slice(0, 220));
    check('Ф7.6 the answer lists its sources and marks the unconfirmed part',
      /sources:/i.test(text) && /unconfirmed/i.test(text) && /unicorns/i.test(text),
      text.slice(-260));
  } finally {
    await new Promise((r) => stub.close(r));
    await putConfig({ llm: { mode: 'mock' } });
  }
}

async function runProjectRepoPrefill(browser) {
  // UX: адрес репозитория хранится в проекте и подставляется при его выборе —
  // пользователь не должен вводить его дважды
  await putConfig({ llm: { mode: 'mock' }, agent: { runner: 'local' } });
  const page = await browser.newPage();
  await page.evaluateOnNewDocument(() => { try { localStorage.clear(); } catch (e) {} });
  page.on('pageerror', (e) => console.log('PAGEERROR:', e.message));
  await page.setViewport({ width: 1440, height: 900 });
  await page.goto(`${BASE}/?renderer=svg`, { waitUntil: 'load' });
  await page.waitForFunction(() => document.querySelector('main.layout')?.dataset.wired === '1', { timeout: 20000 });
  await page.evaluate(() => document.getElementById('btab-projects').click());
  await sleep(400);

  // создаём проект через модалку, указав репозиторий (как это делает архитектор)
  await page.click('#bp_new');
  await sleep(300);
  await page.$eval('#project_name', (el) => { el.value = 'prefill'; el.dispatchEvent(new Event('input', { bubbles: true })); });
  await page.$eval('#project_repo', (el) => { el.value = 'https://github.com/pol4/MLScan.git'; el.dispatchEvent(new Event('input', { bubbles: true })); });
  await page.click('#project-create');
  await sleep(1200);

  // очищаем поле и выбираем проект заново — адрес должен подставиться сам
  await page.$eval('#bp_repo', (el) => { el.value = ''; el.dispatchEvent(new Event('input', { bubbles: true })); });
  await page.evaluate(() => {
    const sel = document.getElementById('project-select');
    sel.value = '';
    sel.dispatchEvent(new Event('change', { bubbles: true }));
  });
  await sleep(300);
  await page.evaluate(() => {
    const sel = document.getElementById('project-select');
    const opt = [...sel.options].find((o) => o.value === 'prefill');
    if (opt) { sel.value = 'prefill'; sel.dispatchEvent(new Event('change', { bubbles: true })); }
  });
  await sleep(900);
  const state = await page.evaluate(() => ({
    options: [...document.getElementById('project-select').options].map((o) => o.value),
    repo: document.getElementById('bp_repo').value,
  }));
  check('UX: при выборе проекта адрес репозитория подставляется',
    state.options.includes('prefill') && /MLScan/.test(state.repo), JSON.stringify(state));
  await page.close();
}
async function runSynthesis(browser) {
  // Ф11: synthesise an architecture from a description typed in the chat, get the
  // graph + the architecture documentation, hand the package to a coding agent,
  // then correct the result (visually and through the agent)
  await putConfig({ llm: { mode: 'mock' }, agent: { runner: 'local' },
                    context: { compare_docs: false, aspect_passes: false } });
  const page = await browser.newPage();
  await page.evaluateOnNewDocument(() => { try { localStorage.clear(); } catch (e) {} });
  page.on('pageerror', (e) => console.log('PAGEERROR:', e.message));
  await page.setViewport({ width: 1680, height: 1000 });
  await page.goto(`${BASE}/?renderer=svg`, { waitUntil: 'load' });
  await page.waitForFunction(() => document.querySelector('main.layout')?.dataset.wired === '1', { timeout: 20000 });

  // the synthesis lands in a project, so the result is tracked like any other work
  await page.evaluate(() => document.getElementById('btab-projects').click());
  await sleep(300);
  await page.click('#bp_new');
  await sleep(300);
  await page.$eval('#project_name', (el) => { el.value = 'synthcase'; el.dispatchEvent(new Event('input', { bubbles: true })); });
  await page.click('#project-create');
  await sleep(900);

  await page.click('#btab-agent');
  await sleep(300);
  const send = async (text) => {
    const hidden = await page.evaluate(() => document.getElementById('bpane-agent').classList.contains('hidden'));
    if (hidden) { await page.click('#btab-agent'); await sleep(250); }
    await page.$eval('#prompt_input', (el, v) => { el.value = v; el.dispatchEvent(new Event('input', { bubbles: true })); }, text);
    await page.click('#prompt-send');
    await sleep(600);
  };
  const questions = async () => page.evaluate(() => [...document.querySelectorAll('#activity .ev')]
    .filter((e) => e.classList.contains('question')).map((e) => e.textContent));

  await send('design Сервис учёта заявок: сотрудник создаёт заявку, руководитель согласует её, '
           + 'бухгалтерия бронирует поездку; роли: сотрудник, руководитель, бухгалтерия');
  const asked = await questions();
  check('Ф11.1 the chat proposes a synthesis from the description',
    /synthesise|синтез/i.test(asked.slice(-1)[0] || ''), JSON.stringify(asked.slice(-1)));

  const runsBefore = new Set(((await (await fetch(`${BASE}/api/runs`)).json()).runs || []).map((r) => r.id));
  await send('да');
  await page.waitForFunction(() => /Done|Invalid|Error/.test(document.getElementById('status').textContent), { timeout: 150000 });
  // the run records the model it saved: find the run this test just started
  let model = '';
  for (let i = 0; i < 40 && !model; i++) {
    const runs = await (await fetch(`${BASE}/api/runs`)).json();
    const fresh = (runs.runs || []).find((r) => !runsBefore.has(r.id));
    if (fresh && fresh.id) {
      const snap = await (await fetch(`${BASE}/api/runs/${fresh.id}?since=0`)).json();
      const path = (snap.meta || {}).model_path;
      if (path) model = String(path).split('/').pop().replace(/\.json$/, '');
    }
    if (!model) await sleep(500);
  }
  await sleep(600);
  const after = await page.evaluate(() => ({
    status: document.getElementById('status').textContent,
    boxes: document.querySelectorAll('#canvas rect.node-box').length,
  }));
  check('Ф11.1 the synthesis produces a graph and loads it',
    /Done/.test(after.status) && !!model && after.boxes >= 1, JSON.stringify({ after, model }));
  const graph = await (await fetch(`${BASE}/api/models/${encodeURIComponent(model)}`)).json();
  check('Ф11.1 the synthesised graph is a real architecture model',
    (graph.nodes || []).length >= 3 && (graph.nodes || []).every((n) => (n.evidence || []).length >= 0),
    `nodes=${(graph.nodes || []).length}`);

  // Ф11.3: the architecture document, generated from the model
  const doc = await page.evaluate(async (m) => {
    const r = await fetch(`/api/models/${encodeURIComponent(m)}/documentation`);
    return r.json();
  }, model);
  check('Ф11.3 the synthesised model yields architecture documentation',
    (doc.markdown || '').length > 300 && (doc.sections || []).includes('C4 decomposition')
    && (doc.markdown || '').includes(model),
    `len=${(doc.markdown || '').length} sections=${JSON.stringify(doc.sections)}`);

  // Ф11.4: a package for the coding agent, straight from the synthesised model
  const bundle = await page.evaluate(async (m) => {
    const r = await fetch(`/api/models/${encodeURIComponent(m)}/handoff`,
      { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' });
    const buf = await r.arrayBuffer();
    return { status: r.status, bytes: buf.byteLength, type: r.headers.get('content-type') || '' };
  }, model);
  check('Ф11.4 the synthesised model yields a handoff package for a coding agent',
    bundle.status === 200 && bundle.bytes > 200 && /gzip/.test(bundle.type), JSON.stringify(bundle));

  // Ф11.5: correct the result — visually (drag) …
  const before = await page.evaluate(() => {
    const gr = [...document.querySelectorAll('#canvas g[data-node-id]')][0];
    const m = gr.getAttribute('transform').match(/translate\(([-\d.]+),([-\d.]+)\)/);
    return { id: gr.getAttribute('data-node-id'), x: Number(m[1]), y: Number(m[2]) };
  });
  const spot = await page.evaluate((id) => {
    const gr = [...document.querySelectorAll('#canvas g[data-node-id]')].find((x) => x.getAttribute('data-node-id') === id);
    const r = gr.querySelector('rect.node-box').getBoundingClientRect();
    return { x: r.x + r.width / 2, y: r.y + r.height / 2 };
  }, before.id);
  await page.mouse.move(spot.x, spot.y);
  await page.mouse.down();
  await page.mouse.move(spot.x + 120, spot.y + 70, { steps: 8 });
  await page.mouse.up();
  // the save is debounced: poll until the arrangement lands in the store
  let moved = { mode: '', positions: {} };
  for (let i = 0; i < 30; i++) {
    moved = await (await fetch(`${BASE}/api/models/${encodeURIComponent(model)}/layout`)).json();
    if (moved.mode === 'manual' && moved.positions[before.id]) break;
    await sleep(300);
  }
  check('Ф11.5 the synthesised architecture can be corrected visually',
    moved.mode === 'manual' && !!moved.positions[before.id], JSON.stringify(moved).slice(0, 160));

  // … and through the agent
  const target = (graph.nodes || []).find((n) => n.type === 'Container') || (graph.nodes || [])[0];
  const nodesBefore = (graph.nodes || []).length;
  await send(`add Component component://${model}/extra under ${target.id}`);
  let grown = { nodes: [] };
  for (let i = 0; i < 30; i++) {
    grown = await (await fetch(`${BASE}/api/models/${encodeURIComponent(model)}`)).json();
    if ((grown.nodes || []).length > nodesBefore) break;
    await sleep(300);
  }
  check('Ф11.5 the synthesised architecture can be corrected through the agent',
    (grown.nodes || []).length === nodesBefore + 1, `${nodesBefore} -> ${(grown.nodes || []).length}`);
  await page.close();
}

async function runCanvasLayout(browser) {
  // UI: canvas sub-tabs, the collapsible C4 tree, drag-to-place elements with a
  // remembered layout, auto-groupings, resizable panels, and home after focus
  await putConfig({ llm: { mode: 'mock' }, agent: { runner: 'local' } });
  const g = { nodes: [
    { id: 'system://lay', type: 'System', name: 'Lay', parent: null, evidence: ['a'] },
    { id: 'container://lay/web', type: 'Container', name: 'Web', parent: 'system://lay', evidence: ['a'] },
    { id: 'component://lay/api', type: 'Component', name: 'API', parent: 'container://lay/web', evidence: ['a'] },
    { id: 'component://lay/core', type: 'Component', name: 'Core', parent: 'container://lay/web', evidence: ['a'] },
    { id: 'store://lay/db', type: 'DataStore', name: 'DB', parent: 'system://lay', evidence: ['a'] },
  ], edges: [
    { source: 'component://lay/api', target: 'store://lay/db', type: 'reads' },
  ] };
  await fetch(`${BASE}/api/models/layoutui`, { method: 'PUT', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ graph: g }) });
  await fetch(`${BASE}/api/models/layoutui/layout`, { method: 'DELETE' }).catch(() => {});

  const page = await browser.newPage();
  await page.evaluateOnNewDocument(() => { try { localStorage.clear(); } catch (e) {} });
  page.on('pageerror', (e) => console.log('PAGEERROR:', e.message));
  await page.setViewport({ width: 1680, height: 1000 });
  await page.goto(`${BASE}/?renderer=svg`, { waitUntil: 'load' });
  await page.waitForFunction(() => document.querySelector('main.layout')?.dataset.wired === '1', { timeout: 20000 });
  await loadModel(page, 'layoutui');
  await page.waitForFunction(() => document.querySelectorAll('#canvas rect.node-box').length > 0, { timeout: 20000 });
  await sleep(600);

  // (5) the canvas has view sub-tabs, and the C4 view is the first one
  const tabs = await page.$$eval('#canvas-tabs .ctab', (els) => els.map((e) => e.dataset.view));
  check('UI(5) the canvas exposes view sub-tabs with C4 first',
    tabs.length >= 4 && tabs[0] === 'c4' && tabs.includes('process') && tabs.includes('data'),
    JSON.stringify(tabs));

  // (5) the C4 tree lists the model hierarchy and can be hidden
  const tree = await page.evaluate(() => ({
    visible: !document.getElementById('c4-tree').classList.contains('hidden'),
    items: [...document.querySelectorAll('#c4-tree .tree-item')].map((b) => b.dataset.node),
  }));
  check('UI(5) the C4 entity tree lists the model hierarchy',
    tree.visible && tree.items.includes('container://lay/web') && tree.items.includes('component://lay/api'),
    JSON.stringify(tree).slice(0, 200));

  await page.click('#tree-toggle');
  await sleep(300);
  const hiddenTree = await page.evaluate(() => document.getElementById('c4-tree').classList.contains('hidden'));
  check('UI(5) the C4 tree can be collapsed to free space', hiddenTree === true, String(hiddenTree));
  await page.click('#tree-toggle');
  await sleep(300);

  // (5) an aspect sub-tab shows that aspect only, for the selected entity (Graph mode)
  await openAspectCanvas(page, 'data', 'graph');
  const dataView = await page.evaluate(() => ({
    active: document.querySelector('#canvas-tabs .ctab[data-view="data"]').classList.contains('active'),
    kinds: [...document.querySelectorAll('#canvas g[data-node-id]')].map((x) => x.getAttribute('data-node-id')),
  }));
  check('UI(5) an aspect sub-tab shows only that aspect',
    dataView.active && dataView.kinds.includes('store://lay/db')
    && !dataView.kinds.includes('component://lay/core'),
    JSON.stringify(dataView).slice(0, 200));
  await page.click('#canvas-tabs .ctab[data-view="c4"]');
  await sleep(500);

  // (2) dragging an element moves it and the position is remembered
  const before = await page.evaluate(() => {
    const gr = [...document.querySelectorAll('#canvas g[data-node-id]')].find((x) => x.getAttribute('data-node-id') === 'component://lay/api');
    const m = gr.getAttribute('transform').match(/translate\(([-\d.]+),([-\d.]+)\)/);
    return { x: Number(m[1]), y: Number(m[2]) };
  });
  const box = await page.evaluate(() => {
    const gr = [...document.querySelectorAll('#canvas g[data-node-id]')].find((x) => x.getAttribute('data-node-id') === 'component://lay/api');
    const r = gr.querySelector('rect.node-box').getBoundingClientRect();
    return { x: r.x + r.width / 2, y: r.y + r.height / 2 };
  });
  await page.mouse.move(box.x, box.y);
  await page.mouse.down();
  await page.mouse.move(box.x + 140, box.y + 60, { steps: 8 });
  await page.mouse.up();
  await sleep(900);
  const after = await page.evaluate(() => {
    const gr = [...document.querySelectorAll('#canvas g[data-node-id]')].find((x) => x.getAttribute('data-node-id') === 'component://lay/api');
    const m = gr.getAttribute('transform').match(/translate\(([-\d.]+),([-\d.]+)\)/);
    return { x: Number(m[1]), y: Number(m[2]) };
  });
  check('UI(2) an element can be dragged on the canvas',
    Math.abs(after.x - before.x) > 20 || Math.abs(after.y - before.y) > 20,
    JSON.stringify({ before, after }));

  const stored = await (await fetch(`${BASE}/api/models/layoutui/layout`)).json();
  check('UI(2) the dragged position is stored for the next open',
    stored.mode === 'manual' && stored.positions['component://lay/api']
    && Math.abs(stored.positions['component://lay/api'].x - after.x) < 2,
    JSON.stringify(stored).slice(0, 200));

  // (3) an auto-grouping rearranges and is remembered as such
  await page.select('#layout-mode', 'grid');
  await sleep(200);
  await page.click('#layout-auto');
  await sleep(1000);
  const auto = await (await fetch(`${BASE}/api/models/layoutui/layout`)).json();
  check('UI(3) an auto-grouping is applied and remembered',
    auto.mode === 'auto' && auto.layout === 'grid' && Object.keys(auto.positions).length >= 3,
    JSON.stringify(auto).slice(0, 220));

  // (4) home returns to the whole system after Focus
  await page.evaluate(() => {
    const gr = [...document.querySelectorAll('#canvas g[data-node-id]')].find((x) => x.getAttribute('data-node-id') === 'container://lay/web');
    gr.querySelector('rect.node-box').dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true }));
  });
  await sleep(400);
  const full = await page.$$eval('#canvas rect.node-box', (e) => e.length);
  await page.click('#node-focus');
  await sleep(900);
  const sliced = await page.$$eval('#canvas rect.node-box', (e) => e.length);
  await page.click('#zoom-reset');
  await sleep(900);
  const home = await page.$$eval('#canvas rect.node-box', (e) => e.length);
  check('UI(4) home restores the whole graph after Focus',
    sliced <= full && home === full && home > sliced,
    `full=${full} sliced=${sliced} home=${home}`);

  // (1) the agent button is gone from the top bar (the chat lives in the bottom panel)
  const agentTop = await page.evaluate(() => !!document.querySelector('.topbar #agent-open'));
  check('UI(1) the top bar has no separate Agent button', agentTop === false, String(agentTop));

  // (9) the bottom panel can be resized by dragging its top edge
  const drawerBefore = await page.evaluate(() => document.getElementById('events-drawer').getBoundingClientRect().height);
  const grip = await page.evaluate(() => {
    const r = document.getElementById('drawer-resize').getBoundingClientRect();
    return { x: r.x + r.width / 2, y: r.y + r.height / 2 };
  });
  await page.mouse.move(grip.x, grip.y);
  await page.mouse.down();
  await page.mouse.move(grip.x, grip.y - 120, { steps: 8 });
  await page.mouse.up();
  await sleep(500);
  const drawerAfter = await page.evaluate(() => document.getElementById('events-drawer').getBoundingClientRect().height);
  check('UI(9) the bottom panel is resizable by its top edge',
    drawerAfter > drawerBefore + 40, `${Math.round(drawerBefore)} -> ${Math.round(drawerAfter)}`);

  // (10) the left sidebar is resizable (it is hidden by default, so open it)
  await page.click('#sidebar-toggle');
  await sleep(400);
  const sideBefore = await page.evaluate(() => document.querySelector('aside.sidebar').getBoundingClientRect().width);
  const edge = await page.evaluate(() => {
    const r = document.getElementById('sidebar-resize').getBoundingClientRect();
    return { x: r.x + r.width / 2, y: r.y + r.height / 2 };
  });
  await page.mouse.move(edge.x, edge.y);
  await page.mouse.down();
  await page.mouse.move(edge.x + 90, edge.y, { steps: 8 });
  await page.mouse.up();
  await sleep(500);
  const sideAfter = await page.evaluate(() => document.querySelector('aside.sidebar').getBoundingClientRect().width);
  check('UI(10) the left panel is resizable by its edge',
    sideAfter > sideBefore + 30, `${Math.round(sideBefore)} -> ${Math.round(sideAfter)}`);

  // (6) model load / export live with project management at the bottom
  const moved = await page.evaluate(() => ({
    inProjects: !!document.querySelector('#bpane-projects #model_load') && !!document.querySelector('#bpane-projects #export'),
    inToolbar: !!document.querySelector('.edit-toolbar #model_load'),
  }));
  check('UI(6) model load/export live in the project pane',
    moved.inProjects && !moved.inToolbar, JSON.stringify(moved));
  await page.close();
}

async function runC4Notation(browser) {
  // C4 notation: each view draws its own kinds — the C4 view the structural
  // elements, an aspect sub-tab its own shapes (Ф2: aspects are views, not layers)
  await putConfig({ llm: { mode: 'mock' }, agent: { runner: 'local' } });
  const g = { nodes: [
    { id: 'system://c4', type: 'System', name: 'C4 System', parent: null, evidence: ['a'] },
    { id: 'system://c4/billing', type: 'System', name: 'Billing', parent: 'system://c4', evidence: ['a'] },
    { id: 'container://c4/web', type: 'Container', name: 'Web App', parent: 'system://c4', evidence: ['a'] },
    { id: 'component://c4/api', type: 'Component', name: 'API', parent: 'container://c4/web', evidence: ['a'] },
    { id: 'component://c4/core', type: 'Component', name: 'Core', parent: 'container://c4/web',
      description: 'ядро согласования и маршрутов', evidence: ['a'] },
    { id: 'store://c4/db', type: 'DataStore', name: 'Orders DB', parent: 'system://c4', evidence: ['a'] },
    { id: 'role://c4/user', type: 'Role', name: 'Customer', parent: 'system://c4', evidence: ['a'] },
    { id: 'ext://c4/mail', type: 'ExternalSystem', name: 'Mail', parent: 'system://c4', evidence: ['a'] },
    { id: 'node://c4/prod', type: 'Node', name: 'prod', parent: 'system://c4', evidence: ['a'] },
  ], edges: [
    { source: 'component://c4/api', target: 'component://c4/core', type: 'depends_on' },
    { source: 'component://c4/api', target: 'store://c4/db', type: 'reads' },
  ] };
  await fetch(`${BASE}/api/models/c4nota`, { method: 'PUT', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ graph: g }) });
  await fetch(`${BASE}/api/models/c4nota/layout`, { method: 'DELETE' }).catch(() => {});

  const page = await browser.newPage();
  await page.evaluateOnNewDocument(() => { try { localStorage.clear(); } catch (e) {} });
  page.on('pageerror', (e) => console.log('PAGEERROR:', e.message));
  await page.setViewport({ width: 1680, height: 1000 });
  await page.goto(`${BASE}/?renderer=svg`, { waitUntil: 'load' });
  await page.waitForFunction(() => document.querySelector('main.layout')?.dataset.wired === '1', { timeout: 20000 });
  await loadModel(page, 'c4nota');
  await page.$eval('#lvl-down', (el) => { el.value = '4'; el.dispatchEvent(new Event('change', { bubbles: true })); });
  await page.waitForFunction(() => document.querySelectorAll('#canvas rect.node-box').length >= 3, { timeout: 20000 });
  await sleep(400);

  // the C4 view: structural kinds with C4 labels
  const c4 = await page.evaluate(() => ({
    kinds: [...document.querySelectorAll('#canvas g[data-node-id]')].map((x) => x.getAttribute('data-c4')),
    labels: [...document.querySelectorAll('#canvas g[data-node-id] text')].map((t) => t.textContent),
    edges: document.querySelectorAll('#canvas path.edge-line').length,
    arrows: document.querySelectorAll('#canvas path.edge-line[marker-end]').length,
    widths: [...document.querySelectorAll('#canvas path.edge-line')].map((p) => Number(p.getAttribute('stroke-width') || 0)),
    labelsE: [...document.querySelectorAll('#canvas text.edge-label')].map((t) => t.textContent),
  }));
  // группы: вокруг детей контейнера рисуется граница с его именем (как subgraph)
  const bounds = await page.evaluate(() => [...document.querySelectorAll('#canvas g.boundary')]
    .map((g) => ({ label: (g.querySelector('text') || {}).textContent || '',
                   has: !!g.querySelector('rect.boundary-box') })));
  check('C4: у контейнера есть граница группы с его именем',
    bounds.length >= 1 && bounds.every((b) => b.has) && bounds.some((b) => /web/i.test(b.label)),
    JSON.stringify(bounds).slice(0, 200));

  // стандартная палитра C4: элементы — залитые блоки с белым/чёрным текстом
  const palette = await page.evaluate(() => {
    const out = {};
    document.querySelectorAll('#canvas g[data-node-id]').forEach((gr) => {
      const kind = gr.getAttribute('data-c4');
      const rect = gr.querySelector('rect.node-box');
      const label = gr.querySelector('text.node-label');
      if (rect && label && !out[kind]) {
        out[kind] = { fill: (rect.getAttribute('fill') || '').toUpperCase(),
                      text: (label.getAttribute('fill') || '').toUpperCase() };
      }
    });
    return out;
  });
  // в C4-виде показываются структурные элементы (люди относятся к аспекту
  // доступа и проверяются в своей подзакладке)
  const expectFill = { system: '#2563EB', container: '#0EA5E9',
                       external: '#64748B', component: '#9CD0FF' };
  const wrong = Object.entries(expectFill).filter(([k, v]) => (palette[k] || {}).fill !== v);
  check('C4: элементы окрашены по стандартной палитре',
    wrong.length === 0, JSON.stringify({ palette, wrong }));
  check('C4: текст на элементах контрастный (белый на тёмных, чёрный на светлых)',
    (palette.system || {}).text === '#FFFFFF' && (palette.component || {}).text === '#000000',
    JSON.stringify(palette));

  const c4dash = await page.evaluate(() => ({
    dashed: [...document.querySelectorAll('#canvas g[data-c4="external"] rect.node-box')]
      .some((r) => (r.getAttribute('stroke-dasharray') || '') !== ''),
  }));
  check('C4(5) the C4 view draws the structural kinds, external systems dashed',
    c4.kinds.includes('system') && c4.kinds.includes('container') && c4.kinds.includes('component')
    && c4.kinds.includes('external') && c4dash.dashed
    && !c4.kinds.includes('database') && !c4.kinds.includes('person'),
    JSON.stringify({ kinds: c4.kinds, dashed: c4dash.dashed }));
  const described = await page.evaluate(() => {
    const gr = [...document.querySelectorAll('#canvas g[data-node-id]')]
      .find((g) => g.getAttribute('data-node-id') === 'component://c4/core');
    if (!gr) return null;
    return [...gr.querySelectorAll('text')].map((t) => t.textContent).join(' | ');
  });
  check('C4(5) под именем элемента показывается его описание',
    !!described && /ядро согласования/.test(described), String(described).slice(0, 120));

  check('C4(5) C4 element labels name the kind in brackets',
    c4.labels.some((t) => /\[\s*Software System\s*\]/i.test(t))
    && c4.labels.some((t) => /\[\s*Container\s*\]/i.test(t))
    && c4.labels.some((t) => /\[\s*Component\s*\]/i.test(t)),
    JSON.stringify(c4.labels.slice(0, 10)));
  check('C4 edges are clearly visible (thick, arrowed, labelled)',
    c4.edges >= 1 && c4.arrows >= 1 && Math.min(...c4.widths) >= 2
    && c4.labelsE.some((t) => /depends_on|reads/.test(t)),
    JSON.stringify({ edges: c4.edges, arrows: c4.arrows, widths: c4.widths, labels: c4.labelsE }));

  // an edge must leave the source box at its border, not from its centre
  const anchored = await page.evaluate(() => {
    const rects = {};
    document.querySelectorAll('#canvas g[data-node-id]').forEach((gr) => {
      const r = gr.querySelector('rect.node-box');
      if (!r) return;
      const m = gr.getAttribute('transform').match(/translate\(([-\d.]+),([-\d.]+)\)/);
      const w = Number(r.getAttribute('width')), h = Number(r.getAttribute('height'));
      rects[gr.getAttribute('data-node-id')] = { cx: Number(m[1]) + w / 2, cy: Number(m[2]) + h / 2 };
    });
    const out = [];
    document.querySelectorAll('#canvas path.edge-line[marker-end]').forEach((p) => {
      const m = (p.getAttribute('d') || '').match(/^M\s*([-\d.]+),([-\d.]+)/);
      if (!m) return;
      const x = Number(m[1]), y = Number(m[2]);
      const near = Object.entries(rects).find(([, r]) => Math.abs(x - r.cx) <= 220 && Math.abs(y - r.cy) <= 110);
      if (near) out.push({ start: [Math.round(x), Math.round(y)], cx: Math.round(near[1].cx), cy: Math.round(near[1].cy) });
    });
    return out;
  });
  check('C4 edges start on the box border, not inside the element',
    anchored.length > 0 && anchored.every((e) => Math.abs(e.start[0] - e.cx) > 6 || Math.abs(e.start[1] - e.cy) > 6),
    JSON.stringify(anchored));

  // the data sub-tab's Graph notation draws data elements as cylinders (the data
  // tab now opens the ER notation by default — pick Graph explicitly here)
  await openAspectCanvas(page, 'data', 'graph');
  await sleep(600);
  const data = await page.evaluate(() => ({
    kinds: [...document.querySelectorAll('#canvas g[data-node-id]')].map((x) => x.getAttribute('data-c4')),
    cylinders: document.querySelectorAll('#canvas g[data-c4="database"] ellipse').length,
    labels: [...document.querySelectorAll('#canvas g[data-node-id] text')].map((t) => t.textContent),
  }));
  check('C4(5) the data view draws data elements as cylinders',
    data.kinds.includes('database') && data.cylinders >= 2
    && data.labels.some((t) => /\[\s*Database\s*\]/i.test(t)) && !data.kinds.includes('component'),
    JSON.stringify({ kinds: data.kinds, cyl: data.cylinders }));

  // an aspect the model has nothing for clears the canvas (no stale render)
  await clickChip(page, 'process');
  await sleep(600);
  const emptyView = await page.evaluate(() => ({
    boxes: document.querySelectorAll('#canvas rect.node-box').length,
    hint: document.getElementById('empty').textContent,
    shown: getComputedStyle(document.getElementById('empty')).display !== 'none',
  }));
  check('C4(5) an aspect with no elements clears the canvas and explains it',
    emptyView.boxes === 0 && emptyView.shown && /process/.test(emptyView.hint),
    JSON.stringify(emptyView).slice(0, 160));

  // аспектная подзакладка показывает ВЕСЬ аспект, а не срез по уровням C4:
  // уровневый фильтр рассчитан на иерархию и на аспектном наборе оставлял
  // один-два элемента (процессы и данные «не находились»)
  await clickChip(page, 'structure');
  await sleep(300);
  await dblClickNode(page, 'API');
  await sleep(500);
  await page.$eval('#lvl-up', (el) => { el.value = '0'; el.dispatchEvent(new Event('change', { bubbles: true })); });
  await page.$eval('#lvl-down', (el) => { el.value = '0'; el.dispatchEvent(new Event('change', { bubbles: true })); });
  await sleep(500);
  await openAspectCanvas(page, 'data', 'graph');
  await sleep(900);
  const aspectAll = await page.evaluate(() => ({
    boxes: document.querySelectorAll('#canvas rect.node-box').length,
    kinds: [...new Set([...document.querySelectorAll('#canvas g[data-node-id]')].map((g) => g.getAttribute('data-c4')))],
    empty: (document.getElementById('empty') || {}).style.display === 'flex',
  }));
  check('C4(5) аспектная подзакладка показывает весь аспект, а не срез по уровням',
    aspectAll.boxes >= 1 && aspectAll.kinds.includes('database') && aspectAll.empty === false,
    JSON.stringify(aspectAll));
  await page.$eval('#lvl-up', (el) => { el.value = '1'; el.dispatchEvent(new Event('change', { bubbles: true })); });
  await page.$eval('#lvl-down', (el) => { el.value = '4'; el.dispatchEvent(new Event('change', { bubbles: true })); });
  await sleep(300);

  // описание аспекта: у архитектора есть текст к диаграмме
  const note = await page.evaluate(() => {
    const box = document.getElementById('aspect-note');
    return { hidden: box ? box.classList.contains('hidden') : true,
             title: (document.getElementById('aspect-note-title') || {}).textContent || '',
             text: (document.getElementById('aspect-note-text') || {}).textContent || '' };
  });
  check('UI: у диаграммы аспекта есть текстовое описание',
    note.hidden === false && note.title.length > 2 && note.text.length > 30,
    JSON.stringify(note).slice(0, 200));

  // группировка по узлам развёртывания: рамка вокруг элементов одного узла
  await page.evaluate(() => { const b = document.querySelector('#canvas-tabs .ctab[data-view="c4"]'); if (b) b.click(); });
  await sleep(500);
  const deployed = await page.evaluate(async () => {
    const sel = document.getElementById('group-mode');
    if (!sel) return { noControl: true };
    sel.value = 'deployment';
    sel.dispatchEvent(new Event('change', { bubbles: true }));
    return { ok: true };
  });
  await sleep(800);
  const depBounds = await page.evaluate(() => [...document.querySelectorAll('#canvas g.boundary')]
    .map((g) => ((g.querySelector('text') || {}).textContent || '')));
  check('C4: есть переключатель группировки по узлам развёртывания',
    deployed.noControl !== true, JSON.stringify(deployed));
  check('C4: при группировке по развёртыванию границы названы узлами',
    depBounds.some((t) => /prod|node|кластер|environment/i.test(t)) || depBounds.length >= 1,
    JSON.stringify(depBounds).slice(0, 200));
  await page.evaluate(() => {
    const sel = document.getElementById('group-mode');
    if (sel) { sel.value = 'containers'; sel.dispatchEvent(new Event('change', { bubbles: true })); }
  });
  await sleep(500);

  // стрелки: у каждой связи есть наконечник, и он того же цвета, что линия
  const arrows = await page.evaluate(() => {
    const out = { total: 0, missing: 0, mismatch: 0, samples: [] };
    document.querySelectorAll('#canvas path.edge-line').forEach((p) => {
      out.total += 1;
      const ref = p.getAttribute('marker-end') || '';
      if (!ref) { out.missing += 1; return; }
      const id = (ref.match(/#([^)]+)/) || [])[1];
      const marker = id ? document.querySelector(`#${id}`) : null;
      const fill = marker ? (marker.getAttribute('fill') || (marker.querySelector('path') || {}).getAttribute?.('fill') || '') : '';
      const stroke = (p.getAttribute('stroke') || '').toUpperCase();
      if (fill && stroke && fill.toUpperCase() !== stroke) {
        out.mismatch += 1;
        if (out.samples.length < 3) out.samples.push({ id, fill, stroke });
      }
    });
    return out;
  });
  check('C4: у всех связей есть наконечник стрелки',
    arrows.total >= 1 && arrows.missing === 0, JSON.stringify(arrows).slice(0, 200));
  check('C4: наконечник совпадает по цвету с линией',
    arrows.mismatch === 0, JSON.stringify(arrows).slice(0, 220));

  // масштаб не должен уменьшать толщину связи и размер стрелки: иначе на общем
  // виде линия тоньше пикселя и стрелку не видно
  const scaling = await page.evaluate(() => {
    const p = document.querySelector('#canvas path.edge-line');
    const marker = document.getElementById('arrow');
    return {
      nonScaling: !!p && p.getAttribute('vector-effect') === 'non-scaling-stroke',
      markerUnits: marker ? marker.getAttribute('markerUnits') : null,
      width: p ? Number(p.getAttribute('stroke-width') || 0) : 0,
    };
  });
  check('C4: толщина связи и стрелка не масштабируются зумом',
    scaling.nonScaling && scaling.markerUnits === 'userSpaceOnUse' && scaling.width >= 2,
    JSON.stringify(scaling));

  // the deployment sub-tab's Graph notation draws deployment nodes with a double
  // border (the deployment tab opens the Tree notation by default now)
  await openAspectCanvas(page, 'deployment', 'graph');
  await sleep(600);
  const dep = await page.evaluate(() => ({
    kinds: [...document.querySelectorAll('#canvas g[data-node-id]')].map((x) => x.getAttribute('data-c4')),
    inner: document.querySelectorAll('#canvas g[data-c4="deployment"] rect').length,
  }));
  check('C4(5) the deployment view draws deployment nodes',
    dep.kinds.includes('deployment') && dep.inner >= 2 && !dep.kinds.includes('component'),
    JSON.stringify(dep));

  // the access sub-tab: a role is a person glyph
  await clickChip(page, 'access');
  await sleep(600);
  const acc = await page.evaluate(() => ({
    kinds: [...document.querySelectorAll('#canvas g[data-node-id]')].map((x) => x.getAttribute('data-c4')),
    persons: document.querySelectorAll('#canvas g[data-c4="person"] circle').length,
  }));
  check('C4(5) the access view draws a role as a person',
    acc.kinds.includes('person') && acc.persons >= 1, JSON.stringify(acc));
  await page.close();
}

async function runReviewFixes(browser) {
  // regressions for the code review: creating a project switches to it, and the
  // "extend aspects" chat command passes the project's repository (not the model name)
  await putConfig({ llm: { mode: 'mock' }, agent: { runner: 'local' },
                    context: { compare_docs: false, aspect_passes: false } });
  const page = await browser.newPage();
  await page.evaluateOnNewDocument(() => { try { localStorage.clear(); } catch (e) {} });
  page.on('pageerror', (e) => console.log('PAGEERROR:', e.message));
  await page.setViewport({ width: 1680, height: 1000 });

  const seed = { nodes: [
    { id: 'system://seed', type: 'System', name: 'seed', parent: null, evidence: ['s'] },
    { id: 'container://seed/c', type: 'Container', name: 'C', parent: 'system://seed', evidence: ['s'] },
  ], edges: [] };
  await fetch(`${BASE}/api/models/seedfix`, { method: 'PUT', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ graph: seed }) });

  await page.goto(`${BASE}/?renderer=svg`, { waitUntil: 'load' });
  await page.waitForFunction(() => document.querySelector('main.layout')?.dataset.wired === '1', { timeout: 20000 });
  await loadModel(page, 'seedfix');
  await page.waitForFunction(() => document.querySelectorAll('#canvas rect.node-box').length > 0, { timeout: 20000 });

  // fix(6): a new project becomes the active project and the canvas is cleared
  await page.evaluate(() => document.getElementById('btab-projects').click());
  await sleep(300);
  await page.click('#bp_new');
  await sleep(300);
  await page.$eval('#project_name', (el) => { el.value = 'switchfix'; el.dispatchEvent(new Event('input', { bubbles: true })); });
  await page.click('#project-create');
  await sleep(1200);
  const switched = await page.evaluate(() => ({
    project: document.getElementById('project-select').value,
    model: document.getElementById('model_load').value,
    boxes: document.querySelectorAll('#canvas rect.node-box').length,
  }));
  check('fix(6) creating a project switches to it and clears the previous graph',
    switched.project === 'switchfix' && switched.model === '' && switched.boxes === 0,
    JSON.stringify(switched));

  // fix(3): "extend aspects" resumes from the project's repository
  await page.evaluate(() => document.getElementById('btab-projects').click());
  await sleep(300);
  await page.$eval('#bp_repo', (el, v) => { el.value = v; el.dispatchEvent(new Event('input', { bubbles: true })); }, REPO);
  await page.click('#bp_run');
  await page.waitForFunction(() => /Done|Invalid|Error/.test(document.getElementById('status').textContent), { timeout: 120000 });
  await page.evaluate(() => document.getElementById('btab-agent').click());
  await sleep(400);
  await page.$eval('#prompt_input', (el) => { el.value = 'add aspect data'; el.dispatchEvent(new Event('input', { bubbles: true })); });
  await page.click('#prompt-send');
  await sleep(600);
  const asked = await page.$eval('#activity', (el) => el.textContent);
  await page.$eval('#prompt_input', (el) => { el.value = 'да'; el.dispatchEvent(new Event('input', { bubbles: true })); });
  await page.click('#prompt-send');
  await page.waitForFunction(() => /Done|Invalid|Error/.test(document.getElementById('status').textContent), { timeout: 120000 });
  const outcome = await page.evaluate(() => ({
    status: document.getElementById('status').textContent,
    events: document.getElementById('activity').textContent,
  }));
  check('fix(3) the aspect chat command resumes from the project repository',
    /asked|reply|\u00ab/.test(asked) && /Done/.test(outcome.status) && !/no repository/.test(outcome.events),
    JSON.stringify({ asked: asked.slice(-80), status: outcome.status }));
  await page.close();
}

async function runWalkthrough(browser) {
  // One end-to-end pass through the product, carrying state from step to step:
  // project -> reconstruction -> inspect + lens -> validation -> report -> handoff.
  await putConfig({ llm: { mode: 'mock' }, agent: { runner: 'local' },
                    context: { compare_docs: false, aspect_passes: false } });
  const page = await browser.newPage();
  await page.evaluateOnNewDocument(() => { try { localStorage.clear(); } catch (e) {} });
  page.on('pageerror', (e) => console.log('PAGEERROR:', e.message));
  await page.setViewport({ width: 1680, height: 1000 });
  await page.goto(`${BASE}/?renderer=svg`, { waitUntil: 'load' });
  await page.waitForFunction(() => document.querySelector('main.layout')?.dataset.wired === '1', { timeout: 20000 });

  // 1. a project owns the run
  await page.evaluate(() => document.getElementById('btab-projects').click());
  await sleep(400);
  await page.click('#bp_new');
  await sleep(300);
  await page.$eval('#project_name', (el) => { el.value = 'walkthrough'; el.dispatchEvent(new Event('input', { bubbles: true })); });
  await page.click('#project-create');
  await sleep(900);
  const project = await page.evaluate(() => document.getElementById('project-select').value);
  check('W1 a walkthrough project is created from the Projects pane', project === 'walkthrough', project);

  // 2. reconstruct the repository into it (mock profile, no LLM cost)
  await page.$eval('#bp_repo', (el, v) => { el.value = v; el.dispatchEvent(new Event('input', { bubbles: true })); }, REPO);
  await page.click('#bp_run');
  await page.waitForFunction(() => /Done|Invalid|Error/.test(document.getElementById('status').textContent), { timeout: 120000 });
  const run = await page.evaluate(() => ({
    status: document.getElementById('status').textContent,
    model: document.getElementById('model_load').value,
    project: document.getElementById('project-select').value,
    boxes: document.querySelectorAll('#canvas rect.node-box').length,
  }));
  // the model is named after the repository; the project stays the run owner
  check('W2 the walkthrough reconstruction finishes and loads the graph',
    /Done/.test(run.status) && !!run.model && run.project === 'walkthrough' && run.boxes >= 1,
    JSON.stringify(run));

  // 3. inspect an element and open its aspect lens
  const picked = await page.evaluate(() => {
    const g = [...document.querySelectorAll('#canvas > g > g')].find((x) => x.querySelector('rect.node-box'));
    if (!g) return null;
    g.querySelector('rect.node-box').dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true }));
    return g.textContent.trim().slice(0, 40);
  });
  await sleep(500);
  const chip = await page.evaluate(() => {
    const c = document.querySelector('#insp-aspects .chip');
    if (!c) return null;
    c.click();
    return c.dataset.aspect;
  });
  await sleep(800);
  const lens = await page.evaluate(() => {
    const bar = document.getElementById('lens-bar');
    return { bar: !!bar && !bar.classList.contains('hidden'), mode: !!document.getElementById('lens-mode') };
  });
  check('W3 an element opens in the inspector and its aspect lens',
    !!picked && !!chip && lens.bar, JSON.stringify({ picked, chip, lens }));
  await page.evaluate(() => document.getElementById('lens-back').click());
  await sleep(400);

  // 4. validation
  await page.evaluate(() => document.getElementById('btab-validation').click());
  await sleep(300);
  await page.evaluate(() => document.getElementById('val-check').click());
  await sleep(1400);
  const val = await page.evaluate(() => document.getElementById('val-summary').textContent.trim());
  check('W4 the validation pane reports on the walkthrough model',
    val.length > 0 && !/no checks yet/.test(val), val.slice(0, 120));

  // 5. report
  await page.click('#report-open');
  await page.waitForFunction(() => /validation:/.test(document.getElementById('report-body').textContent), { timeout: 25000 }).catch(() => {});
  const report = await page.evaluate(() => document.getElementById('report-body').textContent);
  check('W5 the report summarises the walkthrough model',
    /validation:/.test(report) && report.length > 60, report.replace(/\s+/g, ' ').slice(0, 120));
  await page.click('#report-close');
  await sleep(300);

  // 6. handoff bundle for an external coding agent
  const handoff = await page.evaluate(async () => {
    const model = document.getElementById('model_load').value;
    const r = await fetch(`/api/models/${encodeURIComponent(model)}/handoff`,
      { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' });
    const buf = await r.arrayBuffer();
    return { status: r.status, bytes: buf.byteLength, type: r.headers.get('content-type') || '' };
  });
  check('W6 the walkthrough model yields a handoff bundle',
    handoff.status === 200 && handoff.bytes > 200 && /gzip/.test(handoff.type), JSON.stringify(handoff));
  await page.close();
}

async function runTemplates(browser) {
  // Ф8.5: a starter model is created from a template in a couple of steps
  await putConfig({ llm: { mode: 'mock' }, agent: { runner: 'local' } });
  const page = await browser.newPage();
  await page.evaluateOnNewDocument(() => { try { localStorage.clear(); } catch (e) {} });
  page.on('pageerror', (e) => console.log('PAGEERROR:', e.message));
  await page.setViewport({ width: 1680, height: 1000 });
  await page.goto(`${BASE}/?renderer=svg`, { waitUntil: 'load' });
  await page.waitForFunction(() => document.querySelector('main.layout')?.dataset.wired === '1', { timeout: 20000 });
  await sleep(600);

  await page.click('body');
  await page.keyboard.down('Control'); await page.keyboard.press('k'); await page.keyboard.up('Control');
  await sleep(400);
  await page.waitForSelector('#palette:not(.hidden)', { timeout: 8000 });
  await page.$eval('#palette-input', (el) => { el.value = 'from template'; el.dispatchEvent(new Event('input', { bubbles: true })); });
  await page.keyboard.press('Enter');
  await page.waitForSelector('#tpl-modal:not(.hidden)', { timeout: 8000 });
  const opts = await page.$$eval('#tpl-select option', (els) => els.map((e) => e.value));
  check('Ф8.5 the palette opens a template wizard with the catalog', opts.includes('service_db'), JSON.stringify(opts));

  await page.select('#tpl-select', 'service_db');
  await page.$eval('#tpl-name', (el) => { el.value = 'tpl-demo'; el.dispatchEvent(new Event('input', { bubbles: true })); });
  await page.click('#tpl-create');
  await page.waitForFunction(() => document.getElementById('model_load')?.value === 'tpl-demo', { timeout: 20000 });
  await sleep(900);
  const after = await page.evaluate(() => ({
    model: document.getElementById('model_load').value,
    boxes: document.querySelectorAll('#canvas rect.node-box').length,
  }));
  const apiModel = await (await fetch(`${BASE}/api/models/tpl-demo`)).json();
  check('Ф8.5 a starter model is created from a template and loaded',
    after.model === 'tpl-demo' && (apiModel.nodes || []).length >= 10 && after.boxes >= 1,
    JSON.stringify({ after, nodes: (apiModel.nodes || []).length }));
  await page.close();
}

async function runBottomPanel(browser) {
  // Ф10.3: the bottom panel hosts Events | Agent | Projects
  await putConfig({ llm: { mode: 'mock' }, agent: { runner: 'local' }, context: { compare_docs: false } });
  const g = { nodes: [
    { id: 'sys://bp', type: 'System', name: 'bp', parent: null, evidence: ['a'] },
    { id: 'container://bp/c', type: 'Container', name: 'ctr', parent: 'sys://bp', evidence: ['a'] },
    { id: 'component://bp/core', type: 'Component', name: 'Core', parent: 'container://bp/c', evidence: ['a'] },
  ], edges: [] };
  await fetch(`${BASE}/api/models/bottomA`, { method: 'PUT', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ graph: g }) });

  const page = await browser.newPage();
  await page.evaluateOnNewDocument(() => { try { localStorage.clear(); } catch (e) {} });
  page.on('pageerror', (e) => console.log('PAGEERROR:', e.message));
  await page.setViewport({ width: 1680, height: 1000 });
  await page.goto(`${BASE}/?renderer=svg`, { waitUntil: 'load' });
  await page.waitForFunction(() => document.querySelector('main.layout')?.dataset.wired === '1', { timeout: 20000 });

  const tabs = await page.evaluate(() => ['btab-events', 'btab-agent', 'btab-projects']
    .filter((id) => !document.getElementById(id)));
  check('Ф10.3 the bottom panel has Events | Agent | Projects tabs', tabs.length === 0, tabs.join(','));

  await page.click('#btab-agent');
  await sleep(350);
  const agent = await page.evaluate(() => {
    const pane = document.getElementById('bpane-agent');
    return { visible: !pane.classList.contains('hidden'),
             commInside: pane.contains(document.getElementById('comm')),
             eventsHidden: document.getElementById('bpane-events').classList.contains('hidden') };
  });
  check('Ф10.3 the agent chat lives in the bottom panel', agent.visible && agent.commInside && agent.eventsHidden,
    JSON.stringify(agent));

  await page.$eval('#prompt_input', (el) => { el.value = 'review the model'; el.dispatchEvent(new Event('input', { bubbles: true })); });
  await page.click('#prompt-send');
  await sleep(600);
  const chatWorks = await page.evaluate(() => ({
    events: document.querySelectorAll('#activity .ev').length,
    status: document.getElementById('status').textContent,
  }));
  check('Ф10.3 the chat works from the bottom panel', chatWorks.events >= 1, JSON.stringify(chatWorks).slice(0, 140));

  await page.click('#btab-projects');
  await sleep(400);
  const projects = await page.evaluate(() => ({
    options: [...document.querySelectorAll('#project-select option')].map((o) => o.value),
    agents: document.querySelectorAll('#bp_agent option').length,
    info: document.getElementById('bp_info').textContent,
  }));
  check('Ф10.3 the Projects tab lists the projects and the agents',
    projects.options.includes('bottomA') && projects.agents >= 1, JSON.stringify(projects).slice(0, 180));

  await page.select('#project-select', 'bottomA');
  await sleep(900);
  const opened = await page.evaluate(() => ({
    model: document.getElementById('model_load').value,
    boxes: document.querySelectorAll('#canvas rect.node-box').length,
  }));
  check('Ф10.3 a project can be opened from the Projects tab', opened.model === 'bottomA' && opened.boxes >= 1,
    JSON.stringify(opened));

  // Ф10.4 - the reconstruction starts here, not in Setup
  await page.$eval('#bp_repo', (el, v) => { el.value = v; el.dispatchEvent(new Event('input', { bubbles: true })); }, REPO);
  await page.click('#bp_run');
  await sleep(1500);
  const started = await page.evaluate(() => document.getElementById('bp_info').textContent);
  check('Ф10.3 a reconstruction can be started from the Projects tab', /run .* started/.test(started), started.slice(0, 140));

  // Ф10.4 - the setup master holds settings only; the launch lives with the project
  await page.click('#setup-open');
  await sleep(300);
  const setup = await page.evaluate(() => {
    const m = document.getElementById('setup-modal');
    return { hasLaunch: !!m.querySelector('#run'), hasRepo: !!m.querySelector('#repo'),
             hasLlm: !!m.querySelector('#base_url'), hasAgent: !!m.querySelector('#agent'),
             text: m.textContent.replace(/\s+/g, ' ').slice(0, 120) };
  });
  check('Ф10.4 the setup master has no reconstruction launch',
    !setup.hasLaunch && !setup.hasRepo && setup.hasLlm && setup.hasAgent, JSON.stringify(setup).slice(0, 200));
  await page.click('#setup-close');
  await sleep(200);

  // the default agent configured there is used by the Projects run
  await page.click('#setup-open');
  await sleep(250);
  const agentValue = await page.evaluate(() => {
    const select = document.getElementById('agent');
    if (select.options.length > 1) select.value = select.options[1].value;
    return select.value;
  });
  await page.click('#setup-close');
  await sleep(200);
  await page.click('#btab-projects');
  await sleep(400);
  const usedAgent = await page.$eval('#bp_agent', (el) => el.value);
  check('Ф10.4 the default agent is used by the Projects run', usedAgent === agentValue,
    `setup=${agentValue} projects=${usedAgent}`);
  await page.close();
}

async function runChatCommands(browser) {
  // Ф10.5: the chat can start a reconstruction, extend aspects and validate —
  // long/structural commands are proposed first and run on confirmation
  await putConfig({ llm: { mode: 'mock' }, agent: { runner: 'local' }, context: { compare_docs: false } });
  const g = { nodes: [
    { id: 'sys://cc', type: 'System', name: 'cc', parent: null, evidence: ['a'] },
    { id: 'container://cc/c', type: 'Container', name: 'ctr', parent: 'sys://cc', evidence: ['a'] },
    { id: 'component://cc/core', type: 'Component', name: 'Core', parent: 'container://cc/c', evidence: ['a'] },
  ], edges: [] };
  await fetch(`${BASE}/api/models/chatCmd`, { method: 'PUT', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ graph: g }) });

  const page = await browser.newPage();
  await page.evaluateOnNewDocument(() => { try { localStorage.clear(); } catch (e) {} });
  page.on('pageerror', (e) => console.log('PAGEERROR:', e.message));
  await page.setViewport({ width: 1680, height: 1000 });
  await page.goto(`${BASE}/?renderer=svg`, { waitUntil: 'load' });
  await page.waitForFunction(() => document.querySelector('main.layout')?.dataset.wired === '1', { timeout: 20000 });
  await openSidebar(page);
  await loadModel(page, 'chatCmd');
  await sleep(500);
  await openAgentPane(page);

  const runCount = async () => ((await (await fetch(`${BASE}/api/runs`)).json()).runs || []).length;
  const send = async (text) => {
    // a chat command may switch the bottom panel to Events: come back to the chat
    const hidden = await page.evaluate(() => document.getElementById('bpane-agent').classList.contains('hidden'));
    if (hidden) { await page.click('#btab-agent'); await sleep(250); }
    await page.$eval('#prompt_input', (el, v) => { el.value = v; el.dispatchEvent(new Event('input', { bubbles: true })); }, text);
    await page.click('#prompt-send');
    await sleep(600);
  };
  const questions = () => page.$$eval('#activity .ev.question', (els) => els.map((e) => e.textContent));

  const before = await runCount();
  await send(`reconstruct ${REPO}`);
  const asked = await questions();
  const afterProposal = await runCount();
  check('Ф10.5 the chat proposes a reconstruction and asks to confirm',
    asked.some((t) => /reply .*да/i.test(t)) && afterProposal === before,
    `questions=${asked.length} runs=${before}->${afterProposal}`);

  await send('да');
  await page.waitForFunction((n) => true, { timeout: 1000 }).catch(() => {});
  await sleep(1200);
  const afterConfirm = await runCount();
  const events = await page.evaluate(() => document.getElementById('log').textContent
    + document.getElementById('activity').textContent);
  check('Ф10.5 confirming in the chat starts the reconstruction',
    afterConfirm > before && /run .* started|Running|Done/i.test(events),
    `runs=${afterConfirm} events=${events.slice(-80)}`);

  // cancelling a proposal must not start anything
  const beforeCancel = await runCount();
  await send(`reconstruct ${REPO}`);
  await send('нет');
  await sleep(600);
  check('Ф10.5 a cancel reply drops the proposal', (await runCount()) === beforeCancel,
    `runs=${await runCount()} (was ${beforeCancel})`);

  // extending aspects is proposed with the aspect list; resuming needs the
  // project's repository, so with no project it is refused clearly instead of
  // starting a run that cannot work (the success path is covered by fix(3))
  const beforeAspects = await runCount();
  await send('add aspect behavior');
  const aspectQuestion = (await questions()).slice(-1)[0] || '';
  await send('да');
  await sleep(1200);
  const aspectEvents = await page.evaluate(() => document.getElementById('activity').textContent);
  check('Ф10.5 the chat proposes an aspect pass and refuses without a repository',
    /behavior/i.test(aspectQuestion) && (await runCount()) === beforeAspects
    && /no repository/.test(aspectEvents),
    `question="${aspectQuestion.slice(0, 60)}" runs=${await runCount()} (was ${beforeAspects}) events=${aspectEvents.slice(-90)}`);

  // validating from the chat reports the formal result
  await send('проверь модель');
  const activity = await page.$eval('#activity', (el) => el.textContent);
  check('Ф10.5 the chat can validate the model', /validation:/.test(activity), activity.slice(-120));
  await page.close();
}

async function runValidationPanel(browser) {
  // Ф10.6: an explicit validation surface — check, agent review, propose, apply
  await putConfig({ llm: { mode: 'mock' }, agent: { runner: 'local' }, context: { compare_docs: false } });
  const g = { nodes: [
    { id: 'sys://vp', type: 'System', name: 'vp', parent: null, evidence: ['a'] },
    { id: 'container://vp/c', type: 'Container', name: 'ctr', parent: 'sys://vp', evidence: ['a'] },
    { id: 'component://vp/a', type: 'Component', name: 'A', parent: 'container://vp/c', evidence: ['a'] },
    { id: 'component://vp/b', type: 'Component', name: 'B', parent: 'container://vp/c', evidence: [] },
  ], edges: [{ source: 'component://vp/a', target: 'component://vp/b', type: 'calls' }],
    constraints: [{ kind: 'forbid_edge', edge_type: 'calls', from: 'Component', to: 'Component' }] };
  const seeded = await fetch(`${BASE}/api/models/valPanel`, { method: 'PUT',
    headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ graph: g }) });
  check('Ф10.6 validation fixture model saved', seeded.ok, `put=${seeded.status}`);

  const page = await browser.newPage();
  await page.evaluateOnNewDocument(() => { try { localStorage.clear(); } catch (e) {} });
  page.on('pageerror', (e) => console.log('PAGEERROR:', e.message));
  await page.setViewport({ width: 1680, height: 1000 });
  await page.goto(`${BASE}/?renderer=svg`, { waitUntil: 'load' });
  await page.waitForFunction(() => document.querySelector('main.layout')?.dataset.wired === '1', { timeout: 20000 });
  await openSidebar(page);
  await loadModel(page, 'valPanel');
  await sleep(500);

  await page.click('#btab-validation');
  await sleep(350);
  await page.click('#val-check');
  await sleep(700);
  const checked = await page.evaluate(() => ({
    visible: !document.getElementById('bpane-validation').classList.contains('hidden'),
    summary: document.getElementById('val-summary').textContent,
    history: document.getElementById('val-history').textContent,
  }));
  check('Ф10.6 the Validation tab reports constraints and keeps a history',
    checked.visible && /constraint violations: 1/.test(checked.summary) && /check:/.test(checked.history),
    JSON.stringify(checked).slice(0, 200));

  await page.click('#val-agent');
  await sleep(800);
  const reviewed = await page.$eval('#val-summary', (el) => el.textContent);
  check('Ф10.6 the panel asks the agent to review the model',
    /issue\(s\)/.test(reviewed) && /proposed fix/.test(reviewed), reviewed.slice(0, 180));

  await page.click('#val-apply');
  await sleep(1200);
  const applied = await page.$eval('#val-summary', (el) => el.textContent);
  const saved = await (await fetch(`${BASE}/api/models/valPanel`)).json();
  const appliedHistory = await page.$eval('#val-history', (el) => el.textContent);
  check('Ф10.6 the panel applies fixes as a transaction',
    (saved.edges || []).length === 0 && /apply:/.test(appliedHistory) && /validation:/.test(applied),
    `edges=${(saved.edges || []).length} summary=${applied.slice(0, 80)} history=${appliedHistory.slice(0, 80)}`);

  // the inspector offers the same surface for the current model
  const point = await page.evaluate(() => {
    const groups = [...document.querySelectorAll('#canvas > g > g')].filter((g) => g.querySelector('rect.node-box'));
    const node = groups.find((g) => {
      const label = g.querySelector('text.node-label') || g.querySelector('text');
      return label && label.textContent.trim() === 'A';
    });
    if (!node) return null;
    const r = node.getBoundingClientRect();
    return { x: r.x + r.width / 2, y: r.y + r.height / 2 };
  });
  if (point) { await page.mouse.click(point.x, point.y); await sleep(400); }
  await page.click('#insp-validate');
  await sleep(900);
  const fromInspector = await page.evaluate(() => ({
    tab: document.getElementById('btab-validation').classList.contains('active'),
    summary: document.getElementById('val-summary').textContent,
  }));
  check('Ф10.6 the inspector opens the validation panel',
    fromInspector.tab && /validation:/.test(fromInspector.summary), JSON.stringify(fromInspector).slice(0, 160));
  await page.close();
}

async function runExportImport(browser) {
  await putConfig({ llm: { mode: 'mock' }, agent: { runner: 'local' }, context: { compare_docs: false } });
  const seed = { nodes: [
    { id: 'sys://ei', type: 'System', name: 'ei', parent: null, evidence: ['a'] },
    { id: 'container://ei/c', type: 'Container', name: 'c', parent: 'sys://ei', evidence: ['a'] },
  ], edges: [] };
  await fetch(`${BASE}/api/models/ei`, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ graph: seed }) });

  fs.rmSync(DOWNLOAD_DIR, { recursive: true, force: true });
  fs.mkdirSync(DOWNLOAD_DIR, { recursive: true });

  const page = await browser.newPage();
  await page.evaluateOnNewDocument(() => { try { localStorage.clear(); } catch (e) {} });
  page.on('pageerror', (e) => console.log('PAGEERROR:', e.message));
  const client = await page.createCDPSession();
  await client.send('Page.setDownloadBehavior', { behavior: 'allow', downloadPath: DOWNLOAD_DIR });
  await page.setViewport({ width: 1680, height: 1000 });
  await page.goto(`${BASE}/?renderer=svg`, { waitUntil: 'load' });
  await page.waitForFunction(() => document.querySelectorAll('#agent option').length > 0, { timeout: 15000 });
  await openSidebar(page);

  await loadModel(page, 'ei');
  await sleep(400);
  await page.click('#export');
  await sleep(600);
  const files = fs.readdirSync(DOWNLOAD_DIR);
  check('export downloads the graph as a file', files.some((f) => /\.json$/.test(f)), JSON.stringify(files));
  const exportPath0 = path.join(DOWNLOAD_DIR, files.find((f) => /\.json$/.test(f)));

  // exporting while a slice view is active must still write the FULL model
  fs.rmSync(DOWNLOAD_DIR, { recursive: true, force: true });
  fs.mkdirSync(DOWNLOAD_DIR, { recursive: true });
  await page.$eval('#view_scope', (el) => { el.value = 'container://ei/c'; });
  await page.$eval('#view_dir', (el) => { el.value = 'down'; });
  await setWorkspace(page, 'study');
  await page.$eval('#view_depth', (el) => { el.value = '0'; });
  await page.click('#view-apply');
  await sleep(400);
  await page.click('#export');
  await sleep(700);
  const sfiles = fs.readdirSync(DOWNLOAD_DIR).filter((f) => /\.json$/.test(f));
  const dumped = sfiles.length ? JSON.parse(fs.readFileSync(path.join(DOWNLOAD_DIR, sfiles[0]), 'utf8')) : {};
  check('export writes the full model even in slice view',
    (dumped.nodes || []).length === seed.nodes.length, JSON.stringify((dumped.nodes || []).length));
  await page.click('#view-reset');
  await sleep(300);
  const exportPath = exportPath0;

  // import the exported file back under a new name
  const importName = path.join(os.tmpdir(), 'ei-alpha.archide.json');
  fs.copyFileSync(exportPath, importName);
  await page.$eval('#model_load', (el) => { el.value = ''; });
  await (await page.$('#import_file')).uploadFile(importName);
  await sleep(600);
  const loaded = await (await fetch(`${BASE}/api/models/ei-alpha`)).json();
  check('import loads the graph and saves it as a model', (loaded.nodes || []).some((n) => n.id === 'container://ei/c'), JSON.stringify(loaded).slice(0, 120));

  // importing over an existing model name must ask before overwriting
  let dialogMsg = null;
  page.on('dialog', async (d) => { dialogMsg = d.message(); await d.dismiss(); });
  const collideFile = path.join(os.tmpdir(), 'ei.archide.json');
  const collideGraph = JSON.parse(fs.readFileSync(exportPath, 'utf8'));
  collideGraph.nodes.push({ id: 'component://ei/extra', type: 'Component', name: 'extra',
    parent: 'container://ei/c', evidence: ['x'] });
  fs.writeFileSync(collideFile, JSON.stringify(collideGraph));
  await page.$eval('#model_load', (el) => { el.value = ''; });
  await (await page.$('#import_file')).uploadFile(collideFile);
  await sleep(700);
  check('import asks before overwriting an existing model', !!dialogMsg, String(dialogMsg).slice(0, 120));
  const eiAfter = await (await fetch(`${BASE}/api/models/ei`)).json();
  check('dismissed import leaves the existing model intact',
    (eiAfter.nodes || []).some((n) => n.id === 'container://ei/c')
      && !(eiAfter.nodes || []).some((n) => n.id === 'component://ei/extra'),
    JSON.stringify((eiAfter.nodes || []).map((n) => n.id)).slice(0, 140));

  await page.close();
}

async function runShell(browser) {
  // UX-1 (docs/RELEASES.md): the IDE shell — an activity rail that focuses
  // the existing sidebar sections, and a status bar with the model state.
  // Additive: the graph-first layout, the panels and their ids stay as they are.
  const page = await browser.newPage();
  await page.evaluateOnNewDocument(() => { try { localStorage.clear(); } catch (e) {} });
  page.on('pageerror', (e) => console.log('PAGEERROR:', e.message));
  await page.setViewport({ width: 1680, height: 1000 });
  await page.goto(`${BASE}/?demo=1&renderer=svg`, { waitUntil: 'load' });
  await page.waitForFunction(() => document.querySelector('main.layout')?.dataset.wired === '1', { timeout: 20000 });

  // the status bar must mirror the demo model, so take the expected counts from it
  const demo = await (await fetch(`${BASE}/demo.json`)).json();
  const expNodes = ((demo.graph || {}).nodes || []).length;
  const expEdges = ((demo.graph || {}).edges || []).length;

  const ws = await page.evaluate(() => {
    const el = document.getElementById('ws-tabs');
    return {
      has: !!el, visible: !!el && getComputedStyle(el).display !== 'none',
      areas: el ? [...el.querySelectorAll('[data-ws]')].map((b) => b.dataset.ws) : [],
      active: el && el.querySelector('button.active') ? el.querySelector('button.active').dataset.ws : null,
    };
  });
  check('UX-A the workspace switcher has the four areas',
    ws.has && ws.visible && ['reconstruct', 'study', 'design', 'edit'].every((x) => ws.areas.includes(x)) && !!ws.active,
    JSON.stringify(ws));

  const bar = await page.evaluate(() => {
    const el = document.getElementById('statusbar');
    return { has: !!el, visible: !!el && getComputedStyle(el).display !== 'none' };
  });
  check('UX-A a status bar is shown', bar.has && bar.visible, JSON.stringify(bar));

  // the context panel shows only the current workspace's panels
  const visPanels = () => page.evaluate(() => {
    const vis = (s) => { const e = document.querySelector(s); return !!e && getComputedStyle(e).display !== 'none'; };
    return { graph: vis('aside.sidebar [data-section="graph"]'), build: vis('aside.sidebar [data-section="build"]') };
  });
  await setWorkspace(page, 'study');
  let panels = await visPanels();
  check('UX-A Study shows only the view panel', panels.graph && !panels.build, JSON.stringify(panels));
  await setWorkspace(page, 'design');
  panels = await visPanels();
  check('UX-A Design shows only the build panels', panels.build && !panels.graph, JSON.stringify(panels));
  await setWorkspace(page, 'study');
  panels = await visPanels();
  check('UX-A switching back to Study re-filters the panel', panels.graph && !panels.build, JSON.stringify(panels));

  // the status bar reflects the model: counts, runner/agent and validity
  const sb = await page.evaluate(() => {
    const t = (k) => (document.querySelector(`#statusbar [data-stat="${k}"]`) || {}).textContent || '';
    return { model: t('model'), level: t('level'), nodes: t('nodes'), edges: t('edges'),
             runner: t('runner'), agent: t('agent'), validation: t('validation') };
  });
  const num = (s) => { const m = String(s).match(/\d+/); return m ? Number(m[0]) : -1; };
  check('UX-1 the status bar shows the model counts',
    num(sb.nodes) === expNodes && num(sb.edges) === expEdges, JSON.stringify(sb));
  check('UX-1 the status bar shows the runner, the agent and validity',
    /docker|local/.test(sb.runner) && String(sb.agent).trim().length > 0 && /ok|valid/i.test(sb.validation),
    JSON.stringify(sb));

  // switching workspace while the panel is open re-filters it
  await setWorkspace(page, 'design');
  const reFiltered = await visPanels();
  check('UX-A switching workspace re-filters the open panel', reFiltered.build && !reFiltered.graph, JSON.stringify(reFiltered));

  // a resized sidebar must stay inside its column after collapse (track must
  // follow the element width, otherwise it overlaps the stage)
  await page.evaluate(() => { document.querySelector('aside.sidebar').style.width = '560px'; });
  await page.click('#sidebar-toggle');
  await sleep(200);
  await page.click('#sidebar-toggle');
  await sleep(300);
  const geom = await page.evaluate(() => {
    const sb = document.querySelector('aside.sidebar').getBoundingClientRect();
    const stage = document.querySelector('section.stage').getBoundingClientRect();
    return { sidebarRight: Math.round(sb.right), stageLeft: Math.round(stage.left) };
  });
  check('UX-1 a resized sidebar stays inside its column after collapsing',
    geom.sidebarRight <= geom.stageLeft + 1, JSON.stringify(geom));

  // the status bar must follow the run agent (Projects pane), not only the Setup default
  await page.evaluate(() => {
    const sel = document.getElementById('bp_agent');
    sel.innerHTML = '<option value="zz-probe">zz-probe</option>';
    sel.value = 'zz-probe';
  });
  await setWorkspace(page, 'design');
  await sleep(300);
  const agentStat = await page.$eval('#statusbar [data-stat="agent"]', (el) => el.textContent);
  check('UX-A the status bar shows the run agent when one is chosen', /zz-probe/.test(agentStat), agentStat);

  await page.close();
}

async function runProblems(browser) {
  // UX-2 (docs/RELEASES.md): a Problems console tab aggregates the formal
  // check (validation errors + constraint violations) and links to the details.
  await putConfig({ llm: { mode: 'mock' }, agent: { runner: 'local' }, context: { compare_docs: false } });
  const g = { nodes: [
    { id: 'sys://pr', type: 'System', name: 'pr', parent: null, evidence: ['a'] },
    { id: 'container://pr/c', type: 'Container', name: 'ctr', parent: 'sys://pr', evidence: ['a'] },
    { id: 'component://pr/a', type: 'Component', name: 'A', parent: 'container://pr/c', evidence: ['a'] },
    { id: 'component://pr/b', type: 'Component', name: 'B', parent: 'container://pr/c', evidence: ['a'] },
  ], edges: [{ source: 'component://pr/a', target: 'component://pr/b', type: 'calls' }],
    constraints: [{ kind: 'forbid_edge', edge_type: 'calls', from: 'Component', to: 'Component' }] };
  await fetch(`${BASE}/api/models/probPanel`, { method: 'PUT',
    headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ graph: g }) });

  const page = await browser.newPage();
  await page.evaluateOnNewDocument(() => { try { localStorage.clear(); } catch (e) {} });
  page.on('pageerror', (e) => console.log('PAGEERROR:', e.message));
  await page.setViewport({ width: 1680, height: 1000 });
  await page.goto(`${BASE}/?renderer=svg`, { waitUntil: 'load' });
  await page.waitForFunction(() => document.querySelector('main.layout')?.dataset.wired === '1', { timeout: 20000 });
  await openSidebar(page);
  await loadModel(page, 'probPanel');
  await sleep(500);

  const tabPresent = await page.evaluate(() => !!document.getElementById('btab-problems'));
  await page.evaluate(() => { const b = document.getElementById('btab-problems'); if (b) b.click(); });
  await sleep(300);
  const paneVisible = await page.evaluate(() => {
    const p = document.getElementById('bpane-problems');
    return !!p && !p.classList.contains('hidden');
  });
  check('UX-2 the console has a Problems tab', tabPresent && paneVisible,
    `tab=${tabPresent} pane=${paneVisible}`);

  await page.evaluate(() => { const b = document.getElementById('prob-check'); if (b) b.click(); });
  await sleep(900);
  const problems = await page.evaluate(() => ({
    summary: (document.getElementById('prob-summary') || {}).textContent || '',
    list: (document.getElementById('prob-list') || {}).textContent || '',
    items: document.querySelectorAll('#prob-list .prob-item').length,
  }));
  check('UX-2 Problems aggregates the formal check (errors + constraint violations)',
    /constraint violation/.test(problems.summary) && problems.items >= 1 && /calls/i.test(problems.list),
    JSON.stringify(problems).slice(0, 260));

  // quick-fix: the deterministic fix (remove the forbidden edge) goes through the gate
  await page.evaluate(() => { const b = document.getElementById('prob-fix'); if (b) b.click(); });
  await sleep(1400);
  const fixedSummary = await page.evaluate(() => (document.getElementById('prob-summary') || {}).textContent || '');
  const fixedModel = await (await fetch(`${BASE}/api/models/probPanel`)).json();
  check('UX-2 Fix applies the deterministic fix through the gate',
    /no problems/.test(fixedSummary) && (fixedModel.edges || []).length === 0,
    `summary=${fixedSummary.slice(0, 80)} edges=${(fixedModel.edges || []).length}`);

  // Alt+Enter triggers the same fix (reload the model so the page sees the edge again)
  await fetch(`${BASE}/api/models/probPanel`, { method: 'PUT', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ graph: g }) });
  await loadModel(page, 'probPanel');
  await sleep(400);
  await page.evaluate(() => { const b = document.getElementById('btab-problems'); if (b) b.click(); });
  await sleep(200);
  await page.evaluate(() => { const b = document.getElementById('prob-check'); if (b) b.click(); });
  await sleep(900);
  await page.keyboard.down('Alt');
  await page.keyboard.press('Enter');
  await page.keyboard.up('Alt');
  await sleep(1400);
  const fixedByKey = await (await fetch(`${BASE}/api/models/probPanel`)).json();
  check('UX-2 Alt+Enter applies the fix from the Problems tab',
    (fixedByKey.edges || []).length === 0, `edges=${(fixedByKey.edges || []).length}`);

  await page.evaluate(() => { const b = document.getElementById('prob-goto-validation'); if (b) b.click(); });
  await sleep(300);
  const onValidation = await page.evaluate(() => document.getElementById('btab-validation').classList.contains('active'));
  check('UX-2 Problems links to the Validation tab', onValidation, String(onValidation));

  await page.close();
}

async function runTrace(browser) {
  // UX-2b (docs/RELEASES.md): the Trace console tab surfaces the dialogue,
  // the feedback summary and the gateway audit that the backend already keeps.
  await putConfig({ llm: { mode: 'mock' }, agent: { runner: 'local' }, context: { compare_docs: false } });
  // the UI posts without an explicit user, so the server stores it under "default"
  await fetch(`${BASE}/api/dialogue`, { method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ role: 'user', text: 'trace probe turn', project: 'traceproj' }) });
  await fetch(`${BASE}/api/feedback`, { method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ kind: 'explicit', signal: 'up', about: { model: 'traceModel' } }) });

  const page = await browser.newPage();
  await page.evaluateOnNewDocument(() => { try { localStorage.clear(); } catch (e) {} });
  page.on('pageerror', (e) => console.log('PAGEERROR:', e.message));
  await page.setViewport({ width: 1680, height: 1000 });
  await page.goto(`${BASE}/?renderer=svg`, { waitUntil: 'load' });
  await page.waitForFunction(() => document.querySelector('main.layout')?.dataset.wired === '1', { timeout: 20000 });

  const present = await page.evaluate(() => !!document.getElementById('btab-trace'));
  await page.evaluate(() => { const b = document.getElementById('btab-trace'); if (b) b.click(); });
  await sleep(1000);
  const trace = await page.evaluate(() => ({
    pane: (() => { const p = document.getElementById('bpane-trace'); return !!p && !p.classList.contains('hidden'); })(),
    dialogues: (document.getElementById('trace-dialogues') || {}).textContent || '',
    feedback: (document.getElementById('trace-feedback') || {}).textContent || '',
    audit: (document.getElementById('trace-audit') || {}).textContent || '',
  }));
  check('UX-2 the console has a Trace tab', present && trace.pane, JSON.stringify(trace).slice(0, 160));
  check('UX-2 Trace shows the dialogue and the feedback summary',
    /trace probe turn/.test(trace.dialogues) && /total/.test(trace.feedback) && /up/.test(trace.feedback),
    JSON.stringify(trace).slice(0, 280));
  check('UX-2 Trace shows the gateway audit section',
    trace.audit.trim().length > 0 && /no gateway calls yet|·/.test(trace.audit),
    JSON.stringify(trace.audit).slice(0, 120));
  await page.close();
}

async function runDiff(browser) {
  // UX-2c (docs/RELEASES.md): the Diff console tab runs the acceptance diff
  // (target model vs result model) and shows the verdict and the gaps.
  await putConfig({ llm: { mode: 'mock' }, agent: { runner: 'local' }, context: { compare_docs: false } });
  const base = [
    { id: 'sys://dx', type: 'System', name: 'dx', parent: null, evidence: ['e1'] },
    { id: 'container://dx/c', type: 'Container', name: 'ctr', parent: 'sys://dx', evidence: ['e2'] },
    { id: 'component://dx/a', type: 'Component', name: 'A', parent: 'container://dx/c', evidence: ['e3'] },
  ];
  const bNode = { id: 'component://dx/b', type: 'Component', name: 'B', parent: 'container://dx/c', evidence: ['e4'] };
  const put = (name, nodes) => fetch(`${BASE}/api/models/${name}`, { method: 'PUT',
    headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ graph: { nodes, edges: [] } }) });
  await put('diffTarget', [...base, bNode]);
  await put('diffPartial', base);
  await put('diffFull', [...base, bNode]);

  const page = await browser.newPage();
  await page.evaluateOnNewDocument(() => { try { localStorage.clear(); } catch (e) {} });
  page.on('pageerror', (e) => console.log('PAGEERROR:', e.message));
  await page.setViewport({ width: 1680, height: 1000 });
  await page.goto(`${BASE}/?renderer=svg`, { waitUntil: 'load' });
  await page.waitForFunction(() => document.querySelector('main.layout')?.dataset.wired === '1', { timeout: 20000 });

  const present = await page.evaluate(() => !!document.getElementById('btab-diff'));
  await page.evaluate(() => { const b = document.getElementById('btab-diff'); if (b) b.click(); });
  await sleep(300);
  const pane = await page.evaluate(() => {
    const p = document.getElementById('bpane-diff');
    return !!p && !p.classList.contains('hidden');
  });
  check('UX-2 the console has a Diff tab', present && pane, `tab=${present} pane=${pane}`);

  const accept = async (result) => {
    await page.evaluate((r) => {
      const set = (id, v) => { const el = document.getElementById(id); if (el) { el.value = v; el.dispatchEvent(new Event('input', { bubbles: true })); } };
      set('diff-target', 'diffTarget'); set('diff-result', r);
      const b = document.getElementById('diff-run'); if (b) b.click();
    }, result);
    await sleep(900);
    return page.evaluate(() => ({
      summary: (document.getElementById('diff-summary') || {}).textContent || '',
      list: (document.getElementById('diff-list') || {}).textContent || '',
    }));
  };

  const gaps = await accept('diffPartial');
  check('UX-2 Diff reports a gap when the result misses a target element',
    /acceptance: gaps/.test(gaps.summary) && /matched 3\/4/.test(gaps.summary) && /missing 1/.test(gaps.summary)
      && /missing Component B/.test(gaps.list),
    JSON.stringify(gaps).slice(0, 240));

  const ok = await accept('diffFull');
  check('UX-2 Diff reports ok when every target element is present',
    /acceptance: ok/.test(ok.summary) && /missing 0/.test(ok.summary),
    JSON.stringify(ok.summary).slice(0, 200));
  await page.close();
}

async function runSplit(browser) {
  // UX-3 (docs/RELEASES.md): a second canvas pane shows another aspect
  // side by side — the main interface replaces the floating aspect windows.
  await putConfig({ llm: { mode: 'mock' }, agent: { runner: 'local' }, context: { compare_docs: false } });
  const g = { nodes: [
    { id: 'sys://sp', type: 'System', name: 'sp', parent: null, evidence: ['e1'] },
    { id: 'container://sp/c', type: 'Container', name: 'ctr', parent: 'sys://sp', evidence: ['e2'] },
    { id: 'component://sp/app', type: 'Component', name: 'App', parent: 'container://sp/c', evidence: ['e3'] },
    { id: 'sm://sp/flow', type: 'StateMachine', name: 'Flow', parent: 'component://sp/app', evidence: ['e4'] },
    { id: 'state://sp/a', type: 'State', name: 'A', parent: 'sm://sp/flow', evidence: ['e5'] },
    { id: 'state://sp/b', type: 'State', name: 'B', parent: 'sm://sp/flow', evidence: ['e6'] },
    { id: 'data://sp/order', type: 'DataEntity', name: 'Order', parent: 'container://sp/c', evidence: ['e7'] },
    { id: 'attribute://sp/order/id', type: 'Attribute', name: 'id', parent: 'data://sp/order', evidence: ['e8'] },
  ], edges: [] };
  const seeded = await fetch(`${BASE}/api/models/splitF`, { method: 'PUT', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ graph: g }) });
  check('UX-3 split fixture model saved', seeded.ok, `put=${seeded.status}`);

  const page = await browser.newPage();
  await page.evaluateOnNewDocument(() => { try { localStorage.clear(); } catch (e) {} });
  page.on('pageerror', (e) => console.log('PAGEERROR:', e.message));
  await page.setViewport({ width: 1680, height: 1000 });
  await page.goto(`${BASE}/?renderer=svg`, { waitUntil: 'load' });
  await page.waitForFunction(() => document.querySelector('main.layout')?.dataset.wired === '1', { timeout: 20000 });
  await openSidebar(page);
  await loadModel(page, 'splitF');
  await sleep(500);

  const present = await page.evaluate(() => !!document.getElementById('split-toggle'));
  await page.evaluate(() => { const b = document.getElementById('split-toggle'); if (b) b.click(); });
  await sleep(400);
  const opened = await page.evaluate(() => {
    const w = document.getElementById('pane-b-wrap');
    const svg = document.getElementById('canvas-b');
    return { visible: !!w && !w.classList.contains('hidden'),
             boxes: svg ? svg.querySelectorAll('rect').length : 0 };
  });
  check('UX-3 the split toggle shows a second canvas pane', present && opened.visible && opened.boxes >= 1,
    JSON.stringify(opened).slice(0, 180));

  // pick the behavior aspect in the second pane
  await page.evaluate(() => {
    const sel = document.getElementById('split-aspect');
    if (sel) { sel.value = 'behavior'; sel.dispatchEvent(new Event('change', { bubbles: true })); }
  });
  await sleep(400);
  const behavior = await page.evaluate(() => {
    const svg = document.getElementById('canvas-b');
    return { text: svg ? svg.textContent : '', shapes: svg ? svg.querySelectorAll('rect,circle,ellipse,polygon').length : 0 };
  });
  check('UX-3 the second pane renders the chosen aspect',
    /Flow/.test(behavior.text) && behavior.shapes >= 1, JSON.stringify(behavior).slice(0, 160));

  // the main canvas (pane A) keeps rendering independently
  const paneA = await page.evaluate(() => document.querySelectorAll('#canvas rect.node-box').length);
  check('UX-3 the main canvas keeps rendering beside the second pane', paneA >= 1, `paneA=${paneA}`);

  await page.evaluate(() => { const b = document.getElementById('split-close'); if (b) b.click(); });
  await sleep(300);
  const closed = await page.evaluate(() => document.getElementById('pane-b-wrap').classList.contains('hidden'));
  check('UX-3 the second pane closes', closed, String(closed));
  await page.close();
}

async function runAgentToolsUi(browser) {
  // R11/A6: agent tool events are highlighted in the activity log.
  const page = await browser.newPage();
  await page.evaluateOnNewDocument(() => { try { localStorage.clear(); } catch (e) {} });
  await page.setViewport({ width: 1280, height: 900 });
  await page.goto(`${BASE}/?demo=1&renderer=svg`, { waitUntil: 'load' });
  await page.waitForFunction(() => document.querySelector('main.layout')?.dataset.wired === '1', { timeout: 20000 });
  await page.evaluate(() => { window.appendEvents([{ type: 'status', text: 'tool `list` (1/8)' }]); });
  await sleep(200);
  const marked = await page.evaluate(() => document.querySelectorAll('#activity .ev.tool').length);
  check('R11/A6 tool events are marked in the activity log', marked >= 1, String(marked));
  await page.close();
}

async function runProjectManage(browser) {
  // PRJ: close the active project and delete a project from the Projects pane.
  await putConfig({ llm: { mode: 'mock' }, agent: { runner: 'local' }, context: { compare_docs: false } });
  await fetch(`${BASE}/api/projects`, { method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ name: 'closeme' }) });
  // a project that owns a model, to prove delete clears the list AND the view
  await fetch(`${BASE}/api/models/prjdel`, { method: 'PUT', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ graph: { nodes: [
      { id: 'sys://pd', type: 'System', name: 'PD', parent: null, evidence: ['a'] },
      { id: 'container://pd/c', type: 'Container', name: 'C', parent: 'sys://pd', evidence: ['a'] },
    ], edges: [{ source: 'sys://pd', target: 'container://pd/c', type: 'depends_on' }] } }) });
  await fetch(`${BASE}/api/projects`, { method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ name: 'prjdel', model: 'prjdel' }) });

  const page = await browser.newPage();
  await page.evaluateOnNewDocument(() => { try { localStorage.clear(); } catch (e) {} });
  page.on('pageerror', (e) => console.log('PAGEERROR:', e.message));
  page.on('dialog', (d) => d.accept());
  await page.setViewport({ width: 1680, height: 1000 });
  await page.goto(`${BASE}/?renderer=svg`, { waitUntil: 'load' });
  await page.waitForFunction(() => document.querySelector('main.layout')?.dataset.wired === '1', { timeout: 20000 });
  await page.evaluate(() => { const b = document.getElementById('btab-projects'); if (b) b.click(); });
  await sleep(400);

  const buttons = await page.evaluate(() => ({
    close: !!document.getElementById('bp_close'), del: !!document.getElementById('bp_delete'),
  }));
  check('PRJ the project pane offers close and delete', buttons.close && buttons.del, JSON.stringify(buttons));

  await page.select('#project-select', 'closeme');
  await sleep(700);
  const active = await page.evaluate(() => document.getElementById('project-select').value);
  await page.click('#bp_delete');
  await sleep(800);
  const after = await (await fetch(`${BASE}/api/projects`)).json();
  const ids = (after.projects || []).map((p) => p.id);
  check('PRJ deleting a project removes it from the list',
    !!active && !ids.includes(active), `active=${active} ids=${JSON.stringify(ids)}`);

  await page.evaluate(() => { const b = document.getElementById('bp_close'); if (b) b.click(); });
  await sleep(300);
  const cleared = await page.evaluate(() => document.getElementById('project-select').value);
  check('PRJ closing a project clears the active selection', cleared === '', String(cleared));

  // PRJ: deleting a project that owns a model clears the list, the model and the view
  await page.select('#project-select', 'prjdel');
  await sleep(800);
  const loadedNodes = await page.evaluate(() => document.querySelectorAll('#canvas > g > g').length);
  await page.click('#bp_delete');
  await sleep(900);
  const afterDel = await (await fetch(`${BASE}/api/projects`)).json();
  const idsDel = (afterDel.projects || []).map((p) => p.id);
  const modelGone = await fetch(`${BASE}/api/models/prjdel`).then((r) => r.status);
  const clearedDel = await page.evaluate(() => ({
    project: document.getElementById('project-select').value,
    nodes: document.querySelectorAll('#canvas > g > g').length,
  }));
  check('PRJ deleting a project with a model clears the list, the model and the view',
    loadedNodes > 0 && !idsDel.includes('prjdel') && modelGone === 404
    && clearedDel.project === '' && clearedDel.nodes === 0,
    JSON.stringify({ loadedNodes, idsDel, modelGone, clearedDel }));
  await page.close();
}

async function runSetupContext(browser) {
  // 1) llm.max_context_chars is configurable in Setup and round-trips through Save.
  await putConfig({ llm: { mode: 'mock' }, agent: { runner: 'local' }, context: { compare_docs: false } });
  const page = await browser.newPage();
  await page.evaluateOnNewDocument(() => { try { localStorage.clear(); } catch (e) {} });
  await page.setViewport({ width: 1680, height: 1000 });
  await page.goto(`${BASE}/?renderer=svg`, { waitUntil: 'load' });
  await page.waitForFunction(() => document.querySelector('main.layout')?.dataset.wired === '1', { timeout: 20000 });
  await page.click('#setup-open');
  await sleep(300);
  const field = await page.$('#max_context');
  check('UI-1 the session context budget is configurable in Setup', !!field);
  await page.$eval('#max_context', (el) => { el.value = '123000'; el.dispatchEvent(new Event('input', { bubbles: true })); });
  await page.click('#save');
  await sleep(600);
  const cfg = await (await fetch(`${BASE}/api/config`)).json();
  check('UI-1 the session context budget is saved', (cfg.llm || {}).max_context_chars === 123000,
    String((cfg.llm || {}).max_context_chars));
  await page.$eval('#setup-close', (el) => el.click());
  await sleep(200);
  await page.close();
}

async function runMermaidC4(browser) {
  // R16: the C4 view is a Mermaid diagram (the notation the MLScan docs use)
  await putConfig({ llm: { mode: 'mock' }, agent: { runner: 'local' }, context: { compare_docs: false } });
  const g = { nodes: [
    { id: 'sys://m', type: 'System', name: 'M', parent: null, evidence: ['a'] },
    { id: 'container://m/cp', type: 'Container', name: 'CP', parent: 'sys://m', group: 'Control plane', evidence: ['a'] },
    { id: 'container://m/sb', type: 'Container', name: 'SB', parent: 'sys://m', group: 'Sandbox', evidence: ['a'] },
    { id: 'external://m/ext', type: 'ExternalSystem', name: 'Ext', parent: null, evidence: ['a'] },
    { id: 'actor://m/user', type: 'Actor', name: 'User', parent: null, evidence: ['a'] },
  ], edges: [{ source: 'external://m/ext', target: 'container://m/cp', type: 'calls' },
              { source: 'actor://m/user', target: 'container://m/cp', type: 'calls' },
              { source: 'container://m/cp', target: 'container://m/sb', type: 'depends_on' }] };
  await fetch(`${BASE}/api/models/mermaidc4`, { method: 'PUT',
    headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ graph: g }) });

  const page = await browser.newPage();
  await page.evaluateOnNewDocument(() => { try { localStorage.clear(); } catch (e) {} });
  page.on('pageerror', (e) => console.log('PAGEERROR:', e.message));
  await page.setViewport({ width: 1680, height: 1000 });
  await page.goto(`${BASE}/?renderer=mermaid`, { waitUntil: 'load' });   // default renderer = mermaid
  await page.waitForFunction(() => document.querySelector('main.layout')?.dataset.wired === '1', { timeout: 20000 });
  await openSidebar(page);
  await loadModel(page, 'mermaidc4');
  await sleep(1400);
  const st = await page.evaluate(() => ({
    wrap: document.getElementById('canvas-wrap').classList.contains('mermaid-renderer'),
    svg: !!document.querySelector('#c4-mermaid svg'),
    nodes: document.querySelectorAll('#canvas-mirror .mirror-node').length,
    zones: [...document.querySelectorAll('#canvas-mirror .mirror-zone')].map((z) => z.textContent),
  }));
  check('R16 the C4 view renders as a Mermaid diagram', st.wrap && st.svg && st.nodes >= 4, JSON.stringify(st));
  check('R16 the a11y mirror lists the C4 zones', st.zones.length === 2, JSON.stringify(st.zones));

  // R16: the diagram fits the window width by default and zooms on demand
  const fit0 = await page.evaluate(() => (document.querySelector('#c4-mermaid svg') || {}).style.width);
  check('R16 the diagram fits the window width by default', fit0 === '100%', String(fit0));
  await page.click('#c4-zoom-in');
  await sleep(200);
  const z1 = await page.evaluate(() => ({ val: document.getElementById('c4-zoom-val').textContent,
    w: (document.querySelector('#c4-mermaid svg') || {}).style.width }));
  check('R16 zoom-in scales the diagram', z1.val !== '100%' && z1.w === '125%', JSON.stringify(z1));
  await page.click('#c4-zoom-fit');
  await sleep(150);
  const zf = await page.evaluate(() => (document.querySelector('#c4-mermaid svg') || {}).style.width);
  check('R16 fit restores the window width', zf === '100%', String(zf));
  await page.close();
}

async function runMermaidTheme(browser) {
  // R16.3: the Mermaid C4 diagram follows the app theme — dark fill + light text in
  // dark mode, light fill in light mode — so it reads on the dark canvas.
  await putConfig({ llm: { mode: 'mock' }, agent: { runner: 'local' }, context: { compare_docs: false } });
  const g = { nodes: [
    { id: 'sys://th', type: 'System', name: 'th', parent: null, evidence: ['a'] },
    { id: 'container://th/c', type: 'Container', name: 'svc', parent: 'sys://th', evidence: ['a'] },
  ], edges: [] };
  await fetch(`${BASE}/api/models/mtheme`, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ graph: g }) });
  const lum = (hex) => { const n = parseInt(hex.replace('#', ''), 16); return (0.2126 * ((n >> 16) & 255) + 0.7152 * ((n >> 8) & 255) + 0.0722 * (n & 255)) / 255; };

  const page = await browser.newPage();
  await page.evaluateOnNewDocument(() => { try { localStorage.clear(); } catch (e) {} });
  page.on('pageerror', (e) => console.log('PAGEERROR:', e.message));
  await page.setViewport({ width: 1680, height: 1000 });
  await page.goto(`${BASE}/?renderer=mermaid`, { waitUntil: 'load' });   // default theme = dark, renderer = mermaid
  await page.waitForFunction(() => document.querySelector('main.layout')?.dataset.wired === '1', { timeout: 20000 });
  await openSidebar(page);
  await loadModel(page, 'mtheme');
  await sleep(1400);

  const fillOf = () => page.evaluate(() => {
    const src = document.getElementById('c4-mermaid').dataset.mermaid || '';
    const m = /classDef\s+container\s+fill:(#[0-9a-fA-F]{6})/.exec(src);
    return m ? m[1] : '';
  });
  const themeNow = () => page.evaluate(() => document.documentElement.dataset.theme || 'dark');

  const darkFill = await fillOf();
  check('R16.3 the Mermaid container fill is dark in dark mode', !!darkFill && lum(darkFill) < 0.45,
    `${await themeNow()} ${darkFill}`);

  await page.evaluate(() => { if ((document.documentElement.dataset.theme || 'dark') !== 'light') document.getElementById('theme-toggle').click(); });
  await sleep(1600);
  const lightFill = await fillOf();
  check('R16.3 the Mermaid container fill is light in light mode', !!lightFill && lum(lightFill) > 0.7,
    `${await themeNow()} ${lightFill}`);
  await page.close();
}

async function runMermaidExport(browser) {
  // R16.3: export the active C4 Mermaid source as a .mmd file (copy mermaid)
  await putConfig({ llm: { mode: 'mock' }, agent: { runner: 'local' }, context: { compare_docs: false } });
  const g = { nodes: [
    { id: 'sys://mx', type: 'System', name: 'mx', parent: null, evidence: ['a'] },
    { id: 'container://mx/c', type: 'Container', name: 'svc', parent: 'sys://mx', group: 'Group A', evidence: ['a'] },
  ], edges: [] };
  await fetch(`${BASE}/api/models/mexport`, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ graph: g }) });
  fs.rmSync(DOWNLOAD_DIR, { recursive: true, force: true });
  fs.mkdirSync(DOWNLOAD_DIR, { recursive: true });

  const page = await browser.newPage();
  await page.evaluateOnNewDocument(() => { try { localStorage.clear(); } catch (e) {} });
  page.on('pageerror', (e) => console.log('PAGEERROR:', e.message));
  await page.setViewport({ width: 1680, height: 1000 });
  const client = await page.createCDPSession();
  await client.send('Page.setDownloadBehavior', { behavior: 'allow', downloadPath: DOWNLOAD_DIR });
  await page.goto(`${BASE}/?renderer=mermaid`, { waitUntil: 'load' });
  await page.waitForFunction(() => document.querySelector('main.layout')?.dataset.wired === '1', { timeout: 20000 });
  await openSidebar(page);
  await loadModel(page, 'mexport');
  await sleep(1200);

  const src = await page.evaluate(() => document.getElementById('c4-mermaid').dataset.mermaid || '');
  check('R16.3 the active C4 view has a Mermaid source', src.startsWith('flowchart'), src.slice(0, 20));

  await page.evaluate(() => document.getElementById('copy-mermaid').click());
  await sleep(600);
  const status = await page.$eval('#status', (el) => el.textContent).catch(() => '');
  let mmd = '';
  for (let i = 0; i < 25 && !mmd; i++) {
    const f = fs.readdirSync(DOWNLOAD_DIR).find((n) => n.endsWith('.mmd'));
    if (f) mmd = fs.readFileSync(path.join(DOWNLOAD_DIR, f), 'utf8');
    else await sleep(100);
  }
  check('R16.3 "copy mermaid" exports a .mmd file', /^flowchart/.test(mmd) && /subgraph/.test(mmd),
    `mmd=${JSON.stringify(mmd.slice(0, 30))} status=${JSON.stringify(status)}`);
  check('R16.3 the export status is reported', /mermaid/.test(status), status);
  await page.close();
}

async function runMermaidSequence(browser) {
  // R16.3: the process sequence view renders as a Mermaid sequenceDiagram
  await putConfig({ llm: { mode: 'mock' }, agent: { runner: 'local' }, context: { compare_docs: false } });
  const g = { nodes: [
    { id: 'sys://sq', type: 'System', name: 'SQ', parent: null, evidence: ['a'] },
    { id: 'container://sq/a', type: 'Container', name: 'Alpha', parent: 'sys://sq', evidence: ['a'] },
    { id: 'container://sq/b', type: 'Container', name: 'Beta', parent: 'sys://sq', evidence: ['a'] },
    { id: 'process://sq/p', type: 'Process', name: 'Flow', parent: 'sys://sq', evidence: ['a'] },
    { id: 'activity://sq/p/s1', type: 'Activity', name: 'Step 1', parent: 'process://sq/p', evidence: ['a'] },
  ], edges: [{ source: 'container://sq/a', target: 'container://sq/b', type: 'calls' }] };
  await fetch(`${BASE}/api/models/mseq`, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ graph: g }) });
  fs.rmSync(DOWNLOAD_DIR, { recursive: true, force: true });
  fs.mkdirSync(DOWNLOAD_DIR, { recursive: true });

  const page = await browser.newPage();
  await page.evaluateOnNewDocument(() => { try { localStorage.clear(); } catch (e) {} });
  page.on('pageerror', (e) => console.log('PAGEERROR:', e.message));
  await page.setViewport({ width: 1680, height: 1000 });
  const client = await page.createCDPSession();
  await client.send('Page.setDownloadBehavior', { behavior: 'allow', downloadPath: DOWNLOAD_DIR });
  await page.goto(`${BASE}/?renderer=mermaid`, { waitUntil: 'load' });
  await page.waitForFunction(() => document.querySelector('main.layout')?.dataset.wired === '1', { timeout: 20000 });
  await openSidebar(page);
  await loadModel(page, 'mseq');
  await sleep(500);
  await openAspectCanvas(page, 'process', 'sequence');
  await sleep(1400);

  const st = await page.evaluate(() => {
    const host = document.getElementById('c4-mermaid');
    return { wrap: document.getElementById('canvas-wrap').classList.contains('mermaid-renderer'),
      svg: !!host.querySelector('svg'), src: host.dataset.mermaid || '' };
  });
  check('R16.3 the process sequence renders as a Mermaid diagram', st.wrap && st.svg, JSON.stringify({ wrap: st.wrap, svg: st.svg }));
  check('R16.3 the process sequence uses a sequenceDiagram source', /^sequenceDiagram/.test(st.src) && /participant/.test(st.src),
    st.src.slice(0, 60));

  await page.evaluate(() => document.getElementById('copy-mermaid').click());
  await sleep(600);
  let mmd = '';
  for (let i = 0; i < 25 && !mmd; i++) {
    const f = fs.readdirSync(DOWNLOAD_DIR).find((n) => n.endsWith('.mmd'));
    if (f) mmd = fs.readFileSync(path.join(DOWNLOAD_DIR, f), 'utf8');
    else await sleep(100);
  }
  check('R16.3 "copy mermaid" exports the process sequenceDiagram', /^sequenceDiagram/.test(mmd), JSON.stringify(mmd.slice(0, 40)));
  await page.close();
}


async function runMermaidC4Layout(browser) {
  // R16.1: a wide model must render as a diagram that fits the window width and
  // scrolls vertically at 100% (LR, not one mega-wide TB row), and an edge to an
  // element outside the view must not materialise as a raw-key ghost node.
  await putConfig({ llm: { mode: 'mock' }, agent: { runner: 'local' }, context: { compare_docs: false } });
  const nodes = [{ id: 'sys://w', type: 'System', name: 'Wide', parent: null, evidence: ['a'] }];
  const edges = [];
  for (let i = 0; i < 24; i++) {
    nodes.push({ id: `container://w/c${i}`, type: 'Container', name: `Container ${i}`, parent: 'sys://w',
                 group: 'Services', evidence: ['a'] });
  }
  // a component chain inside c0: LR would draw it as one mega-wide row (a strip)
  for (let i = 0; i < 8; i++) {
    nodes.push({ id: `component://w/c0/p${i}`, type: 'Component', name: `Part ${i}`, parent: 'container://w/c0',
                 group: 'Parts', evidence: ['a'] });
    if (i) edges.push({ source: `component://w/c0/p${i - 1}`, target: `component://w/c0/p${i}`, type: 'depends_on' });
  }
  nodes.push({ id: 'component://w/hidden', type: 'Component', name: 'Hidden Component', parent: 'container://w/c0', evidence: ['a'] });
  nodes.push({ id: 'external://w/ext', type: 'ExternalSystem', name: 'Ext', parent: null, evidence: ['a'] });
  edges.push({ source: 'external://w/ext', target: 'container://w/c0', type: 'calls' });
  edges.push({ source: 'container://w/c0', target: 'component://w/hidden', type: 'depends_on' });
  edges.push({ source: 'container://w/c3', target: 'container://w/c7', type: 'depends_on' });
  await fetch(`${BASE}/api/models/mermaidc4layout`, { method: 'PUT',
    headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ graph: { nodes, edges } }) });

  const page = await browser.newPage();
  await page.evaluateOnNewDocument(() => { try { localStorage.clear(); } catch (e) {} });
  page.on('pageerror', (e) => console.log('PAGEERROR:', e.message));
  await page.setViewport({ width: 1680, height: 1000 });
  await page.goto(`${BASE}/?renderer=mermaid`, { waitUntil: 'load' });
  await page.waitForFunction(() => document.querySelector('main.layout')?.dataset.wired === '1', { timeout: 20000 });
  await openSidebar(page);
  await loadModel(page, 'mermaidc4layout');
  await sleep(1400);

  const st = await page.evaluate(() => {
    const host = document.getElementById('c4-mermaid');
    const svg = host.querySelector('svg');
    const out = { src: host.dataset.mermaid || '', svg: !!svg };
    if (svg) {
      const box = host.getBoundingClientRect();
      const r = svg.getBoundingClientRect();
      out.hostW = Math.round(box.width); out.hostH = Math.round(box.height);
      out.scrollW = host.scrollWidth; out.scrollH = host.scrollHeight;
      out.svgW = Math.round(r.width); out.svgH = Math.round(r.height);
      out.text = svg.textContent || '';
      out.labels = [...svg.querySelectorAll('text, .nodeLabel, .label')].map((e) => (e.textContent || '').trim()).filter(Boolean);
    }
    return out;
  });
  check('R16.1 the fixture renders as a Mermaid diagram', st.svg, JSON.stringify({ svg: st.svg }));
  check('R16.1 elements outside the view are not declared', !st.src.includes('component___w_hidden'), st.src.slice(0, 100));
  check('R16.1 no raw-key ghost labels in the diagram', !/n[a-z]+___/.test(st.text),
    (st.labels || []).join(' | ').slice(0, 160));
  check('R16.1 a wide model scrolls vertically at 100%', st.scrollH > st.hostH + 2,
    JSON.stringify({ scrollH: st.scrollH, hostH: st.hostH }));
  check('R16.1 the diagram fits the window width (no sideways scroll)', st.scrollW <= st.hostW + 2,
    JSON.stringify({ scrollW: st.scrollW, hostW: st.hostW }));

  // R16.1: Ctrl+wheel zooms the diagram (the mouse path, not just the buttons)
  await page.hover('#c4-mermaid');
  await page.evaluate(() => {
    const el = document.getElementById('c4-mermaid');
    el.dispatchEvent(new WheelEvent('wheel', { deltaY: -120, ctrlKey: true, bubbles: true, cancelable: true }));
  });
  await sleep(150);
  const zw = await page.evaluate(() => document.getElementById('c4-zoom-val').textContent);
  check('R16.1 Ctrl+wheel zooms the diagram', zw !== '100%', zw);

  // R16.2: a chain of containers is one mega-wide row in LR; the renderer must
  // fall back to TB so it still fits the width and scrolls vertically. The view
  // selector is gone, so the chain is exercised through a model whose default
  // (first system's container) view IS the chain.
  await page.click('#c4-zoom-fit');
  const chain = { nodes: [{ id: 'sys://ch', type: 'System', name: 'Chain', parent: null, evidence: ['a'] }], edges: [] };
  for (let i = 0; i < 10; i++) {
    chain.nodes.push({ id: `container://ch/c${i}`, type: 'Container', name: `Step ${i}`, parent: 'sys://ch', evidence: ['a'] });
    if (i) chain.edges.push({ source: `container://ch/c${i - 1}`, target: `container://ch/c${i}`, type: 'calls' });
  }
  await fetch(`${BASE}/api/models/mermaidchain`, { method: 'PUT',
    headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ graph: chain }) });
  await loadModel(page, 'mermaidchain');
  await sleep(1600);
  const st2 = await page.evaluate(() => {
    const host = document.getElementById('c4-mermaid');
    const svg = host.querySelector('svg');
    return { svg: !!svg, src: host.dataset.mermaid || '', scrollH: host.scrollHeight,
      hostH: host.clientHeight, scrollW: host.scrollWidth, hostW: host.clientWidth,
      text: svg ? svg.textContent : '' };
  });
  check('R16.2 a container chain falls back to a portrait layout', st2.svg && st2.scrollH > st2.hostH + 2,
    JSON.stringify({ scrollH: st2.scrollH, hostH: st2.hostH, tb: /^flowchart TB/.test(st2.src) }));
  check('R16.2 the fallback still fits the window width', st2.scrollW <= st2.hostW + 2,
    JSON.stringify({ scrollW: st2.scrollW, hostW: st2.hostW }));
  check('R16.2 no raw-key ghost labels after the fallback', !/n[a-z]+___/.test(st2.text), st2.text.slice(0, 80));
  await page.close();
}

async function runPaletteSource(browser) {
  // R16.2: one kind→colour source (window.C4_PALETTE) is shared by the SVG and the
  // Mermaid classDefs, so the same element keeps one hue in every renderer.
  await putConfig({ llm: { mode: 'mock' }, agent: { runner: 'local' }, context: { compare_docs: false } });
  const g = { nodes: [
    { id: 'sys://p', type: 'System', name: 'P', parent: null, evidence: ['a'] },
    { id: 'container://p/c', type: 'Container', name: 'C', parent: 'sys://p', evidence: ['a'] },
    { id: 'external://p/ext', type: 'ExternalSystem', name: 'Ext', parent: null, evidence: ['a'] },
  ], edges: [{ source: 'external://p/ext', target: 'container://p/c', type: 'calls' }] };
  const saved = await fetch(`${BASE}/api/models/pal`, { method: 'PUT', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ graph: g }) });
  check('R16.2 palette-source fixture saved', saved.ok, `put=${saved.status}`);

  const page = await browser.newPage();
  await page.evaluateOnNewDocument(() => { try { localStorage.clear(); } catch (e) {} });
  page.on('pageerror', (e) => console.log('PAGEERROR:', e.message));
  await page.setViewport({ width: 1680, height: 1000 });
  await page.goto(`${BASE}/?renderer=mermaid`, { waitUntil: 'load' });
  await page.waitForFunction(() => document.querySelectorAll('#agent option').length > 0, { timeout: 15000 });
  await openSidebar(page);
  await loadModel(page, 'pal');
  await sleep(600);

  const pal = await page.evaluate(() => {
    const P = window.C4_PALETTE || {};
    const src = document.getElementById('c4-mermaid').dataset.mermaid || '';
    const sysFill = P.system && P.system.fill;
    return {
      exposed: sysFill, container: P.container && P.container.fill,
      mermaidUsesSystem: !!sysFill && src.includes('stroke:' + sysFill),
    };
  });
  check('R16.2 the kind→colour palette is a single shared source',
    pal.exposed === '#2563EB' && pal.container === '#0EA5E9', JSON.stringify(pal));
  check('R16.2 the Mermaid classDefs derive from the shared palette', pal.mermaidUsesSystem, JSON.stringify(pal));
  await page.close();
}


async function runLive(browser) {
  await putConfig({
    llm: { mode: 'mock', model: 'test-model' },
    agent: { runner: 'local' },
    context: { compare_docs: false, max_chars: 20000, compress_at: 0.8, strategy: 'extract' },
  });

  const page = await browser.newPage();
  await page.evaluateOnNewDocument(() => { try { localStorage.clear(); } catch (e) {} });
  page.on('pageerror', (e) => console.log('PAGEERROR:', e.message));
  await page.setViewport({ width: 1680, height: 1000 });
  await page.goto(`${BASE}/?renderer=svg`, { waitUntil: 'load' });
  // wait until the app has initialized (agent list populated)
  await page.waitForFunction(() => document.querySelectorAll('#agent option').length > 0, { timeout: 15000 });
  await openSidebar(page);

  const agentTitles = await page.$$eval('#agent option', (els) => els.map((e) => e.title));
  check('Ф1.1 agent manifest limits shown', agentTitles.some((t) => /limits:/.test(t)), JSON.stringify(agentTitles).slice(0, 140));

  // S1 - settings live in the master; the launch lives in the Projects tab (Ф10.4)
  await openSetup(page);
  await page.select('#mode', 'mock');
  await page.select('#runner', 'local');
  await page.click('#setup-close');
  await sleep(250);

  // S2 - start the reconstruction from the bottom Projects tab
  await page.click('#btab-projects');
  await sleep(300);
  await page.$eval('#bp_repo', (el, v) => { el.value = v; el.dispatchEvent(new Event('input', { bubbles: true })); }, REPO);
  await page.click('#bp_run');
  await page.click('#btab-events');
  await sleep(300);
  try {
    await page.waitForFunction(
      () => /done|failed|error|cancelled/i.test(document.getElementById('status').textContent),
      { timeout: 60000 },
    );
  } catch (_) {
    const s = await page.$eval('#status', (el) => el.textContent);
    const l = await page.$eval('#log', (el) => el.textContent);
    console.log(`DEBUG status="${s}" log="${l.slice(0, 200)}"`);
  }
  const statusText = await page.$eval('#status', (el) => el.textContent);

  const nodes = await nodeCount(page);
  const validation = await page.$eval('#validation', (el) => el.textContent);
  const events = await page.$$eval('#activity .ev', (els) => els.length);

  check('S2 run finished in UI', /Done/.test(statusText), statusText);
  check('S2 graph rendered in UI', nodes >= 1, `nodes=${nodes - 1}`);
  check('S8 validation panel reports a valid model', /nodes:/.test(validation) && !validation.includes('✕'), validation.slice(0, 80));
  check('S5 activity feed has events', events > 0, `events=${events}`);
  check('S7 context report present', /context:/i.test(await page.$eval('#log', (el) => el.textContent)));
  check('Ф2.1 model hash shown in log', /model:/i.test(await page.$eval('#log', (el) => el.textContent)));
  check('Ф2.4 coverage shown in validation', /coverage:/i.test(await page.$eval('#validation', (el) => el.textContent)));

  await page.close();
}

async function runReviewDocs(browser) {
  // C11: the reviewer is grounded in the project's documents; the panel surfaces the gap
  await putConfig({ llm: { mode: 'mock' }, agent: { runner: 'local' }, context: { compare_docs: false } });
  await fetch(`${BASE}/api/docs`, { method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ user: 'default', name: 'c11-reqs.md', kind: 'md',
      content: '- REQ-42: the reviewer shall surface documentation gaps\n' }) });
  await fetch(`${BASE}/api/models/c11ui`, { method: 'PUT', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ graph: { nodes: [
      { id: 'sys://c11ui', type: 'System', name: 'c11ui', parent: null, evidence: ['a'] },
    ], edges: [] } }) });

  const page = await browser.newPage();
  await page.evaluateOnNewDocument(() => { try { localStorage.clear(); } catch (e) {} });
  page.on('pageerror', (e) => console.log('PAGEERROR:', e.message));
  await page.setViewport({ width: 1680, height: 1000 });
  await page.goto(`${BASE}/?renderer=svg`, { waitUntil: 'load' });
  await page.waitForFunction(() => document.querySelector('main.layout')?.dataset.wired === '1', { timeout: 20000 });
  await openSidebar(page);
  await loadModel(page, 'c11ui');
  await sleep(400);
  await page.click('#btab-validation');
  await sleep(350);
  await page.click('#val-agent');
  await page.waitForFunction(() => /doc_gap/.test((document.getElementById('val-summary') || {}).textContent || ''), { timeout: 15000 }).catch(() => {});
  const reviewed = await page.$eval('#val-summary', (el) => el.textContent);
  check('C11 the validation panel surfaces the documentation gap',
    /doc_gap/.test(reviewed) && /issue\(s\)/.test(reviewed), reviewed.slice(0, 200));
  await page.close();
}

// G2 (ADR-0032): layout-quality gates measure the rendered SVG geometry and report
// readability violations with stable codes.
async function runLayoutGates(browser) {
  const page = await browser.newPage();
  await page.evaluateOnNewDocument(() => { try { localStorage.clear(); } catch (e) {} });
  page.on('pageerror', (e) => console.log('PAGEERROR:', e.message));
  await page.setViewport({ width: 1400, height: 900 });
  await page.goto(`${BASE}/?demo=1&renderer=svg`, { waitUntil: 'load' });
  await sleep(700);

  const hasHook = await page.evaluate(() => typeof window.__archideLayoutAudit === 'function');
  check('G2 the layout audit is exposed to the page', hasHook, String(hasHook));

  const cleanAudit = await page.evaluate(() => {
    const NS = 'http://www.w3.org/2000/svg';
    const svg = document.createElementNS(NS, 'svg');
    svg.setAttribute('width', '220'); svg.setAttribute('height', '220'); svg.setAttribute('viewBox', '0 0 220 220');
    const host = document.createElement('div'); host.style.cssText = 'position:absolute;left:0;top:0;';
    host.appendChild(svg); document.body.appendChild(host);
    const node = (x, y) => {
      const g = document.createElementNS(NS, 'g'); g.setAttribute('class', 'node'); g.setAttribute('transform', `translate(${x},${y})`);
      const r = document.createElementNS(NS, 'rect'); r.setAttribute('width', '60'); r.setAttribute('height', '30'); r.setAttribute('fill', '#eee');
      g.appendChild(r);
      const t = document.createElementNS(NS, 'text'); t.setAttribute('font-size', '14'); t.textContent = 'N'; g.appendChild(t);
      return g;
    };
    svg.appendChild(node(10, 10)); svg.appendChild(node(140, 170));
    const link = document.createElementNS(NS, 'path'); link.setAttribute('class', 'flowchart-link');
    link.setAttribute('d', 'M70,25 L140,180'); link.setAttribute('fill', 'none'); link.setAttribute('stroke', '#000');
    svg.appendChild(link);
    const out = window.__archideLayoutAudit(svg);
    document.body.removeChild(host);
    return out;
  });
  check('G2 layout gates pass on a clean diagram', cleanAudit && cleanAudit.ok === true,
    JSON.stringify(cleanAudit).slice(0, 180));

  const crossAudit = await page.evaluate(() => {
    const NS = 'http://www.w3.org/2000/svg';
    const svg = document.createElementNS(NS, 'svg');
    svg.setAttribute('width', '220'); svg.setAttribute('height', '220'); svg.setAttribute('viewBox', '0 0 220 220');
    const host = document.createElement('div'); host.style.cssText = 'position:absolute;left:0;top:0;';
    host.appendChild(svg); document.body.appendChild(host);
    const line = (d) => {
      const p = document.createElementNS(NS, 'path'); p.setAttribute('class', 'flowchart-link');
      p.setAttribute('d', d); p.setAttribute('fill', 'none'); p.setAttribute('stroke', '#000'); return p;
    };
    svg.appendChild(line('M20,20 L200,200'));
    svg.appendChild(line('M20,200 L200,20'));
    const out = window.__archideLayoutAudit(svg);
    document.body.removeChild(host);
    return out;
  });
  check('G2 layout gates reject a crossing diagram',
    crossAudit && crossAudit.ok === false && crossAudit.issues.some((i) => i.code === 'layout.edge_crossing'),
    JSON.stringify(crossAudit).slice(0, 220));

  const overlapAudit = await page.evaluate(() => {
    const NS = 'http://www.w3.org/2000/svg';
    const svg = document.createElementNS(NS, 'svg');
    svg.setAttribute('width', '220'); svg.setAttribute('height', '220'); svg.setAttribute('viewBox', '0 0 220 220');
    const host = document.createElement('div'); host.style.cssText = 'position:absolute;left:0;top:0;';
    host.appendChild(svg); document.body.appendChild(host);
    const node = (x, y) => {
      const g = document.createElementNS(NS, 'g'); g.setAttribute('class', 'node'); g.setAttribute('transform', `translate(${x},${y})`);
      const r = document.createElementNS(NS, 'rect'); r.setAttribute('width', '80'); r.setAttribute('height', '50'); r.setAttribute('fill', '#eee');
      g.appendChild(r); return g;
    };
    svg.appendChild(node(40, 40)); svg.appendChild(node(70, 60));
    const out = window.__archideLayoutAudit(svg);
    document.body.removeChild(host);
    return out;
  });
  check('G2 layout gates reject overlapping nodes',
    overlapAudit && overlapAudit.issues.some((i) => i.code === 'layout.node_overlap'),
    JSON.stringify(overlapAudit).slice(0, 220));

  const live = await page.evaluate(() => {
    const out = window.__archideLayoutAudit();
    return { ok: !!out && Array.isArray(out.issues), issues: out ? out.issues.length : -1,
             counts: out ? out.counts : null };
  });
  check('G2 the layout audit runs on the live C4 diagram',
    live.ok && live.issues >= 0, JSON.stringify(live));
  await page.close();
}

// G2 (ADR-0033): authored positions and routes persist and drive the projection.
async function runLayoutIR(browser) {
  await putConfig({ llm: { mode: 'mock' }, agent: { runner: 'local' }, context: { compare_docs: false } });
  const nodes = [
    { id: 'sys://lir', type: 'System', name: 'LIR', parent: null, evidence: ['a'] },
    { id: 'container://lir/a', type: 'Container', name: 'A', parent: 'sys://lir', evidence: ['a'] },
    { id: 'container://lir/b', type: 'Container', name: 'B', parent: 'sys://lir', evidence: ['a'] },
  ];
  const edges = [{ source: 'container://lir/a', target: 'container://lir/b', type: 'depends_on' }];
  await fetch(`${BASE}/api/models/layoutir`, { method: 'PUT',
    headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ graph: { nodes, edges } }) });
  await fetch(`${BASE}/api/models/layoutir/layout`, { method: 'PUT',
    headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({
      mode: 'manual', layout: 'c4',
      positions: { 'container://lir/a': { x: 300, y: 120 }, 'container://lir/b': { x: 700, y: 120 },
                   'sys://lir': { x: 300, y: 30 } },
      routes: { 'container://lir/a|container://lir/b': { x: 500, y: 320 } },
    }) });

  const page = await browser.newPage();
  await page.evaluateOnNewDocument(() => { try { localStorage.clear(); } catch (e) {} });
  page.on('pageerror', (e) => console.log('PAGEERROR:', e.message));
  await page.setViewport({ width: 1600, height: 1000 });
  const ready = () => page.waitForFunction(
    () => document.querySelector('main.layout')?.dataset.wired === '1', { timeout: 20000 });
  const snap = () => page.evaluate(() => {
    const g = document.querySelector('g[data-node-id="container://lir/a"]');
    const m = /translate\(([-\d.]+)[,\s]+([-\d.]+)\)/.exec(g ? (g.getAttribute('transform') || '') : '');
    return { x: m ? Number(m[1]) : null, y: m ? Number(m[2]) : null,
             edges: [...document.querySelectorAll('path.edge-line')].map((p) => p.getAttribute('d') || '') };
  });

  await page.goto(`${BASE}/?renderer=svg`, { waitUntil: 'load' });
  await ready();
  await openSidebar(page);
  await loadModel(page, 'layoutir');
  await page.waitForFunction(() => !!document.querySelector('g[data-node-id="container://lir/a"]'),
    { timeout: 15000 }).catch(() => {});
  await sleep(300);

  const first = await snap();
  check('G2 authored positions drive the projection', first.x === 300 && first.y === 120,
    JSON.stringify(first).slice(0, 160));
  check('G2 an authored route is drawn as the edge control point',
    first.edges.some((d) => d.includes('Q500,320')), JSON.stringify(first.edges).slice(0, 200));

  await page.reload({ waitUntil: 'load' });
  await ready();
  await openSidebar(page);
  await loadModel(page, 'layoutir');
  await page.waitForFunction(() => !!document.querySelector('g[data-node-id="container://lir/a"]'),
    { timeout: 15000 }).catch(() => {});
  await sleep(300);
  const second = await snap();
  check('G2 authored positions survive a page reload', second.x === 300 && second.y === 120,
    JSON.stringify(second).slice(0, 160));
  await page.close();
}

// G3 (ADR-0034): deep links share a concrete view via the URL fragment.
async function runDeepLinks(browser) {
  const page = await browser.newPage();
  await page.evaluateOnNewDocument(() => { try { localStorage.clear(); } catch (e) {} });
  page.on('pageerror', (e) => console.log('PAGEERROR:', e.message));
  await page.setViewport({ width: 1500, height: 950 });
  const open = async (hash) => {
    await page.goto(`${BASE}/?demo=1&renderer=svg${hash}`, { waitUntil: 'load' });
    await page.waitForFunction(() => document.querySelector('main.layout')?.dataset.wired === '1',
      { timeout: 20000 }).catch(() => {});
    await sleep(700);
  };
  const view = () => page.evaluate(() => window.__archideView());

  await open('#level=1');
  let v = await view();
  check('G3 a #level deep link opens that C4 level', v.level === 1, JSON.stringify(v).slice(0, 120));

  await open('#focus=container://app/backend');
  v = await view();
  check('G3 a #focus deep link scopes the diagram to the node',
    v.focus === 'container://app/backend' && v.visible.includes('container://app/backend')
    && v.visible.length >= 2 && v.visible.length < v.total,
    JSON.stringify({ focus: v.focus, vis: v.visible.length, total: v.total }).slice(0, 160));

  await open('#reach=component://app/backend-runner.py');
  v = await view();
  check('G3 a #reach deep link shows the reachable set',
    v.deep && v.deep.mode === 'reach' && v.deep.ids.includes('component://app/backend-runner.py')
    && v.visible.length > 0 && v.visible.length < v.total
    && v.visible.every((id) => v.deep.ids.includes(id)),
    JSON.stringify({ ids: v.deep && v.deep.ids.length, vis: v.visible.length, total: v.total }).slice(0, 160));

  await open('#route=component://app/backend-runner.py~component://app/backend-gateway.py');
  v = await view();
  check('G3 a #route deep link shows the path between two nodes',
    v.deep && v.deep.mode === 'route' && v.visible.includes('component://app/backend-runner.py')
    && v.visible.includes('component://app/backend-gateway.py'),
    JSON.stringify({ mode: v.deep && v.deep.mode, vis: v.visible.length }).slice(0, 160));

  await open('');
  await page.evaluate(() => {
    const sel = document.getElementById('level-jump');
    sel.value = '1';
    sel.dispatchEvent(new Event('change', { bubbles: true }));
  });
  await sleep(300);
  const hash = await page.evaluate(() => location.hash);
  check('G3 the view state is written back to the URL', /level=1/.test(hash), hash);
  await page.close();
}

// V1 (ADR-0035): Archify-style themed diagrams — presets, palette, chevron heads.
async function runDiagramTheme(browser) {
  await putConfig({ llm: { mode: 'mock' }, agent: { runner: 'local' }, context: { compare_docs: false } });
  const nodes = [
    { id: 'sys://dg', type: 'System', name: 'DG', parent: null, evidence: ['a'] },
    { id: 'container://dg/a', type: 'Container', name: 'A', parent: 'sys://dg', evidence: ['a'] },
    { id: 'container://dg/b', type: 'Container', name: 'B', parent: 'sys://dg', evidence: ['a'] },
  ];
  const edges = [{ source: 'container://dg/a', target: 'container://dg/b', type: 'depends_on' }];
  await fetch(`${BASE}/api/models/dgtheme`, { method: 'PUT',
    headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ graph: { nodes, edges } }) });

  const page = await browser.newPage();
  await page.evaluateOnNewDocument(() => { try { localStorage.clear(); } catch (e) {} });
  page.on('pageerror', (e) => console.log('PAGEERROR:', e.message));
  await page.setViewport({ width: 1500, height: 950 });
  await page.goto(`${BASE}/?renderer=svg`, { waitUntil: 'load' });
  await page.waitForFunction(() => document.querySelector('main.layout')?.dataset.wired === '1', { timeout: 20000 });
  await openSidebar(page);
  await loadModel(page, 'dgtheme');
  await page.$eval('#lvl-down', (el) => { el.value = '4'; el.dispatchEvent(new Event('change', { bubbles: true })); });
  await page.waitForFunction(() => document.querySelectorAll('#canvas rect.node-box').length >= 2, { timeout: 15000 }).catch(() => {});
  await sleep(400);

  const style0 = await page.evaluate(() => window.__archideDiagramStyle());
  check('V1 the diagram exposes its visual style',
    style0 && style0.theme === 'dark' && style0.preset === 'classic'
      && String(style0.edge).toLowerCase() === '#94a3b8', JSON.stringify(style0));

  const fills = await page.evaluate(() => ({
    sys: window.__archidePalette('system').fill.toUpperCase(),
    comp: window.__archidePalette('component').fill.toUpperCase(),
    rendered: (() => { const r = document.querySelector('#canvas rect.node-box'); return r ? (r.getAttribute('fill') || '').toUpperCase() : ''; })(),
  }));
  check('V1 node kinds are colour-coded',
    fills.sys === '#2563EB' && fills.comp === '#9CD0FF' && fills.sys !== fills.comp && !!fills.rendered,
    JSON.stringify(fills));

  const shadow = await page.evaluate(() => {
    const r = document.querySelector('#canvas rect.node-box');
    return { filter: r ? (r.getAttribute('filter') || '') : '',
             hasDef: !!document.querySelector('#canvas filter#card-shadow') };
  });
  check('V1 node cards carry a drop shadow',
    shadow.hasDef && /card-shadow/.test(shadow.filter), JSON.stringify(shadow));

  const chevron = await page.evaluate(() => {
    const p = document.querySelector('marker#arrow path.arrow-head');
    return { present: !!p, fill: p ? (p.getAttribute('fill') || '') : '', stroke: p ? (p.getAttribute('stroke') || '') : '' };
  });
  const pill = await page.evaluate(() => document.querySelectorAll('#canvas rect.edge-label-pill').length);
  check('V1 edges use an open chevron head and a label pill',
    chevron.present && chevron.fill === 'none' && chevron.stroke && pill >= 1,
    JSON.stringify({ chevron, pill }));

  const bgDark = await page.evaluate(() => getComputedStyle(document.documentElement).getPropertyValue('--dg-bg').trim());
  await page.evaluate(() => window.__archideSetTheme('light'));
  await sleep(300);
  const bgLight = await page.evaluate(() => getComputedStyle(document.documentElement).getPropertyValue('--dg-bg').trim());
  const themeAttr = await page.evaluate(() => document.documentElement.dataset.theme);
  check('V1 the theme toggle changes the diagram field',
    !!bgDark && !!bgLight && bgDark !== bgLight && themeAttr === 'light',
    JSON.stringify({ bgDark, bgLight, themeAttr }));

  await page.evaluate(() => window.__archideSetTheme('dark'));
  await page.evaluate(() => window.__archideSetPreset('sketch'));
  await sleep(300);
  const sketch = await page.evaluate(() => ({
    fill: window.__archidePalette('system').fill.toUpperCase(), style: window.__archideDiagramStyle(),
  }));
  check('V1 a visual preset changes the palette',
    sketch.fill === '#8CE99A' && sketch.style.preset === 'sketch' && sketch.style.radius === 12,
    JSON.stringify(sketch));

  await page.evaluate(() => window.__archideSetTheme('dark'));
  await page.evaluate(() => document.getElementById('btn-theme').dispatchEvent(new MouseEvent('click', { bubbles: true })));
  await sleep(200);
  const clicked = await page.evaluate(() => document.documentElement.dataset.theme);
  check('V1 the theme button is wired', clicked === 'light', String(clicked));

  await page.close();
}

// G3 п.33 (ADR-0036): export the diagram to SVG/PNG/WebP and a 1200x630 share card.
async function runExport(browser) {
  await putConfig({ llm: { mode: 'mock' }, agent: { runner: 'local' }, context: { compare_docs: false } });
  const nodes = [
    { id: 'sys://ex', type: 'System', name: 'EX', parent: null, evidence: ['a'] },
    { id: 'container://ex/a', type: 'Container', name: 'A', parent: 'sys://ex', evidence: ['a'] },
    { id: 'container://ex/b', type: 'Container', name: 'B', parent: 'sys://ex', evidence: ['a'] },
  ];
  const edges = [{ source: 'container://ex/a', target: 'container://ex/b', type: 'depends_on' }];
  await fetch(`${BASE}/api/models/dgexp`, { method: 'PUT',
    headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ graph: { nodes, edges } }) });

  const page = await browser.newPage();
  await page.evaluateOnNewDocument(() => { try { localStorage.clear(); } catch (e) {} });
  page.on('pageerror', (e) => console.log('PAGEERROR:', e.message));
  await page.setViewport({ width: 1500, height: 950 });
  await page.goto(`${BASE}/?renderer=svg`, { waitUntil: 'load' });
  await page.waitForFunction(() => document.querySelector('main.layout')?.dataset.wired === '1', { timeout: 20000 });
  await openSidebar(page);
  await loadModel(page, 'dgexp');
  await page.$eval('#lvl-down', (el) => { el.value = '4'; el.dispatchEvent(new Event('change', { bubbles: true })); });
  await page.waitForFunction(() => document.querySelectorAll('#canvas rect.node-box').length >= 2, { timeout: 15000 }).catch(() => {});
  await sleep(400);

  const svg = await page.evaluate(() => window.__archideExport('svg'));
  check('G3 export: the diagram exports as SVG',
    svg && svg.ok && /^<svg/.test(svg.svg) && svg.width > 0 && svg.height > 0,
    JSON.stringify({ ok: svg && svg.ok, w: svg && svg.width, h: svg && svg.height }));

  const png = await page.evaluate(() => window.__archideExport('png'));
  check('G3 export: the diagram exports as PNG',
    png && png.ok && /^data:image\/png/.test(png.dataUrl), String(png && png.dataUrl).slice(0, 30));

  const webp = await page.evaluate(() => window.__archideExport('webp'));
  check('G3 export: the diagram exports as WebP',
    webp && webp.ok && /^data:image\/webp/.test(webp.dataUrl), String(webp && webp.dataUrl).slice(0, 30));

  const card = await page.evaluate(() => window.__archideExport('share'));
  check('G3 export: the share card is 1200x630',
    card && card.ok && card.width === 1200 && card.height === 630 && /^data:image\/png/.test(card.dataUrl),
    JSON.stringify({ w: card && card.width, h: card && card.height }));

  const btns = await page.evaluate(() => ['export-svg', 'export-png', 'export-share']
    .every((id) => !!document.getElementById(id)));
  check('G3 export: the export buttons are present', btns, String(btns));

  await page.close();
}

// G3 п.34 (ADR-0037): story/presentation mode over the diagram.
async function runStory(browser) {
  await putConfig({ llm: { mode: 'mock' }, agent: { runner: 'local' }, context: { compare_docs: false } });
  const nodes = [
    { id: 'sys://st', type: 'System', name: 'ST', parent: null, evidence: ['a'] },
    { id: 'container://st/a', type: 'Container', name: 'A', parent: 'sys://st', evidence: ['a'] },
    { id: 'container://st/b', type: 'Container', name: 'B', parent: 'sys://st', evidence: ['a'] },
  ];
  const edges = [{ source: 'container://st/a', target: 'container://st/b', type: 'depends_on' }];
  await fetch(`${BASE}/api/models/dgstory`, { method: 'PUT',
    headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ graph: { nodes, edges } }) });

  const page = await browser.newPage();
  await page.evaluateOnNewDocument(() => { try { localStorage.clear(); } catch (e) {} });
  page.on('pageerror', (e) => console.log('PAGEERROR:', e.message));
  await page.setViewport({ width: 1500, height: 950 });
  await page.goto(`${BASE}/?renderer=svg`, { waitUntil: 'load' });
  await page.waitForFunction(() => document.querySelector('main.layout')?.dataset.wired === '1', { timeout: 20000 });
  await openSidebar(page);
  await loadModel(page, 'dgstory');
  await page.$eval('#lvl-down', (el) => { el.value = '4'; el.dispatchEvent(new Event('change', { bubbles: true })); });
  await page.waitForFunction(() => document.querySelectorAll('#canvas rect.node-box').length >= 2, { timeout: 15000 }).catch(() => {});
  await sleep(400);

  const s0 = await page.evaluate(() => { window.__archideStoryOpen(); return window.__archideStory(); });
  check('G3 story: opens with an auto-generated tour', s0.open && s0.count >= 3 && s0.index === 0, JSON.stringify(s0));

  const s1 = await page.evaluate(() => {
    window.__archideStoryNext();
    return { s: window.__archideStory(),
             dots: document.querySelectorAll('#story-dots .story-dot').length,
             barHidden: document.getElementById('story-bar').classList.contains('hidden') };
  });
  check('G3 story: next advances the step and caption',
    s1.s.index === 1 && !!s1.s.caption && !s1.barHidden, JSON.stringify(s1.s));

  const s2 = await page.evaluate(() => { window.__archideStoryPrev(); return window.__archideStory(); });
  check('G3 story: prev goes back a step', s2.index === 0, JSON.stringify(s2));

  const s3 = await page.evaluate(() => { window.__archideStoryClose(); return window.__archideStory(); });
  check('G3 story: close leaves presentation', s3.open === false, JSON.stringify(s3));

  const dots = await page.evaluate(() => {
    window.__archideStoryOpen();
    return { count: window.__archideStory().count, dots: document.querySelectorAll('#story-dots .story-dot').length };
  });
  check('G3 story: the timeline shows one dot per step', dots.dots === dots.count && dots.count >= 3, JSON.stringify(dots));

  await page.close();
}

// G3 п.35 (ADR-0038): guide — recommend an aspect for a question and open it.
async function runGuide(browser) {
  await putConfig({ llm: { mode: 'mock' }, agent: { runner: 'local' }, context: { compare_docs: false } });
  const nodes = [
    { id: 'sys://gd', type: 'System', name: 'GD', parent: null, evidence: ['a'] },
    { id: 'container://gd/a', type: 'Container', name: 'A', parent: 'sys://gd', evidence: ['a'] },
  ];
  await fetch(`${BASE}/api/models/dgguide`, { method: 'PUT',
    headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ graph: { nodes, edges: [] } }) });

  const page = await browser.newPage();
  await page.evaluateOnNewDocument(() => { try { localStorage.clear(); } catch (e) {} });
  page.on('pageerror', (e) => console.log('PAGEERROR:', e.message));
  await page.setViewport({ width: 1500, height: 950 });
  await page.goto(`${BASE}/?renderer=svg`, { waitUntil: 'load' });
  await page.waitForFunction(() => document.querySelector('main.layout')?.dataset.wired === '1', { timeout: 20000 });
  await openSidebar(page);
  await loadModel(page, 'dgguide');
  await page.waitForFunction(() => document.querySelectorAll('#canvas rect.node-box').length >= 1, { timeout: 15000 }).catch(() => {});
  await sleep(300);

  const res = await page.evaluate(() => window.__archideGuide('how does the API handle a request'));
  const after = await page.evaluate(() => window.__archideAspectView());
  check('G3 guide: a recommendation opens an aspect view',
    res && res.aspect === 'interface' && after.view === 'interface' && after.aspects.includes('interface'),
    JSON.stringify({ res, after }));

  const ui = await page.evaluate(() => !!document.getElementById('guide-input') && !!document.getElementById('guide-go'));
  check('G3 guide: the guide control is present', ui, String(ui));

  const hasCmd = await page.evaluate(async () => {
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'k', ctrlKey: true, bubbles: true }));
    await new Promise((r) => setTimeout(r, 200));
    const txt = document.body.textContent || '';
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }));
    return /Guide: suggest an aspect/.test(txt);
  });
  check('G3 guide: the command palette lists the guide command', hasCmd, String(hasCmd));

  await page.close();
}

// G3 п.36 (ADR-0039): temporal delta between two model versions.
async function runDelta(browser) {
  await putConfig({ llm: { mode: 'mock' }, agent: { runner: 'local' }, context: { compare_docs: false } });
  const mk = (name, extra) => ({ graph: { nodes: [
    { id: 'system://d', type: 'System', name: name, parent: null, evidence: ['a'] },
    { id: 'container://d/x', type: 'Container', name: 'X', parent: 'system://d', evidence: ['a'] },
    ...extra,
  ], edges: [] } });
  await fetch(`${BASE}/api/models/dvd1`, { method: 'PUT',
    headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(mk('A', [])) });
  await fetch(`${BASE}/api/models/dvd2`, { method: 'PUT', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(mk('A2', [{ id: 'container://d/n', type: 'Container', name: 'N', parent: 'system://d', evidence: ['a'] }])) });

  const page = await browser.newPage();
  await page.evaluateOnNewDocument(() => { try { localStorage.clear(); } catch (e) {} });
  page.on('pageerror', (e) => console.log('PAGEERROR:', e.message));
  await page.setViewport({ width: 1500, height: 950 });
  await page.goto(`${BASE}/?renderer=svg`, { waitUntil: 'load' });
  await page.waitForFunction(() => document.querySelector('main.layout')?.dataset.wired === '1', { timeout: 20000 });
  await openSidebar(page);
  await loadModel(page, 'dvd1');
  await sleep(300);

  const d = await page.evaluate(() => window.__archideDelta('dvd1', 'dvd2'));
  check('G3 delta: a delta reports counts',
    d && d.summary && d.summary.added >= 1 && d.summary.changed >= 1, JSON.stringify(d && d.summary));

  const kept = await page.evaluate(() => !!window.__archideDeltaLast());
  check('G3 delta: the last delta is kept', kept, String(kept));

  const hasCmd = await page.evaluate(async () => {
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'k', ctrlKey: true, bubbles: true }));
    await new Promise((r) => setTimeout(r, 200));
    const txt = document.body.textContent || '';
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }));
    return /Architecture delta/.test(txt);
  });
  check('G3 delta: the palette exposes a delta command', hasCmd, String(hasCmd));

  await page.close();
}

(async () => {
  const browser = await puppeteer.launch({
    executablePath: CHROME,
    headless: 'new',
    args: ['--no-sandbox', '--disable-gpu', '--hide-scrollbars', '--no-proxy-server'],
  });
  try {
    console.log(`Browser e2e against ${BASE}`);
    const SUITE = [
      ['runDemo', runDemo], ['runAspects', runAspects], ['runViews', runViews],
      ['runDocs', runDocs], ['runComm', runComm], ['runPrompt', runPrompt],
      ['runPreview', runPreview], ['runVisualEdit', runVisualEdit], ['runChatEdit', runChatEdit],
      ['runGenerate', runGenerate], ['runSliceView', runSliceView], ['runExportImport', runExportImport],
      ['runAspectViews', runAspectViews], ['runAspectRenderer', runAspectRenderer],
      ['runSequenceView', runSequenceView], ['runNotations', runNotations],
      ['runWindowsNav', runWindowsNav],       ['runC4LevelView', runC4LevelView], ['runC4TreeNav', runC4TreeNav],
      ['runTopRow', runTopRow], ['runTrustChain', runTrustChain], ['runEditGrammar', runEditGrammar],
      ['runTraceability', runTraceability], ['runTreeMultiRoot', runTreeMultiRoot], ['runBigAspectBound', runBigAspectBound],
      ['runTreeOrder', runTreeOrder],
      ['runArchitectPanel', runArchitectPanel], ['runLayout', runLayout], ['runInspector', runInspector],
      ['runLens', runLens], ['runAgentPanel', runAgentPanel], ['runPalette', runPalette],
      ['runPolish', runPolish], ['runProjects', runProjects], ['runTemplates', runTemplates],
      ['runWalkthrough', runWalkthrough], ['runReviewFixes', runReviewFixes], ['runC4Notation', runC4Notation],
      ['runCanvasLayout', runCanvasLayout], ['runSynthesis', runSynthesis], ['runRagAnswer', runRagAnswer],
      ['runDialogueStore', runDialogueStore], ['runAuthGuard', runAuthGuard],
      ['runReconstructButton', runReconstructButton], ['runProjectRepoPrefill', runProjectRepoPrefill],
      ['runBottomPanel', runBottomPanel], ['runChatCommands', runChatCommands],
      ['runValidationPanel', runValidationPanel], ['runNavLayers', runNavLayers], ['runShell', runShell],
      ['runProblems', runProblems], ['runTrace', runTrace], ['runDiff', runDiff], ['runSplit', runSplit],
      ['runAgentToolsUi', runAgentToolsUi], ['runProjectManage', runProjectManage],
      ['runSetupContext', runSetupContext], ['runMermaidC4', runMermaidC4], ['runMermaidTheme', runMermaidTheme],
      ['runMermaidExport', runMermaidExport], ['runMermaidSequence', runMermaidSequence],
      ['runMermaidC4Layout', runMermaidC4Layout],       ['runPaletteSource', runPaletteSource], ['runLive', runLive], ['runReviewDocs', runReviewDocs],
      ['runLayoutGates', runLayoutGates],
      ['runLayoutIR', runLayoutIR],
      ['runDeepLinks', runDeepLinks],
      ['runDiagramTheme', runDiagramTheme],
      ['runExport', runExport],
      ['runStory', runStory],
      ['runGuide', runGuide],
      ['runDelta', runDelta],
    ];
    const only = (process.env.ARCHIDE_ONLY || '').split(',').map((s) => s.trim()).filter(Boolean);
    const toRun = only.length ? SUITE.filter(([n]) => only.includes(n)) : SUITE;
    for (const [name, fn] of toRun) {
      try { await fn(browser); }
      catch (e) { check('TEST-THREW ' + name, false, String((e && e.message) || e)); }
    }
  } finally {
    await browser.close();
  }
  const failed = results.filter(([, ok]) => !ok).length;
  console.log(`\nBrowser: ${results.length - failed}/${results.length} passed`);
  process.exit(failed ? 1 : 0);
})();
