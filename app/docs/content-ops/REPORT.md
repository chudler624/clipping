# Content operations milestone: completion report (2026-12-15)

Branch `app-content-ops` (local only, from `app-story-edit` @ `7bfbc16`). Nothing was pushed, posted, submitted, joined or purchased. Incremental cost: **$0**.
Evidence labels: VERIFIED (command or browser run), INFERRED, UNKNOWN.

## 1. What works now

**Ready to post (Part One)**
- *Review Studio → "Prepare for posting"* appears only after an exact version is approved. It offers Instagram / TikTok / YouTube; a platform with no export of that exact file is shown as unavailable **with the reason** (today only Instagram files exist).
- A package pins the clip, version, file sha256, approval, campaign, requirements version, platform, handle, caption, credits and disclosure plan. It is insert-only; a second package for the same clip/platform/handle needs an explicit "additional publication" with a reason (audited).
- *Publish* workspace: status summary buttons, deadline banner, searchable queue with filter chips, inspector (video player, sha256, "Save the exact MP4", "Verify the file again", copy caption, copy posting instructions, campaign link, checks, history, corrections, withdraw), CSV export.
- Checks are split into **measured by the app** (hash, approval, format, gate, duration, engine QA, watermark, caption hashtags/credit/disclosure, audio, requirements current; audio/video sync is shown as *unknown*) and **checked by you** (source authorised, account eligible, watermark, caption, native paid-partnership setting, spoken disclosure…). Each has a state (passed / failed / owner-confirmed / unchecked / unknown / not applicable / requires attention). "It fails" and "Does not apply" need a note; a failed check blocks the handoff. A revoked approval now blocks it too (a gap I found and closed).
- Manual lifecycle: Ready → Posted → Submitted → Accepted | Rejected → Paid, plus Withdrawn. Rejected can be resubmitted by hand unless the campaign said no. All times are stored as UTC and shown local; corrections keep the old value in the history.
- Countdown: starts only from a **confirmed** submission window, from the time you say you posted; states unknown / running / due soon (≤ 10 min) / overdue / met / late. 30 minutes is never assumed. Draft preapproval is a separate requirement and never starts a countdown.
- Money: public views, verified eligible views, estimated, approved and received are separate fields. The estimator uses eligible views only, the confirmed per-platform rate (else the campaign rate), minimum views / minimum payout / cap, and flags "up to" rates and pay-by-country as assumptions. Only **received** money is realized. Hands-on minutes are per publication; Money shows funnel counts, acceptance rate (accepted ÷ decided) and received revenue per recorded hour (shown as "unknown" until minutes are recorded). Test approvals and withdrawn packages are excluded from totals.
- CSV: 43 columns (ids, hash, deadlines, timing status, amounts in cents and dollars, minutes, notes, references, test flag); cells starting `= + - @` are prefixed with an apostrophe.

**Campaign intake (Part Two)**
- Paste a Content Rewards campaign link → **one** guarded GET of the public page → a preview of what it states, every value unconfirmed (`public_listing`), unknowns left unknown. A link for a campaign already tracked makes **no request**. Manual add / pasted brief still work as the fallback, and an unreadable link still saves the campaign.
- New parser (`backend/listing.py`): organiser, heading, status, budget total/left, per-platform rate (with "up to" flagged as a ceiling), per-platform min/max payout, pay-by-country, launch, category, reference files. Written from a live capture; fixed a real bug it exposed (the old extractor read "Up to $1.25 per 1,000 views" as the **maximum payout**; the page's Max payout is $400).
- Every read, successful or failed, is stored as an observation (page text, parsed listing, diff). Refresh is owner-triggered, one request per click, no retry. It shows what changed on the page, which requirement values it updated, and which differ from values you confirmed (**yours are kept**). Your pasted brief is not overwritten.
- Surfaced: closed / paused / ended status, used-up or < 10 % budget, a failed last read, a read older than 3 days.
- Requirement changes create a new requirements version and mark unposted packages "needs revalidation"; nothing already posted is touched.
- Campaign workspace has a new activity card (clips, approvals real/test, packages, publications, received money, flagged packages, unknowns, read history).
- *Use the documented Content Rewards policy (30 min)*: saves `submission_window_minutes = 30` as owner-confirmed with `docs/content-ops/content-rewards-policy.md` as the named source; only offered for Content Rewards campaigns.

## 2. Verification (all local, isolated databases, `$0`)

| Check | Result |
|---|---|
| App suite | **804 passed** (baseline 698 at `7bfbc16`; +106 new) |
| Project suite | 459 passed (baseline 459) |
| Fork `C:\dev\clipsmith` | **unmodified** (`git status` clean); suite not re-run (baseline 523 passed, 1 skipped) |
| Browser, Ready to post (`app/e2e/content_ops_proof.py`) | 23/23 steps before and 6/6 after a real restart, no console errors |
| Browser, intake (`content_ops_proof.py intake`) | 13/13 before and 4/4 after a real restart, no console errors |
| Original MP4 | sha256 unchanged after both proofs |
| Migration 0011 rehearsal | on a copy of the owner's **real** pre-deploy backup (0010): integrity ok, 7 approvals and 22 version hashes identical, no publications changed |
| Live retrieval | robots.txt (200, `/c/campaigns/` not disallowed) and one page GET on 2026-12-15, both 200. The parser fixture is that capture. Browser proofs use a **local** fixture page, so they never contacted the marketplace |

Browser steps covered: campaigns list and link, duplicate paste, pasted brief and confirming one field, open clip, approve a **test** approval, prepare an Instagram package from Review, video plays, hash verify, copy caption/instructions, checks (failed-then-fixed), blocked posting, fake live link and test time, unknown window, confirmed window → running countdown → due soon → overdue banner, withdraw, submit, reject with reason, resubmit, accept, record money, minutes, views kept apart, Money page excludes test records, CSV, restart persistence, keyboard Tab order, 1366×768 / 1280×720 / 1024×768 without sideways scrolling, existing Review Studio still renders. Intake steps: preview, provenance, confirm, duplicate, unchanged refresh, changed/closed/exhausted page, conflict kept, failed read with no retry, unreadable link, policy helper, flagged package → revalidate, activity counts, request audit (6 requests, all to `contentrewards.com/c/campaigns/<id>`).
Screenshots (local, git-ignored): `app/e2e/shots-co-ready/`, `app/e2e/shots-co-intake/`. Reports: `app/e2e/co-*-report-*.json`.

Not shown in the browser: revenue per recorded hour and acceptance rate with real numbers. They need a **non-test** approval, which I must not create; they are covered by unit tests, and the browser proves test records are excluded.

## 3. Database and API changes
- Migration `0011` (idempotent, has a downgrade): publication columns (`final_caption`, `notes`, `submission_ref`, `submitted_url`, `evidence_notes`, `window_minutes`, `window_source`, `window_requirement_version_id`, `marketplace_ref`, `marketplace_feedback`, `resubmission`, `payment_ref`, `gross_cents`, `fee_cents`, `hands_on_minutes`), `posting_package.copy_number`, the ready-package unique index now includes `copy_number`, new table `campaign_observation`. All additive.
- New endpoints: `POST /api/packages/{id}/checks/{check}/set`, `PUT /api/packages/{id}/caption`, `GET /api/versions/{id}/platforms`, `GET /api/versions/{id}/package-preview`, `POST /api/publications/{id}/withdraw|minutes`, `GET|POST /api/publications/{id}/estimate`, `GET /api/campaigns/{id}/activity`, `POST /api/campaigns/{id}/standard-window`. `POST /api/campaigns/{id}/refresh` now returns `{ok, changes, requirement_changes, conflicts, health, observation_id}` and `ok:false` with a message on a failed read.
- New: `settings.frontend_dir` can be overridden with `CLIPOPS_FRONTEND_DIR` (used to test a new build without touching `frontend/dist`).

## 4. Things you should know (honest)
1. **The live database is already at migration 0011.** `app/data/clipops.sqlite3` reports 0011 and has the new columns/table. I did not knowingly run anything against it and could not find the command that did. Likely cause: the live app's worker (or any process started from this working tree) runs `upgrade()` at startup, and this tree is on branch `app-content-ops`. Checked read-only: integrity ok, 7 approvals unchanged, no packages or publications, new rows are your own recent intake and source work. The change is additive, so the running 8765 code keeps working. A pre-0011 backup exists: `app/data/data-before-exact-track-20261215.sqlite3`.
   Related: the live instance spawns code from the same working tree, so **switching branches in `C:\dev\clipping-biz` changes what its worker loads**. Prefer a separate worktree for experiments.
2. The 30-minute window is **owner-stated, not verified**: the Serhant public page states no submission window, and I have no Content Rewards policy URL (UNKNOWN). It is applied only when you press the helper.
3. The parser was written from one page capture. On the stored TJR page it reads organiser, heading, status and budget but not per-platform rates (different layout): those stay unknown. If a layout changes, fields go missing; they are never guessed.
4. Serhant's page showed budget left **$924.96** (your stored value was $1,661.02 read 2026-12-13): a natural change, surfaced by refresh.
5. Minimum views and clip length are **not on the Serhant page**: still unknown until you read the brief and confirm them. Reference files (4) are visible only after joining; the app does not join.
6. Only Instagram exports exist; TikTok/YouTube variants are not rendered (unchanged scope).
7. The old `app/e2e/ops_proof.py` publish steps target the previous Publish UI and were not updated; `content_ops_proof.py` supersedes them.
8. Packages already made are never edited; a requirements change flags them and you revalidate by hand.

## 5. Operating it
- Try it now (no effect on your data): an **isolated demo instance** is running on `http://127.0.0.1:8777` with test records, opened in your default browser (worker pid 36400, server pid 48304; stop with `taskkill /T /F /PID 36400` and `48304`). It reads the real marketplace only when you press "Read the public page".
- Re-run the proofs: `app/.venv/Scripts/python.exe app/e2e/content_ops_proof.py` and `... content_ops_proof.py intake` (each starts and stops only its own processes, on port 8777, data `app/data-e2e-co`).
- Put it on your live instance (your decision; not done): stop 8765, copy `app/data/clipops.sqlite3` (+ `-wal`) to a dated backup, rebuild the UI (`cd app/frontend && npm run build`), start it, confirm `/api/health`, and compare approvals and file hashes. Since the DB is already at 0011 this is mainly the UI build and restart.

## 6. Smallest real Serhant pilot (one clip, by hand)
1. Open Campaigns → Serhant → **Read the public page** (one request). Confirm only what you checked on the page: rate, max/min payout, per-platform rates. Note the pay-by-country rule.
2. Read the campaign brief yourself; confirm minimum views, clip length, and the submission window (or use the 30-min helper if you accept it as the policy).
3. Review → open one clip you have **really** approved → **Prepare for posting** → Instagram → your handle.
4. In Publish, work through "Checked by you", watch the exact MP4, **Verify the file again**, copy the caption, and post by hand with Instagram's paid-partnership setting.
5. Paste the live link and the real posting time (**I posted it**). The countdown starts only if the window is confirmed.
6. Submit on Content Rewards yourself within the window; record **I submitted it** with the reference.
7. When the campaign decides, record accepted/rejected with the reason; record verified eligible views and the approved amount if shown.
8. Record money only when it has settled; then enter hands-on minutes. Money shows received revenue per recorded hour.
Stop after one clip and read the Money page before doing more.

## 7. Recommended next milestone
Run the pilot above, then fix whatever it exposes. After that, TikTok/YouTube exports (the biggest platform gap) and entering the second real campaign's rates through the same intake.
