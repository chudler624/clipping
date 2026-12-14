// Real-browser check of runs/v34/REVIEW/index.html (file:// URL): every <video> loads metadata, ratings can be entered, export works,
// the page contains no AI verdict / planner / model names in the blind sections, and the reconcile button works with answer_key.json.
// usage: node scripts/diag_page_check.js <review_dir>
const { chromium } = require(process.env.PW_PATH || 'playwright');
const path = require('path'), fs = require('fs');
(async () => {
  const dir = process.argv[2];
  const browser = await chromium.launch({ channel: process.env.PW_CHANNEL || 'msedge', headless: true });
  const ctx = await browser.newContext({ acceptDownloads: true });
  const page = await ctx.newPage();
  const errors = []; page.on('pageerror', e => errors.push(String(e))); page.on('console', m => { if (m.type() === 'error') errors.push(m.text()); });
  await page.goto('file:///' + path.resolve(dir, 'index.html').replace(/\\/g, '/'));
  await page.waitForFunction(() => [...document.querySelectorAll('video')].every(v => { v.preload = 'auto'; return v.readyState >= 1 || v.error; }), null, { timeout: 60000 });
  const info = await page.evaluate(() => [...document.querySelectorAll('video')].map(v => ({ src: v.getAttribute('src'), d: +v.duration.toFixed(2), err: v.error ? v.error.code : null, w: v.videoWidth, h: v.videoHeight })));
  const out = { videos: info.length, bad: info.filter(v => v.err || !(v.d > 0) || v.w !== 1080 || v.h !== 1920).map(v => v.src), durations: info.map(v => v.d) };
  // blind sections must not contain these words outside Section B/E/answer key text
  const blind = await page.evaluate(() => { const a = document.getElementById('A'), c = document.getElementById('C'); const txt = []; let n = a; while (n && n.id !== 'B') { txt.push(n.innerText || ''); n = n.nextElementSibling; } n = c; while (n && n.id !== 'D') { txt.push(n.innerText || ''); n = n.nextElementSibling; } return txt.join('\n'); });
  out.blindLeaks = ['gpt-oss', 'qwen', 'Sonnet', 'story-first', 'planner path', 'reviewer confidence'].filter(w => blind.toLowerCase().includes(w.toLowerCase()));
  const firstA = await page.locator('#A ~ section.clip select[data-k$="|pub"]').first().getAttribute('data-k');
  const id = firstA.split('|')[0];
  await page.selectOption(`select[data-k="${id}|pub"]`, 'Would publish as-is');
  await page.selectOption(`select[data-k="${id}|overall"]`, '5');
  await page.fill(`textarea[data-k="${id}|note"]`, 'test note');
  const [dl] = await Promise.all([page.waitForEvent('download'), page.click('text=Export ratings (JSON)')]);
  const file = path.join(process.env.TEMP || '.', 'diag_export_test.json'); await dl.saveAs(file);
  const j = JSON.parse(fs.readFileSync(file, 'utf8'));
  out.exported_keys = Object.keys(j.ratings).length; out.exported_sample = j.ratings[`${id}|pub`];
  await page.setInputFiles('#keyfile', path.join(dir, 'answer_key.json'));
  await page.waitForSelector('#recon table', { timeout: 5000 });
  out.reconText = (await page.locator('#recon').innerText()).slice(0, 220);
  out.errors = errors;
  await page.screenshot({ path: path.join(dir, '..', 'page_check.png'), fullPage: false });
  console.log(JSON.stringify(out, null, 1)); await browser.close();
})().catch(e => { console.error('FAIL', e.message); process.exit(1); });
