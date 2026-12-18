// Render a motion-graphics page to a transparent video (PNG-in-MOV, RGBA, lossless) frame by frame.
//   node render.cjs <workdir containing page.html, runtime.js, spec.js> <out.mov> <fps> <duration_s> [--still t1,t2 --still-dir DIR]
// Uses the globally installed Playwright (PWROOT = npm global node_modules) and its headless Chromium. No network:
// every request that is not file:// is aborted, and the run fails if any image did not load.
const { createRequire } = require("module");
const path = require("path");
const fs = require("fs");
const { spawn } = require("child_process");
const { pathToFileURL } = require("url");

const PWROOT = process.env.PWROOT || path.join(process.env.APPDATA || "", "npm", "node_modules");
const req = createRequire(PWROOT + path.sep);
const { chromium } = req("playwright");

(async () => {
  const [work, out, fpsArg, durArg, ...rest] = process.argv.slice(2);
  const fps = Number(fpsArg), dur = Number(durArg);
  const stillIdx = rest.indexOf("--still");
  const stills = stillIdx >= 0 ? rest[stillIdx + 1].split(",").map(Number) : null;
  const stillDir = stills ? rest[rest.indexOf("--still-dir") + 1] : null;
  const browser = await chromium.launch({ headless: true });
  const page = await browser.newPage({ viewport: { width: 1080, height: 1920 }, deviceScaleFactor: 1 });
  let blocked = 0;
  await page.route("**/*", r => (r.request().url().startsWith("file:") ? r.continue() : (blocked++, r.abort())));
  await page.goto(pathToFileURL(path.join(work, "page.html")).href);
  const ready = await page.evaluate(() => window.__ready);
  if (!ready.ok) { console.error("assets failed to load:", ready.bad); process.exit(2); }
  const cdp = await page.context().newCDPSession(page);
  await cdp.send("Emulation.setDefaultBackgroundColorOverride", { color: { r: 0, g: 0, b: 0, a: 0 } });
  const shot = async () => Buffer.from((await cdp.send("Page.captureScreenshot", { format: "png", optimizeForSpeed: true, captureBeyondViewport: false })).data, "base64");

  if (stills) {
    fs.mkdirSync(stillDir, { recursive: true });
    for (const t of stills) { await page.evaluate(t => window.MG.seek(t), t); fs.writeFileSync(path.join(stillDir, `still_${t.toFixed(2)}.png`), await shot()); }
    await browser.close(); console.log(JSON.stringify({ stills: stills.length, blocked })); return;
  }
  const n = Math.round(dur * fps);
  const ff = spawn("ffmpeg", ["-v", "error", "-y", "-f", "image2pipe", "-framerate", String(fps), "-c:v", "png", "-i", "-",
    "-c:v", "png", "-pix_fmt", "rgba", out], { stdio: ["pipe", "inherit", "inherit"] });
  const t0 = Date.now();
  for (let i = 0; i < n; i++) {
    await page.evaluate(t => window.MG.seek(t), i / fps);
    const buf = await shot();
    if (!ff.stdin.write(buf)) await new Promise(r => ff.stdin.once("drain", r));
    if (i % 150 === 0) process.stderr.write(`frame ${i}/${n}\n`);
  }
  ff.stdin.end();
  const code = await new Promise(r => ff.on("close", r));
  await browser.close();
  console.log(JSON.stringify({ frames: n, fps, seconds: (Date.now() - t0) / 1000, ffmpeg_exit: code, blocked_requests: blocked }));
  process.exit(code === 0 ? 0 : 3);
})().catch(e => { console.error(e); process.exit(1); });
