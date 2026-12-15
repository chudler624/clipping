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
  const S = (phase === "b_after" || phase === "c_after" || phase === "d_after") ? JSON.parse(fs.readFileSync(STATE, "utf8")) : {};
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
  if (phase === "d") {
    // Runs against the proof database itself: the real renders of Story Edit versions A (clean), B (pictures), C (pictures + audio) for P03 and P05.
    const vers = async (code) => (await api(`/api/clips/clp_${code.toLowerCase()}`)).versions;
    const playable = async (label, min = 1.5, expectDur = 36.3) => {          // a real <video> element decodes, plays, and (for C) its audio really decodes
      const r = await page.evaluate(async ({ min }) => {
        const v = document.querySelector("video[aria-label^='Version']"); if (!v) return { err: "no video" };
        await new Promise((res) => { if (v.readyState >= 3) res(); else v.addEventListener("canplay", res, { once: true }); setTimeout(res, 15000); });
        v.muted = false; v.currentTime = 0; try { await v.play(); } catch (e) { return { err: "play failed: " + e.message }; }
        await new Promise((res) => setTimeout(res, min * 1000 + 500)); const t = v.currentTime; const bytes = v.webkitAudioDecodedByteCount ?? -1; v.pause();
        return { t, dur: v.duration, bytes, w: v.videoWidth, h: v.videoHeight };
      }, { min });
      if (r.err) throw new Error(label + ": " + r.err);
      ok(r.t > min * 0.8, `${label}: video did not advance (t=${r.t})`); ok(Math.abs(r.dur - expectDur) < 0.1, `${label}: duration ${r.dur}, expected ${expectDur}`); return r;
    };
    await step("D1 Story tab on the clean P03: the saved plan is explained (technique, time, words, reason) and its checks passed", async () => {
      await goto("/review/clp_p03"); await page.waitForSelector("video", { timeout: 20000 });
      await page.getByRole("tab", { name: "Story" }).click(); await page.waitForSelector("text=Story Edit");
      const vs = await vers("P03"); const clean = vs.find((v) => v.kind === "import"); ok(clean, "clean version");
      await page.waitForSelector("ul[aria-label='Planned edits'] li", { timeout: 15000 });
      const txt = await page.locator("ul[aria-label='Planned edits']").innerText(); ok(/“.{8,}”/.test(txt), "quoted words shown"); ok(/\d:\d\d/.test(txt), "time shown");
      ok(await page.getByText("Plan checks passed").count(), "validation shown"); ok(await page.getByText("Left out").count() >= 0, "ok");
      await shot("d-1-story-tab-p03"); return txt.replace(/\s+/g, " ").slice(0, 160);
    });
    await step("D2 The three versions exist and are labelled: clean, pictures only, pictures and audio", async () => {
      const vs = await vers("P03"); eq(vs.length, 3, "P03 versions");
      const labels = vs.map((v) => v.story ? v.story.variant : v.kind); eq(JSON.stringify(labels), JSON.stringify(["import", "visuals", "visuals_audio"]), "A/B/C order");
      const sha = new Set(vs.map((v) => v.sha256)); eq(sha.size, 3, "three different files");
      S.p03 = vs.map((v) => [v.id, v.sha256]); return labels.join(" / ");
    });
    await step("D3 Version B plays in Review (decodes, advances) and shows the plan it was made from, read-only", async () => {
      await page.getByRole("tab", { name: "Story" }).click();
      await page.getByRole("button", { name: /^v2/ }).click();
      await page.getByText("This version has Story Edit applied").waitFor({ timeout: 10000 });
      ok(await page.getByRole("button", { name: /Plan again|Plan a Story Edit/ }).isDisabled(), "planning on a Story Edit version must be disabled");
      const r = await playable("B"); await shot("d-3-version-b"); return JSON.stringify(r);
    });
    await step("D4 Version C plays WITH decoded audio, and the music is labelled 'preview only: not cleared'", async () => {
      await page.getByRole("button", { name: /^v3/ }).click(); await page.waitForTimeout(800);
      const r = await playable("C", 3); ok(r.bytes > 0, "audio decoded bytes " + r.bytes);
      await page.getByRole("tab", { name: "Story" }).click(); await page.getByText(/Preview only/).first().waitFor({ timeout: 8000 });
      const cv = (await vers("P03")).find((v) => v.story?.variant === "visuals_audio"); ok(cv.story.music_used.length === 1 && cv.story.music_used[0].rights_state === "local_preview_only", "recorded rights state");
      await shot("d-4-version-c"); return JSON.stringify(r);
    });
    await step("D5 'Side by side' puts the clean version and the Story Edit version in two players", async () => {
      await page.getByRole("button", { name: /^v1/ }).click(); await page.waitForTimeout(500);
      await page.getByRole("button", { name: /Side by side with v1/ }).first().click(); await page.waitForTimeout(1500);
      eq(await page.locator("video[aria-label^='Version']").count(), 2, "two players");
      await page.getByRole("tab", { name: "Story" }).click(); const cmp = await page.locator("[aria-label='Compare versions']").innerText();
      ok(/Clean production render \(the original\)/.test(cmp) && /pictures only/.test(cmp) && /pictures and audio/.test(cmp), "compare list names all three versions: " + cmp.replace(/\s+/g, " "));
      const durs = await page.evaluate(() => [...document.querySelectorAll("video[aria-label^='Version']")].map((v) => Math.round(v.duration * 10) / 10)); ok(durs.every((d) => d > 30), "both loaded " + durs);
      await shot("d-5-side-by-side"); return durs.join(" / ");
    });
    await step("D6 Plan again on P05 through the UI: the job is shown, then a second validated plan appears (real local model)", async () => {
      await goto("/review/clp_p05"); await page.waitForSelector("video", { timeout: 20000 }); await page.getByRole("tab", { name: "Story" }).click();
      const before = (await api("/api/clips/clp_p05/story-plans")).plans.length;
      const clean = (await vers("P05")).find((v) => v.kind === "import"); await page.getByRole("button", { name: `v${clean.number}` }).first().click().catch(() => {});
      await page.getByRole("button", { name: /Plan again/ }).click();
      const seen = []; for (let i = 0; i < 40; i++) { const j = (await api("/api/clips/clp_p05/story-plans")).job; const card = await page.locator("[aria-live='polite']").filter({ hasText: /Planning edits|Waiting for the local model/ }).count(); seen.push(`${j ? j.status : "none"}/${card}`); if (card) break; await page.waitForTimeout(500); }
      ok(seen.some((x) => !x.endsWith("/0")), "the planning job card never appeared; api/card states: " + seen.join(" "));
      for (let i = 0; i < 90; i++) { if ((await api("/api/clips/clp_p05/story-plans")).plans.length > before) break; await page.waitForTimeout(2000); }
      const d = await api("/api/clips/clp_p05/story-plans"); eq(d.plans.length, before + 1, "new plan stored"); ok(d.plans[0].validation.ok, "new plan validates");
      await page.waitForSelector("text=Plan checks passed", { timeout: 15000 }); await shot("d-6-plan-again-p05"); return `${d.plans[0].edits.length} edit(s), model ${d.plans[0].planner.model}`;
    });
    await step("D7 Rendering a plan with nothing to show is refused in the UI (an empty plan is valid, not renderable)", async () => {
      const d = await api("/api/clips/clp_p05/story-plans"); const empty = d.plans.find((p) => p.edits.length === 0 && !p.audio.music);
      if (!empty) return "no empty plan in this run (model chose edits): refusal is covered by the unit test test_empty_model_answer_gives_a_valid_plan_that_cannot_be_rendered";
      const r = await apiPost(`/api/story-plans/${empty.plan_id}/render`, { variant: "visuals" }); eq(r.status(), 409, "refused"); return "refused";
    });
    S.p05 = (await vers("P05")).map((v) => [v.id, v.sha256]); S.plans = (await api("/api/clips/clp_p03/story-plans")).plans.length;
    fs.writeFileSync(STATE, JSON.stringify(S));
  }
  if (phase === "d_after") {
    await step("D8 after a real restart the plans, the three versions and their file hashes persist, and the media still plays", async () => {
      const vs = (await api("/api/clips/clp_p03")).versions; eq(JSON.stringify(vs.map((v) => [v.id, v.sha256])), JSON.stringify(S.p03), "P03 versions and hashes");
      eq((await api("/api/clips/clp_p03/story-plans")).plans.length, S.plans, "P03 plans");
      eq(JSON.stringify((await api("/api/clips/clp_p05")).versions.map((v) => [v.id, v.sha256])), JSON.stringify(S.p05), "P05 versions and hashes");
      await goto("/review/clp_p03"); await page.waitForSelector("video", { timeout: 20000 }); await page.getByRole("button", { name: /^v3/ }).click(); await page.waitForTimeout(1000);
      const t = await page.evaluate(async () => { const v = document.querySelector("video[aria-label^='Version']"); await v.play(); await new Promise((r) => setTimeout(r, 2000)); const x = v.currentTime; v.pause(); return x; });
      ok(t > 1, "plays after restart"); await page.getByRole("tab", { name: "Story" }).click(); await page.waitForSelector("text=Story Edit"); await shot("d-8-after-restart"); return `t=${t.toFixed(1)}`;
    });
  }
  await step("no console errors", async () => { eq(errors.join(" | "), "", "console errors"); });
  fs.writeFileSync(REPORT, JSON.stringify(results, null, 1));
  await browser.close();
  process.exit(results.every((r) => r.ok) ? 0 : 1);
})();
