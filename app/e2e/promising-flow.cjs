// Promising Campaigns browser proof (Playwright). Usage: node promising-flow.cjs <main|after> ; env: PWROOT, E2E_BASE, E2E_DATA, E2E_TAG, REAL_LINKS=1 (let the original-listing link open for real)
// Reads the saved list; the only network use by this page is the app's own /api. Nothing is joined, submitted or posted.
const { createRequire } = require("module");
const req = createRequire(process.env.PWROOT + "/");
const { chromium } = req("playwright");
const fs = require("fs"), path = require("path");
const BASE = process.env.E2E_BASE, DATA = process.env.E2E_DATA, TAG = process.env.E2E_TAG || "iso", phase = process.argv[2] || "main";
const REAL = process.env.REAL_LINKS === "1";
const SHOTS = path.join(__dirname, `shots-promising-${TAG}`), STATE = path.join(__dirname, `promising-${TAG}-state.json`), REPORT = path.join(__dirname, `promising-${TAG}-report-${phase}.json`);
fs.mkdirSync(SHOTS, { recursive: true });
const results = [], errors = [], external = [];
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
const cards = () => page.locator("[data-testid=promising-card]");
const today = async () => { await page.goto(`${BASE}/#/today`); await page.reload(); await page.waitForSelector("[data-testid=promising]"); };

(async () => {
  const token = fs.readFileSync(path.join(DATA, "auth", "session-token"), "utf8").trim();
  const browser = await chromium.launch();
  ctx = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
  await ctx.route(/contentrewards\.com/, (r) => { external.push(r.request().url()); return REAL ? r.continue() : r.abort(); });
  page = await ctx.newPage();
  page.on("pageerror", (e) => errors.push("pageerror: " + e.message));
  page.on("console", (m) => { if (m.type() === "error" && !/Failed to load resource|net::ERR/.test(m.text())) errors.push("console: " + m.text()); });
  page.on("request", (r) => { if (/contentrewards\.com/.test(r.url()) && r.frame() === page.mainFrame()) external.push("MAIN-FRAME " + r.url()); });
  await page.goto(`${BASE}/auth/${token}`);
  const S = phase === "after" ? JSON.parse(fs.readFileSync(STATE, "utf8")) : {};

  if (phase === "main") {
    await step("1 Today opens and shows the Promising Campaigns section without waiting for a marketplace", async () => {
      const t0 = Date.now(); await today(); const ms = Date.now() - t0;
      ok(await page.getByRole("heading", { name: "Promising Campaigns" }).isVisible(), "heading"); await shot("01-today"); return `loaded in ${ms} ms`;
    });
    await step("2 A refresh brings real recommendations (or the saved ones are already there)", async () => {
      if (await cards().count() === 0) {
        await page.getByTestId("promising-refresh").click();
        await page.waitForFunction(() => document.querySelectorAll("[data-testid=promising-card]").length > 0, null, { timeout: 120000 });
      }
      const n = await cards().count(); ok(n >= 5, `only ${n} cards`); await shot("02-cards"); return `${n} cards`;
    });
    await step("3 Each card says why, what it pays, when it was checked, and what is unknown", async () => {
      const c = cards().first(); const t = await c.innerText();
      ok(/Why it is on this list/.test(t), "why"); ok(/Rate/.test(t) && /Budget left/.test(t), "terms"); ok(/Last checked/.test(t), "checked"); ok(/Not known:/.test(t) || /Confirmed open/.test(t), "unknowns/open");
      return t.split("\n").slice(0, 8).join(" | ").slice(0, 400);
    });
    await step("4 Confirmed-open and merely-listed campaigns are told apart", async () => {
      const open = await page.getByText("Confirmed open", { exact: true }).count(), listed = await page.getByText("Listed, not yet confirmed open").count();
      ok(open > 0, "no confirmed-open cards"); return `${open} confirmed open, ${listed} listed only`;
    });
    await step("5 Unknown values stay unknown (nothing invented)", async () => {
      const t = await cards().first().innerText(); ok(!/\$NaN|undefined|null/.test(t), "bad text: " + t.slice(0, 200));
      const unk = await page.getByTestId("promising-unknowns").count(); ok(unk > 0, "no unknowns shown anywhere"); return `${unk} cards list unknowns`;
    });
    await step("6 Inspect shows score components and provenance", async () => {
      await cards().first().getByRole("button", { name: "Inspect" }).click(); const t = await page.getByTestId("promising-inspect").innerText();
      ok(/How it was scored/.test(t) && /Where this came from/.test(t) && /not a prediction/i.test(t), t.slice(0, 200)); await shot("06-inspect"); await cards().first().getByRole("button", { name: "Hide details" }).click();
    });
    await step("7 Open original listing opens a NEW tab on the exact campaign page, safely", async () => {
      const a = cards().first().getByTestId("promising-open"); const href = await a.getAttribute("href");
      ok(/^https:\/\/contentrewards\.com\/c\/campaigns\/[0-9a-f-]{36}$/.test(href), "href " + href); eq(await a.getAttribute("target"), "_blank", "target"); ok(/noopener/.test(await a.getAttribute("rel")) && /noreferrer/.test(await a.getAttribute("rel")), "rel");
      const [pop] = await Promise.all([ctx.waitForEvent("page", { timeout: 20000 }), a.click()]);
      await pop.waitForLoadState("domcontentloaded").catch(() => {}); const url = pop.url(); const title = await pop.title().catch(() => "");
      ok(url.startsWith(href) || url === "about:blank" || !REAL, `popup url ${url}`); await pop.close(); eq(page.url().includes("contentrewards"), false, "this tab stayed on the app");
      return `${href} -> popup ${url} ${REAL ? "title: " + title : "(blocked in isolated run)"}`;
    });
    await step("8 Refresh is polite: a second click inside ten minutes is declined and nothing is duplicated", async () => {
      const before = await api("/api/promising"); const ids = before.opportunities.map((o) => o.id);
      await page.getByTestId("promising-refresh").click(); await page.waitForTimeout(1500);
      const after = await api("/api/promising"); eq(new Set(after.opportunities.map((o) => o.id)).size, after.opportunities.length, "unique ids");
      eq(after.total, before.total, "total unchanged"); const m = await page.getByTestId("promising-msg").innerText().catch(() => ""); ok(/not asked again|already running/i.test(m), "message was: " + m);
      return `total ${after.total}`;
    });
    await step("9 Dismiss removes a card, survives a reload, and can be restored", async () => {
      const first = await cards().first().getAttribute("data-opportunity"); await cards().first().getByRole("button", { name: "Dismiss" }).click();
      await page.waitForFunction((id) => !document.querySelector(`[data-opportunity="${id}"]`) || document.querySelector(`[data-opportunity="${id}"]`).closest("ul[aria-label]") === null, first, { timeout: 8000 });
      S.dismissed = first; await page.reload(); await page.waitForSelector("[data-testid=promising]");
      eq(await page.locator(`ul[aria-label="Promising campaigns"] [data-opportunity="${first}"]`).count(), 0, "still hidden after reload");
      await page.getByTestId("promising-dismissed-toggle").click(); await shot("09-dismissed");
      ok(await page.locator(`[data-opportunity="${first}"]`).count() === 1, "visible in dismissed list");
      return first;
    });
    await step("10 Restore brings it back", async () => {
      await page.locator(`[data-opportunity="${S.dismissed}"]`).getByRole("button", { name: "Restore" }).click();
      await page.waitForFunction((id) => document.querySelector(`ul[aria-label="Promising campaigns"] [data-opportunity="${id}"]`), S.dismissed, { timeout: 8000 });
    });
    await step("11 Importing creates a campaign through the normal intake and never joins", async () => {
      const list = await api("/api/promising"); const target = list.opportunities.find((o) => !o.imported_campaign_id); ok(target, "nothing importable");
      const before = (await api("/api/campaigns")).campaigns.length;
      const card = page.locator(`[data-opportunity="${target.id}"]`).first(); await card.getByRole("button", { name: "Import into Campaigns" }).click();
      await page.getByTestId("promising-msg").waitFor({ timeout: 20000 }); const msg = await page.getByTestId("promising-msg").innerText();
      ok(/not joined/i.test(msg) || /already in Campaigns/i.test(msg), msg);
      const after = (await api("/api/campaigns")).campaigns.length; ok(after === before + 1 || /already/.test(msg), `campaigns ${before} -> ${after}`);
      S.imported = target.id; await shot("11-imported"); return `${target.name}: ${msg}`;
    });
    await step("12 The imported card now offers Open in Campaigns and no second import", async () => {
      const card = page.locator(`[data-opportunity="${S.imported}"]`).first(); await card.getByRole("button", { name: "Open in Campaigns" }).waitFor(); eq(await card.getByRole("button", { name: "Import into Campaigns" }).count(), 0, "import offered twice");
    });
    await step("13 Marketplace sources: checked vs manual vs restricted vs unsupported are distinguished", async () => {
      await page.getByTestId("promising-sources-toggle").click(); const t = await page.getByTestId("promising-sources").innerText();
      for (const w of ["Content Rewards", "Whop", "Vyro", "Clipster", "Clipping Culture", "Mainstage", "Stride"]) ok(t.includes(w), "missing " + w);
      ok(/Terms forbid automation/.test(t) && /Manual only/.test(t) && /Not supported/.test(t) && /Checked/.test(t), t.slice(0, 300)); await shot("13-sources");
      const manual = await page.getByRole("link", { name: /Browse Vyro yourself/ }).getAttribute("target"); eq(manual, "_blank", "manual link target");
    });
    await step("14 The page made no request to the marketplace on its own (only the owner's click did)", async () => {
      const own = external.filter((u) => u.startsWith("MAIN-FRAME") === false); const nav = external.filter((u) => u.startsWith("MAIN-FRAME"));
      eq(nav.length, 0, "main frame navigated to the marketplace"); return `requests seen by the browser to contentrewards.com: ${own.length} (the popup from step 7)`;
    });
    fs.writeFileSync(STATE, JSON.stringify(S));
  } else {
    await step("15 After a restart the saved recommendations and the import are still there", async () => {
      await today(); await page.waitForFunction(() => document.querySelectorAll("[data-testid=promising-card]").length > 0, null, { timeout: 15000 }); const n = await cards().count(); ok(n >= 5, "cards " + n);
      eq(await page.locator(`ul[aria-label="Promising campaigns"] [data-opportunity="${S.imported}"]`).count() >= 1, true, "imported card");
      const camps = (await api("/api/campaigns")).campaigns; ok(camps.length >= 1, "campaigns"); await shot("15-after-restart"); return `${n} cards`;
    });
  }
  await step("0 No browser errors on the page", async () => { eq(errors.length, 0, "errors: " + errors.join(" | ").slice(0, 300)); });
  fs.writeFileSync(REPORT, JSON.stringify({ phase, base: BASE, real_links: REAL, results, errors }, null, 1));
  await browser.close();
  const failed = results.filter((r) => !r.ok); console.log(`\n${results.length - failed.length}/${results.length} steps passed`); process.exit(failed.length ? 1 : 0);
})();
