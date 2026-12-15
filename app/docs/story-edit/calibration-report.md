# Editorial score calibration against the owner's decisions

Rubric `editorial-v1`; assessments: `assessments-qwen3.5_9b.json` (real local-model run on the real Serhant clips, isolated copy of the owner database; the owner's records were not written).
Decisions: **keep** = approved, **fix** = deferred, from the persisted approval records. Clips with no decision are listed but not counted. Owner approvals were made on the current version of each clip.

**Small sample warning:** 5 keep and 1 fix decisions. This report can show direction, not accuracy. Scores are provisional (coverage below), and no weight was changed to fit these decisions.

| Rank | Clip (version) | Owner decision | Points | Coverage | Largest deductions |
|---|---|---|---|---|---|
| 1 | P05 v1 Regret what you did, not what you missed | fix | 91.5/95 | 95% | A viewer new to the source understands the subject (4.5/6) |
| 2 | P03 v1 20M watched our LA property tour | keep | 78.5/95 | 95% | Opening strength (4.5/6); A viewer new to the source understands the subject (4.5/6); Complete central idea (4/8) |
| 3 | P08 v1 Unbridled confidence | no decision | 78.5/95 | 95% | A viewer new to the source understands the subject (4.5/6); Complete central idea (6/8); Meaningful payoff (3.5/7) |
| 4 | P06 v1 2M viewers watched live weekly | keep | 76.5/95 | 95% | Opening strength (4.5/6); A viewer new to the source understands the subject (3/6); Complete central idea (6/8) |
| 5 | P01 v1 PTO means you pay employees to not work | keep | 75/95 | 95% | Opening strength (3/6); A viewer new to the source understands the subject (4.5/6); Specific, concrete opening (1/4) |
| 6 | P04 v2 Three recommendations required | keep | 74/95 | 95% | Opening strength (4.5/6); A viewer new to the source understands the subject (3/6); Complete central idea (6/8) |
| 7 | S2 v1 No investor capital at first | no decision | 74/95 | 95% | Opening strength (4.5/6); A viewer new to the source understands the subject (3/6); No unnecessary opening material (2/4) |
| 8 | P02 v1 AI knows a kitchen renovation 5 years ag | keep | 71/95 | 95% | Opening strength (3/6); A viewer new to the source understands the subject (1.5/6); Complete central idea (4/8) |
| 9 | P07 v1 No investor capital at first | no decision | 70.5/95 | 95% | Opening strength (3/6); A viewer new to the source understands the subject (4.5/6); No unnecessary opening material (2/4) |
| 10 | S1 v1 Serhant AI real estate with bells & whis | no decision | 65.5/88 | 88% | Opening strength (3/6); A viewer new to the source understands the subject (3/6); Specific, concrete opening (1/4) |

## Agreement

Keep-versus-fix pairs: 5. The kept clip scored higher in 0, tied in 0, lower in 5.
- **Fix: P05** ranked 1 of 10 (score 91.5). A high-scoring clip the owner did not accept as-is.
- Kept clips in the lower half of the ranking: P02, P04.

## What separates the clips (measured from this run)

- Model-judged aspects: mean 67% of assessed points; spread between best and worst clip 57% of their maximum.
- Rule-measured aspects: spread between best and worst clip 24% of their maximum.


## Owner feedback that explains decisions (persisted revision requests)

- **P01**: "in some frames, there is something above serhant's head that moves around, it looks like pixels and only in some frames, it loks like something is moving but nothing is reslly there. please fix it" (cancelled); "add ambient lofi background music" (unsupported)
- **P04**: "cut the scene before it switches focus to guy in brown shirt" (cancelled); "trim the end before it cuts to the guy in the brown shirt" (cancelled); "make .3 seconds shorter at the end" (cancelled); "trim .3 seconds from the end" (completed)
- **P05**: "trim .25 seconds at the end" (cancelled); "trim the end. remove .25 seconds" (cancelled); "trim the end by .23 seconds" (cancelled); "remove .3 seconds from end of the clip" (cancelled)
- **P07**: "make a better headline" (cancelled)

## Interpretation (proposals, not conclusions)

- **Defer is not reject.** P05 was deferred while the owner tried four fractional end trims (.23-.3 s); P04 was approved only after a .3 s end trim (v2), having first asked to cut before the picture switches to another speaker. These are polish fixes on clips whose story is sound, so a high score for P05 is not necessarily a disagreement: the score ranks story and clarity, and the owner's deferral concerned how the clip *ends against the picture*, which the rubric cannot see.
- Ending polish is currently only the 5-point `clean_ending` aspect (final-sentence text) and does not look at the advisory `boundary.speech_clipped` flag or at what the picture does at the end. **Possible underweighting of ending and boundary quality.** Proposal for owner review: feed that flag into `clean_ending`. Not applied here.
- The rubric cannot see camera cuts or picture defects (P01 artifact above a head; P04 cut to another speaker). The framing criterion rests on the existing layout measurement only.
- The model judges transcript wording only, and its aspects drive most of the ranking (see the measured spread above) even though they are judgements by a small local model rather than measurements. Proposal for owner review: compare a second model's judgements for agreement before trusting the order, and consider whether these aspects should carry as much weight. Not changed here.
- The owner asked for ambient lofi music (P01, unsupported at that time). That preference is not in the rubric (audio criterion scores safety, not taste).

## Missing evidence

- Only 6 of 10 clips have a decision; nothing is inferred for the rest.
- Reasons for approvals were not recorded (empty notes), so explanations above are inferred from revision requests.
- Caption accuracy and spoken-word clarity are unassessed until the owner records a check, so no score here is complete.

Material rubric changes would be proposed separately for owner review; the original rubric and this calibration are preserved.
