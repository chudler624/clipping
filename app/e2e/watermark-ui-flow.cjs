// Watermark rule UI proof on an ISOLATED instance: the owner states a rule, the labels follow, an image is registered, nothing is rendered or approved.
const { createRequire } = require("module"); const req = createRequire(process.env.PWROOT + "/"); const { chromium } = req("playwright");
const fs = require("fs"), path = require("path");
const BASE = process.env.E2E_BASE, DATA = process.env.E2E_DATA, CAMP = process.env.WM_CAMPAIGN, PNG = process.env.WM_PNG;
const SHOTS = path.join(__dirname, "shots-watermark-ui"); fs.mkdirSync(SHOTS, { recursive: true });
const results = [], errors = []; let page;
const log = (...a) => console.log(new Date().toISOString().slice(11, 19), ...a);
async function step(name, fn) { try { const d = await fn(); results.push({ name, ok: true, detail: d ?? "" }); log("PASS", name, d ?? ""); } catch (e) { results.push({ name, ok: false, error: String(e.message || e).slice(0, 500) }); log("FAIL", name, String(e.message || e).slice(0, 500)); try { await page.screenshot({ path: path.join(SHOTS, "FAIL.png"), fullPage: true }); } catch {} } }
const eq = (a, b, m) => { if (a !== b) throw new Error(`${m}: expected ${JSON.stringify(b)}, got ${JSON.stringify(a)}`); };
const ok = (c, m) => { if (!c) throw new Error(m); };
const state = () => page.getByTestId("wm-state").innerText();
async function setRule(def, excerpt) {
  const d = page.getByTestId("watermark-card").locator("details", { hasText: "Set or correct the rule" }); if ((await d.getAttribute("open")) === null) await d.locator("summary").click();
  await page.locator("#wm-def").selectOption(def); await page.locator("#wm-ex").fill(excerpt); await page.locator("#wm-src").fill("test brief wording (isolated instance)");
  await page.getByTestId("wm-save-rule").click(); await page.getByText("Rule saved as confirmed by you").waitFor();
}
(async () => {
  const token = fs.readFileSync(path.join(DATA, "auth", "session-token"), "utf8").trim();
  const browser = await chromium.launch(); const ctx = await browser.newContext({ viewport: { width: 1440, height: 1000 } }); await ctx.route(/contentrewards\.com/, (r) => r.abort());
  page = await ctx.newPage(); page.on("pageerror", (e) => errors.push(e.message)); page.on("console", (m) => { if (m.type() === "error" && !/Failed to load resource|net::ERR/.test(m.text())) errors.push(m.text()); });
  await page.goto(`${BASE}/auth/${token}`); await page.goto(`${BASE}/#/campaigns/${CAMP}`); await page.reload(); await page.getByTestId("watermark-card").waitFor();
  await step("1 Nothing recorded: 'Check watermark rules', no evidence, not treated as optional", async () => { eq(await state(), "Check watermark rules", "label"); ok(await page.getByTestId("wm-no-evidence").count() === 1, "evidence note"); await page.getByTestId("watermark-card").screenshot({ path: path.join(SHOTS, "1-unknown.png") }); });
  await step("2 Owner states 'optional': label 'Watermark optional', quoted source shown as confirmed by you", async () => { await setRule("optional", "Watermarks are not required for this campaign."); await page.waitForFunction(() => document.querySelector("[data-testid=wm-state]").textContent === "Watermark optional"); const ev = await page.getByTestId("wm-evidence").first().innerText(); ok(/Watermarks are not required/.test(ev) && /confirmed by you/.test(ev), ev); });
  await step("3 Optional: production shows no watermark warning", async () => { const rd = await (await page.request.get(`${BASE}/api/campaigns/${CAMP}/production-readiness`)).json(); ok(!rd.warnings.some((w) => w.id.startsWith("watermark")), "warning shown: " + JSON.stringify(rd.warnings)); });
  await step("4 Owner states 'prohibited': 'No watermark permitted'", async () => { await setRule("prohibited", "No logos or watermarks may appear on the clip."); await page.waitForFunction(() => document.querySelector("[data-testid=wm-state]").textContent === "No watermark permitted"); await page.getByTestId("watermark-card").screenshot({ path: path.join(SHOTS, "4-prohibited.png") }); });
  await step("5 Owner states 'required' with no image: 'Watermark needed' and a production warning (not a blocker)", async () => { await setRule("required", "Every clip must carry the campaign watermark."); await page.waitForFunction(() => document.querySelector("[data-testid=wm-state]").textContent === "Watermark needed"); const rd = await (await page.request.get(`${BASE}/api/campaigns/${CAMP}/production-readiness`)).json(); ok(rd.warnings.some((w) => w.id === "watermark.needed"), "no warning"); ok(!rd.missing.some((m) => /watermark|png/i.test(m)), "blocker: " + rd.missing.join("|")); });
  await step("6 Registering an image for Instagram turns that row into 'Watermark required — asset available'", async () => { const d = page.getByTestId("watermark-card").locator("details", { hasText: "Register a watermark image" }); await d.locator("summary").click(); await page.locator("#wm-ap").selectOption("Instagram"); await page.locator("#wm-path").fill(PNG); await d.getByRole("button", { name: "Register image" }).click(); await page.getByText("Image registered.").waitFor(); await page.waitForFunction(() => document.querySelector("[data-testid=wm-state]").textContent === "Watermark required — asset available"); await page.getByTestId("watermark-card").screenshot({ path: path.join(SHOTS, "6-required-asset.png") }); });
  await step("7 A relative or non-PNG path is refused with a plain message", async () => { await page.locator("#wm-path").fill("not-a-real-file.txt"); await page.getByRole("button", { name: "Register image" }).click(); await page.getByRole("alert").first().waitFor(); });
  await step("0 No browser errors", async () => eq(errors.length, 0, errors.join(" | ").slice(0, 300)));
  fs.writeFileSync(path.join(__dirname, "watermark-ui-report.json"), JSON.stringify({ base: BASE, results, errors }, null, 1)); await browser.close();
  const failed = results.filter((r) => !r.ok); console.log(`\n${results.length - failed.length}/${results.length} steps passed`); process.exit(failed.length ? 1 : 0);
})();
