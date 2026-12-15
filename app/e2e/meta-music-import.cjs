// Isolated browser acceptance. Requires built UI, ffmpeg, Playwright, and an app venv.
const { spawn, execFileSync } = require("node:child_process");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const assert = require("node:assert/strict");
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || "playwright");

(async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "clipops-meta-"));
  const file = path.join(dir, "test-tone.wav");
  const downloads = path.join(dir, "Downloads"); fs.mkdirSync(downloads);
  execFileSync("ffmpeg", ["-v", "error", "-f", "lavfi", "-i", "sine=frequency=440:duration=1", file], {windowsHide: true});
  const port = process.env.E2E_PORT || "8787";
  const base = "http://127.0.0.1:" + port;
  const server = spawn(process.env.APP_PYTHON || "python", ["-c",
    "import uvicorn; from backend.main import create_app; from backend.settings import Settings; s=Settings(); uvicorn.run(create_app(s),host=s.host,port=s.port,log_level='warning')"
  ], { cwd: path.join(__dirname, ".."), env: {...process.env, CLIPOPS_DATA_DIR: dir, CLIPOPS_PORT: port, CLIPOPS_DOWNLOADS_DIR: downloads}, stdio: "inherit", windowsHide: true });
  let browser;
  try {
    let ok = false;
    for (let i=0; i<60; i++) {
      if (server.exitCode !== null) throw new Error("Test server failed to start");
      try { if ((await fetch(base + "/api/health")).ok) { ok = true; break; } } catch {}
      await new Promise(r => setTimeout(r, 250));
    }
    assert(ok, "isolated server did not start");
    browser = await chromium.launch();
    const page = await browser.newPage();
    const pageErrors = [];
    page.on("pageerror", err => pageErrors.push(err.message));
    const token = fs.readFileSync(path.join(dir, "auth", "session-token"), "utf8").trim();
    await page.goto(base + "/auth/" + token);
    await page.goto(base + "/#/assets");
    await page.getByText("Import a Meta Sound Collection track", {exact:true}).click();
    await page.getByLabel("Downloaded music file").setInputFiles(file);
    await page.getByLabel("Track title", {exact:true}).fill("Browser test tone");
    await page.getByLabel("Artist", {exact:true}).fill("Fixture");
    await page.getByLabel("Official download link or track ID").fill("123456");
    assert(await page.getByRole("button",{name:"Import track",exact:true}).isDisabled());
    await page.getByLabel(/This is the official download/).check();
    await page.getByLabel(/This is the instrumental recording/).check();
    await page.getByRole("button",{name:"Import track",exact:true}).click();
    await page.getByText(/Track imported. Campaign clearance/).waitFor();
    const player = page.locator("audio").first();
    await player.waitFor({state:"attached"});
    const duration = await player.evaluate(async audio => {
      await audio.play();
      return audio.duration;
    });
    assert(Number.isFinite(duration) && duration > 0);
    await page.reload();
    await page.getByText("Browser test tone", {exact:true}).waitFor();
    const context = page.context();
    await context.route("https://www.facebook.com/sound/collection/", route => route.fulfill({body:"Simulated official catalog"}));
    const popupReady = context.waitForEvent("page");
    await page.getByRole("button",{name:/Open Sound Collection/}).click();
    const popup = await popupReady;
    await popup.waitForURL("https://www.facebook.com/sound/collection/");
    const added = path.join(downloads,"Watch test (Instrumental).mp4");
    execFileSync("ffmpeg", ["-v", "error", "-f", "lavfi", "-i", "sine=frequency=660:duration=1", "-vn", "-c:a", "aac", "-metadata", "title=1736228103573687", added], {windowsHide: true});
    fs.writeFileSync(added + ":Zone.Identifier", "[ZoneTransfer]\nZoneId=3\nHostUrl=https://lookaside.facebook.com/sound/download/?audio_resource_id=2542121732836270\n");
    await page.getByText("Watch test (Instrumental)", {exact:true}).waitFor({timeout:16000});
    const card = page.getByRole("article",{name:"Watch test (Instrumental)",exact:true});
    const autoPlayer=card.locator("audio");
    assert(await autoPlayer.evaluate(async a => { await a.play(); return a.duration > 0; }));
    await card.getByRole("button",{name:"Delete",exact:true}).click();
    await card.getByRole("button",{name:"Delete from library",exact:true}).click();
    await card.waitFor({state:"detached"});
    await page.reload();
    assert.equal(await page.getByText("Watch test (Instrumental)",{exact:true}).count(),0);
    assert(fs.existsSync(added));
    assert.equal(pageErrors.length, 0, pageErrors.join("; "));
    console.log("PASS opens Meta tab, imports browser-marked download automatically, plays it, and removes only its library entry");
    console.log("PASS file picker, terms confirmation, local import, browser playback, persistence on reload");
  } finally {
    if (browser) await browser.close();
    server.kill();
  }
})().catch(err => { console.error(err); process.exitCode = 1; });
