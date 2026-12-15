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
  const S = (phase === "b_after" || phase === "c_after") ? JSON.parse(fs.readFileSync(STATE, "utf8")) : {};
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

  if (phase === "c") {
    const card = (title) => page.locator(`article[aria-label="${title}"]`);
    const camps = (await api("/api/campaigns")).campaigns; const serh = camps.find((c) => /serhant|inside/i.test(c.name + (c.key || ""))) || camps[0]; S.campaign = serh.id;
    await step("C1 Assets page opens from the navigation; 'Import project audio' registers the existing files with their recorded rights", async () => {
      await goto("/review"); await page.getByRole("link", { name: "Assets" }).click(); await page.waitForSelector("h1:has-text('Assets')");
      ok(/Library is empty|library is empty/i.test(await page.locator(".page").innerText()), "library should start empty");
      await page.getByRole("button", { name: "Import project audio" }).click(); await page.waitForSelector("article[aria-label]", { timeout: 20000 });
      const all = (await api("/api/assets")).assets; eq(all.length, 18, "assets"); eq(all.filter((a) => a.type === "music").length, 7, "music"); eq(all.filter((a) => a.type === "sfx").length, 11, "sfx");
      const t = await page.locator(".page").innerText(); ok(/Imported 18 project audio files/.test(t), "import message"); await shot("c-1-music");
      return "18 assets: 7 music, 11 sound effects";
    });
    await step("C2 tabs, search and rights filter narrow the library", async () => {
      await page.getByRole("button", { name: /Sound effects/ }).click(); eq(await page.locator("article[aria-label]").count(), 11, "sfx cards");
      await page.getByRole("button", { name: /^Music/ }).click(); await page.getByPlaceholder("Search title, mood or purpose").fill("interview"); await page.waitForTimeout(800);
      eq(await page.locator("article[aria-label]").count(), 1, "search interview"); ok(await card("Interview bed pad").count() === 1, "interview bed pad shown");
      await page.getByPlaceholder("Search title, mood or purpose").fill(""); await page.selectOption("select[aria-label='Filter by rights']", "blocked"); await page.waitForTimeout(800);
      eq(await page.locator("article[aria-label]").count(), 0, "nothing is blocked at licence level"); await page.selectOption("select[aria-label='Filter by rights']", "");
    });
    await step("C3 a track previews in the page: the audio element streams real audio from the local server", async () => {
      await page.waitForTimeout(500); const a = card("Interview bed pad"); await page.getByPlaceholder("Search title, mood or purpose").fill("interview"); await page.waitForTimeout(800);
      const src = await page.locator("article[aria-label='Interview bed pad'] audio").getAttribute("src"); ok(src && src.startsWith("/media/assets/"), "audio src " + src);
      const r = await page.request.get(BASE + src); eq(r.status(), 200, "media status"); ok(/audio/.test(r.headers()["content-type"]), "content type " + r.headers()["content-type"]); ok((await r.body()).length > 100000, "file too small");
      const dur = await page.evaluate(async (u) => { const au = new Audio(u); await new Promise((res, rej) => { au.onloadedmetadata = res; au.onerror = () => rej(new Error("audio element error")); au.load(); }); return au.duration; }, src);
      near(dur, 45, 1, "browser-decoded duration"); await page.getByPlaceholder("Search title, mood or purpose").fill("");
      return `browser decoded ${dur.toFixed(1)} s`;
    });
    await step("C4 licence evidence is visible: licence text, source, permissions, hash, 'not confirmed by you'", async () => {
      await page.getByPlaceholder("Search title, mood or purpose").fill("Boredom"); await page.waitForTimeout(800);
      await card("Boredom").getByRole("button", { name: "Rights and licence" }).click(); await page.waitForTimeout(600);
      const t = await card("Boredom").innerText(); ok(/CC0 1\.0/.test(t) && /freemusicarchive/.test(t) && /sha256 [0-9a-f]{64}/.test(t) && /Not confirmed by you/.test(t) && /Content ID risk/.test(t), "detail: " + t.slice(0, 400));
      await shot("c-4-rights");
    });
    await step("C5 licence is fine but the campaign is unknown: 'Local preview only'; a post attempt is refused, a preview attempt is allowed", async () => {
      await page.selectOption("select[aria-label='Judge rights for campaign']", S.campaign); await page.waitForTimeout(800);
      const c = card("Boredom"); ok(/Local preview only/.test(await c.innerText()), "state label");
      await c.getByRole("button", { name: "Try for a post" }).click(); await page.waitForTimeout(600);
      const t = await c.innerText(); ok(/Refused: This asset is not cleared for posting/.test(t) && /campaign's permission is unknown/.test(t), "post attempt: " + t.slice(-300));
      await c.getByRole("button", { name: "Try in a preview" }).click(); await page.waitForTimeout(600);
      ok(/Allowed: it may be mixed into a local preview/.test(await c.innerText()), "preview attempt");
      await shot("c-5-local-preview");
    });
    await step("C6 an asset whose licence is unknown cannot be used at all (render refused), even for a preview", async () => {
      const wavPath = path.join(DATA, "assets", "unknown_licence.wav"); fs.mkdirSync(path.dirname(wavPath), { recursive: true });
      const sr = 8000, n = sr, buf = Buffer.alloc(44 + n * 2); buf.write("RIFF", 0); buf.writeUInt32LE(36 + n * 2, 4); buf.write("WAVEfmt ", 8); buf.writeUInt32LE(16, 16); buf.writeUInt16LE(1, 20); buf.writeUInt16LE(1, 22); buf.writeUInt32LE(sr, 24); buf.writeUInt32LE(sr * 2, 28); buf.writeUInt16LE(2, 32); buf.writeUInt16LE(16, 34); buf.write("data", 36); buf.writeUInt32LE(n * 2, 40);
      for (let i = 0; i < n; i++) buf.writeInt16LE(Math.round(6000 * Math.sin(2 * Math.PI * 330 * i / sr)), 44 + i * 2); fs.writeFileSync(wavPath, buf);
      await page.getByText("Add a file you are licensed to use").click(); await page.getByLabel("Title", { exact: true }).fill("Found online, licence unknown (TEST RECORD)"); await page.getByLabel("File path").fill(wavPath);
      await page.getByRole("button", { name: "Add asset" }).click(); await page.waitForSelector("text=Added to the library");
      await page.getByPlaceholder("Search title, mood or purpose").fill("licence unknown"); await page.waitForTimeout(800);
      const c = card("Found online, licence unknown (TEST RECORD)"); ok(/Cannot be used/.test(await c.innerText()), "label");
      await c.getByRole("button", { name: "Try in a preview" }).click(); await page.waitForTimeout(600);
      const t = await c.innerText(); ok(/Refused: This asset cannot be used/.test(t) && /licence is not recorded/.test(t) && /synchronisation/.test(t), "refusal text: " + t.slice(-350)); await shot("c-6-blocked-asset");
      // a platform link is not a file
      await page.getByLabel("File path").fill("https://www.instagram.com/reels/audio/123456/"); await page.getByRole("button", { name: "Add asset" }).click(); await page.waitForTimeout(800);
      ok(/trend reference, not renderable media/.test(await page.locator(".page").innerText()), "platform link refusal");
      eq((await api("/api/assets")).assets.length, 19, "asset count after refusals");
    });
    await step("C7 campaign clearance needs evidence; with it plus the owner's confirmation an asset becomes 'Cleared for this campaign' (test records, isolated copy)", async () => {
      await page.getByPlaceholder("Search title, mood or purpose").fill("Interview bed"); await page.waitForTimeout(800);
      const c = card("Interview bed pad"); await c.getByRole("button", { name: "Rights and licence" }).click(); await page.waitForTimeout(600);
      await c.getByLabel("Campaign", { exact: true }).selectOption(S.campaign); await c.getByRole("button", { name: "Record campaign permission" }).click(); await page.waitForTimeout(800);
      ok(/where the campaign permits this asset/i.test(await c.innerText()), "evidence required message: " + (await c.innerText()).slice(-300));
      await c.getByLabel("Where the campaign says so").fill("TEST RECORD: no real campaign rule was checked"); await c.getByRole("button", { name: "Record campaign permission" }).click(); await page.waitForTimeout(800);
      ok(/Campaign permission recorded/.test(await c.innerText()) && /cleared/.test(await c.innerText()), "recorded");
      ok(/Local preview only/.test(await c.innerText()), "still local preview: the owner has not confirmed the record");
      await c.getByRole("button", { name: "I confirm this record" }).click(); await page.waitForTimeout(600); await c.getByRole("button", { name: "Mark fit for posts" }).click(); await page.waitForTimeout(800);
      ok(/Cleared for this campaign/.test(await c.innerText()), "cleared: " + (await c.innerText()).slice(0, 200)); await shot("c-7-cleared");
      const other = camps.find((x) => x.id !== S.campaign); if (other) { const d = await api(`/api/assets/${(await api("/api/assets?q=interview")).assets[0].id}?campaign_id=${other.id}`); eq(d.rights.state, "local_preview_only", "another campaign is unaffected"); }
    });
    await step("C8 trend reference workflow: save a note (no audio fetched), search it, 'verified' needs evidence, associate with a clean clip", async () => {
      const before = (await api("/api/assets")).assets.length;
      await page.getByRole("button", { name: "Trend references" }).click(); await page.waitForSelector("text=Note a trending sound");
      await page.getByLabel("Track title").fill("TEST RECORD sound"); await page.getByLabel("Artist").fill("Unknown test artist"); await page.getByLabel("Link").fill("https://www.instagram.com/reels/audio/0000000000/");
      await page.locator("input[type=date]").fill("2026-12-13"); await page.getByLabel("Mood", { exact: true }).fill("upbeat"); await page.getByLabel("Suggested use").fill("opening reveal on upbeat clips");
      await page.selectOption("select[aria-label='How you know it is trending']", "verified_current"); await page.getByRole("button", { name: "Save reference" }).click(); await page.waitForTimeout(800);
      ok(/Verified current evidence needs the source/.test(await page.locator(".page").innerText()), "verified without evidence must be refused");
      await page.selectOption("select[aria-label='How you know it is trending']", "owner_observed"); await page.getByLabel("Evidence").fill("TEST RECORD: noted by hand, not observed on a live platform");
      await page.getByRole("button", { name: "Save reference" }).click(); await page.waitForSelector("article[aria-label='TEST RECORD sound']");
      ok(/No audio was downloaded/.test(await page.locator(".page").innerText()), "saved message"); const t = await card("TEST RECORD sound").innerText();
      ok(/Reference only/.test(t) && /Owner-observed recommendation/.test(t) && /cannot be rendered into a video/.test(t), "card text: " + t);
      await page.getByPlaceholder("Search title, artist, mood or note").fill("upbeat"); await page.waitForTimeout(800); eq(await page.locator("article[aria-label]").count(), 1, "search by mood");
      eq((await api("/api/assets")).assets.length, before, "a trend reference must not create an asset");
      const p03 = (await clipsApi()).find((c) => c.code === "P03"); S.p03 = p03.current_version_id; S.p03clip = p03.id;
      await card("TEST RECORD sound").locator("select[aria-label^='Clip version']").selectOption({ label: "P03 v1" }).catch(async () => { const opts = await card("TEST RECORD sound").locator("select[aria-label^='Clip version'] option").allInnerTexts(); throw new Error("options: " + opts.join(",")); });
      await card("TEST RECORD sound").getByRole("button", { name: "Attach" }).click(); await page.waitForTimeout(800);
      ok(/nothing is added to the video/.test(await card("TEST RECORD sound").innerText()), "attach message");
      const a = await api(`/api/versions/${S.p03}/audio`); eq(a.mode, "suggested_manual", "handoff mode"); await shot("c-8-trend");
      return "reference saved, attached to P03 v1 as a manual suggestion";
    });
    await step("C9 Ready to Post: the package keeps the exact approved file and shows manual audio instructions plus a confirmation; nothing is published", async () => {
      const nonReadyBefore = (await api("/api/publish")).publications.filter((p) => p.state !== "ready").length;
      const v = (await api(`/api/clips/${S.p03clip}`)).versions.find((x) => x.id === S.p03); const hashBefore = v.sha256;
      const r = await apiPost(`/api/versions/${S.p03}/packages`, { platform: "Instagram", handle: "@e2etestaccount" }); ok(r.status() === 201, "package " + r.status() + " " + (await r.text()).slice(0, 200));
      const pkg = await r.json(); eq(pkg.file_sha256, hashBefore, "package pins the exact approved file"); eq(pkg.audio.mode, "suggested_manual", "audio mode");
      ok(pkg.readiness.to_confirm.includes("manual.audio_choice"), "audio confirmation required"); ok(/Not in this file/.test(pkg.audio.instructions), "instructions");
      await goto("/publish"); await page.waitForSelector("article[aria-label*='P03']"); const t = await page.locator("article[aria-label*='P03']").first().innerText();
      ok(/Audio/.test(t) && /Suggested trending sound/.test(t) && /Not in this file/.test(t) && /publishes nothing/.test(t) && /I reviewed the audio handoff/.test(t), "publish card: " + t.slice(0, 800));
      await shot("c-9-package-audio"); S.pkg = pkg.id;
      const files = fs.readdirSync(DATA, { recursive: true }).filter((f) => /\.(mp3|m4a|aac)$/i.test(String(f))); eq(files.length, 0, "no audio file was downloaded into the data directory: " + files.join(","));
      eq((await api("/api/publish")).publications.filter((p) => p.state !== "ready").length, nonReadyBefore, "nothing was marked posted/submitted");
    });
    await step("C10 revoking a campaign permission takes effect immediately and keeps the history (baked-in handoff blocking is covered by unit tests with real versions)", async () => {
      // the rights-evaluation path is covered in unit tests with real versions; here the live API proves revocation takes effect immediately
      const id = (await api("/api/assets?q=interview")).assets[0].id;
      let r = await apiPost(`/api/assets/${id}/clearance`, { campaign_id: S.campaign, status: "prohibited", evidence: "TEST RECORD: campaign rule changed" }); eq(r.status(), 200, "revoke");
      const g = await page.request.get(`${BASE}/api/assets/${id}/rights-check?purpose=publication&campaign_id=${S.campaign}`); eq(g.status(), 409, "post use refused after revocation");
      const d = await api(`/api/assets/${id}?campaign_id=${S.campaign}`); eq(d.clearances.length, 2, "history kept"); eq(d.rights.state, "local_preview_only", "state after revocation");
    });
    fs.writeFileSync(STATE, JSON.stringify({ ...S, assets: (await api("/api/assets")).assets.map((a) => [a.title, a.sha256]), trends: (await api("/api/trends")).trends.map((t) => t.id) }));
  }
  if (phase === "c_after") {
    await step("C11 after a real restart assets, clearances, trend reference, audio reference and package persist", async () => {
      const as = (await api("/api/assets")).assets; eq(JSON.stringify(as.map((a) => [a.title, a.sha256])), JSON.stringify(S.assets), "assets");
      eq((await api("/api/trends")).trends.length, S.trends.length, "trends"); eq((await api(`/api/versions/${S.p03}/audio`)).mode, "suggested_manual", "audio reference persisted");
      const d = await api(`/api/assets/${(await api("/api/assets?q=interview")).assets[0].id}?campaign_id=${S.campaign}`); eq(d.clearances.length, 2, "clearance history");
      await goto("/assets"); await page.waitForSelector("article[aria-label]"); await shot("c-11-after-restart");
    });
  }
  await step("no console errors", async () => { eq(errors.join(" | "), "", "console errors"); });
  fs.writeFileSync(REPORT, JSON.stringify(results, null, 1));
  await browser.close();
  process.exit(results.every((r) => r.ok) ? 0 : 1);
})();
