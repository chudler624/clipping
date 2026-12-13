# Engine v2: before/after report (2026-12-13)

**Open:** `runs/engine-v2/REVIEW/index.html`. It has three folders of MP4s, a check image per clip, and links to the
untouched baseline files.
- `A-same-five/`: the same five source selections as the rejected baseline, re-decided and re-rendered by the engine
  (v2.1).
- `B-holdout/`: the **clean holdout**: the untouched section 3318 s to the end, frozen engine v2.0, chosen before
  tuning.
- `C-holdout-postfix/`: the same holdout pool after the v2.1/v2.1.1 fixes. **Not a clean test**, because the fixes
  were found by looking at B.

No clip got a per-clip override, a hand-set timestamp or a typed headline. Nothing is approved for publication;
creative quality and audio need the owner. Spend: $0. Nothing installed, posted or submitted. Originals preserved.

Holdout limitation: it is the same episode, speakers and studio (no independent authorized episode exists), declared in
`config/holdout/higgsfield-20vc.json` before tuning (commit `89a3642`).

## 1. What changed in the engine

| Area | Change (all tested; fork patches listed in `C:\dev\clipsmith\PATCHES.md` 3-5) |
|---|---|
| Export | Every encode maps exactly one video + one audio stream with `-map_chapters -1 -map_metadata -1 -dn -sn`: in the Clipsmith fork (`clip_command`, where the chapter track entered) and in the watermark export. 30/50 ms audio fades at the clip edges. |
| Final-file gate | `clipcore/deliverable.py` checks the **actual MP4**: movie header and every track header read by our own box parser, stream inventory, chapters, video/audio ends vs the edit plan, A/V end difference, campaign limits on every declared duration, and decode through EOF with a frame count. Tolerance is 0.10 s for each of plan, A/V and container (documented in the module). Windows Media Player's own engine (`WMPlayer.OCX`) reads each final file's duration. |
| Rules from the reference edits | `scripts/reference_edits.py` transcribed the 4 official edits and aligned them to the source word by word. All open on the guest's own statement at 0.0 s. The key claim lands early. There is no speed change (word-gap ratio 1.000). Long silences are shortened (e.g. 2.5 s → 0.6 s) while every word, fillers included, is kept. One example skips whole passages; we don't copy that. These are recorded in `config/editorial/rules.json`. |
| Moment and cut planning | `clipcore/editorial.py`: <br>• **Payoff-anchored planning.** Every opening within 20 s of the payoff is scored. Penalties: replying to a missing question, connective opening, fragment opening, setup over 10 s, payoff after half the clip, mid-thought end. A self-contained statement gets a bonus. <br>• **Endings.** Each clip ends on the moment's main speaker's complete sentence, before the next topic. <br>• **Unpunctuated ASR.** Run-ons are split at segment ends and pauses, and a speaker change can't fall mid-sentence (diarizer-flip smoothing). <br>• **Records.** The first spoken line, time to payoff, time to the key figure, and why the cut starts and ends there are written down. |
| Model pass | `skills/clip-editorial` 0.1.0 (separate from the frozen benchmark pack). gpt-oss proposes: payoff line, context line, headline, emphasis words, a 1-10 editorial score. Code checks each proposal: <br>• the payoff must lie inside the selected moment; <br>• headline numbers and names must be stated in the lines; <br>• **figure ownership**: "we're gonna be over 100 billion" belongs to the speaker's company, not to AppLovin named nearby; <br>• the headline must fit two lines and be brand-safe. <br>A failure goes back to the model once. A misattributing *reason* is recorded and hidden, never shown. |
| Captions | Fork patch 4: phrase groups (punctuation, pauses, ≤ 16 characters, never ending on "the/to/of/…"). At most one highlighted word per line, ≥ 2 s apart (numbers, glossary names and the model's checked emphasis words). Pop-in, Arial Black uppercase (static system font). A campaign glossary fixes brand spellings (e.g. "Apple Lavin" → AppLovin), and split figures are merged ("$10 ,000" → "$10,000"). |
| Framing | Fork patch 5: <br>• **Face-size zoom.** Typical face about 26% of the frame height, largest under about 33%, so tight close-ups are left alone. <br>• **Composition.** Eyes on a line at 36% of the height, vertical position changes only at cuts, forehead always kept. <br>• **Source overlays** (20VC logo, sponsor strip) are detected once per source (stable in ≥ 90% of samples) and kept fully out. When that's impossible: a small sideways slide, else the least-visible position. Uncleared segments are reported. |
| Visual check | `scripts/visual_check.py` + `clipcore/visual_qa.py`: <br>• each caption, headline and disclosure event is rendered alone through libass and its pixel box measured; YuNet finds faces in the final MP4 at the same moments; <br>• the boxes are checked for overflow, more than 2 lines, overlap with the watermark, overlap with the eyes-to-mouth area, and overlap with the platform UI zones (an **assumed** template); <br>• the drawn headline is compared with the intended text, and every spoken word in the clip with the drawn captions; <br>• a check image per clip is saved. |
| Audio | Dialogue only. No track with verified rights is on disk and the campaign's music stance is unknown, so no music bed was added. Pause-only splices have 10 ms fades; −14 LUFS normalization. **No listening check was performed** (I can't hear). |

## 2. Tests and actual file checks

- **Tests:** project 322 passed; Clipsmith fork 452 passed, 1 skipped.
- **Red-then-green regressions:** the chapter-leak export (synthetic chaptered source, reproduced 3 s → declared 18 s), plus the editorial, framing, caption and pairing rules.
- **Regression test on the rejected files:** it rejects baseline 01/03/04/05 for stream inventory, chapters, container duration and campaign duration, and 02 for stream inventory.
- **Every MP4 in `REVIEW/` (14 files)** passes the gate:
  - exactly `video:h264 + audio:aac`, 0 chapters;
  - audio and video ends within 0.08 s of each other;
  - the movie header equals the media end;
  - decoded frame counts match.
- **Windows Media Player (`WMPlayer.OCX`)** reads 0:32-0:54 for them, versus 1:01:24 / 42:37 / 27:53 / 54:33 for baseline 01/03/04/05 (re-measured). This is the player engine's duration read. I did not watch playback.
- **Visual check, same five (v2.1):** 0 problems.
- **Visual check, clean holdout (v2.0):** 2 truncated headlines plus 1 headline over a face's eyebrows (B-02). That check was added after the first holdout pass and run again on the same files.
- **Visual check, baseline:** the disclosure sits in the assumed top UI band, and the old watermark position enters the assumed bottom UI zone.

## 3. Same five selections: before → after

Payoff timings are seconds into the clip. "Headline figure" = when the headline's number is first spoken.

| Selection | Baseline (rejected) | Engine v2.1 |
|---|---|---|
| 1 | WMP 1:01:24, gate FAIL. Opens "Where are you at revenue-wise today?"; payoff 9.1 s; headline "$1B annualized revenue in 18 months" figure at **22.1 s**; ends on Harry's next question (mid-thought) | WMP 0:52, gate pass. Same opening; payoff 9.3 s; headline "We crossed 1B in annualized revenue" figure at **11.3 s**; ends on Alex's complete sentence; no penalties |
| 15 | WMP 0:51, gate FAIL (chapter track). Payoff 5.2 s; headline figure 16.1 s; ends "…core feature of the business, know?" | WMP 0:47, pass. Opens on Harry's margins question; payoff 5.3 s; headline "Margins over 80% with open models" at 9.4 s; ends at the end of Alex's turn |
| 29 | WMP 42:37, FAIL. Opens "What I'm constantly seeing…" (a reply to a missing question); $4M payoff line at **35.1 s**, figure at 40 s; headline figure at 46.3 s | WMP 0:40, pass. Opens "…a person on the team spends over $10,000 a month on various models"; $4M payoff at **15.2 s**, headline figure 20.5 s. Still flagged: long setup, connective opening |
| 23 | WMP 27:53, FAIL. Opens "That's one aspiration."; the model's reason said "Higgsfield is worth $200B" | WMP 0:54, pass. Opens "And second aspiration is obviously AppLovin."; payoff 2.7 s; headline "AppLovin worth over 200B" (grounded, figure-ownership checked) |
| 3 | WMP 54:33, FAIL. Churn moment; headline figure 43.8 s; opens on Harry's question fragment | WMP 0:53, pass. The engine chose the $6M-from-$99 story inside the same selection (not like for like). Payoff 19 s; flagged: long setup, mid-thought end at the length limit |

## 4. Holdout (B, clean, engine v2.0)

| Clip | First spoken line | Payoff (s) | Headline (as drawn) | Measured issues |
|---|---|---|---|---|
| 01 | "Remember that I come from Asian family." | 1.8 (figure 6.6) | Made over a / million dollars | none |
| 02 | "valuable, like the familiarity." (**mid-sentence opening**) | 7.9 | Most social media / content will be AI… (**truncated**) | headline over eyebrows; ends on a comma ("…millions of views,") |
| 03 | "When Snapchat was worth 80 billion dollars…" | 0.0 (figure 2.3) | Snapchat was worth 80B | none |
| 04 | "You know, Alex is now the CEO of Muse…" | 6.0 (figure 9.0) | Effective buy for / 0.5% of market cap | source overlay not kept out for 0.1 s |
| 05 | "Do you want to be public?" | 2.9 | Hicksville could / outgrow Apple, Avina… (**truncated; ASR names**) | "Hicksville"/"Apple Avina" = Higgsfield/AppLovin misheard; not in the glossary |

Holdout pipeline:
- the Clipsmith pool held 15 candidates;
- the frozen arm D vote took 471 s;
- 9 candidates were shortlisted and given the editorial pass (117 s);
- 5 were picked, with no per-clip edits.

**C (post-fix re-run, not clean):**
- All headlines are drawn whole.
- One candidate's headline "Top sales leader, no bullshit" was rejected by the new brand-safety rule.
- The picker now keeps a 1 s gap, because Clipsmith silently dropped a touching moment in the first post-fix run.
- Only 4 non-touching, verified moments remained, so C has 4 clips.
- The ASR name errors remain ("Hicksville > Apple, Avina").

## 5. Remaining misses (honest list)

1. **ASR name errors reach headlines and captions** when the misspelling isn't in the campaign glossary (holdout 05; C-02 opens "I prefer Chad Pete's.", probably a mishearing I
   can't confirm without listening). Grounding checks text against the transcript, so it can't catch an error that is in the transcript. Needs a better transcript (owner listening, or fuzzy brand-name matching) before publication.
2. **Openings and endings inside unpunctuated stretches**: holdout 02 starts mid-sentence and ends on a comma. The run-on splitter can still cut a sentence.
3. **Zoom is one value per clip**: in Harry's medium shots there is still generous headroom and desk when the clip also has tight close-ups.
4. **Some headlines are flat or only partly informative** ("Made over a million dollars", "4M+ monthly model spend" without the "$" and without context). Grounded is not the same as compelling.
5. **Selection-level weakness**: selection 3 (now the $6M story) and selection 29 still carry setup/ending penalties. The ranking surfaces them; rerender mode renders them anyway because the selections were fixed.
6. Headline over a face's eyebrows in one holdout clip (detected; no automatic re-layout yet).
7. The UI zones are an assumption, not platform specs. Audio is unheard. No b-roll or music (by policy).

## 6. Measured vs needs human judgment

**Measured (deterministic, from the files):**
- stream and container integrity, durations as Windows reads them, and decode;
- caption, headline and disclosure geometry against faces, the watermark and the assumed UI zones;
- the drawn headline vs the intended text, and caption word completeness;
- watermark presence (every sampled frame), loudness;
- opening line, payoff/figure timing and editorial penalties (rules from 4 reference edits);
- number/name grounding against the transcript.

**Needs the owner:**
- whether the moments are actually engaging;
- whether the headlines make you want to watch;
- framing taste and pacing;
- audio quality and the smoothness of pause splices;
- correct spelling of names the ASR may have misheard;
- whether this matches the reference edits' feel.

The model's 1-10 editorial score is a ranking signal, not proof of creative quality or of views.

## 7. Runs, time, hardware, spend

- **Same five (v2.1):** editorial pass 64 s (gpt-oss, peak 6.1 GB VRAM, 74 °C), render 314 s (CPU x264, peak CPU 84%, RAM 16.4 GB, 65 °C), finish + visual check about 4 min.
- **Clean holdout:** prepare 124 s (Clipsmith log), arm D vote 471 s (peak 6.1 GB VRAM, 82 °C; limit 87 never reached), editorial 117 s, render 246 s.
- **Post-fix holdout:** editorial 199 s, render 197 s (pool and votes reused).
- **Model state:** unloaded after every pass; the GPU was idle at the end.
- **Spend:** $0; no paid API, no installs or new models, no account, nothing published or submitted.

**Versions:** project tags `engine-v2-frozen` (holdout B), `engine-v2.1`, `engine-v2.1.1` (C) on branch `engine-v2`. The
fork is tagged `engine-v2-frozen` (no fork change after it). After the freeze, only a path-handling fix (`05ab082`,
no logic change) went into the frozen tag before the holdout ran.
