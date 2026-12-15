# 06 · Roadmap, backlog, testing, effort, costs, blockers, decisions

## 0. Actual progress (updated 2026-12-14, after Milestone 0)

**Decisions P1-P12 were approved by the owner on 2026-12-14** (kickoff brief; the brief supersedes the recommendations in §8 where they differ):
P1 development freeze lifted for app work, adapters, narrow engine patches and regression tests (production baseline and frozen benchmarks stay protected);
P2 stack as recommended; P3 milestone sequence approved; P4 hybrid (Cutting Room as Review Studio, Contact Sheet markup inside Review, Dispatch ideas in Today/Campaigns);
P5 owner publishes manually; P6 local Ollama only, $0 incremental spend, Anthropic integration stays disabled; P7 caption word overrides, spelling corrections and emphasis
preservation belong in the Review Studio MVP; P8 preview interpreted operations before rendering; P9 `C:\dev\clipping-biz\app\` on a local branch, not pushed;
P10 Facebook is a future destination, campaign eligibility and distribution eligibility stay separate; P11 social integrations deferred; P12 free standard dependencies, pinned and project-local.

| Milestone | Scope | Status |
|---|---|---|
| **M0** Engine integration proof | Adapter `engine-adapter/1`, worker, version store, real P05 render | **Done** (branch `app-foundation`). Reproduces the production P05 render byte for byte; a headline revision renders in 55 s |
| **M1** App foundation | Schema + migrations, API, SSE, media with Range, local auth, importer, design tokens | **Minimal version done**; Today, Library and Campaigns pages are read-only listings |
| **M2** Review Studio | Player, notes, interpreted revisions, versions, compare, checks, approval | **Minimal version done** (see `app/docs/implementation-report.md`). Not done: caption word overrides and emphasis preservation (P7), transcript-markup mode, recurring-feedback UI |
| M3 Campaign management | Brief import, rule sets, eligibility | Not started |
| M4 Production orchestration | Source registration, `prepare_episode`, discovery as jobs | Not started |
| M5 Publishing workspace | Per-platform packages, URL recording, submission checklist | Not started (the owner publishes by hand meanwhile) |
| M6 Commercial intelligence | Payouts, costs, active time, revenue per active hour | Not started |
| M7 Secure remote access | | Not started; the app binds 127.0.0.1 only |
| M8 Social integrations | | Deferred (P11) |
| M9 Marketplace discovery | | Not started |
| M10 Performance-driven improvements | | Not started; needs about 30 published clips with metrics |

The sequence in §1 below is the original recommendation, kept for the reasoning.

## 1. Recommended sequence

The brief proposes six phases in this order: foundation → review → discovery → publication → social → revenue. **I recommend
reordering around the shortest path to a published, paid clip**, and starting manual publishing immediately, outside the app.

| Phase | Name | Delivers | Depends on |
|---|---|---|---|
| **0** (now, owner, parallel) | Publish by hand | Owner reviews `runs/v35/REVIEW`, posts approved clips manually, submits within 30 min, records URLs in `tracker/` | Owner time only; nothing to build |
| **1** | Foundation + engine adapter | Repo folder `app/`; SQLite schema + migrations; adapter CLI (`render-version`, `verify-version`, `platform-export`) with contract tests; worker with leases, GPU slot, recovery; API + SSE + media range; app shell + design tokens; **import v35 as completed job + v1 versions** | P1–P3 approvals, dependency approval |
| **2** | Review + revisions (MVP-0 core) | Review workspace (direction chosen in P4); comments; interpreter + validator + op catalog (supported ops); per-version render/verify; compare; change report; version-bound approvals; recurring-feedback tags | Phase 1; gold set of ~40 owner comments |
| **3** | Publishing packages (completes MVP-0) | Per-platform exports (watermark, caption, tags, disclosure, thumbnail); package page; post-URL recording with duplicate guard; **submission checklist with 30-min timer**; manual metric entry | Phase 2 |
| **4** | Campaign import + production launch (MVP-1) | Brief/URL import with AI extraction and provenance; RuleSet versions; decisions (joined, authorized, spend); source registration; `prepare_episode` + `discover` jobs (de-hard-coded from `serhant_run`) | Phase 1; can run **in parallel with 2–3** |
| **5** | Money | Submissions, marketplace decisions, payouts received, costs, active time, revenue per active hour; tracker CSV import | Phase 3 |
| **6** | Social APIs (gated) | YouTube (Personal mode) → Instagram (Standard Access, FB Login) → Facebook Page; scheduling; metric sync. TikTok stays manual | Owner account actions; measured need |
| **7** | Learning (gated) | Feedback intelligence → production proposals; performance patterns with sample-size guards | ≥ ~30 published clips with metrics |

**Parallel work:**

- Phase 4 import/extraction is independent of Review.
- The caption-override gap (fork patch, TDD) can run alongside Phase 2.
- The design system (tokens + base components) runs in Phase 1, before screens. That avoids rework without polishing before the adapter works.

**Validate the risky integration first.** The first task of Phase 1 is an end-to-end spike:

- adapter `render-version` on P05 with an edited spec (start moved to 23.47 s)
- run in a job-shaped subprocess
- written to a new version folder
- verified per clip

Only then does building screens start.

## 2. Prioritized backlog

P0 = MVP-0 critical, P1 = MVP-1, P2 = later.

| # | Item | Pri | Size |
|---|---|---|---|
| 1 | Adapter spike: render P05 v2 from an edited EditSpec into a new folder; per-clip verify | P0 | M |
| 2 | Adapter CLI contract + contract tests (fixtures from v35 folders) | P0 | M |
| 3 | SQLite schema (§4 of doc 04) + Alembic + import of v35 (clips, versions, checks, campaign, rules r1) | P0 | M |
| 4 | Worker: leases, heartbeats, GPU/CPU slots, retries, Job Object cancel, keep-awake, partial-dir rename | P0 | L |
| 5 | API: auth token + cookie, Host check, REST, SSE events, media range from allow-listed roots | P0 | M |
| 6 | Design tokens + base components (shadcn/Radix) for the chosen direction | P0 | M |
| 7 | Review: queue, player, keyboard, timeline, comments, transcript, checks, versions/compare, decisions | P0 | L |
| 8 | Interpreter (local default, optional Sonnet) + EditOps schema + validator + refusals + preview | P0 | L |
| 9 | Gold set (~40 real comments → expected ops) + evaluation script; pick default model | P0 | S |
| 10 | Change report + regression diff | P0 | M |
| 11 | Approval enforcement (sha256-bound, mandatory-fail block, no inheritance) | P0 | S |
| 12 | Platform exports + package page + post-URL record + 30-min submission checklist | P0 | M |
| 13 | Fix: keep `keywords` emphasis in the fork's moments loader (TDD) | P0 | S |
| 14 | Caption word override (per-version transcript override; fork patch or clipcore pre-step; TDD) | P1 | M |
| 15 | Per-version preset overlay (headroom, zoom, pacing, caption position) | P0 | S |
| 16 | `cut_range` via `segments` spike | P1 | S |
| 17 | Brief/URL import + extraction with provenance + RuleSet versions + decisions | P1 | M |
| 18 | Source registration (probe, sha256, authorization evidence) | P1 | S |
| 19 | `prepare_episode` / `discover` jobs (parameterize `serhant_run` without editing frozen files) | P1 | L |
| 20 | Production launch sheet with measured time estimate | P1 | S |
| 21 | Today view (pipeline board, decisions, money by stage) | P1 | M |
| 22 | Library (search/filter over sources, clips, versions, exports) | P1 | M |
| 23 | Money: submissions, payouts, costs, active time, revenue/active hour | P1 | M |
| 24 | Retention/cleanup job (dry-run report first) | P2 | S |
| 25 | YouTube API publish + metrics | P2 | M |
| 26 | Instagram API publish + metrics | P2 | M |
| 27 | Facebook Page publish | P2 | S |
| 28 | Feedback intelligence (recurring tags → production proposals) | P2 | M |
| 29 | Remote access via private overlay network | P2 | S |

**Sizes:** S ≈ 2–5 h, M ≈ 6–14 h, L ≈ 15–30 h of agent-assisted work.

## 3. Effort estimate

**ASSUMPTION:** these are agent-assisted engineering hours: Claude Code doing the implementation, with planning, review and Playwright verification included. **Owner time is listed separately.** The project has no velocity history for web apps, so treat ±40% as normal.

| Scope | Agent hours | Owner hours | Notes |
|---|---|---|---|
| Phase 1 | 40–60 | 2–3 (approvals, try the shell) | Adapter spike first |
| Phase 2 | 45–70 | 4–6 (gold-set comments, review sessions) | Review UI is the largest single item |
| Phase 3 | 12–20 | 1–2 | |
| **MVP-0 total** | **≈ 100–150** | **≈ 8–12** | Roughly 3–5 weeks of sessions |
| Phase 4 (MVP-1) | 30–45 | 2–3 | `discover` parameterization is the risk |
| Phase 5 | 12–20 | 1 | |
| Phase 6 | 30–50 | 3–5 (developer accounts, app setup) | Platform policy may change |
| Phase 7 | 15–30 | 2 | Only with data |

## 4. Operating costs (monthly, steady state)

| Item | Estimate | Basis |
|---|---|---|
| Local inference, rendering, storage | $0 incremental | Existing laptop; Ollama local |
| Electricity for GPU work | ≈ $1–3 | ASSUMPTION: 40–80 GPU-hours × ~0.15 kW × ~$0.17/kWh |
| Anthropic API (optional) | ≈ $2–10, **capped** | Revision interpretation ≈ $0.02–0.035/call (Sonnet 5.5), ≈ $0.001 (Haiku 5.5); briefs ≈ $0.05 each. A Max plan's linked API credit ($100/mo) would cover it |
| Social platform APIs | $0 | Instagram, YouTube, Facebook developer access is free |
| Third-party publishers | $0 (not recommended) | Ayrshare from $149/mo; Buffer free tier unclear for video |
| Remote access (later) | $0 likely | Private overlay network free personal tier (verify terms when needed) |
| Marketplace fee | 10% of CPM payouts | Content Rewards Terms §5.1. A business cost, not an app cost |

**Storage:**

- `runs/v35` is 1.1 GB for 10 clips: about 130 MB per render folder, mostly intermediates, plus 520 MB of review copies.
- At 40 clips/week with 2 versions each, that is ≈ 10 GB/month unless intermediates are pruned.

## 5. Retention and cleanup policy (implemented later; nothing deleted now)

| Keep forever | Keep 30 days after supersede or reject | Delete when rebuildable |
|---|---|---|
| Every version's final MP4 + EditSpec + checks + hashes; approved versions' exports; published exports; audit, decisions, metrics, payouts; campaign rule sources; watermarks and rights records | Intermediates of unapproved superseded versions (`ep/work`, caches, `audio.wav`) | Review-page MP4 copies (the app serves the originals); contact sheets; filmstrips |

**How cleanup runs:**

- It is a job that first produces a **dry-run report**.
- The owner approves deletion.
- Frozen runs (`runs/v3x`, freeze hashes) are excluded permanently.
- The app reads `runs/v35` in place and **does not copy it**.

## 6. Testing strategy

| Layer | What | How |
|---|---|---|
| Engine regression | Existing 459 project + 469 fork tests stay green; `freeze-check` unchanged | Run on every app commit that touches the adapter |
| Adapter contract | JSON in → folder out, schema of outputs, error codes, idempotency (same spec → same `spec_hash`, no second render) | pytest with v35 fixtures; one real GPU render marked `@slow` |
| Unit | Validators (snap, grounding, rules vs preferences), op catalog, approval rules, state machines | pytest, TDD (tests first, watch them fail) |
| Database | Migrations up/down; unique constraints (versions, publications, active jobs); immutability triggers on `clip_version` and `approval` | pytest against a temp SQLite |
| Job lifecycle + recovery | Kill the worker mid-render → lease expiry → re-queue; restart the app mid-job; simulate sleep (pause process > lease); cancel kills the process tree; partial dirs never visible | pytest + a fake engine command with controllable timing |
| Revision ops | One test per op: spec delta → render (fake engine) → request-verification passes; refusals for unknown permission / unsupported op | pytest; plus 5 real renders on P05 |
| Interpreter quality | Gold set (~40 comments); exact-op match rate, refusal correctness, no hallucinated ops | Evaluation script; report per model |
| Approval enforcement | Cannot approve with a mandatory fail; approval does not transfer to vN+1; export requires approval of that version; publication requires eligibility | pytest + API tests |
| Duplicate publishing | Same export × account refused; retries reuse the idempotency key | pytest |
| Security | Host-header and CSRF rejection; path traversal on media; prompt-injection brief (instructions inside the brief don't change the schema or create Decisions); subprocess args with spaces and quotes; malformed media rejected by probe | pytest + crafted fixtures |
| Browser E2E | The 15 MVP acceptance steps ([02 §7](02-product-and-workflow.md)) against a real worker and real files | Playwright CLI, headed and headless |
| Video playback | `readyState`, duration matches DB, seek accuracy ±1 frame, synced compare drift < 100 ms | Playwright evaluating `<video>` |
| Visual + responsive | Screenshots at 1440, 1100, 800 px, reduced motion; compared to the approved direction | Playwright screenshots, owner sign-off |
| Accessibility | Contrast (fix the tertiary greys flagged in [05](05-design-directions.md)), keyboard-only path through review, focus order, labels | `accessibility` skill + axe via Playwright |

**Rules:**

- No feature is "done" on unit tests alone.
- Each phase ends with the Playwright acceptance run and an owner look.

## 7. External dependencies and blockers

| Item | Type | Effect |
|---|---|---|
| Development freeze (CLAUDE.md, 2026-12-12) | Owner decision | Must be lifted or scoped for app work (P1) |
| Owner review of v35 and earlier review pages | Owner time | Gates Phase 0 publishing and the gold set |
| New dependencies (FastAPI, SQLAlchemy, React, Vite, Tailwind, shadcn) | Owner approval | Per the project's install boundary |
| No marketplace campaign/submission API | External | Discovery = import; submission stays manual |
| Content Rewards: submit within 30 min of posting; one account per creator | External rule | Drives the Publish checklist and timer |
| TikTok: public posting needs an audit that rejects internal tools | External | TikTok publishing stays manual |
| YouTube / Meta developer apps | Owner account actions | Needed only in Phase 6 |
| Caption text correction gap | Engineering | Needs item 14 before "fix this name" works |
| Music/SFX permissions not stated in either brief | External / owner | `add_music` refused until a brief confirms it |
| Brief texts are the owner's transcriptions | Data quality | RuleSet provenance = "owner transcription" until verified |
| Anthropic API key (optional) | Owner account / spend | Local models work without it |

## 8. Decisions requiring owner approval

| ID | Decision | Recommendation |
|---|---|---|
| **P1** | Lift or scope the development freeze for the app (engine stays frozen except listed adapter items and fixes 13–15) | Scope it: app + adapter allowed; engine changes only via approved patches |
| **P2** | Architecture: A (React + FastAPI + Python worker), B (ASP.NET Core API), or C (server-rendered Python) | **A** |
| **P3** | MVP scope: MVP-0 (review, revisions, approvals, packages on v35 outputs) first, then MVP-1 (import + production launch) | Yes, in that order, with Phase 4 import running in parallel |
| **P4** | Visual direction: A, B, C, or the hybrid (A base + C manuscript mode + B board) | **Hybrid** |
| **P5** | Start Phase 0 now: review v35, publish by hand | Yes. It is the only step that tests the business |
| **P6** | AI providers: local default; optional Anthropic API key with a monthly cap of $__ | Local default + $10/month cap if a key is used |
| **P7** | Approve fork/clipcore work for caption override (14) and the `keywords` fix (13) | Yes, TDD, new fork branch |
| **P8** | Revision render policy: always preview interpreted ops before render, or auto-render when all ops are "safe" | Preview by default; allow auto for trims and headline text after the gold set passes |
| **P9** | Where the app lives: `C:\dev\clipping-biz\app\` (same repo, new branch) or a separate repo | Same repo, new branch `app-mvp0` |
| **P10** | Facebook: post as distribution-only (not paid by these campaigns) or skip | Skip until a paying campaign includes it |
| **P11** | Social API phase (6) timing | Only after ≥ 20 manually published clips show the per-post time is worth automating |
| **P12** | Dependency approval list (FastAPI, Uvicorn, Pydantic, SQLAlchemy, Alembic, React, Vite, Tailwind, Radix/shadcn pinned) | Approve as a pinned set |

## 9. Model and effort for implementation

| Work | Model | Effort |
|---|---|---|
| `writing-plans` for Phase 1–3, adapter contract, EditSpec/op catalog, validator, security review, phase-end reviews | **Opus 5.5** | high |
| Task implementation under `subagent-driven-development` with TDD | **Sonnet 5.5** | high (medium for UI-only tasks) |
| Review UI visual polish against the approved prototype | Sonnet 5.5 with the `frontend-design` and `accessibility` skills, Playwright screenshots each step | high |
| Runtime revision interpretation | Local gpt-oss:20b vs Haiku 5.5 vs Sonnet 5.5, chosen by the gold set | — |

This is the project convention: Opus for architecture and reviews, Sonnet for implementation, local models only where parity
is measured.

## 10. Status update 2026-12-14 (operational MVP)
Built on `app-operational-mvp` beyond M0/M2: campaign intake and requirement versions, source authorization, production orchestration (real engine, UI-started), headline options, natural-language revisions, Library, packages, manual publication lifecycle, payout ledger, feedback capture. Open: production yield (wire the near-miss/review-policy planning path), second-campaign render kit, owner active-time instrumentation. See `app/docs/operational-mvp-report.md`.

## 11. Status update 2026-12-14 (Story Edit, Stages A-D)
Branch `app-story-edit` (from `app-operational-mvp`, local only). Done: ranked Review with calibration, asset library with rights and trend references, technique catalog, grounded Story Edit planner, dialogue-first audio mix, Story tab, real A/B/C renders on P03 and P05. Paused for owner review: [app/docs/story-edit/stage-d-checkpoint-report.md](../app/docs/story-edit/stage-d-checkpoint-report.md). Remaining: Stage E (human Story Edit controls, natural-language revisions, confirmed preferences), Stage F (discovery gap investigation, near-miss integration), Stage G (repertoire), final consolidated report. The owner's instance is not yet on this code.

## 12. Status update 2026-12-15 (owner delivery)
Owner instance (8765) now runs `app-story-edit` after a verified backup and rehearsal: score badges on every queue card/version, preview-only asset library (7 music, 11 SFX, 3 footage), P03/P05 clean / pictures-only / pictures+audio versions with a real source-footage cutaway. Posting gate extended to footage and SFX. Open: owner listening test, render-time evidence for the 5 unassessed Story-version points, clearance of footage and music records before any post, property B-roll (none exists in the episode). See `app/docs/story-edit/owner-delivery-report.md`.


## 13. Status update 2026-12-15 (Story Edit completion)
Stage E (human controls), F (near-miss in production), G (catalog 1.4.0, wide view render-proven), section 33 (Clean/Story at production start) and contextual B-roll are built on `app-story-edit` (local only). Owner instance 8765 is on migration 0008 with revision-2 P03/P05 versions. Blocked on the owner: listening test, Serhant source authorisation record, clearance of music/footage, and a second authorised episode (official brief + source link + authorisation note) for independent proof of discovery, the production chain and the footage B-roll branch. See `app/docs/story-edit/final-report.md`.

## Revision 3 delivered (2026-12-15)
Campaign intake from pasted links (brief / channel / video / direct asset kept apart), per-campaign disclosure plan with blocking unknowns, owner-retired editorial techniques (floating chip, blurred wide view), archived asset library with five new original audition beds, one corrected P03 version. Open: exact TJR source from Casey, no-watermark export decision (frozen engine), TJR disclosure wording, audition of beds. See `app/docs/story-edit/revision-3-report.md`.
