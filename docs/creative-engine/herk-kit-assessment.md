# Nate Herk's HyperFrames edit kit: assessment and what we adopted (2026-12-17)

This was a read-only review. The original, `nateherkai/herk-edit-kit`, was cloned at HEAD `10511e5` as text only. Nothing was installed or executed. `cob-g/Claude-Hyperframes`, the "Student Kit", was compared file by file.

## Facts (VERIFIED, `gh api` and the repo files)

**`nateherkai/herk-edit-kit`**
- 3,652 stars, 807 forks; last push 2026-10-14.
- **Licence:** MIT, © 2026 Nate Herk. `licenses/PIPELINE-USE-PERMISSION.txt` explicitly allows commercial videos made with it, provided the notice is kept.
- **Excluded from reuse:** the AI Automation Society (AIS) brand assets, its tokens, and several example projects.
- **Bundled HyperFrames skills:** Apache-2.0, © HeyGen, each with its NOTICE.
- **Third-party style names:** the "Vox", "Kallaway" and "Infinite" styles are named after their aesthetics only; no endorsement is implied.
- **Telemetry:** none in the kit's own scripts.

**`cob-g/Claude-Hyperframes`**
- 0 stars. An older snapshot of the same kit: it lacks the newest file, `docs/EDITING-PLAYBOOK.md`.
- Adds six music-led promo skills. One clones an Apple style. Another (`simplicity`) is macOS-only.
- Adds a whisper.cpp transcription script.
- **Do not depend on it.**

## What the kit really is

| | Contents |
|---|---|
| Runnable code | Silence and mistake cutting (FFmpeg EDLs); plan, caption and footage validators; six deterministic style builders; beat and bass maps; render audits (frames, loudness); contrast and animation-map reports; a public-domain/CC0 Commons fetcher; **406 HTML/GSAP motion cards** (tier 1 takeovers, tier 2 lower-thirds and labels) |
| Agent instructions, as editorial knowledge | Hook and open-loop method, pacing, B-roll relevance and presentation, transitions, captions, sound and music. **`docs/EDITING-PLAYBOOK.md` is measured on Nate's 27 top reels: the most valuable file.** |
| Not usable for us | Paid services (ElevenLabs, Kie.ai AI video and music, OpenAI, Groq); AI likenesses and AI B-roll (our campaigns require real footage); CDN GSAP and Google Fonts at render time; WebGL shader transitions; branded clones |

## What we adopted (and where it now lives)

**1. Editorial rules, in our own words, in the director prompt (`creative/director/director.md`).** Their sources are kept in the assessment notes.
- **First 3 seconds:** a specific reason to stay, and frame 1 already shows the topic.
- **Pacing:** a change roughly every 2–4 s, with rests; a long hold needs a reason.
- **Speaker presence:** the speaker never disappears for more than about 3.5 s. Now enforced by the validator.
- **Graphics:** show evidence, not restatement; numbers get visual weight and are never invented.
- **Fill the space:** media fills its panel. "Small cards floating in empty space are the clearest AI-edit tell." This independently confirms your feedback on Version B.
- **Generic footage:** reject B-roll that "could sit in any generic ad".
- **Named entities:** use only a verified image, else plain text.
- **No repeats:** each image once per clip. Now enforced, near-duplicates included.
- **Lead time:** visuals lead their word by 0.15–0.25 s.
- **Mode changes:** split ↔ full interpolates over about 0.5 s and starts early. "A face that snaps modes instantly is the single most jarring frame." Now implemented as the eased speaker reframe on every split panel.
- **One gesture per move:** never stack two camera moves.
- **Sound effects:** only on visible events (whoosh for a move, tick for an item, soft impact for a turn); some cuts stay silent; align peaks.
- **Music:** about 11 dB under the voice, ducked, chosen by mood.
- **Master:** −14 LUFS, true peak ≤ −1.5 dBTP.

**2. Structure.**
- Every owner note becomes a stored rule. This is our preference store, `config/creative/preferences.json`.
- Every validator must catch a planted defect. Our unit tests do this.

**3. Component patterns, re-implemented in our plain-JS `seek(t)` runtime.** No GSAP, no copied code.
- The animated split with the speaker reframing, from the face-mode choreography and seam treatment: `split_panel`.
- The documentary photo family (Ken Burns, captioned place and date): `insert` with `doc` and `layered`.
- The odometer stat: the `band` counter.
- List tiles that land on their spoken nouns: `band` with `items`.

## What we did not adopt, and why

- **AIS brand tokens and palettes, and the Vox, Kallaway and Infinite names.** Excluded by the licence, or a brand risk.
- **Social-UI clone blocks** (TikTok follow, X post, Spotify card) **and the Apple-style promo.** Impersonation risk.
- **The legacy `short-form-video` defaults** (karaoke pop, "every 100 ms animating") **and the `MOTION_PHILOSOPHY.md` brand-spot aesthetic.** They contradict the measured playbook and your taste.
- **Paid APIs and AI imagery.** They cost money, and the Serhant brief prohibits AI footage.
- **CDN GSAP, Google Fonts, the `npx hyperframes` CLI, WebGL shaders.** Network access at render time, and render instability.
- **The kit's layout budget of about 50% full B-roll.** It is tuned for faceless explainers. Interview clips are carried by the speaker: our limit is 30% full-screen plus up to 45% split.
- **B-roll on top, speaker below.** The kit's split puts B-roll on top. We keep the speaker on top: you liked C's composition, and the 4K crop geometry keeps his face in the upper half.

## Possible later adoptions, if you want them

- **Porting specific cards** from the 406-card style library to 9:16: modest effort each. Candidates: odometer roll, split-reveal, marker highlights.
- **Reimplementing the kit's QA scripts in Python:**
  - a caption-contrast report;
  - an animation map (off-screen, collision, dead-zone flags);
  - room-tone repair for tight joins.
