# Creative engine, iteration 2: Version D, automated generalization test, revisions, preferences (2026-12-18)

- **Branch:** `creative-director-poc`; worktree `C:\dev\clipping-biz-creative`.
- **Not deployed.** The live app (:8765), the main tree and the pilot worktree were not touched.
- **$0 spent.** Nothing posted, submitted or pushed.
- **Nobody has listened to the new clips.** Every judgment below comes from frames and measurements.

## 1. What to watch

Open `C:\dev\clipping-biz-creative\runs-poc\REVIEW\v2.html` in Chrome.
- The original A/B/C page (`index.html`) now has **Version D as a fourth column**.
- A, B and C are byte-identical to before.

| Clip | Content | File to watch | Made by | QA |
|---|---|---|---|---|
| **D** | P03 Serhant (business insight) | `D-v3.mp4` (34.8 s) | Director, then critic, then engine fixes | all checks pass |
| D revisions | Your example-style requests | `D-v4` … `D-v6`, rollback `D-v7` | Revision interpreter | all pass |
| **G1** | Personal story / advice (Serhant, the "regret" segment) | `G1-v2.mp4` (37.6 s) | Director, then engine fixes; critic: ship | all pass |
| **G2** | Business insight (Higgsfield: no product-market fit, $10M of $16M burned) | `G2-v3.mp4` (43.3 s) | Director, then critic, then engine fixes | all pass |
| **G3** | Numbers (Higgsfield: $99 a month to $6M a year) | `G3-v4.mp4` (34.5 s) | Director, then critic, then engine fixes | all pass |

**"All pass"** covers, measured on each file:
- 1080×1920, square pixels, 30 fps, full decode with no errors;
- no black or frozen frames;
- −14.2 to −14.4 LUFS, true peak ≤ −1.4 dBTP;
- watermark visible at every 0.5 s sample;
- no text or graphics over a face core;
- nothing outside the safe width.

**Music:** in every clip, the bed is calibrated to 12.0–12.6 LU under the voice, measured from separately rendered stems.

## 2. How the clips were made, honestly

**I wrote no clip-specific plan.** Each clip went through this pipeline (`creative/auto.py`):
1. **Read stage (Claude).** A separate Claude Opus 5.5 instance received only the generic director instructions (`creative/director/director.md`) and that job's request file. It wrote a story read, chose an approach, and listed asset needs.
2. **Candidate fetch (code).** Licensed images were fetched from Wikimedia Commons, Openverse and the local rights-recorded library.
3. **Plan stage (Claude).** The director looked at the contact sheets and the source-camera shot map, then wrote the plan.
4. **Deterministic validation.**
5. **Render and QA.**
6. **Critic (Claude).** A separate Claude instance reviewed frames of the rendered video and proposed bounded patches.
7. **Patch and re-render.**

**What was in-session rather than unattended.** Each Claude stage ran as a subagent of this attended Claude Code session: the `session` provider (§6). The headless provider is built but disabled.

**Where I intervened, and only at engine level.** When frames or critics exposed a renderer or layout defect, I fixed the engine, added tests where it was logic, and re-rendered the same plan. Each such version is labelled "re-rendered with engine fixes, same plan". The superseded runs are kept in each job's `superseded_*` folders.

| Fix | Prompted by |
|---|---|
| Shot-aware tracking; wide or two-person camera angles shown as the full frame over a blurred fill, instead of a crop on an empty chair or microphone | Critic G3, my frame review of G2 |
| Clip head and tail never cross a source camera cut | Critic G1 |
| Counters land on the spoken number | Critic G3 |
| Music calibrated to a target margin instead of a raw gain | Critics G1, G2, G3: beds were 15–17 LU under the voice |
| Captions lowered only where the chin would reach them, capped above the watermark; stamps clamped inside the safe width | QA and critic D |
| Band tiles fit long text; bands enter just before their first tile | Frame review D, critic G2 |
| Hook placed below the disclosure; kinetic lines hide duplicate captions; disclosure larger | Frame review G2, critic G2 |
| Director gets a source shot map (who the camera shows) and chooses exact clip boundaries | G1's first run ended on the host |
| Local asset library as a candidate source | D's first plan had 1 photo while good, licensed photos sat on disk |
| Anchors robust to Whisper word splits ("go -to", "brother -in -law"); BOM-tolerant response files | Director check failures |

## 3. What the automated director decided

Each director read the content and chose differently:

**D: numbers-led.**
- Opens on a 20,000,000 counter band.
- A documentary insert of the actual Times Square COVID lockdown (Dec 31, 2020, CC BY 4.0).
- A list band (sellers / developers / video).
- A Manhattan split panel.
- SOLD stamps on "selling and selling and selling".

**G1: speaker-led advice.**
- The Memorial Sloan Kettering building as a split panel.
- Two bands of the rotations and career paths he names.
- With the shot map, it ended the clip before the camera cuts to the host.

**G2: confession with numbers as the spine.**
- "$10M burned out of $16M raised" counter.
- "Hype / Narrative / Attention" tiles.
- Covers the wide two-shots with text instead of leaving the wrong person on screen.

**G3: counters as the image** ($99 a month, then 6 million a year). It kept one wide two-shot deliberately as the host's listening reaction.

**B-roll hierarchy in action: the directors rejected images rather than settle.**
- a "Bravo" logo with unrelated anniversary text;
- a Johnny Bravo cartoon logo;
- a satellite image of the 2022 Pakistan floods returned for "COVID New York";
- generic LA houses for "our LA property tour";
- buildings that "wouldn't read as MSK".

**The validator enforces the same.** On-screen text may only name what the image's own metadata confirms (it rejected "Bravo as a network" over a generic TV). The same image or a near-duplicate can't be used twice in a clip.

**Limit (the main one): free, licensed images of exact entities barely exist.** No usable images of Ryan Serhant, SERHANT., Higgsfield or its product came back. Openverse rate-limited us repeatedly.
- So G2 and G3 use graphics and the speaker only, and D uses two photos.
- The system **chose not to fill the gaps with generic stock**, as you asked. The cost: visually lighter clips.
- The fix is better sources:
  - campaign brand kits and logos (many campaigns supply them);
  - your own photos;
  - Pexels/Unsplash keys (free; owner accounts);
  - a paid editorial library, if you ever want one.

## 4. Natural-language revisions (on D)

| Request | Interpreter | Result |
|---|---|---|
| "Lower the background music slightly." | Rules (no Claude call) | v4: music target 12 → 15 LU; measured 14.9 LU. Decisions D1–D5 byte-identical. |
| "The heading on the list … says 'Then COVID hits' … change it to something that fits." (at 16.5 s) | Claude | v5: one op, D3 heading becomes "What our clients said". Everything else identical; music present. |
| "Replace the B-roll at 27 seconds with something more relevant." | Claude, then a search, then Claude | **No change, with an explanation.** The pool held only generic skylines. A new search for Serhant/SERHANT. found nothing licensed. It refused "8 Spruce Street" because it "would wrongly suggest it is his property". |
| "Make the transition into the Times Square photo smoother." | Claude | v6: the insert now dissolves in over 0.6 s instead of zooming. Everything else identical. |
| Rollback to v3 | Code | v7: plan identical to v3. History kept, nothing deleted. |

**Guarantees, enforced by code.** `creative/patch.py` refuses any patch that changes something it didn't target. Music, captions, the headline and unrelated decisions stay byte-identical. Tests: `tests/creative/test_patch.py`.

**The app bug is fixed in this branch.** In `app/backend/interpret.py`, revisions silently dropped music, SFX, edits, the watermark and the disclosure.
- They are now carried forward; timed edits follow a new start, and anything removed is reported.
- Written test-first: 4 new tests; app suite 934 passed, including the byte-identical P05 render.

**Not built yet:** selecting a timestamp or element in the app's UI. The pipeline accepts `--at` and `--element`; the Review Studio integration comes in Phase 3.

## 5. Preferences and learning

**Store:** `config/creative/preferences.json`, with CLI `python -m creative.prefs list|add|confirm|retire|learn|resolve`.

**Your PoC feedback became 9 global preferences**, plus 1 Serhant campaign rule (no AI imagery), each with source and date:
- B's pacing and flow;
- no small popping squares;
- split as a technique;
- subtle ducked music;
- the B-roll hierarchy;
- never imply specificity;
- smooth transitions;
- intentional SFX;
- revisions preserve everything else.

**How it works:**
- The director and critic receive the preferences that apply, most specific last.
- Every revision is logged with its clip.
- A pattern becomes a *proposed* global preference only after it recurs on ≥3 different clips, and it stays inactive until you confirm it.
- Clip-specific corrections never generalize on their own. Tested.

## 6. Running without an attended session (`docs/creative-engine/runtime-and-cost.md`)

**Verified 2026-12-17 from official pages.**
- Headless `claude -p` with `claude setup-token` / `CLAUDE_CODE_OAUTH_TOKEN` is documented "for CI pipelines, scripts".
- A local tool used only for your own business, on the unmodified binary with your own token, is **arguably permitted, but not explicitly confirmed for this case**.
- It would not be permitted if shared, resold or offered to others.
- Subscription limits assume "ordinary, individual usage". Your plan's caps are UNKNOWN.

**Built:** the `claude_cli` provider (`creative/provider.py`).
- Restricted tools.
- Refuses to run if an API key is set, because it would bill the API.
- Never uses `--bare`.
- Records cost and usage fields.
- **Disabled** until you decide.

**The API provider is a stub, also disabled.**

**Measured in this test:**
- 19 Claude calls, ≈1.5M tokens in total. Per call: read 72k, plan 88k, critic 77k, revise 75k, mostly the fixed Claude Code subagent overhead. The requests themselves are 4–13k tokens plus images.
- Claude time 37–107 s per stage.
- Render 75–106 s per version.
- Candidate fetching 2–20 min per clip, dominated by rate limits.

**Estimated cost per clip via the API** (≈50k in, 15k out per director-plus-critic cycle): ~$0.25 with Sonnet 5.5, ~$0.50 with Opus 5.5; revisions ~$0.03 each. This is an estimate, not billing.

**Reliability note.** Three times, an instance edited its own response file with a shell command instead of its file tool. That's harmless, but outside its allowed command. The headless provider's tool allow-list prevents it.

## 7. Nate Herk kit (`docs/creative-engine/herk-kit-assessment.md`)

- **Adopted:**
  - 40 editorial rules, in our own words, from his measured `EDITING-PLAYBOOK.md`;
  - the animated split with the speaker reframing smoothly;
  - the documentary photo family;
  - odometer-style counters;
  - list tiles that land on spoken words;
  - "every owner note becomes a rule".
- **Not adopted:**
  - brand clones and AIS assets;
  - paid AI imagery and voice;
  - CDN GSAP and network fonts at render time;
  - the legacy karaoke and "always animating" style;
  - his roughly 50% full-B-roll budget: interview clips here are carried by the speaker.

## 8. Known weaknesses (for your review)

- **Visual density.** D has quiet stretches (4.7–12 s, 19–25 s). G2 and G3 have no photos at all. The B-roll supply, not the director, is the limit.
- **Wide two-shots.** These are now shown as a letterboxed full frame over a blurred fill. It's safe, and less immersive than a true reframe.
- **Higgsfield source.** It carries burned-in sponsor marks ("Model ML", "Flex") at the bottom of the set, often partly cropped.
- **Audio.** The music is your Meta track: Instagram/Facebook only. Both briefs are silent on music, so every clip carries a "not cleared for submission" warning. Only one track exists, so every clip sounds alike.
- **Speaker labels.** Speaker identity comes from automatic diarization and can be wrong.
- **Reviews so far.** Critic scores were 2–4 out of 5 before fixes; nobody re-scored after. Your judgment is the real test.

## 9. Decisions for you

1. Watch D and G1–G3. Does this reach roughly 90% of publishable for these kinds of segments? What's the biggest remaining gap?
2. B-roll sources:
   - confirm the Unsplash email;
   - optionally add free Pexels/Pixabay keys;
   - say whether campaign brand kits and logos may be used as B-roll.
3. Runtime:
   - enable the headless provider on your subscription (run `claude setup-token`, then a 3–5 clip trial), or
   - use an API key with a monthly cap, or
   - stay attended.
4. Approve Phase 3, the integration into the app. Not before you've reviewed these.
