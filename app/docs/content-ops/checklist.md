# Content Operations milestone: baseline, reuse audit, checklist (2026-12-15)

## Starting state (verified)
- Repo `C:\dev\clipping-biz`, started on `app-story-edit` @ `7bfbc16` (the brief said `app-foundation` @ `149239d`: that is two milestones old). Working tree clean. New branch: `app-content-ops` (local only).
- Owner's live instance is running on 127.0.0.1:8765 (pid 63020) against `app/data`. **Not touched.** All verification uses isolated data dirs on other ports.
- Baseline suites before any change: app **698 passed** (95 s). Project and fork baselines: see below once recorded.

## What already exists (reused, not rebuilt)
Packages pinned to version/approval/hash/platform/handle/requirement version (`packages.py`); publication lifecycle ready→posted→submitted→accepted|rejected→paid with
audited corrections (`publications.py`); requirement versions with provenance (`requirements.py`); URL intake + one guarded public GET + pasted brief (`intake.py`);
ledger with null-vs-zero and test exclusion; CSV with formula guard; Publish/Money/Campaign pages; worker; engine adapter; approvals. Operational MVP report: `app/docs/operational-mvp-report.md`.

## Audit: gaps against the brief (what this milestone fixes)
| # | Gap | Where |
|---|---|---|
| G1 | Public-page extractor reads "Up to $1.25 per 1,000 views" as the **maximum payout** (live capture: max payout $400). Also reads no status, budget left, per-platform rates, pay-by-country | `intake.extract_fields` |
| G2 | No stored public observations, no diff between refreshes, no failed-refresh record, no stale/closed/exhausted surfacing | intake / campaigns |
| G3 | Posted: no final caption, notes, correctable time in the UI; Submitted: no reference/URL/evidence; Accepted: no date, eligible views, approved payout, reference; Rejected: no resubmission flag; Paid: no currency/reference/gross/fees | publications |
| G4 | Hands-on minutes not per publication; no revenue per recorded hour; no acceptance rate / funnel counts | money |
| G5 | No payout estimator from confirmed rules (thresholds, cap, platform-specific rate, assumptions) | new |
| G6 | Countdown has no "due soon"; window source/requirement version not stored; draft preapproval not represented separately | publications / requirements |
| G7 | Manual checks can only be "confirmed" (no failed / not applicable); a failed manual check does not block | packages |
| G8 | Duplicate rule has no explicit "additional publication" path; no caption edit with audit; no withdraw | packages |
| G9 | Prepare-for-posting is not in Review Studio; unavailable platforms are offered then refused instead of shown honestly | UI |
| G10 | Publish page is a flat list: no attention summary, search/filter; no copy-instructions / open-campaign actions | UI |
| G11 | CSV lacks campaign/clip/version ids, hash, deadline, timing status, minutes, notes, references | export |
| G12 | Today lacks ready-to-post, due-soon, overdue, campaigns-to-confirm, outstanding payouts; campaign page lacks activity (clips, packages, publications, payouts) | UI |

## Checkpoints
- [ ] A baseline + migration 0011
- [ ] B packages: platform options, manual fail/N/A, caption edit, additional publication, instructions, draft-preapproval row, Review Studio entry
- [ ] C publications: lifecycle detail fields, countdown, minutes, estimator, money, CSV, withdraw
- [ ] D browser workflow on isolated DB (22 steps) + restart persistence
- [ ] E intake: public-listing parser (live-capture fixture), observations, dedupe, manual fallback
- [ ] F refresh diff, stale/failed/closed/exhausted, requirement versioning, affected-package flags, campaign activity
- [ ] G final verification, regression suites, report
