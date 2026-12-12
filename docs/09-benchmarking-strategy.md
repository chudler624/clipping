# 09 — Benchmarking & Validation Strategy

> Builds on [research/B-content-intelligence.md](research/B-content-intelligence.md) §9–10 and
> [research/F-models-and-skills.md](research/F-models-and-skills.md) §8.
> **Revised after the Stage D adversarial review:** the market test no longer waits for the PoC; gates are
> evaluated by submission cohort; a positive-control arm and per-post diagnostics separate "bad selection" from
> "no distribution".

## Overview: three experiments, two of them in parallel

| Experiment | Question | Starts | Cost | Owner time |
|---|---|---|---|---|
| **E3. Market validation** (live, **decisive**) | Do our posts clear minimums, get approved and turn into **received** money at an acceptable $/active hour? | **Day 2–3 after approval**, with a commercial tool; **no custom code** | OpusClip Starter $15 (paid plan required for commercial use) | 60–90 min/day |
| **E1. Selection bake-off** (offline) | Are the pipeline's picks better than random gated candidates, and at least as good as the commercial tool's? | In parallel during week 1 (after the Clipsmith spike passes) | < $10 API | ~1 h rating |
| **E2. Production check** (offline) | Are pipeline renders clean and "would post as-is"? | With E1 | $0 | ~30 min |

E1/E2 decide only **which producer** feeds E3 (commercial tool vs pipeline). E3 decides whether the business is
worth continuing. A PoC failure doesn't stop E3.

## E3. Market validation (decisive)

### Pre-check (Phase 0, ~1–2 h, free)

Read 10–20 live briefs on the public Content Rewards discover pages. Allowed: robots.txt permits `/c/` and
`/articles`, and the clipper terms contain no scraping ban (verified in Stage F); reading is by hand or at low
frequency. For the candidate niche, log:
- Number of **fresh open-join campaigns in the last 7 days** (card ages are shown).
- CPM, minimum views, per-clip cap, remaining budget.
- Whether briefs **allow the same edit on TikTok, Shorts and Reels**.
- Follower / "no new fan pages" restrictions.
- Disclosure wording.

**Proceed with the niche only if ≥ 5 fresh open-join campaigns appeared in the last 7 days and most allow new
accounts.** Otherwise pick another niche. Avoid finance/investing: TikTok's branded-content policy restricts
financial services (verified Stage F).

### Design

| Element | Choice |
|---|---|
| Accounts | 1 new account each: TikTok, YouTube, Instagram Professional; **one consistent niche identity** (name, bio, avatar, pinned intro), e.g. "best moments from business & tech podcasts" |
| Ramp | Week 1: 1 → 2 → 3 edits/day; then 2–3 edits/day steady |
| Cross-posting | Each edit to every platform **the brief allows** (brief-by-brief; logged). If briefs forbid it, posts/day fall by ~⅔ (scenario in [10](10-financial-model.md)) |
| Campaigns | Content Rewards, open-join, < 72 h old or > 50% budget left; status re-checked before submission |
| Producer | OpusClip Starter from day 2–3; switch to the pipeline when E1/E2 pass (`producer` logged per post) |
| Positive control | ~15% of edits re-cut **moments the creator already proved** (their top Shorts, identified manually; cut from the authorized source) |
| Transformation arms | Rotate meaningful-edit features by rule (context card, setup→payoff multi-segment, series framing, per-platform hook variants; [07](07-video-production.md#transformation)) and log which were used |
| Duration | Posting **continues through G2b** (day ~45) unless an early-stop rule fires |
| Logging | One tracker row per post (columns in [11](11-mvp-implementation-plan.md)): campaign, platform, producer, arm, posted/submitted times, minutes spent, views at 7 d, cleared minimum, approval state + reason, queued/arriving/received $ |
| Diagnostics (from platform analytics CSV exports at 7 d; Clipsmith's `analytics.py` already parses YouTube/TikTok/Instagram exports) | Reach and % non-followers (IG/TikTok), traffic source / Shorts feed share and "viewed vs swiped away" (YouTube), average % viewed, impressions |
| Context | If the logged-in Content Rewards dashboard shows other clippers' views for the same campaign, record the campaign median |
| Track B (parallel) | See [10](10-financial-model.md#track-b) for targets; pitch samples only **after** a podcaster agrees (rule 1 in [08](08-compliance-and-security.md)) |

**Why 2–3 edits/day × up to 3 platforms (correcting an earlier rationale):** Buffer's 11.4M-post data shows the
**median** views per post stay flat as frequency rises while the **p90** grows (A §8). More volume buys more
lottery tickets without lowering the median. Volume therefore helps a tail-driven payout. The limits are spam and
originality risk and the owner's time, not per-post reach. That's why there's a ramp and a consistent identity.

### Decision schedule (cohort-based)

| Checkpoint | Evaluates | Rule |
|---|---|---|
| **Day 14: early warning** | All posts so far | **Distribution failure → stop or change niche** if < 10% of posts exceed 500 views on every platform **and** positive-control posts also have median < 500 views |
| **G2a, day 28** | **Cohort of posts submitted days 1–14** (all ≥ 14 days old: brand review window closed, ≥ 1 payout round) | Thresholds in [10](10-financial-model.md#go--no-go-criteria); account health judged **per platform** |
| **Settlement test** | First approved post that cleared its minimum | Payout received within **17 days** of that post's submission |
| **G2b, day ~45** | Cohorts days 1–28, settled | Realized net $/active hour bands; all-in $/h reported too |

### Interpreting results

| Positive control | Our picks | Diagnosis |
|---|---|---|
| Stalls (< 500 median) | Stall | **Distribution problem** (new accounts, originality suppression, niche). Selection work won't help; change niche/identity/edit style or stop |
| Performs | Stall | **Selection problem.** Improve selection or keep the commercial tool's picks |
| Performs | Perform | Economics question: is $/hour high enough? Go to G2b |
| Stalls | Perform | Unlikely; check for noise or campaign effects |

Low % non-followers plus a low Shorts-feed share points to originality suppression or distribution, not content.

### What E3 cannot tell us
Pattern-level effects below ~1.6–2×, posting-time effects, platform differences in view definitions, or anything
from a single viral clip (B §9). Week 1 is ramp/warm-up and is reported separately.

## E1. Selection bake-off (offline, PoC week)

**Inputs:** 2–3 authorized episodes from campaigns the owner has joined.

| Comparison | Design | Bar |
|---|---|---|
| **Pipeline vs random gated candidates** (Must) | Static HTML A/B page with shuffled labels; ≥ 30 *decided* pairs; raters = owner + 1–2 people from the target audience; 10% of pairs repeated | Win share = wins ÷ (wins + losses), **95% CI lower bound > 50%** |
| **Pipeline vs OpusClip** (switch decision) | Same page, same episodes | Switch E3 production to the pipeline if the CI includes or exceeds 50% *and* E2 passes |
| Hook-text truthfulness | Critic flags + owner check on all finalists | 0 misleading hooks among approved |
| Gate quality | Seeded bad candidates (intros, sponsor reads, context-dependent openers) | ≤ 5% wrongly passed |
| Timestamp validity | Script | ≥ 95% valid, no mid-word boundaries |
| Optional: recall of creator-chosen moments (Test A, manual) | Owner notes first lines of the creator's clips while watching | Clearly above random |

**Fix-once rule:** if the Must bar fails, revise gates and rubric text once (≤ 2 h) and re-rate. If it still fails,
E3 keeps the commercial tool's picks.

**Deferred** (doesn't affect the business decision; revisit after GO):
- The creator-Shorts ranking backtest (no compliant transcript source).
- An Opus reference judge.
- The full local-vs-Claude benchmark T1–T7.

**Optional in the PoC:** one overnight run of the same pipeline with gpt-oss:20b via `ai.base_url`, added to the
A/B page as a third arm (zero code, ~1 h of owner time). It gives a first look at local quality as the brief asked,
without delaying anything.

## E2. Production check

On the top 5 clips of 2 episodes:

| Metric | Bar |
|---|---|
| Deterministic QA pass on first render | ≥ 90% |
| Owner "would post as-is" | ≥ 70% |
| "Fixable with one revision" | ≥ 90% cumulative |
| Hard failures (crash, wrong aspect, missing audio/captions) | 0 after fixes |
| Render time per clip | ≤ 2 min |

## Local-model benchmark (Phase 3, only after GO)

Protocol (F §8):
- Tasks T1–T7 (sweep, scoring, pairwise, edit plan, brief extraction, captions, frame QA).
- One model at a time with `keep_alive: 0`; explicit `num_ctx` with a truncation guard; fixed seeds; n = 3.
- Pre-registered comparisons; CIs resampled by episode.
- Opus as reference judge only after it has been checked against blind human ratings.

It is deferred because Claude costs cents per episode and the benchmark doesn't affect the go/no-go question. It
becomes valuable once volume, privacy or offline operation matter.

## Reporting

`docs/09-results.md`, created during the PoC, records each comparison with CIs, the decisions it triggered, and
what was **not** concluded.
