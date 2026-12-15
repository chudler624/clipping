# Story Edit: numbered 1-46 status and evidence checklist

Brief: "Professional Editing Intelligence, Asset Library, Trending Audio and Ranked Review" (46 sections, owner-approved; original text kept at `C:\Users\chudl\AppData\Local\Temp\clipping-biz-story-edit-85ee5413-4f7c-4d5f-a2bb-31e6d2ce4e37.md`).
Branch `app-story-edit` (local only; started from `app-operational-mvp` @ `67a9b4b`). Canonical repo: `C:\dev\clipping-biz` (never the OneDrive copy). The stage log is `checklist.md`; this file is the per-section ledger.

Status words: **DONE** (built and verified as stated), **DONE-LIMITED** (built; a named limit applies), **PARTIAL**, **NOT DONE**, **N/A** (cannot be done under the brief's own restrictions). Evidence labels: VERIFIED (command, test, measurement, browser), INFERRED, ASSUMPTION, UNKNOWN. "Browser" means a real Chromium (Playwright) against a running instance.

| # | Section | Status | Evidence / honest note |
|---|---|---|---|
| 1 | Assignment | DONE | Staged A-G; owner instance :8765 now runs it (`owner-delivery-report.md`, `final-report.md`). |
| 2 | Repository assessment and preservation | DONE | `stage-a-baseline.md`; original MP4 hashes and 7 approvals compared before/after every owner-instance step (`app/data-backups/*snapshot*.json`; identical). |
| 3 | Professional editing references (Momentrix, Voice Tap) | N/A-LIMITED | Both Shorts could not be played from this environment and ripping is forbidden: only page titles were obtained. **No observation of either reference was made**; limitation documented (`stage-a-baseline.md`). Technique design rests on the brief's own description (ASSUMPTION). |
| 4 | Professional editing intelligence | DONE-LIMITED | `editors-guide.md`, `app/story/technique_catalog.json` principles; derived from the brief and from measured renders, not from the unobserved references. |
| 5 | Reusable technique catalog | DONE | `app/story/technique_catalog.json` (versioned; status per technique; evidence only for render-proven). Copy in `docs/story-edit/`. API `GET /api/story/catalog`. |
| 6 | Initial editing repertoire | DONE-LIMITED | 16 techniques cataloged; render-proven: emphasis push-in, gradual push-in, stat chip, tighten dead air, ducked music bed, sound accent, wide view (after r2 proof, see 13/Stage G). Others are `renderer_supported`/`cataloged`/`experimental` and the planner cannot choose the last two. |
| 7 | Editorial planning and Story Edit mode | DONE | Planner job (local model) + operator plans; Story tab; **Story Edit selectable when production starts (section 33)**. |
| 8 | Structured Story Edit plans | DONE | Plan JSON: quote-grounded edits, times, params, rationale, confidence, dropped list, validation, preference version; insert-only `story_plan` table. |
| 9 | Trending Instagram audio research | DONE | `research/meta-reels-audio-2026-12-14.md` (Meta documentation only; no private endpoints; no account connection). |
| 10 | Manual trend-reference workflow | DONE | Trend references in the Asset Library; attach to a posting package (Stage C browser 11/11). Reference-only: cannot become a renderable asset without separately authorized local media (tested). |
| 11 | Platform-native audio handoff | DONE | Ready to Post shows baked-in audio info, platform-native reference, clearance and manual audio confirmation (Stage C). |
| 12 | Reusable asset library | DONE | Asset Library workspace: search/filter, previews, rights and clearance panels; 21 preview-only assets on :8765. |
| 13 | Asset provenance and rights | DONE | blocked / local_preview_only / publication_ok; per-campaign clearance; sha256; restrictions; render-time rights check; `audio.assets_cleared` package check. |
| 14 | Initial music collection | DONE-LIMITED | 7 tracks (3 CC0 + 4 original beds), all experimental, none cleared for a campaign; **none listened to by the assistant**. |
| 15 | Initial sound-effect collection | DONE-LIMITED | 11 synthesised SFX, measured not listened to; all experimental. |
| 16 | Audio mixing intelligence | DONE-LIMITED | Dialogue-first mix (revision 2): measured ~18-19 dB under speech, ~7-8 dB in pauses, ducking ~10-12 dB, -14.4/-14.5 LUFS, TP -1.1/-1.4 dBTP. Measurements are not a listening test; whether the bed is loud enough is **UNVERIFIED until the owner listens**. |
| 17 | Human Story Edit controls | DONE | Stage E: per-edit buttons (remove, move, duration, framing intensity, replace/remove music, level, effects, ending clean), free-text revisions mapped to validated operations, preview vs create, render as new version. Browser 8/8 + restart 2/2 (`app/e2e/stage-e-flow.cjs`). Unmappable requests are listed back and never claimed as applied. |
| 18 | Headline intelligence | DONE | Three options per clip (existing Headlines tab); "Generate a better headline" routes to it. |
| 19 | Visual and factual safeguards | DONE | Figure-vs-quote check; placement measured against faces; **post-render frame verification** of the version's own frames (a chip on a face is flagged; a cutaway that did not reach the picture is flagged); borrowed speaking shots/reactions withdrawn. |
| 20 | Immutable versions and approvals | DONE | Insert-only versions/plans/assessments; every Story render a NEW version; no inherited approval; 0 approvals on all new versions (checked). |
| 21 | Learning from owner feedback | DONE | Signals insert-only; a proposal appears only when the same change recurs on 2 different clips; nothing applies until the owner confirms a scope (global / campaign / content category / editorial preset); preference version recorded on each plan and render job; no other "learning" is claimed. |
| 22 | Initial Story Edit proof (P03 + contrasting clip) | DONE | P03 (property tour) and P05 (regret advice): v2/v3 (Stage D) and revision 2 (this work). |
| 23 | Controlled comparison A/B/C | DONE | Clean / pictures / pictures+audio for P03 and P05, playable in Review (paths in `final-report.md` item 15). |
| 24 | Editorial quality scoring (rubric 100: hook 20, payoff 25, pacing 15, headline/caption 15, framing/visual 15, audio 10) | DONE | `app/backend/scoring.py`; versioned rubric; criterion evidence; no effect-count bonus. |
| 25 | Scoring evidence and uncertainty | DONE | Coverage, provisional labels, quotes verified, `_motivated` needs frame-verified edits, `_mix` uses the measured balance. |
| 26 | Separate editorial quality from mandatory checks | DONE | Mandatory/advisory checks independent of the score; blocked clips stay visible and cannot be ready to post. |
| 27 | Version-specific assessments | DONE | One assessment row per version, insert-only; new versions scored on their own frames; history preserved. |
| 28 | Ranked Review queue | DONE | Highest score first; unscored and blocked remain visible; browser-verified on :8765 before/after restart. |
| 29 | Calibration against owner decisions | DONE-LIMITED | `calibration-report.md`: 7 owner decisions only; disagreements listed; no claim of predictive validity. |
| 30 | Investigate the discovery gap | DONE | `discovery-investigation.md` (evidence table of all 20 candidates; root cause: every cut the rule planner accepted was vetoed on subjective reviewer objections; 2 truncation failures; none a rights/factual/campaign rule). |
| 31 | Connect the near-miss workflow | DONE | `engine_adapter/near_miss.py` uses the project's own `clipcore.review_policy`: mandatory defects (headline not grounded, starts mid-sentence, ends on a question) keep a cut out; subjective objections become advisory flags in the reviewer's words; deduped; capped; no quota. Re-triage of the real 0-of-20 run: 11 distinct flagged cuts, 2 fix_required, 2 infrastructure truncations (`near-miss-retriage-run_0f401c2dd6.json`). |
| 32 | Prove genuine discovery | PENDING | Fresh run `run_3d77d3fca8` on isolated `app/data-e2e-discovery`; result recorded in `final-report.md` (items 19-20). Transcript reuse is disclosed; reused cuts are never presented as discovery. |
| 33 | Integrate editorial intelligence into production | DONE (unit-tested; one real chain pending) | Clean Edit vs Story Edit and permitted treatments chosen at production start; chain clean render -> story plan -> permitted-variant render as a NEW version; run view shows per-clip Story state; empty plan says so. Real-model chain proof: see final report. |
| 34 | Application design | DONE | Existing Cutting Room design preserved; new controls inside Review (Story tab), Campaign workspace (Production card), Asset Library, Ready to Post. |
| 35 | Stages A-G | A-F DONE, G see below | `checklist.md`. |
| 36 | Asset and rights acceptance tests | DONE | `tests/test_assets.py`; browser Stage C 11/11; Library O5/O6 on :8765. |
| 37 | Story Edit acceptance tests | DONE | `tests/test_story_edit.py` (55), `test_story_revise.py` (17), `test_story_verify.py`, fork `tests/test_story_edit.py` (54); real renders; Stage E browser. |
| 38 | Scoring and ranked queue acceptance tests | DONE | `tests/test_scoring.py`, `test_assessments.py`, `test_api_assessments.py`; browser O1/O2/O7 and R1/R2/R7. |
| 39 | Discovery acceptance tests | PENDING | `tests/test_near_miss.py` (9) against the real run's plan; production tests (3 near-miss); fresh real run pending. |
| 40 | Browser acceptance tests | DONE for E and C; r2 on :8765 PENDING | see `final-report.md` item 23. |
| 41 | Actual media verification | PENDING for r2 on :8765 | `e2e/owner_r2_verify.py` (hash triple, 206, full decode, frame sheets, score, frame check). Stage D media verification in `app/e2e/story-media-verification.json`. |
| 42 | Regression testing and data preservation | PENDING final run | counts in `final-report.md`. |
| 43 | Cost and authorization restrictions | DONE | $0 spent; no uploads, posts, submissions, pushes, ripping, private endpoints, paid models; local models only. |
| 44 | Scope management | DONE | This ledger + `checklist.md` + local commits; continuation instructions in `final-report.md`. |
| 45 | Required deliverables | PENDING final | catalog + guide, asset library, Story Edit, scoring, discovery, verification evidence (see `final-report.md`). |
| 46 | Final implementation report | PENDING | `app/docs/story-edit/final-report.md` (30 items). |
