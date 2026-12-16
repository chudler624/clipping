// Browser check of the pilot UI on an isolated instance: production form (Claude/local choice, sharing gate), waiting card with Copy, Origin tab, Headlines labels, private download. Read-only except the clipboard copy.
// env: PWROOT, E2E_BASE, E2E_DATA, CAMPAIGN, CLIP (a Claude-made clip id), AWAITING_RUN (optional: a run id in awaiting_editorial)
const { createRequire } = require("module");
const req = createRequire(process.env.PWROOT + "/");
const { chromium } = req("playwright");
const fs = require("fs"), path = require("path"), crypto = require("crypto");
const BASE = process.env.E2E_BASE, DATA = process.env.E2E_DATA, TAG = process.env.TAG || "ui";
const SHOTS = path.join(__dirname, `shots-${TAG}`); fs.mkdirSync(SHOTS, { recursive: true });
const results = []; let page;
const log = (...a) => console.log(...a);
async function step(name, fn) { try { const d = await fn(); results.push({ name, ok: true }); log("PASS", name, d ?? ""); } catch (e) { results.push({ name, ok: false }); log("FAIL", name, String(e.message || e).slice(0, 400)); try { await page.screenshot({ path: path.join(SHOTS, "FAIL-" + name.replace(/\W+/g, "_").slice(0, 40) + ".png") }); } catch {} } }
const ok = (c, m) => { if (!c) throw new Error(m); };
(async () => {
  const token = fs.readFileSync(path.join(DATA, "auth", "session-token"), "utf8").trim();
  const browser = await chromium.launch({ channel: "chrome" });
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 1100 }, permissions: ["clipboard-read", "clipboard-write"] });
  page = await ctx.newPage(); const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto(`${BASE}/auth/${token}`);
  await step("1 production form offers Claude and Local, Claude by default, and blocks Start until sharing is confirmed with a reason", async () => {
    await page.goto(`${BASE}/#/campaigns/${process.env.CAMPAIGN}`); await page.reload();
    const box = page.getByTestId("editorial-choice"); await box.waitFor({ timeout: 20000 });
    ok(await box.getByRole("radio").first().isChecked(), "Claude not the default");
    const start = page.getByRole("button", { name: "Start production" });
    ok(await start.isDisabled(), "Start enabled without confirmation");
    await box.getByRole("checkbox").check(); ok(await start.isDisabled(), "Start enabled with no reason");
    await page.locator("#p-basis").fill("CC BY 4.0 private test"); ok(!(await start.isDisabled()), "Start still disabled");
    await box.getByText("Local models only").click(); ok(!(await start.isDisabled()), "local should not need sharing");
    await page.screenshot({ path: path.join(SHOTS, "01-form.png"), fullPage: true });
    ok((await page.locator("body").innerText()).includes("Business & Tech"), "brand note missing");
  });
  if (process.env.AWAITING_RUN) await step("2 waiting card shows the exact command with a working Copy button", async () => {
    await page.goto(`${BASE}/#/campaigns/${process.env.CAMPAIGN}`); await page.reload();
    const cmd = page.getByTestId("editorial-command"); await cmd.waitFor({ timeout: 20000 });
    const text = (await cmd.innerText()).trim(); ok(text.startsWith("/clip-editorial-run " + process.env.AWAITING_RUN), "command: " + text);
    await page.getByRole("button", { name: "Copy command" }).click(); await page.waitForTimeout(300);
    const clip = await page.evaluate(() => navigator.clipboard.readText()); ok(clip === text, "clipboard differs: " + clip);
    ok(await page.getByRole("button", { name: /Use local models instead/ }).isVisible(), "no explicit local option");
    await page.screenshot({ path: path.join(SHOTS, "02-awaiting.png"), fullPage: true }); return text;
  });
  await step("3 Review: Origin tab shows Claude provenance and honest recommendation statuses", async () => {
    await page.goto(`${BASE}/#/review/${process.env.CLIP}`); await page.reload();
    await page.getByRole("tab", { name: "Origin" }).click();
    const prov = page.getByLabel("How this clip was made"); await prov.waitFor({ timeout: 20000 });
    const t = await prov.innerText(); ok(/Claude/.test(t) && /declared by the session/.test(t), "provenance text: " + t.slice(0, 300));
    const rec = page.getByLabel("Claude's recommendations"); await rec.waitFor();
    const r = await rec.innerText(); ok(/Applied in this render/.test(r) && /Awaiting your action/.test(r), "statuses: " + r.slice(0, 300));
    await page.screenshot({ path: path.join(SHOTS, "03-origin.png") });
  });
  await step("4 Headlines tab shows Claude's favorite label and the model", async () => {
    await page.getByRole("tab", { name: "Headlines" }).click(); await page.waitForTimeout(500);
    const t = await page.locator(".inspector").innerText(); ok(/Claude's favorite|AI pick/.test(t), "no pick tag");
    await page.screenshot({ path: path.join(SHOTS, "04-headlines.png") });
  });
  await step("5 Private download is hash-checked and clearly not for posting", async () => {
    const link = page.getByTestId("private-download"); await link.waitFor();
    const href = await link.getAttribute("href"); const r = await page.request.get(BASE + href);
    ok(r.status() === 200, "status " + r.status()); ok(/PRIVATE-NOT-FOR-POSTING/.test(r.headers()["content-disposition"]), "name");
    const h = crypto.createHash("sha256").update(await r.body()).digest("hex"); ok(h === r.headers()["x-content-sha256"], "hash mismatch"); return h.slice(0, 16);
  });
  console.log(JSON.stringify({ errors }));
  await browser.close();
  process.exit(results.every((r) => r.ok) && !errors.length ? 0 : 1);
})();
