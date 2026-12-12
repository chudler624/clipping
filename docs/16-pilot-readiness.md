# Three-episode pilot: readiness, pre-registered criteria, reliability checks

> Status 2026-12-12: **technical readiness is complete except real data.** The pilot needs three authorized
> episodes, a non-owner rater, and (for arm E and B) the owner's purchases. No paid request has been made.
> Evidence labels: VERIFIED (command run this session), INFERRED, UNKNOWN.

## 1. Decisions recorded

| Topic | Decision (owner, 2026-12-12) |
|---|---|
| D14 | 3-episode **exploratory** pilot. It is not formal validation and is never reported as such. No automatic expansion to 6. |
| Loudness | Accept about −16.5 LUFS for the validation period if audio is clear, consistent, unclipped and within campaign rules. No upstream patch for −14. Revisit only if production results show a real quality problem. |
| Spending | $50 cap stays. OpusClip ≈ $15 and Anthropic $10 prepaid are acceptable in principle; **nothing is bought and no paid request is run until the owner explicitly authorizes or completes setup**. Auto-reload stays off. |

## 2. Pre-registered analysis and expansion criteria (written before any rating exists)

**Design.** 3 episodes (different creators and layouts where possible), shared candidate pool per episode (k = 30),
5 clips per arm per episode. Arms: A random-from-pool, B OpusClip (if bought), C gpt-oss basic, D gpt-oss + skill
pack, E Sonnet + skill pack (real only; mock never counts), F proven moments (if located). Identical rendering, no
hook text, no disclosure overlay. Blind 1–7 ratings by ≥ 2 raters including ≥ 1 non-owner; ~10% repeated clips.

**Unit of analysis.** The clip (mean over raters). The 3 episodes are the clusters. Ratings of the same clip by
different raters are **not** independent observations and are never counted as extra sample size. With 3 episodes
and 15 clips per arm, the report prints "pilot" and no formal pass/fail is possible (the code enforces ≥ 6 episodes
and ≥ 30 decided pairs).

**What is reported (descriptive, exploratory):**
- Primary contrast: **D − A** (does the skilled local arm beat random picks from the same pool?): mean difference
  in rating points, per-episode direction, win share, episode-clustered CI (expected to be wide).
- Secondary: D − C (does the skill pack matter), E − A and E − D (premium model), B/F as context only.
- Absolute quality: share of each arm's clips whose mean rating ≥ 5; mean of the best-rated clip per episode.
- Quality controls: rater agreement (Spearman on clip means), repeat-clip consistency, hard-gate failure rate per
  arm, arm shortfalls, pool recall (do the proven moments, arm F, fall inside the pool?).

**Go / hold / investigate rules** (judgment thresholds the owner set the direction of; they are *not* statistically
derived, and are fixed here before ratings):

| Result | Condition (all must hold) | Action |
|---|---|---|
| **Promising** | Data valid (≥ 2 raters incl. 1 non-owner, each ≥ 90% complete, repeat consistency ≥ 70% within 1 point, rater Spearman ≥ 0.30); pipeline valid (no failed/truncated arm, shortages reported); **D − A ≥ +0.7 points and positive in ≥ 2 of 3 episodes**; D's clips ≥ 40% rated ≥ 5 | Recommend a **separate, newly designed confirmatory run** on 6 *new* episodes (below). Not an extension of the pilot. |
| **Unclear** | Data valid and D − A between +0.3 and +0.7, or mixed episodes | Do not rate more clips yet. Run the diagnostics below, then at most one more exploratory round on new episodes. |
| **Weak** | D − A < +0.3, or D's mean < 4.0, or data invalid | Stop rating. Investigate the method first (diagnostics) before spending rater time. |

**Diagnostics for unclear/weak results (cheap, no new ratings):**
1. Pool recall: are the proven (F) or top-rated clips in the candidate pool at all? If not, the problem is
   candidate generation, not judgment.
2. Read each arm's rejected-vs-chosen reasons for the clips raters liked least and most.
3. Rater disagreement: if raters disagree, the target is not well defined.
4. Candidate-order and run-to-run stability (§3): an unstable arm cannot be evaluated by one run.
5. Hard-gate failures: were bad clips picked despite the rubric?

**Data-dependent expansion (why a follow-up is not "more pilot data").** Deciding to expand *because* the pilot
looked good selects favourable noise (winner's curse), and tuning prompts after seeing ratings fits the pilot
episodes. Therefore: (a) any change made after seeing pilot ratings is logged and treated as tuning; (b) the
confirmatory run uses **6 new episodes**, with comparisons, thresholds, rater set and analysis fixed in writing
beforehand; (c) pilot ratings are used only to plan it (effect-size and variance estimates), never pooled into
the confirmatory test; (d) the confirmatory power calculation assumes **half** the pilot's observed gap
(`python scripts/power_sim.py`: 6 episodes give ≈ 67% power for a 1-point gap, so expect to need more than 6 if
the true gap is ≈ 0.5); (e) every analysis run is reported, including those that went nowhere.

## 2b. FROZEN pilot methodology (owner approval 2026-12-12; recorded before any human rating exists)

Anything below changes only through a logged owner decision, and **never after ratings are seen** (section 2, rule (a)).

| Item | Frozen value |
|---|---|
| Design | 3 episodes of authorized footage; shared pool k = 30 per episode; 5 clips per arm per episode; six genuine arms **A** random-from-pool, **B** OpusClip, **C** gpt-oss basic, **D** gpt-oss + skill pack, **E** Sonnet 5.5 + skill pack (real calls only; the mock never counts), **F** proven moments |
| Selection method for C, D, E | **5-order balanced voting**: orders `chrono, reversed, shuffle-1, shuffle-2, shuffle-3`; votes, then summed rank points, then earlier start; any failed order fails the arm; no padding |
| Local model settings | gpt-oss:20b, `num_ctx` 32768, temperature 0.2, seed 1, think `low`, max_output 8192, structured output on, batch size 30, retries 2 |
| Premium model | `claude-sonnet-5-5` via `--real-premium` only; Budget guard cap $9.50; key from Windows Credential Manager `clipping-biz/anthropic`; auto-reload off |
| Skill pack | `skills/clip-selection` 0.2.0; comparative arms use `basic.md`, `rubric.md`, `knowledge.md` (**unchanged since Task 3**); `evaluate*.md` are not used by the pilot |
| Code | project commit recorded in each run's settings; Clipsmith fork pinned `9712f306` plus the local disclosure patch (fork HEAD `e70086d`) |
| Rendering | identical for all arms; no hook text; no disclosure overlay in the rated clips |
| Ratings | blind 1-7 scale; >= 2 raters including >= 1 non-owner; ~10% repeated clips; selection quality, editing quality and framing quality rated and reported separately; selection methods and arm names not revealed to raters before ratings are complete |
| Analysis and expansion criteria | exactly section 2 (D - A primary; Promising / Unclear / Weak thresholds; confirmatory run on 6 new episodes, never pooled) |
| Reported with results | actual processing time per arm and episode, resource usage (GPU temp, VRAM, RAM, throttling), selection agreement (`order_agreement`, votes), failures and retries, real cost from the ledger |
| Not used | independent candidate evaluation (experimental; section 3b), mock Sonnet output as a result, any selection or editing change not listed here |

**Stability does not establish quality** (section 3b): the pilot's ratings are the first evidence about creative quality.
**Development freeze:** no new features, selection algorithms, editing improvements, integrations or infrastructure unless a
specific blocker stops this experiment from running; any such fix is logged with the blocker it removes.

## 3. Reliability checks run today (VERIFIED, local, gpt-oss:20b, think=low, seed 1, temperature 0.2)

Fixture: the 131-minute public-domain press-conference pool of 30 candidates, arm D (skill pack), k = 5. This is an
engineering fixture, **not** representative commercial material.

**3a. Repeatability (same input, same settings).** Three identical runs (`chrono-1/2/3`) returned **identical picks**
(pairwise Jaccard 1.0; same dropped overlaps and gate fails). At seed 1 and temperature 0.2 the local model is
deterministic, so "run-to-run noise" is not the problem. (The three runs took 94–98 s each.)

**3b. Candidate-order sensitivity: large, and mostly a bias toward early-listed candidates.** Same 30 candidates,
same prompt, only the presentation order changed (ids are always 1…N in the order shown):

| Order shown | Start times of the 5 picks (s) | Mean position of picks in the list (0 = top, 0.5 = chance) |
|---|---|---|
| chronological (×3) | 3235, 3886, 4272, 4535, 4586 | **0.08** (picks were shown ids 1, 2, 3, 4, 6) |
| reversed | 4765, 6440, 6543, 7022, 7189 | 0.44 |
| shuffle seed 11 | 3235, 4765, 5095, 5607, 7022 | 0.21 |
| shuffle seed 12 | 3886, 4535, 6440, 6543, 7022 | 0.18 |

Cross-order overlap of the picked sets (Jaccard) averaged **0.16** (range 0.0–0.43); chrono vs reversed was **0.0**.
If order did not matter, picks would sit around position 0.5; chronological sits about 3 standard deviations below
that (INFERRED, simple binomial reasoning on 5 picks), shuffled orders about 2.3–2.5. So in a single presentation the
model largely picks "whatever it saw first", which would confound any "skill pack vs random" comparison with list
position. (A fair share of the same moments does recur across orders, e.g. the 7022 s candidate in 3 of 4 orders:
the model is not purely arbitrary.) The earlier session's "ids no longer leak" fix removed the *score-order* leak;
this is a second, separate effect that it did not touch.

**3c. Fix and what it achieved.** The selection runner can now run an arm once per presentation order and combine by
vote (`orders=` in `clipcore.selection.run_arm`; votes, per-order picks and mean pairwise agreement are saved in
`selection_<arm>.json` under `settings`). Ties break by summed rank, then by earlier start; overlaps are removed as
before; if any order fails the whole arm fails; nothing is padded. It applies identically to arms C, D and E. Measured
on the same pool:

| Comparison | Jaccard |
|---|---|
| single order vs single order (mean of 6 pairs) | 0.19 |
| 3-order vote {chrono, reversed, s11} vs 3-order vote {chrono, reversed, s12} (2 of 3 orders shared) | **0.25** |
| each 3-order vote vs the 4-order vote | 0.43 and 0.67 |

So voting helps but **does not make the picks stable**: two overlapping 3-order votes still disagree on most picks.
With 30 broadly similar candidates the model's preferences are weak. I set the pilot default to **5 orders**
(chrono, reversed, shuffle-1, 2, 3), which costs about 5× the selection time. I have **not** measured how stable a
5-order vote is (that would need ~10 more GPU minutes per pool); the pilot records `order_agreement` for every arm
and episode so the question is answered on real data. Expected cost for the pilot: skill-pack arm D ≈ 8–12 min per
episode (single-order smoke runs were 1.5–4 min, INFERRED ×5 for k = 30), basic arm C ≈ 3–5 min, and about five times
the Sonnet tokens (estimate in §7).

**What this means for the benchmark:** a weak or inconsistent D − A gap would be ambiguous (poor judgment, or an
unstable procedure). The report prints per-arm order agreement next to every comparison; if agreement stays low
(< 0.4) even with 5 orders, treat the local arms as unreliable selectors regardless of ratings.

**3d. Hardware during these runs** (≈ 1 h of gpt-oss at num_ctx 32768, 38% of the model in VRAM): GPU peak
**79 °C** (mean 71 °C) in the longest run, never at or above the driver's 87 °C target; **0 s** of hardware thermal
slowdown (driver counter); software power-cap throttling 6–16 s per run; the driver's software-thermal-slowdown
counter advanced about 26 s in a 563 s run even though the peak was 71 °C, which I read as boost management and not
distress (INFERRED); peak VRAM 6.1 GB, peak RAM 22.4 GB, CPU load mean ≈ 50% / peak 79%. The 87 °C peak reported earlier came
from the longer long-transcript runs and was not reproduced in these.


## 3b. Candidate-order investigation (VERIFIED, local, no paid calls; run 2026-12-12 before any human rating)

**Question:** does a selection method exist that does not depend on the order in which candidates are shown, and should
5-order voting stay the default? **Fixture:** the 131-minute public-domain press-conference pool (30 candidates, k = 5;
an engineering fixture, **not** a representative podcast). **Model:** gpt-oss:20b, think low, temperature 0.2.
Raw results: `runs/reliability/methods/*.json` and `report.json` (git-ignored); scripts `scripts/selection_methods_compare.py`
and `scripts/methods_report.py`; independent evaluation code `clipcore/independent.py` (13 tests). **Stability is not
quality**: nothing below says which picks are better; only human ratings can.

| Method | What was run | Top-5 agreement under perturbation | Cost (this machine) | Reliability |
|---|---|---|---|---|
| **A** single-order comparative | 10 presentation orders, seed 1 | mean pairwise Jaccard **0.15** (0.0–0.67); 23 of 30 candidates picked at least once | 75–203 s per run (mean 108) | 2 retried calls in 10 runs, 0 failures; picks quotes 556/600 verified (92.7%) |
| **B** 5-order vote | two **disjoint** 5-order sets (chrono, reversed, shuffle-1..3 vs shuffle-4..8) | the two votes overlap **0.25**; each vs the 10-order consensus 0.67 and 0.43; order agreement inside a set 0.18 / 0.12 | ≈ 9 min per vote | as A |
| **C** independent skilled | each candidate judged alone (rubric, gates, ±120 words context), deterministic ranking; 2 runs differing in seed *and* call order | top-5 Jaccard **0.11** after overlap filtering (0.25 before); top-10 0.43; score Spearman **0.79** (overall 1–10: 0.60); gate pass agreement 77% (9 vs 6 candidates pass) | 532 / 583 s (30 calls of 14–26 s) | 30/30 coverage, 0 failed, 0 truncated; quotes **353/360 (98.1%)** across all 30 candidates |
| **D** C → comparative review of top 8 finalists (2 orders) | on each C run's evaluations | **0.11** between runs; finalist sets differ; review order agreement 0.43 / 0.67 | + 170–209 s review (≈ 12–13 min total) | 0 failures; quote checks inherited from C |
| **Cb** independent baseline (one-line prompt) | same, no rubric | top-5 Jaccard **0.43**; score Spearman 0.70; only 5 distinct score values, so ties break to the **earlier** start (mean chrono position 0.2–0.3) | 137 / 142 s | 0 failures; no gates, no quotes |

Cross-method top-5 agreement (36 pairs): 0.11–0.67, mostly 0.11–0.43. **No method is stable at the level of "which five".**

**Reading it honestly.**
- *Position bias is real in comparative ranking:* the single-order runs that list the best-supported moments first (chrono,
  shuffle-1) pick from the front (mean chronological position 0.08–0.11 vs ≈ 0.5 under no bias); other orders land at 0.35–0.56.
- *Independent evaluation removes position by construction* (each call sees one candidate, no id, timestamp, rank, neighbour
  or earlier score), and its per-candidate scores are reasonably consistent (Spearman 0.79), but it does **not** make the top-5
  stable: 6 candidates sit within 0.25 of the 5th-ranked score, so the cut falls inside a near-tie. The remaining variation is
  sampling noise at temperature 0.2 across seeds, not order (a fixed seed gives identical outputs, section 3).
- *Voting helps less than hoped:* two disjoint 5-order votes still overlap only 0.25. It improves on a single order (0.15) but
  is not demonstrably better than independent evaluation (0.11–0.25 between runs). With n = 1 fixture, 2 seeds and 30 near-tied
  candidates, the differences between B, C and D are **not distinguishable**.
- *Basic prompt:* looks "stable" (0.43) only because its score has 5 distinct values and ties resolve by start time. That is
  stability from crude ties, not quality, and it carries an early-footage bias. Do not read it as evidence for the basic arm.
- *Whether the instability matters for quality is unknown.* If near-tied candidates are interchangeable to viewers, picks can
  differ with no loss; if not, selection is noisy. The pilot's ratings can show this; this investigation cannot.

**Resources (all 17 runs):** peak GPU 68 °C (driver target 87 °C), 0 s at/above the limit, no hardware thermal slowdown,
peak VRAM 6.1 GB, peak RAM 22.9 GB. One earlier 1,800 s hang of a single call was bounded by a 420 s per-call timeout
afterwards (cause not established; the run was resumed from a per-call cache).

**Recommendation (does not change the pre-registered analysis):**
1. **Keep 5-order voting as the pilot default for arms C, D and E.** It is built, tested and integrated with blinding,
   manifests and the key file; the data show no method that is clearly better, and switching would require wiring
   independent evaluation into `e1_run`, the arm reports and a matching independent baseline (≈ 1–2 h of work, plus the
   owner's cost of a redesign). Treat each arm's picks as **one noisy draw**, and say so in the pilot report.
2. **Independent evaluation stays in the repo as an implemented, tested alternative** (`clipcore/independent.py`,
   `skills/clip-selection/evaluate*.md`, pack 0.2.0). Two things it offers that voting does not: no position bias by
   construction, and per-candidate scores that can be re-run and averaged across seeds (≈ 10 min per extra seed per episode).
   Revisit it for the **confirmatory** run on 6 new episodes, never mid-pilot.
3. **Design constraint if independent evaluation is ever adopted:** arm C must use the same procedure (independent
   baseline prompt), otherwise D−C no longer isolates the skill pack; break ties without favouring early footage.
4. **Tradeoff to decide only if you want it:** adopting independent evaluation now costs the wiring above and a fresh
   check; it buys freedom from position bias but, on this evidence, not stability.
5. The pre-registered methodology in section 2 is unchanged; no human ratings existed when this was decided.

## 4. Other benchmark-integrity checks (all VERIFIED this session)

| Check | Result |
|---|---|
| Neutral candidate ids used consistently | Yes: `run_arm` shows candidates chronologically with ids 1…N and maps back (test `test_candidates_are_shown_chronologically_with_neutral_ids_and_mapped_back`); the order check above exercises `_run_arm_shown` directly with other orders |
| Upstream rank leak | Original Clipsmith ids never appear in prompts; recorded in `settings.id_alias` |
| Arm clip counts / shortages | `e1_rate build` now prints picks/k per episode and arm and flags every shortage (e.g. real run: D 4/5, E 4/5 on the 11-candidate fixture) and stores it in the answer key |
| Overlapping picks cannot silently remove clips | Ranking takes k+3, code keeps top k that do not clash (overlap or < 2 s apart, matching Clipsmith's own dedupe); tests in `test_selection.py`; shortage reported, never padded |
| Shared selections identified without revealing the method | A moment chosen by several arms is one clip file with a neutral name (`c###.mp4`); arms appear only in the answer key |
| **Defect found and fixed:** the answer key (`key.json`, naming each clip's arms) was written *inside* the folder given to raters | Key now written beside the folder as `<folder>.key.json` (git-ignored); tests assert the rater folder has no JSON and the page never names it |
| Mock Sonnet cannot be mistaken for real Sonnet | Mock selection files carry `mock_premium: true` and model `mock-premium`; `e1_rate build` prints "MOCK" per arm and stores it in the key; `score` labels the arm and marks every comparison that includes it **INVALID: mock arm, not a Sonnet result** (3 new tests) |
| Rating session isolated between raters | Real Edge run on a session built from real outputs: 8 clips, 0 page errors, second rater saw 0 pre-filled answers, first rater's answers restored |

## 5. Sustained hardware monitoring (implemented; used automatically by `e1_run`)

Every benchmark job now writes one line to `<root>/machine_log.hardware.jsonl` with: GPU temperature (peak and
mean), seconds at or above the GPU's own target temperature, GPU utilization, graphics clock (min/max), power,
VRAM, system RAM, CPU load (whole-system), **active throttle reasons** and the driver's own cumulative
**software/hardware thermal-slowdown counters** (delta over the job), plus the CSV log's runtime and ok/failed.

**What the driver reports about this GPU (VERIFIED, `nvidia-smi -q -d TEMPERATURE,PERFORMANCE`):** Target
Temperature Specification **87 °C**; slowdown threshold 2 °C and shutdown threshold 5 °C beyond the maximum
operating limit (so about 89 °C and 92 °C). At the time of writing the cumulative counters since the driver loaded
show **SW thermal slowdown 26.6 s total, HW thermal slowdown 0 µs, HW power brake 0**. So the 87 °C peak seen in
long gpt-oss runs is *at* the GPU's regulation target, not past its slowdown limit, and the hardware has never
engaged emergency slowdown. NVIDIA's public page lists 85 °C for the desktop RTX 5070; I found **no published
RTX 5070 *Laptop* maximum**, so the driver-reported 87 °C is the authoritative number here. CPU: Intel's page says
junction limit is product-specific; third-party sources give 100–105 °C for the 275HX (UNVERIFIED), and Windows
exposes no CPU temperature without extra tools, so **CPU temperature is not recorded** (CPU load is).

Operating rules (unchanged scope): GPU work is strictly sequential; models are unloaded after every arm and
before transcription or rendering; no BIOS, fan, clock, voltage or global power-plan changes. If a benchmark job
shows `hw_thermal_slowdown_seen: true`, or sustained SW thermal slowdown over a large fraction of a job, stop and
report before continuing.

## 6. Pilot inputs still required (owner)

For each of the 3 episodes a manifest in `tracker/manifests/<episode>.json`
(template: `tracker/manifests/episode.template.json`), checked with
`python -m clipcore.manifest tracker/manifests/*.json --need 3`. The validator rejects: missing campaign,
creator, URL, file, duration (< 20 min), authorization evidence, observed date; a basis of "publicly available";
campaigns that forbid disclosing paid promotion; and an unconfirmed "internal evaluation copies allowed" flag. It
reports (does not hide) a missing positive-control, which means arm F is skipped for that episode.

Prefer: three different shows, at least one multi-person layout, 20–90 minutes each, English, none finance. See
[docs/17](17-owner-actions-and-brand.md) for the steps that produce them.

## 7. Spending estimate (updated)

| Item | Estimate | Status |
|---|---|---|
| Spent so far | **$0.00** | no paid API call exists (no ledger file) |
| OpusClip Starter, one month | ≈ $15 | not bought; price and commercial-use terms unverified |
| Anthropic prepaid credits | $10 | not bought; auto-reload must stay off |
| Expected Sonnet usage for the pilot | ≈ $1–$4 | INFERRED: per order about 9K input and 4–6K output tokens ($0.02 + $0.04–0.06), × 5 orders × 3 episodes, plus retries; guard cap $9.50 |
| Planned total | ≈ $26–29 | cap $50; electricity and rater time not counted |

## 8. Remaining technical blockers and limits

- **Real data:** no authorized episode, no human rating, no real Sonnet run, no OpusClip output. Until then nothing
  about creative effectiveness is established.
- Everything measured so far used public-domain fixtures (a talking head, a press conference, a panel).
- E2 editing and framing pair sessions are built but not run (they need real clips and a rater).
- Deferred minors from the review remain (see docs/09-results.md): e.g. episodes missing an arm are silently
  excluded in comparison, pair-mode bootstrap is not episode-clustered, a string rating value raises a TypeError.
