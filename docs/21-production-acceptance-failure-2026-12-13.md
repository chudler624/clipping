# Production acceptance test: FAILED. Investigation, audit and revised plan (2026-12-13)

**Status:** the owner reviewed the five exploratory Higgsfield clips (docs/20) and rejected them. This is a **failed
production acceptance test**. This document is investigation and planning only. No production code was changed, nothing
was installed, no clip was regenerated, nothing was bought, posted or submitted. Spend: $0.

Evidence labels: VERIFIED (command run this session, output read), INFERRED, ASSUMPTION, UNKNOWN.

---

## 1. Root cause of the duration discrepancy (VERIFIED)

The owner saw these durations in Windows Media Player: 1:01:24, 0:51, 42:37, 27:53 and 54:33. Those numbers are exactly
what the files declare.

| Clip | Video stream | Audio stream | Hidden 3rd track ("text", chapters) | Movie header (`mvhd`) | WMP showed |
|---|---|---|---|---|---|
| 01 | 35.800 s (1,074 frames) | 35.800 s | 3,684.05 s, 21 chapters | **3,684.05 s = 1:01:24** | 1:01:24 |
| 02 | 51.100 s | 51.100 s | 51.10 s, 2 chapters | 51.10 s | 0:51 |
| 03 | 44.933 s | 45.000 s | 2,557.43 s, 16 chapters | **2,557.43 s = 42:37** | 42:37 |
| 04 | 47.667 s | 47.700 s | 1,673.11 s, 8 chapters | **1,673.11 s = 27:53** | 27:53 |
| 05 | 51.667 s | 51.700 s | 3,273.13 s, 19 chapters | **3,273.13 s = 54:33** | 54:33 |

**What it is:** a container metadata defect. It is not extra footage: the picture and sound really are 35.8–51.7 s, both
start at 0, and the frame counts match. It is not a timestamp offset either.

**The cause, step by step:**
1. The official source MP4 (a YouTube download) carries **25 YouTube chapter markers**, stored as a QuickTime text
   chapter track (`codec_tag text`, handler `SubtitleHandler`).
2. FFmpeg **copies input chapters into every output by default** unless told `-map_chapters -1`. It shifts them by the
   seek point, and it trims them only when the output has an output-side duration limit (`-t` after `-i`).
3. Clipsmith `scripts/clipper/render.py:545-554` cuts the clip one of two ways:
   - **One continuous piece** (`-ss … -i video -t dur`, so `-t` is an output option). The chapters are trimmed. This is
     clip 02, the only clip with no filler/pause cuts.
   - **Several pieces joined** (one `-ss … -t … -i video` per piece, so every `-t` is an *input* option and the output
     has no limit). Every chapter from the clip's start to the **end of the 75.7-minute episode** is copied. This is
     clips 01, 03, 04 and 05, all of which were "tightened".
4. The MP4 muxer writes the chapters as track 3 and sets the movie header duration (`mvhd`) to the longest track.
   Check: chapter-track length + clip start = 4,542.3 s, the source's length, for all four clips.
5. My watermark step (`clipcore/campaign.py:65`, explicit `-map [v] -map 0:a?`) re-encoded the video and **still
   carried the chapters through**, because FFmpeg maps chapters independently of `-map`.
6. Windows Media Player reads `mvhd`, so it showed the episode-length duration. FFmpeg's own `format=duration`
   ignores chapter tracks, so it reported the correct 35.8 s.

**Side effects:** every clip also carries the source's chapter titles. Clip 03's chapter menu starts with "80% Margins
on Open Models…". How Instagram, YouTube or Whop treat a file that declares 61 minutes is UNKNOWN. INFERRED risk: upload
rejection, a wrong duration in a review tool, or YouTube not classifying the clip as a Short.

**Fix, verified on a scratch copy only:** a lossless remux with `-map 0:v -map 0:a -c copy -map_chapters -1
-map_metadata -1` gives `mvhd` = 35.80 s and 0 chapters. The deliverables were **not** changed.

**The formal benchmark path has the same defect.** `config/clipsmith/benchmark.yaml` leaves tightening on with
Clipsmith's default filler list, so most benchmark clips cut from a YouTube source would carry the chapter track too.
This is a genuine blocker for the pilot and must be fixed before any formal run.

## 2. Why my QA did not catch it

1. **The failure was detected and then dropped.** Clipsmith's built-in QA wrote `runs/…/ep/qa.json` at 18:42 with
   `ok: false` for **4 of 5 clips**: "picture and sound lengths differ (35.80 s vs 3684.05 s)". It did not print this
   to the run log, and my wrapper scripts never read `qa.json`. A gate that existed and fired was ignored. This is the
   main failure, and it is a process failure, not a missing tool.
2. **I measured the pipeline's view, not the viewer's view.** My duration check (`campaign.probe`) used ffprobe's
   `format=duration`, which ignores chapter tracks. I never read the movie header that players use, and I never opened a
   file in a consumer player, which is exactly what the owner did.
3. **I never enumerated the streams.** A stream allowlist ("exactly one H.264 video and one AAC audio, nothing else")
   would have failed on `nb_streams=3` immediately.
4. **I used the same library to check its own work.** All my frame checks decoded with FFmpeg, so they shared
   FFmpeg's blind spot.
5. **I described "my checks passed" as "verified".** The report read as production-ready while it tested no creative
   quality at all.

### Audit of every metric I reported

| Reported metric | What it actually measured | Reliability |
|---|---|---|
| Durations 35.8–51.7 s | audio/video streams only | **Wrong for the file** (4 of 5 declare 28–61 min) |
| 1080×1920 H.264 30 fps | stream fields | Correct |
| Watermark in 100% of sampled frames | lime banner pixels in the box, every 0.5 s | Correct for presence; says nothing about legibility on real phone UI or about composition |
| Not in a platform corner | geometry against my own rule | Weak: not checked against published Reels/Shorts safe-zone templates |
| Loudness −13.8 to −14.5 LUFS, true peak ≤ −1.5 dBTP | EBU R128 measurement | Correct; says nothing about audio quality (official examples measure −14.3 to −16.0 LUFS) |
| Caption agreement 94.7–97.1% | captions vs a **second ASR**, not ground truth | **Overstated**: 3–5% disagreement is about 4–7 suspect words per clip; errors both ASRs share are invisible. It missed clip 3's dropped "It's" (a zero-length word the caption builder discarded) and clip 5's missing "you" ("Can I ask [you]…") |
| IG/YouTube tag and `#ad` checks | string checks | Correct for what they check |
| "Face tracked in 100% of frames" | a face box existed | **Misleading**: says nothing about headroom or composition, which the owner found poor |
| Face / hook overlap flags | Haar boxes | Weak: several false positives |
| "Visual inspection looked right" | my judgment on still frames | Weak as a creative gate: I can't see motion or hear audio, and I accepted fragmenting captions and cut-off source logos |
| "Campaign compliance" | watermark, tags, disclosure | **Incomplete.** Tightening removed "um"/"uh" and shortened pauses *inside sentences* in clips 01, 03, 04 and 05 (2.6–3.8 s cut from 01 and 03). The brief says never change Alex's words or splice. This is a likely violation of the brief's letter that I did not flag. Clip 02 is uncut. |
| Processing times and resource use | monitors | Correct |
| Votes and selection statistics | run records | Correct as records; they say nothing about quality |

**Caption "cut off" (owner finding):** no caption runs off the frame horizontally (I checked the longest lines and
every headline visually). The problem is **two-word chunks that break phrases apart** ("constantly seeing", "kind of",
"comparison on"). Combined with dropped words, it reads as cut-off wording. **The source's own sponsor strip** ("Model
ML / Flex") **and the "20VC" logo are also cropped at the frame edges** in many shots.

## 3. Audit of the production architecture and skills

### What exists and what production actually used

| Asset | What it is | Used in the five clips? |
|---|---|---|
| `.claude/skills/` (11) | brainstorming, planning, TDD, debugging, verification, code review, worktrees, sub-agents: **engineering-process skills only** | Yes, for code. None carries video or creative craft. |
| `skills/clip-selection` 0.2.0 (211 lines) | hard gates, 12-dimension editorial rubric, 29 lines of attributed guidance | Yes (arm D, gpt-oss:20b). **The only creative-judgment asset in the system.** |
| Clipsmith fork | transcription, candidate windows, filler cutting, face reframing (YuNet), ASS captions with karaoke presets, headline, disclosure, zoom punch-ins, cold open, loop endings, review page, `qa.py` | Partly. **I turned off** karaoke highlighting, uppercase, the larger default font (82→68), punch-ins and cold open in the name of "restraint", so the result was blander than Clipsmith's default. I ignored `qa.py`'s output. |
| Clipsmith `skills/ai-clipping/SKILL.md` (335 lines) | the plugin's operating guide | Not used (by design, ADR: never install as a plugin) |
| `clipcore/campaign.py` + 3 scripts | watermark, presence check, captions/metadata, render/finish/review | Yes |
| Local models | gpt-oss:20b (selection); qwen3.5:9b (vision, unused); faster-whisper | Selection and ASR only |
| Claude (operator) | wrote hooks, caption fixes and post text **ad hoc**, with no hook rubric, no variants and no reference standard | Yes, unstructured |
| `.claude/agents/` | none | — |
| Official campaign examples (4) | downloaded in docs/19 | **Not analysed before rendering.** They use AI b-roll inserts, split-screen, motion graphics, recurring red topic cards mid-frame, and 1–2-word uppercase or italic captions mid-frame. My clips matched none of that. |

### Capability assessment

T = technical capability (can the machine do it?), C = creative decision capability (does anything in the system decide
it well?).

| Capability | T | C | Notes |
|---|---|---|---|
| Professional short-form editing | Partial | **None** | Clipsmith renders; nothing decides cuts, punch-ins, b-roll or pacing |
| Viral moment selection | Partial | Weak | rubric + 20B judge, order agreement 0.158; limited to a 30-window pool that held only 4 of the 23 suggested moments (INFERRED: the pool, not the judge, may be the bottleneck) |
| Hook engineering | Partial (renders a box) | **None** | no rubric, no variants, no reference |
| Audience retention | None | **None** | no open-loop or pattern-interrupt design; no retention data |
| Storytelling / narrative | Weak | Weak | one rubric dimension ("complete idea"); boundaries set by hand |
| Caption design / typography | Partial (ASS presets, karaoke) | **None** | no style system; Arial chosen by default |
| Camera framing / composition | Partial (face tracking, patched) | **None** | no headroom, eye-line or logo-avoidance rule |
| Audio production / music | Loudness normalization only | **None** | no music, sound effects, ducking or licence records |
| Creative direction | — | **None** | no style guide, no reference clip |
| Competitive intelligence | — | **None** | 4 examples collected but not studied |
| Factual verification | Partial | Partial | quote check at selection, my transcript reading; no claim-to-quote table for hooks |
| Campaign compliance | Partial | Partial | watermark/tags/disclosure handled; splice rule missed; metadata hygiene missing |
| Final deliverable verification | Weak | — | see §2 |

**Redundant:** two overlapping caption checks (second ASR vs Clipsmith QA), Haar face checks duplicating YuNet, and
the experimental independent-evaluation module (unused). **Missing entirely:** creative direction, hook engineering,
caption design, composition rules, audio/music, competitive intelligence, and a consumer-view deliverable gate.

**Bottom line:** the system has competent *technical plumbing* and one *selection* rubric. It has no creative
decision-making layer at all. I filled that gap myself in an unstructured way and judged the result by technical checks
that couldn't measure what the owner cares about.

## 4. Open-source research findings

_From three read-only research passes on 2026-12-13 (GitHub API and official pages only; nothing cloned, installed or
run). I spot-checked the key facts myself with `gh api`: licences, activity, Remotion's 3-employee threshold and the
fork's crop code._

### The candidates the owner named

| Repo | Verified facts | What is really there | Verdict |
|---|---|---|---|
| salomonMuriel/media-production-skills | MIT, 7★, last commit 2026-11-02, 1 author | **The most substantive craft of everything reviewed.** Numeric, actionable rules for cut safety (pad cut edges 30–200 ms; adaptive two-pass silence detection), caption grouping (≤6 words, ≤42 chars per line, ≤17 chars per second), ducking/loudness, and a three-track hook rule (picture 0–3 s, a 5–12-word spoken line, on-screen text ≤6 words that never repeats the line) with an anti-hook list. `qa_video.py` (numpy + ffprobe): pops, one-frame flashes, freezes, black frames, loop seams. Caveats: the numbers are self-described "practitioner heuristics"; field-tested on one children's app film, not podcasts; `media_judge.py` sends frames to OpenRouter | **Adapt**: copy rules into our rubrics and gates with MIT attribution; re-implement the QA ideas test-first. Never install it as a plugin (its trigger captures every video request) |
| imtamiliniyan/claude-video-skills | MIT, 24★, 2 commits on one day | 118–143 KB SKILL files, mostly one author's incident log; macOS-bound; uploads audio to paid APIs; tells the agent to pull real brand logos (rights risk). Its own README: "finishers, not cutters" | **Reference only** (one idea: every b-roll beat needs a written reason, and a lint blocks render without it) |
| iamaanahmad/agents-video-editing-skills | MIT, 21★ | 14 short, accurate FFmpeg cheat-sheets; its "smart reframing" is a manual crop. Its installer can write into global `~/.claude` (forbidden here) | **Reference only** (a QA detector table) |
| askitar/claude-skills | MIT, 0★, 1 commit | One creator's Spanish taste log; useful **Windows field notes**: libass falls back to Arial with variable fonts (use static instances), Whisper word times drift in long chunks, Whisper invents text over noise, PowerShell 5.1 `Set-Content` breaks UTF-8 | **Reference only** (add the Windows notes to our risk docs) |
| haidrrrry/claude-remotion-skill | MIT, 1,784★, 13 commits | Prompt-only Remotion skill for product promos: good anti-generic motion rules ("never linear easing") and a "render, extract frames, look, fix" loop. No footage, word-timing, reframing or selection; captions are ~10 lines of advice | **Reference only** |
| shubhxtech/AutoShorts | MIT, 11★, 78 commits in 4 days, nothing since | Real implementation: 7 caption styles; chunking on pauses/punctuation that never strands weak words ("the", "and", "to"); wav2vec2 forced alignment; YuNet reframing with speaker hysteresis; `sidechaincompress` ducking; a good QA gate list (no mid-word cuts, caption sync, dead air, hook in 3 s). Risks: auto-posting, a Cloudflare tunnel (contradicting "no cloud"), torch cu124 (wrong for the RTX 5070), and an LLM prompt asking "why this would go viral" (contrary to our rules) | **Adapt ideas, never run it** |
| clonn/awesome-agent-video-skills | MIT, 55★ | An index of 184 repos with LLM-judged grades and stale star counts | **Index only**; its grades are not trustworthy |
| Official Remotion (remotion-dev/skills, template-tiktok, licence) | skills 9.2k★, **no LICENSE file**; template-tiktok no LICENSE file; Remotion licence: free for individuals and for-profits with **≤3 employees**; Company licence $25/seat/month, or $0.01/render with a $100/month minimum; client-side telemetry cannot be disabled; v5.0 (pending) will count contractors | TikTok-style captions (`createTikTokStyleCaptions`, page switching every 1.2 s, spring entrance, thick stroke, green active word), sized with `fitText`. Visually this is achievable with ASS tags | **Reference now**; a gated spike later only for motion graphics |

### Better alternatives found

| Repo | Verified facts | Useful part | Verdict |
|---|---|---|---|
| mutonby/openshorts | MIT core (the `cloud/` folder has a separate commercial licence), 10.5k★, active 2026-12-10 | **The best selection and framing ideas found:**<br>• two-pass selection prompts with a "2-second test" (would the first 2 s stop a cold viewer?), "stands alone" (fix a pronoun opening by starting earlier, never by cutting the payoff), "diversity", and concrete hooks ≤10 words<br>• a smoothed camera that ignores single jumps and snaps on scene cuts (reported 69% fewer reversals)<br>• a fast-in / hold / slow-out punch-in curve (max 1.12×)<br>• audio-gated mouth-motion speaker choice<br>• Montserrat/Anton headline fonts (OFL)<br>Its LLM backend already speaks Ollama with JSON schemas | **Adapt**: port the prompts and heuristics into our fork and selection pack |
| heygen-com/hyperframes | Apache-2.0, 100k★, active today | HTML/CSS/GSAP rendered to MP4 by headless Chrome, plus a caption catalogue. A useful restraint rule: fillers dropped, verbatim captions, **at most one big emphasis word per beat**. Telemetry is on by default (can be disabled); optional paid cloud paths | **Adapt later (spike)** if ASS hits its ceiling; avoids Remotion's licence question |
| browser-use/video-use | MIT, 32k★ | Hard editing rules worth copying: 30 ms audio fades at every cut, never cut inside a word, subtitles last in the filter chain, a "critic" pass that reviews the render. Transcription is the paid ElevenLabs Scribe | **Reference** |
| m-bain/whisperX | BSD-2, 26.7k★, active | Forced word alignment with the Apache-2.0 `wav2vec2-base-960h` model (more precise word times than Whisper's own). Digits and symbols get interpolated times. Diarization model is gated | **Adapt later**, alignment step only, in a separate environment, after a measured word-onset test. Never use the CC-BY-NC MMS aligner |
| francozanardi/pycaps | MIT, alpha, 238★ | CSS caption templates (e.g. 0.12 s zoom-in with 5% overshoot); renders via Chromium; bundled font/SFX licences unknown | **Reference** (copy parameters, not code) |
| Rejected | — | OpenMontage (**AGPL-3.0**), stable-ts (archived), whisper-timestamped (AGPL), captacity (stale), FunClip (Chinese-focused ASR), agent-video-toolkit (cloud explainers), Light-ASD/TalkNet (weights-licence uncertainty; not needed yet) | **Reject** |

### Music sources (official pages where they loaded)

- **YouTube Audio Library:** copyright-safe and not claimed through Content ID on YouTube; some tracks need credit.
  Use off YouTube is not addressed (UNKNOWN), so treat it as YouTube-only.
- **Pixabay Music:** free, commercial use allowed, no attribution. **Tracks marked with a shield are registered in
  Content ID and may be claimed.** Use only unmarked tracks and keep the download page as proof.
- **Free Music Archive:** per-track Creative Commons licences; only CC0 or CC BY suit sponsored use.
- **Uppbeat:** UNKNOWN (pages refused); reject until verified.
- **Instagram:** the in-app sound library at posting time is the usual cleared route (INFERRED).
- **The campaign's own stance on added music:** UNKNOWN.

### Competitive-research access (legitimate routes)

- Content Rewards campaign pages have a **Leaderboard/Analytics** tab. Whether it links clips or shows views is UNKNOWN
  (the page didn't load for the agent); the owner can look while logged in.
- The **YouTube Data API** (`videos.list`, API key only) reads public view counts for known Shorts URLs.
- Instagram's **Business Discovery** API reads other business accounts' public media stats, but needs our own
  IG Business account and token (not created; account creation is not authorized).
- Do **not** use third-party scrapers of Content Rewards or Whop.

### Conclusions for our architecture

1. **Keep FFmpeg + libass for captions and headlines.** The amateur look came from my styling choices, not libass's
   limits. ASS supports word-by-word colour swaps, pop-in scale animation (`\t(…\fscx115\fscy115)`), fades, thick
   strokes and drawn boxes, and renders fast in the existing stack with no licence or Chrome dependency. Use a heavy
   OFL display font (Montserrat ExtraBold or Anton) as **static** font files.
2. **Framing has a concrete code cause, now verified.** The fork crops the **full source height**
   (`render.py:300-305`, `y=0`). The headroom is therefore whatever the wide 16:9 shot has, and nothing places the eyes.
   The fix is a base zoom (about 1.15–1.3×) with the eye line at about one third, and crop x limits that keep source
   logos fully in or out. Plus OpenShorts' camera smoothing and punch-in curve.
3. **Selection:** port OpenShorts' two-pass prompts into a new selection-pack version for a *separate* A/B. The frozen
   arm D stays frozen for the benchmark.
4. **Craft rules:** adapt salomonMuriel's caption, cut and hook rules and AutoShorts' chunking/QA list into our own
   tested code and rubrics, with MIT attribution.
5. **Remotion / HyperFrames:** only as a later, gated spike for motion graphics (b-roll pop-ups, kinetic hook cards),
   rendered as a transparent overlay and composited by FFmpeg. HyperFrames (Apache-2.0) avoids Remotion's headcount
   licence.
6. **Install nothing now.** Never run any of these projects' installers, which write to global Claude config, install
   CUDA wheels, or send footage to third-party models.

## 5. Identified gaps

**Technical (fixable with code, high confidence):**
1. Chapter and metadata leakage: strip at ingest (`-map_chapters -1 -map_metadata -1 -dn -sn`) and again at the final mux.
2. A deliverable verifier reading the exported file the way consumers do (`mvhd`/`tkhd`/`mdhd`, stream allowlist,
   timestamps, A/V length within one frame).
3. Hard failure on Clipsmith `qa.json` problems.
4. Caption builder drops zero-length words; two-word chunks ignore phrase boundaries.
5. No detection of source logos or sponsor strips at the crop edge.
6. No audio bed, ducking or sound-effect pipeline.
7. A splice detector (does the final audio equal one continuous source span?).
8. Safe zones are checked against my own geometry, not the published platform templates.

**Creative (need standards and human judgment first, then encoding):**
1. No reference standard for what "good" looks like for this campaign or niche.
2. Hook writing: no variants, no rubric, no evidence base.
3. Caption typography and emphasis system.
4. Framing rules: headroom, eye line, shot rhythm.
5. Pacing and visual change (punch-ins, b-roll, graphics), within campaign rules.
6. Music choice and mix, if the campaign permits it.
7. A candidate pool and moment selection tuned for peaks, not just complete ideas.

## 6. Recommended architecture and workflow changes

1. **Separate creative decisions from rendering.** Each clip gets a written, owner-reviewable **edit decision record**
   (JSON + readable summary) covering:
   - in/out points on sentence boundaries, and an explicit "internal cuts allowed: yes/no" flag from the campaign spec;
   - 3–5 hook variants with a claim-to-quote table;
   - the caption style ID and emphasis words;
   - a shot-by-shot framing plan with a headroom target;
   - b-roll/graphic cues, from free-licensed or locally made assets only;
   - the music track with its licence record and duck settings;
   - the ending type (payoff / loop).

   The renderer only executes that record.
2. **A deliverable gate that trusts nothing upstream.** It is a separate script that reads only the final MP4, the edit
   record and the campaign spec, and uses two independent readers (our own MP4 box reader plus ffprobe). A clip that
   fails is never copied to a review folder labelled ready.
3. **Explicit states:** `rendered` → `passed technical gates` → `owner-approved`. The words "verified" or "QA passed"
   are used only with the gate file shown.
4. **Campaign spec drives forbidden edits.** For Higgsfield: no intra-speech cuts, so tightening is off unless the
   owner rules otherwise.
5. **Creative standards come from evidence** (§7), are versioned, and each rule cites its evidence count.
6. **Human-in-the-loop by design:** the owner listens (I cannot hear audio) and approves the reference clip before any
   automation of its style.
7. Keep Clipsmith for transcription, candidates and reframing. Whether captions/graphics move to a richer renderer is
   decided in §4/§9 from the research, not assumed.

## 7. Competitive intelligence research plan

**Goal:** observed creative norms for this campaign and niche, with hypotheses kept separate from observations.

**Sample (20–30 clips), stratified to avoid survivorship bias:**
- 4 official campaign examples (already held, brand-provided).
- 8–12 clips other clippers posted for this same campaign, found on public Instagram/YouTube pages via the required
  tags (`@higgsfield.ai`, `@20vchq`, `@HiggsfieldAI`, `@20VC`).
- 6–8 top public clips from other active business/tech podcast campaigns.
- 4–6 strong genre references (e.g. the source podcast's own official Shorts).
- Within each group, take both **high performers and median performers** from the same period, so we can see what
  differs, not only what winners share.

**Collection rules:**
- Public pages only, viewed normally. No scraping against platform terms, no logins.
- No downloading third-party videos without owner approval (ToS risk). The default is notes plus owner-taken
  screenshots.
- Record the URL, account, followers at observation, publish date, observation date, views, likes and comments.
- Derive **views per day since publication** and **views per follower**, so large accounts don't dominate.

**Codebook:** one row per clip, a fixed definition per field, and the owner double-codes 5 clips to check consistency.
- *Observable:*
  - time to first word;
  - hook (text on screen? words, position, size, case, colour; spoken hook?);
  - clip length;
  - caption words per chunk, animation (none / pop / karaoke), emphasis frequency, font weight, case, position;
  - framing (single / split / wide; headroom as % of frame);
  - cuts, zooms and b-roll per 10 s, and their type;
  - music (present? genre, tempo, level vs voice); sound effects per clip;
  - structure (question→answer, claim→evidence, story, list); time to payoff;
  - ending (payoff / loop / cliffhanger);
  - compliance elements (watermark size/position, disclosure, tags).
- *Hypotheses (separate table, labelled HYPOTHESIS):* why it may have worked. These are never mixed into the norms.

**Analysis:** descriptive ranges and counts, and high-vs-median differences per feature. No significance claims at
n≈25. The output is **creative standards v0.1**: each rule states its evidence (e.g. "captions 1–3 words in 19/25
clips"). It is revised only with new observations or our own measured results.

**Effort:** about 4–6 h in total, of which about 2–3 h is the owner's (listening, audio fields, screenshots); $0.

## 8. Proposed production acceptance criteria

### Hard technical gates (automated, run on the exported file only; any failure blocks the clip)

| # | Gate | Pass condition |
|---|---|---|
| T1 | Container duration | `mvhd`, every track's `tkhd`/`mdhd`, and ffprobe `format` all within ±0.1 s of the edit record, and inside the campaign range (30–60 s) |
| T2 | Stream allowlist | exactly 1 H.264 video (1080×1920, 30 fps CFR, yuv420p, SAR 1:1) + 1 AAC 48 kHz audio; **no** data, subtitle or chapter tracks; no chapters; no inherited title metadata; `moov` at the front (faststart) |
| T3 | Timestamps | both streams start at 0; video vs audio length ≤ 1 frame (33 ms); monotonic timestamps; frame count = duration × fps |
| T4 | A/V sync | speech onset (VAD) vs mouth-motion energy within ±45 ms on sampled speech segments |
| T5 | Caption boundaries | every caption inside the safe text box (rendered-box check); ≤ 2 lines; chunks break at phrase/punctuation boundaries; **every** transcript word present, none dropped |
| T6 | No splices (when the campaign forbids them) | final audio matches one continuous source span (windowed cross-correlation); any discontinuity fails |
| T7 | Factual accuracy | every number or claim in the hook, on-screen text and post caption maps to a quoted span in the clip (claim table stored); flagged words resolved by owner listening; zero known errors |
| T8 | Watermark | present at 100% of frames sampled every 0.25 s; at least the specified size; zero overlap with captions or graphics (box intersection from the edit record + pixel check) |
| T9 | Disclosure | on screen 0–3 s at legible size; caption starts `#ad`; checklist line for the platform's paid-partnership toggle |
| T10 | Platform safe zones | no text, watermark or graphic inside the published Reels and Shorts UI zones (current templates to be verified) |
| T11 | Audio | integrated −14 LUFS ±1, true peak ≤ −1 dBTP; with music, the bed sits under the dialogue by a measured margin (target set by the research), ducked during speech |
| T12 | Source edges | no partial source logo or sponsor strip at the crop edge: fully in or fully out |
| T13 | Consumer playback | the duration shown in Windows Media Player and on a phone equals T1 (owner check, one line in the checklist) |
| T14 | Music licence | licence record per track (source, licence text snapshot, date, commercial/sponsored use on IG and YouTube, attribution, Content ID note), and campaign permission confirmed, or the clip ships without music |
| T15 | Campaign rules | per-campaign checklist generated from the brief: length, platforms, tags, watermark, forbidden edits |

### Creative review (owner scores 1–5 with notes; any pre-score from me is labelled *opinion*)

C1 hook in the first 2 s (clear stakes, curiosity, truthful) · C2 moment (best in its neighbourhood, stands alone) ·
C3 story (setup → tension → payoff, clean ending) · C4 framing (eyes near the upper third, headroom within target, clean
speaker switches, no partial logos) · C5 captions (legible on a phone, purposeful emphasis, consistent animation) · C6
pacing (no dead air, visual change at the cadence the research supports) · C7 audio (dialogue clear, music supports and
never competes) · C8 overall ("would I stop scrolling?", compared side by side with 2–3 reference clips).

**Accept** only when every hard gate is green AND the owner scores no item ≤ 2 and overall ≥ 4. No automated score is
presented as proof of virality or commercial performance.

## 9. Prioritized roadmap

| Priority | Work | Owner approval needed |
|---|---|---|
| **P0** | Chapter/metadata stripping (production + benchmark paths); deliverable verifier v1 (T1–T3, T8, T9, T15 + reading `qa.json`); TDD | Yes: touches the frozen benchmark render path (a genuine blocker) |
| P0 | Rule on tightening: off for Higgsfield (no intra-speech cuts); decide the benchmark's filler policy | Yes |
| P1 | Competitive intelligence study → creative standards v0.1 | Yes: method, who views, no downloads |
| P2a | Enablers for the reference clip, all TDD:<br>• framing patch (base zoom, eye line at one third, logo-aware crop limits, camera smoothing)<br>• ASS caption restyle (phrase-aware 1–3-word chunks, no dropped words, active-word pop, scarce emphasis, static OFL display font)<br>• animated headline card<br>• optional music bed with sidechain ducking<br>All of it configurable and off in `benchmark.yaml` | Yes: production code changes |
| P2b | **One reference clip**, hand-directed through an edit record: owner picks the moment; 3–5 hooks; 2–3 still style frames to choose from *before* rendering; framing plan; with- and without-music versions; 2–3 review rounds | Yes, at each round |
| P3 | Only after the owner approves the reference: encode its style (templates, hook/caption skills, verifier T4–T7, T10–T12); render 3 new clips to test reproducibility and time per clip | Yes |
| P4 | Selection: widen the candidate pool; compare against owner picks; a Sonnet judge only with budget approval | Yes |

## 10. Estimates (INFERRED ranges)

| Item | Development | Machine time | Cash |
|---|---|---|---|
| P0 fixes + verifier | 2–3 h | seconds per clip | $0 |
| P1 research | 4–6 h (2–3 h owner) | — | $0 |
| P2a enablers (framing, captions, headline, ducking) | 6–10 h | — | $0 (OFL fonts, no installs) |
| P2b reference clip | 4–8 h over 2–3 review rounds | ~5–15 min per render iteration | $0 with free-licensed music and no paid assets |
| P3 encode style + 3 clips | 8–16 h | ~10 min per clip | $0 (more if a renderer such as Remotion needs a licence) |

**Expected benefit:**
- P0 removes a whole class of container defects (high confidence).
- P1–P2 should raise creative quality toward the reference examples (plausible, unproven: no performance data until
  clips are posted).
- **Cost to watch:** a more directed workflow raises owner time per clip. At $1 per 1,000 views, 30 owner-minutes per
  clip at a $25/h target needs about 12,500 views per clip to cover that time alone. Recheck against docs/10 before
  scaling.

## 11. Uncertainties and decisions for the owner

**Decisions:**
1. Approve the P0 fixes, including the benchmark render path (a genuine blocker under the development freeze).
2. Tightening: off for Higgsfield (recommended); the benchmark policy (recommended: off, so the selection arms are
   judged on unedited speech).
3. Optional: lossless chapter-stripped *copies* of the five exploratory clips in a new folder, originals untouched, for
   re-check only.
4. Competitive research: you view and fill in the audio fields, I code the visuals from your screenshots; no
   downloading of third-party clips.
5. Music: the campaign's position is UNKNOWN and we may not contact the operator. Make the reference clip in
   with-music and without-music versions, and choose the licence source.
6. Renderer: stay on FFmpeg + ASS (recommended, §4). This needs approval to download one or two OFL font files
   (Montserrat or Anton) into the project, used as files, not installed system-wide.
7. B-roll: the official examples use AI b-roll that would cost Higgsfield credits (not allowed). Recommended for the
   reference clip: no b-roll; at most locally made text/number cards.
8. The reference clip's moment: your pick. Familiarity bias doesn't matter for a reference clip, but these moments stay
   excluded from any blind benchmark session.

**Uncertainties:**
- How platforms treat the bad `mvhd`.
- Whether music, b-roll or heavier styling actually improves performance for this campaign.
- Whether the four official examples are representative of top performers.
- My inability to hear audio.
- The economics of a more manual workflow.

**Historical record:** docs/20 stays as written, with a dated correction note pointing here. The exploratory outputs
in `runs/explore-hf/` are preserved unchanged. They are not part of any formal dataset.
