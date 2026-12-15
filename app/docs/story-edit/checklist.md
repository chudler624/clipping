# Story Edit: durable implementation checklist and progress log

Brief: "Professional Editing Intelligence, Asset Library, Trending Audio and Ranked Review" (46 sections; owner-approved). Work branch `app-story-edit` (local only), started from `app-operational-mvp` @ `67a9b4b`.
Evidence labels: VERIFIED (command/test/measurement), INFERRED, ASSUMPTION, UNKNOWN, NOT FOUND. Continue in a fresh session by reading this file first, then `stage-a-baseline.md`.

## Stage status
| Stage | Scope | Status |
|---|---|---|
| A | Baseline, asset inventory, references, Meta research, checklist | DONE (references could not be played; limitation documented) |
| B | Versioned scoring, ranked Review, calibration | DONE, browser-verified (commits 99fd16d, 5ba4c9c) |
| C | Trend references, asset library, music/SFX | DONE, browser-verified 11/11 on an isolated copy. 18 assets seeded ($0: 3 CC0 tracks, 4 original beds, 11 synthesised SFX; none listened to by the assistant; all 'experimental', no campaign cleared). Live Meta trend retrieval NOT done (needs an owner-authorised developer app); manual trend references are the deliverable |
| D | Technique catalog, Story Edit plan, render proof (P03 + contrast), 3-version comparison | DONE, browser-verified D1-D8 on the proof DB; **paused for owner review**. See `stage-d-checkpoint-report.md` (5 bugs found only by real renders, all fixed with tests) |
| E | Human editing controls, NL revisions, preferences | DONE on isolated copies: 8/8 + restart 2/2 Playwright (`app/e2e/stage-e-flow.cjs`, commit f503f66); real renders of revised plans verified frame-by-frame; **not yet applied to the owner instance :8765** (see "Open work") |
| F | Discovery gap investigation and integration | IN PROGRESS: investigation done (`discovery-investigation.md`); near-miss triage + production wiring + UI done and tested (commits f503f66, 1f01b33); fresh discovery run `run_3d77d3fca8` on isolated `data-e2e-discovery` (port 8790) running; Story Edit as a production style (section 33) wired |
| G | Repertoire expansion | not started (catalog parameter fix + wide_view proof pending real versions on :8765) |

Rules carried over: $0; no uploads, publishing, submissions, joins, pushes, ripping audio, private endpoints; owner approvals and original MP4 hashes never altered; frozen benchmarks untouched; renderer extended, not rewritten (fork patches narrow, tested, listed in `C:\dev\clipsmith\PATCHES.md`); owner instance on :8765 uses `app/data` (never write experiments there; use `CLIPOPS_DATA_DIR` isolated dirs, git-ignored `app/data-e2e-*`).
