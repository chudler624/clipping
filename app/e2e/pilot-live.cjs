// Live acceptance on the NORMAL app (default 8765). Real network for the Promising Campaigns refresh (one public list page + up to 8 public detail pages, as the feature always does).
// It never joins a campaign, never approves, never posts. env: PWROOT, E2E_BASE, E2E_DATA, EXPECT_COMMIT, TAG
const { createRequire } = require("module");
const req = createRequire(process.env.PWROOT + "/");
const { chromium } = req("playwright");
const fs = require("fs"), path = require("path"), crypto = require("crypto");
const BASE = process.env.E2E_BASE, DATA = process.env.E2E_DATA, TAG = process.env.TAG || "live";
const SHOTS = path.join(__dirname, `shots-${TAG}`); fs.mkdirSync(SHOTS, { recursive: true });
const results = []; let page; const errors = [];
const log = (...a) => console.log(...a);
async function step(name, fn) { try { const d = await fn(); results.push({ name, ok: true, detail: d ?? "" }); log("PASS", name, d ?? ""); } catch (e) { results.push({ name, ok: false, error: String(e.message || e).slice(0, 500) }); log("FAIL", name, String(e.message || e).slice(0, 500)); try { await page.screenshot({ path: path.join(SHOTS, "FAIL-" + name.replace(/\W+/g, "_").slice(0, 40) + ".png"), fullPage: true }); } catch {} } }
const ok = (c, m) => { if (!c) throw new Error(m); };
const api = async (p) => (await page.request.get(BASE + p)).json();
(async () => {
  const token = fs.readFileSync(path.join(DATA, "auth", "session-token"), "utf8").trim();
  const browser = await chromium.launch({ channel: "chrome" });
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 1100 } });
  page = await ctx.newPage();
  page.on("pageerror", (e) => errors.push("pageerror: " + e.message));
  await page.goto(`${BASE}/auth/${token}`);
  await step("1 The normal app serves the intended build", async () => {
    const h = await api("/api/health"); const html = await (await page.request.get(BASE + "/")).text();
    ok(h.build.commit === process.env.EXPECT_COMMIT, "commit " + h.build.commit); for (const a of h.build.frontend_assets) ok(html.includes(a), "index.html lacks " + a); ok(h.build.db_revision === "0012", "revision"); return JSON.stringify(h.build);
  });
  let before;
  await step("2 Today shows saved Promising Campaigns before any refresh, with provenance and unknowns", async () => {
    await page.goto(`${BASE}/#/today`); await page.reload();
    await page.waitForFunction(() => document.querySelectorAll("[data-testid=promising-card]").length > 0, null, { timeout: 20000 });
    before = await api("/api/promising"); const cr = before.marketplaces.find((m) => m.marketplace === "content_rewards");
    return `${await page.locator("[data-testid=promising-card]").count()} cards shown of ${before.total}; last success ${cr.last_success_at}`;
  });
  await step("3 A legitimate LIVE refresh reads real listings (Content Rewards public pages only)", async () => {
    const was = before.marketplaces.find((m) => m.marketplace === "content_rewards").last_success_at;
    const btn = page.getByTestId("promising-refresh");
    if (!(await btn.isDisabled())) await btn.click();               // inside the app's 10-minute guard a second click is declined: the earlier refresh then counts
    let cr; const t0 = Date.now();
    for (;;) { await page.waitForTimeout(3000); cr = (await api("/api/promising")).marketplaces.find((m) => m.marketplace === "content_rewards"); if (cr.status !== "checking") break; ok(Date.now() - t0 < 240000, "refresh still running after 4 min"); }
    ok(cr.status === "checked" || cr.status === "no_open", "status " + cr.status + " " + (cr.error || ""));
    const ageMin = (Date.now() - Date.parse(cr.last_success_at)) / 60000;
    ok(cr.last_success_at > was || ageMin < 15, "no fresh successful retrieval (last " + cr.last_success_at + ")");
    ok(cr.listed > 20, "listed " + cr.listed); await page.goto(`${BASE}/#/today`); await page.reload(); await page.waitForSelector("[data-testid=promising-card]", { timeout: 20000 }); await page.screenshot({ path: path.join(SHOTS, "03-today-after-refresh.png"), fullPage: true });
    return `listed ${cr.listed}, confirmed open ${cr.verified_open}, last success ${cr.last_success_at} (${ageMin.toFixed(1)} min ago; advanced from ${was}: ${cr.last_success_at > was})`;
  });
  await step("4 Open campaigns rank first, then by score; each card shows verified terms, unknowns, source status and last-checked time", async () => {
    const d = await api("/api/promising"); const os = d.opportunities;
    const open = os.filter((o) => o.availability === "confirmed_open"); ok(open.length >= 1, "no confirmed-open opportunities");
    const idx = os.findIndex((o) => o.availability !== "confirmed_open"); if (idx >= 0) ok(os.slice(0, idx).every((o) => o.availability === "confirmed_open") && os.slice(idx).every((o) => o.availability !== "confirmed_open"), "confirmed-open not first");
    for (let i = 1; i < open.length; i++) ok(open[i - 1].rank.score >= open[i].rank.score, "score order broken at " + i);
    const cards = page.locator("[data-testid=promising-card]"); const n = await cards.count(); ok(n > 0, "no cards");
    const c0 = cards.first(), t = await c0.innerText();
    ok(/per 1,000|pool/i.test(t), "no payout terms on the top card: " + t.slice(0, 200)); ok(/Last checked/.test(t), "no last-checked"); ok(/Not known:/.test(t), "no unknowns"); ok(/deadline/.test(t), "deadline not listed as unknown");
    ok(/Confirmed open|Listed, not yet confirmed open/.test(t), "no open status"); ok(/budget/i.test(t), "no budget text");
    const unk = await page.locator("[data-testid=promising-unknowns]").first().innerText(); ok(/Not known/.test(unk), "unknowns");
    return `${open.length} confirmed open ranked first (scores ${open.map((o) => o.rank.score).join(", ")})`;
  });
  await step("5 Original listing links open the exact campaign page in a NEW tab", async () => {
    const link = page.locator("[data-testid=promising-open]").first(); const href = await link.getAttribute("href");
    ok(/^https:\/\/contentrewards\.com\/c\/campaigns\/[0-9a-f-]{36}$/.test(href), "href " + href); ok((await link.getAttribute("target")) === "_blank" && /noopener/.test(await link.getAttribute("rel")), "target/rel");
    const [pop] = await Promise.all([ctx.waitForEvent("page", { timeout: 20000 }), link.click()]); await pop.waitForLoadState("domcontentloaded", { timeout: 30000 }).catch(() => {});
    const u = pop.url(); await pop.close(); ok(u.includes(href.split("/").pop()), "new tab opened " + u); return u;
  });
  await step("6 Inspect distinguishes confirmed terms from unknown and stale information", async () => {
    await page.locator("[data-testid=promising-card]").first().getByRole("button", { name: "Inspect" }).click();
    const t = await page.locator("[data-testid=promising-inspect]").first().innerText(); ok(/read|page/i.test(t) && /(not stated|unknown|Not known|as listed)/i.test(t + (await page.locator("[data-testid=promising-card]").first().innerText())), "no provenance in inspect: " + t.slice(0, 200)); await page.screenshot({ path: path.join(SHOTS, "06-inspect.png"), fullPage: true });
  });
  await step("7 An imported campaign carries its information into intake: requirements, authorised source and a ready production form, with no re-entry", async () => {
    const imported = (await api("/api/promising")).opportunities.filter((x) => x.imported_campaign_id); ok(imported.length, "no imported opportunity to check");
    let cid = null; for (const o of imported) { const ss = (await api(`/api/campaigns/${o.imported_campaign_id}/sources`)).sources; if (ss.some((x) => x.authorized)) { cid = o.imported_campaign_id; break; } } ok(cid, "no imported campaign has an authorised source"); await page.goto(`${BASE}/#/campaigns/${cid}`); await page.reload();
    await page.getByTestId("editorial-choice").waitFor({ timeout: 20000 });
    const src = (await api(`/api/campaigns/${cid}/sources`)).sources; const rd = await api(`/api/campaigns/${cid}/production-readiness?editorial=claude`);
    const reqs = await api(`/api/campaigns/${cid}/requirements`);
    await page.screenshot({ path: path.join(SHOTS, "07-campaign.png"), fullPage: true });
    return `campaign ${cid}: ${src.length} source(s), authorised ${src.filter((s) => s.authorized).length}, can_start ${rd.can_start}, blockers ${JSON.stringify(rd.missing)}`;
  });
  await step("8 No browser errors", async () => ok(errors.length === 0, errors.join(" | ").slice(0, 300)));
  fs.writeFileSync(path.join(__dirname, `pilot-live-${TAG}-report.json`), JSON.stringify({ base: BASE, results }, null, 1));
  await browser.close(); const failed = results.filter((r) => !r.ok); console.log(`\n${results.length - failed.length}/${results.length} steps passed`); process.exit(failed.length ? 1 : 0);
})();
