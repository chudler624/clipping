// Quick visual inspection of a running instance: node look.cjs <port> <dataDir> <outPrefix> [route]
const { createRequire } = require("module");
const req = createRequire(process.env.PWROOT + "/");
const { chromium } = req("playwright");
const fs = require("fs");
(async () => {
  const [port, dataDir, prefix, route = "/review"] = process.argv.slice(2);
  const token = fs.readFileSync(dataDir + "/auth/session-token", "utf8").trim();
  const b = await chromium.launch();
  const ctx = await b.newContext({ viewport: { width: 1440, height: 900 } });
  const page = await ctx.newPage();
  const errs = [];
  page.on("pageerror", (e) => errs.push("pageerror: " + e.message));
  page.on("console", (m) => { if (m.type() === "error") errs.push("console: " + m.text()); });
  await page.goto(`http://127.0.0.1:${port}/auth/${token}`);
  await page.goto(`http://127.0.0.1:${port}/#${route}`);
  await page.waitForTimeout(4500);
  await page.screenshot({ path: `${prefix}.png` });
  console.log("errors:", errs);
  await b.close();
})();
