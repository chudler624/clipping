// The normal app, real browser. Part 1 on the owner instance (LIVE): paste the two TJR links, show imported rules / source leads / the exact blocker, the disclosure card, the archived+new audio library.
// Part 2 on a REHEARSAL copy of the owner data (REH): a posting package for an already-approved version, showing the disclosure packaging. Never joins, signs in anywhere, posts or uploads.
//   PWROOT=<dir with playwright> LIVE_PORT=8765 LIVE_DATA=<dir> REH_PORT=8771 REH_DATA=<dir> node owner-r3-flow.cjs
const { createRequire } = require("module");
const req = createRequire(process.env.PWROOT + "/");
const { chromium } = req("playwright");
const fs = require("fs"), path = require("path");
const LIVE = `http://127.0.0.1:${process.env.LIVE_PORT}`, REH = `http://127.0.0.1:${process.env.REH_PORT}`;
const SHOTS = path.join(__dirname, "shots-r3"); fs.mkdirSync(SHOTS, { recursive: true });
const results = [], errors = []; let page;
const log = (...a) => console.log(new Date().toISOString().slice(11, 19), ...a);
async function step(name, fn) { const t0 = Date.now(); try { const d = await fn(); results.push({ name, ok: true, secs: +((Date.now() - t0) / 1000).toFixed(1), detail: d ?? "" }); log("PASS", name, JSON.stringify(d ?? "").slice(0, 300)); } catch (e) { results.push({ name, ok: false, error: String(e.message || e).slice(0, 700) }); log("FAIL", name, String(e.message || e).slice(0, 700)); try { await page.screenshot({ path: path.join(SHOTS, "fail-" + results.length + ".png") }); } catch {} } }
const ok = (c, m) => { if (!c) throw new Error(m); };
const CP = "https://contentrewards.com/c/campaigns/a2730f07-3202-4e24-8b92-9d7a34e29383", BP = "https://reachclipping.com/TJR";
const tok = (d) => fs.readFileSync(path.join(d, "auth", "session-token"), "utf8").trim();
(async () => {
  const b = await chromium.launch(); const ctx = await b.newContext({ viewport: { width: 1400, height: 1000 } }); page = await ctx.newPage();
  page.on("console", (m) => { if (m.type() === "error" && !/Failed to load resource/.test(m.text())) errors.push(m.text()); }); page.on("pageerror", (e) => errors.push(String(e)));
  page.on("response", (r) => { if (r.status() >= 400) errors.push(`HTTP ${r.status()} ${r.url().replace(/\?.*/, "")}`); });
  const api = async (base, p, opt) => (await page.request.fetch(base + p, { ...(opt || {}), headers: { "x-clipops": "1", ...(opt?.headers || {}) } }));
  await page.goto(LIVE + "/auth/" + tok(process.env.LIVE_DATA));
  let tjrId;

  await step("R1 paste the two TJR links in the normal app: campaign saved, rules imported, channels listed as places to look", async () => {
    const before = await (await api(LIVE, "/api/campaigns")).json();
    await page.goto(LIVE + "/#/campaigns"); await page.reload(); await page.getByText("Add a campaign").click();
    await page.fill("#imp-url", CP); await page.fill("#imp-req", BP);
    await page.getByRole("button", { name: "Save campaign and read the pages" }).click();
    await page.waitForSelector("[data-testid=intake-card]", { timeout: 90000 });
    const h1 = await page.locator("h1").first().innerText(), rules = await page.locator("[data-testid=intake-rules]").innerText(), leads = await page.locator("[data-testid=intake-leads]").innerText(), next = await page.locator("[data-testid=intake-next]").innerText();
    await page.screenshot({ path: path.join(SHOTS, "r1-tjr-intake-live.png"), fullPage: true });
    ok(/TJR/.test(h1) && /#TJR/.test(rules) && /Not allowed/.test(rules), h1 + " | " + rules.slice(0, 300));
    ok(/TJRTrades/.test(leads) && /TRichesTrades/.test(leads) && /Lead: not footage/.test(leads), leads.slice(0, 300));
    tjrId = (await (await api(LIVE, "/api/campaigns")).json()).campaigns.find((c) => /TJR/.test(c.name)).id;
    return { campaigns_before: before.campaigns.length, name: h1, next: next.slice(0, 200) };
  });

  await step("R2 the exact production blockers for TJR: a channel is not footage, logos are not allowed, no disclosure wording is guessed", async () => {
    const r = await (await api(LIVE, `/api/campaigns/${tjrId}/production-readiness`)).json(); const m = r.missing.join(" | ");
    ok(!r.can_start && /places to look and not footage/.test(m) && /logos of any kind are not allowed/.test(m) && /paid-promotion wording/.test(m), m);
    return m.slice(0, 700);
  });

  await step("R3 the disclosure card for TJR: wording unset blocks, five requirements are kept apart on each platform", async () => {
    await page.goto(LIVE + "/#/campaigns/" + tjrId); await page.reload();
    await page.waitForSelector("[data-testid=disclosure-card]");
    const unset = await page.locator("[data-testid=disc-unset]").innerText();
    ok(/will not guess/.test(unset), unset);
    for (const p of ["TikTok", "Instagram", "YouTube"]) {
      await page.getByRole("tab", { name: p }).click();
      const t = await page.locator("[data-testid=disclosure-plan]").innerText();
      ok(/On-screen disclosure at the start/.test(t) && /Written disclosure at the top of the caption/.test(t) && /set by you|you, by hand/.test(t) && /Spoken disclosure/.test(t), p + ": " + t.slice(0, 200));
      if (p === "YouTube") ok(/Disclosure in the thumbnail/.test(t) && /Paid promotion/i.test(t), "youtube thumbnail/paid promotion");
      if (p === "Instagram") ok(/#TJR/.test(t) && /Paid partnership/i.test(t), "instagram: " + t.slice(0, 300));
      await page.locator("[data-testid=disclosure-card]").screenshot({ path: path.join(SHOTS, `r3-disclosure-${p}.png`) });
    }
    return { unset };
  });

  await step("R4 Serhant keeps its earlier default, labelled as not a campaign rule", async () => {
    const cs = (await (await api(LIVE, "/api/campaigns")).json()).campaigns; const s = cs.find((c) => /Serhant|Inside Deal/i.test(c.name));
    await page.goto(LIVE + "/#/campaigns/" + s.id); await page.reload(); await page.waitForSelector("[data-testid=disclosure-card]");
    const t = await page.locator("[data-testid=disc-current]").innerText();
    ok(/#ad/.test(t) && /not a campaign rule/.test(t), t);
    await page.locator("[data-testid=disclosure-card]").screenshot({ path: path.join(SHOTS, "r4-serhant-disclosure.png") });
    return t;
  });

  await step("R5 audio library: every earlier item is archived from default browsing (kept, not deleted); new beds and effects are playable", async () => {
    await page.goto(LIVE + "/#/assets"); await page.reload(); await page.waitForSelector("article[aria-label]");
    const music = await page.locator("article[aria-label]").allInnerTexts();
    ok(music.length === 5, "default music cards: " + music.length);
    ok(!music.some((t) => /Interview bed pad|Reflective pad|Tension drone/i.test(t)), "an old bed is still visible");
    await page.screenshot({ path: path.join(SHOTS, "r5-music-default.png"), fullPage: true });
    const hidden = await page.getByText(/archived item/).first().innerText().catch(() => "");
    // each bed plays: load it in the page and read its real duration
    const info = await page.evaluate(async () => {
      const out = [];
      for (const a of document.querySelectorAll("audio")) {
        await new Promise((res) => { a.preload = "auto"; a.addEventListener("loadedmetadata", res, { once: true }); a.addEventListener("error", res, { once: true }); a.load(); setTimeout(res, 8000); });
        out.push({ label: a.getAttribute("aria-label"), duration: a.duration, error: a.error && a.error.code });
      }
      return out;
    });
    ok(info.length === 5 && info.every((x) => x.duration > 30 && !x.error), JSON.stringify(info));
    await page.getByRole("button", { name: /Sound effects/ }).click();
    const sfx = await page.locator("article[aria-label]").allInnerTexts();
    ok(sfx.length === 4, "default sfx cards: " + sfx.length);
    const sinfo = await page.evaluate(async () => { const out = []; for (const a of document.querySelectorAll("audio")) { await new Promise((res) => { a.preload = "auto"; a.addEventListener("loadedmetadata", res, { once: true }); a.addEventListener("error", res, { once: true }); a.load(); setTimeout(res, 8000); }); out.push({ label: a.getAttribute("aria-label"), duration: a.duration, error: a.error && a.error.code }); } return out; });
    ok(sinfo.length === 4 && sinfo.every((x) => x.duration > 0.2 && !x.error), JSON.stringify(sinfo));
    await page.screenshot({ path: path.join(SHOTS, "r5-sfx-default.png"), fullPage: true });
    await page.selectOption("select[aria-label='Archived items']", "only");
    await page.waitForTimeout(600);
    const arch = await page.locator("article[aria-label]").count();
    await page.getByRole("button", { name: /Music/ }).click(); await page.waitForTimeout(300);
    const archMusic = await page.locator("article[aria-label]").count();
    await page.screenshot({ path: path.join(SHOTS, "r5-archived-only.png"), fullPage: true });
    ok(arch + archMusic >= 11, "archived sfx " + arch + " music " + archMusic);
    return { hidden, beds: info.map((x) => `${x.label}: ${x.duration.toFixed(1)} s`), sfx: sinfo.map((x) => `${x.label}: ${x.duration.toFixed(2)} s`), archived_sfx_view: arch, archived_music_view: archMusic };
  });

  await step("R6 rights: the new audio is local preview only and cannot go to Ready to Post", async () => {
    const rows = (await (await api(LIVE, "/api/assets")).json()).assets;
    ok(rows.length === 9 && rows.every((a) => a.rights.state === "local_preview_only" && !a.rights.publication_ok), JSON.stringify(rows.map((a) => [a.title, a.rights.state])));
    const r = await api(LIVE, `/api/assets/${rows[0].id}/rights-check?purpose=publication`);
    ok(r.status() >= 400, "publication check status " + r.status());
    return { states: [...new Set(rows.map((a) => a.rights.state))], publication_check: r.status() };
  });

  await step("R7 packaging on a rehearsal copy: the disclosure plan with manual posting instructions", async () => {
    await page.goto(REH + "/auth/" + tok(process.env.REH_DATA)); await page.goto(REH + "/#/publish"); await page.reload();
    await page.waitForSelector("[data-testid=pkg-disclosure]", { timeout: 30000 });
    const t = await page.locator("[data-testid=pkg-disclosure]").innerText();
    ok(/Instagram/.test(t) && /Paid partnership/i.test(t) && /Open Advanced settings|Advanced settings/.test(t) && /Spoken disclosure/.test(t) && /Exact words/.test(t), t.slice(0, 500));
    ok(/menu names|usual ones/i.test(t), "UI-version caveat missing");
    await page.locator("[data-testid=pkg-disclosure]").screenshot({ path: path.join(SHOTS, "r7-package-disclosure.png") });
    const checks = await page.locator(".chk").allInnerTexts();
    await page.screenshot({ path: path.join(SHOTS, "r7-publish-full.png"), fullPage: true });
    return { disclosure_checks: checks.filter((c) => /isclosure/.test(c)).map((c) => c.replace(/\s+/g, " ").slice(0, 190)) };
  });

  await step("R8 no console errors", async () => { ok(errors.length === 0, errors.slice(0, 3).join(" | ")); });
  fs.writeFileSync(path.join(SHOTS, "owner-r3-report.json"), JSON.stringify({ results, errors }, null, 1));
  await b.close();
  const bad = results.filter((r) => !r.ok); console.log(`\n${results.length - bad.length}/${results.length} passed`); process.exit(bad.length ? 1 : 0);
})();
