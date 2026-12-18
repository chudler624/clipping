# Creative editing engine: Phase 1 assessment and Phase 2 proof of concept (2026-12-17)

Branch `creative-director-poc`, worktree `C:\dev\clipping-biz-creative`, created from `app-pilot-wt` (`ed3b6ac`). Local only.

- Spend: $0. Nothing was installed, published, submitted or pushed.
- The live app on :8765, the main tree and the pilot worktree were not touched.

**Labels.**
- VERIFIED: checked by command, file or render in this session.
- INFERRED: reasoned from verified facts.
- UNKNOWN: not established.
- Creative judgments below are mine, made from frames and measurements. **Nobody has listened to Versions B or C.**

## 1. The answer first

**Review the videos first.** Open `C:\dev\clipping-biz-creative\runs-poc\REVIEW\index.html` in Chrome. It plays A, B and C side by side, with each version's measured checks and its list of creative decisions.

| Version | What it is | Duration | Measured editing | File |
|---|---|---|---|---|
| A | The app's existing approved output (P03 v1, unchanged; sha256 identical to the original) | 36.3 s | 1 shot, 0 cuts, a headline box for 3.5 s, captions | `runs-poc\REVIEW\A.mp4` |
| B | Speaker with lower-half cards. This is the grammar of the campaign's own example edits (refs 01/03/04) | 35.1 s | 8 shots (face-tracked punch-ins), 12 decisions; see below | `runs-poc\REVIEW\B.mp4` |
| C | A different approach: cold open on the payoff, a stacked split screen with a continuously cut B-roll lane (ref 02), and a ducked licensed music bed | 37.7 s | 10 shots, an 18-photo lane, 7 decisions, music | `runs-poc\REVIEW\C.mp4` |

Version B's 12 decisions:
- a hook pill;
- a live counter (0 → 20,000,000);
- photo cards;
- a list that builds as each item is spoken;
- 2 full-screen cutaways (COVID-era Times Square, New York);
- SOLD stamps on "selling and selling and selling";
- a silent extreme close-up for "thank you";
- 15 CC0 SFX, no music.

**Technical checks, independently measured on the final files (VERIFIED, `creative/qa.py`).** B and C both pass every check:
- 1080×1920, square pixels, 30 fps, H.264 High, AAC 48 kHz;
- full decode with zero errors;
- no black or frozen frames;
- −14.2 LUFS, true peak ≤ −1.4 dBTP;
- watermark present on every 0.5 s sample;
- no text or graphic over the face core;
- nothing outside the safe width.

**Background audio level.** C's music and SFX stem sits 12.0 LU below the dialogue; B's SFX sit 16.9 LU below it. Both were measured from separately rendered stems.

**Build time** on this laptop: B 72–86 s, C 109–123 s per 35–38 s clip, fully local.

**My verdict, to be confirmed by watching and listening.** B and C are materially more edited than A:
- A visible change roughly every 2–4 s, against none in A.
- Every visual is tied to a spoken word within ±0.3 s.

**Recommendation: B's grammar as the default.** It matches what the campaign itself publishes and keeps the speaker on screen 91% of the time.

C is the more "produced" option. Its weaknesses:
- three similar Manhattan skylines in a row (27–32 s);
- one Times Square photo full of third-party ads;
- its quality depends heavily on having enough relevant B-roll.

**This is the creative approval gate.** Phase 3 (integration) is not started and should not start until you have watched these and chosen a direction.

## 2. Phase 1: the existing app (audited read-only, `app-pilot-wt`)

**What already works.**
- Clip selection: the Claude editorial stage, attended.
- Face-tracked reframing.
- Captions, headline and watermark.
- Story Edit (a planner on qwen3.5:9b), with a technique catalog of 16 entries: 5 offered to the model, 2 retired by you.
- A dialogue-first music mix with sidechain ducking and stem measurement.
- An asset library with a rights model and gates.
- A frame-diff edit verifier.
- Review Studio, revisions, approvals bound to sha256, Ready to Post.

**Architectural limits that block "professional" editing (VERIFIED in code).**
1. **No timeline.** A clip is one hand-written FFmpeg filter string in the fork (`clipsmith/scripts/clipper/render.py:315-425`). Its layers are fixed: crop, zoompan, video-only cutaways switched by `enable=`, static libass cards, captions. Every new technique costs a fork patch plus two validators.
2. **No image or alpha-video layers**, no positioned or scaled inserts, no Ken Burns, no picture-in-picture, no split screen. Graphics are two libass kinds, one at a time, at most 6 s.
3. **Cuts are one contiguous sentence range.** No cold open or reordering in the app. Edit times are estimated from SRT character positions, not word timestamps.
4. **Audio is a single bed added after the fact.** No onset or beat analysis; SFX only at edit starts.
5. **The Story planner is a local 9B model that sees captions only.** No visual or reference input.

**Defect found (not fixed: out of scope, on the live app's code path).**
- `app/backend/interpret.py:311-319` rebuilds a revision's spec without `story`, `watermark` or `disclosure`. So a text revision of a Story version silently drops its music and edits.
- Live evidence: P05 v7 (`ver_89251c4f93`) has the Meta music bed. The approved v12 (`ver_d976fc9996`) does not.
- Recommended as the first fix in Phase 3, with a test.

## 3. External skills and frameworks: what is real

Every repo was read from source with `gh api` or a shallow clone into the scratchpad. Nothing was installed or executed.

| Candidate | Facts (VERIFIED) | Real code vs instructions | Verdict |
|---|---|---|---|
| **heygen-com/hyperframes** | Apache-2.0; ~110k stars; several commits a day; releases 13–15 Dec | **Real renderer**: HTML/GSAP → headless Chrome → FFmpeg; transparent MOV/WebM/PNG output; a 451-block component registry; local `remove-background` (rembg, people only); lint/check QA. Storytelling and B-roll are prompts. **Reference reconstruction and style sampling are paid "HyperFrames Pro"**, enforced server-side. | Good technology, but: **telemetry on by default** (PostHog), **silent npm installs on first use**, background self-update, and the beacon instructions in its skills. If adopted: a pinned version, `HYPERFRAMES_NO_TELEMETRY=1`, dependencies pre-installed, never as a Claude plugin. Not needed for the PoC. |
| **cob-g/Claude-Hyperframes** (Student Kit) | 0 stars; an unofficial copy of `nateherkai/herk-edit-kit` (3.6k stars) plus 4 commits; pinned to hyperframes 0.7.109 (current is 0.10.48) | Real deterministic builders, audits and a PD/CC0 Commons fetcher. The kit also includes branded style clones (an "iPhone 17 Pro" promo style) and macOS-only Swift masks. | Do not depend on it. Read the original repo for ideas. |
| **Barty-Bart/motion-graphics** | MIT (+OFL fonts, ISC icons); 1.9k stars; quiet since 2026-10-13 | Real: a `seek(t)` HTML engine → Playwright → **ProRes 4444 alpha**, a sound pass, and a **CC0 SFX kit (110 files, per-sound licence table)**. Charts and the like are written per clip by the agent. Windows `file://` path bug. | **Adopted the pattern** (my runtime is written the same way) and **the CC0 SFX kit** (`assets-poc/sfx-cc0`, LICENSES.md kept). |
| **Remotion plugin + skills** | The plugin is instructions only (no LICENSE file). Remotion itself is source-available: **free for individuals and companies of ≤3 people**; Company licence from $25/seat/month or $100/month minimum for automators | Real framework: transitions, captions, maps, matting. The licence skill steers the agent to Stripe checkout and account flows. | Legal for you at $0 today. Adds a React toolchain for no capability the HTML lane lacks. **Defer.** |
| **salomonMuriel/media-production-skills** | MIT; 8 stars | Real Python: `qa_video.py` (pops, flashes, freezes, black frames), `mix.py` (ducking with an audibility check per SFX), `foley.py` (synthesised licence-free SFX), `audio_qa.py`. The rest is instructions, some for macOS. Paid-API wrappers (ElevenLabs, OpenRouter, image APIs). | Port `mix.py`'s per-SFX audibility check and the `qa_video.py` motion checks in Phase 3 (MIT, keep the notice). |
| **askitar/claude-skills** | MIT; 1 star; one commit | Mostly one creator's personal taste in Spanish. A companion Remotion engine with a GPL-3.0 matting model; a referenced script is missing. | Ignore, except the idea of re-transcribing each segment to counter Whisper drift. |

**None of the six implements reference-video analysis or AI creative direction as code.** Those parts are prompts.

## 4. Reference video intelligence (built and run)

**What I built.** `creative/refscan.py` measures how an edit is built from its pixels and audio:
- cuts on the full frame **and on each half separately** (this detects stacked split screens);
- face presence and shot type per shot;
- zoom and pan per shot (ORB similarity transform);
- word timing and pace;
- loudness;
- spectral-flux onsets (SFX) and gap-versus-speech energy (music bed).

It also writes the evidence images a multimodal reviewer inspects: a shot contact sheet, a timeline strip and a spectrogram.

**Run on the four official Higgsfield × 20VC example edits.** I inspected 54 shot frames, the strips and the spectrograms. The result is a reusable profile, `runs-poc/ref/house-style-higgsfield-20vc.json` (`editing-profile/1`).

**What the profile found**, all of it invisible to the transcript-only analysis the project did before:
- One example is a **stacked split screen**: top and bottom halves cut independently (independence 1.0).
- Two build **lower-half cards** as the words are spoken: list cards whose tiles pop in, logo, photo and icon-plus-stat cards.
- The opening is a **red pill hook** for 0–5 s.
- **Captions are 1–2 words**, with yellow on names and numbers.
- **Pace:** a visual change every 2–4 s (1.2–3.2 cuts per 10 s).
- **Audio is dialogue-led.** No sustained music in the word gaps on any spectrogram, and 0–1 non-speech onsets per clip. INFERRED: no audible bed. Nobody listened.

**Challenge to the brief.** The successful references are not music- and SFX-driven. Their craft is visual: cards, cutaways, punch-ins and captions tied to the words. B tests exactly that, and C tests the music-driven alternative.

**Honesty notes.**
- Faces come from Haar cascades and text bands from a pixel heuristic, not OCR.
- Qualitative fields are my visual review of the sampled frames.
- Analysing a reference **URL** would mean downloading from a video platform, which the project's rules do not allow. Today it accepts an uploaded file. A file the owner downloads by hand is the supported path.

## 5. Recommended architecture

**Rendering: keep FFmpeg, add an HTML overlay lane. Don't migrate to Remotion or HyperFrames.**

1. **Plate**: a speaker plate from the 4K source.
   - Smoothed face-follow crop: Haar at 5 fps, about 0.6 s of Gaussian smoothing, piecewise-linear crop expressions.
   - Plan-driven punch-ins on sentence boundaries; full or stacked layout.
2. **Overlay**: an HTML page per clip, where every component is a pure function of time (`creative/mograph/runtime.js`).
   - It is rendered by **the Playwright and Chromium already installed** to RGBA, with network blocked and failure on any asset that does not load.
   - This is the HyperFrames and Barty-Bart model, at about 500 lines with no new dependencies.
   - If the component needs grow, HyperFrames blocks (Apache-2.0) can be copied in as source.
3. **Audio**: dialogue cut from the same EDL with 8 ms crossfades, CC0 SFX on plan events, an optional licensed bed sidechain-ducked under speech, and two-pass loudnorm to −14 LUFS / −1.5 dBTP.
4. **Compose**: one overlay pass, H.264 High, square pixels, `+faststart`.

**Creative director = a JSON plan (`creative-plan/1`), never free-form.**
- Every decision names a technique from the library (`creative/techniques.json`: 14 techniques with use cases, inputs, params, renderer, assets, cost, constraints and QA criteria).
- Every decision is anchored to **words actually spoken** and carries a purpose, a confidence, SFX and a fallback.
- `creative/build.py` validates deterministically. It rejects:
  - anchors that were not spoken;
  - unknown techniques;
  - two cards at once;
  - share-alike or missing licences;
  - full-screen cutaways over 30% of the clip;
  - a missing asset without a declared fallback (a declared fallback is used and logged).
- Tested by 11 unit tests (written after the code, not test-first).

**QA loop.** `creative/qa.py` measures the file. Phase 3 adds Claude reviewing frame sheets against the plan, and a bounded revision loop (at most 2) before Review.

**Where Claude runs, and how without you opening Claude Code.** Claude Code skills are not available to the app at runtime. The supported options:

| Option | How | Cost | Limits and risks | Recommendation |
|---|---|---|---|---|
| **Claude API** (Console account, key or `ant auth login`) | The worker calls Messages with structured outputs; `clipcore/llm.py` already has a spending ledger | Sonnet 5.5 $2/$10 per MTok, Opus 5.5 $4/$20 (skill reference table, cached 2026-11-03; batch −50%) | Pay-per-use; needs your approval and a budget cap | **Recommended** for unattended production |
| `claude -p` with a subscription token | Headless CLI from the worker | Inside your plan's 5-hour and weekly limits | The Consumer Terms' "explicitly permit" question (open decision D-1); CLI not on PATH | Only if you decide D-1 |
| Attended session (today's pilot) | You paste a command | $0 | Needs you for every run | What produced this PoC; not scalable |
| Local models | Ollama | $0 | Weak record on editorial judgment in this project | Keep for low-stakes steps |

**Assets.**
- **Usable now:** Wikimedia Commons (no account; `creative/commons.py` keeps only PD, CC0 and CC BY and writes a rights record per file; it respected HTTP 429 rate limits), the CC0 SFX kit, and your Meta track.
- **Blocked:** the Unsplash connector refused: "Your email address has not been confirmed". That's an owner action, free. Pexels and Pixabay need free API keys (owner accounts).
- **Never:** generated imagery for Serhant (the brief prohibits AI footage), or video-platform downloads.

## 6. Economics (INFERRED estimates, with stated assumptions)

**Per generated clip, assuming Claude through the API:**
- Creative director: about 17k input (transcript slice, profile, library, asset sheet, rules) and about 10k output including thinking.
- Frame-sheet QA: about 10k in and 2k out.
- Half a revision loop on average: about 5k in and 3k out.
- Clip selection amortized: 1/3 of about 30k in and 8k out.

**Total: about 32k in and 15k out per clip.**

| | Sonnet 5.5 | Opus 5.5 |
|---|---|---|
| Claude per generated clip | ~$0.25 | ~$0.50 |
| Per approved clip, at an UNKNOWN approval rate of 30–60% | $0.40–0.85 | $0.85–1.70 |
| 5 clips/day | $1.25/day (~$38/mo) | $2.50/day |
| 20 clips/day | $5/day (~$150/mo) | $10/day |
| 50 clips/day | $12.50/day (~$375/mo) | $25/day |
| 100 clips/day | $25/day (~$750/mo) | $50/day |

The Batch API halves all of these for work nobody is waiting on.

**Other cost lines:**
- **Assets:** $0 on the current sources. Paid stock is optional and unpriced here.
- **Machine time:** measured 1.2–2.1 min per clip plus about 4 min per source hour for transcription. 100 clips/day is about 3–4 laptop-hours: one machine suffices. Electricity is negligible.
- **Human time:** campaign choice plus 1–3 min of review per clip (UNKNOWN until measured).
- **One-time development:** Phases 3–5 at roughly 25–40 engineering hours in Claude Code sessions (your subscription, $0 incremental).
- **Recurring:** the API (above) plus your review time.

**Context.** Serhant pays $1.25 per 1,000 views, so one clip at 10k views earns $12.50. Claude cost is not the constraint. Views and approval rate are (UNKNOWN).

## 7. Phase 3–5 plan, only after you approve a direction

1. Fix the revision defect above, with a test.
2. Move `creative/` into the app:
   - a `creative_render` worker job;
   - the plan stored per version;
   - Review Inspector panels for "Edit decisions" and "Assets and rights";
   - revisions as plan edits ("drop the office photo", "move the stamps", "no music"), interpreted by Claude and validated, then re-rendered as a new immutable version.
3. The director and QA through the API (after your decision): Sonnet by default, Opus on escalation, a hard budget cap, at most 2 automatic revisions.
4. In-app reference analysis: upload a reference, run refscan and a Claude vision summary, and select the editing profile per campaign.
5. Assets:
   - a rights-ledger table and usage history;
   - per-campaign eligibility (for example "stock B-roll allowed?");
   - Commons, Openverse and your own uploads, plus Unsplash and Pexels after accounts.
6. More techniques:
   - comparison bars;
   - real-geography maps (Natural Earth, public domain);
   - logo cards with owner-supplied logos;
   - speaker cutout for text behind the subject (BiRefNet, MIT, local GPU, after review).

**Acceptance:** three different campaigns and speakers; all QA gates pass; ≤3 min render per clip; ≤$0.50 Claude per clip; your approval rate measured against Version A's.

## 8. Decisions only you can make

1. **Creative direction:** watch and listen to A, B and C. Pick B, C or a mix, and note what is wrong.
2. **Unattended Claude:** an API key with a monthly cap (my recommendation; say the cap), or D-1 (`claude -p` on your plan), or stay attended.
3. **Stock B-roll policy for Serhant.** "Use real campaign footage" may exclude licensed stock photos. If so, B's cards would use only graphics and same-episode footage.
4. **Unsplash:** confirm the email on the connected account (free). Optionally create free Pexels and Pixabay API keys.
5. **Music on Serhant posts:** the brief neither permits nor prohibits it. The Meta track is Instagram/Facebook only.
6. **Fact check:** "Ryan Serhant, Founder, SERHANT." (B, about 10 s).

## 9. Files

**Code**, all under `creative/`:
- `refscan.py`, `sheet.py`, `commons.py`;
- `techniques.json`;
- `mograph/page.html`, `mograph/runtime.js`, `mograph/render.cjs`;
- `build.py`, `qa.py`, `review_page.py`.

**Tests:** `tests/creative/test_build.py`, 11 passing (run with `C:\dev\clipsmith\.venv\Scripts\python.exe -m pytest tests/creative`).

**Plans:** `runs-poc/plans/P03-B.json`, `P03-C.json`.

**Reference profiles:** `runs-poc/ref/0[1-4]/profile.json` and `runs-poc/ref/house-style-higgsfield-20vc.json`.

**Evidence:** `runs-poc/{B,C}/{build.json,qa.json,frames.png,validation.json}`.

**Videos:** `runs-poc/REVIEW/{A,B,C}.mp4`:

| File | sha256 |
|---|---|
| A | `291001385c43f34b7e937bf1a3bbf1a083f3d4a8ddb2f68d62a12039f4f99fc6` |
| B | `9672aaec8b8af83952c9f44dbb175860b44f1829f570078aba9be66b3342695e` |
| C | `909b882f55c7570eb5ad550c5ca956b318f1fafdc95a51de7538d40d7a3a56d2` |

**Assets** (not committed): `assets-poc/` holds the photos with `.rights.json` records, the CC0 SFX kit and a read-only copy of the owner's Meta track.
