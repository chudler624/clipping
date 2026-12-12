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

### Incremental: consolidated budget (D4; Revision 2; hard total cap $50)

| Item | Planned | Max (needs approval) | Control |
|---|---|---|---|
| OpusClip Starter, **monthly** (paid plan required for commercial use) | $15 | +$15 for month 2, only if G1-T fails | Verify price, credits, watermark, commercial terms and renewal before buying (Phase 0.4); cancellation reminder 3 days before renewal |
| Anthropic **prepaid credits**, auto-reload **off** | $10 | +$10 | Provider-side hard stop when credits run out; app-level `Budget(cap_usd=9.50)` refuses calls whose estimate would exceed it; every call logged with cost |
| Expected Sonnet use (arm E ≈ $0.11/episode × 3; evaluator scoring ≈ $0.40; production selection if switched ≈ $0.11/day × ~40) | ≈ $6–7 of the $10 | — | Measured in `runs/llm_calls.csv` |
| Sales tax on digital subscriptions (Georgia; UNKNOWN) | ≤ $3 margin | — | Check at checkout |
| Ollama, Clipsmith, Python packages, Content Rewards account, YouTube API (deferred) | $0 | — | — |
| Electricity (≈ 150 W; E1 batch ≈ 7 h + daily renders) | ≈ $1–2 | — | ASSUMPTION $0.15/kWh |
| Higgsfield, Seedance, ElevenLabs, other metered creative services; paid critique (D12) | **$0, not allowed** | — | — |
| **Total** | **≈ $26–30** | **$50 hard cap** | Any charge that would push past $50 requires explicit approval first |

**Charges that could breach the cap if unmanaged:**
- OpusClip defaulting to annual billing or auto-renewing;
- OpusClip overage/credit packs;
- Anthropic auto-reload (must stay off);
- taxes;
- a second OpusClip month plus extra credits together ($15 + $10).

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

## 3. Human time: targets, categories, and what they imply (D11; Revision 2)

**Owner targets for operating time (targets, not assumptions):**

| Days | Target/day | Feasibility at 2 edits/day |
|---|---|---|
| 1–7 | 60–75 min | Achievable: ≈ 40–55 min of operations (OpusClip, manual posting). One-off setup ≈ 3 h and technical evaluation ≈ 1.5–2 h come on top and are logged separately |
| 8–14 | 45–60 min | Achievable once briefs are familiar |
| 15–28 | 30–45 min | Needs publication packages (Tier-S) and the pipeline or OpusClip routine settled |
| 29–45 | 15–30 min | **Only if posting drops to the 1–2 best platforms after G2a** (publication + submission ≈ 3–4 min per post). Otherwise ≈ 30–35 min. Reported, not absorbed |

**Activity categories** (`time_log.csv`):
- *Operating:* campaign discovery, campaign evaluation, source acquisition, creative evaluation, video review,
  editing corrections, publication, submission, analytics, troubleshooting, maintenance.
- *Separate:* retainer, technical evaluation, development.

Machine processing time is logged in `runs/machine_log.csv` and costed as electricity. It is not human time, but
its reliability is tracked.

**Effect on the scenarios:** lower volume (2 edits/day ≈ 4–6 posts/day vs 6–10 modeled) and lower minutes push in
opposite directions on $/hour. The scenario table below (from A) is unchanged. Actual results replace it at G2a.

## 4. Scenarios (steady state ≈ month 2–3)

Base inputs from A §10c (Revision 1 modeling). $/h shown at **90 min/day** and at the original 45–60; the D11 targets (§3) replace these with measured hours at G2a.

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
| Owner hours, days 0–45 (Revision 2, at the D11 targets) | Operating ≈ 7 + 6 + 9 + 7–9 ≈ **29–31 h**; setup ≈ 3 h; technical evaluation (ratings) ≈ 1.5–2 h; supervising the Sonnet build ≈ 3–5 h → **≈ 37–41 h** (if targets are met; actuals are reported) |
| Owner hours if the day-14 early stop fires | ≈ 18–22 h |
| Realized cash by day 45 | Most likely **$0–200** (first payouts ~day 15–20; ramp in week 1) |
| All-in $/h during validation | **≈ $0–2/h by construction.** Validation buys information, not income |

## 7. Development investment recovery

At a reservation rate of $25/h (ASSUMPTION): PoC 12–16 h ≈ $300–400; Phase 3 automation 25–40 h ≈ $625–1,000.
At moderate steady state (90 → ~60 min/day after automation ≈ $22/h), the PoC is recovered in ~1 month and Phase 3
in ~1.5–2 months. At conservative, neither is recovered within a reasonable horizon.

## 8. Go / no-go criteria {#go--no-go-criteria}

### Gate G1-T: end of PoC (technical verdict; also decides the E3 *producer*)
Defined in [09](09-benchmarking-strategy.md):
- B1 (local + skills vs random) is the formal bar: 95% CI > 50%.
- B1′ (Sonnet + skills vs random) is the formal bar for the premium arm.
- B6 covers unattended local runtime; E2 covers editing and framing.
- The E3 producer switches only if B4 and E2 allow it. Otherwise E3 continues on OpusClip.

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

*Revision 2: outreach targets are deferred (D2). Until approval, Track B is preparation only (plan Task 11) and its hours and revenue are tracked separately.*

- **By day 30:** 20 podcast pitches sent, ≥ 3 replies, ≥ 1 pilot conversation. Ask 5 Presto Web Studio clients
  about 4–8 reels/month, aiming for ≥ 1 paid trial.
- **Override:** a signed pilot at ≥ $250/month justifies building the pipeline for client delivery regardless of
  the clipping result. Retainer work is far less algorithm-dependent and likely $40–100/h once landed (A §9).

### Scaling conditions (Phase 5)
- ≥ 4 consecutive weeks at ≥ $25/h realized.
- No account health flags.
- ≥ 5 fresh open-join campaigns/week in the niche.
- Each automation investment's payback < 3 months.

## 9. Measurement taxonomy and the two profitability views (Revision 2)

Kept separate in the tracker and report:
- **Views:** raw (platform counter), eligible (tracked by Content Rewards inside campaign rules and window), paid
  (qualified within caps and budget).
- **Money:** approved-but-unsettled (`arriving`) vs **received**.
- **Submissions:** rejected (with reason); budget-exhaustion events.
- **Costs:** incremental operating expenses; development hours; setup hours; operating human hours; technical-
  evaluation hours; machine hours.

Two views are always reported:
1. **Operating profit per operating hour** = (received − operating expenses) ÷ operating hours. This is the G2b
   metric.
2. **Cumulative project profitability** = received − all incremental cash, shown next to total human hours
   (operating + setup + development + technical evaluation).

Commercial and technical verdicts are separate ([09](09-benchmarking-strategy.md)). If clipping fails but the
technology passes G1-T, the recommendation (retain / repurpose / abandon) comes to the owner for approval. No new
business starts automatically.

## 10. Alternative business comparison (for the decision at G2b)

| Model | Est. net $/active h once running | Algorithm dependence | Time to first revenue |
|---|---|---|---|
| Presto SMB short-form editing | $40–100 | Low | Weeks (warm leads) |
| Podcast clipping retainer | $50–70 | Low | 1–2 months (sales) |
| Paid clipping (this model, realistic time) | −$0.3 to $15 (pessimistic→moderate); $64 optimistic | Very high | ~2–3 weeks (first settlement) |

Figures INFERRED from public price listings (A §9); none audited.
