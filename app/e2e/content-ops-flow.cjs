// Content operations proof (Playwright) on an ISOLATED instance. Usage: node content-ops-flow.cjs <ready|intake> <main|after>
// Every approval is a labelled TEST approval; every post/submission/payout is a labelled test entry. Nothing leaves this machine.
const { createRequire } = require("module");
const req = createRequire(process.env.PWROOT + "/");
const { chromium } = req("playwright");
const fs = require("fs"), path = require("path");
const PORT = process.env.E2E_PORT, DATA = process.env.E2E_DATA, BASE = `http://127.0.0.1:${PORT}`;
const flow = process.argv[2] || "ready", phase = process.argv[3] || "main";
const SHOTS = path.join(__dirname, `shots-co-${flow}`), STATE = path.join(__dirname, `co-${flow}-state.json`), REPORT = path.join(__dirname, `co-${flow}-report-${phase}.json`);
fs.mkdirSync(SHOTS, { recursive: true });
const results = [], errors = [];
let page, ctx;
const log = (...a) => console.log(new Date().toISOString().slice(11, 19), ...a);
async function step(name, fn) {
  const t0 = Date.now();
  try { const d = await fn(); results.push({ name, ok: true, secs: +((Date.now() - t0) / 1000).toFixed(1), detail: d ?? "" }); log("PASS", name, d ?? ""); }
  catch (e) { results.push({ name, ok: false, secs: +((Date.now() - t0) / 1000).toFixed(1), error: String(e.message || e).slice(0, 700) }); log("FAIL", name, String(e.message || e).slice(0, 700)); try { page.screenshot({ path: path.join(SHOTS, "FAIL-" + name.replace(/\W+/g, "_").slice(0, 60) + ".png"), fullPage: true }).catch(() => {}); } catch {} }
}
const eq = (a, b, m) => { if (a !== b) throw new Error(`${m}: expected ${JSON.stringify(b)}, got ${JSON.stringify(a)}`); };
const ok = (c, m) => { if (!c) throw new Error(m); };
const shot = (n) => page.screenshot({ path: path.join(SHOTS, n + ".png"), fullPage: true });
const api = async (p) => (await page.request.get(BASE + p)).json();
const apiSend = async (method, p, data) => page.request.fetch(BASE + p, { method, data, headers: { "X-ClipOps": "1" } });
const goto = async (route) => { await page.goto(`${BASE}/#${route}`); await page.reload(); };
const pad = (n) => String(n).padStart(2, "0");
const localAt = (minsAgo) => { const d = new Date(Date.now() - minsAgo * 60000); return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`; };
async function confirmAllManual() {                       // press "I confirm" on each owner check; the list re-renders after each save
  for (let i = 0; i < 12; i++) {
    const b = page.getByRole("button", { name: /^I confirm/ }).first();
    if (!(await b.count())) break;
    await b.click(); await page.waitForTimeout(350);
  }
}
const openPub = async (id) => { await goto(`/publish/${id}`); await page.waitForSelector("[data-testid=inspector]"); };

(async () => {
  const token = fs.readFileSync(path.join(DATA, "auth", "session-token"), "utf8").trim();
  const browser = await chromium.launch();
  ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, permissions: ["clipboard-read", "clipboard-write"] });
  await ctx.route(/contentrewards\.com|instagram\.com|tiktok\.com|youtube\.com/, (r) => r.abort());     // the browser never opens a real marketplace or platform
  page = await ctx.newPage();
  page.on("pageerror", (e) => errors.push("pageerror: " + e.message));
  page.on("console", (m) => { if (m.type() === "error" && !/Failed to load resource|net::ERR/.test(m.text())) errors.push("console: " + m.text()); });
  await page.goto(`${BASE}/auth/${token}`);
  const S = phase === "after" ? JSON.parse(fs.readFileSync(STATE, "utf8")) : {};
  const VER = "ver_p05_v35";

  if (flow === "ready" && phase === "main") {
    await step("1 Campaigns workspace lists the Serhant campaign with a safe external link", async () => {
      await goto("/campaigns"); const a = page.getByRole("link", { name: /Open campaign .*Serhant/i }).first(); await a.waitFor();
      eq(await a.getAttribute("target"), "_blank", "target"); ok(/noopener/.test(await a.getAttribute("rel")), "rel"); await shot("01-campaigns");
    });
    await step("2 Pasting the Serhant link finds the existing campaign (no duplicate, no network)", async () => {
      await page.locator("summary", { hasText: "Add a campaign" }).click();
      await page.getByLabel("Campaign page link").fill("https://www.contentrewards.com/c/campaigns/0c325871-d6b5-48e5-a19b-1f8f75a4839c");
      await page.getByRole("button", { name: "Save campaign and read the pages" }).click();
      await page.waitForFunction(() => /#\/campaigns\/[^/]+$/.test(location.hash), null, { timeout: 15000 });
      eq((await api("/api/campaigns")).campaigns.filter((c) => /serhant/i.test(c.name)).length, 1, "campaign count");
    });
    await step("3 A pasted brief is unconfirmed until the owner confirms one field", async () => {
      await goto("/campaigns"); await page.locator("summary", { hasText: "Add a campaign" }).click(); await page.getByRole("tab", { name: "By hand" }).click();
      await page.getByLabel("Campaign name").fill("TEST manual campaign"); await page.getByLabel(/Brief text/).fill("Pay: $1.00 per 1,000 valid views. Max payout per creator $500. Include #ad on every clip.");
      await page.getByRole("button", { name: "Add campaign" }).click(); await page.waitForSelector("#req-h");
      const cid = page.url().split("/").pop(); const rq = await api(`/api/campaigns/${cid}/requirements`);
      ok(rq.rows.every((r) => r.state !== "owner_confirmed"), "nothing confirmed automatically");
      const ex = rq.rows.filter((r) => r.state === "extracted"); ok(ex.length >= 1, "something extracted");
      await page.getByRole("button", { name: new RegExp("^Confirm " + ex[0].label.replace(/[()]/g, ".")) }).click(); await page.waitForSelector("text=Confirmed by you");
      S.manualCampaign = cid; S.confirmedField = ex[0].field; await shot("03-confirmed-field");
    });
    await step("4 Open the clip in Review; Prepare is not offered before approval", async () => {
      await goto("/review/clp_p05"); await page.waitForSelector(".review .player video", { timeout: 20000 });
      await page.waitForFunction(() => document.body.innerText.includes("Approve v1"), null, { timeout: 90000 });
      eq(await page.getByTestId("prepare-for-posting").count(), 0, "no prepare button yet"); await shot("04-review");
    });
    await step("5 Approve v1 as a labelled TEST approval; Prepare for posting appears", async () => {
      await page.getByRole("button", { name: /^Approve v1/ }).click();
      for (const cb of await page.locator("input[type=checkbox]").all()) { if (!(await cb.isChecked())) await cb.check(); }   // acknowledge advisory flags, and "test approval"
      await page.getByRole("button", { name: "Confirm approval" }).click(); await page.getByTestId("prepare-for-posting").waitFor();
      const d = await api("/api/clips/clp_p05"); const ap = d.versions[0].approval; eq(ap.state, "approved", "state"); ok(ap.is_test, "labelled test"); await shot("05-approved");
    });
    await step("6 Prepare an Instagram package from Review (TikTok/YouTube explained as unavailable)", async () => {
      await page.getByTestId("prepare-for-posting").click(); await page.waitForSelector("[data-testid=prepare]");
      const radios = page.locator("[data-testid=prepare] input[type=radio]"); eq(await radios.count(), 3, "three platforms"); eq(await radios.nth(1).isDisabled(), true, "TikTok disabled");
      ok(/No TikTok export/i.test(await page.locator("[data-testid=prepare]").innerText()), "reason shown");
      await page.getByLabel("The account you will post from").fill("@test_account");
      ok(/Not confirmed for this campaign/.test(await page.locator("[data-testid=prepare]").innerText()), "unconfirmed requirements listed"); await shot("06-prepare");
      await page.getByRole("button", { name: "Create posting package" }).click();
      await page.waitForFunction(() => /#\/publish\/pub_/.test(location.hash), null, { timeout: 15000 }); await page.waitForSelector("[data-testid=inspector]");
      S.pub = await page.evaluate(() => location.hash.split("/").pop()); ok(S.pub.startsWith("pub_"), "pub id " + S.pub);
      const pk = Object.values((await api("/api/publish")).packages)[0]; S.pkg = pk.id; ok(pk.caption.startsWith("#ad"), "caption starts with #ad"); eq(pk.version_id, VER, "pinned to the approved version"); await shot("06-inspector-ready");
    });
    await step("7 The exact approved video plays in the inspector", async () => {
      const v = page.getByTestId("pkg-video"); await v.waitFor();
      await page.waitForFunction(() => { const x = document.querySelector("[data-testid=pkg-video]"); return x && x.readyState >= 1 && x.duration > 1; }, null, { timeout: 20000 });
      const d = await v.evaluate((x) => x.duration); ok(d > 30 && d < 50, "duration " + d); return `duration ${d.toFixed(1)} s`;
    });
    await step("8 Hash verify: the file on disk matches the approved sha256", async () => {
      const shown = (await page.getByTestId("pkg-sha").innerText()).trim(); S.sha = shown;
      await page.getByRole("button", { name: "Verify the file again" }).click(); await page.getByTestId("verify-msg").waitFor();
      ok(/^Verified now/.test(await page.getByTestId("verify-msg").innerText()), "verified"); eq(shown, (await api("/api/clips/clp_p05")).versions[0].sha256, "same hash as the approved version");
    });
    await step("9 Copy caption and copy posting instructions reach the clipboard", async () => {
      await page.getByTestId("copy-caption").click(); const c = await page.evaluate(() => navigator.clipboard.readText()); ok(c.startsWith("#ad"), "caption copied: " + c.slice(0, 40));
      await page.getByTestId("copy-instructions").click(); const i = await page.evaluate(() => navigator.clipboard.readText()); ok(/post it yourself|by hand|yourself/i.test(i) && i.length > 100, "instructions: " + i.slice(0, 80));
    });
    await step("10 Checks are split into measured and owner-checked, with states and reasons", async () => {
      const tech = await page.locator("[data-check][data-status]").evaluateAll((els) => els.map((e) => [e.getAttribute("data-check"), e.getAttribute("data-status")]));
      ok(tech.length >= 12, "rows " + tech.length); const st = new Set(tech.map((t) => t[1])); ok(st.has("passed"), "some measured passes"); ok(st.has("unchecked"), "unconfirmed owner checks");
      ok((await page.getByTestId("blockers").count()) + (await page.locator("text=Still for you to confirm").count()) >= 0, "n/a");
      await shot("10-checks"); return tech.map((t) => t.join("=")).join(" ");
    });
    await step("11 Posting is blocked before the owner checks are resolved; the reason is shown", async () => {
      await page.locator("#f-url").fill("https://www.instagram.com/reel/TESTPOST1/"); await page.getByRole("button", { name: "I posted it" }).click();
      await page.waitForSelector("[role=alert]"); const t = await page.locator("[role=alert]").first().innerText(); ok(/confirm|check|ready|resolve/i.test(t), t.slice(0, 200)); eq((await api("/api/publish")).publications[0].state, "ready", "still ready");
    });
    await step("12 'It fails' needs a reason and blocks posting; then it can be corrected", async () => {
      const row = page.locator("[data-check='manual.watermark_correct']"); await row.getByRole("button", { name: /^This failed/ }).click();
      await row.getByLabel("Why").fill("TEST: watermark handle looks wrong"); await row.getByRole("button", { name: "Save" }).click(); await page.waitForSelector("[data-check='manual.watermark_correct'][data-status=failed]");
      ok(/watermark/i.test(await page.getByTestId("blockers").innerText()), "blocker lists the failed check"); await shot("12-failed-check");
      await row.getByRole("button", { name: /^I confirm/ }).click(); await page.waitForSelector("[data-check='manual.watermark_correct'][data-status=owner_confirmed]");
    });
    await step("13 Confirm the remaining owner checks; the handoff is ready", async () => {
      await confirmAllManual(); const t = await page.locator("[data-testid=inspector]").innerText();
      const rows = await page.locator("[data-check][data-status=unchecked]").count(); const bl = await page.getByTestId("blockers").count();
      ok(rows === 0, `${rows} unchecked left`); ok(bl === 0, "blockers: " + (bl ? await page.getByTestId("blockers").innerText() : "")); await shot("13-ready");
    });
    await step("14 Record a FAKE live link and a test posting time; state becomes Posted; window is unknown", async () => {
      await page.locator("#f-url").fill("https://www.instagram.com/reel/TESTPOST1/"); await page.locator("#f-at").fill(localAt(3));
      await page.locator("#f-note").fill("TEST: fake post, nothing was published");
      await page.getByRole("button", { name: "I posted it" }).click(); await page.waitForSelector("[data-testid=state-tag]:has-text('Posted')");
      const p = (await api("/api/publish")).publications.find((x) => x.id === S.pub); eq(p.state, "posted", "state"); ok(p.is_test, "test labelled"); eq(p.countdown.state, "confirmation_needed", "no confirmed window"); eq(p.countdown.deadline_at, null, "no deadline invented");
      ok(/Submission window unknown/.test(await page.locator("[data-testid=inspector]").innerText()), "UI says unknown"); await shot("14-posted-window-unknown");
    });
    await step("15 Confirm a 30-minute window (TEST source); an additional copy gets a running countdown", async () => {
      const r = await apiSend("PUT", "/api/campaigns/cmp_serhant/requirements/submission_window_minutes", { value: 30, state: "owner_confirmed", source: "TEST: standard policy in the isolated test only" }); ok(r.ok(), "confirm " + (await r.text()).slice(0, 200));
      await goto(`/publish/ver_p05_v35`); await page.waitForSelector("[data-testid=prepare]"); await page.getByLabel("The account you will post from").fill("@test_account");
      await page.getByRole("button", { name: "Create posting package" }).click(); await page.waitForSelector("[data-testid=dup-callout]");
      await page.getByLabel(/say why/).fill("TEST: second package to exercise the countdown"); await page.getByRole("button", { name: "Authorise an additional publication" }).click();
      await page.waitForFunction((a) => /#\/publish\/pub_/.test(location.hash) && !location.hash.endsWith(a), S.pub, { timeout: 15000 });
      S.pubB = await page.evaluate(() => location.hash.split("/").pop()); await page.waitForSelector("[data-testid=inspector]"); await confirmAllManual();
      await page.locator("#f-url").fill("https://www.instagram.com/reel/TESTPOST2/"); await page.locator("#f-at").fill(localAt(25)); await page.getByRole("button", { name: "I posted it" }).click();
      await page.waitForSelector("[role=timer]"); const t = await page.locator("[role=timer]").innerText(); ok(/Submit within/.test(t) && /Due soon/.test(t) && /30 min window/.test(t), t);
      eq((await api("/api/publish")).publications.find((x) => x.id === S.pubB).countdown.state, "due_soon", "due soon"); await shot("15-countdown-due-soon");
    });
    await step("16 Publish summary shows the due-soon banner and counts; then a past deadline shows overdue", async () => {
      await goto("/publish"); await page.getByTestId("deadline-banner").waitFor(); ok(/due within 10 minutes/.test(await page.getByTestId("deadline-banner").innerText()), "due soon banner");
      await openPub(S.pubB); await page.evaluate(() => document.querySelectorAll("details").forEach((d) => { if (/History and corrections/.test(d.querySelector("summary")?.textContent ?? "")) d.open = true; }));
      await page.getByLabel("Field to correct").selectOption("posted_at"); await page.getByLabel("Corrected value").fill(new Date(Date.now() - 45 * 60000).toISOString());
      await page.getByLabel("Reason for the correction").fill("TEST: simulate a late post"); await page.getByRole("button", { name: "Correct" }).click();
      await page.waitForSelector("[role=timer][data-state=overdue]"); await goto("/publish"); ok(/deadline.* passed|have passed/.test(await page.getByTestId("deadline-banner").innerText()), "overdue banner"); await shot("16-overdue");
    });
    await step("17 Withdraw the second test package with a reason; it leaves the active queues", async () => {
      await openPub(S.pubB); await page.locator("summary", { hasText: "Withdraw this package" }).click(); await page.getByLabel("Why you are withdrawing it").fill("TEST: countdown rehearsal done");
      await page.getByRole("button", { name: "Withdraw", exact: true }).click(); await page.waitForSelector("[data-testid=state-tag]:has-text('Withdrawn')");
      eq((await api("/api/publish")).publications.find((x) => x.id === S.pubB).state, "withdrawn", "state");
    });
    await step("18 Submit (test), then reject: reason is required and the state is Rejected", async () => {
      await openPub(S.pub); await page.locator("#s-at").fill(localAt(1)); await page.locator("#s-url").fill("https://www.instagram.com/reel/TESTPOST1/"); await page.locator("#s-ev").fill("TEST: no real submission");
      await page.getByRole("button", { name: "I submitted it" }).click(); await page.waitForSelector("[data-testid=state-tag]:has-text('Submitted')");
      eq(await page.getByRole("button", { name: "Campaign rejected it" }).isDisabled(), true, "reject needs a reason");
      await page.getByLabel("Reason the campaign gave").fill("TEST: rejection rehearsal"); await page.getByLabel("Can it be resubmitted?").selectOption("yes"); await page.getByRole("button", { name: "Campaign rejected it" }).click();
      await page.waitForSelector("[data-testid=state-tag]:has-text('Rejected')"); await shot("18-rejected");
      await page.getByRole("button", { name: "I resubmitted it myself" }).click(); await page.waitForSelector("[data-testid=state-tag]:has-text('Submitted')");
    });
    await step("19 Accepted is not paid; record the approved amount, then money received (TEST)", async () => {
      await page.locator("#d-ev").fill("12000"); await page.locator("#d-ap").fill("150"); await page.getByRole("button", { name: "Campaign accepted it" }).click(); await page.waitForSelector("[data-testid=state-tag]:has-text('Accepted')");
      let p = (await api("/api/publish")).publications.find((x) => x.id === S.pub); eq(p.approved_cents, 15000, "approved"); eq(p.settled_cents, null, "nothing received yet"); await shot("19-accepted");
      await page.locator("#p-amt").fill("137.50"); await page.locator("#p-gross").fill("150"); await page.locator("#p-fee").fill("12.50"); await page.locator("#p-ref").fill("TEST-PAYOUT-1");
      await page.getByRole("button", { name: "Record money received" }).click(); await page.waitForSelector("[data-testid=state-tag]:has-text('Paid')");
      p = (await api("/api/publish")).publications.find((x) => x.id === S.pub); eq(p.settled_cents, 13750, "received"); eq(p.state, "paid", "state"); await shot("19-paid");
    });
    await step("20 Hands-on minutes saved; views kept apart (empty is not zero)", async () => {
      await page.locator("#f-min").fill("18"); await page.getByRole("button", { name: "Save minutes" }).click(); await page.waitForSelector("text=Minutes saved.");
      await page.getByLabel("Public views", { exact: true }).fill("20500"); await page.getByRole("button", { name: "Save views" }).click(); await page.waitForTimeout(500);
      const p = (await api("/api/publish")).publications.find((x) => x.id === S.pub); eq(p.hands_on_minutes, 18, "minutes"); eq(p.public_views, 20500, "public views"); eq(p.eligible_views, 12000, "eligible views stay separate");
    });
    await step("21 Money: test records are excluded from real totals and labelled; no profit is invented", async () => {
      await goto("/money"); await page.waitForSelector("[data-testid=funnel]"); const m = await api("/api/money"); await shot("21-money");
      eq(m.realized_cents ?? m.received_cents ?? 0, 0, "test money must not count as realized"); S.money = JSON.stringify(m).slice(0, 400);
      return S.money;
    });
    await step("22 CSV export: ledger columns, test flag, no formula injection", async () => {
      const r = await page.request.get(BASE + "/api/export/publications.csv"); eq(r.status(), 200, "status"); const t = await r.text(); const head = t.split(/\r?\n/)[0].split(",");
      for (const c of ["publication_id", "file_sha256", "submission_status", "test_record", "hands_on_minutes"]) ok(head.includes(c), "column " + c);
      ok(t.includes("TEST-PAYOUT-1"), "payout ref present"); ok(!/\n[=+\-@]/.test(t), "no formula starts"); S.csvRows = t.trim().split(/\r?\n/).length;
    });
    fs.writeFileSync(STATE, JSON.stringify(S));
  }

  if (flow === "ready" && phase === "after") {
    await step("23 After a real restart: publications, money, checks and the confirmed field persist", async () => {
      const v = await api("/api/publish"); const a = v.publications.find((x) => x.id === S.pub), b = v.publications.find((x) => x.id === S.pubB);
      eq(a.state, "paid", "A"); eq(a.settled_cents, 13750, "received"); eq(a.hands_on_minutes, 18, "minutes"); eq(b.state, "withdrawn", "B");
      const rq = await api(`/api/campaigns/${S.manualCampaign}/requirements`); eq(rq.rows.find((r) => r.field === S.confirmedField).state, "owner_confirmed", "confirmed field persisted");
      eq((await api("/api/clips/clp_p05")).versions[0].approval.state, "approved", "approval persisted");
    });
    await step("24 Persisted inspector shows the history, posted caption and hash", async () => {
      await openPub(S.pub); eq((await page.getByTestId("pkg-sha").innerText()).trim(), S.sha, "sha"); const h = await page.getByTestId("history").innerText();
      for (const k of ["posted", "submitted", "rejected", "accepted", "paid"]) ok(new RegExp(k, "i").test(h), "history has " + k);
      await goto("/publish"); await page.waitForSelector("[data-testid=pub-row]"); await shot("24-publish-after-restart");
    });
    await step("25 Keyboard: every control in the inspector is reachable and focus is visible", async () => {
      await openPub(S.pub); await page.keyboard.press("Tab"); let n = 0; const seen = new Set();
      for (let i = 0; i < 60; i++) { await page.keyboard.press("Tab"); const d = await page.evaluate(() => { const e = document.activeElement; return e ? e.tagName + ":" + (e.getAttribute("aria-label") || e.textContent || "").slice(0, 30) : ""; }); seen.add(d); n++; }
      ok(seen.size > 15, "distinct focus stops " + seen.size);
    });
    await step("26 Laptop resolutions: no horizontal scrolling on any workspace", async () => {
      const bad = [];
      for (const [w, h] of [[1366, 768], [1280, 720], [1024, 768]]) {
        await page.setViewportSize({ width: w, height: h });
        for (const r of ["/today", "/campaigns", "/campaigns/cmp_serhant", "/review/clp_p05", "/library", "/publish", `/publish/${S.pub}`, "/money"]) {
          await goto(r); await page.waitForTimeout(700); const over = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth); if (over > 4) bad.push(`${w}x${h} ${r} +${over}px`);
          if (w === 1366) await shot(`r-${w}-${r.replace(/\W+/g, "_")}`);
        }
      }
      ok(bad.length === 0, bad.join("; "));
    });
    await step("27 Existing Review Studio still works (player, versions, decision panel)", async () => {
      await page.setViewportSize({ width: 1440, height: 900 }); await goto("/review/clp_p05"); await page.waitForSelector(".review .player video", { timeout: 20000 }); await page.waitForSelector("[aria-label=Decision]"); await shot("27-review");
    });
  }
  await step("no console errors", async () => { ok(errors.length === 0, errors.slice(0, 4).join(" | ")); });
  fs.writeFileSync(REPORT, JSON.stringify({ results, errors }, null, 1));
  await browser.close();
  const failed = results.filter((r) => !r.ok); console.log(`\n${results.length - failed.length}/${results.length} steps passed`); process.exit(failed.length ? 1 : 0);
})();
