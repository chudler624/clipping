# Operational MVP checklist

Start state: branch `app-foundation` @ `149239d` (142 tests). Work branch: `app-operational-mvp` (local only, never pushed).
Evidence labels: **VERIFIED** (a command or test run in this work), **INFERRED**, **NOT BUILT**, **NOT VERIFIED WITH THE REAL THING**.
"Operational MVP" means: the owner can find or add a campaign, register authorised footage, start production from the app, and receive clips in Review without Claude Code or file editing. Section 3 says exactly what has and has not been demonstrated.

## 1. Owner-reported defects: regression checklist

| # | Defect (owner, 2026-12-14) | Root cause | Fix | Permanent regression tests |
|---|---|---|---|---|
| 1 | "trim .25 seconds at the end" and "make a better headline" fail ("didn't match", "refuses to invent a headline") | The interpreter was a closed list of patterns with no decimal or fractional-second parsing, snapped every trim to a whole sentence, treated every creative request as unsupported, and refused to propose headline text | Interpreter 2.0: deterministic rules first (`timeparse.py` reads `.25`, `0.25`, `a quarter`, `250 ms`, `half a second`, `2 and a half seconds` ...), a local model reads only what the rules cannot, every operation is validated, multi-operation requests work, partial requests proceed with the unsupported part named, failures have typed kinds and suggestions. Trims are exact at the engine's 30 fps (0.25 s = 8 frames = 0.2667 s, reported, never silently rounded). Headline requests are never refused: they become Headline Intelligence | `test_revision_nl.py::test_owner_phrase_trim_point_25_seconds_at_the_end_is_a_permanent_regression`, `test_every_way_of_saying_a_quarter_second_off_the_end`, `test_cut.py::test_quarter_second_becomes_a_whole_number_of_frames_not_a_whole_second`, `test_timeparse.py`, `test_interpret.py`, gold set `eval/interpreter_gold.json` (48/48 rules-only) |
| 2 | Headlines are "okay, but they don't really pull you in"; offer three | Headlines came from the engine's single plan output; there was no way to ask for alternatives | Headline Intelligence (`headlines.py`, project skill `skills/headline-intelligence`): the local model proposes five with different approaches, deterministic checks reject unsupported, ungrounded, invented-quote, clickbait or unreadable ones, the app shows three distinct options with approach, grounding, readability and warnings, and an optional "AI pick". Only the option you choose is rendered; proposed / selected / rendered / approved are distinct | `test_headlines.py`, `test_headline_flow.py` |
| 3 | The Campaigns tab should show the campaign URL as a clickable link in a new tab | No URL field existed | `Campaign.url` (validated http/https, named host, no credentials), backfilled from repository metadata for Serhant and Higgsfield, owner can add or change it; link has `target="_blank" rel="noopener noreferrer"`; never invented | `test_campaign_url.py`, `test_api_library_campaigns.py` |
| 4 | Library does not show reviewed and approved clips | Library was a stub list of imported clips | Library over the same records as Review: statuses awaiting review -> revised -> approved -> ready to post -> posted -> submitted -> accepted / rejected -> paid, thumbnails, playback, filters and search, every historical version, no inherited approval, persists across restart | `test_library.py`, `test_api_library_campaigns.py` |
| 5 | No way to start a new campaign and have the app search, clip and edit | No campaign intake, no source registration, no production launch | Campaign intake (link or pasted brief or by hand), requirement versions with provenance, authorised source registration, production orchestration through the engine adapter, clips registered into Review and Library | `test_intake.py`, `test_requirements.py`, `test_production.py`, `test_api_production.py` |

Also found and fixed while re-running the interpreter gold set (the gold set had not been run since the exact-trim change): "post this to TikTok now" was reported as unreadable instead of unsupported; "change the caption font" was read as a caption-word question; "cut the first 2 seconds and start at ..." silently applied both (now asks which comes first). Gold-set cases whose expected answer legitimately changed (exact trims instead of sentence snapping; headline requests offering options) were updated and the change is recorded in each case.

## 2. Capability status

| Capability | Status | Evidence |
|---|---|---|
| Natural-language revisions (multi-operation, exact fractional trims, typed failures with suggestions, partial proceed, caption word fixes, emphasis, layout nudges) | Built | Unit tests (`test_revision_nl.py` 34, `test_interpret.py`, `test_timeparse.py`, `test_cut.py`, `test_style.py`); gold set 48/48 rules-only (updated 2026-12-14, see section 1); **real render** of "trim .25 seconds at the end" on P05: 39.03 s -> 38.77 s (ffprobe 38.7667 s; exactly 8 frames), headline unchanged, no failed checks, advisory `boundary.speech_clipped` honestly reported (0.187 s of speech clipped), original file hash unchanged (`e2e/real-revision-proof.json`) |
| Headline Intelligence (three options, grounded, readable, distinct; on-demand; chosen one only is rendered; states proposed -> selected -> rendered -> approved) | Built | `test_headlines.py`, `test_headline_flow.py`; local-model evaluation on 8 real clips (`eval/headline-eval-v1.json`): qualitative only, no performance claim. Default model `gpt-oss:20b` (25-65 s per set), fallback `qwen3.5:9b`. Visual safeguards: the render path is the existing one that places the headline above the speaker band (fork patch 10); the post-render checks measure headline/face overlap and head cropping and every version shows them |
| Campaign link (clickable, new tab, validated, owner can add) | Built | `test_campaign_url.py`; browser (Campaigns page) |
| Library (statuses, thumbnails, playback, filters, search, historical versions, persistence) | Built | `test_library.py`; browser |
| Requirements with per-field provenance and versions; owner confirmation; refresh never overwrites confirmed values; package revalidation flags | Built | `test_requirements.py`, `test_intake.py` |
| Campaign intake: link import (HTTPS, host allow-list, `/c/campaigns/<uuid>`, redirect revalidation, 1 MB / 10 s limits, no private networks, cookies/login never used), pasted brief, manual campaign, de-duplication | Built; the public-page fetch is tested against an injected fake page, plus **one real owner-triggered request** in the browser run (section 3) | `test_intake.py` (11), `test_api_publishing.py` |
| Ready-to-post packages pinned to exact approval, file hash, platform, handle, caption, requirement version; re-verified at handoff; duplicates and non-existent platform exports refused; technical vs manual checks | Built | `test_packages.py`, `test_api_publishing.py` |
| Manual lifecycle Ready -> Posted -> Submitted -> Accepted / Rejected -> Paid, audited corrections, timezone-aware submission countdown only from a confirmed window | Built | `test_publications.py` |
| Money ledger (public views / eligible views / estimated / approved / settled kept apart; empty is not zero; revenue is not profit; test approvals excluded; CSV with formula-injection protection) | Built | `test_publications.py`, `test_api_publishing.py` |
| Source registration and authorisation (the owner confirms with a written note; relevance is not authorisation; same file = same record; hash recorded) | Built | `test_production.py`, `test_api_production.py` |
| Production orchestration (readiness gating that names what is missing, validated configuration, persistent stage jobs, one GPU job at a time, short jobs first, honest stage and elapsed time, cancel, duplicate prevention, clips arrive unapproved with three headline options) | Built; verified with a fake engine in tests and with the **real engine** in section 3 | `test_production.py` (13), `test_api_production.py` |
| Feedback capture (no behaviour change) | Built | `test_feedback.py`; Today page |
| Per-campaign render kit for campaigns other than Serhant | **Partially built, NOT VERIFIED WITH THE REAL THING.** The app can register a watermark PNG and builds an engine profile from it, but only the Serhant campaign (Instagram export, preset `serhant-v4`, Serhant glossary) has been rendered. A second campaign will need its own preset review before its first production | `test_production.py::test_non_serhant_campaigns_need_an_existing_instagram_watermark_png` (unit only) |
| Posting to platforms, submitting to marketplaces, joining campaigns, uploading footage | **Not built, by design** | Nothing in the app can do these |
| Measuring owner active time (the "90% AI" target) | **Not built.** The 90/10 split is a design target, not a measured claim | - |

## 3. Evidence (what was actually run, 2026-12-14)

Kinds are kept apart: **unit/integration tests** (fake engine, injected fake web page), **real-engine run** (the real Clipsmith adapter and local models), **browser run** (Playwright, real UI, isolated data directory), **owner instance** (the running app on port 8765).

### Automated suites (final)
| Suite | Result |
|---|---|
| App (`app/tests`, `-m "not engine"`) | 401 passed (399 + 2 migration tests added at the end) |
| Interpreter gold set, rules only (48 cases) | 48/48 (gold updated for the new exact-trim / needs-choice semantics; see section 1). The local-model gold evaluation was **not** re-run this session |
| Project suite (`tests/`) | 459 passed |
| Clipsmith fork suite (its own `.venv`) | 469 passed, 1 skipped; fork HEAD `a4e547e` equals the recorded baseline; the 12 baseline files unchanged in every harness run |

### Browser workflows (isolated data directories, real UI, real renders)
| Workflow | Result | Notes |
|---|---|---|
| A1 "trim .25 seconds at the end" | **PASS** | v1 39.03 s -> v2 38.77 s (8 frames = 0.2667 s, shown as such), headline unchanged, no failed checks, original file hash unchanged. Permanent regression test as well |
| A2 "make a better headline" | **PASS** | Three distinct options, never a refusal; choosing one renders **only** that one (states rendered / proposed / proposed); nothing approved by the request |
| A3 campaign link | **PASS** | Opens the campaign page in a new tab, `rel="noopener noreferrer"` |
| A4 Library shows reviewed and approved clips | **PASS** | Versions and statuses visible; test approval labelled; search works |
| B existing campaign by link | **PASS** | Pasting its own link opens the existing workspace; no duplicate |
| B manual campaign + pasted brief | **PASS** | Extracted values are unconfirmed until the owner confirms; production blocked with the exact missing items |
| B refresh from the public page | **PASS** | One owner-triggered request; confirmed values kept ("1 value differs from what you confirmed; your confirmed values were kept") |
| D prepare package -> posted -> submitted -> accepted -> paid | **PASS** | Cannot be marked posted before the manual checks; test approval excluded from money; empty money fields show "unknown", not 0 |
| E restart | **PASS** | After a real restart: library, publication, money, requirements persist; the approved file still matches its approval hash |
| Laptop resolutions 1366x768, 1280x720, 1024x768 | **PASS** | No horizontal scrolling on any workspace |
| Console errors | **PASS** | None in any phase |

Log: [ops-proof-2026-12-14.log](ops-proof-2026-12-14.log). Screenshots stay local in `app/e2e/shots/` (git-ignored).

### Real production through the UI (Workflow C) - what it did and did not prove
Integration test, labelled as such, on the existing authorised Serhant footage (`production_proof.py`, isolated data directory, port 8767). The owner-authorisation click was simulated by the harness and says so in its note.
- UI steps verified: Start production is withheld with the reason; footage registers (same file = same record as the importer's); authorising needs a written note; Start appears only once ready; a second start is refused (409).
- The real engine ran: **prepare** reused the cached transcript (same path, same 3074.3 s duration; the note says so), **select** 786 s, **plan** 2796 s over 20 of 30 candidates. **Result: 0 clips accepted.** The run finishes as "completed - no clips" and shows the 20 per-candidate reasons (for example "opening unclear to a cold viewer", "no finished ending", "headline does not fit 2 x 22 characters"). An earlier 8-candidate attempt also produced 0.
- The same strict planner accepted 1 of 30 in the original frozen run (`runs/v33/serhant/plan.json`, candidate 1). **The 10 v35 clips the owner is reviewing came from the later near-miss/diagnostic path (docs 28/29), which is not wired into the app.** So the honest yield of "start production from the app" on this source is currently very low.
- Continuation proof (`production_render_proof.py`): feeding that one accepted original-plan moment into the app's own register -> render -> verify -> headline path produced clip G01 (17.7 s, render about 40 s) that arrived in Review and Library as awaiting review, with 3 auto-generated headline options, verification summary (0 mandatory failures, 2 advisory flags, 1 unchecked: disclosure overlay), a test approval, an Instagram package, and TikTok refused (409). No console errors.
- First attempt timing was contaminated by an orphaned worker started by an earlier harness (select 1747 s vs 786 s clean); the harness now kills process trees.

### Bugs found only by running the real thing (all fixed, test first)
`clipcore` not importable in the worker process (headline jobs failed); production clips had no export platform; a clip with no version yet crashed Today/Review (500); `change.source_range` failed for a clip starting at the episode start; interpreter regressions (publish topic, caption font, trim+move on the same side); **concurrent start-up migrations (API and worker) raced and left the owner database half-migrated at revision 0003** - found when restarting the owner instance; fixed with an OS file lock and an idempotent migration (`tests/test_migrations.py`). The owner database was backed up first (`app/data/backup-2026-12-14/`) and migrated cleanly to 0004 with the owner's approvals intact.

### Not demonstrated
- A real render for any campaign other than Serhant.
- Production yield sufficient for a pilot (see above).
- Public-page parsing against more than one live page (one request exercised).
- Owner active time (the 90/10 target is not instrumented).
