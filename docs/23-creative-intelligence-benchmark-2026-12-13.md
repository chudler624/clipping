# Creative-intelligence benchmark (diagnostic) — 2026-12-13

**Status:** diagnostic experiment on one episode that was used during development. Not statistically conclusive. Not part of
the frozen formal benchmark. Nothing here is approved for publication; the owner has not yet watched the clips.
**Branch:** `bench-creative-v1` (from `engine-v2` at `7328305`). **Spend:** $0. Nothing pushed, published or uploaded.

Evidence labels: VERIFIED (command/file measured this session), INFERRED, ASSUMPTION, UNKNOWN.

## 1. What was built and run

| Arm | Decision-maker | Boundaries | Headline | Result |
|---|---|---|---|---|
| A (control) | gpt-oss:20b, existing v2.1.1 pipeline (recorded five-order vote → shortlist 9 → editorial pass) | engine `plan_cut` | gpt-oss | 5 clips |
| B | Claude Sonnet, isolated Claude Code subagent (no API spend) | Sonnet's own sentence indices, only validated, never repaired | Sonnet (≥4 candidates, chose 1) | 5 clips |
| C | Campaign-curated moments (5 of 23, chosen for variety before rendering) | curator's timestamps snapped to sentences by code | gpt-oss, same pass as A | 5 clips |
| B2 (supplementary, not requested) | Sonnet's payoff/context/headline | engine `plan_cut` as in A | Sonnet | 5 clips |
| D | OpusClip | — | — | **blocked** (section 8) |

All arms share the same transcript, glossary, candidate pool (30 windows), renderer config
(`config/clipsmith/campaign-higgsfield-v2.yaml`), export path and audio (dialogue only). Order in the review page is shuffled
(seed 20261213); the answer key is `REVIEW/answer_key.json`.

**Arm B method difference (documented, not hidden):** Sonnet ran as a subagent inside this Claude Code session (fresh context,
only the input pack folder: shared transcript with sentence indices, the 30-candidate pool in the format the local model sees,
campaign requirements, both skill packs). It never saw arm A's decisions, the 23 campaign moments or the reference-edit
analysis. The subagent was started with the `sonnet` alias; I could not read back its exact model version. Isolation is by
instruction (it has file tools), not by sandbox. Its picks went through the same mechanical gates as the local model's answers
(indices, headline words/fit/brand-safety/grounding, figure ownership, verbatim emphasis, 30–60 s); pick 2 failed the headline
grounding gate ("one guy" read as the number 1) and got the same single retry the local model gets.

## 2. Playable videos and paths

* Review page (open this): `C:\dev\clipping-biz\runs\bench-creative-v1\REVIEW\index.html`
* 24 MP4s in `C:\dev\clipping-biz\runs\bench-creative-v1\REVIEW\clips\` — 20 blind clips (`clip_01..20.mp4`) + 4 polish files
  (`polish1_baseline/improved`, `polish2_baseline/improved`). Review copies are byte-identical to the render outputs (SHA-256 checked).
* Per-arm render outputs (`final\` folders): `runs\bench-creative-v1\armA`, `armB`, `armB2`, `armC`, `polish-A15`, `polish-B11`.
* Preserved: first arm C attempt `armC-v0-snapbug` (harness bug, section 7), all earlier runs, the 14 engine-v2 videos, the 5 originals.

## 3. Validation of the actual files (VERIFIED)

`scripts/bench_verify.py` on the review folder: 24 players in the page, 0 missing paths, 24 MP4s, 0 final-file-gate failures,
0 hash mismatches. Every file: one H.264 + one AAC stream, 0 chapters, decodes to EOF, A/V ends within tolerance, Windows
Media Player's engine reads 0:31–0:58 (30–60 s campaign limit met by all). **Not done:** visual playback in a player and any
listening check — I cannot watch or hear; audio quality, silence-cut smoothness and misheard names are unassessed.

## 4. Four gates (new: `clipcore/readiness.py`, 10 tests)

1. **Technical integrity** — fully automated (file gate + loudness −18..−11 LUFS, true peak ≤ −1 dBTP; the ranges are an ASSUMPTION).
2. **Campaign compliance** — automated items (duration, watermark detected ≥95% of frames, watermark clear of the *assumed* UI
   zones, on-screen #ad drawn, required tags/#ad in the generated caption, captions complete/headline not truncated) plus an
   explicit list of items only a human/owner can confirm.
3. **Editorial readiness** — heuristics: opening (reply to missing question / connective / fragment), complete idea and ending,
   headline present and grounded, entity audit, rendered-text geometry (face/overflow/truncation), speaker switching, and
   (new) *renderer extended the moment beyond the decision*. Outcome `fail | needs_review | pass`.
4. **Creative competitiveness** — never automated: `human_judgment_required`.
Publication is `blocked: gateN` or `awaiting_human_review`; software never says ready. A clip passing gate 1 passes nothing else.

**Circularity warning:** gate 3's opening/ending penalties are the same rules arm A's planner optimises, so A scores better
there partly by construction. Use gate 3 as a list of defects to look at, not as a ranking.

| Arm | Gate 1 | Gate 3 pass / needs_review / fail | Median time to chosen payoff* | Clips overlapping a campaign moment (post hoc) |
|---|---|---|---|---|
| A | 5/5 | 1 / 3 / 1 | 9.0 s | 2 of 5 |
| B | 5/5 | 0 / 1 / 4 | 12.3 s | 3 of 5 |
| B2 | 5/5 | 0 / 1 / 4 | 10.1 s | 3 of 5 |
| C | 5/5 | 0 / 0 / 5 | 27.1 s | 5 of 5 (by construction) |

*Each decision-maker defines its own payoff sentence; Sonnet chose story-style payoffs, so later is not worse by itself.

## 5. What the comparison shows objectively

1. **Candidate discovery is the strongest bottleneck signal (VERIFIED numbers, INFERRED meaning).** The 30-window pool covers
   28.6% of the episode, yet only 22.7% of the seconds in the 23 campaign-curated moments fall inside pool windows; only 4 of 23
   moments are ≥50% covered. That is no better than chance. Independently, Sonnet (which never saw the campaign list) listed
   five strong moments the pool misses; four correspond to campaign moments #9 ($20 plans), #14 (benchmark gaming), #19
   (father's illness / sacrifice) and #21 (hours with son). Caveat: the campaign list is human-curated, not proven performance.
   Three of the 4 moments the pool does contain are "big money number" moments (#1, #4, #5; the fourth is #17, a hot take); the founder-life/emotional moments are absent.
2. **Boundary mechanics hurt every decision-maker.** ASR sentences are unpunctuated run-ons or diarisation fragments, so cuts
   land on "Did" (one-word opening), "000 in a week yeah yeah", "…parkinson disease so um even". Sonnet's unrepaired
   boundaries (arm B) show this most (4 of 5 gate-3 fails); even the campaign's rounded timestamps (arm C) hit it (5 of 5).
   Arm A's planner repairs some of it but still ends a clip on a banter line (clip 10) and opens mid-sentence (clip 07).
3. **Sonnet chose differently, and in ways the owner asked for.** It picked the exit-money-for-family story the owner called out
   (headline "What he did with his exit money"; opening line is the host's question, payoff 8.9 s), a founder-confession story
   and a conflict story; the local model's headlines remain summaries ("4M+ monthly model spend"). Whether those choices are
   *better* needs the owner's ratings; I make no superiority claim.
4. **Rendering has its own defects, equal across arms:** captions sit on the lower face in close-up shots (face_collision in
   A×1, B×1, B2×3; source close-ups already fill 38–46% of the frame height so zoom cannot fix it), and clips open or close on wide shots with a
   tiny face and large headroom (visible in the polish sheets).
5. **Gate-3 false-positive found and fixed in my harness:** numbers like "30k"/"21st" and discourse words ("And", "Yeah")
   were flagged as unverified names; fixed with tests, then the review was rebuilt.

## 6. Transcription and factual verification

**Known/observed errors (VERIFIED in the transcripts of these or earlier runs):** Higgsfield → "Hicksfield"/"Higgs"/"Hicksville", AppLovin → "Apple
Lavin", "Igentic" (agentic), "Kursor" (Cursor), "Yuri/Uri" Milner, "Astra" (unknown true name), "Tesla Model 3" read as a bare
number by the headline checker, "Lee" ("that's it"). A transcript-grounded headline check cannot catch these.

**New module `clipcore/entities.py` (10 tests):** extracts proper-name candidates and classifies each as `verified`,
`verified_correction`, `probable_correction`, `glossary_only`, `common_knowledge` or `unresolved`; verdict `clean | needs_review |
blocked` (blocked = a non-verified name is in the headline). A glossary alias is *not* evidence; independent sources are listed in
`config/editorial/entity-evidence.json` (campaign brief, the public episode listing title, source file name). Never auto-replaces
on resemblance; original and corrected text are kept separate. AppLovin has **no independent source found** (a web search of the
episode summaries does not mention it), so it stays `glossary_only`.

**Experiment (`scripts/bench_retranscribe.py`, 20 clip windows × 3 variants, 66 s on the GPU):**
* Vocabulary biasing (initial prompt **and** hotwords) fixed 4 window-level errors (3 distinct passages): Higgsfield ×3 windows (incl. "Higgs"; two windows are the same passage),
  Cursor ×1. Verified correction requires both biased passes agree, the alias resembles the name AND an independent source exists.
* It also changed 19 of 20 transcripts and has a hazard: `hotwords` echoed the vocabulary list into the text in 2 of 20 windows
  ("AppLovin 20VC Harry Stebbings…" appended to clips that never mention it); the prompt variant produced artefacts ("Why Because",
  "Wise Ph D"). Biasing is supporting evidence only; it must never overwrite the shared transcript.
* "Astra", "Tesla Model", "Yuri" did not move under any variant → they stay `unresolved` → human audio/source check.
* An independent model review is cheap and useful: Sonnet flagged Astra, Igentic, Coursor, "Uri", "that's Lee", "my wife, parents"
  with reasoning and "unverified" where unsure (arm B output file).
**Most effective approach (INFERRED from one episode):** layered — (1) campaign glossary + independent evidence list for names that
matter, (2) uncertainty flags (word probabilities, biased-vs-plain disagreement, model review) to route a name to review, (3) block
the clip if an unverified name is in the headline. No automatic correction. Shared baseline transcript was left untouched.

## 7. Defects found in my own harness during the run (disclosed)

* Arm C moment 2: `snap_to_sentences` shrank the clip to 18 s on an unpunctuated run-on and Clipsmith silently padded it to 57.7 s,
  so the card described footage that was not the clip. Caught by gate 3 ("too short") and the plan-vs-render mismatch. Fixed with a
  red/green regression test; arm C re-run; the first attempt is preserved as `armC-v0-snapbug`.
* Arm C moment 20: the engine produced **no valid headline** (the checker misread "Tesla Model 3"); the clip is shown with no
  headline and gate 3 fails it. This is an engine defect, left visible.
* The machine slept ~74 min mid-run (clock jumped); no result was affected, timings of the affected polish render are not reported.

## 8. Blocked or unavailable

**Arm D — OpusClip (blocked; nothing uploaded, no account, no purchase).** Prerequisites: (1) owner approval to create an account;
(2) owner approval to **upload the campaign source** to a third party — the campaign's source rule says use only the supplied files and
the manifest lists "permission to show internal evaluation copies to third parties" as *unresolved*; I cannot contact the operator,
so the owner would need to resolve it; (3) plan: third-party guides (not verified against opus.pro) say Free = 60 processing minutes/month
with watermarked exports, Starter about $15/month for 150 minutes (cheapest watermark-free), Pro about $29/month for 300 minutes; the source
is 75.7 min, so Free cannot process it whole (UNKNOWN whether a trimmed section is allowed); (4) commercial-use terms of exported clips were
not found; (5) protocol: same file/section, default settings, no manual edits, record processing time and cost, export the 5 best
by its own ranking, then add them to the blind page with neutral ids. Estimated cash: $0 (Free, trimmed) to about $15 (one month Starter);
the $50 cap is not spent without approval.

**Background music (blocked by rights/permission; dialogue only).**
* Observation (INFERRED): the four official examples' quietest 5% of 0.3 s windows is −33 to −45 dBFS versus −50.5 for our same-length
  clip and −53 to −58 for the source room tone — consistent with a continuous low bed or ambience, not proof (`scripts/music_probe.py`;
  needs a listening check). The campaign text is silent on music; spec says `music.allowed: unknown`.
* Built and tested (`clipcore/music.py`, 10 tests): mixing is **refused** unless the spec says music is allowed (unknown ≠ allowed) and a rights record
  for the exact file (sha256) states licence, commercial use, cross-platform use, instrumental, no attribution; sidechain ducking, fades,
  limiter, one audio stream. Ducking verified on a synthetic tone, red/green (with ducking disabled the test fails). No track was downloaded.
* Candidate sources to evaluate (UNVERIFIED terms): Pixabay Content License (its FAQ says commercial/social use without credit; Content ID
  claims can still occur); YouTube Audio Library (no official terms found for non-YouTube platforms).
* To unblock: owner/operator confirms music is allowed on this campaign; owner picks and downloads tracks; a rights record per track; a human listens
  for fit and intelligibility. Any music comparison must be a separate paired experiment.

## 9. Study of the four official examples (VERIFIED from frames/scene detection; purposes are INFERRED)

* Cuts: ex1 13 scene changes in 47.6 s (includes b-roll inserts), ex2 0 in 33.4 s, ex3 0 in 74.3 s, ex4 2 in 43.5 s → mostly one continuous shot with
  few switches; ours: 5–8 speaker switches per ~50 s clip (14 in arm C/B's exit-money clip, because the source itself cuts that often).
* Opening: guest's statement at 0.0 s; headline in a red rounded box over the lower-middle of frame, 2 short lines, left/center; captions at mid-frame, not
  bottom; a dark gradient hides the source's sponsor strip.
* Captions: white, bold, one highlighted word (yellow, sometimes red), short phrases; ex4 uses italic mixed case with kept fillers ("um").
* Supporting imagery: ex1 uses b-roll inserts (laptop, card, server rack); ex4 uses simple drawn icons ("3 JOBS", "TOP 3", clock). We were told not to
  add unapproved footage; drawn text/icon graphics generated by us would not be external footage and are a candidate (not built).
* Purpose (INFERRED): early clear stakes, fewer cuts keep attention on the speaker, text carries the number/qualifier, icons visualise one idea.

## 10. Production-polish demonstration (2 pairs, same moment/cuts/words/headline)

Config only (`config/clipsmith/campaign-higgsfield-v2-polish.yaml`): camera hold 3.2 s (was 2.0), face target 30% (was 26%), caption 80 pt / 14 chars
(was 70/16), outline 8, headline 60 pt. Pair 1 (business: margins, candidate 15): switches 8→6, median face height 0.397→0.411, rendered-text problems 0→0.
Pair 2 (emotional: exit money, candidate 11): switches 14→14 (source cuts), face size unchanged, text problems 0→0. **Honest result: modest, mostly
typographic.** The remaining visible weakness is wide-shot openings/closings and close-up caption collisions, which config cannot fix. No b-roll, music or audio change.
No dynamic reframing was attempted.

## 11. Performance and cost (VERIFIED from run artefacts; `runs/bench-creative-v1/performance.json`)

| Arm | Model inference | Render | Finish+visual QA | Peak local VRAM / RAM | Cost |
|---|---|---|---|---|---|
| A | 391 s (gpt-oss, 9 candidates) | 489 s | ~165 s | 6.1 GB / 24.3 GB | $0 |
| B | 656 s wall, ~199k subagent tokens | 489 s | ~177 s | render only | $0 (subscription session) |
| B2 | same Sonnet answer | 523 s | ~169 s | render only (whisper ran concurrently) | $0 |
| C | 127 s (headlines only) | 328 s | ~124 s | 6.1 GB / 24.9 GB; 76 °C | $0 |

Shared, not re-run: transcription 471 s, candidate generation 4 s, arm-D vote 661 s (recorded). Retranscription experiment 66 s. Hottest GPU reading 76 °C (limit 87).
Human intervention: none per clip; one validation-feedback message (arm B); choosing 5 of 23 moments (arm C). Attempted/rendered/gate-1 valid: A 9/5/5, B 8/5/5, C 5/5/5.
"Editorially acceptable" cannot be counted without the owner: gate 3 = 1, 0, 0 pass (A, B, C) is a defect list, not acceptance. Cost per usable clip is therefore UNKNOWN; cost per rendered clip is $0.

**Hybrid cost estimate (not implemented):** local model/code for discovery, validation and rendering; a premium model only for the ~30 candidates plus short context and the structured decision
(about 10–15k tokens per episode instead of the ~199k this exploratory run used). Price per token was not checked this session; expect cents to low tens of cents per episode (ASSUMPTION).

## 12. What still needs the owner

Moment choice, hook strength, headline appeal, whether stories feel complete, pacing, caption/framing taste, audio, whether the Sonnet or campaign picks are better than the local
model's, and every "would publish" decision. The review page has 1–7 rating fields (empty), notes, export and a reveal button.

## 13. Smallest justified next step

Fix candidate discovery first (upstream of every other fix and measurable): add a whole-transcript scan (local model over transcript chunks, plus the existing signal windows) and measure pool recall
against the campaign-curated set **as a diagnostic on a split** (tune on half, report on the other half). Next in line: face-aware caption placement per shot and punctuation/segment repair. Do not adopt
the premium-model hybrid until the owner's ratings show Sonnet's choices are preferred, because the pool, not the model, limited both arms.

## 14. Tests and commits

Project suite 359 passed (322 baseline + 37 new: entities 10, readiness 10, music 10, editorial +7); Clipsmith fork 452 passed, 1 skipped (unchanged, head `8a506c8`, no fork edits). No regressions observed.
Commits on `bench-creative-v1`: harness `81dfdbd` and the fixes/report commit that follows it (see `git log`).
