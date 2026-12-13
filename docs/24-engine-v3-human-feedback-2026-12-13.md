# Engine v3: human feedback, editorial precision and adaptive production (2026-12-13)

Branch `engine-v3` (project and Clipsmith fork). Spend: $0. Nothing published, submitted, uploaded or pushed.
Evidence labels: VERIFIED (command or file), INFERRED, ASSUMPTION. Human approval is mandatory; nothing here is a
prediction of virality or a claim of commercial readiness.

## 1. What the owner's ratings say (VERIFIED, `runs/v3/analysis/ratings_analysis.md`)

22 entries (20 blind clips + 2 polish demos), one rater. Missing ratings stay missing; a blank publication answer
(Clip 08, polish demos) is "undecided". Clips 06, 12, 13 are approved.

| Arm (decision chain) | n | mean of 8 categories | publish yes / no / undecided |
|---|---|---|---|
| A gpt-oss selects, gpt-oss + engine cut | 5 | 5.57 | 1 / 3 / 1 |
| B Sonnet selects and cuts | 5 | 5.57 | 1 / 4 / 0 |
| B2 Sonnet selects, engine cuts | 5 | 5.43 | 1 / 4 / 0 |
| C campaign-curated moments | 5 | 4.56 | 0 / 5 / 0 |

Duplicate-aware: Clips 03/04 and 12/20 are byte-identical files; 02/19, 13/17, 12/18/20 share a source cut. Counting each
unique file once: Sonnet 8 files, mean 5.68, 2 yes; gpt-oss 5 files, mean 5.57, 1 yes; curated 5 files, mean 4.56, 0 yes.

**Rater noise is as large as the model effect.** The identical file was rated yes (Clip 12) and no (Clip 20, framing 6 vs 2,
"very jumpy"); Clips 03 and 04 differ by up to 2 points; Clips 13 and 17 are the same 46 s cut with different headlines
(13 yes, 17 "ended mid thought"). Arm differences are 0.1 point on 5 clips.

**Verdict on the architecture: not justified.** The evidence is inconclusive between gpt-oss:20b and Sonnet 5.5, so the
default stays gpt-oss:20b. The curated arm was clearly worse on moment, opening and headline (consistent with the campaign
suggestions being starting points, not finished clips). The defect that recurs in every arm is the ending ("ended in the
middle of a thought", Clips 02, 03, 07, 10, 14, 17, 19) and it belongs to the **cut planner**, not the model that chose the
moment. Selection, cut planning, headline, captions, production and publication readiness are therefore separate decisions
and were not collapsed into one score.

## 2. Why the endings failed (diagnosed)

The old planner stretched forward to reach the 30 s minimum and trusted Whisper sentence punctuation. Around source
2048-2150 s the transcript is unpunctuated with zero-length word gaps; diarization splits numbers ("30" | "000"); the
planner ended on the first line of the next topic (Clip 02 at 54 s). The speaker is a slow non-native English speaker who
stutters, so the payoff arrives late and a fixed setup budget is wrong.

## 3. What changed

- `clipcore/boundaries.py` (stdlib, rules v0.2.0, weights marked ASSUMPTION): speaker-delivery profile (pace, pauses,
  repeats, fillers) sets a pace-scaled setup allowance; candidate endings after the payoff scored by terminal punctuation,
  pause, turn change, dangling words, topic shift (lexical), next-question; the shortest cut that resolves the idea is
  preferred (soft preference 30-40, then 40-50, then 50-60 s; min/max come from the campaign spec, not code); at most 0.6 s of
  natural silence may be borrowed, never words; a cut that cannot reach the minimum naturally is **rejected**, not stretched.
  Quality gate rejects a late payoff, an opening that starts mid-thought, a hesitant opening, and rapid speaker banter in the
  first 8 s. Payoff anchoring: the earliest sentence stating the headline's figures is the timing anchor.
- `clipcore/boundary_pass.py` + skill pack `skills/clip-boundaries` v0.1.0 (new; `clip-editorial` 0.1.0 untouched): a bounded
  model judge. It sees at most 5 rule-valid options, may pick one within 2.5 rule-score of the best, or reject all
  (the candidate is dropped, with the reason recorded). An invalid answer changes nothing. No speed change, no replacement
  speech, no word removal; pauses only (Higgsfield spoken-word integrity policy kept).
- Camera (fork patch 6): shots starting in the first 8 s must last 4 s; a low-margin mouth-energy guess does not move the
  camera; **a held speaker whose face the detector misses on a frame stays the shot** (the cause of ~14 hops in 8 s: the
  old code aimed at the other visible face frame by frame). Regression test fails before and passes after (33 cuts to <= 1).
  No universal cap on speaker switches.
- Preset `config/clipsmith/campaign-higgsfield-v3.yaml` (versioned; baseline `-v2.yaml` unchanged): polish typography is
  kept, watermark kept visible; no text-size increase.
- Captions and headlines: glossary entry "agentic" (ASR "Igentic/Ajentic/Agentick") capitalised only at a sentence start;
  "30" + "000" re-joined; Higgsfield, AppLovin entities already in the audited list.
- Audio timestamps (fork patch 7, see section 5).
- Feedback mechanism (section 6).

## 4. Targeted before/after (development examples, not validation)

Same source moment and headline; cut points from the rules and judge, none set by hand. See the review page section B.
Judge on (the production path), `runs/v3/regress/`:

| Clip | Before | After |
|---|---|---|
| 02 and 19 (same moment, now one cut) | 54.3 s and 49.4 s, ended mid-thought in the next topic; 11 camera cuts | **35.3 s**, ends "That's like a Hollywood content team almost."; 3 cuts, 0 in the first 8 s; judge agreed with the rules |
| 10, 14, 17, 20 | 54.2, 57.8, 46.1, 52.2 s | **rejected** by the boundary judge: no ending that leaves a finished thought (their only candidate endings are weak pauses inside unpunctuated, zero-gap text) |

Rules-only diagnostics (judge ignored; **not offered for publication**, `runs/v3/regress-rules/`): Clip 10 34.2 s (2 cuts in
the first 8 s), 14 44.2 s (0), 17 30.3 s (1), 20 34.4 s (11; was 14). They show why the judge refused: the Clip 17 cut ends on
the claim ("...30k in a week on Astra model") that begins Clip 14, Clip 10 ends on a garbled transcript line, and Clip 20's
opening is a real host/guest exchange. The visual check flagged one headline-over-face collision on the 02/19 cut.
Four of six flagged clips are therefore *rejected rather than fixed*, which is the brief's instruction when a clip cannot be
fixed. These six are development examples; the rules were tuned on them, so this is not validation.

## 5. Audio timestamp investigation (VERIFIED measurements; cause INFERRED)

14 of 20 benchmark exports have irregular audio packet timestamps (head jitter plus a jump), 5 a tail jump only, 5 clean.
Decoded PCM is clean and A/V sync is fine, so this is a harmless artefact in normal players. A tool that resyncs audio to
timestamps (`aresample=async`) dropped about 2.3 s of speech in a simulation, so it is worth removing. Probable cause: the
loudnorm + `aresample=48000` chain; fix is timestamp-only (`asetpts=N/SR/TB`), loudness and quality untouched. A synthetic
pink-noise reproduction did **not** reproduce the jitter, so the test only inspects the filter chain (limitation). A warning
(not a hard failure) now reports pts irregularities in the final-file gate. Music remains deferred.

## 6. Feedback mechanism

`clipcore/feedback.py`, `config/feedback/preferences.json` (v1.0.0) and `ledger-2026-12-13.json` (22 records). Each item has a
scope: general, campaign, source, technical or subjective. Only active preferences with at least two evidence clips and a
matching scope become **soft rule overrides**, recorded on every decision as `preferences_applied`. Applied: slightly stronger
duration and post-payoff preference, low-information-ending penalty, filler penalty, longer setup allowance for this speaker.
Subjective items stay in the ledger and change nothing. No fine-tuning, no vector store, no agent framework. The frozen
benchmark is untouched.

## 7. Fresh autonomous run

Development validation: no independent authorized episode exists, so this uses the **same Higgsfield x 20VC episode**
(so it is not independent generalisation, and one clip, source ~1004 s, is the same moment as old Clips 02/19). No manual cuts,
headlines or per-clip config; model gpt-oss:20b (evidence inconclusive); the 23 campaign-suggested moments are never read.

| Funnel | Count |
|---|---|
| Candidates evaluated (whole pool) | 30 |
| Rejected before rendering | 17: 10 boundary judge, 6 quality gate (late payoff / mid-thought opening), 1 editorial pass |
| Usable | 13 (top 5 non-overlapping rendered) |
| Rendered | 5 |
| Pass technical gate (real MP4s: full decode, durations, A/V ends, streams, watermark, text) | 5 of 5 |
| Pass editorial gate | **0 clean**, 2 "needs review" (New 01 "Margins over 80%", New 04 "Scaled from 20M to 100M ARR"), 3 fail (New 02 "Company worth over 200B": connective opening + a name to confirm; New 03 "What are they getting for 6M a year?": headline over a face, long setup, late figure; New 05 "Burned $10M of $16M seed": headline over a face) |
| Presented to the owner | 5, each labelled with its gates; the three that fail the editorial gate are shown but marked blocked |
| Human approval rate | **unknown** until the owner rates them |

Durations (New 01-05) 47.2 / 34.7 / 35.3 / 36.9 / 31.2 s (all inside 30-60 s; four in the preferred 30-40 s band). Opening camera cuts in the
first 8 s: 2, 2, 0, 1, 0. Four gates are kept separate and none is marked ready: creative judgment and publication
approval always remain with the owner.

Known issues in the fresh set (honest): headline boxes sit over a forehead or face on several clips (the visual check
flags two; this was also raised in Phil's review and is not solved here); New 02 opens on "That's one aspiration." (a weak,
referential opening); New 04's opening line ("Benchmarks just don't represent that.") is mid-context.

## 8. Limitations

- The unpunctuated zero-gap transcript stretches are a **source** problem. The smallest next step is re-transcription of
  such windows with punctuation and real word timing (or a forced-alignment pass), then re-planning.
- The judge rejects more than it keeps in those stretches (4 of 6 regression clips). Rejection is the intended behaviour;
  whether it is too strict is a human question.
- Clip 20's opening still hops between the host's question and the guest's answer for the first ~3 s (an exchange the
  speakers really have); the patch reduces hops but does not remove them. It is rejected by the judge in the pipeline.
- No visual or listening check of every clip by me; the technical gates read the real MP4 files (full decode, duration,
  streams, watermark, text collisions) and automated checks are not editorial judgment.
- One rater; the human approval rate of the new clips is unknown until the owner reviews them.
- Audio timestamp cause is inferred, not reproduced.
