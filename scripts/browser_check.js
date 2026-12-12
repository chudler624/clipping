// Real-browser check of the blind rating pages (file:// URL): videos load, ratings can be entered, export works.
// usage: node scripts/browser_check.js <session_dir> <clips|pairs> <expected_items>
const { chromium } = require(process.env.PW_PATH || 'playwright');
const path = require('path'), fs = require('fs');
(async () => {
  const [dir, mode, n] = [process.argv[2], process.argv[3], +process.argv[4]];
  const browser = await chromium.launch({ channel: process.env.PW_CHANNEL || 'msedge', headless: true });
  const ctx = await browser.newContext({ acceptDownloads: true });
  const page = await ctx.newPage();
  const errors = []; page.on('pageerror', e => errors.push(String(e)));
  await page.goto('file:///' + path.resolve(dir, 'index.html').replace(/\\/g, '/'));
  await page.fill('#rater', 'tester'); await page.click('#start');
  const out = { mode, videosOnFirstCard: await page.locator('video').count() };
  await page.waitForFunction(() => [...document.querySelectorAll('video')].every(v => v.readyState >= 1), null, { timeout: 15000 });
  out.durations = await page.evaluate(() => [...document.querySelectorAll('video')].map(v => +v.duration.toFixed(1)));
  for (let i = 0; i < n; i++) {
    if (mode === 'clips') { await page.check('input[name=o][value="' + (3 + (i % 4)) + '"]'); await page.check('[data-q=send]'); }
    else await page.check('input[name=c][value="' + ['left', 'right', 'tie'][i % 3] + '"]');
    if (i < n - 1) await page.click('#next');
  }
  const [dl] = await Promise.all([page.waitForEvent('download'), page.click('#export')]);
  const file = path.join(dir, 'exported_' + mode + '.json'); await dl.saveAs(file);
  const j = JSON.parse(fs.readFileSync(file, 'utf8'));
  out.rater = j.rater; out.items = (j.ratings || j.choices).length; out.pageErrors = errors;
  out.session = j.session;
  // isolation: a second rater opening the same session in the same browser must see nothing from the first
  const p2 = await ctx.newPage(); await p2.goto('file:///' + path.resolve(dir, 'index.html').replace(/\\/g, '/'));
  await p2.fill('#rater', 'second rater'); await p2.click('#start');
  out.secondRaterSeesPrefilled = await p2.locator(mode === 'clips' ? 'input[name=o]:checked' : 'input[name=c]:checked').count();
  // and the first rater, returning, gets their own answers back
  const p3 = await ctx.newPage(); await p3.goto('file:///' + path.resolve(dir, 'index.html').replace(/\\/g, '/'));
  await p3.fill('#rater', 'tester'); await p3.click('#start');
  out.firstRaterRestored = await p3.locator(mode === 'clips' ? 'input[name=o]:checked' : 'input[name=c]:checked').count();
  console.log(JSON.stringify(out)); await browser.close();
})().catch(e => { console.error('FAIL', e.message); process.exit(1); });
