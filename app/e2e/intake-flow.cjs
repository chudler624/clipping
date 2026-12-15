// Real browser, real public pages: the TJR two-link intake, a gated-brief fallback, a specific video, and a direct-asset campaign. Isolated instance (E2E_PORT, E2E_DATA); never joins, signs in or posts.
//   PWROOT=<dir with playwright> E2E_PORT=8792 E2E_DATA=<data dir> node intake-flow.cjs
const { createRequire } = require("module");
const req = createRequire(process.env.PWROOT + "/");
const { chromium } = req("playwright");
const fs = require("fs"), path = require("path");
const PORT = process.env.E2E_PORT, DATA = process.env.E2E_DATA, BASE = `http://127.0.0.1:${PORT}`;
const SHOTS = path.join(__dirname, "shots-intake"); fs.mkdirSync(SHOTS, { recursive: true });
const results = [], errors = []; let page;
const log = (...a) => console.log(new Date().toISOString().slice(11, 19), ...a);
async function step(name, fn) { const t0 = Date.now(); try { const d = await fn(); results.push({ name, ok: true, secs: +((Date.now() - t0) / 1000).toFixed(1), detail: d ?? "" }); log("PASS", name, d ?? ""); } catch (e) { results.push({ name, ok: false, error: String(e.message || e).slice(0, 600) }); log("FAIL", name, String(e.message || e).slice(0, 600)); try { await page.screenshot({ path: path.join(SHOTS, "fail-" + results.length + ".png") }); } catch {} } }
const ok = (c, m) => { if (!c) throw new Error(m); };
const CP = "https://contentrewards.com/c/campaigns/a2730f07-3202-4e24-8b92-9d7a34e29383", BP = "https://reachclipping.com/TJR";
const api = async (p, opt) => (await page.request.fetch(BASE + p, { ...(opt || {}), headers: { "x-clipops": "1", ...(opt?.headers || {}) } }));
(async () => {
  const b = await chromium.launch(); const ctx = await b.newContext({ viewport: { width: 1400, height: 1000 } }); page = await ctx.newPage();
  page.on("console", (m) => { if (m.type() === "error") errors.push(m.text()); }); page.on("pageerror", (e) => errors.push(String(e)));
  await page.goto(BASE + "/auth/" + fs.readFileSync(path.join(DATA, "auth", "session-token"), "utf8").trim());

  const addAndOpen = async () => { await page.goto(BASE + "/#/campaigns"); await page.reload(); await page.getByText("Add a campaign").click(); };

  await step("I1 two pasted links save the TJR campaign and show its rules and channel leads (real pages)", async () => {
    await addAndOpen();
    await page.fill("#imp-url", CP); await page.fill("#imp-req", BP);
    await page.getByRole("button", { name: "Save campaign and read the pages" }).click();
    await page.waitForSelector("[data-testid=intake-card]", { timeout: 90000 });
    const h1 = await page.locator("h1").first().innerText();
    const rules = await page.locator("[data-testid=intake-rules]").innerText();
    const leads = await page.locator("[data-testid=intake-leads]").innerText();
    const next = await page.locator("[data-testid=intake-next]").innerText();
    await page.screenshot({ path: path.join(SHOTS, "i1-tjr-intake.png"), fullPage: true });
    ok(/TJR \$100,000 Clipping Campaign/.test(h1), "campaign name from the page heading: " + h1);
    ok(/#TJR/.test(rules) && /Not allowed/.test(rules) && /5000/.test(rules.replace(",", "")), "rules: " + rules.slice(0, 400));
    ok(/TJRTrades/.test(leads) && /TRichesTrades/.test(leads) && /Channel \(a place to look\)/.test(leads) && /Lead: not footage/.test(leads), "channel leads: " + leads.slice(0, 300));
    ok(/Paste one exact video link/.test(next), "next step: " + next);
    return { name: h1, next: next.slice(0, 160), rules: rules.replace(/\s+/g, " ").slice(0, 260) };
  });

  await step("I2 production readiness names the real blockers: a channel is not footage; logos are not allowed", async () => {
    const id = (await (await api("/api/campaigns")).json()).campaigns.find((c) => /TJR/.test(c.name)).id;
    const r = await (await api(`/api/campaigns/${id}/production-readiness`)).json();
    const m = r.missing.join(" | ");
    ok(!r.can_start && /places to look and not footage/.test(m) && /logos of any kind are not allowed/.test(m) && !/watermark image/.test(m), m);
    return m.slice(0, 400);
  });

  await step("I3 a specific video from a listed channel is a candidate, checked publicly, never downloaded", async () => {
    await page.fill("#lead-url", "https://www.youtube.com/watch?v=uz3s7SyDoyQ"); await page.getByRole("button", { name: "Add", exact: true }).click();
    await page.waitForSelector("text=I Traveled to Japan With an Unlimited Budget", { timeout: 30000 });
    const t = await page.locator("[data-testid=intake-leads]").innerText();
    ok(/On a channel the campaign lists/.test(t) && /Needs a file from you/.test(t), t.slice(0, 400));
    const next = await page.locator("[data-testid=intake-next]").innerText();
    ok(/does not download/.test(next), next);
    await page.screenshot({ path: path.join(SHOTS, "i3-video-candidate.png"), fullPage: true });
    return next.slice(0, 200);
  });

  await step("I4 a video from someone else's channel (another clipper's upload) is flagged, not accepted as listed", async () => {
    await page.fill("#lead-url", "https://www.youtube.com/watch?v=7w9Do5-W85E"); await page.getByRole("button", { name: "Add", exact: true }).click();
    await page.waitForSelector("text=Not on a listed channel", { timeout: 30000 });
    return "flagged: not on a listed channel";
  });

  await step("I5 the same two links pasted again update the same campaign (no duplicate)", async () => {
    await addAndOpen();
    await page.fill("#imp-url", CP); await page.fill("#imp-req", BP);
    await page.getByRole("button", { name: "Save campaign and read the pages" }).click();
    await page.waitForSelector("[data-testid=intake-card]", { timeout: 90000 });
    const n = (await (await api("/api/campaigns")).json()).campaigns.filter((c) => /TJR/.test(c.name)).length;
    ok(n === 1, "campaigns named TJR: " + n);
    return "still one TJR campaign";
  });

  await step("I6 a gated requirements page keeps the campaign and offers the paste fallback; pasting fills the rules", async () => {
    await addAndOpen();
    await page.fill("#imp-req", "https://reachclipping.com/DoesNotExistForSure-404");
    await page.getByRole("button", { name: "Save campaign and read the pages" }).click();
    await page.waitForSelector("[data-testid=intake-card]", { timeout: 60000 });
    const t = await page.locator("[data-testid=intake-card]").innerText();
    ok(/Not found|No readable text|Needs a login|Could not be reached/.test(t) && /Requirements text|paste the requirements text/i.test(t), t.slice(0, 500));
    ok(/Paste the requirements link, or paste the brief text/.test(await page.locator("[data-testid=intake-next]").innerText()), "next step text");
    await page.fill("[aria-label='Requirements text']", "Your captions must use the hashtag: #Acme\nLogos of any kind are not allowed.\nContent may be sourced from any video featuring Acme.");
    await page.getByRole("button", { name: "Use this text" }).click();
    await page.waitForSelector("[data-testid=intake-rules]", { timeout: 20000 });
    const rules = await page.locator("[data-testid=intake-rules]").innerText();
    ok(/#Acme/.test(rules), rules);
    await page.screenshot({ path: path.join(SHOTS, "i6-gated-fallback.png"), fullPage: true });
    return "campaign kept; pasted text filled: " + rules.replace(/\s+/g, " ").slice(0, 160);
  });

  await step("I7 a direct-asset campaign: fetch needs the owner's statement, then registers an UNAUTHORISED source (real HTTPS fetch of a small public sample file)", async () => {
    await addAndOpen();
    await page.getByRole("tab", { name: "By hand" }).click();
    await page.fill("#man-name", "Direct asset test campaign");
    await page.fill("#man-brief", "Source footage is supplied by the campaign as a direct file. Your captions must use the hashtag: #AssetTest");
    await page.getByRole("button", { name: "Add campaign" }).click();
    await page.waitForSelector("h1:has-text('Direct asset test campaign')", { timeout: 20000 });
    const id = (await (await api("/api/campaigns")).json()).campaigns.find((c) => /Direct asset/.test(c.name)).id;
    const lead = await (await api(`/api/campaigns/${id}/source-leads`, { method: "POST", data: { url: "https://interactive-examples.mdn.mozilla.net/media/cc0-videos/flower.mp4" } })).json();
    ok(lead.lead && lead.lead.kind === "direct_asset", JSON.stringify(lead).slice(0, 200));
    await page.reload(); await page.waitForSelector("[data-testid=intake-leads]");
    ok(/Fetch it once/.test(await page.locator("[data-testid=intake-card]").innerText()), "fetch button visible");
    ok(await page.getByRole("button", { name: "Fetch it once" }).isDisabled(), "fetch is disabled until the owner confirms");
    const refused = await api(`/api/source-leads/${lead.lead.id}/acquire`, { method: "POST", data: { confirm_campaign_supplied: false } });
    ok(refused.status() === 400, "server refuses without the statement: " + refused.status());
    await page.getByLabel("The campaign supplied this file for clipping").check();
    await page.getByRole("button", { name: "Fetch it once" }).click();
    await page.waitForSelector("text=File registered", { timeout: 120000 });
    const src = (await (await api(`/api/campaigns/${id}/sources`)).json()).sources[0];
    ok(src && src.authorized === false && /flower/.test(src.origin_url) && src.sha256 && src.duration_s > 3, JSON.stringify(src).slice(0, 300));
    const nxt = await page.locator("[data-testid=intake-next]").innerText();
    ok(/not confirmed as authorised|Say where it came from/.test(nxt), nxt);
    await page.screenshot({ path: path.join(SHOTS, "i7-direct-asset.png"), fullPage: true });
    return `registered ${src.title} ${src.duration_s}s sha ${src.sha256.slice(0, 12)} authorized=${src.authorized}`;
  });

  await step("I8 no console errors", async () => { ok(errors.length === 0, errors.join(" | ").slice(0, 400)); });
  fs.writeFileSync(path.join(__dirname, `intake-report-${PORT}.json`), JSON.stringify({ at: new Date().toISOString(), results }, null, 1));
  const failed = results.filter((r) => !r.ok); log(failed.length ? `FAILED ${failed.length}/${results.length}` : `ALL ${results.length} PASSED`); await b.close(); process.exit(failed.length ? 1 : 0);
})();
