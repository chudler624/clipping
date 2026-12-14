# Serhant independent test (V3.2 resumed), 2026-12-13/14

Branch `engine-v3-2`. Frozen configuration `config/freeze/v3.2-FREEZE.json` (all 18 hashed files and the fork commit
`a8beb22` re-checked before and after: **unchanged**). Cost $0. Nothing uploaded, submitted, published, joined or pushed.
Evidence labels: VERIFIED (command), INFERRED, ASSUMPTION, UNKNOWN.

## 1. Result in one paragraph

The frozen engine, run end to end on an episode it had never seen, produced **one** dialogue-only clip (S1, 17.7 s) from
**40 evaluated candidates** (30 from the first pool, 10 more from a labelled pool extension). It was not forced to five.
The rest were rejected with recorded reasons; all 15 candidates whose rule-based V3 cut passed were vetoed by the
independent reviewer (qwen3.5:9b), and the story-first path had 11 of 12 reviewed cuts vetoed. Whether those vetoes were right is a human question: the review page lists each near
miss with its opening and ending so they can be judged. The one clip passes every automated file check except a
headline/face-box overlap, and is cut from the episode's own pre-roll teaser. **No claim is made that it is good or will
perform.**

## 2. Source and campaign verification

| Item | Status | Basis |
|---|---|---|
| File identity and integrity | VERIFIED | sha256 `bd5441f9…640d6` (download = campaign copy), 3074.33 s, h264 3840x2160 24 fps + aac, 1 video + 1 audio, no chapters, `ffmpeg -v error -f null` full decode exit 0 |
| Episode identity | VERIFIED (partly) | embedded title "IDP - Ryan Serhant Release"; transcript says "Welcome back to The Inside Deal ... joined by Ryan Serhant"; 2 speakers. The host's name is not spoken in the text read |
| Authorization to use this file | **OWNER STATEMENT, not independently verified** | The brief Google Doc is behind a Google sign-in (unauthenticated fetch returned only the sign-in page). Authentication was not bypassed, so the "Episode / campaign footage" section was **not read by this system** |
| Requirements | VERIFIED from owner screenshots (2026-12-12) | $1.25/1K, max $400, min 2,000 views, watermark away from corners, both hashtags, real footage, engagement >= 0.8%, Instagram >= 40% Tier-1 |
| Duration / music / disclosure | **not stated in what was captured** | no range assumed; no music or effects (dialogue-only); the project's `#ad` disclosure default is used and labelled as a project choice |

Record: `campaigns/serhant-insidedeal/evidence/source-verification-2026-12-13.json`. The frozen spec file still says
"source NOT ESTABLISHED"; it was not edited (it is in the freeze set), and the record above supersedes it. **If the owner
pastes the brief's footage section and it states a duration, music or disclosure rule, the clip must be re-gated.**

## 3. What ran (all local; new orchestration in `scripts/serhant_run.py`, frozen files only imported)

1. prepare: Clipsmith, whisper large-v3-turbo on CUDA (254 s for 51 min), 2 speakers, 749 sentences; pool of 30 candidate
   windows (20-90 s).
2. select: the frozen skilled arm (gpt-oss:20b, 5-order voting). Its brief names **no duration** and asks for variety and
   not favouring numbers. No campaign-curated moments were read (none were available).
3. plan, per candidate: the V3 planner (editorial pass + boundary judge) and the V3.1 story-first planner (gpt-oss, think
   medium); independent review of every plan (qwen3.5:9b); competing cuts scored by the rubric (`plan_compare`); final
   plan must have a headline stated in the exact cut and no review veto.
4. render with the frozen v3 preset; platform watermarks (Instagram, YouTube, TikTok) each applied and gated; headline
   placement check; export check (re-transcribes the exported opening and ending); independent verification
   (`scripts/serhant_verify.py`).
5. review page `runs/v33/REVIEW/index.html` (new; `runs/v32/REVIEW` untouched).

## 4. Deviations and findings (honest list)

- **Engine planning bounds (ASSUMPTION, not a campaign rule).** The code needs numbers to cut. First pass 15-90 s. 3
  stories judged complete were shorter than 15 s, so a **retry pass** re-cut those candidates with an 8 s floor (nothing
  padded; reviewed the same way). Neither bound is a campaign limit. Result unchanged: those candidates were still rejected.
- **Planner infrastructure failures.** 9 of the first 30 story-first planner calls ended `OutputTruncated` (gpt-oss
  reasoning hit the 4,096-token output cap at num_ctx 16,384). The settings were not raised (that would change the frozen
  configuration). Each was retried twice with identical settings; 4 still failed. Recorded as infrastructure failures, not
  editorial rejections; the V3 planner's verdict still counted for them.
- **Pool extension (labelled).** The first 30 gave one usable clip, so the same generator was asked for 60 and the 10
  non-overlapping candidates were evaluated the same way (ids 1000+; votes from a second run of the same arm). Result: 0 more.
  Evaluated total 40; first-pass files unchanged (`plan.json`, `plan_before_retry.json`; merged in `plan_merged.json`).
- **Watermark presence check generalised.** The frozen check looks for the Higgsfield lime banner and crashes on any other
  watermark. A new, tested module `clipcore/watermark_presence.py` (solid-pixel interval match, calibrated: own watermark
  0.855-0.903, other platform's 0.73-0.80, no watermark 0.13-0.18, threshold 0.82) replaces it at run time only
  (`C.watermark_presence`, in memory); `clipcore/campaign.py` is unchanged. The wrong-platform margin is small, so the
  correct watermark per platform was also confirmed by looking at a frame from each file.
- **Derived run spec.** The original Serhant spec has no glossary, tags or export block, so a derived copy
  (`runs/v33/serhant/serhant-run-spec.json`) adds: ASR spellings of "Serhant" (Serhan, Sirhan, Surhand, Sarhant - all seen
  in this transcript), the Higgsfield watermark layout numbers, 1080x1920/30 fps, the caption tags. The original is untouched.
- **Yield is far below the Higgsfield run** (13 of 30 passed the V3 rules there; 15 of 40 here) and the reviewer veto rate is
  very high (V3 path 15 of 15 vetoed; story path 11 of 12 reviewed vetoed; the same strictness was seen on the Higgsfield regression set in V3.1, where even the owner-approved controls were rejected). INFERRED causes, not tested: fast, short-sentence
  conversational delivery makes the pace-based "payoff within 2.2 x setup (10 s)" rule strict (13 late-payoff rejections);
  the 9B reviewer may be harsh on mid-conversation answers. Not tuned, because the configuration is frozen; any change
  must be labelled **post-validation development**.
- **Face overlap.** At this 4K close-up reframe there is no position for the headline clear of the detected face box
  (forehead and hair included); the placement tool says `needs_review`. On the rendered frame at 1.2 s the headline sits on
  the forehead above the eyes, eyes and mouth clear (assistant looked at the frame); whether it is acceptable is a human call.
- **Teaser.** S1 comes from the first 45 s of the file, the episode's pre-roll teaser assembled from other parts of the
  conversation. The speaker's words are intact; check that it reads as one thought.
- **Tests.** The orchestrator tests (`tests/clipcore/test_serhant_run.py`) were written after the code (glue code; not TDD).
  The watermark module was TDD (RED then GREEN, plus a calibration change driven by real files).
- The machine slept for about 1 h 50 min during the extension, so the extension's wall time (8,949 s) overstates compute.

## 5. Numbers (from `runs/v33/serhant/plan_merged.json`)

Evaluated 40; usable 1. V3 path: 15 ok, 9 boundary-judge rejections, 9 quality-gate, 7 editorial-pass. Story path: 1 ok,
13 late payoff, 10 independent review, 8 no natural ending, 4 planner infrastructure errors, others 1 each. Near misses
(V3 cut passed the rules, then vetoed by the reviewer): 15 candidates, listed on the page with their opening and ending lines.

## 6. Technical verification of S1 (all three platform files) - VERIFIED by command

1080x1920, 30 fps, exactly 1 video + 1 audio, no chapters, A/V start skew 0 ms, full decode clean, export gate (durations,
timestamps) pass, audio aligned to the source at the opening and ending (0 ms), loudness -13.8 LUFS / true peak -1.2 dBTP,
exported opening and ending words match the plan, captions match the re-transcribed audio (0.97 / 1.0), watermark present
36/36 on each file and not in a corner. **Flagged: headline/face-box overlap (8 samples).** Technical readiness is not
publication approval; the page has a separate human approval field.

## 7. Files

- Page: `C:\dev\clipping-biz\runs\v33\REVIEW\index.html` (+ `answer_key.json`, `clips/`)
- MP4s (Instagram / YouTube / TikTok watermark variants): `C:\dev\clipping-biz\runs\v33\serhant\render_pass1\final_platform\<Platform>\`
- Run data: `runs/v33/serhant/` (`plan.json`, `plan_before_retry.json`, `plan_merged.json`, `ext/`, `freeze_check*.json`, `render_pass1/verify.json`)
- Code: `scripts/serhant_run.py`, `serhant_verify.py`, `serhant_review.py`; `clipcore/watermark_presence.py`; `config/clipsmith/serhant-selection.yaml`
