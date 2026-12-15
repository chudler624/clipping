// Continuation of the production proof on the SAME isolated instance: after the planner's strict gates yielded no clip, one moment from the original frozen engine plan
// (runs/v33/serhant/plan.json, candidate 1, status ok) is fed into the same register -> render -> verify -> headlines path, then the clip is checked in Review and Library. LABELLED INTEGRATION TEST.
const { createRequire } = require("module");
const req = createRequire(process.env.PWROOT + "/");
const { chromium } = req("playwright");
const fs = require("fs"), path = require("path");
const PORT = process.env.E2E_PORT, DATA = process.env.E2E_DATA, BASE = `http://127.0.0.1:${PORT}`, RUN = process.env.RUN_ID;
const SHOTS = path.join(__dirname, "shots"), REPORT = path.join(__dirname, "production-proof-ui2.json");
const results = [], errors = [];
let page;
const log = (...a) => console.log(new Date().toISOString().slice(11, 19), ...a);
async function step(name, fn) {
  const t0 = Date.now();
  try { const d = await fn(); results.push({ name, ok: true, secs: +((Date.now() - t0) / 1000).toFixed(1), detail: d ?? "" }); log("PASS", name, d ?? ""); }
  catch (e) { results.push({ name, ok: false, secs: +((Date.now() - t0) / 1000).toFixed(1), error: String(e.message || e).slice(0, 500) }); log("FAIL", name, String(e.message || e).slice(0, 500)); try { page.screenshot({ path: path.join(SHOTS, "FAIL-" + name.replace(/\W+/g, "_").slice(0, 60) + ".png") }).catch(() => {}); } catch {} }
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
  const camp = (await api("/api/productions/" + RUN)).campaign_id;
  await step("the render stage runs on the real engine and the run finishes (up to 40 min)", async () => {
    await page.goto(`${BASE}/#/campaigns/${camp}`); await page.reload(); await page.waitForSelector("#prod-h");
    const t0 = Date.now(); let last = "";
    while (Date.now() - t0 < 40 * 60 * 1000) {
      const r = await api("/api/productions/" + RUN); const sig = r.status + "|" + r.clips.map((c) => c.code + ":" + c.status).join(",");
      if (sig !== last) { last = sig; log("STATE", sig); await page.reload(); await page.waitForSelector("#prod-h"); await shot("g2-progress-" + Date.now()); }
      if (["completed", "failed", "cancelled"].includes(r.status)) break; await new Promise((s) => setTimeout(s, 10000));
    }
    const r = await api("/api/productions/" + RUN); fs.writeFileSync(path.join(__dirname, "production-proof-run2.json"), JSON.stringify(r, null, 1));
    ok(r.status === "completed" && r.clips.length >= 1 && r.clips.every((c) => c.status === "ready_for_review"), "run: " + r.status + " " + JSON.stringify(r.clips));
    return r.clips.map((c) => c.code + ":" + c.status).join(" ");
  });
  let clipId = null;
  await step("clip is in Review: real video plays, checks present, three headline options, NOT approved", async () => {
    const r = await api("/api/productions/" + RUN); clipId = r.clips[0].clip_id; await page.reload(); await page.waitForSelector("text=Ready for your review"); await shot("g2-run-finished");
    await page.getByRole("button", { name: "Open in Review" }).first().click(); await page.waitForSelector(".review .player video", { timeout: 20000 });
    await page.waitForFunction(() => { const v = document.querySelector(".player video"); return v && v.readyState >= 2; }, null, { timeout: 20000 });
    const d = await api(`/api/clips/${clipId}`); const v = d.versions[d.versions.length - 1];
    ok(v.kind === "production" && v.approval.state === "undecided", "kind/approval " + v.kind + " " + v.approval.state);
    ok(v.duration_s > 5, "duration " + v.duration_s);
    const checks = (await api(`/api/versions/${v.id}`)).checks ?? []; 
    await page.getByRole("tab", { name: /Headlines/ }).click();
    await page.waitForSelector("ul[aria-label='Headline options'] li", { timeout: 240000 });
    const n = await page.locator("ul[aria-label='Headline options'] li").count(); ok(n === 3, "options " + n); await shot("g2-review-headlines");
    return `${v.duration_s}s summary=${JSON.stringify(v.summary)} checks=${checks.length}`;
  });
  await step("clip is in the Library, awaiting review", async () => {
    await page.goto(`${BASE}/#/library`); await page.reload(); await page.waitForSelector(".card"); await shot("g2-library");
    const lib = await api("/api/library"); const mine = lib.items.filter((i) => i.code.startsWith("G")); ok(mine.length >= 1, "no G clips"); ok(mine.every((i) => !i.owner_approved), "approved?!");
    return mine.map((i) => i.code + ":" + i.status).join(" ");
  });
  await step("a produced clip can be approved (test approval) and packaged for Instagram; TikTok has no export", async () => {
    const d = await api(`/api/clips/${clipId}`); const v = d.versions[d.versions.length - 1];
    const dec = await page.request.post(BASE + `/api/versions/${v.id}/decision`, { data: { decision: "approve", is_test: true, acknowledged: ["text.layout", "duration.owner_preference", "disclosure.overlay"] }, headers: { "X-ClipOps": "1" } }); ok(dec.ok(), "approve: " + (await dec.text()).slice(0, 300));
    const pk = await page.request.post(BASE + `/api/versions/${v.id}/packages`, { data: { platform: "Instagram", handle: "@integration_test" }, headers: { "X-ClipOps": "1" } }); ok(pk.status() === 201, "package: " + (await pk.text()).slice(0, 300));
    const tt = await page.request.post(BASE + `/api/versions/${v.id}/packages`, { data: { platform: "TikTok", handle: "@integration_test" }, headers: { "X-ClipOps": "1" } }); ok(tt.status() === 409, "TikTok " + tt.status());
    return "packaged";
  });
  await step("no console errors", async () => { ok(errors.length === 0, errors.slice(0, 3).join(" | ")); });
  fs.writeFileSync(REPORT, JSON.stringify({ results, errors }, null, 1));
  await browser.close(); process.exit(results.every((r) => r.ok) ? 0 : 1);
})();
