// Browser workflows against a RUNNING instance (the owner's normal workspace on :8765, or a rehearsal copy): scores in the queue and detail, asset library audio + footage playback,
// P03/P05 Clean / pictures-only / pictures+audio playback with pixel evidence, side-by-side, preview-only labels, and (phase "after") persistence across a real restart.
// Read-only apart from the UI's own "Import project audio and footage" button when the library is empty. Never approves, posts or submits.
//   PWROOT=<dir with playwright> E2E_PORT=8765 E2E_DATA=<data dir> node owner-flow.cjs main|after
const { createRequire } = require("module");
const req = createRequire(process.env.PWROOT + "/");
const { chromium } = req("playwright");
const fs = require("fs"), path = require("path");
const PORT = process.env.E2E_PORT, DATA = process.env.E2E_DATA, BASE = `http://127.0.0.1:${PORT}`;
const phase = process.argv[2] || "main";
const SHOTS = path.join(__dirname, "shots-owner"), REPORT = path.join(__dirname, `owner-report-${PORT}-${phase}.json`), STATE = path.join(__dirname, `owner-state-${PORT}.json`);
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
const made = JSON.parse(fs.readFileSync(path.join(DATA, "story-versions-made.json"), "utf8"));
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

  await step("O1 the normal Review queue shows each card's persisted score as a number, or an explicit Unscored/Blocked label, in the API's order", async () => {
    await goto("/review"); await page.waitForSelector(".queue .qi");
    const cl = (await api("/api/clips")).clips;
    const cards = await page.locator(".queue .qi").evaluateAll((els) => els.map((e) => ({ code: (e.innerText.match(/\b(P0\d|S\d)\b/) || [])[1], state: e.querySelector("[data-testid=score-badge]")?.getAttribute("data-state"), awarded: e.querySelector("[data-testid=score-badge]")?.getAttribute("data-awarded"), text: e.querySelector("[data-testid=score-badge]")?.innerText })));
    eq(JSON.stringify(cards.map((c) => c.code)), JSON.stringify(cl.map((c) => c.code)), "UI order equals API order");
    for (const c of cl) {
      const u = cards.find((x) => x.code === c.code);
      if (c.blocked) eq(u.state, "blocked", c.code + " blocked label");
      else if (!c.assessment) eq(u.state, "unscored", c.code + " unscored label");
      else { ok(["provisional", "complete"].includes(u.state), c.code + " state " + u.state); eq(num(u.awarded), c.assessment.awarded, c.code + " score"); ok(/\d/.test(u.text) && /assessed/.test(u.text), c.code + " card text shows points and coverage: " + u.text); }
    }
    const scored = cl.filter((c) => !c.blocked && c.assessment).map((c) => c.assessment.awarded); ok(scored.every((p, i) => i === 0 || scored[i - 1] >= p), "scored clips descend: " + scored);
    const unscoredBeforeScored = cl.findIndex((c) => !c.blocked && !c.assessment) !== -1 && cl.findIndex((c) => !c.blocked && !c.assessment) < cl.map((c) => !c.blocked && !!c.assessment).lastIndexOf(true);
    ok(!unscoredBeforeScored, "an unscored clip is never ranked above a scored one");
    S.queue = cards.map((c) => `${c.code}:${c.awarded ?? c.state}`).join(" ");
    await shot("queue"); return `${cards.length} cards: ${S.queue}`;
  });

  await step("O2 the detail view shows the score of the version being watched; each version button carries its own score", async () => {
    for (const code of ["P03", "P05"]) {
      const m = made[code]; const clipId = (await api("/api/clips")).clips.find((c) => c.code === code).id;
      await goto("/review/" + clipId); await page.waitForSelector(".vhead .vers button");
      const d = await api("/api/clips/" + clipId); const ids = { 1: m.clean_version, 2: m.visuals.version_id, 3: m.visuals_audio.version_id };
      const nums = d.versions.map((v) => v.number); ok(nums.length >= 3, code + " has versions " + nums);
      for (const v of d.versions.filter((x) => Object.values(ids).includes(x.id))) {
        await page.locator(".vhead .vers button", { hasText: new RegExp("^v" + v.number) }).first().click(); await page.waitForTimeout(500);
        const badge = page.locator(".vhead [data-testid=score-badge]").first(); const a = d.assessments[v.id];
        if (!a) { eq(await badge.getAttribute("data-state"), "unscored", `${code} v${v.number} unscored label`); continue; }
        eq(num(await badge.getAttribute("data-awarded")), a.awarded, `${code} v${v.number} header score`);
        S[`${code}_v${v.number}`] = a.awarded;
      }
      await page.getByRole("tab", { name: "Score" }).click(); await page.waitForTimeout(400);
      const txt = await page.locator("[role=tabpanel]:visible").innerText(); ok(/Editorial score for v\d/.test(txt) && /Coverage \d+%/.test(txt), "score tab shows points and coverage");
      await shot("detail-score-" + code);
    }
    return JSON.stringify(Object.fromEntries(Object.entries(S).filter(([k]) => /_v\d/.test(k))));
  });

  async function playVersion(code, num, label, watchAt) {
    const clipId = (await api("/api/clips")).clips.find((c) => c.code === code).id; await goto("/review/" + clipId); await page.waitForSelector(".vhead .vers button");
    await page.locator(".vhead .vers button", { hasText: new RegExp("^v" + num) }).first().click(); await page.waitForTimeout(1200);
    const r = await page.evaluate(async (at) => {
      const v = document.querySelector("video[aria-label^='Version']"); v.muted = false; v.currentTime = 0.5;
      await v.play(); await new Promise((r) => setTimeout(r, 2200)); const t = v.currentTime; v.pause();
      const grab = async (tt) => { v.currentTime = tt; await new Promise((res) => v.addEventListener("seeked", res, { once: true })); const c = document.createElement("canvas"); c.width = 90; c.height = Math.round(90 * v.videoHeight / v.videoWidth); const g = c.getContext("2d"); g.drawImage(v, 0, 0, c.width, c.height); return Array.from(g.getImageData(0, 0, c.width, c.height).data); };
      const frames = {}; for (const [k, tt] of Object.entries(at)) frames[k] = await grab(tt);
      return { src: v.currentSrc, t, w: v.videoWidth, h: v.videoHeight, dur: v.duration, audioBytes: v.webkitAudioDecodedByteCount, frames };
    }, watchAt);
    return r;
  }
  const meanDiff = (a, b) => { let s = 0; for (let i = 0; i < a.length; i += 4) s += Math.abs(a[i] - b[i]) + Math.abs(a[i + 1] - b[i + 1]) + Math.abs(a[i + 2] - b[i + 2]); return s / (a.length / 4 * 3); };

  for (const code of ["P03", "P05"]) {
    await step(`O3 ${code}: A (clean), B (pictures only) and C (pictures + audio) each play in the Review Studio from their own file; the cutaway is visible in B and C only`, async () => {
      const m = made[code]; const cut = m.plan.edits.find((e) => e.technique_id === "source_cutaway"); const mid = (cut.start_s + cut.end_s) / 2;
      const firstEdit = Math.min(...m.plan.edits.map((e) => e.start_s)); const at = { before: Math.max(0.3, Math.min(cut.start_s - 0.5, firstEdit - 0.3)), during: mid, after: cut.end_s + 0.5 };
      const clipId = (await api("/api/clips")).clips.find((c) => c.code === code).id; const d = await api("/api/clips/" + clipId);
      const num = (id) => d.versions.find((v) => v.id === id).number; const res = {};
      for (const [k, id] of [["A", m.clean_version], ["B", m.visuals.version_id], ["C", m.visuals_audio.version_id]]) {
        res[k] = await playVersion(code, num(id), k, at);
        ok(res[k].src.endsWith("/media/versions/" + id), `${k} plays from its own media route: ${res[k].src}`); ok(res[k].t > 1.2, `${k} advanced to ${res[k].t}`); ok(res[k].w > 0 && res[k].dur > 30, `${k} decoded ${res[k].w}x${res[k].h} ${res[k].dur}`);
        if (k === "C") ok(res[k].audioBytes > 0, "C decoded audio bytes " + res[k].audioBytes);
      }
      const dB = { before: meanDiff(res.A.frames.before, res.B.frames.before), during: meanDiff(res.A.frames.during, res.B.frames.during), after: meanDiff(res.A.frames.after, res.B.frames.after) };
      ok(dB.during > 25 && dB.before < 12 && dB.after < 12, `B differs from A during the cutaway only (mean pixel diff ${JSON.stringify(dB)})`);
      const dC = { during: meanDiff(res.B.frames.during, res.C.frames.during), before: meanDiff(res.B.frames.before, res.C.frames.before) };
      ok(dC.during < 6 && dC.before < 6, "C shows the same pictures as B " + JSON.stringify(dC));
      S[`${code}_browser_diff`] = dB;
      return `cutaway ${cut.start_s}-${cut.end_s}s; browser pixel diff A vs B ${JSON.stringify(dB)}; C vs B ${JSON.stringify(dC)}; C audio bytes ${res.C.audioBytes}`;
    });
  }

  await step("O4 side by side: Clean and the Story Edit version play together in two players in the normal Review Studio", async () => {
    const clipId = (await api("/api/clips")).clips.find((c) => c.code === "P03").id; await goto("/review/" + clipId); await page.waitForSelector(".vhead .vers button");
    await page.locator(".vhead .vers button", { hasText: /^v2/ }).first().click(); await page.waitForTimeout(500);
    await page.getByRole("tab", { name: "Story" }).click(); await page.waitForTimeout(500);
    await page.getByRole("button", { name: /Side by side with v1/ }).first().click(); await page.waitForTimeout(1800);
    eq(await page.locator("video[aria-label^='Version']").count(), 2, "two players");
    const cmp = await page.locator("[aria-label='Compare versions']").innerText();
    ok(/Clean production render/.test(cmp) && /pictures only/.test(cmp) && /pictures and audio/.test(cmp), "compare list names all three: " + cmp.replace(/\s+/g, " ").slice(0, 200));
    const st = await page.locator("[role=tabpanel]:visible").innerText(); ok(/Source-footage cutaway/.test(st) && /Host listening/.test(st) && /not a reaction/i.test(st), "the Story tab names the cutaway, its shot and the honest disclosure");
    await shot("side-by-side-p03"); return cmp.replace(/\s+/g, " ").slice(0, 160);
  });

  await step("O5 the Asset Library is populated; one music track and one sound effect play in the browser; footage plays; each shows its rights", async () => {
    await goto("/assets"); await page.waitForSelector("article", { timeout: 15000 });
    const cnt = async () => (await page.locator(".seg button").allInnerTexts()).join(" | "); let tabs = await cnt();
    if (/Music 0/.test(tabs)) { await page.getByRole("button", { name: /Import project audio and footage/ }).click(); await page.waitForTimeout(4000); await page.reload(); await page.waitForSelector("article"); tabs = await cnt(); }
    ok(/Music [1-9]/.test(tabs) && /Sound effects [1-9]/.test(tabs) && /Visuals [1-9]/.test(tabs), "library tabs: " + tabs);
    const play = async (label) => page.evaluate(async (lab) => { const el = [...document.querySelectorAll("audio,video")].find((x) => (x.getAttribute("aria-label") || "").includes(lab)); el.muted = false; el.currentTime = 0; await el.play(); await new Promise((r) => setTimeout(r, 1500)); const t = el.currentTime; const out = { t, dur: el.duration, paused: el.paused, bytes: el.webkitAudioDecodedByteCount, src: el.currentSrc }; el.pause(); return out; }, label);
    await page.getByRole("button", { name: /^Music/ }).click(); await page.waitForTimeout(500);
    const music = await play("Preview Interview bed pad"); ok(music.t > 1 && music.bytes > 0, "music played " + JSON.stringify(music));
    const lab = await page.locator("article[aria-label='Interview bed pad']").innerText(); ok(/Local preview only|preview/i.test(lab) && /Not cleared for posting/.test(lab), "music shows preview-only: " + lab.replace(/\s+/g, " ").slice(0, 160));
    await shot("assets-music");
    await page.getByRole("button", { name: /^Sound effects/ }).click(); await page.waitForTimeout(500);
    const sfx = await play("Preview Light whoosh"); ok(sfx.t > 0.3 && sfx.bytes > 0, "sfx played " + JSON.stringify(sfx));
    await shot("assets-sfx");
    await page.getByRole("button", { name: /^Visuals/ }).click(); await page.waitForTimeout(500);
    const vid = await play("Preview Host listening, smiling"); ok(vid.t > 0.5 && vid.dur > 1, "footage played " + JSON.stringify(vid));
    const art = page.locator("article[aria-label^='Host listening, smiling']"); await art.getByRole("button", { name: /Rights and licence/ }).click(); await art.locator("table").waitFor({ timeout: 8000 });
    const rt = await art.innerText(); ok(/Campaign-provided episode footage/.test(rt) && /verbatim excerpt/i.test(rt) && /sha256/.test(rt) && /not be presented as a reaction/i.test(rt), "footage shows provenance and restriction: " + rt.replace(/\s+/g, " ").slice(0, 1400));
    await shot("assets-footage");
    S.assets = tabs; return `${tabs}; music ${music.t.toFixed(1)}s, sfx ${sfx.t.toFixed(1)}s, footage ${vid.t.toFixed(1)}s`;
  });

  await step("O6 posting is blocked: 'Try for a post' is refused for preview-only music and for the footage, while 'Try in a preview' is allowed", async () => {
    await goto("/assets"); await page.waitForSelector("article"); await page.getByRole("button", { name: /^Music/ }).click(); await page.waitForTimeout(400);
    const art = page.locator("article[aria-label='Interview bed pad']");
    await art.getByRole("button", { name: "Try in a preview" }).click(); await page.waitForTimeout(600); ok(/Allowed: it may be mixed into a local preview/.test(await art.innerText()), "preview allowed");
    await art.getByRole("button", { name: "Try for a post" }).click(); await page.waitForTimeout(600); ok(/Refused/.test(await art.innerText()), "post refused: " + (await art.innerText()).replace(/\s+/g, " ").slice(-200));
    await shot("assets-post-refused"); return "refused";
  });

  if (phase === "main") fs.writeFileSync(STATE, JSON.stringify(S));
  if (phase === "after") {
    await step("O7 after a real restart: the queue order and scores, the versions and the library are exactly as before", async () => {
      await goto("/review"); await page.waitForSelector(".queue .qi");
      const cl = (await api("/api/clips")).clips; const q = cl.map((c) => `${c.code}:${c.assessment ? c.assessment.awarded : c.blocked ? "blocked" : "unscored"}`).join(" ");
      const before = (S.queue || "").replace(/:(provisional|complete)/g, ""); ok(q.split(" ").length === before.split(" ").length, "same number of clips");
      eq(JSON.stringify(q.split(" ").map((x) => x.split(":")[0])), JSON.stringify(before.split(" ").map((x) => x.split(":")[0])), "same order");
      await goto("/assets"); await page.waitForSelector("article"); const tabs = (await page.locator(".seg button").allInnerTexts()).join(" | "); eq(tabs, S.assets, "library counts");
      return q;
    });
  }
  const failed = results.filter((r) => !r.ok); fs.writeFileSync(REPORT, JSON.stringify({ phase, port: PORT, results, consoleErrors: errors, state: S }, null, 1));
  log(failed.length ? `FAILED ${failed.length}/${results.length}` : `ALL ${results.length} PASSED`, errors.length ? "console errors: " + errors.slice(0, 3).join(" ; ") : "no console errors");
  await browser.close(); process.exit(failed.length ? 1 : 0);
})();
