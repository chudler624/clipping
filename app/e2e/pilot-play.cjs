// Plays clips through the real Review Studio and screenshots them. Read-only: nothing is approved, revised or posted.
// env: PWROOT (global node_modules), E2E_BASE, E2E_DATA, CLIPS (comma-separated clip ids), TAG
const { createRequire } = require("module");
const req = createRequire(process.env.PWROOT + "/");
const { chromium } = req("playwright");
const fs = require("fs"), path = require("path");
const BASE = process.env.E2E_BASE, DATA = process.env.E2E_DATA, TAG = process.env.TAG || "play";
const SHOTS = path.join(__dirname, `shots-${TAG}`); fs.mkdirSync(SHOTS, { recursive: true });
(async () => {
  const token = fs.readFileSync(path.join(DATA, "auth", "session-token"), "utf8").trim();
  const browser = await chromium.launch({ channel: "chrome" });
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
  const page = await ctx.newPage(); const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto(`${BASE}/auth/${token}`);
  const out = [];
  for (const id of (process.env.CLIPS || "").split(",").filter(Boolean)) {
    await page.goto(`${BASE}/#/review/${id}`); await page.reload();
    const vid = page.locator('video[aria-label$=" video"]').first(); await vid.waitFor({ timeout: 20000 });
    await page.waitForFunction(() => { const x = document.querySelector('video[aria-label$=" video"]'); return x && x.readyState >= 2 && x.duration > 3; }, null, { timeout: 30000 });
    await vid.evaluate((x) => { x.muted = true; return x.play(); }); await page.waitForTimeout(1500);
    const t = await vid.evaluate((x) => ({ t: x.currentTime, d: x.duration, w: x.videoWidth, h: x.videoHeight, err: x.error && x.error.code }));
    await page.screenshot({ path: path.join(SHOTS, `${id}.png`) });
    out.push({ clip: id, ...t, playing: t.t > 0.8 && !t.err });
  }
  console.log(JSON.stringify({ results: out, errors }, null, 1));
  await browser.close();
  process.exit(out.every((o) => o.playing) && !errors.length ? 0 : 1);
})();
