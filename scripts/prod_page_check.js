// Real-browser check of runs/v35/REVIEW/index.html: every <video> loads, controls work, export downloads valid JSON.
// usage: node scripts/prod_page_check.js <review_dir>
const { chromium } = require(process.env.PW_PATH || 'playwright');
const path = require('path'), fs = require('fs');
(async () => {
  const dir = process.argv[2];
  const browser = await chromium.launch({ channel: process.env.PW_CHANNEL || 'msedge', headless: true });
  const ctx = await browser.newContext({ acceptDownloads: true });
  const page = await ctx.newPage();
  const errors = []; page.on('pageerror', e => errors.push(String(e))); page.on('console', m => { if (m.type() === 'error') errors.push(m.text()); });
  await page.goto('file:///' + path.resolve(dir, 'index.html').replace(/\\/g, '/'));
  await page.waitForFunction(() => [...document.querySelectorAll('video')].every(v => { v.preload = 'auto'; return v.readyState >= 1 || v.error; }), null, { timeout: 90000 });
  const info = await page.evaluate(() => [...document.querySelectorAll('video')].map(v => ({ src: v.getAttribute('src'), d: +v.duration.toFixed(2), err: v.error ? v.error.code : null, w: v.videoWidth, h: v.videoHeight })));
  const imgs = await page.evaluate(() => [...document.querySelectorAll('img')].map(i => ({ src: i.getAttribute('src'), ok: i.complete && i.naturalWidth > 0 })));
  const out = { videos: info.length, bad_videos: info.filter(v => v.err || !(v.d > 0)).map(v => v.src), sizes: [...new Set(info.map(v => v.w + 'x' + v.h))], images: imgs.length, bad_images: imgs.filter(i => !i.ok).map(i => i.src) };
  out.sources = info.map(v => v.src + ' ' + v.d);
  await page.selectOption('select[data-k="P01|pub"]', { index: 1 });
  await page.selectOption('select[data-k="P01|overall"]', '5');
  await page.fill('textarea[data-k="P01|note"]', 'test note');
  const [dl] = await Promise.all([page.waitForEvent('download'), page.click('text=Export ratings and approvals (JSON)')]);
  const file = path.join(process.env.TEMP || '.', 'prod_export_test.json'); await dl.saveAs(file);
  const j = JSON.parse(fs.readFileSync(file, 'utf8'));
  out.export_filename = dl.suggestedFilename(); out.export_top_keys = Object.keys(j); out.exported_n = Object.keys(j.ratings || j).length;
  out.errors = errors;
  await page.screenshot({ path: path.join(dir, '..', 'page_check.png'), fullPage: false });
  console.log(JSON.stringify(out, null, 1)); await browser.close();
})().catch(e => { console.error('FAIL', e.message); process.exit(1); });
