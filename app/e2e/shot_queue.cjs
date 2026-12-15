const { createRequire } = require("module"); const req = createRequire(process.env.PWROOT + "/"); const { chromium } = req("playwright");
const fs = require("fs");
(async () => { const b = await chromium.launch(); const ctx = await b.newContext({ viewport: { width: 1500, height: 940 } }); const p = await ctx.newPage();
  const tok = fs.readFileSync(process.env.E2E_DATA + "/auth/session-token", "utf8").trim(); const base = "http://127.0.0.1:" + process.env.E2E_PORT;
  await p.goto(base + "/auth/" + tok); await p.goto(base + "/#/review"); await p.waitForSelector(".qi"); await p.waitForTimeout(1500);
  await p.screenshot({ path: "shots-owner/queue-fit.png" }); await b.close(); })();
