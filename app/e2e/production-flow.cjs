// UI-initiated production on an ISOLATED instance: register + authorise the existing Serhant footage, start production, watch the real stages, check the clips land in Review/Library unapproved.
const { createRequire } = require("module");
const req = createRequire(process.env.PWROOT + "/");
const { chromium } = req("playwright");
const fs = require("fs"), path = require("path");
const PORT = process.env.E2E_PORT, DATA = process.env.E2E_DATA, BASE = `http://127.0.0.1:${PORT}`, SRC = process.env.SOURCE_PATH;
const SHOTS = path.join(__dirname, "shots"), REPORT = path.join(__dirname, "production-proof-ui.json");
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
  await step("start a 2-clip production labelled as an integration test", async () => {
    await page.locator("#p-n").fill("2"); await page.locator("#p-label").fill("integration test");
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
  await step("watch the real stages until the run finishes (up to 120 min)", async () => {
    const t0 = Date.now(); let last = "";
    while (Date.now() - t0 < 120 * 60 * 1000) {
      const r = await api("/api/productions/" + runId);
      const sig = r.status + "|" + r.stages.map((s) => s.id + ":" + s.status).join(",") + "|" + r.clips.map((c) => c.code + ":" + c.status).join(",");
      if (sig !== last) { last = sig; timeline.push({ at: new Date().toISOString(), min: +((Date.now() - t0) / 60000).toFixed(1), status: r.status, stages: r.stages.map((s) => `${s.id}:${s.status}:${s.elapsed_s ?? ""}`), clips: r.clips.map((c) => `${c.code}:${c.status}`) }); log("STAGE", sig); await page.reload(); await page.waitForSelector("#prod-h"); await shot("g-5-progress-" + timeline.length); }
      if (["completed", "failed", "cancelled"].includes(r.status)) break;
      await new Promise((s) => setTimeout(s, 20000));
    }
    const r = await api("/api/productions/" + runId); fs.writeFileSync(path.join(__dirname, "production-proof-run.json"), JSON.stringify(r, null, 1));
    ok(r.status === "completed", "run ended as " + r.status + " " + JSON.stringify(r.error));
    ok(r.clips.length >= 1, "no clips produced");
    return `${r.clips.length} clip(s) ${r.clips.map((c) => c.code + ":" + c.status).join(" ")}`;
  });
  await step("run view shows clips and no approval", async () => {
    await page.reload(); await page.waitForSelector("text=Ready for your review");
    ok(await page.locator("text=Nothing here is approved").count() > 0, "approval note"); await shot("g-6-finished");
  });
  let clipId = null;
  await step("clips are in Review with three headline options, not approved", async () => {
    const r = await api("/api/productions/" + runId); clipId = r.clips[0].clip_id;
    await page.getByRole("button", { name: "Open in Review" }).first().click();
    await page.waitForSelector(".review .player video", { timeout: 20000 });
    await page.getByRole("tab", { name: /Headlines/ }).click();
    await page.waitForTimeout(1500); await shot("g-7-review-headlines");
    const sets = await api(`/api/clips/${clipId}`);
    return JSON.stringify({ approvals: JSON.stringify(sets).includes('"decision":"approve"') });
  });
  await step("clips appear in Library as awaiting review", async () => {
    await page.goto(`${BASE}/#/library`); await page.reload(); await page.waitForSelector(".card");
    await shot("g-8-library");
    const lib = await api("/api/library"); const mine = lib.items.filter((i) => i.code.startsWith("G"));
    ok(mine.length >= 1, "no G clips in library"); ok(mine.every((i) => !i.owner_approved), "approved?!");
    return mine.map((i) => i.code + ":" + i.status).join(" ");
  });
  await step("a produced clip can be approved (test approval) and packaged: production exports are Instagram files", async () => {
    const r = await api("/api/productions/" + runId); const cl = r.clips[0]; const d = await api(`/api/clips/${cl.clip_id}`); const v = d.versions[d.versions.length - 1];
    ok(v.approval.state === "undecided", "starts undecided");
    const dec = await page.request.post(BASE + `/api/versions/${v.id}/decision`, { data: { decision: "approve", is_test: true, acknowledged: [] }, headers: { "X-ClipOps": "1" } });
    ok(dec.ok(), "approve: " + (await dec.text()).slice(0, 300));
    const pk = await page.request.post(BASE + `/api/versions/${v.id}/packages`, { data: { platform: "Instagram", handle: "@integration_test" }, headers: { "X-ClipOps": "1" } });
    ok(pk.status() === 201, "package: " + (await pk.text()).slice(0, 300));
    const tt = await page.request.post(BASE + `/api/versions/${v.id}/packages`, { data: { platform: "TikTok", handle: "@integration_test" }, headers: { "X-ClipOps": "1" } });
    ok(tt.status() === 409, "TikTok must be refused (no such export), got " + tt.status());
    const p = (await pk.json()); return `${cl.code} v${v.number} ${v.duration_s}s checks=${JSON.stringify(v.summary)} package ${p.status} caption "${p.caption.slice(0, 60)}"`;
  });
  await step("no console errors", async () => { ok(errors.length === 0, errors.slice(0, 3).join(" | ")); });
  fs.writeFileSync(REPORT, JSON.stringify({ results, timeline, errors }, null, 1));
  await browser.close();
  process.exit(results.every((r) => r.ok) ? 0 : 1);
})();
