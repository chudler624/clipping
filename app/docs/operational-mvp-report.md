# Operational MVP: consolidated report (2026-12-14)

Branch `app-operational-mvp` (local only, never pushed), from `app-foundation` @ `149239d`. Detailed evidence: [operational-mvp-checklist.md](operational-mvp-checklist.md). Cost: $0. Nothing was uploaded, published, submitted, joined, approved on the owner's behalf, or pushed; no campaign owner was contacted; the one public-page request was owner-triggered in a test.

## 1. Verdict first

**This is not yet an operational MVP for finding clips automatically.** The app can now carry a campaign from intake to a paid payout record, and it can launch the real engine on authorised footage and receive clips in Review. But the first real production run on the Serhant episode produced **zero clips** (strict planner accepted 0 of 20 candidates; originally 1 of 30). The clips the owner is reviewing came from a near-miss path that is not wired in. Everything after "clips exist" works and is verified; the weak link is yield at the "AI discovers moments" step.

## 2. Repository assessment (start of this work)
Milestone 0 and the Review Studio existed: import of 10 v35 clips, versioned review, revisions through a closed list of patterns, approvals bound to file hashes, jobs and a worker. Missing: campaign workspace, source registration, production launch, headline alternatives, packages, publication tracking, money.

## 3. The five owner-reported defects
| # | Defect | Root cause | Fix | Verification |
|---|---|---|---|---|
| 1 | Revisions fail ("trim .25 seconds at the end", "make a better headline") | Closed pattern list, no fractional-second parsing, creative requests unsupported | Interpreter 2.0: deterministic rules, local model for residual clauses, validated operations, multi-operation, partial proceed, typed failures with suggestions; exact frame-quantised trims (0.25 s shown as 0.2667 s, never silently rounded) | Unit tests + gold 48/48 + real render + browser A1 (39.03 -> 38.77 s) |
| 2 | Weak headlines, want three | One headline from the engine | Headline Intelligence: three distinct approaches, grounded in the transcript, readability and clickbait checks, AI pick, Headline Studio, only the chosen option is rendered | Tests, browser A2, real model sets |
| 3 | Campaign URL not clickable | No field | `Campaign.url`, validated, new tab, `rel=noopener` | Tests, browser A3 |
| 4 | Library lacks reviewed/approved clips | Stub list | Library over the same records: statuses, thumbnails, playback, filters, all versions | Tests, browser A4, restart E |
| 5 | Cannot start a new campaign | No intake or production | Intake (link / pasted brief / by hand), requirement versions with provenance, source authorisation, production orchestration | Tests, browser B, real run C |

## 4. Headline Intelligence
Project-local skill `skills/headline-intelligence`; default `gpt-oss:20b` (25-65 s per set), fallback `qwen3.5:9b`. Five candidates are proposed, deterministic checks reject unsupported, ungrounded, invented-quote, clickbait or unreadable ones, and three distinct approaches are shown with grounding, line-fit warnings and an AI pick. The eval on 8 real clips is qualitative only; **no virality or performance claim** is made. Headlines are proposed, selected, rendered, approved: choosing renders only that option; nothing is auto-approved.

## 5. Campaign intake
Link import is one owner-triggered GET to a public `/c/campaigns/<uuid>` page (robots.txt permits it): HTTPS, host allow-list, redirects revalidated, 1 MB / 10 s limits, no private networks, no cookies or login, text treated as untrusted. Fallbacks: pasted brief or manual entry. Each requirement has provenance (public listing, extracted, owner confirmed, owner preference, unknown); a refresh never overwrites confirmed values; requirement versions are immutable and flag affected packages. Exercised for real once (refresh in the browser run).

## 6. Production orchestration
Campaign workspace: requirements, sources, production. Start production appears only when it can work; otherwise the exact missing list. Sources need a written owner authorisation. One GPU job at a time; stages prepare -> select -> plan -> import -> render with honest elapsed time (no fake percentages); cancel; duplicate prevention; reuse of the cached Serhant transcript (documented in the run). Clips arrive in Review/Library unapproved with three headline options. Real-engine facts are in section 8.

## 7. Ready to post and money
Packages pinned to the exact approved file hash, platform export, handle, caption and requirement version; TikTok/YouTube refused where no export exists; duplicates refused. Manual lifecycle Ready -> Posted -> Submitted -> Accepted / Rejected -> Paid with audited corrections; the submission countdown appears only from a confirmed window (Serhant has none confirmed, so it says so). Money keeps public views, eligible views, estimates, approvals and settled amounts apart; unknown is not zero; test approvals are excluded; CSV is formula-injection-safe. Feedback capture is in place (no behaviour change).

## 8. Verification summary
- Suites: app 401, project 459, fork 469 + 1 skipped; gold 48/48 (rules); baseline files unchanged; fork HEAD equals baseline.
- Browser workflows A, B, D, E pass on isolated data with real renders; laptop resolutions and console errors clean.
- Production C (real engine, UI-started, labelled integration test): UI gating, authorisation and duplicate prevention pass; select 786 s; plan 2796 s; **0 clips**, shown with reasons. Continuation of the one accepted original-plan moment through register -> render -> verify -> headlines -> Library -> package: pass.
- Bugs found only by real runs, all fixed test-first: worker could not import `clipcore`; production clips had no export platform; version-less clip crashed Today; source-range check at episode start; three interpreter regressions; concurrent start-up migrations left the owner DB half-migrated (found when restarting the owner instance; fixed with a file lock and idempotent migration; DB backed up first, owner's approvals intact: 5 clips approved, 1 deferred).
- Not verified: a campaign other than Serhant rendered for real; local-model interpreter gold re-run; owner active time.

## 9. Operating the app
```
cd C:\dev\clipping-biz\app
.\.venv\Scripts\python.exe -m backend.run        # API + UI on http://127.0.0.1:8765 and the worker; opens the browser signed in
```
Rebuild the UI after frontend edits: `cd frontend; npm run build`. Data lives in `app/data` (git-ignored). Back it up by copying `clipops.sqlite3*` and `versions/` while the app is stopped.

## 10. Project status
Local-first, 127.0.0.1 only, $0 incremental spend. The 90/10 AI/human split is a design target, not a measurement. Only received money counts as realised; there is none yet.

## 11. Smallest sequence for a real Serhant pilot
1. Review and approve the 10 existing v35 clips in the app (the owner has begun: 5 approved, 1 deferred).
2. Confirm the submission window and handle in the campaign requirements; prepare Instagram packages for approved versions.
3. Post by hand, record the post link, submit by hand inside the window, record outcomes and payouts.
4. In parallel, decide how to raise production yield: wire the near-miss/review-policy planning path into the production stage (accept lower-confidence moments for owner review) rather than the strict gate that accepted 1/30. This is the one engineering item that stands between this app and "AI discovers moments".
