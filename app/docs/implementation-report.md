# Implementation report: Milestone 0 + minimal Review Studio

Date: 2026-12-14. Branch `app-foundation` (local only, not pushed). Evidence labels: VERIFIED = a command or test run this session; INFERRED; NOT BUILT.

## 1. What was built

| Area | State |
|---|---|
| Engine adapter `engine-adapter/1` (`render-version`, `verify-version`, `sentences`) | **Functional.** Reproduces the production P05 render byte for byte (VERIFIED). Contract: [engine-adapter-contract.md](engine-adapter-contract.md) |
| Worker | **Functional.** Separate process, persistent jobs with leases and heartbeats, one GPU job at a time, recovery of interrupted jobs, failed folders quarantined under `data/failed/` |
| Versioning | **Functional.** Insert-only tables (version, approval, check, audit) enforced in code; `UNIQUE(clip, spec hash)`; each version has its own folder and file hash |
| Review Studio | **Functional (minimal):** queue, large vertical player with real controls and actual duration, version selector, timestamped notes, revision request -> interpreted-operation preview -> confirm -> real job, compare (Compare openings / Align source moment), checks, Approve / Request another revision / Reject / Defer |
| Approval enforcement | **Functional.** Bound to exact version + file hash, never inherited; mandatory failures block; advisory flags must be acknowledged; reject/defer always allowed; test approvals labelled and not counted as owner approvals |
| Revision interpreter | **Functional, closed catalog** (headline text, trim/set/shift start and end). Deterministic parser is the default. A local-model path exists and is evaluated but **not enabled** |
| Security | Localhost bind, Host and Origin checks, `X-ClipOps` header on writes, HttpOnly SameSite=Strict session cookie, media allow-list, CSP |
| Today, Library, Campaigns pages | Read-only listings from the real database; Publish and Money are marked "not built" |

**Not implemented (by design for this milestone):** caption word overrides, spelling corrections and emphasis-keyword preservation (P7; no engine patch was made),
transcript-markup mode, recurring-feedback capture UI (tables exist, no screens), campaign management, source registration, production launch, publishing packages,
money tracking, social integrations, remote access, a local-model interpreter switch in the UI, the on-screen disclosure overlay check (always shown as "Not checked").

## 2. Engine integration (VERIFIED)

* **Invocation:** the worker runs `python -m engine_adapter render-version --request <json> --storage-root app\data` as a subprocess. The adapter calls the engine's `serhant_prod_render.render_one` for one clip into `out_dir/engine`, copies `clip.mp4`, writes `result.json`. The engine's global state never enters the web server.
* **Original clip:** P05 "Regret what you did, not what you missed", v35, sentence lines 715-725, 39.03 s, 21,283,849 bytes, sha256 `32472337a912...`. Registered in place; never copied or touched.
* **Identity render** (same spec through the adapter): sha256 identical to the production file, 39.03 s, 55.6 s wall.
* **Approval-path revision:** "Change the headline to "Regret what you didn't try" and keep everything else exactly the same." -> one operation `set_headline`; start/end/captions/watermark/framing/preset preserved. Result v2: sha256 `bc6a5d6fbc99...`, 39.03 s, new folder `data\versions\<id>\`, `kind=revision`, parent = v1, **no inherited approval**. Required checks pass; the "headline in the rendered file" check passes. Versus the original: audio MD5 identical (`5ac6ab09...`), SRT identical, frame SSIM 0.998 (caption area) / 0.997 (whole frame). The headline changed; nothing else did.
* **Short-start test (P05 only; not publication-ready):** `Start at "I'd rather regret"` -> start line 720, v3 15.67 s. Shows the owner-preference warning ("not a campaign rule"), is renderable, and approving it requires explicitly accepting the flag.
* **Conflicting/unsupported requests:** "cut the first two seconds" snaps to line 716 (32.5 s) and warns that the clip then opens on "And his residency program..."; "add music" and similar are named as not done, never substituted.
* **Engine changes:** none. The project and fork are unmodified (fork HEAD `a4e547e`). Exploratory `SR.setup()` before the adapter existed rewrote `runs/v33/serhant/serhant-run-spec.json` with byte-identical content (sha256 `98cbf684...`; only the modification time changed). The adapter now redirects that write.
* **Original unchanged:** 12 baseline files (`app/baseline-2026-12-14.json`) re-hashed after all runs: 0 changed. Project HEAD and fork HEAD as recorded.

## 3. Application

* **Launch:** see [../README.md](../README.md). `cd C:\dev\clipping-biz\app; .\.venv\Scripts\python.exe -m backend.run` -> `http://127.0.0.1:8765/`, signs in through the printed `/auth/<token>` link and opens the browser.
* **Data:** `app\data\clipops.sqlite3` (WAL), `app\data\versions\`, `app\data\auth\session-token`, `app\data\work\`, logs. All git-ignored. Media is served from `data\versions` and the existing `runs\` folders, only for registered versions.
* **Keyboard:** Space, arrows (one frame; Shift = one second), Up/Down clip, C note, R revision, Tab for everything else. The scrubber uses the same keys (a Playwright run found that a focused scrubber moved 0.01 s per arrow; fixed).
* **Accessibility:** visible focus rings; status never by colour alone (text labels and icons); `prefers-reduced-motion` respected; text contrast minimum 4.62:1 (`eval/contrast.py`, VERIFIED; the prototype's third ink colour measured 4.07:1 and was raised).
* **Limitations:** Chromium only was driven; screen-reader behaviour was not tested with a real screen reader; viewports tested 1440x900, 1280x720, 1024x768 (no mobile layout); the comparison in "Align source moment" can drift by about 0.3 s because the render tightens silences (stated in the UI); the status stream falls back to polling if SSE fails.
* **Screenshots (local, git-ignored):** `app\e2e\shots\` (queue, interpretation preview, running job, v2, checks, compare, approval, duration warning, three viewport sizes, after restart).

## 4. Verification (all run this session)

| What | Result |
|---|---|
| App tests (unit, API, worker with a fake engine, isolated temp storage) | **142 passed** |
| Real-engine test (`-m engine`: reproduce the production P05 hash) | **1 passed** (59 s) |
| Project suite | **459 passed** (same as the pre-work baseline) |
| Fork suite | **469 passed, 1 skipped** (same as baseline) |
| Playwright e2e (real Chromium, real render, isolated instance on port 8766, 2 clips imported) | **26/26 steps**: 22 in phase 1 (auth refused without cookie, wrong Host refused, playback, keyboard, persistent note, unsupported and ambiguous requests, preview -> confirm -> persistent job surviving a refresh, real render, v2 plays, checks, compare in both modes, labelled test approval, short clip needs acknowledgement, three layouts, no console errors) and 4 in phase 2 after a real API+worker restart (versions, approvals, notes, jobs persisted; v2 plays; CSRF/Origin/Range/stale-base rejections) |
| Original byte-identical after e2e | yes (`32472337a912...` before and after) |
| Interpreter gold set (48 cases, [../eval/interpreter_gold.json](../eval/interpreter_gold.json)) | Rule parser **35/48 on the first scoring run, 48/48 after it was extended against that same set** (in-sample: not a measure of generalisation). Local models, not tuned on the set: qwen3.5:9b **44/48 (92 %)**, gpt-oss:20b **41/48 (85 %)**, qwen2.5-coder:7b **35/48 (73 %)** |

**Interpreter finding (INFERRED, small set).** The models' failures are guessing on vague or ambiguous wording ("cut the beginning", `Start at "you're"`, "shorten the headline"): they acted instead of asking. The deterministic guard (unsupported topics removed before the model sees the request) and the validator held in every case; a guessed edit still appears in the preview and nothing renders without confirmation. Recommendation: keep the rule parser as the default, treat a local model as an optional second reader for free-form wording, and re-evaluate on real owner comments once they exist. It is not wired into the app.

**Security limits:** single-user localhost only; the sign-in link carries a token (anyone with it on this PC can sign in); no TLS; file permissions are Windows defaults; imported transcripts, briefs and headlines are treated as data (never executed, rendered as text); `npm audit` was clean at install time.

**The "90 % AI" philosophy is a target, not a result.** For the headline revision the owner's actions were: write the request, preview, confirm, then review and decide; the machine work was interpretation, a 63 s render and the technical checks. Active owner time was not instrumented yet, so no percentage is claimed.

## 5. Project status

* **Branch:** `app-foundation` from `platform-discovery` (`fe5b9a0`). Commits: `93c07e8` adapter, `9c45bc8` backend, `c2be927` UI/eval/e2e, plus the docs commit that contains this file (see `git log`). Local only; nothing pushed.
* **Money:** $0. No paid API, no purchase, no upload, no account connection, no campaign contact, nothing published, submitted, joined or approved on the owner's behalf. The only approvals in any database are labelled test approvals in the isolated e2e instance.
* **Dependencies:** [dependencies.md](dependencies.md). Nothing global changed.
* **Blockers:** none for the next milestone.
* **Owner decisions needed:** (1) accept or change the closed operation catalog and the rule-parser default; (2) which Review Studio gaps come first: caption word overrides (P7) or recurring-feedback capture; (3) whether the 10 imported v35 clips should be reviewed in this app now (they are loaded, unapproved, with read-only checks done); (4) campaign minimum/maximum duration rules to encode, if any exist (none are recorded today, so no clip is blocked on duration).
* **Next milestone:** M2 completion (P7 caption overrides with TDD and a narrowly scoped engine patch, feedback capture), then M3.
