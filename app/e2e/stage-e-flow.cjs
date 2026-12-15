// Stage E browser acceptance against a RUNNING instance (an isolated copy; never the owner's real data): human Story Edit controls, plain-English revisions mapped to validated
// operations, new immutable versions with version-specific frame verification, confirmed preference scopes, and (phase "after") persistence across a real restart.
//   PWROOT=<dir with playwright> E2E_PORT=8773 E2E_DATA=<data dir> node stage-e-flow.cjs main|after
const { createRequire } = require("module");
const req = createRequire(process.env.PWROOT + "/");
const { chromium } = req("playwright");
const fs = require("fs"), path = require("path"), crypto = require("crypto");
const PORT = process.env.E2E_PORT, DATA = process.env.E2E_DATA, BASE = `http://127.0.0.1:${PORT}`;
const phase = process.argv[2] || "main";
const SHOTS = path.join(__dirname, "shots-stage-e"), REPORT = path.join(__dirname, `stage-e-report-${PORT}-${phase}.json`), STATE = path.join(__dirname, `stage-e-state-${PORT}.json`);
fs.mkdirSync(SHOTS, { recursive: true });
const results = [], errors = [];
let page;
const log = (...a) => console.log(new Date().toISOString().slice(11, 19), ...a);
async function step(name, fn) {
  const t0 = Date.now();
  try { const d = await fn(); results.push({ name, ok: true, secs: +((Date.now() - t0) / 1000).toFixed(1), detail: d ?? "" }); log("PASS", name, d ?? ""); }
  catch (e) { results.push({ name, ok: false, secs: +((Date.now() - t0) / 1000).toFixed(1), error: String(e.message || e).slice(0, 900) }); log("FAIL", name, String(e.message || e).slice(0, 900)); try { await shot("fail-" + results.length); } catch {} }
}
const eq = (a, b, m) => { if (a !== b) throw new Error(`${m}: expected ${JSON.stringify(b)}, got ${JSON.stringify(a)}`); };
const ok = (c, m) => { if (!c) throw new Error(m); };
const shot = (n) => page.screenshot({ path: path.join(SHOTS, `${phase}-${n}.png`), fullPage: false });
const api = async (p) => { for (let i = 0; ; i++) { try { return await (await page.request.get(BASE + p)).json(); } catch (e) { if (i >= 4 || !/ECONNRESET|socket hang up|ECONNREFUSED/.test(String(e))) throw e; await new Promise((r) => setTimeout(r, 2000)); } } };
const apiPost = async (p, b) => { const r = await page.request.post(BASE + p, { headers: { "x-clipops": "1" }, data: b ?? {} }); return { status: r.status(), body: await r.json().catch(() => ({})) }; };
const goto = async (route) => { await page.goto(`${BASE}/#${route}`); await page.reload(); };
const sha = (o) => crypto.createHash("sha256").update(JSON.stringify(o)).digest("hex");
const clipId = async (code) => (await api("/api/clips")).clips.find((c) => c.code === code).id;
const panel = () => page.locator("[role=tabpanel]:visible");
async function openStory(code, versionPattern) {
  await goto("/review/" + (await clipId(code))); await page.waitForSelector(".vhead .vers button");
  if (versionPattern) await page.locator(".vhead .vers button", { hasText: versionPattern }).first().click();
  await page.getByRole("tab", { name: "Story" }).click(); await page.waitForSelector("[aria-label='Change this plan']", { timeout: 15000 });
}
async function selectPlan(label) { await page.getByLabel("Choose a plan").selectOption({ label: label instanceof RegExp ? await page.getByLabel("Choose a plan").locator("option").evaluateAll((os, src) => { const r = new RegExp(src); return os.find((o) => r.test(o.textContent)).textContent; }, label.source) : label }); }

(async () => {
  const token = fs.readFileSync(path.join(DATA, "auth", "session-token"), "utf8").trim();
  const browser = await chromium.launch({ args: ["--autoplay-policy=no-user-gesture-required"] });
  const ctx = await browser.newContext({ viewport: { width: 1500, height: 1000 } });
  page = await ctx.newPage();
  page.on("pageerror", (e) => errors.push("pageerror: " + e.message));
  page.on("console", (m) => { if (m.type() === "error" && !/Failed to load resource|net::ERR/.test(m.text())) errors.push("console: " + m.text()); });
  await page.goto(`${BASE}/auth/${token}`);
  const S = phase === "after" ? JSON.parse(fs.readFileSync(STATE, "utf8")) : {};

  if (phase === "main") {
    await step("E1 the Story tab offers a button for every kind of change on each planned edit, and on the audio", async () => {
      await openStory("P03", /^v1/);
      const t = await panel().innerText();
      ok(/Change this plan/.test(t) && /Ask for a change in your own words/.test(await panel().innerHTML()), "change panel present");
      for (const b of ["Remove", "0.5 s earlier", "0.5 s later", "Shorter", "Longer"]) ok((await page.getByRole("button", { name: new RegExp("^" + b) }).count()) >= 2, "button " + b);
      for (const b of ["Music quieter", "Music louder", "Remove music"]) ok((await page.getByRole("button", { name: b }).count()) >= 1, "audio button " + b);
      const plans = await page.getByLabel("Choose a plan").locator("option").allInnerTexts();
      await shot("e1-story-tab"); return `${plans.length} plans listed`;
    });

    await step("E2 remove an edit: staged, previewed (nothing stored), then saved as a NEW plan; the old plan and every version are untouched", async () => {
      await openStory("P03", /^v1/);
      const cid = await clipId("P03");
      const before = (await api(`/api/clips/${cid}/story-plans`)); const nv0 = (await api("/api/clips/" + cid)).versions.length;
      await selectPlan(/Plan \d+: operator/);
      const planId = await page.getByLabel("Choose a plan").inputValue(); S.basePlan = planId;
      const oldHash = sha(before.plans.find((p) => p.plan_id === planId));
      await page.getByRole("button", { name: "Remove: e2" }).click();
      ok(/Remove \(e2\)/.test(await page.locator("[aria-label='Changes to apply']").innerText()), "staged change listed");
      await page.getByRole("button", { name: "Preview the change" }).click(); await page.waitForSelector("text=Preview:");
      eq((await api(`/api/clips/${cid}/story-plans`)).plans.length, before.plans.length, "preview stores nothing");
      await page.getByRole("button", { name: "Create revised plan" }).click(); await page.waitForSelector("text=Saved as a new plan: planned, not rendered");
      const after = await api(`/api/clips/${cid}/story-plans`);
      eq(after.plans.length, before.plans.length + 1, "one new plan"); const np = after.plans[0]; S.revPlan = np.plan_id;
      eq(np.revision.from_plan_id, planId, "revision points back"); eq(np.edits.map((e) => e.edit_id).join(), "e1", "the wide view is gone from the new plan");
      eq(sha(after.plans.find((p) => p.plan_id === planId)), oldHash, "the earlier plan is byte-identical");
      eq((await api("/api/clips/" + cid)).versions.length, nv0, "nothing was rendered");
      ok(/Planned, not rendered/.test(await panel().innerText()), "UI says planned, not rendered");
      await shot("e2-new-plan"); return `new plan ${np.plan_id}`;
    });

    await step("E3 plain-English requests from the brief map to validated operations, or are refused with the reason; unsupported ones are listed back", async () => {
      await openStory("P03", /^v1/);
      const cid = await clipId("P03");
      const plans = (await api(`/api/clips/${cid}/story-plans`)).plans; const base = S.basePlan;
      const ask = async (text) => (await apiPost(`/api/story-plans/${base}/revise`, { instruction: text, preview: true })).body;
      const a = await ask("Make the music quieter");
      eq(a.interpretation.operations[0].op, "music_level", "quieter"); eq(a.applied, 1, "quieter applies");
      const b = await ask("Remove the camera shutter");
      eq(b.applied, 0, "no shutter in this plan"); ok(/this plan's effects/.test(b.report[0].reason), "reason lists the effects: " + b.report[0].reason);
      const c = await ask("Generate a better headline"); eq(c.interpretation.routed[0].kind, "headline_options", "headline routed");
      const d = await ask("Trim .25 seconds from the end"); eq(d.interpretation.routed[0].kind, "clean_revision", "trim routed");
      const e = await ask("Replace the music with something more emotional"); eq(e.interpretation.operations[0].mood, "emotional", "mood"); ok(e.applied === 1 && /Goldberg|Bach/.test(JSON.stringify(e.plan.audio.music)), "emotional bed chosen from the library: " + JSON.stringify(e.report[0]));
      const f = await ask("Remove the cutaway at 7 seconds"); eq(f.interpretation.operations[0].op, "remove_edit", "cutaway at 7 s resolves to the wide view");
      const g = await ask("Leave the ending clean"); eq(g.interpretation.operations[0].op, "leave_ending_clean", "ending");
      const h = await ask("Make it feel like a Netflix documentary"); ok(h.interpretation.unmapped.length === 1 && h.applied === 0, "unmapped listed back");
      eq((await api(`/api/clips/${cid}/story-plans`)).plans.length, plans.length, "previews stored nothing");
      return "quieter, camera shutter, headline, trim, emotional, cutaway, ending, unmapped";
    });

    await step("E4 type a request in the box, apply it, and see the music level change in the NEW plan only", async () => {
      await openStory("P03", /^v1/);
      const cid = await clipId("P03"); await selectPlan(/Plan \d+: operator/);
      const base = await page.getByLabel("Choose a plan").inputValue(); eq(base, S.basePlan, "operator plan selected");
      const lvl0 = (await api(`/api/clips/${cid}/story-plans`)).plans.find((p) => p.plan_id === base).audio.music.level_db_under_dialogue;
      await page.getByLabel("Ask for a change in your own words").fill("Make the music quieter"); await page.getByRole("button", { name: "Add to changes" }).click();
      await page.getByRole("button", { name: "Create revised plan" }).click(); await page.waitForSelector("text=Saved as a new plan: planned, not rendered");
      const plans = (await api(`/api/clips/${cid}/story-plans`)).plans; const np = plans[0]; S.quietPlan = np.plan_id;
      eq(np.audio.music.level_db_under_dialogue, lvl0 - 3, "3 dB quieter in the new plan"); eq(plans.find((p) => p.plan_id === base).audio.music.level_db_under_dialogue, lvl0, "the old plan keeps its level");
      return `level ${lvl0} -> ${np.audio.music.level_db_under_dialogue}`;
    });

    await step("E5 a revised plan renders as a NEW version beside v1 and the others: its own frames are checked, it is scored on its own, nothing is approved", async () => {
      await openStory("P03", /^v1/);
      const cid = await clipId("P03"); const before = (await api("/api/clips/" + cid)).versions; const appr0 = before.filter((v) => v.approval.state === "approved").length;
      await page.getByLabel("Choose a plan").selectOption(S.quietPlan);
      await page.getByRole("button", { name: "Render with pictures and audio" }).click();
      const t0 = Date.now(); let nv;
      while (Date.now() - t0 < 600000) { await page.waitForTimeout(5000); const vs = (await api("/api/clips/" + cid)).versions; nv = vs.find((v) => v.story && v.story.plan_id === S.quietPlan); if (nv) break; }
      ok(nv, "the version appeared"); S.newVersion = nv.id; eq(nv.approval.state, "undecided", "no inherited approval");
      eq((await api("/api/clips/" + cid)).versions.filter((v) => v.approval.state === "approved").length, appr0, "approval count unchanged");
      ok(nv.parent_version_id === "ver_p03_v35", "child of the clean version");
      await goto("/review/" + cid); await page.waitForSelector(".vhead .vers button"); await page.locator(".vhead .vers button", { hasText: new RegExp("^v" + nv.number) }).first().click();
      await page.getByRole("tab", { name: "Story" }).click(); await page.waitForSelector("[aria-label='Checked on this version']");
      let chk = await page.locator("[aria-label='Checked on this version']").innerText();
      // the version's own assessment (with frame verification) arrives a few seconds after the render
      for (let i = 0; i < 20 && !/seen in the frames|problem/.test(chk); i++) { await page.waitForTimeout(3000); await page.reload(); await page.getByRole("tab", { name: "Story" }).click(); await page.waitForSelector("[aria-label='Checked on this version']"); chk = await page.locator("[aria-label='Checked on this version']").innerText(); }
      ok(/seen in the frames/.test(chk) && !/problem/.test(chk), "edits are verified on this version's frames: " + chk.replace(/\s+/g, " "));
      ok(/Music measured on its own/.test(chk) && /not a listening test/.test(chk), "audio measurement shown with its honest label");
      const asm = (await api("/api/clips/" + cid)).assessments?.[nv.id]; ok(asm && typeof asm.awarded === "number", "scored on its own: " + JSON.stringify(asm).slice(0, 120));
      const media = await page.request.get(BASE + nv.media_url, { headers: { Range: "bytes=0-99" } }); eq(media.status(), 206, "media route serves ranges");
      await shot("e5-new-version-checked"); return `v${nv.number} ${nv.id}; ${chk.replace(/\s+/g, " ").slice(0, 160)}; score ${asm.awarded}`;
    });

    await step("E6 a change repeated on a DIFFERENT clip is offered as a preference; it does nothing until confirmed with a scope; then it shapes new plans and is recorded", async () => {
      const pid05 = (await api(`/api/clips/${await clipId("P05")}/story-plans`)).plans.find((p) => p.planner.kind === "operator" && p.audio.music).plan_id;
      eq((await api("/api/story-preferences")).version, "prefs-none", "no preferences at the start");
      await openStory("P05", /^v1/);
      await page.getByLabel("Choose a plan").selectOption({ index: 0 });
      await page.getByRole("button", { name: "Music quieter", exact: true }).click(); await page.getByRole("button", { name: "Create revised plan" }).click(); await page.waitForSelector("text=Saved as a new plan");
      await page.waitForSelector("text=A pattern in your changes");
      const pr = (await api("/api/story-preferences")); const prop = pr.preferences.find((p) => p.status === "proposed" && p.kind === "music_level_db_offset");
      ok(prop, "a proposal exists"); eq(pr.version, "prefs-none", "a proposal changes nothing");
      await page.reload(); await page.getByRole("tab", { name: "Story" }).click(); await page.waitForSelector("[aria-label='Your preferences']");
      ok(/Offered: music quieter/.test(await page.locator("[aria-label='Your preferences']").innerText()), "offered in the UI");
      await page.getByLabel(/Scope for music quieter/).selectOption("campaign");
      await page.getByRole("button", { name: "Confirm preference" }).click(); await page.waitForSelector("[aria-label='Confirmed preferences']");
      const pr2 = await api("/api/story-preferences"); ok(pr2.version !== "prefs-none", "the preference set has a version"); S.prefVersion = pr2.version;
      const conf = pr2.preferences.find((p) => p.status === "confirmed"); eq(conf.scope, "campaign", "the owner's scope"); S.prefId = conf.id;
      // a NEW plan made afterwards starts from the preference and records its version; plans made before it do not change
      const cidP = await clipId("P03"); const v1 = (await api("/api/clips/" + cidP)).versions.find((v) => v.kind === "import");
      const answer = { edits: [{ technique_id: "stat_chip", quote: "20 million people watched it", figure: "20M", beat: "hook", confidence: "high", rationale: "The figure is the hook." }], music_asset_id: (await api("/api/assets?type=music")).assets.find((a) => a.title === "Interview bed pad").id, music_why: "quiet bed", music_level_db: -7 };
      const mp = await apiPost(`/api/versions/${v1.id}/story-plans/manual`, { answer, note: "preference check" });
      eq(mp.status, 201, "manual plan"); eq(mp.body.preferences.version, S.prefVersion, "the plan records the preference version");
      eq(mp.body.audio.music.level_db_under_dialogue, -10, "-7 dB shaped by the confirmed -3 dB preference"); S.prefPlan = mp.body.plan_id;
      const rr = await apiPost(`/api/story-plans/${mp.body.plan_id}/render`, { variant: "audio" }); eq(rr.status, 202, "render queued");
      await shot("e6-preference-confirmed"); return `proposed -> confirmed (campaign) ${S.prefVersion}; new plan music ${mp.body.audio.music.level_db_under_dialogue} dB; render job ${rr.body.id}`;
    });

    await step("E7 declining and turning off preferences work, and a preference with a missing scope target is refused", async () => {
      const bad = await apiPost("/api/story-preferences", { kind: "music_off", value: true, scope: "content_category", scope_key: "" }); eq(bad.status, 422, "scope key required");
      const mk = await apiPost("/api/story-preferences", { kind: "sfx_off", value: true, scope: "campaign", scope_key: "no_such_campaign" }); ok(mk.status >= 400, "unknown campaign refused");
      const off = await apiPost(`/api/story-preferences/${S.prefId}/retire`); eq(off.body.status, "retired", "turned off");
      eq((await api("/api/story-preferences")).version, "prefs-none", "back to no preferences");
      const re = await apiPost("/api/story-preferences", { kind: "music_level_db_offset", value: -3, scope: "campaign", scope_key: (await api("/api/campaigns")).campaigns[0].id });
      eq(re.status, 201, "stated directly by the owner"); S.prefId2 = re.body.id; S.prefVersion = (await api("/api/story-preferences")).version; return "ok";
    });
  } else {
    await step("E8 after a real restart: revised plans, the new version, its frame check and the confirmed preference are all still there", async () => {
      const cid = await clipId("P03");
      const plans = (await api(`/api/clips/${cid}/story-plans`)).plans; ok(plans.some((p) => p.plan_id === S.revPlan) && plans.some((p) => p.plan_id === S.quietPlan), "revised plans persist");
      const vs = (await api("/api/clips/" + cid)).versions; const nv = vs.find((v) => v.id === S.newVersion); ok(nv, "new version persists"); eq(nv.story.verification?.all_verified, true, "frame check persists");
      eq((await api("/api/story-preferences")).version, S.prefVersion, "preference set version persists");
      await openStory("P03", new RegExp("^v" + nv.number)); ok(/seen in the frames/.test(await panel().innerText()), "UI shows the check after restart");
      await shot("e8-after-restart"); return "persisted";
    });
  }
  await step("E9 no browser errors or failed requests surfaced in the console during the run", async () => { ok(errors.length === 0, "browser errors: " + errors.join(" | ").slice(0, 400)); return "clean"; });
  fs.writeFileSync(STATE, JSON.stringify(S, null, 1)); fs.writeFileSync(REPORT, JSON.stringify({ phase, port: PORT, results, errors }, null, 1));
  await browser.close();
  const bad = results.filter((r) => !r.ok); log(bad.length ? `FAILED ${bad.length}/${results.length}` : `ALL ${results.length} PASSED`); process.exit(bad.length ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(2); });
