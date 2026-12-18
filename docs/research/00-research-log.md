# Research Log

Chronological record of planning-phase research. Detailed findings live in the workstream files (A–F). Synthesized
conclusions live in the numbered docs `docs/01…14`.

Evidence labels used throughout: **VERIFIED** (source URL or local command output), **INFERRED**, **ASSUMPTION**,
**UNKNOWN**, **PROMOTIONAL** (vendor or course-seller claims; not evidence of typical outcomes).

Kinds of verification, which are deliberately kept separate:
- *Doc review*: read official documentation or a README.
- *Source inspection*: read actual repository code.
- *Environment verification*: ran a read-only command on this laptop.
- *Execution test*: actually ran the software. **No execution tests have been done in the planning phase.**

---

## 2026-12-11 — Session 1 (Opus 5.5)

### Environment verification (read-only commands, this laptop)

| Item | Result | Command |
|---|---|---|
| Machine | Acer Predator PHN16-73 | `Win32_ComputerSystem` |
| CPU | Intel Core Ultra 9 275HX, 24 cores / 24 threads | `Win32_Processor` |
| RAM | 32 GB (2 × 16 GB DDR5-6400) | `Win32_PhysicalMemory` |
| dGPU | NVIDIA GeForce RTX 5070 Laptop GPU, **8151 MiB**, driver 610.91, CUDA UMD 13.3, 86 W cap, WDDM | `nvidia-smi` |
| iGPU | Intel Graphics (Arc, Core Ultra) | `Win32_VideoController` |
| Disk | C: ~831 GB free | `Get-PSDrive` |
| OS | Windows 11 Home 10.0.26300 | env |
| Sleep states | **Modern Standby (S0) only**; S3 unavailable; hibernate available | `powercfg /a` |
| Sleep on AC | after 3 h idle (0x2a30 s); on DC after 1 h; hibernate after 72 h | `powercfg /q` |
| Windows Update active hours | 09:00–00:00 → **automatic restarts allowed 00:00–09:00 (overnight)** | registry `WindowsUpdate\UX\Settings` |
| Project location | Inside OneDrive (`C:\Users\chudl\OneDrive\Desktop\clipping-biz`) | `$env:OneDrive` |
| Ollama | 0.40.21; no `OLLAMA_*` env vars set (all defaults) | `ollama --version`, env |
| FFmpeg | 9.1 full build (gyan.dev) with `--enable-whisper`, `--enable-nvenc/nvdec/cuvid`, `--enable-libass`, `--enable-libvmaf`, `--enable-libfreetype/harfbuzz/fribidi`, `--enable-librubberband`, `--enable-vapoursynth`, `--enable-libvidstab` | `ffmpeg -version` |
| Python | **3.15.2 only** (`py -0p`); no ML packages installed | `py -0p`, `pip list` |
| Node / .NET / git / gh | Node 26.14, .NET 11.0.100, git 2.56.1, gh 2.106.1 (authenticated, repo scope) | `--version` |
| Global npm | playwright 1.65.2, @playwright/cli, chrome-devtools-mcp, netlify-cli, @higgsfield/cli, cline | `npm ls -g` |
| Not installed | uv, docker, n8n, yt-dlp, nvcc/CUDA toolkit | `command not found` |

### Ollama models (`ollama show`)

| Model | Arch | Params | Quant | Size | Context | Capabilities | License |
|---|---|---|---|---|---|---|---|
| qwen3-coder:30b | qwen3moe (MoE) | 30.5 B | Q4_K_M | 18 GB | 262,144 | completion, **tools** | Apache-2.0 |
| gpt-oss:20b | gpt-oss (MoE) | 20.9 B | MXFP4 | 13 GB | 131,072 | completion, **tools**, **thinking** (low/med/high) | Apache-2.0 |
| qwen3.5:9b | qwen35 (dense) | 9.0 B | Q4_K_M | 6.6 GB | 262,144 | completion, **vision** (CLIP projector 456 M), **tools**, **thinking** (on/off; default on) | Apache-2.0 |
| qwen2.5-coder:7b | qwen2 (dense) | 7.6 B | Q4_K_M | 4.7 GB | 32,768 | completion, tools, insert | Apache-2.0 |

**Immediate implications (INFERRED, to be confirmed by benchmark):**
- Only qwen3.5:9b fits fully in 8 GB VRAM at modest context. gpt-oss:20b and qwen3-coder:30b will partially offload
  to CPU/RAM. Both are MoE models with few active parameters, which makes offload tolerable, but prompt processing
  of 20–30K-token transcripts will be the bottleneck.
- Only qwen3.5:9b can see images, so it is the only local candidate for frame QA.
- Loading qwen3-coder:30b (18 GB) next to video processing in 32 GB RAM leaves little headroom. Pipeline stages
  should load models one at a time.
- Ollama's default context window must be set explicitly per request. Otherwise long transcripts may be silently
  truncated (to be confirmed in workstream F).
- Python 3.15 is very new. ML wheels (CTranslate2, PyTorch, MediaPipe) probably need an older interpreter in an
  isolated venv (to be confirmed in workstream D).
- The FFmpeg build already contains a whisper.cpp-based transcription filter, NVENC and libass. A pure-FFmpeg
  production path may need no Python ML stack at all (to be confirmed in workstream D).

### Installed skills
11 Superpowers skills v7.1.0 (commit 522986d) under `.claude/skills/`, verified accessible. The `brainstorming` and
`dispatching-parallel-agents` skills were invoked through the native Skill mechanism. Provenance:
[../environment/superpowers-setup.md](../environment/superpowers-setup.md).

### Workstreams dispatched (parallel, read-only research agents)

| ID | Workstream | Model | Output |
|---|---|---|---|
| A | Business viability & campaign economics, alternative business models, financial inputs | Opus | [A-business-economics.md](A-business-economics.md) |
| B | Content intelligence: data availability, outlier detection, performance-driver evidence, LLM-as-judge, social skill repos, learning loop | Opus | [B-content-intelligence.md](B-content-intelligence.md) |
| C | Clipping engine repos (candidate list + discovered alternatives), commercial tools | Sonnet | [C-repositories.md](C-repositories.md) |
| D | Video production components on this hardware, Remotion vs FFmpeg, production skill repos, QA | Sonnet | [D-video-production.md](D-video-production.md) |
| E | Platform APIs, content policies, disclosure law, authorization, schedulers, Windows unattended ops, security | Sonnet | [E-platforms-compliance-ops.md](E-platforms-compliance-ops.md) |
| F | Ollama capabilities and performance, Anthropic pricing and terms, skill portability, frameworks, benchmark protocol, routing | Sonnet | [F-models-and-skills.md](F-models-and-skills.md) |

Why these model assignments: A and B are judgment-heavy (weighing contested evidence on earnings and virality), so
they ran on Opus. C–F are mostly fact-gathering against primary sources, so they ran on Sonnet. Synthesis and
architecture were done by Opus in the main session.

### Stage C–F (same session)
- **Stage C (synthesis):** docs 02–10, 13 and 14 written by Opus from workstreams A–F.
- **Stage D (critical review):**
  - Adversarial review by a fresh Opus agent (six personas, `requesting-code-review` method adapted). Verdict: "ready with fixes".
  - 2 Critical findings: (1) the market test waited behind an under-scoped PoC; (2) the day-21 gates were immature and couldn't attribute causes. 10 Important findings.
  - All adopted; two partly adopted (exploration deferred and replaced by a positive control; local comparison kept as an optional zero-code arm).
  - Builder check (brainstorming `builder-check-prompt.md`, Sonnet): 8 questions, all answered in doc 05 §12; no new owner questions.
- **Stage E:** `writing-plans` produced doc 11. The self-review fixed 3 gaps.
- **Stage F (verification), fact-checks at primary sources:**
  - Claude Opus/Sonnet/Haiku 5.5 prices: CONFIRMED.
  - YouTube 2026-11-02 removal of the unverified-upload private lock: CONFIRMED.
  - Content Rewards median CPM $1.35 and realized $0.65/1k: CONFIRMED (operator data).
  - Anthropic OpenAI-compatible endpoint: CONFIRMED with limits.
  - videos.insert per-upload cost: CONFLICT between Google pages (immaterial).
  - Content Rewards terms contain no scraping ban; robots.txt allows `/c/` and `/articles`.
  - Cross-posting rules are brief-dependent (terms 7.11).
  - TikTok branded-content policy restricts financial services.
  - OpusClip commercial use requires a paid plan.
  - Instagram paid-partnership mechanics: UNVERIFIED (the page didn't render).
- **Stage F, other checks:**
  - Clipsmith plugin files are metadata only (no hooks or MCP).
  - All 23 deliverables exist; 135 relative links resolve.
  - Stale-statement grep: 4 fixed.
  - 14 repos exist (fresh `gh api`); the pinned commit exists.
  - `remotion-dev/skills` has no detectable license.
  - git status shows planning files only; nothing installed.
- **Not done (by design):** no execution test of any repository, model or workflow. Read-only clones for source inspection live only in the session scratchpad.

## 2026-12-11 — Revision 2 (owner decisions; Opus 5.5)
- **D6 executed:** copied the project to `C:\dev\clipping-biz` (robocopy; 88/88 files identical by SHA-256).
  Staged-file secret scan clean (no keys, tokens or personal email; no files > 200 KB). First commit `2a8bd42`;
  no remote. The OneDrive original is untouched pending the owner's confirmation.
- **Docs revised:** 00, 01, 04, 05, 06, 08, 09 (rewritten), 10, 11 (rewritten, `writing-plans`), 12, 13, 14
  (ADR-018–020 added), CLAUDE.md.
- **Main changes:** two objectives with separate verdicts; a required local-model benchmark in the PoC; a
  generic `clipcore/` package; a uniform selection runner; Tier-S automation; consolidated budget; D11 time targets.
- **No new external research.** Brainstorming wasn't re-invoked: the only new architectural choice (uniform runner
  vs Clipsmith judge) is recorded with its alternatives in ADR-018.

## 2026-12-11 — Sonnet implementation session: Task 1 spike
- Executed with `executing-plans` (Task 1 only, per the owner's checkpoint). Ledger: `.superpowers/sdd/11-mvp-implementation-plan/progress.md` (git-ignored).
- Result: PASS. Details, versions, performance, machine changes and limitations in [../09-results.md](../09-results.md).
- Owner checklist for Phase 0 written: [../owner-phase0-checklist.md](../owner-phase0-checklist.md).
- Kinds of verification this time: **execution tests** (pytest, GPU transcription, end-to-end render), environment checks (nvidia-smi, ffprobe, ebur128), visual inspection of rendered frames.

## 2026-12-12 — Sonnet session: campaign survey and pilot preparation
- **Public-page survey (VERIFIED, read-only, no login):** about 40 page fetches by delegated fetch agents on
  contentrewards.com (campaign `.md` pages stamped "Updated: 2026-12-12", the site's articles on podcast, business and
  SaaS campaigns, disclosure, new accounts, payouts, legality). 24 campaigns reviewed individually. Page text treated as
  data. Result and tables: [../15-campaign-survey-2026-12-12.md](../15-campaign-survey-2026-12-12.md).
- **Handle checks (VERIFIED for YouTube only):** HTTP 404 on `youtube.com/@handle` = no channel; TikTok and
  Instagram pages are blank shells without login (UNVERIFIABLE). No USPTO search was run.
- **Hardware specification:** driver-reported GPU target 87 °C (`nvidia-smi -q -d TEMPERATURE`); no published RTX 5070
  Laptop maximum found; CPU junction limit 100–105 °C from third-party pages (UNVERIFIED).
- **Execution tests:** repeatability and order-sensitivity runs of gpt-oss:20b on the 131-minute fixture pool (see
  [../16-pilot-readiness.md](../16-pilot-readiness.md)).
- **Process note:** a first launch of the order script ran twice concurrently on the GPU; both were stopped by process
  id and the check was rerun cleanly (earlier timings discarded).

## 2026-12-12 (later) — Sonnet session: gates, marketplaces, niches, order investigation
- **Marketplace and niche research (VERIFIED public pages only; no accounts):** Vyro, Ssemble, Clipster, Kick Bounties,
  Clipping.net/FindClout, Digiday trade-press article, Content Rewards category data and live campaign pages. Findings and
  labelling in [../18-gates-marketplaces-niches.md](../18-gates-marketplaces-niches.md). No independent payout-reliability
  evidence found for any marketplace.
- **Execution test:** 17-run method comparison (A single order, B 5-order vote, C independent, D independent + review,
  Cb independent baseline) on the 30-candidate fixture; results in [../16-pilot-readiness.md](../16-pilot-readiness.md) §3b.
- **Process notes:** first launch stalled for one call (1,800 s timeout, cause unknown) and cost ≈ 4 hours of wall time; bounded
  per-call timeouts and a per-call cache were added and the run resumed. A review step truncated at a 4,000-token output
  limit (set for one-candidate calls); it now uses its own client (test added). No paid API calls; spend remains $0.

## 2026-12-12 (evening) — Sonnet session: campaign asset acquisition
- Downloaded (owner-authorized, free): 3 Serhant watermark WebPs, the Higgsfield×20VC source file (WeTransfer, 1.17 GB), 4 official
  editing examples (Google Drive public share), Drive watermark copies for identity check; all under git-ignored `campaigns/`.
- Public Content Rewards pages/articles fetched for status, budgets and the Whop question (connection resets retried).
- Not received: Higgsfield brief text and 23 suggested moments. Serhant source episode not identified. Details: [../19-campaign-acquisition-2026-12-12.md](../19-campaign-acquisition-2026-12-12.md).
- Spend $0; no paid calls; no accounts created, nothing joined or submitted. One WeTransfer direct-link token was printed to the
  terminal during the download (short-lived, now deleted from disk).

## 2026-12-12 (night) — Sonnet session: five exploratory Higgsfield clips
- Selection (arm D, gpt-oss:20b, 5-order vote, 23 campaign moments withheld) 1,136 s; thin FFmpeg campaign layer built and tested;
  Clipsmith render needed two local fork patches (wide-shot faces dropped; camera aimed at an absent face after source cuts) and two
  config choices (`two_speaker: off`, `sample_every: 0.1`); first renders opened two clips on an empty desk (found by visual check).
- Five clips (35.8-51.7 s) verified deterministically and by frame inspection; independent ASR cross-check 94.7-97.1%. Comparison with
  the 23 campaign moments after selections were final: 4 overlapped (#1, #5, #6, #15), 2 clips on moments the brief did not list.
- Details: [../20-exploratory-higgsfield-clips-2026-12-12.md](../20-exploratory-higgsfield-clips-2026-12-12.md). Spend $0; no paid calls; nothing posted or submitted.
  The pinned 0.2 MB face-detector model was re-downloaded once into a default cache during debugging (already-approved, hash-verified file).

## 2026-12-13 — Opus session: failed acceptance investigation and revised plan (planning only)
- Owner rejected the five exploratory clips. Duration root cause VERIFIED with ffprobe and an MP4 box reader: source chapter
  track (25 YouTube chapters) copied by FFmpeg into multi-piece Clipsmith renders (`render.py:545-554`) and through
  `clipcore/campaign.py`; `mvhd` = 3684/2557/1673/3273 s matches Windows Media Player exactly. Lossless remux with
  `-map_chapters -1 -map_metadata -1` fixes it (scratch copy only). Clipsmith `qa.json` had flagged 4/5 clips; never read.
- Read-only research (3 sub-agents, gh api + official pages; key facts spot-checked): adapt ideas from
  salomonMuriel/media-production-skills, mutonby/openshorts, shubhxtech/AutoShorts (MIT); keep FFmpeg+ASS; Remotion/HyperFrames
  only as a later gated spike; WhisperX alignment later after a measured test. Music: YouTube Audio Library (YouTube only),
  Pixabay non-shield tracks.
- Details: [../21-production-acceptance-failure-2026-12-13.md](../21-production-acceptance-failure-2026-12-13.md). No production code
  changed, nothing installed or regenerated; spend $0.

## 2026-12-13 (later) — Opus session: engine v2 implemented and proven on two runs
- Export fixed at the source of the chapter track (fork `clip_command`) and in the watermark export; final-file gate reads the MP4's own
  headers, streams, ends and decodes to EOF; Windows Media Player engine duration read. Regression test rejects the 4 bad baseline files.
- Rules measured from the 4 reference edits (aligned word by word): open on the guest's statement at 0.0 s, key claim early, no speed
  change, long silences shortened, every word kept. Editorial engine + verified model pass; fork caption and framing patches.
- Same five re-rendered (A) and a holdout (3318 s-end, declared before tuning; same episode) run end to end (B, frozen v2.0). Holdout
  showed truncated headlines and ASR name errors; v2.1/v2.1.1 fixes re-run as C (labelled not clean). Details: [../22-engine-v2-before-after-2026-12-13.md](../22-engine-v2-before-after-2026-12-13.md).
- $0; nothing installed (system fonts only), no paid API, nothing posted or submitted; baseline originals untouched.

## 2026-12-13 — Controlled creative-intelligence benchmark (branch `bench-creative-v1`)

- Report: [../23-creative-intelligence-benchmark-2026-12-13.md](../23-creative-intelligence-benchmark-2026-12-13.md). Environment check + execution tests only; no web claims treated as VERIFIED beyond what the doc labels.
- Arms A/B/B2/C rendered with one config; 20 blind clips + 4 polish clips in `runs/bench-creative-v1/REVIEW/`. Human ratings empty.
- Web: OpusClip pricing/terms from third-party guides only (UNVERIFIED); Pixabay licence FAQ read; YouTube Audio Library terms for non-YouTube use not found.
- Tests: project 359 passed; fork 452 passed, 1 skipped. Cost $0; nothing uploaded, published or pushed.

## 2026-12-13 (night) — Engine v3: human feedback, editorial precision (branch `engine-v3`)
- Owner ratings analysed (22 entries): arms within 0.1 point, identical files rated oppositely, ending defects in every arm -> planner, not model; model verdict inconclusive (gpt-oss:20b stays).
- New: boundary planner + bounded judge, feedback ledger/preferences, preset higgsfield-v3, fork patches 6-7 (opening hold, held-face hold, timestamp-clean loudnorm). Audio pts jitter: harmless artefact, cause inferred, not reproduced.
- Regression (6 flagged clips, development examples): 02/19 fixed to one 35.3 s cut; 10/14/17/20 rejected by the judge. Fresh run (same episode, development validation): 30 evaluated, 17 rejected, 5 rendered, all pass technical, 0 clean editorial.
- Details: [../24-engine-v3-human-feedback-2026-12-13.md](../24-engine-v3-human-feedback-2026-12-13.md). Tests: project 387 passed; fork 457 passed, 1 skipped. Cost $0; nothing uploaded, published, submitted or pushed.

## 2026-12-13 (late) — Engine V3.1: editorial precision (branch `engine-v3-1`)
- Report: [../25-engine-v31-editorial-precision-2026-12-13.md](../25-engine-v31-editorial-precision-2026-12-13.md). Root cause of V3 padding diagnosed from records; story-first planner + reviewer built; regression 0/8 accepted (controls also rejected); duplicate check 0/5 distinct.
- No independent authorized episode available; not run. Music deferred (no rights-verified asset). Headline-over-face unresolved.
- Tests: project 409 passed; fork 457 passed, 1 skipped. Cost $0; nothing uploaded, published, submitted or pushed.

## 2026-12-13 (night) — Engine V3.2: Serhant (blocked), regression corrections, audio experiments (branch `engine-v3-2`)
- Report: [../26-engine-v32-serhant-and-audio-2026-12-13.md](../26-engine-v32-serhant-and-audio-2026-12-13.md). Re-read the public Serhant campaign page (no brief text, no source, no duration or audio rule; 120 creators, $1,661 left) - evidence kept in the doc, not treated as instructions.
- Verified by re-transcribing exports: V3.1 Burned recut ended before its planned last sentence (fork dropped keep_times; planner end was mid-sentence). Fixed (fork patches 8-9, story_plan snap rule).
- Audio: three CC0 tracks (licence text read on archive.org / freemusicarchive.org pages), synthesised effects, 6 audio-enhanced files + 3 controls; technical measurements only.
- Tests: project 435 passed; fork 463 passed, 1 skipped. Cost $0; nothing uploaded, published, submitted, joined or pushed.

## 2026-12-14 - Serhant independent test (branch `engine-v3-2`)
- Report: [../27-serhant-independent-test-2026-12-14.md](../27-serhant-independent-test-2026-12-14.md). Source: owner-supplied MP4 (sha256 recorded, full decode clean, identity matched by transcript). The campaign brief Google Doc is login-gated: fetched unauthenticated, only the sign-in page came back; not read, authentication not bypassed (VERIFIED by fetch result).
- Frozen engine run: 40 candidates evaluated, 1 usable clip; pool extension (30 -> 60, 10 new non-overlapping) and planner retries labelled in the doc. Frozen hashes re-checked before and after: unchanged.
- Findings (not tuned): reviewer veto rate 26/27; 4 persistent planner OutputTruncated failures; watermark presence check was Higgsfield-specific (new tested module used at run time).
- Tests: project 444 passed. Cost $0; nothing uploaded, published, submitted, joined or pushed.


## 2026-12-14 (later) - Serhant diagnostic: reviewer calibration, model comparison, audio (branch `diag-serhant-v1`)
- Report: [../28-serhant-diagnostic-2026-12-14.md](../28-serhant-diagnostic-2026-12-14.md). Diagnostic phase only: no engine revision, frozen config and results unchanged (freeze-check and sha256 before/after), thresholds not relaxed.
- Owner's official brief recorded (campaign manifest, git-ignored): explicit requirements vs assumptions; no duration/headline/music/SFX rules; the engine's 15-90 s and 8 s bounds are not campaign rules.
- 20 diagnostic exports (14 distinct V3 near-miss cuts, 5 extra story-first, 1 hidden accepted control); 16/20 clean export check; D03 really ends mid-sentence (transcript sentence-end timestamps precede end of speech by ~3.5 s).
- Reviewer audit: 25 vetoes; about half rest on soft/unsupported grounds; 0 campaign-rule objections; identical cuts judged oppositely; 13/25 had a real boundary defect. Discovery audit: 24.8% of the body never evaluated; no overlap suppression in the 60-pool.
- Model comparison (exploratory): GPT-OSS 20B vs Sonnet (skills / simple brief), 13 clips from 10 moments; planner truncation did not reproduce under frozen settings (non-determinism); recommendation only: record truncation as infrastructure failure, max_output 8192.
- Audio: the nine experimental files re-verified (not cleared for campaign submission; Content ID unknown). Review page `runs/v34/REVIEW/index.html` (42 MP4s load). Cost $0; nothing uploaded, published, submitted, joined or pushed.

## 2026-12-14 (latest) - Serhant production corrections (branch `prod-serhant-v1`)
- Report: [../29-serhant-production-corrections-2026-12-14.md](../29-serhant-production-corrections-2026-12-14.md). Root causes verified on rendered frames: full-bleed 4K crop puts the head under the fixed headline; `face.avoid_overlays` (static background objects) forced the crop top below the hair line.
- Fix: fork patch 10 `layout.top_reserve` (reserved top band, speaker cropped below it) + new preset `campaign-serhant-v4.yaml`; frozen v3 preset untouched. Measured: headline-face overlap 9/9 before vs 0/10 after; head fully in frame.
- Reviewer policy `clipcore/review_policy.py` (mandatory defects vs advisory flags): 14 of 19 earlier reviewer rejections no longer vetoed alone; all 10 production cuts `publish_candidate_with_flags`.
- 8 main clips 33.0-45.6 s (all meet the 30 s owner preference) + 2 shorter alternatives; known flag: P07/S2 captions at the chin 3.2-3.7 s. Nine experimental audio files preserved in Section D.
- Freeze-check: only the fork commit differs (intentional). Tests: project 459 passed, fork 469 passed + 1 skipped. Review page real-browser check: 29 videos, 0 errors. Cost $0; nothing uploaded, published, submitted, joined or pushed. Nobody has watched/listened yet.

## 2026-12-14 (platform) - Content operations platform discovery (branch `platform-discovery`)
- Deliverables in `platform-plan/` (README, 01-06, index.html, 3 prototypes). Planning only: no app code, no engine/fork change, no installs, $0.
- Engine seam VERIFIED (source): `scripts/serhant_prod_render.py:render_one` (decision dict -> Clipsmith `render --moments` with keep_times -> finish -> visual check), ~47 s/clip; discovery 1.5-4 h. Gaps: caption text correction; `keywords` emphasis dropped by the fork loader (bug).
- Research (web, cited in 03): no clipping marketplace offers a campaign/submission API; Content Rewards requires link submission within 30 min of posting, 10% creator fee, one account per creator; TikTok public posting needs an audit that rejects internal tools; YouTube Personal-mode OAuth + no forced-private uploads since 2026-11-02; Instagram/Facebook Standard Access suffices for own accounts. Claude: app use requires an API key; subscription OAuth reuse not permitted.
- Prototypes verified in Chromium via Playwright (9 screens, 0 page errors, all players readyState 4, compare D10 vs P05). v35 review files sha256-verified unchanged (19/19). Runtime noted in the final report.

## 2026-12-14 (app) - Milestone 0 + minimal Review Studio (branch `app-foundation`)
- Report: [../../app/docs/implementation-report.md](../../app/docs/implementation-report.md). Owner approved P1-P12; development freeze lifted for app work only; production baseline and frozen benchmarks protected (`app/baseline-2026-12-14.json`, 12 files re-hashed: 0 changed).
- VERIFIED (execution): adapter `render-version` reproduces production P05 (sha256 `32472337a912...`); headline revision v2 (`bc6a5d6fbc99...`) differs only in the headline (audio MD5 identical, SRT identical, SSIM 0.997-0.998); short start-at-line variant 15.67 s shows the owner-preference warning only. Tests: app 142 passed + 1 engine; project 459; fork 469 + 1 skipped; Playwright e2e 26/26 on an isolated instance incl. real restart.
- Interpreter gold set (48 cases): rules 35/48 first run, 48/48 after extension (in-sample); local models qwen3.5:9b 92%, gpt-oss:20b 85%, qwen2.5-coder:7b 73% (they guess on vague wording; guard + validator held). Local model path not enabled.
- Found by browser test and fixed: focused scrubber moved 0.01 s per arrow key. Side effect disclosed: early exploratory `SR.setup()` rewrote `runs/v33/serhant/serhant-run-spec.json` with identical content (mtime only).
- Cost $0; nothing uploaded, published, submitted, joined, approved for the owner or pushed. Not built: caption overrides (P7), feedback UI, campaigns, publishing, money.

## 2026-12-14 (app) - Operational MVP (branch `app-operational-mvp`)
- Report [../../app/docs/operational-mvp-report.md](../../app/docs/operational-mvp-report.md); evidence in `app/docs/operational-mvp-checklist.md`. Local commits only; nothing pushed, uploaded, published, submitted or joined; cost $0.
- VERIFIED (execution): suites app 401, project 459, fork 469+1 skipped (fork HEAD a4e547e = baseline); interpreter gold 48/48 rules-only. Browser workflows A/B/D/E pass on isolated data with real renders ('trim .25 seconds at the end' 39.03 -> 38.77 s).
- VERIFIED (real engine, UI-started, integration test on authorised Serhant footage): prepare reused the cached transcript; select 786 s; plan 2796 s over 20 candidates; **0 clips accepted** (strict planner; original frozen run accepted 1/30). The v35 clips came from the near-miss path (docs 28/29), not wired into the app. Continuation of the one accepted moment through register/render/verify/headlines/Library/package passed.
- Found by real runs and fixed test-first: worker could not import clipcore; production clips had no export platform; version-less clip crashed Today; source_range at episode start; start-up migration race (API + worker) left the owner DB half-migrated at 0003 (file lock + idempotent 0004; DB backed up; owner approvals intact).
- UNKNOWN: rendering for a campaign other than Serhant; owner active time (90/10 is a target); local-model interpreter gold not re-run.

## 2026-12-14 (app) - Story Edit Stages B-D (branch `app-story-edit`)
- Checkpoint report [../../app/docs/story-edit/stage-d-checkpoint-report.md](../../app/docs/story-edit/stage-d-checkpoint-report.md); checklist `app/docs/story-edit/checklist.md`. Local commits only; nothing pushed, uploaded, published, submitted or joined; $0.
- VERIFIED (execution): suites app 502, project 459, fork 495+1 skipped. Browser phases B, C, D pass on isolated data (owner approvals 7 -> 7; baseline and clip hashes unchanged).
- VERIFIED (real render + frames + audio): P03 stat chip, P05 emphasis and gradual push-ins, ducked music bed (loudness within 0.1 LU of dialogue only, true peak -1.4 dBTP, sync within 5 ms, picture stream bit-identical to pictures-only). Picture inside the edit windows changed (SSIM 0.83-0.96); outside, identical to a clean re-render of the same spec.
- Found by real renders, not unit tests: the real render path dropped the story and the job "succeeded" with the original bytes; chip covered forehead then mouth; location-card text under captions; planner allowed overlapping graphics. All fixed test-first; guards added (renderer-received check, byte-identical refusal).
- UNKNOWN: why a clean re-render of P03 differs from the original by about 20 ms of audio; whether any edit helps a clip (not measured, not claimed); how the audio sounds (never listened to).


## 2026-12-15 (app) - Owner delivery on 8765 (branch `app-story-edit`)
- VERIFIED (inspection): the owner instance ran old code on a DB at alembic 0004 (no assessment/asset/story tables), which explains the empty library, missing scores and unchanged clips. Stage D proof had been on port 8769 only.
- VERIFIED (execution): consistent backup + integrity; rehearsal on a copy; migration 0004 to 0007 additive (7 approvals and 11 version hashes identical); real renders of P03/P05 B and C on the owner data; media routes, hashes, SSIM windows, loudness and mix levels; Playwright O1-O7 8/8 on 8765 incl. a restart. Suites: app 516, fork 508+1 skipped.
- VERIFIED (source inspection): no property/B-roll footage in the Serhant episode (scene detection over 3074 s plus frames); cutaways are host shots from other moments, labelled as not a reaction and not the property.
- Found by rehearsal: the posting gate (`baked_assets`) read only `music_used`; footage cutaways and SFX bypassed it. Fixed test-first.
- UNKNOWN: how the audio sounds (never listened to); cause of the ~20 ms P03 re-render drift; whether any edit helps a clip (not measured, not claimed). Gap: motivated-visuals and mix points are unassessed for Story versions (no render-time evidence record).


## 2026-12-15 (app) - Story Edit completion (branch `app-story-edit`)
- VERIFIED (execution + media + browser): revision-2 P03/P05 versions on :8765 (hash triple, Range 206, decode, frame check, per-version scores, 0 approvals); browser 7/7 then 8/8 after a real restart; owner snapshot compare: 7 approvals and 15 original hashes identical, 6 new versions.
- VERIFIED (execution): fresh UI-started discovery run on Serhant (isolated copy): 30/30 evaluated, 0 accepted, 6 flagged near-misses rendered (4 new moments, 2 re-found); same-episode regression, not independent proof.
- VERIFIED (execution): contextual B-roll run by the app itself on :8765 (4 proposed per clip, none used; source not authorised on that record so not searched) and on an isolated copy with simulated authorisation (episode searched: P03 6 shots/0 person-free, P05 21/1; all rejected with reasons). Footage branch proven only with synthetic fixtures.
- VERIFIED (disk + DB): no third authorised episode exists (`app/docs/story-edit/new-episode-inventory.md`).
- UNKNOWN: how the mix sounds (never listened); whether any edit helps a clip. Suites: see `app/docs/story-edit/final-report.md`.

## 2026-12-15 (revision 3: intake, disclosure, editorial defaults, audio)
- VERIFIED (real pages): reachclipping.com/TJR and the Content Rewards TJR campaign page are public; rules imported (no logos, no AI content, #TJR, 5,000 min views); reference materials gated until join; YouTube channel listing/RSS unavailable unauthenticated; oEmbed works. Other clippers' clips on the campaign page are never source.
- VERIFIED (source reading): Content Rewards FTC guide (contentrewards.com/ftc-compliance) read 2026-12-15 and encoded: overlay, caption-top, native control, spoken (conditional), thumbnail (YouTube, conditional). Accepted/refused wordings recorded in `app/backend/disclosure.py`.
- VERIFIED (execution + frames): measured defect on real P03 clean export: disclosure box overlapped headline box (286 vs 268 px); fixed by derived preset; corrected P03 `ver_6a8ffa8d26` frames viewed; face-box measurements INFERRED.
- VERIFIED (execution): live owner migration 0008→0010 after backup (sha256 86b982f9…d1d739), rehearsal on copy, snapshot compare (7 approvals, 21 version hashes identical).
- VERIFIED (files/decode/browser): 5 beds + 4 SFX synthesised with numpy, play in the app. UNKNOWN: how they sound (never heard).
- UNKNOWN: platform native paid-partnership menus today; commercial use of Momentrix / Voice Tap sounds (references only).
- Suites on final code: app 693 passed, fork 523 passed/1 skipped, project 459 passed.

## 2026-12-15 (app) - Content operations milestone (branch `app-content-ops`)
- VERIFIED (real page, once): contentrewards.com/robots.txt (200; `Allow: /`, `Disallow: /api/`) and the Serhant campaign page (200). Page states: status Accepting clips; budget $924.96 of $5,000 left; TikTok/YouTube "Up to $1.25", Instagram $1.25 per 1K; min payout $2.50, max payout $400 per platform; Tier 1 (CA, US, AU, UK) paid, other countries and no-country-data not paid; 4 reference files visible only after joining. NOT on the page: minimum views, submission window, clip length.
- VERIFIED (execution): the old extractor read "Up to $1.25" as max payout; fixed, with a live-capture fixture test. Parser on the stored TJR page reads organiser/heading/status/budget but not per-platform rates (INFERRED: different layout).
- UNKNOWN: the official Content Rewards document for the 30-minute submission window (owner-stated; `app/docs/content-ops/content-rewards-policy.md`).
- VERIFIED (execution + browser): app 804 passed, project 459, fork untouched; Playwright on isolated DBs 23+6 (ready to post) and 13+4 (intake, local fixture page, 6 requests all to allowed campaign URLs); migration 0011 rehearsed on a copy of the real 0010 backup (7 approvals, 22 hashes identical).
- OBSERVED: live `app/data` was already at migration 0011 after this work; cause not found (INFERRED: a process started from this working tree runs `upgrade()` at startup).


## 2026-12-15 (app) - Optional watermarks, Samsung production, Promising Campaigns, live deployment (branch `app-content-ops`)
- VERIFIED (live retrieval, 2026-12-15): contentrewards.com robots.txt allows `/` except `/api/` and account paths; Creator Terms (updated 2026-11-17) have no prohibition on reading public pages; `https://contentrewards.com/c/discover` is a server-rendered page (cards + JSON-LD). Live run on :8765: 59 links, 56 listed, 8 confirmed open on their own pages, 3 cards unreadable, 0 failures.
- VERIFIED (terms): Vyro Terms/Creator Terms forbid scraping and automated collection (manual link only). Clipster's Discover page ships no campaigns; its list loads from `/api`, which robots.txt disallows (manual only). Whop: no public directory, official API needs a key; its clipping marketplace is Content Rewards. Clipping Culture: managed agency, campaigns appear on Content Rewards. Mainstage, Stride: could not be identified (web search); nothing retrieved.
- VERIFIED (media): Samsung `weareforeal.mp4` is a 33 s CGI film with no speech and no people/hands; automatic discovery failed ("no stretch of speech 20-90 s", whisper heard one word); manual-range draft `ver_f2a88a5f5e` has no added watermark (PSNR >= 45.3 dB after the hook), hook inside 2.6 s, -13.9 LUFS.
- VERIFIED (execution + browser): app 887 passed, project 459, fork untouched; Playwright: Ready-to-post 23+6 and intake 13+4 unchanged, watermark UI 8/8, Samsung 14/14 (isolated and :8765), Promising Campaigns 15/15 (isolated and :8765 with real links) + 2/2 after restart, smoke 9/9.
- VERIFIED (deployment): backup sha256 b8d17192...c2c600, integrity ok, rehearsal on a copy 0011->0012 with no row-count change; 30 pre-existing version files and 7 approvals identical after deploy. A stale duplicate worker (pid 53480, 12:05) was found polling the live DB and stopped with the app.
- OBSERVED: the 15-step proof imported a real campaign (`cmp_c984f91ab`) into the live Campaigns; no delete control exists.
- UNKNOWN: how the Samsung draft compares with what the campaign accepts (watermark rule, disclosure wording, brief text unread by the app).


## 2026-12-15/16: hybrid pilot (Claude editorial session) 

- VERIFIED (source inspection + execution): `sentences` and `verify_version` crashed for non-Serhant productions (`KeyError: 'files'`); fixed with tests; Serhant P05 hash identical (`pytest -m engine`).
- VERIFIED (execution): Doctorow `run_baaa46f67e` resumed from import only; productions manifest unchanged; Claude pass on the same source (`run_4e81deca63`): first playable draft 4 min 29 s vs about 81 min local with no clip. Model identity is DECLARED by the session, not measured.
- VERIFIED (source inspection `C:\dev\clipsmith\scripts\clipper\captions.py:103` + render check): headline box = 2 lines of 22 characters; longer text is cut with an ellipsis.
- VERIFIED (official docs, checked 2026-12-15): Consumer Terms s3(7) bars automated access "except ... via an Anthropic API Key or where we otherwise explicitly permit it"; Claude Code docs describe a one-year subscription token for scripts; Agent SDK note forbids third-party claude.ai login. Decision: attended session only; headless deferred (D-1). URLs in the plan file.
- VERIFIED (live :8765 browser, real network): Promising Campaigns refresh read 58 listings, 16 confirmed open; none matching business/tech/AI except Samsung (technology).

---

## 2026-12-17: Creative editing engine, Phase 1 + PoC (Opus 5.5)

- *Source inspection* (gh api / shallow clones, nothing executed): heygen-com/hyperframes, cob-g/Claude-Hyperframes, Barty-Bart/motion-graphics, remotion-dev/claude-code-plugin + skills + LICENSE, askitar/claude-skills, salomonMuriel/media-production-skills. Findings in docs/creative-engine/REPORT.md §3.
- *Execution tests*: reference scanner on 4 Higgsfield example edits; P03 versions B and C built from the 4K Serhant source; QA on the files; review page opened in Chrome (all 3 videos decode at 1080x1920).
- *Environment*: Playwright 1.65.2 global + chromium-1255, Chrome installed; FFmpeg has scdet/zoompan/xfade/sidechaincompress; clipsmith venv has OpenCV + faster-whisper (CUDA DLL path needed).
- Blocked: Unsplash connector (account email unconfirmed); Wikimedia Commons returned HTTP 429 once (respected; paced fetcher).
- Pricing used for estimates: claude-api skill model table (cached 2026-11-03), not fetched live.

## 2026-12-18: Creative engine iteration 2 (Opus 5.5)

- *Source inspection*: nateherkai/herk-edit-kit (HEAD 10511e5, read-only) and cob-g copy; findings in docs/creative-engine/herk-kit-assessment.md.
- *Doc review* (official pages fetched 2026-12-17): Claude Code authentication/headless/legal-and-compliance, Consumer Terms, AUP, Agent SDK, Pro/Max support article; summary in docs/creative-engine/runtime-and-cost.md.
- *Execution tests*: 4 automated jobs (D, G1-G3), 19 Claude subagent calls (~1.5M tokens incl. subagent overhead), 18 renders, QA on every file, review pages verified in Chrome (20 videos decode at 1080x1920). App suite 934 passed; creative suite 23 passed.
- Blocked/limited: Openverse anonymous quota (HTTP 429 often), no licensed images of exact people/companies; Unsplash connector still blocked (email unconfirmed).
