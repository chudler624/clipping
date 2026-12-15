// Story Edit workflows on an ISOLATED instance (a copy of the owner database). Real local models. Test records are labelled.
const { createRequire } = require("module");
const req = createRequire(process.env.PWROOT + "/");
const { chromium } = req("playwright");
const fs = require("fs"), path = require("path");
const PORT = process.env.E2E_PORT, DATA = process.env.E2E_DATA, BASE = `http://127.0.0.1:${PORT}`;
const phase = process.argv[2];
const SHOTS = path.join(__dirname, "shots"), STATE = path.join(__dirname, "story-state.json"), REPORT = path.join(__dirname, `story-report-${phase}.json`);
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
  page = await ctx.newPage();
  page.on("pageerror", (e) => errors.push("pageerror: " + e.message));
  page.on("console", (m) => { if (m.type() === "error" && !/Failed to load resource|net::ERR/.test(m.text())) errors.push("console: " + m.text()); });
  await page.goto(`${BASE}/auth/${token}`);
  const S = phase === "b_after" ? JSON.parse(fs.readFileSync(STATE, "utf8")) : {};
  const clipsApi = async (sort = "score_desc") => (await api(`/api/clips?sort=${sort}`)).clips;
  const queueCodes = async () => (await page.locator(".queue .qi").allInnerTexts()).map((t) => (t.match(/\b(P0\d|S\d)\b/) || [])[1]);

  if (phase === "b") {
    await step("B1 unscored clips are listed, labelled 'not scored', none has an invented score", async () => {
      await goto("/review"); await page.waitForSelector(".queue .qi");
      const cl = await clipsApi(); ok(cl.length >= 10, "clips " + cl.length); ok(cl.every((c) => c.assessment === null), "some clip already has an assessment");
      ok((await page.locator(".queue").innerText()).includes("Not scored yet"), "group heading missing"); await shot("b-1-unscored");
      return cl.length + " clips, 0 scored";
    });
    await step("B2 'Score unscored clips' runs the local model on every clip (UI-started, real model)", async () => {
      await page.getByRole("button", { name: "Score unscored clips" }).click();
      const t0 = Date.now();
      for (;;) { const cl = await clipsApi(); if (cl.every((c) => c.assessment)) break; ok(Date.now() - t0 < 600000, "scoring did not finish in 10 minutes"); await page.waitForTimeout(5000); }
      await page.reload(); await page.waitForSelector(".queue .qi"); await shot("b-2-scored");
      return `scored in ${Math.round((Date.now() - t0) / 1000)}s`;
    });
    await step("B3 default order is highest score first; blocked clip is visible, separate and last; ranking policy is shown", async () => {
      const cl = await clipsApi(); const pts = cl.filter((c) => !c.blocked).map((c) => c.assessment.awarded);
      ok(pts.every((p, i) => i === 0 || pts[i - 1] >= p), "API order not descending: " + pts);
      ok(cl[cl.length - 1].blocked && cl[cl.length - 1].code === "P07", "blocked clip not last: " + cl.map((c) => c.code));
      const ui = await queueCodes(); eq(JSON.stringify(ui), JSON.stringify(cl.map((c) => c.code)), "UI order matches API order");
      const q = await page.locator(".queue").innerText(); ok(q.includes("Blocked by a mandatory check") && q.includes("Ranked: provisional scores"), "group headings");
      ok(/Points that could not be assessed count as 0 for ordering only/.test(q), "policy text");
      return ui.join(" > ");
    });
    await step("B4 every score is labelled provisional with its coverage (caption accuracy and audio clarity need a person)", async () => {
      const cl = await clipsApi(); ok(cl.every((c) => c.assessment.status === "provisional" && c.assessment.coverage < 1), "a score claims to be complete");
      await goto("/review/" + cl[0].id); await page.getByRole("tab", { name: "Score" }).click();
      const t = await page.locator("[role=tabpanel]:visible").innerText();
      ok(/provisional/i.test(t) && /Coverage \d+%/.test(t) && /does not predict views/.test(t), "score tab text: " + t.slice(0, 200));
      return t.match(/Coverage \d+%[^.]*\./)[0];
    });
    await step("B5 criterion breakdown expands with evidence, method and what needs the owner", async () => {
      await page.getByRole("button", { name: /Hook and cold-viewer clarity/ }).click();
      const t = await page.locator("[role=tabpanel]:visible").innerText();
      ok(/Opening strength/.test(t) && /local model judgement/.test(t) && /“/.test(t), "no model evidence: " + t.slice(0, 300));
      await page.getByRole("button", { name: /Headline and caption accuracy/ }).click();
      ok(/needs you/.test(await page.locator("[role=tabpanel]:visible").innerText()), "human-review aspect not flagged");
      await shot("b-5-breakdown");
    });
    await step("B6 blocked clip: score shown, mandatory failure shown, approval refused (a high score does not unblock)", async () => {
      const v = (await clipsApi()).find((c) => c.code === "P07"); S.p07 = v.current_version_id;
      await goto("/review/clp_p07"); await page.getByRole("tab", { name: "Score" }).click();
      ok(/Blocked by a mandatory check/.test(await page.locator("[role=tabpanel]:visible").innerText()), "blocked notice");
      const r = await apiPost(`/api/versions/${v.current_version_id}/decision`, { decision: "approve", is_test: true, acknowledged: [] });
      ok(r.status() === 409 || r.status() === 400, "approval of a blocked version returned " + r.status());
      const pk = await apiPost(`/api/versions/${v.current_version_id}/packages`, { platform: "Instagram", handle: "test" });
      ok(pk.status() >= 400, "package for a blocked version returned " + pk.status());
      await shot("b-6-blocked");
      return `approve ${r.status()}, package ${pk.status()}`;
    });
    await step("B7 owner records the human check: a NEW assessment becomes complete, the automatic one is kept", async () => {
      const first = (await clipsApi()).find((c) => !c.blocked); S.top = first.id; S.topVersion = first.current_version_id; S.topPts = first.assessment.awarded;
      await goto("/review/" + first.id); await page.getByRole("tab", { name: "Score" }).click();
      await page.getByRole("button", { name: "Record my check" }).click();
      for (let i = 0; i < 30; i++) { if ((await api(`/api/versions/${S.topVersion}/assessment`)).history.length >= 2) break; await page.waitForTimeout(1000); }
      const d = await api(`/api/versions/${S.topVersion}/assessment`); eq(d.history.length, 2, "history rows"); eq(d.history[0].source, "auto", "first row kept"); eq(d.history[0].awarded, S.topPts, "first score unchanged");
      return `auto ${d.history[0].awarded} (coverage ${d.history[0].coverage}) then owner check ${d.assessment.awarded} (${d.assessment.status}, coverage ${d.assessment.coverage})`;
    });
    await step("B8 sorting and filtering: lowest score first, Blocked and Unscored filters", async () => {
      await goto("/review"); await page.selectOption("#q-sort", "score_asc");
      await page.waitForTimeout(1500);
      const asc = (await clipsApi("score_asc")).filter((c) => !c.blocked).map((c) => c.assessment.awarded); ok(asc.every((p, i) => i === 0 || asc[i - 1] <= p), "ascending");
      await page.getByRole("button", { name: "Blocked", exact: true }).click(); eq((await page.locator(".queue .qi").count()), 1, "blocked filter count");
      await page.getByRole("button", { name: "Unscored", exact: true }).click(); eq((await page.locator(".queue .qi").count()), 0, "unscored filter count");
      await shot("b-8-filters");
    });
    fs.writeFileSync(STATE, JSON.stringify({ ...S, order: (await clipsApi()).map((c) => [c.code, c.assessment.awarded, c.assessment.status]) }));
  }
  if (phase === "b_after") {
    await step("B9 after a real restart the scores, history and order persist", async () => {
      const cl = await clipsApi(); eq(JSON.stringify(cl.map((c) => [c.code, c.assessment.awarded, c.assessment.status])), JSON.stringify(S.order), "order and scores");
      const d = await api(`/api/versions/${S.topVersion}/assessment`); eq(d.history.length, 2, "history survives");
      await goto("/review"); await page.waitForSelector(".queue .qi"); await shot("b-9-after-restart");
    });
  }
  await step("no console errors", async () => { eq(errors.join(" | "), "", "console errors"); });
  fs.writeFileSync(REPORT, JSON.stringify(results, null, 1));
  await browser.close();
  process.exit(results.every((r) => r.ok) ? 0 : 1);
})();
