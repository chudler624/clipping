# 01 · Existing repository and engine assessment

Status: discovery, 2026-12-14. Verification kinds are labelled: **SOURCE** (code read), **RUN-RECORD** (existing run outputs read),
**ENV** (command on this machine), **DOC** (project doc). Nothing in the engine was run or modified for this assessment.

## 1. References checked against the repository

| Reference in the brief | Found | Kind |
|---|---|---|
| Project at `C:\dev\clipping-biz` | Yes. The OneDrive folder is the stale planning-only copy (branch `main`, no commits) | ENV |
| Branch `prod-serhant-v1`, commit `fcf29ae` | Yes, HEAD = `fcf29ae docs/29: record final fork commit`, clean tree | ENV |
| Fork commits `6370d26`, `a4e547e` | Yes, `C:\dev\clipsmith` branch `serhant-production-layout`: patch 10 `layout.top_reserve` + follow-up | ENV |
| `docs/29-serhant-production-corrections-2026-12-14.md` | Yes | DOC |
| `runs/v35/REVIEW/index.html` | Yes (git-ignored, 520 MB with 29 MP4 copies) | ENV |
| `campaign-serhant-v4.yaml` | Yes, at `config/clipsmith/campaign-serhant-v4.yaml` | ENV |

Project status that matters for this plan (from `CLAUDE.md`, DOC):

- **Development is frozen** (owner, 2026-12-12) except for specific blockers.
- Nothing has been approved, published or submitted.
- **Realized revenue is $0.**
- The v35 clips await the owner's review.

**An application build is a new initiative. It needs the owner to lift or scope that freeze (decision P1).**

## 2. What the engine is

The engine has two Python environments and runs as a chain of hand-run scripts. There is no service and no database.

| Layer | Where | Notes |
|---|---|---|
| Clipsmith fork (render engine) | `C:\dev\clipsmith`, 16 local commits on upstream `9712f306`, own venv (CUDA, faster-whisper, OpenCV) | Transcribe, speakers, signals, candidates, `render --moments`. Fork tests: 469 pass + 1 skip (DOC docs/29) |
| `clipcore/` | stdlib-only library, project venv | Editorial, story planner, reviewer policy, campaign/watermark layer, file gate, export verify, audio mix, LLM clients with budget, feedback ledger |
| `scripts/` | 58 runners | Per-experiment orchestration. Paths, batch lists and ASR aliases are **hard-coded module constants** |
| `ops/` | stdlib-only | Tracker CSVs, gate maths, weekly report |
| `skills/` | Prompt packs, versioned | `clip-selection` 0.2.0, `clip-editorial` 0.1.0, `clip-boundaries` 0.1.0, `clip-story` 0.2.0 |
| `config/` | YAML/JSON | Render presets, campaign specs, editorial rules, feedback prefs, audio rights, freeze hashes |

Tests: project 459 passed per docs/29 (~41 files under `tests/`), fork 469 passed + 1 skipped.

## 3. The real production path (v35 Serhant)

SOURCE + RUN-RECORD. Stage times are from logs.

| Stage | Script | Writes | Time |
|---|---|---|---|
| Prepare (whisper, speakers, signals) + candidates | `serhant_run.py prepare` | `runs/v33/.../prepared/` | ≈ 4.3 min |
| Select (gpt-oss:20b, 5-order voting) | `serhant_run.py select` | selections JSON | ≈ 12 min |
| Plan + review (gpt-oss planner, qwen3.5:9b reviewer) | `serhant_run.py plan/retry/extend` | `plan.json`, `plan_merged.json` | **≈ 70 min + 149 min extension** |
| Production manifest (hard-coded BATCH list) | `serhant_prod_manifest.py` | `runs/v35/prod/manifest.json` | seconds |
| Per-clip render + finish + visual check | `serhant_prod_render.py batch [IDS] [--force]` → `render_one()` | `render/<ID>/{cards.json, final/*.mp4, visual.json, DONE, ep/…}` | **≈ 47 s per clip** (Clipsmith ≈ 28 s) |
| Batch verify / frames / reviewer recalibration | `serhant_diag_render.py verify`, `frame_check.py`, `serhant_prod_review_run.py` | `verify.json`, `frames.json`, `recalibration_prod.json` | minutes (re-runs Whisper) |
| Review page | `prod_review_page.py` (+ Playwright `prod_page_check.js`) | `REVIEW/index.html`, copies of every MP4 | minutes |

**Two consequences for the application:**

1. **Fresh discovery is long.** One episode takes 1.5 to 4 hours of GPU-bound work. The UI must treat it as an overnight-class job with stage progress, not a spinner.
2. **A single-clip re-render is under a minute.** The revise → review loop the owner wants is viable on this hardware. Its weak point is that batch-level verification must be cut down to a per-clip verifier.

## 4. The integration seam

The smallest reliable boundary is the **per-clip render**, not the episode runner:

- **Entry point:** `scripts/serhant_prod_render.py:render_one(cid, dec, …)`.
- **Input:** a *decision* dict containing:
  - `plan{start,end,first_line,last_line,payoff_*}`
  - `headline`
  - `emphasis[]`
  - optional `headline_layout`
- **Output:** a self-contained clip folder with a `DONE` marker.
- **What it calls:** Clipsmith `render --moments` with `keep_times: true` (fork patch 9), then `engine_run.finish` (watermark encode, file gate, loudness, duration via Windows Media Player), then `visual_check`.

The folder already contains everything a version record needs:

- `ep/moments_final.json`, which is effectively today's edit spec
- `clipper.effective.yaml`, the render preset as actually used
- `ep/transcript.json`
- `ep/progress.json` (`{stage, percent}`)
- `ep/qa.json`
- `visual.json`
- `cards.json`
- the final MP4

**Recommendation:**

- Wrap the engine behind a **JSON-in / JSON-out command contract**, run as subprocesses in the Clipsmith venv:
  - `engine prepare`
  - `engine discover`
  - `engine render-version --spec spec.json --preset preset.yaml --out <dir>`
  - `engine verify-version <dir>`
  - `engine platform-export <dir> --platform ig`
- **Never import the engine into the web process.** The scripts rebind module globals (`SR.bind()`, `V3.YAML_V3 = PRESET`, `global OUT`), need the Clipsmith venv, and block for minutes.
- A thin new module (≈ 300–600 lines plus tests) turns the hard-coded constants of `serhant_prod_render` / `serhant_run` into parameters. **Frozen files are not edited.**

## 5. Reuse matrix

| Component | Verdict | Why |
|---|---|---|
| Clipsmith fork render (`render --moments`, patches 3–10) | **Reuse directly** | Proven on v35: 0/10 headline-face overlaps after patch 10 |
| `clipcore/campaign.py` (`apply_watermark`, captions/tags), `watermark_presence.py` | **Reuse directly** | Per-platform watermark variants without re-render |
| `deliverable.check`, `export_verify`, `visual_qa`, `headline_place`, `review_policy.assess` | **Reuse directly** | Already splits *mandatory* vs *advisory*, which is exactly the brief's §11 split |
| `editorial.ground` (headline grounding), `story_plan` sentence index + `build_cut` snap | **Reuse directly** | Deterministic validators for revision ops |
| `audio_mix.mix` + `config/audio/rights/` | **Reuse directly** | Rights-gated: raises `RightsBlocked` without a sha256 rights record |
| `llm.py` (Ollama native `/api/chat` with `num_ctx`, truncation guards, `format` schema; Anthropic client + `Budget`) | **Reuse directly** | Is the provider abstraction already |
| `serhant_run` prepare/select/plan, `serhant_prod_render`, `engine_run.finish` | **Adapter** | Logic is right; paths, batch lists, `ASR_VARIANTS` and globals are hard-coded |
| `serhant_diag_render verify`, `frame_check`, `serhant_verify` | **Adapter** | Batch-only today; need a per-version entry (`verify-version`) |
| Review pages (`prod_review_page.py`) and localStorage ratings | **Replace** | The app's Review workspace supersedes them; keep the export format readable for history |
| `feedback.py` ledger / `preferences.json` | **Adapter** | Good model (evidence ≥ 2, scoped). No ingest exists for the v35 rating format |
| Clipsmith's own `review.py` editor | **Do not use** | Bypasses clipcore's watermark and gates |
| `tracker/` CSVs, `ops/` gates | **Migrate** | Import into the database once; keep `ops` maths as functions |

## 6. Revision capability today (single clip, no episode re-run)

SOURCE. "Preset only" means it can be done per clip by writing a per-version preset overlay (adapter work, no engine change).

| Operation | Today | Route |
|---|---|---|
| Trim start / end, extend boundaries | **Supported** | `plan.start/end` + `keep_times`; snap to sentence ends via the whole-episode transcript |
| Headline text | **Supported** | `headline` + `editorial.ground` check |
| Headline placement | **Supported** | Per-moment `headline_layout` (patch 8) |
| Headroom / top band, crop, zoom | **Preset only** | `layout.top_reserve`, `face.zoom/face_frac/max_zoom/eye_line` |
| Speaker-switch frequency | **Preset only** | `face.min_shot_seconds`, `opening_window_seconds`, `energy_margin` |
| Caption placement / size | **Preset only** | `captions.position_y/font_size` |
| Caption timing | **Partial** | Grouping knobs only (`words_per_line`, `max_chars`, `pause_break`) |
| **Caption text correction** (e.g. a misspelt name) | **GAP** | Captions come from `transcript.json` word timings, which `ER.render` re-copies each run. Only the hard-coded alias list exists. Needs a per-version transcript override (clipcore pre-step or fork patch) |
| Remove a specific pause | **Likely, unverified** | `moments.json` accepts `segments`; not exercised with `keep_times` on this path |
| Silence tightening | **Preset only** | `tighten.max_pause/min_keep` |
| Audio level | **Partial** | Global loudness target, or post-render mix |
| Music / SFX | **Supported, gated** | Post-render `audio_mix.mix`; blocked unless rights record and campaign permission |
| Per-platform watermark | **Supported** | `apply_watermark` on the clean export, no re-render |
| Transitions | **Not supported** | Out of scope for talking-head clips |
| Emphasis words in captions | **Bug** | `engine_run.render` writes `keywords`, but the fork's `parse_llm_json` drops them. In v35 only numbers are highlighted |

## 7. Things that make wrapping hard (and the mitigation)

| Problem | Mitigation |
|---|---|
| Hard-coded paths/constants (`runs/v33..v35`, BATCH, `ASR_VARIANTS`, `C:/dev/clipsmith/.venv`) | Adapter reads a job spec file; engine paths in one settings file |
| Module-global state rebinding | One subprocess per job, so state dies with the process; no concurrency inside the engine |
| Progress only via stdout; Clipsmith output captured | Adapter emits JSON-lines events at stage boundaries and polls `ep/progress.json` |
| GPU shared by Ollama, Whisper, face tracking (8 GB) | One GPU job at a time; `llm.unload()` before render/transcribe (already the convention) |
| Destructive rerender (`render_one` deletes the folder) | Version folders are new and content-addressed; never re-render into an existing version |
| Frozen-file hash check (`serhant_run.py freeze-check`) | The adapter lives outside frozen files; run freeze-check in CI for the app |
| Windows-only bits (WMP COM duration, Credential Manager, nvidia-smi) | Acceptable: the worker is Windows-local by design |
