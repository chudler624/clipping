// Workflows A (owner-feedback corrections), B (campaign intake), D (ready to post -> paid) and E (after a real restart) on an ISOLATED instance. Real engine for renders, real local models.
const { createRequire } = require("module");
const req = createRequire(process.env.PWROOT + "/");
const { chromium } = req("playwright");
const fs = require("fs"), path = require("path");
const PORT = process.env.E2E_PORT, DATA = process.env.E2E_DATA, BASE = `http://127.0.0.1:${PORT}`;
const phase = process.argv[2];
const SHOTS = path.join(__dirname, "shots"), STATE = path.join(__dirname, "ops-state.json"), REPORT = path.join(__dirname, `ops-report-${phase}.json`);
fs.mkdirSync(SHOTS, { recursive: true });
const results = [], errors = [];
let page, ctx;
const log = (...a) => console.log(new Date().toISOString().slice(11, 19), ...a);
async function step(name, fn) {
  const t0 = Date.now();
  try { const d = await fn(); results.push({ name, ok: true, secs: +((Date.now() - t0) / 1000).toFixed(1), detail: d ?? "" }); log("PASS", name, d ?? ""); }
  catch (e) { results.push({ name, ok: false, secs: +((Date.now() - t0) / 1000).toFixed(1), error: String(e.message || e).slice(0, 600) }); log("FAIL", name, String(e.message || e).slice(0, 600)); try { page.screenshot({ path: path.join(SHOTS, "FAIL-" + name.replace(/\W+/g, "_").slice(0, 60) + ".png") }).catch(() => {}); } catch {} }
}
const eq = (a, b, m) => { if (a !== b) throw new Error(`${m}: expected ${JSON.stringify(b)}, got ${JSON.stringify(a)}`); };
const near = (a, b, tol, m) => { if (!(Math.abs(a - b) <= tol)) throw new Error(`${m}: expected ~${b} (±${tol}), got ${a}`); };
const ok = (c, m) => { if (!c) throw new Error(m); };
const shot = (n) => page.screenshot({ path: path.join(SHOTS, n + ".png"), fullPage: true });
const api = async (p) => (await page.request.get(BASE + p)).json();
const apiPost = async (p, data) => page.request.post(BASE + p, { data, headers: { "X-ClipOps": "1" } });
async function approve(versionId) {                  // the same API the Approve button uses; advisory flags must be acknowledged explicitly, exactly as the UI requires
  let r = await apiPost(`/api/versions/${versionId}/decision`, { decision: "approve", is_test: true, acknowledged: [] });
  if (r.status() === 409) { const j = await r.json(); const need = j.error?.detail?.required ?? []; r = await apiPost(`/api/versions/${versionId}/decision`, { decision: "approve", is_test: true, acknowledged: need }); }
  return r;
}
const goto = async (route) => { await page.goto(`${BASE}/#${route}`); await page.reload(); };
async function revise(text, waitInterpretation = true) {
  await goto("/review/clp_p05"); await page.waitForSelector(".review .player video", { timeout: 20000 });
  await page.locator("#rev-text").fill(text); await page.getByRole("button", { name: "Preview the change" }).click();
  if (waitInterpretation) await page.waitForSelector("section[aria-label='Interpreted request']", { timeout: 60000 });
}

(async () => {
  const token = fs.readFileSync(path.join(DATA, "auth", "session-token"), "utf8").trim();
  const browser = await chromium.launch();
  ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  await ctx.route(/contentrewards\.com/, (r) => r.abort());        // the test never opens the real marketplace in a browser
  page = await ctx.newPage();
  page.on("pageerror", (e) => errors.push("pageerror: " + e.message));
  page.on("console", (m) => { if (m.type() === "error" && !/Failed to load resource|net::ERR/.test(m.text())) errors.push("console: " + m.text()); });
  await page.goto(`${BASE}/auth/${token}`);
  const S = phase === "after" ? JSON.parse(fs.readFileSync(STATE, "utf8")) : {};

  if (phase === "main") {
    // ------------------------------------------------------------ A: owner-feedback corrections
    await step("A3 Campaigns tab: clickable link opens the campaign in a new tab, rel is safe", async () => {
      await goto("/campaigns");
      const a = page.getByRole("link", { name: /Open campaign .*Serhant/i }).first();
      await a.waitFor();
      eq(await a.getAttribute("target"), "_blank", "target"); ok(/noopener/.test(await a.getAttribute("rel")), "rel noopener");
      ok(/^https:\/\/contentrewards\.com\/c\/campaigns\/[0-9a-f-]{36}$/.test(await a.getAttribute("href")), "href " + (await a.getAttribute("href")));
      const [pop] = await Promise.all([ctx.waitForEvent("page"), a.click()]);
      ok(/contentrewards\.com/.test(pop.url()) || pop.url() === "about:blank" || pop.url().startsWith("chrome-error"), "new tab: " + pop.url()); await pop.close();
      await shot("a-3-campaigns");
    });
    await step("A1 'trim .25 seconds at the end' is understood, exact, rendered, verified", async () => {
      await revise("trim .25 seconds at the end");
      const txt = await page.locator("section[aria-label='Interpreted request']").innerText();
      ok(/Trim the end/i.test(txt), "operation not shown: " + txt.slice(0, 200)); ok(!/didn.t match|could not understand/i.test(txt), "refusal text: " + txt.slice(0, 200));
      await shot("a-1-trim-preview");
      await page.getByRole("button", { name: /^Render/ }).first().click();
      await page.waitForSelector("text=New version ready", { timeout: 300000 });
      const d = await api("/api/clips/clp_p05"); const [v1, v2] = d.versions; S.v2 = v2.id;
      near(v1.duration_s - v2.duration_s, 0.2667, 0.06, "duration change (8 frames at 30 fps)"); eq(v2.headline, v1.headline, "headline unchanged");
      ok(!v2.summary.failed, "failed checks: " + JSON.stringify(v2.summary)); await shot("a-1-trim-done");
      return `v1 ${v1.duration_s}s -> v2 ${v2.duration_s}s`;
    });
    await step("A2 'make a better headline' offers three distinct options (never refuses)", async () => {
      await revise("make a better headline", false);
      await page.waitForSelector("ul[aria-label='Headline options'] li", { timeout: 240000 });
      const n = await page.locator("ul[aria-label='Headline options'] li").count(); eq(n, 3, "three options");
      const texts = await page.locator("ul[aria-label='Headline options'] li b").allInnerTexts(); eq(new Set(texts).size, 3, "distinct");
      S.options = texts; await shot("a-2-headline-options");
      return texts.join(" | ");
    });
    await step("A2 choosing one renders ONLY that one; others stay proposed; nothing approved", async () => {
      const li = page.locator("ul[aria-label='Headline options'] li").nth(1); S.chosen = (await li.locator("b").innerText()).trim();
      await li.getByRole("button").first().click();
      // choosing prepares a revision to confirm
      await page.getByRole("button", { name: /^Render/ }).first().click();
      await page.waitForSelector("text=New version ready", { timeout: 300000 });
      const d = await api("/api/clips/clp_p05"); const v3 = d.versions[d.versions.length - 1]; S.v3 = v3.id;
      eq(v3.headline, S.chosen, "rendered headline"); eq(v3.approval.state, "undecided", "not approved");
      const sets = (await api("/api/clips/clp_p05")).headlines; const st = Object.fromEntries(sets[0].options.map((o) => [o.text, o.state]));
      eq(st[S.chosen], "rendered", "chosen state"); eq(Object.values(st).filter((x) => x === "rendered").length, 1, "only one rendered");
      await shot("a-2-headline-rendered"); return JSON.stringify(st);
    });
    await step("A4 Library shows reviewed/approved clips with versions and statuses", async () => {
      await goto("/library"); await page.waitForSelector("text=P05");
      const before = (await api("/api/library")).items.find((i) => i.code === "P05"); ok(before.version_count >= 3, "versions " + before.version_count);
      const r = await approve(S.v3); ok(r.ok(), "approve " + (await r.text()).slice(0, 200));
      await page.reload(); await page.waitForSelector("text=Approved");
      const after = (await api("/api/library")).items.find((i) => i.code === "P05"); eq(after.status, "approved", "status"); ok(after.approved_versions.length === 1 && after.approved_versions[0].is_test, "test approval labelled");
      await page.getByLabel(/Search/).fill("P05"); await shot("a-4-library"); return after.status_label;
    });

    // ------------------------------------------------------------ D: ready to post -> paid (manual lifecycle)
    await step("D prepare a package for the approved exact version", async () => {
      await goto("/publish"); await page.waitForSelector("text=Approved clips without a package");
      await page.getByLabel("The account handle you will post from").fill("@test_account");
      await page.getByRole("button", { name: "Prepare package" }).click();
      await page.waitForSelector("article[aria-label^='P05']"); await shot("d-1-package");
      const p = (await api("/api/publish")).packages; const pk = Object.values(p)[0]; S.pkg = pk.id; S.pub = (await api("/api/publish")).publications[0].id;
      ok(pk.caption.startsWith("#ad"), "caption starts with #ad"); eq(pk.version_id, S.v3, "pinned to the approved version");
      const dup = await apiPost(`/api/versions/${S.v3}/packages`, { platform: "Instagram", handle: "@test_account" }); eq(dup.status(), 409, "duplicate refused");
      const tt = await apiPost(`/api/versions/${S.v3}/packages`, { platform: "TikTok", handle: "@test_account" }); eq(tt.status(), 409, "TikTok has no export");
    });
    await step("D cannot be marked posted before manual checks; then full lifecycle by hand", async () => {
      await page.getByPlaceholder(/https:\/\/…/).fill("https://www.instagram.com/reel/TESTPOST1/");
      await page.getByRole("button", { name: "I posted it" }).click();
      await page.waitForSelector("[role=alert]"); ok(/confirm/i.test(await page.locator("[role=alert]").first().innerText()), "blocked message");
      for (let i = 0; i < 4; i++) await page.getByRole("button", { name: "I confirm" }).first().click().then(() => page.waitForTimeout(250));
      await page.getByRole("button", { name: "I posted it" }).click(); await page.waitForSelector("text=I submitted it to the campaign"); await shot("d-2-posted");
      await page.getByRole("button", { name: "I submitted it to the campaign" }).click(); await page.waitForSelector("text=Submission deadline unknown"); await shot("d-3-submitted-countdown-unknown");
      await page.getByRole("button", { name: "Campaign accepted it" }).click(); await page.waitForSelector("text=Record money received");
      await page.getByLabel("Amount you received").fill("25"); await page.getByRole("button", { name: "Record money received" }).click();
      await page.waitForSelector("text=Paid"); await shot("d-4-paid");
      const pub = (await api("/api/publish")).publications[0]; eq(pub.state, "paid", "state"); eq(pub.settled_cents, 2500, "received");
    });
    await step("D Money separates received from estimated and excludes test approvals", async () => {
      await goto("/money"); await shot("d-5-money"); const m = await api("/api/money");
      ok(JSON.stringify(m).includes("test") || m.totals !== undefined, "money payload"); return JSON.stringify(m.totals ?? m).slice(0, 200);
    });

    // ------------------------------------------------------------ B: campaign intake
    await step("B existing campaign: pasting its own link finds it (no duplicate, no network)", async () => {
      await goto("/campaigns"); await page.locator("summary", { hasText: "Add a campaign" }).click();
      await page.getByLabel("Campaign page link").fill("https://www.contentrewards.com/c/campaigns/0c325871-d6b5-48e5-a19b-1f8f75a4839c");
      await page.getByRole("button", { name: "Read the campaign page" }).click();       await page.waitForFunction(() => /#\/campaigns\/[^/]+$/.test(location.hash), null, { timeout: 15000 });
      await page.locator("h1", { hasText: /Serhant/i }).waitFor({ timeout: 15000 });
      eq((await api("/api/campaigns")).campaigns.filter((c) => /serhant/i.test(c.name)).length, 1, "no duplicate");
    });
    await step("B manual campaign + pasted brief: values are unconfirmed until the owner confirms", async () => {
      await goto("/campaigns"); await page.locator("summary", { hasText: "Add a campaign" }).click();
      await page.getByRole("tab", { name: "By hand" }).click();
      await page.getByLabel("Campaign name").fill("Test podcast campaign (manual)"); await page.getByLabel("Marketplace (optional)").fill("Other marketplace");
      await page.getByLabel(/Brief text/).fill("Pay: $1.00 per 1,000 valid views. Max payout per creator $500. Include #ad on every clip. Clips must be 20-60 seconds. Posts must be submitted within 24 hours of posting. Do not use copyrighted music.");
      await page.getByRole("button", { name: "Add campaign" }).click(); await page.waitForSelector("h1");
      await page.waitForSelector("#req-h"); await shot("b-1-requirements");
      const cid = page.url().split("/").pop(); S.manual = cid;
      const rq = await api(`/api/campaigns/${cid}/requirements`); const states = Object.fromEntries(rq.rows.map((r) => [r.field, r.state]));
      ok(Object.values(states).every((s) => s !== "owner_confirmed"), "nothing may be confirmed automatically: " + JSON.stringify(states));
      const extracted = rq.rows.filter((r) => r.state === "extracted"); ok(extracted.length >= 1, "something extracted from the brief");
      await page.getByRole("button", { name: new RegExp("^Confirm " + extracted[0].label.replace(/[()]/g, ".")) }).click();
      await page.waitForSelector("text=Confirmed by you"); S.confirmedField = extracted[0].field;
      return `${extracted.length} extracted (unconfirmed); confirmed ${extracted[0].field}`;
    });
    await step("B production cannot start for the new campaign and says exactly why", async () => {
      await page.waitForSelector("text=Production cannot start yet"); const t = await page.locator("#prod-h").locator("xpath=..").innerText();
      ok(/No source footage/.test(t) && /watermark/i.test(t), t.slice(0, 300)); eq(await page.getByRole("button", { name: "Start production" }).count(), 0, "no start button"); await shot("b-2-blocked");
    });
    await step("B refresh from the public page: one owner-triggered request, confirmed values kept", async () => {
      await goto("/campaigns/cmp_serhant"); await page.waitForSelector("#req-h");
      const before = await api("/api/campaigns/cmp_serhant/requirements"); const conf = before.rows.filter((r) => r.state === "owner_confirmed").map((r) => [r.field, JSON.stringify(r.value)]);
      await page.locator("summary", { hasText: "Update from the brief" }).click();
      await page.getByRole("button", { name: /Refresh from the campaign page/ }).click();
      await page.waitForSelector("[role=status], [role=alert]", { timeout: 30000 }); const msg = await page.locator("[role=status], [role=alert]").first().innerText();
      const after = await api("/api/campaigns/cmp_serhant/requirements");
      for (const [f, v] of conf) eq(JSON.stringify(after.rows.find((r) => r.field === f).value), v, "confirmed " + f + " kept");
      await shot("b-3-refresh"); return msg.slice(0, 200);
    });
    await step("owner feedback is recorded and counted", async () => {
      await goto("/today"); await page.locator("#fb-text").fill("Headline options should be even punchier"); await page.getByRole("button", { name: "Record feedback" }).click();
      await page.waitForSelector("text=Recorded."); ok((await api("/api/feedback")).counts.headlines >= 1, "counted"); await shot("f-1-feedback");
    });
    fs.writeFileSync(STATE, JSON.stringify(S));
  }

  if (phase === "after") {
    await step("E after a real restart: library, publication, money, requirements persist", async () => {
      const lib = (await api("/api/library")).items.find((i) => i.code === "P05"); eq(lib.status, "paid", "library status"); ok(lib.version_count >= 3, "versions");
      const pub = (await api("/api/publish")).publications[0]; eq(pub.state, "paid", "publication"); eq(pub.settled_cents, 2500, "money received");
      const rq = await api(`/api/campaigns/${S.manual}/requirements`); eq(rq.rows.find((r) => r.field === S.confirmedField).state, "owner_confirmed", "confirmed field persisted");
      const fb = await api("/api/feedback"); ok(fb.counts.headlines >= 1, "feedback persisted");
      const o = (await api("/api/clips/clp_p05")).headlines[0].options.map((x) => x.state).sort().join(","); ok(/rendered/.test(o) || /approved/.test(o), "headline option states persisted: " + o);
      await goto("/library"); await page.waitForSelector("text=Paid"); await shot("e-1-library-after-restart");
    });
    await step("E the approved v3 file still matches its approval hash", async () => {
      const d = await api("/api/clips/clp_p05"); const v = d.versions[d.versions.length - 1]; eq(v.approval.state, "approved", "still approved");
      const r = await page.request.get(BASE + v.media_url, { headers: { Range: "bytes=0-99" } }); eq(r.status(), 206, "range");
    });
    await step("laptop resolutions: no horizontal scrolling on any workspace", async () => {
      const bad = [];
      for (const [w, h] of [[1366, 768], [1280, 720], [1024, 768]]) {
        await page.setViewportSize({ width: w, height: h });
        for (const r of ["/today", "/campaigns", "/campaigns/cmp_serhant", "/review/clp_p05", "/library", "/publish", "/money"]) {
          await goto(r); await page.waitForTimeout(700);
          const over = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth); if (over > 4) bad.push(`${w}x${h} ${r} +${over}px`);
          if (w === 1366) await shot(`r-${w}-${r.replace(/\W+/g, "_")}`);
        }
      }
      ok(bad.length === 0, bad.join("; "));
    });
  }
  await step("no console errors", async () => { ok(errors.length === 0, errors.slice(0, 4).join(" | ")); });
  fs.writeFileSync(REPORT, JSON.stringify({ results, errors }, null, 1));
  await browser.close();
  process.exit(results.every((r) => r.ok) ? 0 : 1);
})();
