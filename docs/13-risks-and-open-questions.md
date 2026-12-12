# 13 — Risks, Open Questions & Decisions Requiring Approval

> Revised after the Stage D adversarial review and the Stage F fact-checks; decisions resolved by the owner (Revision 2, 2026-12-11).

## 1. Decisions: final status (owner, 2026-12-11)

| # | Decision | Status | Binding conditions |
|---|---|---|---|
| D1 | Market-first strategy, commercial baseline, parallel PoC, checkpoints at day 14 / 28 / ~45 | **Approved, modified** | E3 never waits for the PoC; commercial (A) and technical (B) verdicts are separate ([09](09-benchmarking-strategy.md)) |
| D2 | Retainer / Presto offer | **Approved, reduced** | Prepare the offer, pricing, prospect criteria, templates, sample bar and time estimates only (plan Task 11). **No contact** without approval. The 20-pitch / 5-client targets are deferred until credible samples exist. Retainer economics tracked separately |
| D3 | Clipsmith spike | **Approved** (to run in the Sonnet session) | ≤ 4 h; pinned commit verified; licenses reviewed; not a plugin; no `setup_env.py`; isolated venv. On failure: document, recommend the simplest fallback, no rescue hours without approval |
| D4 | Spending | **Approved within a $50 total cap** | Verify pricing, limits, commercial rights and renewal terms first. Prepaid Anthropic credits ($10, auto-reload off) plus an app-level `Budget` guard; $25 is a maximum, not a target. No metered creative services. No purchases or connections until the owner does or authorizes them |
| D5 | Spike installations | **Approved** | `uv` (official), Python 3.12, pinned reviewed deps, CUDA/cuDNN runtime wheels, models after license check. Record all versions and machine changes. Nothing else |
| D6 | Relocation + first commit | **Done** | Copied to `C:\dev\clipping-biz`, verified identical (88 files, SHA-256); secret scan clean; commit `2a8bd42`; no remote. Original OneDrive copy left until the owner confirms deletion |
| D7 | Niche | **Approved, conditional** | Business / technology / AI / entrepreneurship podcasts; exclude finance, investing and restricted categories; the survey gate must pass before accounts. If it fails, alternatives are proposed first |
| D8 | YouTube Data API | **Deferred** | — |
| D9 | Disclosure standard | **Approved** | Verify against each actual brief and platform at first post; campaign authorization doesn't imply platform originality, copyright or promotional compliance |
| D10 | Manual publishing and submission | **Approved** | **Preparation is automated where practical** (publication packages, captions/hashtags/disclosure, campaign ids, authorization records, queues), via the Tier-S rule (ADR-020) |
| D11 | Validation intensity | **Modified** | 2 edits/day. Operating-time targets: days 1–7 60–75 min; 8–14 45–60; 15–28 30–45; 29–45 15–30 (targets, not assumptions). Time logged by activity; machine time logged separately. See the feasibility note below |
| D12 | Paid critique | **Deferred** | Reconsider only if evaluation shows external judgment would resolve a key uncertainty |
| D13 | Identity | **Resolved** | Georgia, USA (US tax: self-employment income; keep records; Whop/Content Rewards tax forms per their terms). New dedicated accounts under an independent brand, proposed after the survey |

**D11 feasibility note (challenge):**
- At 2 edits/day posted manually to up to 3 platforms, publication + submission alone take ≈ 20–30 min/day even
  with publication packages (≈ 3–4 min per post).
- So the **15–30 min target for days 29–45 is reachable only if** (a) posting drops to the 1–2 platforms that
  performed at G2a, or (b) briefs forbid cross-posting anyway.
- Dropping below 2 edits/day would starve G2a/G2b of data.
- Recommendation: keep 2 edits/day and, at G2a, cut platforms rather than edits if time exceeds the target. This is
  reported, not silently absorbed.

| D14 | **Benchmark size** ([09](09-benchmarking-strategy.md) "Power and episode count") | **Resolved 2026-12-12 (owner):** 3-episode *exploratory* pilot; never presented as formal validation; expansion criteria pre-registered in [16](16-pilot-readiness.md); any follow-up is a separate confirmatory run on 6 new episodes | Changes rating time and the number of authorized episodes needed |
| D15 | **Niche availability gate (2026-12-12):** the single written gate failed for business/tech/AI podcasts (0 confirmed, [15](15-campaign-survey-2026-12-12.md)) | **Resolved 2026-12-12 (owner):** replaced by Gate A (technical pilot) and Gate B (commercial sustainability, provisional) in [18](18-gates-marketplaces-niches.md) §1. Gate A is checked once the owner supplies locked briefs; Gate B stays undecided and unverified for sustainable availability and payout reliability | Determines whether accounts are created and which episodes the pilot uses |
| D16 | **Pilot selection methodology (2026-12-12):** keep 5-order voting or switch to independent evaluation | **Resolved (owner):** 5-order voting is the default for arms C, D, E; independent evaluation stays implemented but experimental and is not integrated; methodology frozen in [16](16-pilot-readiness.md) §2b before any rating | Human ratings, not stability, decide further architecture |
| D17 | **Niche and marketplace (2026-12-12):** primary niche business/entrepreneurship/personal-development interviews, secondary tech/AI interviews; Content Rewards is the initial marketplace | **Resolved (owner):** no further marketplace research or integrations; sustainable availability and payout reliability remain unverified | Scopes the brief review and episode choice |
| D18 | **Development freeze and expenses (2026-12-12):** no features/algorithms/infrastructure unless a blocker stops the approved experiment; $50 cap stays; OpusClip and Anthropic credits acceptable in principle but **no purchase or paid request until eligibility and authorized footage are confirmed and the owner explicitly approves** | **Resolved (owner)** | Spending guards unchanged |
| D19 | **Brand:** Offsite Notes provisional | **Open until** trademark and platform-handle checks are done by the owner; do not finalize or register | Account creation |

**Owner actions still open:** Phase 0 steps 0.2–0.7 in [11](11-mvp-implementation-plan.md) (survey, brand pick,
pricing check, purchases, accounts, campaign joins, proven-moment lines). Also: confirm deletion of the OneDrive
copy; find ≥ 1 non-owner rater for E1.

## 2. Risk register

Likelihood and impact: **H**igh / **M**edium / **L**ow.

| # | Risk | L | I | Mitigation | Trigger |
|---|---|---|---|---|---|
| R1 | **New-account posts don't clear payout minimums** (median new post ≈ 500–1,400 views vs ≈ 2,000 minimum) | H | H | Measure from day 1; fresh campaigns; ramp; **positive-control arm** separates distribution from selection | Day-14 early-warning rule |
| R2 | **Originality suppression of clip accounts** (YouTube Oct 2026, Instagram Apr 2026, TikTok) | M–H | H | **Editorial transformation features** (context card, setup→payoff, series framing, per-platform variants), not effects; consistent niche identity; track % non-followers and Shorts-feed share | Non-follower reach collapsing; any originality flag |
| R3 | **Budgets drain within days; ≈ 50–615 competing clippers per podcast campaign** | H | M | Join only < 72 h old or > 50% budget left; re-check before submission; stress scenario in [10](10-financial-model.md) | Budget-exhausted approvals paying $0 |
| R4 | **Payout delays, clawbacks, fraud flags, non-appealable rejections** | M | M | Count only received money; settlement test (≤ 17 days); never buy engagement | Received < 80% of approved |
| R5 | **Single-marketplace dependence** (Content Rewards ≈ 83% of tracked campaigns) | M | H | Track B; watch Vyro/X | Fee/terms change; supply drop |
| R6 | **LLM ranking no better than random** | H | M | LLM as gatekeeper; E1 pipeline-vs-random test; keep OpusClip picks if E1 fails | E1 Must bar fails twice |
| R7 | **Clipsmith fails or is immature** (3 weeks old, 1 maintainer, 34 open issues, never executed by us) | M | M (low for the business test) | ≤ 4 h spike with pass criteria; market test doesn't depend on it; fallback stays OpusClip | Spike fails |
| R8 | **CTranslate2 on Blackwell under Windows** | M | M | 60 s smoke test inside the spike; fallbacks CPU int8 overnight or whisper.cpp | Smoke test fails |
| R9 | **Owner time exceeds the D11 targets** | M–H | H | Activity time log; publication packages (Tier-S); cut platforms at G2a, not edits | Rolling 7-day operating average above that week's target by > 15 min |
| R10 | **Compliance failure** (missing disclosure, misrepresentation, unauthorized footage) | L–M | H | Review checklist; critic truthfulness flag; campaign-linked sources only; ask-first rule for pitch samples | Any disclosure rejection or complaint |
| R11 | **Over-reading small samples** | H | M | Cohort-based gates; pre-registered decisions; descriptive reports until n ≥ 150 | Strategy changed on < 10 clips |
| R12 | **Opportunity cost**: retainers/SMB editing may pay 2–5× more per hour | M | M | Track B with targets; G2b comparison | Track B lands a pilot |
| R13 | **Cross-posting forbidden by many briefs** (cuts posts/day by ~⅔) | M | H | Phase 0 brief survey; no-cross-posting scenario modeled ($1–31/h) | Most surveyed briefs forbid it |
| R14 | **Platform restricted industries** (TikTok branded content: financial services restricted, some finance prohibited) | M | M | Exclude finance/investing campaigns from TikTok; check each brief's industry | Branded-content toggle refused |
| R15 | **Security**: running third-party code; secret leakage | L | H | Spike in an isolated venv; Clipsmith's Claude Code plugin files verified metadata-only (no hooks/MCP); don't install it as a plugin; pinned commit; keyring; spend caps; no browser cookies | Unexpected network calls; key alerts |
| R16 | **Windows operations** (OneDrive locks; sleep; overnight update restarts) | M | L (now) / M (Phase 3) | Move project (D6); power/update settings in Phase 3 | Failed overnight batches |
| R17 | **Model/API changes** | L | L | Versions recorded; API key for pipeline | Price/terms change |
| R18 | **Benchmark too small or biased** (≈ 15 clips per arm; heuristic pool ceiling; few raters) | H | M | Pre-registered comparisons; only B1 is formal; limitations reported; no weakening of the bar | CIs straddle 50% → "inconclusive", not "failed" |
| R19 | **gpt-oss too slow on 8 GB for unattended use** | M | M | B6 measured; shrink candidate context; report the GPU/CPU split | > 30 min per episode |

## 3. Open questions

| Question | Answered by |
|---|---|
| Share of our posts clearing minimums; approval rate; settlement reliability | E3 cohorts (G2a/G2b) |
| Distribution vs selection as the bottleneck | Positive-control arm + diagnostics (E3) |
| Do transformation features change non-follower reach? | E3 arm logging (directional only at this n) |
| Is cross-posting one edit to three platforms allowed by typical briefs? | Phase 0 brief survey |
| Does Clipsmith run here, at what quality? | Spike + E1/E2 |
| Instagram paid-partnership label mechanics vs the co-posting rule | In-app check before the first Instagram post |
| WeSpeaker ResNet34 and CED-tiny model licenses | Spike license check |
| Content Rewards fee (10% vs 7%), KYC, tax forms | Owner's dashboard; CPA |
| Local-model quality and speed on 8 GB | Phase 3 benchmark (optional overnight preview in PoC) |
| YouTube per-upload quota cost (1 vs ~100 units; pages conflict) | Immaterial until Phase 3 |
| Remotion license threshold | Only if Remotion is reconsidered |

**Resolved in Stage F:**
- Anthropic's OpenAI-compatible endpoint exists. It is limited but works with Clipsmith's plain requests, and an
  injected caller is preferred anyway.
- YouTube unverified-project uploads are no longer forced private.
- Content Rewards permits reading its public pages (no ToS ban; robots.txt allows).
- OpusClip commercial use needs a paid plan.
- TikTok restricts financial-services branded content.
- Clipsmith's plugin files contain no hooks or MCP servers.

## 4. Assumptions this plan depends on

1. Content Rewards' self-published data is roughly representative. If it overstates earnings, the economics are
   worse than modeled.
2. The owner can sustain the D11 operating-time targets (60–75 min/day falling to 15–30) for up to 45 days; deviations are reported.
3. Joining a campaign authorizes clipping its source, with evidence recorded per source.
4. One account per platform in one niche is enough to answer question 3 *for the default path*. A null result
   doesn't prove every niche fails; it does show a new entrant's default path doesn't pay.
