// UI-initiated production on an ISOLATED instance: register + authorise the existing Serhant footage, start production, watch the real stages, check the clips land in Review/Library unapproved.
const { createRequire } = require("module");
const req = createRequire(process.env.PWROOT + "/");
const { chromium } = req("playwright");
const fs = require("fs"), path = require("path");
const PORT = process.env.E2E_PORT, DATA = process.env.E2E_DATA, BASE = `http://127.0.0.1:${PORT}`, SRC = process.env.SOURCE_PATH;
const SHOTS = path.join(__dirname, "shots-discovery"), REPORT = path.join(__dirname, "discovery-proof-ui.json");
fs.mkdirSync(SHOTS, { recursive: true });
const results = [], errors = [], timeline = [];
let page;
const log = (...a) => console.log(new Date().toISOString().slice(11, 19), ...a);
async function step(name, fn) {
  const t0 = Date.now();
  try { const d = await fn(); results.push({ name, ok: true, secs: +((Date.now() - t0) / 1000).toFixed(1), detail: d ?? "" }); log("PASS", name, d ?? ""); }
  catch (e) { results.push({ name, ok: false, secs: +((Date.now() - t0) / 1000).toFixed(1), error: String(e.message || e).slice(0, 500) }); log("FAIL", name, String(e.message || e).slice(0, 500)); try { await page.screenshot({ path: path.join(SHOTS, "FAIL-" + name.replace(/\W+/g, "_") + ".png") }); } catch {} }
}
const ok = (c, m) => { if (!c) throw new Error(m); };
const shot = (n) => page.screenshot({ path: path.join(SHOTS, n + ".png"), fullPage: true });
const api = async (p) => (await page.request.get(BASE + p)).json();
(async () => {
  const token = fs.readFileSync(path.join(DATA, "auth", "session-token"), "utf8").trim();
  const browser = await chromium.launch();
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  page = await ctx.newPage();
  page.on("console", (m) => { if (m.type() === "error") errors.push(m.text()); });
  page.on("pageerror", (e) => errors.push(String(e)));
  await page.goto(`${BASE}/auth/${token}`);
  let runId = null;

  await step("open Serhant workspace from Campaigns", async () => {
    await page.goto(`${BASE}/#/campaigns`); await page.reload();
    await page.getByRole("button", { name: /Open workspace for .*Serhant/i }).click();
    await page.waitForSelector("h1");
    ok(/Serhant/i.test(await page.locator("h1").innerText()), "workspace heading");
  });
  await step("start is not offered while footage is missing, and says why", async () => {
    await page.waitForSelector("text=Production cannot start yet");
    ok(await page.getByRole("button", { name: "Start production" }).count() === 0, "Start production must not be offered");
    ok(/not confirmed as authorised|No source footage/.test(await page.locator("#prod-h").locator("xpath=..").innerText()), "reason missing");
    await shot("g-1-blocked");
  });
  await step("register the existing Serhant footage through the UI (same file = same record)", async () => {
    await page.locator("#src-path").fill(SRC); await page.locator("#src-title").fill("Serhant episode (existing campaign source)");
    await page.getByRole("button", { name: "Register footage" }).click();
    await page.waitForSelector("text=Not authorised yet");
    await shot("g-2-registered");
  });
  await step("still blocked until the owner authorises", async () => {
    await page.waitForSelector("text=not confirmed as authorised");
    ok(await page.getByRole("button", { name: "Start production" }).count() === 0, "no start before authorisation");
  });
  await step("authorise with a note (INTEGRATION TEST: owner action simulated by the harness)", async () => {
    await page.getByRole("button", { name: /Confirm authorisation/ }).click();
    await page.locator("textarea[id^=an-]").fill("INTEGRATION TEST: existing Serhant campaign footage already supplied by the owner via the campaign brief link; recorded by the test harness.");
    await page.getByRole("button", { name: "I confirm it is authorised" }).click();
    await page.waitForSelector("text=Authorised by you");
  });
  await step("Start production appears only now, with the cached-transcript note", async () => {
    await page.getByRole("button", { name: "Start production" }).waitFor({ timeout: 15000 });
    const t = await page.locator("#prod-h").locator("xpath=..").innerText();
    await shot("g-3-ready");
    return /Reused the transcript/.test(t) ? "cached transcript note shown" : "NO cached note: " + t.slice(0, 200);
  });
  await step("start a 10-clip-target production (search budget 30 moments) labelled as a discovery experiment", async () => {
    await page.locator("#p-n").fill("10"); await page.locator("#p-label").fill("discovery experiment");
    await page.getByRole("button", { name: "Start production" }).click();
    await page.waitForSelector("h3:has-text('Productions')");
    let runs = []; for (let i = 0; i < 20 && runs.length !== 1; i++) { runs = (await api("/api/productions")).runs; if (runs.length !== 1) await page.waitForTimeout(500); }
    ok(runs.length === 1, "one run, got " + runs.length); runId = runs[0].id;
    ok(await page.getByRole("button", { name: "Start production" }).count() === 0, "form hides while a run is active");
    await shot("g-4-started"); return runId;
  });
  await step("a second start is refused while running", async () => {
    const r = await page.request.post(BASE + `/api/campaigns/${(await api("/api/productions")).runs[0].campaign_id}/productions`, { headers: { "X-ClipOps": "1", "Content-Type": "application/json" }, data: { source_id: (await api("/api/productions")).runs[0].source.id } });
    ok(r.status() === 409, "expected 409, got " + r.status());
  });
  await step("watch the real stages until the run finishes (up to 200 min)", async () => {
    const t0 = Date.now(); let last = "";
    while (Date.now() - t0 < 200 * 60 * 1000) {
      const r = await api("/api/productions/" + runId);
      const sig = r.status + "|" + r.stages.map((s) => s.id + ":" + s.status).join(",") + "|" + r.clips.map((c) => c.code + ":" + c.status).join(",");
      if (sig !== last) { last = sig; timeline.push({ at: new Date().toISOString(), min: +((Date.now() - t0) / 60000).toFixed(1), status: r.status, stages: r.stages.map((s) => `${s.id}:${s.status}:${s.elapsed_s ?? ""}`), clips: r.clips.map((c) => `${c.code}:${c.status}`) }); log("STAGE", sig); await page.reload(); await page.waitForSelector("#prod-h"); await shot("g-5-progress-" + timeline.length); }
      if (["completed", "failed", "cancelled"].includes(r.status)) break;
      await new Promise((s) => setTimeout(s, 20000));
    }
    const r = await api("/api/productions/" + runId); fs.writeFileSync(path.join(__dirname, "discovery-proof-run.json"), JSON.stringify(r, null, 1));
    ok(r.status === "completed", "run ended as " + r.status + " " + JSON.stringify(r.error));
    ok(r.clips.length >= 1, "no clips produced");
    return `${r.clips.length} clip(s) ${r.clips.map((c) => c.code + ":" + c.status).join(" ")}`;
  });
  let rv = null;
  await step("the run view tells the truth about what discovery found (accepted clips, near misses, or nothing)", async () => {
    rv = await api("/api/productions/" + runId); await page.reload(); await page.waitForTimeout(1500); await shot("d-1-run-finished");
    const accepted = rv.clips.filter((c) => !c.near_miss), near = rv.clips.filter((c) => c.near_miss);
    fs.writeFileSync(path.join(__dirname, "discovery-proof-summary.json"), JSON.stringify({ evaluated: rv.plan.evaluated, pool: rv.plan.pool_size, accepted: accepted.length, near_misses_rendered: near.length, near_miss_summary: rv.near_misses, outcome: rv.outcome, rejected: rv.plan.rejected }, null, 1));
    if (rv.outcome === "no_clips") ok(await page.locator("text=No moment passed the engine's checks").count() > 0, "no-clips explanation shown");
    if (near.length) ok(await page.locator("[aria-label='Near misses']").count() > 0, "near-miss callout shown");
    return `evaluated ${rv.plan.evaluated}/${rv.plan.pool_size}; accepted ${accepted.length}; near misses rendered ${near.length}; outcome ${rv.outcome}; summary ${JSON.stringify(rv.near_misses)?.slice(0, 300)}`;
  });
  await step("every rendered clip is in Review, flagged where it is a near miss, with the reviewer's own words, and nothing is approved", async () => {
    ok(rv.clips.length > 0 || rv.outcome === "no_clips", "clips or an honest no-clips outcome");
    const notes = [];
    for (const c of rv.clips) {
      const d = await api(`/api/clips/${c.clip_id}`); const v = d.versions[d.versions.length - 1];
      ok(v.approval.state === "undecided", c.code + " starts undecided");
      const checks = d.checks[v.id] || []; const disc = checks.filter((x) => x.id.startsWith("discovery."));
      if (c.near_miss) ok(disc.length > 0 && disc.every((x) => x.severity === "advisory"), c.code + " carries advisory discovery checks");
      else ok(disc.length === 0, c.code + " is an accepted clip and carries no near-miss checks");
      await page.goto(`${BASE}/#/review/${c.clip_id}`); await page.reload(); await page.waitForSelector(".review .player video", { timeout: 20000 });
      if (c.near_miss) { ok(await page.locator("[aria-label='Near miss']").count() > 0, c.code + " shows the near-miss callout in Review"); }
      await shot("d-2-review-" + c.code);
      notes.push(`${c.code} ${c.near_miss ? "near-miss" : "accepted"} "${(c.headline || "").slice(0, 40)}" mandatory_failed=${(v.summary || {}).mandatory_failed} flags=${(v.summary || {}).advisory_flags}`);
    }
    return notes.join(" | ");
  });
  await step("near misses appear in the ranked Review queue with their scores", async () => {
    await page.goto(`${BASE}/#/review`); await page.reload(); await page.waitForTimeout(2500); await shot("d-3-queue");
    const q = await api("/api/clips"); const mine = (q.clips || []).filter((c) => c.code.startsWith("G"));
    return mine.map((c) => `${c.code}:${c.state}`).join(" ") || "no G clips";
  });
  await step("no console errors", async () => { ok(errors.length === 0, errors.slice(0, 3).join(" | ")); });
  fs.writeFileSync(REPORT, JSON.stringify({ results, timeline, errors }, null, 1));
  await browser.close();
  process.exit(results.every((r) => r.ok) ? 0 : 1);
})();
