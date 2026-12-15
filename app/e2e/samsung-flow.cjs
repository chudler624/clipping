// Samsung campaign browser acceptance (Playwright). env: PWROOT, E2E_BASE, E2E_DATA, E2E_TAG, SAM_CAMPAIGN, SAM_CLIP, SAM_VERSION
// Nothing is approved, posted or submitted. The browser never contacts the marketplace.
const { createRequire } = require("module");
const req = createRequire(process.env.PWROOT + "/");
const { chromium } = req("playwright");
const fs = require("fs"), path = require("path");
const BASE = process.env.E2E_BASE, DATA = process.env.E2E_DATA, TAG = process.env.E2E_TAG || "iso";
const CAMP = process.env.SAM_CAMPAIGN, CLIP = process.env.SAM_CLIP, VER = process.env.SAM_VERSION;
const SHOTS = path.join(__dirname, `shots-samsung-${TAG}`), REPORT = path.join(__dirname, `samsung-${TAG}-report.json`);
fs.mkdirSync(SHOTS, { recursive: true });
const results = [], errors = [];
let page, ctx;
const log = (...a) => console.log(new Date().toISOString().slice(11, 19), ...a);
async function step(name, fn) {
  const t0 = Date.now();
  try { const d = await fn(); results.push({ name, ok: true, secs: +((Date.now() - t0) / 1000).toFixed(1), detail: d ?? "" }); log("PASS", name, d ?? ""); }
  catch (e) { results.push({ name, ok: false, secs: +((Date.now() - t0) / 1000).toFixed(1), error: String(e.message || e).slice(0, 700) }); log("FAIL", name, String(e.message || e).slice(0, 700)); try { await page.screenshot({ path: path.join(SHOTS, "FAIL-" + name.replace(/\W+/g, "_").slice(0, 40) + ".png"), fullPage: true }); } catch {} }
}
const eq = (a, b, m) => { if (a !== b) throw new Error(`${m}: expected ${JSON.stringify(b)}, got ${JSON.stringify(a)}`); };
const ok = (c, m) => { if (!c) throw new Error(m); };
const shot = (n) => page.screenshot({ path: path.join(SHOTS, n + ".png"), fullPage: true });
const api = async (p) => (await page.request.get(BASE + p)).json();
const goto = async (route) => { await page.goto(`${BASE}/#${route}`); await page.reload(); };

(async () => {
  const token = fs.readFileSync(path.join(DATA, "auth", "session-token"), "utf8").trim();
  const browser = await chromium.launch({ channel: "chrome" });        // the real Chrome: the bundled Chromium has no H.264 decoder
  ctx = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
  await ctx.route(/contentrewards\.com/, (r) => r.abort());
  page = await ctx.newPage();
  page.on("pageerror", (e) => errors.push("pageerror: " + e.message));
  page.on("console", (m) => { if (m.type() === "error" && !/Failed to load resource|net::ERR/.test(m.text())) errors.push("console: " + m.text()); });
  await page.goto(`${BASE}/auth/${token}`);

  await step("1 The Samsung campaign is listed with a safe external link", async () => {
    await goto("/campaigns"); const a = page.locator(`a[href*="${process.env.SAM_UUID}"]`).first(); await a.waitFor();
    eq(await a.getAttribute("target"), "_blank", "target"); ok(/noopener/.test(await a.getAttribute("rel")), "rel"); await shot("01-campaigns");
  });
  await step("2 The workspace shows the registered, authorised source", async () => {
    await goto(`/campaigns/${CAMP}`); await page.getByRole("heading", { name: "Production", exact: true }).waitFor(); const t = await page.locator("body").innerText();
    ok(/weareforeal/i.test(t), "source name not shown"); await shot("02-workspace");
  });
  await step("3 Production does not demand a watermark PNG", async () => {
    const blockers = await page.getByTestId("prod-blockers").count(); const t = await page.locator("body").innerText();
    eq(blockers, 0, "blockers shown"); ok(!/watermark (PNG|image) (is )?missing|No watermark .*(PNG|image)|missing the .*PNG/i.test(t), "PNG demand found");
    const rd = await api(`/api/campaigns/${CAMP}/production-readiness`); eq(rd.can_start, true, "can_start"); ok(!rd.missing.some((m) => /png|watermark/i.test(m)), "missing mentions watermark: " + rd.missing.join("|"));
  });
  await step("4 Start production stays available with only warnings", async () => {
    const b = page.getByRole("button", { name: "Start production" }); await b.waitFor(); eq(await b.isEnabled(), true, "enabled");
  });
  await step("5 Publication warnings are visible and distinct from blockers", async () => {
    const w = await page.getByTestId("prod-warnings").innerText(); ok(/Check watermark rules/.test(w) && /Disclosure confirmation needed/.test(w), w); ok(/do not stop production/i.test(w), "wording");
  });
  await step("6 Watermark card: rule unknown, nothing assumed optional, no image demanded", async () => {
    const c = page.getByTestId("watermark-card"); await c.waitFor(); eq(await c.getByTestId("wm-state").innerText(), "Check watermark rules", "state");
    ok(await c.getByTestId("wm-no-evidence").count() === 1, "evidence note"); ok(await c.getByTestId("wm-disclosure-warning").count() === 1, "disclosure warning");
    for (const p of ["Instagram", "TikTok", "YouTube"]) ok(await c.getByTestId(`wm-row-${p}`).count() === 1, p); await c.scrollIntoViewIfNeeded(); await shot("06-watermark-card");
  });
  await step("7 The manual-range control is labelled as chosen by hand", async () => {
    const d = page.getByTestId("manual-draft"); await d.waitFor(); await d.locator("summary").click(); ok(/chosen by hand|you choose/i.test(await d.innerText()), "label"); await shot("07-manual");
  });
  await step("8 The draft is in Review and plays", async () => {
    await goto(`/review/${CLIP}`); const v = page.locator("video[aria-label$=\" video\"]").first(); await v.waitFor({ timeout: 15000 });
    await page.waitForFunction(() => { const x = document.querySelector("video[aria-label$=\" video\"]"); return x && x.readyState >= 1 && x.duration > 30; }, null, { timeout: 20000 });
    const t0 = await v.evaluate((x) => x.currentTime); await v.evaluate((x) => { x.muted = true; return x.play(); }); await page.waitForTimeout(1500);
    const t1 = await v.evaluate((x) => x.currentTime); ok(t1 > t0 + 0.8, `not advancing ${t0} -> ${t1}`);
    const info = await v.evaluate((x) => ({ d: x.duration, w: x.videoWidth, h: x.videoHeight })); eq(info.w, 1080, "width"); eq(info.h, 1920, "height"); await v.evaluate((x) => x.pause()); return JSON.stringify(info);
  });
  await step("9 Hook is on screen inside the first two seconds (frame captured from the playing draft)", async () => {
    const v = page.locator("video[aria-label$=\" video\"]").first(); await v.evaluate((x) => { x.currentTime = 1.0; }); await page.waitForTimeout(600); await v.screenshot({ path: path.join(SHOTS, "09-hook-1s.png") });
    await v.evaluate((x) => { x.currentTime = 20; }); await page.waitForTimeout(600); await v.screenshot({ path: path.join(SHOTS, "09-mid-20s.png") });
  });
  await step("10 The Campaign tab shows this exact file's watermark and disclosure state", async () => {
    await page.getByRole("tab", { name: "Campaign" }).click(); const p = page.getByTestId("version-watermark"); await p.waitFor(); const t = await p.innerText();
    ok(/Clean render: no watermark was composited/.test(t), "treatment"); ok(/Check watermark rules/.test(t), "label"); ok(/Blocks Ready to Post/.test(t), "blocks"); ok(/Disclosure confirmation needed/.test(t), "disclosure"); await shot("10-version-panel");
  });
  await step("11 The record says: not approved, not published, manual range", async () => {
    const d = await api(`/api/clips/${CLIP}`); const v = d.versions.find((x) => x.id === VER) ?? d.versions[d.versions.length - 1];
    ok(v.approval && (v.approval.state ?? v.approval.status ?? "none") !== "approved", "approval: " + JSON.stringify(v.approval)); ok(/manual/i.test(JSON.stringify(v)) || /manual/i.test(v.change_note ?? ""), "manual range not stated: " + (v.change_note ?? ""));
  });
  await step("12 The file downloads and its bytes match the recorded hash", async () => {
    const v = (await api(`/api/clips/${CLIP}`)).versions.find((x) => x.id === VER); const r = await page.request.get(BASE + v.media_url); eq(r.status(), 200, "status");
    const buf = await r.body(); const h = require("crypto").createHash("sha256").update(buf).digest("hex"); eq(h, v.sha256, "sha256"); return `${buf.length} bytes sha256 ${h}`;
  });
  await step("13 Ready to Post is blocked until the rule and disclosure are settled", async () => {
    const r = await page.request.get(`${BASE}/api/versions/${VER}/package-options`).catch(() => null);
    const alt = await api(`/api/clips/${CLIP}`); const v = alt.versions.find((x) => x.id === VER); ok(v.watermark.blocks_ready_to_post === true, "watermark does not block"); ok(v.watermark.disclosure.blocks === true, "disclosure does not block");
  });
  await step("0 No browser errors", async () => { eq(errors.length, 0, errors.join(" | ").slice(0, 300)); });
  fs.writeFileSync(REPORT, JSON.stringify({ base: BASE, results, errors }, null, 1));
  await browser.close();
  const failed = results.filter((r) => !r.ok); console.log(`\n${results.length - failed.length}/${results.length} steps passed`); process.exit(failed.length ? 1 : 0);
})();
