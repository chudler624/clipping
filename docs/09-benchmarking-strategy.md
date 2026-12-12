# 09 — Benchmarking & Validation Strategy

> Builds on [research/B-content-intelligence.md](research/B-content-intelligence.md) §9–10 and
> [research/F-models-and-skills.md](research/F-models-and-skills.md) §8.
> **Revision 2 (owner decisions, 2026-12-11):** two objectives are evaluated separately; a lightweight local-model
> benchmark is **required** in the PoC; selection, framing, editing, compliance and distribution are measured
> apart; E3 starts at 2 edits/day.

## Two objectives, two verdicts

| | **Objective A: commercial** | **Objective B: technical** |
|---|---|---|
| Question | Can paid clipping produce meaningful supplemental income at acceptable realized $/active hour? | Can a largely autonomous, local-first pipeline find, evaluate and produce engaging clips without the owner's creative expertise? |
| Experiment | **E3** market test (live) | **E1** selection benchmark, **E2** framing and editing checks (offline) |
| Verdict | G2a (day 28), G2b (day ~45) in [10](10-financial-model.md) | **G1-T** (end of PoC), below |
| Independence | Runs on OpusClip from day 2–3; never waits for the PoC | Never depends on E3 results; uses authorized episodes from joined campaigns |

A failed E3 does **not** imply that the technology has no value, and a passed E1/E2 does not imply clipping pays.
The combined outcome table at the end of this doc says what to do with each combination.

## What is measured where (the five problems kept apart)

| Problem | Measured by | Treatment held constant |
|---|---|---|
| (a) Is the **selected moment** interesting? | E1 (all arms) | Identical render: same template, captions, layout; **no headline/hook text, no disclosure** |
| (b) Do the **opening and framing** help? | E2b (with vs without hook text / context card) | Same moment, same render |
| (c) Is the **automated editing** professional? | E2a (our render vs OpusClip's render) + QA | Same moment |
| (d) Does it **comply** with campaign/platform rules? | Deterministic checks + review checklist | — |
| (e) Does it get **distribution**? | E3 (positive control, diagnostics) | — |

## E1 — Selection benchmark (required; offline)

**Inputs:**
- 3 authorized episodes from joined campaigns (2 is the minimum if rating time must shrink; see the tradeoff below).
- For each episode, one **shared candidate pool**: Clipsmith's `candidates` command (heuristic + audio signals,
  `k = 30`, no LLM).
- Every LLM arm chooses from the same pool, so arms differ only in judgment, not in candidate generation.

**Arms** (5 picks per arm per episode):

| Arm | What | Source of moments |
|---|---|---|
| **A** Random | Uniform random from the pool (negative control) | Pool |
| **B** OpusClip | OpusClip's own top picks, **re-rendered through our pipeline** after locating them in the transcript, so editing differences don't leak into the selection test | Outside pool |
| **C** gpt-oss:20b basic | Minimal prompt: "pick the 5 most engaging moments; return ids and one-line reasons" | Pool |
| **D** gpt-oss:20b + skills | The `clip-selection` skill pack: hard gates, 12-dimension rubric, adapted guidance from clipping-agency-skill, reverse-niche-skill and Clipsmith's ai-clipping skill | Pool |
| **E** Sonnet 5.5 + skills | The **same** skill pack and output schema as D | Pool |
| **F** Positive control | The creator's proven moments (their top Shorts, identified by the owner while watching), located in the authorized episode. Only where available | Outside pool |

qwen3.5:9b is not a selection arm: it is the smaller model, and adding an arm would add ≈ 20% to the human rating
load. It is tested as a **local evaluator** below, together with gpt-oss.

**Settings recorded per run:** model, quantization, `num_ctx`, temperature (0.2), seed, `think` level, prompt-pack
version and hash, wall-clock, prompt and output tokens, peak VRAM/RAM, retries, schema validity. Every LLM arm
returns a verdict and score for **every** pool candidate (so rejected candidates and reasons are preserved), plus a
full 12-dimension rubric with evidence quotes for its 5 picks.

**Human evaluation (decisive):**
- **Unit:** individual clips, de-duplicated across arms (a moment picked by several arms is rated once and
  credited to each).
- **Order:** shuffled, with no arm labels.
- **Raters:** the owner plus **≥ 1 non-owner rater** from the target audience. If none is available, results are
  labeled "single rater".
- **Per clip:** overall 1–7 and three yes/no questions (understandable without context? would keep watching after
  3 s? would send to someone?).
- **Consistency:** 10% of clips are repeated to measure rater consistency.

**Rating load:** ≈ 20 unique clips per episode × ~50 s ≈ 20–25 min per episode per rater, so **≈ 60–75 min per rater
for 3 episodes**, in 2–3 sittings. This is tracked as `technical_evaluation` time (Objective B), not operating time.

**Statistical design (revised after implementation review; see "Power and episode count" below).** Clips from one
episode are correlated, every clip appears in many arm-vs-arm pairs, and raters rate the same clips. So the **unit is
the clip (mean over raters)**, not the pair or the rating. Win share = wins ÷ (wins + losses) over within-episode
clip pairs, ties excluded. The 95% CI is an **episode-clustered bootstrap**: resample episodes with replacement, then
clips within each drawn episode (`clipcore.rating.compare`). A comparison is labeled **pilot** unless it has
**≥ 6 episodes and ≥ 30 decided pairs**; only then can it be `pass` / `fail` / `inconclusive`.

**Pre-registered comparisons:**

| # | Comparison | Role | Bar |
|---|---|---|---|
| **B1** | **D vs A** (local + skills vs random) | **Formal Must bar** for "local AI can select" | Win share 95% CI lower bound > 50%, with ≥ 30 decided derived pairs |
| B1′ | E vs A | Formal bar for "Sonnet can select" | Same |
| B2 | D vs C | Do skills improve the local model? | Directional; "skills help" only if the CI excludes 50% |
| B3 | E vs D | Does premium add value? | Directional. Production default = D if the CI includes 50% and D passes B1; otherwise E (cost difference is cents per episode, reported) |
| B4 | max(D,E) as pre-chosen by B3 vs B | Competitive with OpusClip selection? | Switch E3 production from OpusClip when the CI includes or exceeds 50% **and** E2 passes |
| B5 | F vs A | Sanity check: are proven moments rated higher? | If F does not beat A, the rating instrument is suspect; flag all results |

B2–B5 are **directional evidence**: with ~15 clips per arm they can reveal large differences only. The formal bar
(B1) is **not** weakened.

**LLM-as-evaluator (unattended, secondary):**
- gpt-oss:20b, qwen3.5:9b and Sonnet each score **every rated clip's transcript** blind, using the same rubric.
- Report Spearman correlation with the mean human rating, with a CI.
- Sonnet's scores are never used to evaluate Sonnet's own picks in a decision.
- This answers whether a local model can do commercially useful *evaluation* (e.g., to screen candidates
  unattended). "Useful" is directional: correlation ≥ 0.3 with CI > 0.

**Local runtime (B6):**
- A full episode through arm D (pool of 30, 25–35K-token prompt) completes **unattended in ≤ 30 min**.
- No out-of-memory errors; no truncation (`prompt_eval_count` ≥ 95% of the expected tokens).
- Schema-valid ≥ 95% after ≤ 2 retries.
- Measured with sequential GPU use, the model unloaded before transcription and rendering.
- Record whether it ran fully on the GPU or split CPU/GPU (`ollama ps`).

### Power and episode count (simulation, `scripts/power_sim.py`)

Model assumptions (stated so they can be challenged): 5 clips per arm per episode; episode SD 0.8 and clip SD 1.2
rating points on the 1-7 scale; raters averaged first. Probability that the formal bar is **passed** when arm X truly
beats arm Y by the given gap (150 simulated experiments each):

| Episodes | gap 0.5 pt | gap 1.0 pt | gap 1.5 pt |
|---|---|---|---|
| 3 | pilot only (0%) | pilot only (0%) | pilot only (0%) |
| 6 | 18% | **67%** | 97% |
| 8 | 19% | 79% | 98% |
| 10 | 21% | 89% | 100% |
| 12 | 26% | 95% | 100% |

**Consequences (decision for the owner, D14 in docs/13):**
- **3 episodes can never support the formal verdict.** It yields directional *pilot* evidence only (large effects
  visible, small ones invisible). It must not be reported as "passed".
- **6 episodes** give a defensible formal test for a **≥ 1-point** quality gap (67% power; 97% for 1.5 points).
  Gaps of ~0.5 point are not detectable at any realistic size.
- **Recommendation (staged):** run the 3-episode pilot first. If its direction is promising (or the cost-benefit of
  continuing is unclear), add 3 more episodes to reach 6 and apply the formal bar to all 6. This costs ~+25 min of
  rating per rater per extra episode and needs 3 more authorized episodes.
- The formal bar itself (95% CI lower bound > 50%) is **not weakened**; the *status* simply says what the data can
  support.

### Rating-time tradeoff (owner's choice)

| Option | Episodes | Rater time | B1 strength |
|---|---|---|---|
| **Recommended** | 3 | ≈ 60–75 min each | ~15 vs 15 clips per comparison; adequate for a large effect only |
| Lighter | 2 | ≈ 40–50 min each | ~10 vs 10; B1 can pass only if the effect is very large. More likely "inconclusive" |

## E2 — Framing and editing checks (offline)

| Check | Design | Bar |
|---|---|---|
| **E2a editing** | 10 moments: OpusClip's render vs our render of the **same** moment; blind pairwise | Not clearly worse: win share CI upper bound ≥ 50% (directional) |
| **E2b framing** | 10 moments: our render with vs without hook text / context card; blind pairwise | Directional; informs E3 transformation arms |
| **Technical QA** | Deterministic checklist ([07](07-video-production.md#qa)) on all rendered clips | ≥ 90% pass on first render; 0 hard failures after fixes |
| **Would post as-is** | Owner, on the top 10 clips | ≥ 70%; ≥ 90% fixable with one revision |
| **Render time** | Per clip | ≤ 2 min |

E2 adds ≈ 30 min per rater (20 pairs).

## Gate G1-T (technical verdict, end of PoC)

| Outcome | Meaning | Action |
|---|---|---|
| B1 passes, B6 passes, E2 passes | Local AI with skills selects better than chance, runs unattended, and produces post-ready clips | **Technology retained.** Production selection = D (or E per B3). Switch E3 producer if B4 allows |
| B1′ passes but B1 fails | Only the premium model selects better than chance | Production uses E; local models are restricted to evaluation/screening if the LLM-as-evaluator result supports it |
| B1 and B1′ both fail; E2 passes | Selection not demonstrated; editing works | Retain the production engine for **human- or client-chosen moments** (retainers, Presto). LLM selection is unproven |
| E2 fails | Editing not competitive | Use commercial tools for production; the pipeline is not retained without further approval |

The fix-once rule from Revision 1 still applies: one ≤ 2 h revision of the skill pack, then re-rate. No moving
goalposts.

## E3 — Market validation (decisive for Objective A)

Design unchanged from Revision 1 except as noted:
- Phase 0 brief survey and gate (≥ 5 fresh open-join campaigns in 7 days; new accounts eligible).
- One new account per platform under an **independent brand identity** (D13).
- Positive-control arm ≈ 15%; editorial transformation features rotated and logged.
- Diagnostics from platform exports.
- Posting continues through G2b.
- **Changed:**
  - **Volume:** 2 edits/day, each to every platform the brief allows (up to 6 posts/day).
  - **Producer:** OpusClip until G1-T allows a switch; every post logs `producer` and `selection_arm`.
  - **Records:** views are recorded in three tiers (raw, eligible/tracked, paid), plus budget-exhaustion events.
  - **Time:** logged in the activity categories of [10](10-financial-model.md) §3.
- **Checkpoints:** day 14 early warning, G2a day 28 (cohort days 1–14), G2b day ~45. Thresholds unchanged.

**Evidence vs time tradeoff:**
- At 2 edits/day, E3 yields ≈ 80–90 edits (≈ 160–250 posts if cross-posting is allowed; ≈ 85 if not).
- That is enough to detect gross failure (day-14 rule, G2a), but pattern-level conclusions stay out of reach (B §9).
- Dropping below 2 edits/day would leave G2a with too few posts to be meaningful.

## Combined outcome → recommendation

| Commercial (A) | Technical (B) | Recommendation (owner approval required for any new business) |
|---|---|---|
| GO | Retained | Continue; Phase 3 automation by payback rule |
| GO | Not retained | Continue clipping on commercial tools; stop pipeline development |
| NO-GO | Retained | Stop clipping. Keep the pipeline and propose a Presto / retainer pilot **for approval** (D2 materials ready) |
| NO-GO | Not retained | Stop both; archive findings |

## Reporting
`docs/09-results.md` (created in the PoC) records every arm's settings, metrics and CIs, the decisions triggered,
and what was **not** concluded.
