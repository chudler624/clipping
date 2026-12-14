# Serhant diagnostic: reviewer calibration, model comparison, audio (2026-12-14)

Branch `diag-serhant-v1` (from `engine-v3-2` at `e190e62`). Cost **$0**. Nothing uploaded, published, submitted, joined, contacted or pushed.
The frozen independent-test results (`runs/v33/serhant/plan*.json`, `runs/v33/REVIEW`, docs/27) and the frozen configuration were **not modified**
(hashes before/after in section 12). New work is in `scripts/serhant_diag_*.py`, `serhant_cmp*.py`, `serhant_audit_dump.py`,
`serhant_discovery_audit.py`, `serhant_planner_limit.py`, `diag_*.py`, `audio_verify.py` and `runs/v34/`.
Evidence labels: VERIFIED (command / file), INFERRED, ASSUMPTION, UNKNOWN. "Assistant judgement" = my reading of the transcript; it is not ground truth.

## 0. Official campaign brief (supplied by the owner 2026-12-14) and source check

Recorded without editing the frozen spec: `campaigns/serhant-insidedeal/brief/official-brief-2026-12-14.md` (the brief, preserved),
`evidence/official-brief-2026-12-14.json` (explicit requirements vs assumptions vs not-specified, source and watermark verification) and a new
`official_brief_2026-12-14` block in `manifest/campaign.json`. The brief is the **owner's transcription**; the Google Doc itself is still behind a sign-in
and was not read or bypassed.

- **Source (VERIFIED by public metadata, no download, no sign-in):** the brief's Drive file is named `IDP - Ryan Serhant Release (1).mp4` with
  **2,263,849,696 bytes**: identical to the local file's name and size. The brief's YouTube episode (Inside Deal Podcast, published 2026-12-03) is **3,074 s**;
  the local file is 3,074.33 s. Not a byte-level comparison (Drive shows no hash), so "consistent", not "cryptographically identical".
- **Watermarks (VERIFIED by looking):** Instagram logo + @insidedealpodcast, YouTube logo + @InsideDealPodcast, TikTok logo + @InsideDealHQ (brief: @insidedealhq; case only).
- **Not specified:** duration, headline, caption animation, music, sound effects, follower minimum. Higgsfield's 30-60 s is not used; the engine's 15-90 s planning range
  and the 8 s retry floor are **engine bounds, not campaign rules** (they also caused two rejections, section 6).
- **New obligations the frozen run did not handle (posting-time, not file properties):** credit The Inside Deal in every caption; YouTube Shorts caption must tell
  viewers to watch the full episode on The Inside Deal's YouTube channel; Instagram needs the owner's analytics screen recording and form upload.
- The 2026-12-13 record said a stated duration/music/disclosure rule would force re-gating. None exists, so the frozen results stand.

## 1. What was rendered (VERIFIED: `runs/v34/diag/`, `scripts/serhant_diag_manifest.py`, `scripts/serhant_diag_render.py`)

The frozen run produced **26 reviewed cuts** (15 V3-path near misses, 11 story-first cuts incl. the one accepted clip). 12 story-first reviews exist; candidate 12 had no cut (7.9 s, under the engine's 8 s floor).

| Item | Number |
|---|---|
| V3-path reviewer-rejected near misses rendered | **15 candidates -> 14 distinct cuts** (V3-19 and V3-29 are the identical cut; both mapped to D03) |
| Additional distinct story-first cuts rendered (cap of five) | 5: SF-15, SF-26, SF-1038, SF-1053, SF-24 |
| Hidden control: the one reviewer-accepted clip (SF-1, derived from the pre-roll teaser) | 1 (D04) |
| **Diagnostic exports (D01-D20)** | **20** |
| Reviewer-rejected candidates represented | 15 V3 + 6 story-first (SF-14 is mapped to the V3-14 export) = 21 |
| Story-first cuts not rendered because of the five-clip cap (nested or different-boundary versions of rendered/other cuts) | SF-4, SF-21, SF-1048, SF-1043 (their V3 counterparts V3-21, V3-1048, V3-1043 were rendered; boundaries differ meaningfully, so the comparison is on the page's Section B) |

Every export keeps the frozen source timestamps and boundaries, headline and production config (Clipsmith preset, FFmpeg/libass), carries **one** platform watermark (Instagram logo + @insidedealpodcast) and
is a **DIAGNOSTIC EXPORT, not publication-ready and not campaign-cleared**. Exports were re-gated without the engine's 15-90 s window (it is not a campaign rule): all 20 pass the file gate; the engine-bounds result is kept in `file_gate_engine_bounds`.
Overlap findings: V3-19 = V3-29 and V3-14 = SF-14 are identical cuts (the latter with different headlines); SF-4 sits inside V3-21 and SF-21; V3-24/SF-24, V3-1048/SF-1048, V3-1043/SF-1043 are the same stories with different boundaries.

## 2. Diagnostic clip table (keys below unblind the review page: read it **after** rating)

| Clip | Cut | Source s | Rendered s | Headline | Export-check flags |
|---|---|---|---|---|---|
| D01 | SF-24 | 2626.4-2644.7 | 18.3 | Serhant AI real estate with bells & whistles | none |
| D02 | SF-1038 | 1531.6-1558.2 | 26.0 | Three recommendations required | none |
| D03 | V3-19+V3-29 | 701.6-759.1 | 57.5 | Simple 2.0: AI agent game changer | ending_differs_from_plan |
| D04 | SF-1 (control) | 0.0-17.7 | 17.7 | Relationships in 20s drive future success. | none |
| D05 | V3-1058 | 811.4-848.8 | 37.3 | AI knows a kitchen renovation 5 years ago | none |
| D06 | V3-24 | 2611.7-2649.6 | 37.6 | Serhant: AI + Real Estate | none |
| D07 | V3-1047 | 549.2-586.2 | 37.1 | Serhant Studios creates Netflix show | ending_differs_from_plan |
| D08 | SF-15 | 2514.6-2533.7 | 19.1 | Let kids fail to build confidence | none |
| D09 | V3-1048 | 2419.9-2455.2 | 33.0 | Unbridled confidence | none |
| D10 | V3-21 | 2948.1-2974.3 | 26.0 | Regret what you did, not what you missed | word_clipped_at_end |
| D11 | V3-6 | 1389.4-1406.7 | 16.7 | Raised $45M seed round | none |
| D12 | V3-13 | 946.6-992.5 | 45.6 | PTO means you pay employees to not work | none |
| D13 | V3-1034 | 1034.9-1054.1 | 17.5 | More mindful with words | none |
| D14 | SF-1053 | 2281.0-2289.7 | 8.5 | Burn your boats shirt | word_clipped_at_end |
| D15 | SF-26 | 1832.1-1870.3 | 36.3 | 20M watched our LA property tour | none |
| D16 | V3-20 | 1637.5-1666.7 | 29.0 | 2M viewers watched live weekly | none |
| D17 | V3-1037 | 366.4-382.5 | 16.0 | Starting a brokerage is dumbest thing ever | none |
| D18 | V3-10 | 2820.0-2838.2 | 17.9 | Park City median home price $4.1M | none |
| D19 | V3-1043 | 490.8-503.8 | 12.5 | we won't buy revenue | none |
| D20 | V3-14+SF-14 | 1139.5-1160.4 | 20.6 | No investor capital at first | none |

Technical verification (VERIFIED, `runs/v34/diag/verify.json`, `export_check.json`, `visual_all.json`): all 20 files = 1 video + 1 audio stream, 1080x1920, 30 fps, no chapters, full decode exit 0 with no errors, A/V start skew 0 ms, loudness -13.8 to -14.9 LUFS, watermark present in every sampled frame.
Export-check flags: 16 of 20 clean; D03 and D07 `ending_differs_from_plan` (above), D10 and D14 `word_clipped_at_end` (0.02 s). Visual check flagged `face_collision` (the headline text box overlaps the detected face box) on **18 of 20**: a known, unfixed placement issue; only a human can say whether it is ugly. The assistant has **not watched or listened** to any clip.

## 3. Story-first versus V3 on the same moments

Section B of the page pairs the cuts per source moment (`runs/v34/audit/pairs.json`, 20 rows over 19 distinct moments): **5 moments have both a V3 and a story-first cut** (V3-14 = SF-14 identical with different headlines; V3-24/SF-24, V3-1048/SF-1048, V3-1043/SF-1043, V3-21/SF-4/SF-21 with different boundaries),
**10 rows are V3-only** (no story-first cut exists for the window) and **4 moments are story-first-only** (SF-15, SF-26, SF-1038, SF-1053). The two planners therefore look at largely different moments, not at the same moments with different editing.
Where boundaries differ, the story-first cut is shorter (SF-24 18.2 s vs 37.9 s starting 14.7 s later; SF-1048 21.7 s vs 35.3 s; SF-4 14.9 s vs 26.2 s). Whether the shorter cut is the better story is the owner's call; the data cannot say.

## 4. Blind review design (VERIFIED by `scripts/diag_page_check.js`)

Section A (D01-D20, shuffled with seed 3407) shows neither the planner, the model, the reviewer verdict, reason nor confidence; those live in `answer_key.json`, which the page loads only when you press "Reconcile with reviewer decisions" and pick the file (or `scripts/diag_reconcile.py`). Ratings (1-5): moment selection, opening hook, headline, story completeness, caption quality, visual presentation, audio quality, overall engagement; decision: publish as-is / minor corrections / substantial corrections / reject; free text. Export is JSON/CSV; reconciliation reports false-rejection candidates. The browser test confirmed that the page text contains no reviewer words, that export works, and that reconciliation runs. **Owner ratings are preferences and perceived readiness, not audience truth.**

## 5. Reviewer audit (independent reviewer = qwen3.5:9b, `think=False`, sees only the clip's transcript and headline)

Method: every reviewer answer was read next to the cut, the two lines before it and the three lines after it (`runs/v34/audit/reviews_dump.md`), then each objection was
classified A (confirmed technical/segmentation defect), B (confirmed campaign violation), C (confirmed editorial-integrity/completeness defect), D (subjective creative weakness),
E (unsupported, contradicted or uncertain). Full table: `runs/v34/audit/classification.json` (39 reviewer objections over 25 vetoed cuts, plus one technical defect the reviewer did not raise).

| Finding | Number |
|---|---|
| Vetoed cuts audited (15 V3 + 10 story-first; the 11th story-first review is the accepted teaser clip, and the 12th reviewed story, candidate 12, had no cut) | 25 |
| Objection "opening unclear to a cold viewer" | 19 of 25 |
| Objection "ending leaves the viewer waiting" | 17 of 25 (11 had both) |
| Objection "headline not delivered" | 1 of 25 (V3-20); two more reasons contradict the reviewer's own `headline_delivered=true` (SF-24, SF-1053) |
| Vetoes that rest on a **single** objection | 14 of 25 |
| Objections by category | A 4, B **0**, C 13, D 12, E 10 (+1 A item found by the export check, not by the reviewer: V3-1047's audio ends mid-question) |
| Objections supported by the transcript | yes 13, partly 6, weak 6, no 11, inconsistent 2, other 1 |
| Cuts with at least one confirmed A/B/C defect | **13 of 25** |
| Cuts rejected only on subjective (D) or unsupported (E) grounds | **12 of 25**; 5 of them on E-only grounds (SF-14, SF-24, SF-26, SF-1038, SF-1053) |

**Answers to the questions asked**
- *Most frequent reasons:* unclear opening (dangling "that/they/it", a fragment, a host question) and an "incomplete" ending (often a finished sentence).
- *Supported by the transcript?* About half. Confirmed examples (one correction made after the export check, below): V3-19/V3-29 start on the tail of the host's question ("never be able to do at any other company?"); V3-1047 ends on the host's
  unanswered question; V3-24 ends mid-anecdote; V3-1043 starts at "Beast of real estate" because the ASR split "I said, I'm the Mr." off; V3-1034 starts "you change anything…" because the
  diarizer put "Did" on the other speaker. Contradicted by the transcript: SF-1038 ("ends without concluding the sentence" - it ends on a finished, punchy sentence), SF-26 ("mid-thought"), V3-13 (a self-contained opening called unclear).
- *Subjective weaknesses treated as mandatory failures?* **Yes, structurally.** The reviewer's prompt makes `accept` require all of headline/opening/ending true, so any single soft objection ("I would like an example", "vague wrap-up", "no elaboration after a one-word answer") is a veto.
- *Campaign requirements that are not established?* **No (B = 0).** No reason mentions length, campaign, watermark, disclosure or brand. It does invent a *visual* requirement (SF-1053: "viewer is left waiting for the visual reveal of the shirt" - the reviewer sees text only) and a *"podcast audience"* reading of "2M viewers" (V3-20).
- *Rejects acceptable clips because they are imperfect?* Yes for several D/E cases (SF-15, SF-24, SF-26, SF-1038, SF-1048, V3-1048); whether they are "acceptable" is exactly what the blind human review will measure.
- *Complete thoughts read as incomplete?* Yes: SF-1038, SF-26, SF-15, SF-24, V3-6, V3-1037 end on a finished sentence.
- *Contradicts itself?* Yes, two ways. (1) Within an answer: SF-24 and SF-1053 give `headline_delivered=true` and then fail the clip for not delivering the headline. (2) **Across identical cuts**: V3-14 and SF-14 are the same cut; the first was judged "cold open clear / ending incomplete", the second "cold open unclear / ending complete". V3-19 and V3-29 are the same cut; the first "ending incomplete", the second "ending complete". Same input, opposite answers: noise, not judgement. **Correction found later:** the exported file for that cut (D03) really does stop mid-sentence (see "Endpoint drift" below), so the V3-19 "ends abruptly" call was right about the *clip* even though its stated reason ("still listing examples") does not match the text, and the V3-29 "complete" call was wrong about the clip.
- *Truncation?* **No.** All 25 reviewer answers parsed (`ok=True`; reviewer runs `think=False`, short outputs). Truncation hit the *story-first planner*, not the reviewer (section 8).
- *Confidence:* the reviewer schema has **no confidence field**; none exists. Not fabricated.
- *Other reviewer weaknesses (INFERRED):* a 9B model judging text only; it "quotes" the wrong phrase (SF-4 cites "fit the most" when the real dangling word is "that"); no host/guest information, so it calls "your life experience" and "Mr. Beast" unexplained.

**Quality of the confirmed vetoes:** 13 of 25 cuts do have a real defect, mostly **segmentation/boundary** defects that the rule-based planners accepted (a cut that starts on a question's tail or ends on a question). So the reviewer is partly doing useful work the planner should do; it is also over-strict on the rest. A single threshold change would hurt either way.

**Endpoint drift (VERIFIED by re-transcription of the exported file and of the source audio):** the export check flagged `ending_differs_from_plan` on D03 (V3-19/V3-29) and D07 (V3-1047) and a 0.02 s `word_clipped_at_end` on D10 and D14. For D03 the whisper pass over the source audio 748-772 s shows the speaker finishing "...set up literally everything I used to do manually is nuts now." at **762.6 s**, while the frozen transcript puts that sentence's end (and the cut) at **759.1 s**: the exported clip stops after "...set up". So the full-episode transcript's sentence-end timestamps can sit seconds before the real end of speech, and the planners cut on those timestamps. This is a defect in the frozen pipeline's timing (INFERRED to be ASR word-timestamp drift on a long, fast sentence; the cause was not isolated), found only because the clips were actually rendered and re-transcribed. D07 ends on the host's question ("...do these business", the question finishes after the cut). The cut-boundary snapping in the frozen engine does not re-check the end against a second ASR pass. This affects 2 of 20 diagnostic exports in a way a viewer would notice; it is a real reason to reject those two files, independent of the reviewer's wording.

## 6. Candidate-discovery audit (`runs/v34/audit/discovery.json`, `scripts/serhant_discovery_audit.py`)

Body = 56.6-3,072.9 s (the first 56 s are the teaser montage and host intro).

- **Pool generator = Clipsmith's heuristic score** (loudness, "hot" words, digits, hook words, fast speech, pitch, motion, topic shift), not an editorial judgement. In the 30 windows, the "numbers" signal fires on **26** and "LOUD" on **27**: signals that fire on nearly everything do not discriminate.
- **Coverage:** the 30 windows cover **52.1%** of the body (16 distinct regions, 14 overlapping pairs); the 60-window pool covers 88.3% but forms only 10 merged regions with **50 overlapping pairs**. 50 of the 60 overlap the first 30, so only **10** were new: the generator has no non-maximum suppression, and ranks 31-60 are shifted copies of the top 30. This explains "only 10 additional".
- **Evaluated windows (40) cover 70.5% of the body**; 24.8% of sentences were never inside an evaluated window. The only large unexamined stretch is **0:57-3:10** (134 s): the March-2020 / New-Hampshire story that opens the interview was never evaluated.
- **Early vs late:** early sections were *not* over-weighted: first third 7 pool windows / 5 votes, middle 12 / 9, last 10 / 8; pool coverage 33.8% / 64.0% / 58.5%. The early third had the *highest rule-pass rate* (8 of 14 evaluated vs 3 of 13 and 4 of 12), which is why the V3 path's near misses skew early.
- **Financial claims:** 13.7% of body sentences contain a money/number term; 16.4% of pool windows do; but the windows with ≥2 votes only 10.1%. The generator tilts slightly toward numbers; the model's votes do not. Hypothesis "the model disproportionately favours financial claims" is **not supported**.
- **Voting is unstable:** five list orders agreed at 0.177; 11 of 60 rubric quotes in the vote were not found in the transcript (10 of the 11 are one repeated paraphrase, "I didn't want to take on investor capital at first").
- **Sonnet's ten moments vs the pool:** 4 of 10 lie wholly inside evaluated windows, 3 partly, **3 mostly or entirely outside** (C5 tractor/AI 0%, B2 38%, B4 39%). Several that *were* inside an evaluated window were reduced by the engine to short fragments (section 7).
- **Engine-bound rejections:** candidate 12 (the $14M house bought after a 13-year-old saw a YouTube video) was judged a complete story of **7.9 s** and rejected for being under the engine's **8 s floor**; candidate 30 (the bootstrapping story, 94.2 s) was rejected for exceeding the engine's **90 s ceiling**. Neither bound is a campaign rule. Both Sonnet arms chose the $14M story as a headline moment.

### The teaser (VERIFIED by text alignment of the transcript, INFERRED for exact splice times)
Sentences 0-9 (0-25.7 s) are a **montage of non-contiguous excerpts of the end of the interview**: lines 0-3 = body 2,958-2,967 s; line 4 is cut at "what you didn't do" (the body continues "…what you didn't learn…"); lines 5-6 jump to 2,977-2,978 s (skipping "Use your 20s."); lines 8-9 come from 3,026-3,039 s. There is a 12.6 s gap before "Welcome back to The Inside Deal" (38.3 s). The reviewer accepted S1 (17.7 s, from lines 0-6) which is itself a **spliced** clip. The same spoken content exists contiguously in the body at 2,948-2,974 s (V3-21, SF-4, SF-21), so those are real body moments, but they duplicate the teaser's content. The teaser is not counted as an independently discovered moment.

## 7. Creative model comparison (EXPLORATORY development evidence; no independent generalization claim)

Same transcript for every arm (`runs/v34/cmp/pack_*/transcript.txt`, interview body lines 14-748, teaser excluded), up to five moments each, none forced. The reviewer was **not** a veto and was not run on these clips; mechanical safeguards were kept (line range inside the body, no overlap inside an arm, headline <= 8 words and two lines, no profanity in the on-screen headline, headline names grounded in the cut text). Each arm's boundaries and headlines are preserved as proposed; identical cuts are merged with the mapping kept.

| Arm | Model and how it ran | Prompt | Result |
|---|---|---|---|
| A | **GPT-OSS 20B** (local Ollama, $0), existing creative skills, num_ctx 32768, think medium, temp 0.2, seed 1 | skilled pack (21,415 prompt tokens) | attempt 1 **truncated at max_output 8192** (278 s); attempt 2 at 16384: 4,279 output tokens, 15,780 reasoning chars, 172 s. 5 moments, **4 usable**: A3 "CFO Calls Brokerage Dumb" is blocked by the grounding safeguard ("CFO" is not in the cut text), left unrendered and not rewritten |
| B | **Sonnet** via the current Claude Code session ($0), same skill material | skilled pack | 5 moments, all usable (exact Sonnet version not readable from the harness; labelled by what the session is) |
| C | **Sonnet** via the current Claude Code session ($0), simple brief (compelling stories, strong openings, natural endings, accurate headlines) | simple pack | 5 moments, all usable after one retry that only shortened a 9-word headline to 8 |

Honest limits: arms B and C were run as isolated subagents (file tools, told to read only their pack), isolated **by instruction, not by sandbox**; the transcript was disclosed only to this Claude Code session, as in the earlier arm-B precedent. A Title Case headline from arm A tripped the engine's name-grounding on ordinary words ("After", "Home"); a sentence-case copy was re-checked (4 of 5 passed) while the on-screen headline stayed as written. Local rubric scores below come from qwen3.5:9b (same family as the reviewer, text only): they are **non-veto creative-weakness scores, not quality ground truth**.

| Clip | Arms | Source lines | Rendered s | Headline | Export-check flags | Local rubric |
|---|---|---|---|---|---|---|
| M01 | C4 | 552-570 | 74.2 | Make the decision, then make it right | word_clipped_at_end | 0.73 |
| M02 | B4 | 608-624 | 74.7 | Teach people to do it without you | none | 0.89 |
| M03 | C3 | 498-513 | 111.9 | 400,000 likes and he closes the office | none | 0.75 |
| M04 | C1 | 417-434 | 73.8 | YouTube video led to a $14 million sale | none | 0.81 |
| M05 | B3 | 269-285 | 42.0 | A valuation is a promise, not a prize | none | 0.57 |
| M06 | B2 | 409-434 | 113.4 | A YouTube video sold a $14 million house | none | 0.81 |
| M07 | C5 | 639-647 | 53.0 | Everyone around you gets a tractor | word_clipped_at_end | 0.64 |
| M08 | B5 | 217-226 | 56.3 | He had to learn what PTO was | word_clipped_at_end | 0.57 |
| M09 | B1 = A1 (identical cut) | 42-57 | 40.3 | His biggest deal died in April 2020 (A1 headline: Deal Died After Market Crash) | word_clipped_at_end, opening_differs_from_plan | 0.62 |
| M10 | C2 | 104-111 | 50.0 | COVID freed talent from non-competes | none | 0.79 |
| M11 | A4 | 170-174 | 46.2 | AI Agent Transforms Listings | opening_differs_from_plan | 0.43 |
| M12 | A2 | 428-434 | 22.5 | YouTube Video Sells $14M Home | none | 0.81 |
| M13 | A5 | 640-647 | 46.4 | AI: The New Tractor | none | 0.75 |

- **13 clips from 10 distinct moments** (15 proposed; B1=A1 merged). Three moments were picked by two or more arms (April 2020 deal; the $14 million house story, three different boundaries: 113.8 s / 73.8 s / 22.5 s; the "tractor" metaphor, one line apart). The $14M story is the one the engine rejected (candidate 12 by its 8 s floor and candidate 30 by its 90 s ceiling, neither a campaign rule).
- **Length:** Sonnet cuts run 40-114 s (median about 66 s) against 13-57 s for the engine's near misses; arm A sits in between (22-47 s). The brief sets no duration, so this is a difference in editorial choice, not a violation, but longer stories carry more risk of a weak middle and need the human check.
- **Local rubric means (n = 4 / 5 / 5, tiny, not a ranking):** A 0.65, B 0.69, C 0.74. The spread is inside the noise of a 9B text-only judge.
- Export flags: 8 of 13 clean. The 0.02 s `word_clipped_at_end` flags are sub-frame clipping of the final word's tail; `opening_differs_from_plan` on M09 and M11 means the spoken opening does not match the planned first line (not investigated further). Needs human listening.
- **Human check, not automated:** M02 ends on a spoken profanity ("fuck yes, that's awesome"). The brief says nothing about language and the engine's profanity rule covers the on-screen headline only; platform policy and the owner's taste decide.
- Mechanical safeguards caught one arm-A headline (A3). No arm-B/C moment needed repair beyond the one headline retry.

**What this can and cannot say.** Models and prompts are confounded (A vs B changes the model, B vs C changes the prompt), n is 4-5 per arm, one episode, the judge is weak, and the human ratings that matter are not in yet. It does show that a model given the whole transcript and a short brief returns multiple plausible, complete, longer stories in one call, including the story the engine's own floor/ceiling threw away, and that GPT-OSS needed a 16k output allowance for the same task.

## 8. Planner output-limit investigation (`runs/v34/planner_limit/results.json`, `scripts/serhant_planner_limit.py`; exploratory, frozen config untouched)

**What happened in the frozen run (VERIFIED from the plan records):** 9 of 30 story-first planner calls ended `OutputTruncated` on the first pass (candidates 19, 4, 5, 22, 8, 9, 11, 20, 25); 3 still failed after two identical retries (8, 11, 20) and candidate 1060 failed three times in the extension: **4 candidates never got an editorial decision**. Configured: num_ctx 16384, max_output 4096, think medium, `format` = JSON schema. A first-pass failure was recorded as `decision.stage="error"` and so counted as a rejection; it was only flagged `infrastructure_failure` afterwards, and 1060 was not flagged at all. The exception propagates out of `run_planner` into stage A's `except`.

**Re-issue of the exact planner prompt (prompt about 1.5k tokens, 1,239-1,572 measured) under three configurations:**

| Candidate | frozen 4096/medium: out tokens, reasoning chars | out 8192/medium | 4096/low |
|---|---|---|---|
| 8 | complete, 2,563 tok, 9,019 | 2,007 tok, 6,472 | 575 tok, 776 |
| 11 | complete, 2,420 tok, 9,236 | 1,917 tok, 6,812 | 841 tok, 1,493 |
| 20 | complete, 1,790 tok, 5,849 | 1,890 tok, 6,060 | 324 tok, 450 |
| 1060 | complete, 1,737 tok, 5,694 | 1,705 tok, 5,574 | 509 tok, 495 |
| controls 19 / 1 (completed in the frozen run) | 2,934 tok / 1,571 tok | not run | not run |

- **The truncations did not reproduce** under the frozen settings: all four completed, with a viable plan, using 1.7-2.6k tokens (limit 4,096; the busiest control used 72%). I cannot say why (INFERRED: sampling/GPU non-determinism; UNVERIFIED: that my reconstruction is byte-identical to the original request). The same non-determinism shows in arm A: the identical prompt used more than 8,192 tokens on attempt 1 and 4,279 on attempt 2.
- **Drivers:** the limit counts reasoning plus answer; reasoning is 3-6x the answer (5.7-10.7k chars versus 1.2-2.0k) and varies widely run to run; the prompt (1.2-1.6k tokens) is not the problem and num_ctx 16384 has ample room. Structured output is small. `think=low` cuts output 3-5x and wall time 3x with viable plans, but its editorial quality was **not measured**.
- **Were incomplete responses treated as editorial rejections?** **Yes in the first pass** (stage "error" counted as a reject); the frozen retry logic and the post-hoc `infrastructure_failure` flag mitigate that, but 4 of 30 candidates still ended without a decision, i.e. 13% of the story-first pool never received an editorial judgement.
- **Smallest justified correction (recommendation only, NOT applied):** (1) record a truncated or errored planner call as `infrastructure_failure`, never as a rejection, at the point it happens; (2) raise `max_output` 4096 to 8192 (median use does not change, only the tail is protected; context fits easily). Do **not** change the reasoning level until a quality comparison exists.

## 9. Music/SFX experiments (the nine files exist: `runs/v32/audio/{burned,exit_money,model_spend}/`; independently re-verified in this session: `runs/v34/audio_verify.json`)

Three reference clips x three versions (A dialogue only; B music; C same music + restrained SFX), identical picture, captions, headlines, framing and watermarks; only the audio differs. All nine are labelled **"Experimental audio - not cleared for campaign submission."** (B and C file names carry `EXPERIMENTAL`). The brief neither permits nor prohibits music or SFX; that is not clearance.

| Story | Length | Style | A / B / C loudness (LUFS) | True peak (dBTP) | Speech-to-music(+SFX) |
|---|---|---|---|---|---|
| burned (original ~31.2 s Burned $10M clip) | 31.23 s | cinematic tension | -14.3 / -14.3 / -14.3 | -4.2 / -3.9 / -3.0 | 22.7 / 22.4 dB |
| exit_money (improved ~23.3 s clip; below Higgsfield's minimum, not a submission candidate) | 23.3 s | emotional | -13.9 x 3 | -4.6 / -4.4 / -4.4 | 22.9 / 22.8 dB |
| model_spend (owner-approved business-insight clip) | 46.4 s (B/C 46.33 s, known 0.07 s shorter) | business documentary | -14.4 x 3 | -1.5 x 3 | 19.5 / 19.2 dB |

VERIFIED: each file has 1 video + 1 audio stream, no chapters, decodes clean; the video bitstream hash is identical across A/B/C per story; dialogue gain inside the mix is 0.999-1.0 after aligning a 5 ms lag. **Rights (documented, not legally cleared):** music = CC0 files (Open Goldberg Variations "Aria", Kimiko Ishizaka; "Burning In The Atmosphere" and "Boredom", HoliznaCC0) whose sha256 matches the provenance records; SFX were synthesised locally with FFmpeg (`generated_sfx_v1`). Nothing was purchased. **Content ID / platform matching is UNKNOWN**, and the campaign's attitude to music is UNKNOWN. The "Boredom" lo-fi track is a weak stylistic fit for the business-documentary slot. The assistant has not listened to any file; whether B or C helps is a human judgement (Section D of the page).
**Completed audio comparisons: 3 (nine playable files).**

## 10. Consolidated review page

`C:\dev\clipping-biz\runs\v34\REVIEW\index.html` (built by `scripts/diag_review_page.py`; opened in the default Windows browser with `Start-Process`; which browser answered is not observable from here). Sections: **A** blind reviewer calibration (20 clips), **B** story-first vs existing planner (from `pairs.json`), **C** creative model comparison (13 clips, model labels in the answer key only), **D** music/SFX (9 files), **E** technical verification and the nine known campaign blockers (`runs/v34/blockers.json`). Ratings and decisions persist in the browser and export as JSON/CSV; reconciliation loads `answer_key.json` on demand. **42 MP4s** are copied into `runs\v34\REVIEW\clips\`; a Playwright (Edge) run loaded all 42 with 0 failures, no page errors and no blind-label leaks, and exercised export and reconcile.

## 11. Restrictions and spend

Actual monetary cost **$0.00**: local Ollama (gpt-oss:20b, qwen3.5:9b), local FFmpeg/whisper, Sonnet through the existing Claude Code session. No installs, external API, purchase, upload of source footage, campaign joining, publishing, submission, contact with campaign owners, push, deletion of earlier outputs or Higgsfield credit use. The frozen config and benchmark results are unchanged (section 12). Only metadata of the owner-supplied Drive/YouTube links was read (no download, no sign-in bypass). New engineering was not separately timed against the ~60 min box (UNVERIFIED); rendering and inference ran in the background. Compute wall times (VERIFIED from logs): diagnostic render 1,615 s; comparison render 1,783 s + 321 s; arm A 450 s; planner-limit run roughly 15 min and local rubric scoring under 10 min (both measured by the tool-call wait, not logged).

## 12. Verification record and answers

- **Frozen configuration:** `freeze-check` after the work: `all_unchanged: true` (`runs/v34/freeze_check_after.json`). Frozen results: sha256 of `plan.json`, `plan_before_retry.json`, `plan_merged.json`, `render_pass1/cards.json`, `runs/v33/REVIEW/answer_key.json`, `runs/v33/REVIEW/index.html` and docs/27 are **identical** before and after (`frozen_results_hashes_before.json` / `_after.json`). `config/campaigns/serhant-insidedeal.json` was not edited; the brief lives in the git-ignored `campaigns/` manifest.
- **Reviewer thresholds** were not changed or relaxed.
- **Tests:** full project suite 446 passed (444 before + 2 new in `tests/clipcore/test_diag_reconcile.py`) (the reconcile script was written before its tests: not strict TDD).
- **Remaining campaign blockers** (`runs/v34/blockers.json`): no clip has human approval; the Google Doc was not read (owner transcription only); music/SFX permission and Content ID unknown; caption text (#TheInsideDeal #SamSchneider, credit The Inside Deal, YouTube Shorts watch-the-full-episode line) not drafted or approved; paid-promotion disclosure wording is a project default; watermark byte-equality with the official folder unverified; nothing watched or listened to by the assistant; Instagram needs the owner's analytics screen recording plus form upload, and the 0.8% engagement and 40% Tier-1 view rules can only be known after posting; an eligible page and explicit owner approval are required before any posting.

**Where the bottleneck appears to be (INFERRED from the data above; not proven until the human ratings are in):** it is more than one thing. (1) *Excessive/noisy reviewer rejection:* about half of 25 vetoes rest on soft or unsupported grounds, identical cuts got opposite verdicts, no objection cited a campaign rule; but 13 of 25 cuts did have a real boundary defect the planners should have caught. (2) *Engine bounds, not campaign rules,* removed the best-known long story and the best short one. (3) *Discovery coverage:* 24.8% of the body was never evaluated, the pool has no overlap suppression, and 3 of Sonnet's 10 moments sat mostly outside evaluated windows. (4) *Planner infrastructure:* 4 of 30 story-first candidates got no decision. (5) *Timestamp drift* ships clips that end mid-sentence. Model intelligence is the least established factor: Sonnet arms and GPT-OSS gave comparable-looking proposals by a weak judge.

**Recommended next step:** the owner rates the blind page (Section A first, then C), exports the ratings and reconciles. Then decide one change at a time, in this order: fix the infrastructure failures (record truncation as infrastructure, `max_output` 8192), remove the 15-90 s and 8 s engine bounds from the *selection* path, add an end-of-speech check after rendering, and add overlap suppression to the pool. No engine revision starts until the owner has reviewed.
