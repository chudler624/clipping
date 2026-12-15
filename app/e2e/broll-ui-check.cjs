// Read-only: the Story tab of the clean version shows what the app decided about B-roll (8765). Does not click Find B-roll, approve or post.
const { createRequire } = require("module"); const req = createRequire(process.env.PWROOT + "/"); const { chromium } = req("playwright");
const fs = require("fs"), path = require("path");
(async () => {
  const B = "http://127.0.0.1:8765", out = {};
  const b = await chromium.launch(); const page = await (await b.newContext({ viewport: { width: 1500, height: 1000 } })).newPage();
  const errs = []; page.on("console", (m) => { if (m.type() === "error") errs.push(m.text()); }); page.on("pageerror", (e) => errs.push(String(e)));
  await page.goto(B + "/auth/" + fs.readFileSync(process.env.E2E_DATA + "/auth/session-token", "utf8").trim());
  for (const code of ["P03", "P05"]) {
    const cl = (await (await page.request.get(B + "/api/clips")).json()).clips.find((c) => c.code === code);
    await page.goto(B + "/#/review/" + cl.id); await page.reload(); await page.waitForSelector(".vhead .vers button");
    await page.locator(".vhead .vers").first().locator("button").nth(0).click();
    await page.getByRole("tab", { name: /Story/ }).click().catch(async () => { await page.getByText(/^Story/).first().click(); });
    await page.waitForSelector("[aria-label='B-roll decisions']", { timeout: 15000 });
    const txt = await page.locator("[aria-label='B-roll decisions']").innerText();
    out[code] = { has_find_button: await page.getByRole("button", { name: "Find B-roll" }).count(), skips: (txt.match(/Left as the clean shot/g) || []).length, text: txt.slice(0, 900) };
    await page.screenshot({ path: path.join(__dirname, `shots-owner-r2/broll-${code}.png`) });
  }
  out.console_errors = errs; console.log(JSON.stringify(out, null, 1)); await b.close();
})();
