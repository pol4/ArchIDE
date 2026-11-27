// Пошаговые скриншоты ЗАГРУЗКИ МОДЕЛИ в UI (для объяснения процесса).
//   ARCHIDE_URL=http://127.0.0.1:8000 MODEL=MLScan node capture_load.mjs
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import puppeteer from 'puppeteer-core';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const OUT = path.join(HERE, '..', '..', 'docs', 'screens');
const BASE = process.env.ARCHIDE_URL || 'http://127.0.0.1:8000';
const CHROME = process.env.CHROME || '/usr/bin/google-chrome';
const MODEL = process.env.MODEL || 'MLScan';
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const browser = await puppeteer.launch({ executablePath: CHROME, headless: 'new',
  args: ['--no-sandbox', '--no-proxy-server', '--disable-dev-shm-usage'] });
const page = await browser.newPage();
await page.setCacheEnabled(false);
await page.setViewport({ width: 1680, height: 1000 });
await page.evaluateOnNewDocument(() => { try { localStorage.clear(); } catch (e) {} });
page.on('pageerror', (e) => console.log('PAGEERROR:', e.message));

const shot = async (name) => { await sleep(500); await page.screenshot({ path: path.join(OUT, name + '.png') }); console.log('shot', name); };

// подсветить цель действия, чтобы на кадре было видно, куда нажимать
const mark = (sel) => page.evaluate((s) => {
  document.querySelectorAll('.__mark').forEach((e) => { e.classList.remove('__mark'); e.style.outline = ''; e.style.outlineOffset = ''; });
  const el = document.querySelector(s);
  if (el) {
    el.classList.add('__mark');
    el.style.outline = '3px solid #e5484d';
    el.style.outlineOffset = '3px';
    el.scrollIntoView({ block: 'center' });
  }
  return !!el;
}, sel);
const unmark = () => page.evaluate(() => { document.querySelectorAll('.__mark').forEach((e) => { e.classList.remove('__mark'); e.style.outline = ''; e.style.outlineOffset = ''; }); });

await page.goto(`${BASE}/`, { waitUntil: 'load' });
await page.waitForFunction(() => document.querySelector('main.layout')?.dataset.wired === '1', { timeout: 30000 });
// раскрыть нижнюю панель, чтобы строка загрузки модели была целиком видна
await page.evaluate(() => {
  const d = document.getElementById('events-drawer');
  if (d) { d.style.height = '470px'; d.style.maxHeight = 'none'; }
});
await sleep(600);
await shot('50-load-1-start');

// шаг 1 — открыть вкладку Projects в нижней панели
await mark('#btab-projects');
await shot('51-load-2-open-projects');
await page.evaluate(() => document.getElementById('btab-projects').click());
await sleep(700);
await unmark();
await shot('52-load-3-projects-pane');

// шаг 2 — ввести имя модели в поле
await mark('#model_load');
await shot('53-load-4-name-field');
await page.$eval('#model_load', (el, v) => { el.value = v; el.dispatchEvent(new Event('input', { bubbles: true })); }, MODEL);
await sleep(400);
await unmark();
await shot('54-load-5-typed');

// шаг 3 — нажать Load
await mark('#model-load');
await shot('55-load-6-load-button');
await page.click('#model-load');
await page.waitForFunction(() => document.querySelectorAll('#canvas rect.node-box').length > 1, { timeout: 60000 });
await sleep(1800);
await unmark();
await shot('56-load-7-loaded-c4');

// бонус: аспекты и вид диаграммы для загруженной модели
await page.evaluate(() => { const b = document.querySelector('#canvas-tabs .ctab[data-view="process"]'); if (b) b.click(); });
await sleep(1400);
await shot('57-load-8-processes');

await browser.close();
console.log('готово; кадры в', OUT);
