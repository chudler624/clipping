// Playwright flow against an isolated instance. Phase 1: real review + revision + render + compare + approval. Phase 2: after a real server restart.
const { createRequire } = require("module");
const req = createRequire(process.env.PWROOT + "/");
const { chromium } = req("playwright");
const fs = require("fs"), path = require("path"), crypto = require("crypto"), http = require("http");
const PORT = process.env.E2E_PORT, DATA = process.env.E2E_DATA, BASE = `http://127.0.0.1:${PORT}`;
const SHOTS = path.join(__dirname, "shots"), STATE = path.join(__dirname, "state.json"), REPORT = path.join(__dirname, "report-" + process.argv[2] + ".json");
fs.mkdirSync(SHOTS, { recursive: true });
const results = [];
let page, ctx, errors = [];
const sha = (p) => crypto.createHash("sha256").update(fs.readFileSync(p)).digest("hex");
async function step(name, fn) {
  const t0 = Date.now();
  try { const detail = await fn(); results.push({ name, ok: true, secs: +((Date.now() - t0) / 1000).toFixed(1), detail: detail ?? "" }); console.log("PASS", name, detail ?? ""); }
  catch (e) { results.push({ name, ok: false, secs: +((Date.now() - t0) / 1000).toFixed(1), error: String(e.message || e).slice(0, 400) }); console.log("FAIL", name, String(e.message || e).slice(0, 400)); try { await page.screenshot({ path: path.join(SHOTS, "FAIL-" + name.replace(/\W+/g, "_") + ".png") }); } catch {} }
}
const eq = (a, b, m) => { if (a !== b) throw new Error(`${m}: expected ${JSON.stringify(b)}, got ${JSON.stringify(a)}`); };
const near = (a, b, tol, m) => { if (!(Math.abs(a - b) <= tol)) throw new Error(`${m}: expected ~${b} (±${tol}), got ${a}`); };
const ok = (c, m) => { if (!c) throw new Error(m); };
const shot = (n) => page.screenshot({ path: path.join(SHOTS, n + ".png") });
const api = async (p) => (await page.request.get(BASE + p)).json();
const vel = (sel) => page.evaluate((s) => { const v = document.querySelector(s); return v ? { t: v.currentTime, d: v.duration, r: v.readyState, paused: v.paused } : null; }, sel);

async function open(token, route) {
  await page.goto(`${BASE}/auth/${token}`);
  await page.goto(`${BASE}/#${route}`);
  await page.reload();
  await page.waitForSelector(".review .player video", { timeout: 15000 });
  await page.waitForFunction(() => { const v = document.querySelector(".player video"); return v && v.readyState >= 2; }, null, { timeout: 15000 });
}
async function preview(text) {
  await page.locator("#rev-text").fill(text);
  await page.getByRole("button", { name: "Preview the change" }).click();
  await page.waitForSelector("section[aria-label='Interpreted request']", { timeout: 10000 });
}
async function waitReady(label, ms = 300000) { await page.waitForSelector("text=New version ready", { timeout: ms }); }

(async () => {
  const phase = process.argv[2];
  const token = fs.readFileSync(path.join(DATA, "auth", "session-token"), "utf8").trim();
  const browser = await chromium.launch();
  ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  page = await ctx.newPage();
  page.on("pageerror", (e) => errors.push("pageerror: " + e.message));
  page.on("console", (m) => { if (m.type() === "error") errors.push("console: " + m.text()); });
  const S = phase === "phase2" ? JSON.parse(fs.readFileSync(STATE, "utf8")) : {};

  if (phase === "phase1") {
    await step("security: unauthenticated API and media are refused", async () => {
      const anon = await browser.newContext(); const r1 = await anon.request.get(BASE + "/api/clips"); const r2 = await anon.request.get(BASE + "/media/versions/x");
      eq(r1.status(), 401, "api"); eq(r2.status(), 401, "media"); await anon.close();
    });
    await step("security: wrong Host header is refused", async () => {
      const code = await new Promise((res) => { http.get({ host: "127.0.0.1", port: PORT, path: "/api/health", headers: { Host: "evil.example" } }, (r) => res(r.statusCode)); });
      eq(code, 403, "host");
    });
    await step("app opens; P05 is in the queue as an unapproved, imported version 1", async () => {
      await open(token, "/review/clp_p05");
      const d = await api("/api/clips/clp_p05");
      eq(d.versions.length, 1, "versions"); eq(d.versions[0].kind, "import", "kind"); eq(d.versions[0].approval.state, "undecided", "approval");
      eq(await page.getByRole("button", { name: /^P05:/ }).count(), 1, "queue item");
      S.v1 = d.versions[0].id; S.v1sha = d.versions[0].sha256; await shot("01-review-v1");
      return `v1 ${S.v1sha.slice(0, 12)} ${d.versions[0].duration_s}s`;
    });
    await step("video plays: real playback advances and reports the real duration", async () => {
      const before = await vel(".player video"); near(before.d, 39.03, 0.1, "duration");
      await page.getByRole("button", { name: "Play" }).click(); await page.waitForTimeout(1800);
      const mid = await vel(".player video"); ok(mid.t > 1.0 && !mid.paused, `playing: ${JSON.stringify(mid)}`);
      await page.keyboard.press("Space"); await page.waitForTimeout(250);
      const p = await vel(".player video"); ok(p.paused, "Space pauses");
      return `t=${mid.t.toFixed(2)} duration=${before.d}`;
    });
    await step("keyboard: frame step, second step, clip navigation", async () => {
      await page.getByRole("button", { name: "Back one frame" }).click(); const a = await vel(".player video");
      await page.locator(".scrub input").fill("4.2"); await page.waitForTimeout(300);
      const pos = async () => parseFloat(await page.locator(".scrub input").inputValue());   // the app's own cursor (the browser snaps video.currentTime to its decoded frames)
      const t0 = await pos(); await page.keyboard.press("ArrowRight"); await page.waitForTimeout(250); const t1 = await pos();
      near(t1 - t0, 1 / 30, 0.012, "one frame"); await page.keyboard.press("Shift+ArrowRight"); await page.waitForTimeout(250);
      near((await pos()) - t1, 1.0, 0.02, "one second (30 frames)");
      near((await vel(".player video")).t, await pos(), 0.1, "video follows the cursor");
      await page.keyboard.press("ArrowDown"); await page.waitForTimeout(1200); ok(page.url().includes("clp_p06"), "ArrowDown goes to the next clip: " + page.url());
      await page.keyboard.press("ArrowUp"); await page.waitForTimeout(1200); ok(page.url().includes("clp_p05"), "ArrowUp comes back");
    });
    await step("timestamped note is saved, shown, and survives a refresh", async () => {
      await page.locator(".scrub input").fill("4.2"); await page.waitForTimeout(300);
      await page.keyboard.press("c"); await page.locator("#note-text").fill("The premise lands here; do not lose this part");
      await page.getByRole("button", { name: /Add note at/ }).click(); await page.waitForSelector("text=The premise lands here");
      await page.reload(); await page.waitForSelector("text=The premise lands here", { timeout: 10000 });
      const d = await api("/api/clips/clp_p05"); eq(d.comments.length, 1, "comments"); near(d.comments[0].t_start, 4.2, 0.05, "timestamp");
    });
    await step("unsupported request (music) is named back, never substituted", async () => {
      await open(token, "/review/clp_p05");
      await preview("add some upbeat music");
      await page.waitForSelector("text=Not done"); ok(await page.getByText("rights record").count() > 0, "reason shown");
      eq(await page.getByRole("button", { name: /^Render v/ }).count(), 0, "no render button");
      await page.getByRole("button", { name: "Dismiss" }).click(); await shot("02-unsupported");
    });
    await step("ambiguous request asks a question instead of guessing", async () => {
      await preview("shorten the headline"); await page.waitForSelector("text=What should the new headline say");
      eq(await page.getByRole("button", { name: /^Render v/ }).count(), 0, "no render button"); await page.getByRole("button", { name: "Dismiss" }).click();
    });
    await step("headline revision is interpreted and shown for confirmation (nothing rendered yet)", async () => {
      await preview("Change the headline to \"Regret what you didn't try\" and keep everything else exactly the same.");
      await page.waitForSelector("text=Change headline"); await page.waitForSelector("text=Stays exactly the same");
      ok(await page.getByRole("button", { name: "Render v2" }).isEnabled(), "render enabled");
      const today = await api("/api/today"); eq(today.active_jobs.filter((j) => j.kind === "render_revision").length, 0, "no render job queued before confirmation");
      await shot("03-interpretation");
    });
    await step("owner authorises: a persistent job starts and survives a browser refresh", async () => {
      await page.getByRole("button", { name: "Render v2" }).click();
      await page.waitForSelector("section[aria-live='polite']", { timeout: 10000 });
      const j1 = (await api("/api/today")).active_jobs.filter((j) => j.kind === "render_revision"); eq(j1.length, 1, "one render job");
      S.job = j1[0].id;
      await page.reload(); await page.waitForSelector("section[aria-live='polite']", { timeout: 10000 });
      const t = await page.locator("footer.status").innerText(); ok(/Rendering a revision|Checking a clip|Worker idle/.test(t), "status bar reflects the worker");
      await shot("04-job-running");
      return "job " + S.job;
    });
    await step("worker renders with the real engine; v2 appears with its own file", async () => {
      await waitReady();
      const d = await api("/api/clips/clp_p05"); eq(d.versions.length, 2, "versions"); const v2 = d.versions[1];
      eq(v2.number, 2, "number"); ok(v2.id !== S.v1 && v2.sha256 !== S.v1sha, "distinct identity and file"); eq(v2.headline, "Regret what you didn't try", "headline");
      eq(v2.approval.state, "undecided", "no inherited approval"); eq(v2.kind, "revision", "kind"); eq(v2.parent_version_id, S.v1, "parent");
      S.v2 = v2.id; S.v2sha = v2.sha256; near(v2.duration_s, 39.03, 0.1, "duration");
      const file = path.join(DATA, "versions", v2.id, "clip.mp4"); eq(sha(file), v2.sha256, "registered hash == file on disk");
      eq(d.checks[v2.id].filter((c) => c.severity === "mandatory" && c.status !== "pass").length, 0, "all required checks pass");
      return `v2 ${v2.sha256.slice(0, 12)} ${v2.duration_s}s`;
    });
    await step("v2 plays and shows the revised headline; original v1 is unchanged", async () => {
      await page.waitForTimeout(1500);
      eq(await page.locator(".vers button[aria-pressed=true]").first().innerText(), "v2", "auto-selected v2");
      await page.waitForFunction(() => { const v = document.querySelector(".player video"); return v && v.readyState >= 2; });
      near((await vel(".player video")).d, 39.03, 0.1, "v2 duration"); await page.getByRole("button", { name: "Play" }).click(); await page.waitForTimeout(1500);
      ok((await vel(".player video")).t > 0.8, "v2 plays"); await page.keyboard.press("Space"); await page.locator(".scrub input").fill("2"); await page.waitForTimeout(500);
      await shot("05-v2");
      eq((await api("/api/clips/clp_p05")).versions[0].sha256, S.v1sha, "v1 hash in the database");
    });
    await step("checks tab: required checks pass on the new file; requested change is verified in the render", async () => {
      await page.getByRole("tab", { name: "Checks" }).click(); await page.waitForSelector("text=Headline in the rendered file");
      eq(await page.locator(".chk", { hasText: "Failed" }).count(), 0, "no failed checks");
      ok(await page.getByText("Not checked").count() > 0, "disclosure overlay is honestly 'Not checked'"); await shot("06-checks");
      await page.getByRole("tab", { name: "Notes" }).click();
    });
    await step("compare v2 with v1: both play; openings mode and source-alignment mode", async () => {
      await page.locator("#cmp").selectOption({ index: 1 }); await page.waitForTimeout(1500);
      eq(await page.locator(".player video").count(), 2, "two players");
      for (const i of [0, 1]) near((await page.locator(".player video").nth(i).evaluate((v) => v.duration)), 39.03, 0.1, "dur " + i);
      await page.getByRole("button", { name: "Compare openings" }).click(); await page.waitForSelector("text=starts at its own opening");
      await page.getByRole("button", { name: "Align source moment" }).click(); await page.waitForSelector("text=same moment of the original episode");
      await page.locator(".scrub input").evaluate((el) => { const set = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set; set.call(el, String(2935.07 + 10)); el.dispatchEvent(new Event("input", { bubbles: true })); });
      await page.waitForTimeout(600);
      const a = await page.locator(".player video").nth(0).evaluate((v) => v.currentTime), b = await page.locator(".player video").nth(1).evaluate((v) => v.currentTime);
      near(a, 10, 0.3, "A at the same source moment"); near(b, 10, 0.3, "B at the same source moment"); await shot("07-compare-source");
    });
    await step("approval: v2 gets its own, labelled test approval; nothing is published; v1 is unaffected", async () => {
      await page.locator("#cmp").selectOption({ value: "" });
      eq(await page.locator(".vers button[aria-pressed=true]").first().innerText(), "v2", "viewing v2");
      await page.getByRole("button", { name: "Approve v2" }).click();
      await page.getByLabel(/Record as a test approval/).check(); await page.getByRole("button", { name: "Confirm approval" }).click();
      await page.waitForSelector("text=v2: Approved"); await page.waitForSelector("text=Test record");
      ok(await page.getByText("does not publish it").count() > 0, "publish disclaimer visible"); await shot("08-approved-test");
      const d = await api("/api/clips/clp_p05"); eq(d.versions[0].approval.state, "undecided", "v1 undecided"); eq(d.versions[1].approval.state, "approved", "v2 approved"); eq(d.versions[1].approval.is_test, true, "labelled test"); eq(d.versions[1].approval.published, false, "not published");
      eq(d.versions[1].approval.sha256, S.v2sha, "approval bound to v2 file hash");
    });
    await step("duration warning: a 15.7 s start-at-line revision shows your preference, not a campaign violation", async () => {
      await page.getByRole("tab", { name: "Notes" }).click();
      await preview("Start at \"I'd rather regret\"");
      await page.waitForSelector("text=Your preference:"); ok(await page.getByText("not a campaign rule").count() > 0, "preference vs campaign wording");
      ok(await page.getByRole("button", { name: "Render v3" }).isEnabled(), "still renderable"); await shot("09-duration-warning");
      await page.getByRole("button", { name: "Render v3" }).click(); await waitReady();
      const d = await api("/api/clips/clp_p05"); const v3 = d.versions[2]; eq(v3.number, 3, "v3"); near(v3.duration_s, 15.67, 0.2, "duration");
      eq(v3.approval.state, "undecided", "v3 does not inherit v2's approval"); S.v3 = v3.id; S.v3sha = v3.sha256; S.v3start = v3.source_start;
      ok(d.checks[v3.id].some((c) => c.id === "duration.owner_preference" && c.status === "warn"), "owner preference flagged");
      eq(d.checks[v3.id].filter((c) => c.severity === "mandatory" && c.status === "fail").length, 0, "no required failures");
      return `v3 ${v3.duration_s}s`;
    });
    await step("approving the short clip needs explicit acceptance of the preference flag", async () => {
      await page.waitForTimeout(1500);
      eq(await page.locator(".vers button[aria-pressed=true]").first().innerText(), "v3", "viewing v3");
      await page.getByRole("button", { name: "Approve v3" }).click();
      ok(await page.getByRole("button", { name: "Confirm approval" }).isDisabled(), "confirm disabled until the flag is accepted");
      const r = await page.request.post(BASE + `/api/versions/${S.v3}/decision`, { data: { decision: "approve", is_test: true }, headers: { "X-ClipOps": "1" } });
      eq(r.status(), 409, "API refuses too"); eq((await r.json()).error.code, "acknowledgement_required", "code");
      await page.getByLabel(/I accept this flag/).check(); await page.getByLabel(/Record as a test approval/).check();
      await page.getByRole("button", { name: "Confirm approval" }).click(); await page.waitForSelector("text=v3: Approved"); await shot("10-v3-approved-with-ack");
      const a = (await api("/api/clips/clp_p05")).versions[2].approval; ok(a.acknowledged.includes("duration.owner_preference"), "acknowledgement recorded");
    });
    await step("compare v3 against v1 at the same source moment (v3 starts later in the episode)", async () => {
      await page.locator("#cmp").selectOption({ index: 0 }).catch(() => {}); await page.locator("#cmp").selectOption({ label: "v1" }); await page.getByRole("button", { name: "Align source moment" }).click(); await page.waitForTimeout(800);
      ok(await page.getByText("does not include this moment").count() > 0, "v3 pane says it does not include the early moment");
      await page.locator(".scrub input").evaluate((el) => { const set = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set; set.call(el, "2960"); el.dispatchEvent(new Event("input", { bubbles: true })); });
      await page.waitForTimeout(700);
      const a = await page.locator(".player video").nth(0).evaluate((v) => v.currentTime), b = await page.locator(".player video").nth(1).evaluate((v) => v.currentTime);
      near(a, 2960 - S.v3start, 0.35, "v3 local time"); near(b, 2960 - 2935.07, 0.35, "v1 local time"); await shot("11-compare-v3-v1-source");
    }).catch(() => {});
    for (const [w, h] of [[1440, 900], [1280, 720], [1024, 768]]) {
      await step(`layout at ${w}x${h}: nothing overflows the viewport`, async () => {
        await page.setViewportSize({ width: w, height: h }); await page.waitForTimeout(500);
        const o = await page.evaluate(() => ({ sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth, player: document.querySelector(".player").getBoundingClientRect().toJSON() }));
        ok(o.sw <= o.cw + 1, `horizontal overflow ${o.sw} > ${o.cw}`); ok(o.player.height > 250, "player is a usable size: " + o.player.height); await shot(`12-layout-${w}x${h}`);
      });
    }
    await step("no console errors or page errors during the whole flow", async () => { eq(errors.length, 0, "errors: " + errors.join(" | ")); });
    fs.writeFileSync(STATE, JSON.stringify(S, null, 1));
  }

  if (phase === "phase2") {
    await step("after restart: all three versions, decisions and notes persisted", async () => {
      await open(token, "/review/clp_p05"); const d = await api("/api/clips/clp_p05");
      eq(d.versions.map((v) => v.number).join(","), "1,2,3", "versions"); eq(d.versions[0].sha256, S.v1sha, "v1 hash"); eq(d.versions[1].sha256, S.v2sha, "v2 hash"); eq(d.versions[2].sha256, S.v3sha, "v3 hash");
      eq(d.versions.map((v) => v.approval.state).join(","), "undecided,approved,approved", "approvals"); eq(d.versions.map((v) => v.approval.is_test).join(","), "false,true,true", "all approvals are test records");
      eq(d.comments.length, 1, "note persisted"); eq(d.revisions.filter((r) => r.status === "completed").length, 2, "two completed revisions"); eq(d.revisions.filter((r) => r.job && r.job.status === "succeeded").length, 2, "jobs persisted");
      const t = await api("/api/today"); eq(t.owner_approved, 0, "test approvals are not counted as owner approvals"); eq(t.active_jobs.length, 0, "no active jobs");
      for (const v of d.versions) { const f = v.id === S.v1 ? null : path.join(DATA, "versions", v.id, "clip.mp4"); if (f) eq(sha(f), v.sha256, "file on disk matches registered hash " + v.number); }
      await shot("13-after-restart");
    });
    await step("after restart: v2 still plays", async () => {
      await page.locator(".vers button", { hasText: "v2" }).click(); await page.waitForFunction(() => { const v = document.querySelector(".player video"); return v && v.readyState >= 2; });
      await page.waitForSelector("text=v2: Approved"); await page.waitForSelector("text=Test record"); near((await vel(".player video")).d, 39.03, 0.1, "duration");
    });
    await step("write protections over HTTP", async () => {
      let r = await page.request.post(BASE + `/api/versions/${S.v2}/decision`, { data: { decision: "reject" } }); eq(r.status(), 403, "no CSRF header");
      r = await page.request.post(BASE + `/api/versions/${S.v2}/decision`, { data: { decision: "reject" }, headers: { "X-ClipOps": "1", Origin: "http://evil.example" } }); eq(r.status(), 403, "foreign origin");
      r = await page.request.get(BASE + "/media/versions/nonexistent"); eq(r.status(), 404, "unknown media id");
      r = await page.request.get(BASE + `/media/versions/${S.v2}`, { headers: { Range: "bytes=0-99" } }); eq(r.status(), 206, "range request");
      r = await page.request.post(BASE + `/api/clips/clp_p05/revisions`, { data: { base_version_id: S.v1, instruction: "x" }, headers: { "X-ClipOps": "1" } }); eq(r.status(), 409, "cannot revise an old version");
    });
    await step("no console errors after restart", async () => { eq(errors.length, 0, errors.join(" | ")); });
  }
  fs.writeFileSync(REPORT, JSON.stringify({ phase, at: new Date().toISOString(), results }, null, 1));
  await browser.close();
  const failed = results.filter((r) => !r.ok).length;
  console.log(`\n${phase}: ${results.length - failed}/${results.length} steps passed`);
  process.exit(failed ? 1 : 0);
})();
