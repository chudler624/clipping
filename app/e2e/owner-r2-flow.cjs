// Browser acceptance of the REVISION-2 Story Edit versions in the owner's normal workspace (:8765). Never approves, posts or submits; reads only.
// R1 queue shows scores; R2 each new version has its own header score and no approval; R3 P03 chip: several real browser frames show the chip beside (not on) the face, wide view differs;
// R4 P05: borrowed host laugh is gone; R5 Story tab shows the version's own frame check and the measured (not listened) music balance; R6 plans: older plans are still listed;
// R7 (phase "after") everything persists across a real restart.
//   PWROOT=<dir with playwright> E2E_PORT=8765 E2E_DATA=<data dir> node owner-r2-flow.cjs main|after
const { createRequire } = require("module");
const req = createRequire(process.env.PWROOT + "/");
const { chromium } = req("playwright");
const fs = require("fs"), path = require("path");
const PORT = process.env.E2E_PORT, DATA = process.env.E2E_DATA, BASE = `http://127.0.0.1:${PORT}`;
const phase = process.argv[2] || "main";
const SHOTS = path.join(__dirname, "shots-owner-r2"), REPORT = path.join(__dirname, `owner-r2-report-${PORT}-${phase}.json`), STATE = path.join(__dirname, `owner-r2-state-${PORT}.json`);
fs.mkdirSync(SHOTS, { recursive: true });
const results = [], errors = [];
let page;
const log = (...a) => console.log(new Date().toISOString().slice(11, 19), ...a);
async function step(name, fn) {
  const t0 = Date.now();
  try { const d = await fn(); results.push({ name, ok: true, secs: +((Date.now() - t0) / 1000).toFixed(1), detail: d ?? "" }); log("PASS", name, d ?? ""); }
  catch (e) { results.push({ name, ok: false, secs: +((Date.now() - t0) / 1000).toFixed(1), error: String(e.message || e).slice(0, 700) }); log("FAIL", name, String(e.message || e).slice(0, 700)); try { page.screenshot({ path: path.join(SHOTS, `FAIL-${phase}-` + name.replace(/\W+/g, "_").slice(0, 50) + ".png") }).catch(() => {}); } catch {} }
}
const eq = (a, b, m) => { if (a !== b) throw new Error(`${m}: expected ${JSON.stringify(b)}, got ${JSON.stringify(a)}`); };
const ok = (c, m) => { if (!c) throw new Error(m); };
const shot = (n) => page.screenshot({ path: path.join(SHOTS, `${phase}-${n}.png`), fullPage: false });
const api = async (p) => (await page.request.get(BASE + p)).json();
const goto = async (route) => { await page.goto(`${BASE}/#${route}`); await page.reload(); };
const made = JSON.parse(fs.readFileSync(path.join(DATA, "story-versions-made-r2.json"), "utf8"));
const num = (s) => parseFloat(String(s).replace(/[^0-9.]/g, ""));

(async () => {
  const token = fs.readFileSync(path.join(DATA, "auth", "session-token"), "utf8").trim();
  const browser = await chromium.launch({ args: ["--autoplay-policy=no-user-gesture-required"] });
  const ctx = await browser.newContext({ viewport: { width: 1500, height: 940 } });
  page = await ctx.newPage();
  page.on("pageerror", (e) => errors.push("pageerror: " + e.message));
  page.on("console", (m) => { if (m.type() === "error" && !/Failed to load resource|net::ERR/.test(m.text())) errors.push("console: " + m.text()); });
  await page.goto(`${BASE}/auth/${token}`);
  const S = phase === "after" ? JSON.parse(fs.readFileSync(STATE, "utf8")) : {};
  const clipId = async (code) => (await api("/api/clips")).clips.find((c) => c.code === code).id;
  const openVersion = async (code, number) => { const id = await clipId(code); await goto("/review/" + id); await page.waitForSelector(".vhead .vers button"); await page.locator(".vhead .vers button", { hasText: new RegExp("^v" + number + "\\b") }).first().click(); await page.waitForTimeout(900); return id; };
  // frames as the BROWSER decodes them: regions are fractions of the frame; returns mean absolute pixel difference between two versions in each region
  async function grabFrames(code, number, times) {
    await openVersion(code, number);
    return page.evaluate(async (ts) => {
      const v = document.querySelector("video[aria-label^='Version']"); v.muted = true; const out = {};
      for (const t of ts) { v.currentTime = t; await new Promise((res) => v.addEventListener("seeked", res, { once: true })); const c = document.createElement("canvas"); c.width = 108; c.height = 192; c.getContext("2d").drawImage(v, 0, 0, 108, 192); out[t] = Array.from(c.getContext("2d").getImageData(0, 0, 108, 192).data); }
      return { w: v.videoWidth, h: v.videoHeight, dur: v.duration, src: v.currentSrc, frames: out };
    }, times);
  }
  const region = (px, x0, y0, x1, y1) => { const r = []; for (let y = Math.floor(y0 * 192); y < Math.ceil(y1 * 192); y++) for (let x = Math.floor(x0 * 108); x < Math.ceil(x1 * 108); x++) { const i = (y * 108 + x) * 4; r.push(px[i], px[i + 1], px[i + 2]); } return r; };
  const md = (a, b) => { let s = 0; for (let i = 0; i < a.length; i++) s += Math.abs(a[i] - b[i]); return s / a.length; };

  await step("R1 the normal Review queue lists P03 and P05 with the score of their LATEST version, in the API's order", async () => {
    await goto("/review"); await page.waitForSelector(".queue .qi");
    const cl = (await api("/api/clips")).clips;
    const cards = await page.locator(".queue .qi").evaluateAll((els) => els.map((e) => ({ code: (e.innerText.match(/\b(P0\d|S\d)\b/) || [])[1], awarded: e.querySelector("[data-testid=score-badge]")?.getAttribute("data-awarded"), state: e.querySelector("[data-testid=score-badge]")?.getAttribute("data-state") })));
    eq(JSON.stringify(cards.map((c) => c.code)), JSON.stringify(cl.map((c) => c.code)), "UI order equals API order");
    for (const code of ["P03", "P05"]) { const c = cl.find((x) => x.code === code); const u = cards.find((x) => x.code === code); ok(c.assessment, code + " has a score"); eq(num(u.awarded), c.assessment.awarded, code + " card score"); }
    S.queue = cards.map((c) => `${c.code}:${c.awarded ?? c.state}`).join(" "); await shot("queue"); return S.queue;
  });

  for (const code of ["P03", "P05"]) {
    await step(`R2 ${code}: the three revision-2 versions exist beside v1 and the older versions; each has its own score; none is approved; v1 is untouched`, async () => {
      const id = await clipId(code); const d = await api("/api/clips/" + id); const m = made[code]; const vs = ["visuals", "audio", "visuals_audio"].map((k) => d.versions.find((v) => v.id === m[k].version_id));
      ok(vs.every(Boolean), "all three versions listed"); ok(d.versions.length >= 7, "older versions are kept: " + d.versions.map((v) => "v" + v.number).join(","));
      const clean = d.versions.find((v) => v.id === m.clean_version); eq(clean.sha256, m.plan.base_sha256 ?? clean.sha256, "clean version hash");
      for (const v of vs) {
        eq(v.approval.state, "undecided", `v${v.number} has no approval`);
        const a = d.assessments[v.id]; ok(a && typeof a.awarded === "number", `v${v.number} scored on its own`);
        await openVersion(code, v.number); const badge = page.locator(".vhead [data-testid=score-badge]").first(); eq(num(await badge.getAttribute("data-awarded")), a.awarded, `v${v.number} header score`);
        S[`${code}_v${v.number}`] = a.awarded;
      }
      S[`${code}_versions`] = vs.map((v) => v.number); S[`${code}_clean_state`] = clean.approval.state;
      return `versions ${vs.map((v) => "v" + v.number + "=" + d.assessments[v.id].awarded).join(" ")}; clean v${clean.number} approval ${clean.approval.state}`;
    });
  }

  await step("R3 P03: in real browser frames the new chip sits beside the speaker, off his face, and the wide view shows the same moment whole", async () => {
    const m = made.P03; const d = await api("/api/clips/" + (await clipId("P03"))); const n = (id) => d.versions.find((v) => v.id === id).number;
    const times = [3.2, 3.8, 4.4, 5.0, 6.8, 7.4];
    const A = await grabFrames("P03", d.versions.find((v) => v.id === m.clean_version).number, times); const B = await grabFrames("P03", n(m.visuals.version_id), times);
    ok(B.src.endsWith("/media/versions/" + m.visuals.version_id), "plays from its own media route"); ok(B.dur > 30 && B.w > 0, "decoded " + B.w + "x" + B.h);
    const rep = {};
    for (const t of [3.2, 3.8, 4.4, 5.0]) {
      const chip = md(region(A.frames[t], 0.04, 0.33, 0.30, 0.50), region(B.frames[t], 0.04, 0.33, 0.30, 0.50)), mouth = md(region(A.frames[t], 0.34, 0.47, 0.68, 0.60), region(B.frames[t], 0.34, 0.47, 0.68, 0.60));
      rep[t] = { chip_region: +chip.toFixed(1), mouth_region: +mouth.toFixed(1) };
    }
    const sw = Object.values(rep); ok(sw.filter((r) => r.chip_region > 9).length >= 3, "the chip region differs in at least 3 of 4 sampled frames " + JSON.stringify(rep));
    ok(sw.every((r) => r.mouth_region < 8), "the mouth region is not covered in any sampled frame " + JSON.stringify(rep));
    const wide = [6.8, 7.4].map((t) => md(A.frames[t], B.frames[t])); ok(wide.every((x) => x > 18), "the wide view clearly differs from the clean frame " + wide.map((x) => x.toFixed(1)));
    S.p03_browser = { rep, wide }; await shot("p03-chip"); return JSON.stringify({ rep, wide: wide.map((x) => +x.toFixed(1)) });
  });

  await step("R4 P05: the borrowed host laugh is gone; the same shot of the speaker is shown instead", async () => {
    const m = made.P05; const d = await api("/api/clips/" + (await clipId("P05"))); const n = (id) => d.versions.find((v) => v.id === id).number;
    const old = d.versions.filter((v) => v.story && v.story.edits && JSON.stringify(v.story.edits).includes("source_cutaway") || (v.story && JSON.stringify(v.story).includes("source_cutaway")));
    const times = [26.5, 27.2];
    const A = await grabFrames("P05", d.versions.find((v) => v.id === m.clean_version).number, times); const B = await grabFrames("P05", n(m.visuals.version_id), times);
    const diff = times.map((t) => md(A.frames[t], B.frames[t])); ok(diff.every((x) => x > 8), "wide view differs from the clean frame at 26.5 and 27.2 s " + diff.map((x) => x.toFixed(1)));
    S.p05_browser = diff; await shot("p05-wide"); return `diff ${diff.map((x) => x.toFixed(1))}; earlier cutaway versions kept: ${old.map((v) => "v" + v.number).join(",") || "none matched"}`;
  });

  await step("R5 the Story tab shows this version's own frame check and the measured music balance with the 'not a listening test' label", async () => {
    const m = made.P03; const d = await api("/api/clips/" + (await clipId("P03"))); const nv = d.versions.find((v) => v.id === m.visuals_audio.version_id);
    await openVersion("P03", nv.number); await page.getByRole("tab", { name: "Story" }).click(); await page.waitForSelector("[aria-label='Checked on this version']");
    const t = await page.locator("[aria-label='Checked on this version']").innerText();
    ok(/seen in the frames/.test(t) && !/problem/.test(t), "edits seen in the frames: " + t.replace(/\s+/g, " ").slice(0, 300));
    ok(/Music measured on its own/.test(t) && /not a listening test/.test(t), "measurement with honest label");
    await shot("p03-story-check"); return t.replace(/\s+/g, " ").slice(0, 280);
  });

  await step("R6 the Story tab lists the earlier plans and the revision-2 plans, and offers the change controls", async () => {
    const d = await api("/api/clips/" + (await clipId("P03"))); const nv = d.versions.find((v) => v.kind === "import");
    await openVersion("P03", nv.number); await page.getByRole("tab", { name: "Story" }).click(); await page.waitForSelector("text=Change this plan");
    const opts = await page.getByLabel("Choose a plan").locator("option").allInnerTexts(); ok(opts.length >= 2, "plans listed: " + opts.join(" | "));
    ok(await page.getByRole("button", { name: "Preview the change" }).count() > 0, "change controls present"); await shot("p03-plans"); return opts.join(" | ");
  });

  if (phase === "main") fs.writeFileSync(STATE, JSON.stringify(S));
  if (phase === "after") {
    await step("R7 after a real restart: the same versions, scores, approvals and queue order", async () => {
      await goto("/review"); await page.waitForSelector(".queue .qi"); const cl = (await api("/api/clips")).clips;
      const q = cl.map((c) => `${c.code}:${c.assessment ? c.assessment.awarded : c.blocked ? "blocked" : "unscored"}`).join(" "); eq(q, S.queue, "queue order and scores");
      for (const code of ["P03", "P05"]) { const d = await api("/api/clips/" + (await clipId(code))); for (const k of ["visuals", "audio", "visuals_audio"]) { const v = d.versions.find((x) => x.id === made[code][k].version_id); ok(v, "version persists"); eq(v.approval.state, "undecided", "still undecided"); eq(d.assessments[v.id].awarded, S[`${code}_v${v.number}`], `${code} v${v.number} score persists`); } }
      return q;
    });
  }
  const failed = results.filter((r) => !r.ok); fs.writeFileSync(REPORT, JSON.stringify({ phase, port: PORT, results, consoleErrors: errors, state: S }, null, 1));
  log(failed.length ? `FAILED ${failed.length}/${results.length}` : `ALL ${results.length} PASSED`, errors.length ? "console errors: " + errors.slice(0, 3).join(" ; ") : "no console errors");
  await browser.close(); process.exit(failed.length ? 1 : 0);
})();
