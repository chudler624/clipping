const { createRequire } = require("module"); const path = require("path"); const { pathToFileURL } = require("url");
const req = createRequire(path.join(process.env.APPDATA, "npm", "node_modules") + path.sep); const { chromium } = req("playwright");
(async () => {
  const b = await chromium.launch({ channel: "chrome" });
  for (const pg of ["index.html", "v2.html"]) {
    const p = await b.newPage({ viewport: { width: 1600, height: 1000 } });
    await p.goto(pathToFileURL(path.resolve("runs-poc/REVIEW/" + pg)).href);
    await p.evaluate(() => Promise.all([...document.querySelectorAll("video")].map(v => new Promise(r => { if (v.readyState >= 1) r(); else { v.onloadedmetadata = r; v.onerror = r; } }))));
    const info = await p.evaluate(() => [...document.querySelectorAll("video")].map(v => ({ src: v.src.split("/").pop(), d: Math.round(v.duration * 10) / 10, w: v.videoWidth, h: v.videoHeight, err: v.error && v.error.code })));
    const bad = info.filter(x => x.w !== 1080 || x.h !== 1920 || x.err);
    console.log(pg, info.length, "videos; bad:", JSON.stringify(bad), JSON.stringify(info.map(x => x.src + ":" + x.d)));
    await p.screenshot({ path: "runs-poc/REVIEW/" + pg.replace(".html", "") + "_page.png" });
    await p.close();
  }
  await b.close();
})();
