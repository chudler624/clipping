# Engine V3.1: editorial precision and independent-validation readiness (2026-12-13)

Branch `engine-v3-1` (from `engine-v3` `0ef4b93`). Cost $0. Nothing uploaded, published, submitted or pushed. No human has reviewed any V3.1 output yet, so **no claim of improved creative performance is made.**

## 1. Root cause of the V3 editorial failures (VERIFIED from records unless labelled)

1. `boundaries.plan_options` drops any ending shorter than `min_s + guard`. With a 30 s campaign minimum, a story that is naturally 14–26 s is extended *forward past its payoff* until some grammatical ending clears 30 s. In the five V3 fresh clips the payoff came at 4–9 s of a 31–47 s clip; seconds after the payoff were 23.6, 20.3, 27.9, 41.9 and 30.6. This is the "continues into model routing", "drifts into another statistic" and "ends incomplete" pattern.
2. The editorial model chose payoff, context and headline from the candidate window, before the cut existed, and never saw the planned cut.
3. Headline grounding (`E.ground`) checks that figures occur in the cut text, not that the cut delivers what the headline promises (the "$6M a year" headline).
4. The boundary judge saw only a menu of grammatical endings; its reason for "Margins" was "ends with a clear self-contained statement".
5. Model self-scores are unreliable: all five V3 clips scored 6–7 with `issues: []`.
6. A "fresh" run on the same episode reuses the same candidate pool and votes, so it rediscovers the same moments. Duplicate analysis (`runs/v31/overlap_v3_fresh.json`, 60 earlier exports): **0 of 5 distinct** (4 `alternative_headline`, 1 `substantial_overlap`). The reviewer counted four overlaps; the records say five.
7. The empty-desk first frame of "Margins" (about 0.3–0.5 s; host visible by frame 15) is diagnosed (cutaway at the start), not fixed.

## 2. Changes

- `clipcore/story_plan.py`: story-first, ending-first planner (gpt-oss:20b, `think=medium`). The model states, in order, central insight, audience, reason to watch, **conclusion sentence**, payoff, opening, optional context, qualifications, headline promise, headline, weaknesses, viability. It is not told the campaign minimum. Rules then do the cut: snap the conclusion to a natural boundary (≤8 s search, no crossing), add model-identified context only when below the minimum, otherwise reject (`shorter_than_campaign_minimum`, kept as a short-form candidate; `longer_than_campaign_maximum`; opening mid-thought/hesitation/banter; `late_payoff` when time-to-payoff exceeds 2.2× the setup allowance). Never pads.
- Independent reviewer (qwen3.5:9b, sees only headline + cut transcript, never the plan). Vetoes require checkable evidence (unclear phrase in the first two lines; tail lines inside the last four; non-empty "still waiting for"; non-empty headline gap). A failed reviewer blocks nothing.
- Editorial contract per candidate (story, audience, reason, headline promise, opening, payoff, concluding statement, duration, qualifications, weaknesses, accept/reject).
- `clipcore/overlap.py` + `scripts/v31_overlap.py`: duplicate classes byte-identical / identical cut / alternative headline / substantial overlap / distinct (tolerance 1.0 s, 50% share: ASSUMPTION).
- `scripts/engine_v31.py` (`plan`, `replay`, `render`, `preset-ab`, `freeze`, `episode`); `episode` refuses the Higgsfield episode.
- `skills/clip-story` 0.1.0; `config/audio/presets.json` 0.1.0-draft (deferred); `FREEZE.json` of engine, prompts, preset, config hashes.
- Tests: written alongside the code, not strictly RED-first (said plainly). Project 409 passed; fork 457 passed, 1 skipped (fork unchanged).

## 3. Regression (8 fixtures: the 5 V3 clips, shortened exit-money, 2 owner-approved controls)

| Fixture | V3.1 outcome |
|---|---|
| Burned $10M of $16M | natural story 26.2 s: shorter than minimum; reviewer: ending OK, opening unclear |
| $6M a year | `late_payoff` (payoff 27 s of 30.4 s); reviewer: viewer left waiting |
| $20M to $100M ARR | natural 14.1 s: shorter; reviewer: ending leaves viewer waiting |
| Margins over 80% | `late_payoff` (32 s); opening unclear |
| Company worth over $200B | `late_payoff` plus mid-thought opening (varied between runs) |
| Exit-money (shortened) | natural 23.0 s: shorter; ending judged OK; opening flagged |
| Control Clip 06 (approved) | `longer_than_campaign_maximum` (61.3 s) |
| Control Clip 13 (approved) | `late_payoff` (41 s); ending incomplete per reviewer |

**0 of 8 accepted for Higgsfield 30–60 s.** Reading: it supports the root cause (natural stories are 14–26 s, so V3 padded). It does not show V3.1 is better: it also rejected both owner-approved controls, the 9B reviewer may be over-strict, and the planner has run-to-run variance (plan3 vs plan4 identical cuts on two fixtures; "200B" differed). "Fewer" is demonstrated; "better" needs human review. Planner inference: 275 s, ~300 s, ~800 s, 824 s across four runs.

Ending-first on the examples: it removed the post-payoff padding on all that produced a cut (14–26 s natural stories vs 31–47 s). Whether those short stories are better is unrated.

## 4. Renders (labelled diagnostics, not Higgsfield-valid: below the 30 s minimum)

Burned (25.2 s) and exit-money (23.3 s), rendered with the unchanged v3 preset; both pass the technical gate with no rendered-text problems. Exit-money now ends on "But look, it's just part of the culture to give back." (a complete sentence; not rated).

## 5. Production correction: NOT FIXED

A v3.1 preset (smaller face fraction, lower eye line) rendered the exact V3 "Burned" cut with frames identical to V3 and the same headline `face_collision`. The levers do not move framing on this tight close-up (likely overlay avoidance / the head is already top-of-frame). The preset was dropped from the repo (kept under `runs/v31/dropped/`). Next lever to try: headline `position_y` or per-clip overlay-avoidance override.

## 6. Independent validation: blocked

Sources on disk: the Higgsfield episode (used for development) and its example edits; `campaigns/serhant-insidedeal/source/` is empty. **No independent authorized episode.** Not run. Requirements: a different, explicitly authorized episode (conversational delivery, different main speaker, ideally a different campaign duration range), the source file or URL, authorization evidence, the brief. Then `engine_v31.py freeze` (done: `runs/v31/FREEZE.json`, frozen for a future episode; nothing was processed), then the episode run.

## 7. Music and SFX: deferred

No audio file on disk; `music.allowed: unknown`. Requirements for the experiment: a track on disk, a rights record (licence, commercial and cross-platform use, no lyrics, no attribution, source, sha256), campaign permission, a paired render with editorial held constant. Draft presets in `config/audio/presets.json`.

## 8. Limitations

Reviewer is a second 9B local model; planner variance; two approved controls rejected; unpunctuated transcript stretches defeat the boundary logic; model-benchmark verdict stays inconclusive (gpt-oss:20b default).

Review page: `runs/v31/REVIEW/index.html`.
