# 10 — Financial Model & Go/No-Go Criteria

> Inputs and sources: [research/A-business-economics.md](research/A-business-economics.md) §10 (58 sources). All
> scenario inputs are **assumptions anchored to sources**, not forecasts. Figures are pre-tax: clipping income is
> self-employment income and taxes are the clipper's responsibility (consult a CPA). Only **received** money counts
> as realized; for this model, "received" means settled to the Content Rewards balance and withdrawable.
> **Revised after the Stage D review:** realistic time budget, stress and no-cross-posting scenarios, all-in
> $/hour, cohort-based gates, and a payback rule for automation.

## 1. Costs

### Sunk (excluded from incremental profit)
Laptop, Claude subscription used for development, Ollama models, FFmpeg, disk.

### Incremental: Phase 0 + PoC + 45-day validation

| Item | Amount | Basis |
|---|---|---|
| OpusClip Starter, 1–2 months (commercial use requires a paid plan, verified Stage F) | $15–30 | E3 producer until the pipeline passes E1/E2 |
| Anthropic API (bake-off + pipeline selection) | ≤ $25 hard cap in Console | F §5 |
| Publishing tools, YouTube API, Content Rewards account, Python packages | $0 | Manual posting |
| Electricity | ≈ $1–2 | ASSUMPTION |
| **Total cash** | **≈ $41–57** | At the $50 limit. To stay under: cancel OpusClip after month 1 once the pipeline takes over, or cap the API at $20 |
| *Optional:* one-off critique of our clips by a working clipper | $50–150 | Reviewer suggestion; buys expert judgment the owner lacks. Exceeds the $50 budget, so it's owner decision **D12** |

### Recurring if the operation continues (per month)

| Item | Lean | With Phase 3 automation |
|---|---|---|
| Claude API | $5–25 | $10–50 |
| Commercial clipping tool | $0 (pipeline) | $0 |
| Audited scheduler (TikTok/IG) | $0 (manual) | $0–29 (prices unverified) |
| Content Rewards fee | 10% of earnings | 10% |
| Electricity, storage, optional hardware wear | $1–13 | $2–15 |
| **Fixed total** | **≈ $6–38** | **≈ $12–94** |

The scenario table below uses A's $30–60 cost assumption, which is conservative relative to the lean column.

## 2. Revenue model

```
Paid views per post = P(clears minimum) × avg views of qualifying posts (capped) × approval rate × budget-available factor
Gross    = posts/month × paid views per post ÷ 1000 × CPM
Received = Gross × 0.90 (10% fee), ~12–17 days after submission
Net      = Received − incremental costs
Net $/active hour = Net ÷ operations hours (review, posting, submission, campaign selection, metrics, admin, sales)
All-in $/hour     = Net ÷ (operations hours + development hours)
```

## 3. Realistic time budget (revised)

| Activity | Minutes/day |
|---|---|
| Campaign selection + reading briefs | 10–15 |
| Source download / pipeline runs (attended parts) | 5–10 |
| Review finalists (2–3 edits) | 10–15 |
| Manual posting (6–9 posts; account warm-up and identity upkeep) | 20–35 |
| Submissions (within 30 min of each post) | 6–10 |
| Metrics: weekly platform CSV exports + payout states (~3 min/day averaged) | 3–5 |
| Track B outreach (if approved) | 15–20 |
| **Total** | **≈ 70–110; modeled at 90** |

The earlier 40–70 min/day estimate left out briefs, downloads, Track B and warm-up. **At 90 min/day = 45 h/month,**
$500/month net is only **$11/h**. Minutes per day matter as much as views: the same $500 at 30 min/day is $33/h.
Automation's job (Phase 3) is to cut posting and metrics minutes, which are ~25–40 of the 90.

## 4. Scenarios (steady state ≈ month 2–3)

Base inputs from A §10c. $/h shown at **90 min/day** (realistic) and at the original 45–60.

| Scenario | Posts/day | P(clears min) | Avg views of qualifiers | Approval | Budget factor | CPM | Gross/mo | Net/mo | **$/h at 90 min** | $/h at 45–60 min |
|---|---|---|---|---|---|---|---|---|---|---|
| Pessimistic | 4 | 10% | 3,500 | 65% | 0.75 | $1.00 | $20 | −$12 | **−$0.3** | −$0.5 |
| Conservative | 6 | 25% | 6,800 | 80% | 0.80 | $1.25 | $245 | $180 | **$4.0 (Stop band)** | $8.0 |
| Moderate | 8 | 35% | 10,000 | 85% | 0.90 | $1.25 | $803 | $673 | **$15.0** | $22.4 |
| Optimistic | 10 | 45% | 20,000 | 90% | 0.90 | $1.50 | $3,281 | $2,892 | **$64.3** | $96.4 |

**Stress variants** (review I9: approval 50%, budget factor 0.5; podcast budgets have drained 68% in 4 days):

| Variant | Gross/mo | Net/mo | $/h at 90 min |
|---|---|---|---|
| Conservative, stressed | $96 | $46 | $1.0 |
| Moderate, stressed | $263 | $186 | $4.1 |

**No-cross-posting variants** (if briefs forbid posting one edit to all three platforms, posts/day = edits/day;
time drops to ~60 min/day):

| Variant | Posts/day | Net/mo | $/h at 60 min |
|---|---|---|---|
| Conservative | 2 | $33 | $1.1 |
| Moderate | 2.7 | $191 | $6.4 |
| Optimistic | 3.3 | $924 | $30.8 |

**Reading:**
- At a realistic time budget, **only the optimistic case clears the owner's $25/h** reservation rate. The moderate
  case lands at the "investigate" boundary.
- If briefs forbid cross-posting, even the moderate case is marginal.
- Whether cross-posting is allowed is the single biggest controllable assumption; it gets checked in the Phase 0
  brief survey.
- Calibration: the *conservative* case already beats the typical clipper, whose median is ≈ $24 per campaign by
  Content Rewards' own data. The *moderate* case needs ≈ 2,700 paid views per post, 2–5× a median new-account
  post's total views.

## 5. Break-even for $500/month net

| Quantity | Value |
|---|---|
| Gross needed | ≈ $589/month (($500 + $30) ÷ 0.9) |
| Paid views needed | ≈ 471,000/month at $1.25 CPM (≈ 0.9M tracked views at the realized $0.65) |
| Paid views per post | ≈ 2,600 at 180 posts/month; ≈ 1,960 at 240 |
| Approved earnings per post (all posts) | ≈ $3.27 at 180 posts; ≈ $2.45 at 240 |
| Paid clips needed at the typical approved-clip value ($8.26) | ≈ 71/month → 6.8 posts/day if 35% become paid; 9.5 if 25% |

## 6. Validation-period economics (honest expectation)

| Item | Estimate |
|---|---|
| Owner hours, days 0–45 | Phase 0 ~3–4 h + PoC 12–16 h + operations 45 days × ~1.5 h ≈ 68 h + Track B (inside the 1.5 h) → **≈ 85–90 h** |
| Owner hours if the day-14 early stop fires | ≈ 35–40 h |
| Realized cash by day 45 | Most likely **$0–200** (first payouts ~day 15–20; ramp in week 1) |
| All-in $/h during validation | **≈ $0–2/h by construction.** Validation buys information, not income |

## 7. Development investment recovery

At a reservation rate of $25/h (ASSUMPTION): PoC 12–16 h ≈ $300–400; Phase 3 automation 25–40 h ≈ $625–1,000.
At moderate steady state (90 → ~60 min/day after automation ≈ $22/h), the PoC is recovered in ~1 month and Phase 3
in ~1.5–2 months. At conservative, neither is recovered within a reasonable horizon.

## 8. Go / no-go criteria {#go--no-go-criteria}

### Gate G1: end of PoC (decides the *producer*, not the business)
E1 Must bar (win share vs random gated candidates, 95% CI > 50%) and E2 bars ([09](09-benchmarking-strategy.md)).
- **Pass:** switch E3 production to the pipeline.
- **Fail after one fix:** E3 continues on OpusClip.

### Day-14 early warning
Stop or change niche if < 10% of posts exceed 500 views on every platform **and** positive-control posts also have
median < 500 views (distribution failure).

### Gate G2a: day 28, cohort = posts submitted days 1–14

| Metric | GO | Investigate | NO-GO |
|---|---|---|---|
| Approved $ for the cohort (≈ 2 weeks of posting) | ≥ $120 | $50–120 | < $50 |
| Posts clearing the campaign minimum | ≥ 30% | 15–30% | < 15% |
| Approval rate (decided submissions only) | ≥ 75% | 50–75% | < 50% |
| Approved $ per operations hour (days 1–14) | ≥ $10 | $5–10 | < $5 |
| Account health | No flags | — | A flag drops **that platform**; flags on all three → NO-GO |
| Settlement | Payout received within 17 days of the first approved qualifying post | Late but by day 35 | None by day 35 |

**Overall G2a decision:**
- **NO-GO** if (approved $ is NO-GO **and** clearing rate is NO-GO), or all three platforms are flagged, or settlement
  is NO-GO.
- **GO** if no metric is NO-GO **and** approved $ is GO.
- Otherwise **INVESTIGATE**: continue with one named lever.

(Implemented and tested in [11](11-mvp-implementation-plan.md) Task 5.)

### Gate G2b: day ~45 (realized; posting continues until this gate)

Owner's bands, applied to **realized net $/operations hour** for cohorts days 15–28; all-in $/h reported alongside:

| Realized net $/hour | Decision |
|---|---|
| **< $5** | **Stop** paid clipping, or redesign (e.g., pivot to Track B) |
| **$5–15** | Investigate: continue only with a specific testable lever (niche, campaign timing, transformation arm that worked) or if Track B is weaker |
| **≥ $15** | Continue. **Each automation item is approved by the payback rule alone:** (minutes/day saved × 30 ÷ 60 × realized $/h) × 3 months ≥ build hours × $25. Example: saving 30 min/day at $15/h repays ≈ 27 h of build in 3 months |
| **≥ $25** | As above, plus consider a second niche |
| **> $40** | Investigate responsible scaling (more niches/accounts within platform rules; retainer clients) |

Also required for any GO: received ≥ 80% of approved for settled rounds (clawback / fraud-flag check).

### Track B targets and override {#track-b}
- **By day 30:** 20 podcast pitches sent, ≥ 3 replies, ≥ 1 pilot conversation. Ask 5 Presto Web Studio clients
  about 4–8 reels/month, aiming for ≥ 1 paid trial.
- **Override:** a signed pilot at ≥ $250/month justifies building the pipeline for client delivery regardless of
  the clipping result. Retainer work is far less algorithm-dependent and likely $40–100/h once landed (A §9).

### Scaling conditions (Phase 5)
- ≥ 4 consecutive weeks at ≥ $25/h realized.
- No account health flags.
- ≥ 5 fresh open-join campaigns/week in the niche.
- Each automation investment's payback < 3 months.

## 9. Alternative business comparison (for the decision at G2b)

| Model | Est. net $/active h once running | Algorithm dependence | Time to first revenue |
|---|---|---|---|
| Presto SMB short-form editing | $40–100 | Low | Weeks (warm leads) |
| Podcast clipping retainer | $50–70 | Low | 1–2 months (sales) |
| Paid clipping (this model, realistic time) | −$0.3 to $15 (pessimistic→moderate); $64 optimistic | Very high | ~2–3 weeks (first settlement) |

Figures INFERRED from public price listings (A §9); none audited.
