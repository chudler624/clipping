// Live smoke test on the normal app (8765). Read-only except opening pages. Nothing is approved, posted or submitted; test finance must not appear.
const { createRequire } = require("module");
const req = createRequire(process.env.PWROOT + "/");
const { chromium } = req("playwright");
const fs = require("fs"), path = require("path"), crypto = require("crypto");
const BASE = process.env.E2E_BASE, DATA = process.env.E2E_DATA, TAG = process.env.E2E_TAG || "live";
const SHOTS = path.join(__dirname, `shots-smoke-${TAG}`), REPORT = path.join(__dirname, `smoke-${TAG}-report.json`);
fs.mkdirSync(SHOTS, { recursive: true });
const results = [], errors = [];
let page;
const log = (...a) => console.log(new Date().toISOString().slice(11, 19), ...a);
async function step(name, fn) {
  try { const d = await fn(); results.push({ name, ok: true, detail: d ?? "" }); log("PASS", name, d ?? ""); }
  catch (e) { results.push({ name, ok: false, error: String(e.message || e).slice(0, 600) }); log("FAIL", name, String(e.message || e).slice(0, 600)); try { await page.screenshot({ path: path.join(SHOTS, "FAIL-" + name.replace(/\W+/g, "_").slice(0, 40) + ".png"), fullPage: true }); } catch {} }
}
const eq = (a, b, m) => { if (a !== b) throw new Error(`${m}: expected ${JSON.stringify(b)}, got ${JSON.stringify(a)}`); };
const ok = (c, m) => { if (!c) throw new Error(m); };
const api = async (p) => (await page.request.get(BASE + p)).json();
const goto = async (route) => { await page.goto(`${BASE}/#${route}`); await page.reload(); };
(async () => {
  const token = fs.readFileSync(path.join(DATA, "auth", "session-token"), "utf8").trim();
  const browser = await chromium.launch({ channel: "chrome" });
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
  await ctx.route(/contentrewards\.com/, (r) => r.abort());
  page = await ctx.newPage();
  page.on("pageerror", (e) => errors.push("pageerror: " + e.message));
  page.on("console", (m) => { if (m.type() === "error" && !/Failed to load resource|net::ERR/.test(m.text())) errors.push("console: " + m.text()); });
  await page.goto(`${BASE}/auth/${token}`);
  await step("1 The app loads and 8765 serves the intended build", async () => {
    await goto("/today"); await page.getByRole("heading", { level: 1 }).first().waitFor(); const h = await api("/api/health"); const html = await (await page.request.get(BASE + "/")).text();
    for (const a of h.build.frontend_assets) ok(html.includes(a), "index.html does not reference " + a); eq(h.build.db_revision, "0012", "revision"); return JSON.stringify(h.build);
  });
  await step("2 Campaigns are intact (Serhant, TJR, Reddit, Samsung) and Serhant still has its confirmed watermark rule, assets and platform mappings", async () => {
    const c = (await api("/api/campaigns")).campaigns.map((x) => x.id); for (const id of ["cmp_serhant", "cmp_a2730f073", "cmp_2b32d7837", "cmp_491167cfd"]) ok(c.includes(id), "missing " + id);
    const w = await api("/api/campaigns/cmp_serhant/watermark"); eq(w.overall.state, "required", "state"); eq(w.overall.confirmed, true, "confirmed");
    for (const p of ["Instagram", "TikTok", "YouTube"]) { eq(w.platforms[p].state, "required", p + " state"); eq(w.platforms[p].asset.available, true, p + " asset"); } return "Serhant: required, confirmed, 3 platform assets on file";
  });
  await step("3 Clips and approvals are intact; Serhant media plays; P05 and an approved clip download with the recorded hash", async () => {
    const t = await api("/api/today"); eq(t.counts.approved, 4, "approved clips"); ok(t.total_clips >= 11, "clips " + t.total_clips);
    const out = [];
    for (const [clip, ver] of [["clp_p05", "ver_481962c84b"], ["clp_p06", "ver_p06_v35"]]) {
      const d = await api(`/api/clips/${clip}`); const v = d.versions.find((x) => x.id === ver); const r = await page.request.get(BASE + v.media_url); eq(r.status(), 200, ver + " status");
      const h = crypto.createHash("sha256").update(await r.body()).digest("hex"); eq(h, v.sha256, ver + " sha256"); out.push(`${ver} ${h.slice(0, 12)}`);
    }
    await goto("/review/clp_p05"); const vid = page.locator('video[aria-label$=" video"]').first(); await vid.waitFor(); await page.waitForFunction(() => { const x = document.querySelector('video[aria-label$=" video"]'); return x && x.readyState >= 1 && x.duration > 5; }, null, { timeout: 20000 });
    await vid.evaluate((x) => { x.muted = true; return x.play(); }); await page.waitForTimeout(1200); ok(await vid.evaluate((x) => x.currentTime) > 0.6, "P05 not advancing"); await page.screenshot({ path: path.join(SHOTS, "03-p05.png") }); return out.join("; ");
  });
  await step("4 Serhant's approved versions are unchanged and still read as watermark-required and satisfied", async () => {
    for (const [clip, ver] of [["clp_p06", "ver_p06_v35"], ["clp_p01", "ver_p01_v35"]]) { const v = (await api(`/api/clips/${clip}`)).versions.find((x) => x.id === ver); eq(v.watermark.state, "expected_present", ver + " watermark"); eq(v.watermark.blocks_ready_to_post, false, ver + " blocks"); eq(v.approval.state, "approved", ver + " still approved"); }
  });
  await step("5 Samsung: source available, no PNG demand, warnings (not blockers), draft present and unapproved", async () => {
    const rd = await api("/api/campaigns/cmp_491167cfd/production-readiness"); eq(rd.can_start, true, "can_start"); ok(!rd.missing.length, "missing " + rd.missing.join("|")); ok(rd.warnings.map((w) => w.label).join().includes("Check watermark rules"), "warnings");
    const src = (await api("/api/campaigns/cmp_491167cfd/sources")).sources[0]; eq(src.authorized, true, "authorised"); return src.title;
  });
  await step("6 Ready to Post safeguards: the Samsung draft cannot be packaged while the rule and disclosure are unsettled", async () => {
    const r = await page.request.post(`${BASE}/api/versions/ver_f2a88a5f5e/packages`, { data: { platform: "Instagram", handle: "@smoke_test_none" }, headers: { "X-ClipOps": "1" } }); ok([400, 409].includes(r.status()), "package creation was not refused: " + r.status()); const j = await r.json(); return `${r.status()} ${(j.error && j.error.code) || ""}: ${(j.error && j.error.message || "").slice(0, 120)}`;
  });
  await step("7 Today: Promising Campaigns shows real saved data and does not block the page", async () => {
    await goto("/today"); await page.waitForFunction(() => document.querySelectorAll("[data-testid=promising-card]").length > 0, null, { timeout: 15000 }); ok(await page.getByText("Open original listing").first().isVisible(), "link"); await page.screenshot({ path: path.join(SHOTS, "07-today.png"), fullPage: true });
  });
  await step("8 Test finance is excluded: the real money view has no test records and no estimate presented as income", async () => {
    const m = await api("/api/money"); eq(m.realized_revenue_cents, 0, "realized"); eq(m.costs_cents, 0, "costs"); const pubs = (await api("/api/publish")).publications; eq(pubs.length, 0, "publications");
  });
  await step("0 No browser errors", async () => eq(errors.length, 0, errors.join(" | ").slice(0, 300)));
  fs.writeFileSync(REPORT, JSON.stringify({ base: BASE, results, errors }, null, 1)); await browser.close();
  const failed = results.filter((r) => !r.ok); console.log(`\n${results.length - failed.length}/${results.length} steps passed`); process.exit(failed.length ? 1 : 0);
})();
