# Engine V3.2: regression corrections, Serhant independent test (blocked), audio experiments (2026-12-13)

Branch `engine-v3-2` (from `engine-v3-1`); fork `engine-v3` patches 8-9. Cost $0. Nothing uploaded, published, submitted, joined or pushed. **No creative-improvement claim is made and none of the audio files was listened to by the assistant.** Evidence labels: VERIFIED (record / command / measurement), INFERRED, ASSUMPTION, UNKNOWN.

## 1. Phil's observations checked against the records (VERIFIED)

| Observation | Finding |
|---|---|
| Exit-money recut 23.3 s ends "it's just part of the culture to give back" | Confirmed by re-transcribing the exported MP4 ("...but look it's just part of the culture to give back"). Below the 30 s minimum. |
| Burned recut 25.2 s ends on "And", reaches $10M at ~13 s | **Confirmed and explained.** The card said it ended on "...focusing on the wrong things", but the exported file stops after "...one attempt left" (+1.7 s of tail). Two causes: (a) the V3.1 planner's end (599.77 s) lay inside the sentence "And frankly, I feel I am responsible..." (a pause after the opener "And frankly," was accepted as a natural boundary); (b) the fork re-snapped every planned time (requested end 599.77 -> final 598.50). |
| Headline stays near the eyes at ~2 s | Confirmed (face_collision, headline box over the eyes); scale changes did not move it. |
| Four of five V3 clips overlap earlier work | Records said five of five (V3.1 duplicate analysis). |

**Discrepancy root cause (VERIFIED):** `parse_llm_json` in the fork dropped `keep_times`, so `moments_final.json` never contained it and every planned moment was re-snapped (starts by up to 0.2 s, ends by up to 1.3 s). Fixed in fork patch 9 (tests added); earlier exports are untouched. It was invisible because the card recorded the plan, not what the file says.

## 2. Corrections implemented (smallest justified)

- `clipcore/export_verify.py` + `scripts/export_check.py`: re-transcribes the first 6 s and last 7 s of the exported MP4 (faster-whisper large-v3-turbo, local), checks first/last frames for a face, and flags trailing conjunction, unanswered question, clipped last word, opening/ending that differ from the plan, empty first/last frame. Run on all existing exports: finds the Burned recut fault, the empty-desk opening on "Margins" (first face at 0.4 s), and no false problems on the others after one false positive ("back then.") was fixed with a test.
- `clipcore/plan_compare.py`: competing plans (existing, ending-first, alternative boundaries) scored on a 7-item cold-viewer rubric (`skills/clip-story/rubric.md`, qwen3.5:9b), filtered by hard problems and the campaign range (none stated = no limit), never preferring the shortest or ending-first plan (duration only breaks near-ties). Approved cuts are protected: replaced only by a plan at least 0.10 better, with the reason recorded.
- `story_plan.build_cut`: a forward snap may only land where a sentence ends (RED test reproduced the mid-sentence cut, then GREEN). Replaying the stored planner answers: the Burned story is now a 31.4 s cut ending "...wrong things." (accepted by the rules; the 9B reviewer vetoed its opening "so what happened when we launched?" - a hypothesis, not a verdict). Only that fixture and Clip 13 (late_payoff -> no_natural_ending, both rejections) changed.
- Headline placement: `clipcore/headline_place.py` + `scripts/headline_fix.py` + fork patch 8 (per-moment `headline_layout`). The check samples faces every 0.25 s while the headline is up and measures a ladder of layouts through libass (60 pt two lines -> 38 pt one line); blockers = UI zones, watermark, disclosure, caption band; fixed position (no moving text); `needs_review` if nothing fits. `visual_check` now tests the headline at 8 moments. On "Burned" only the 38 pt single line fit. Verified on rendered frames (contact sheet): the headline is off the eyes and mouth, on the forehead, noticeably smaller. Whether it reads strongly enough is a human judgement.
- Regression references: the original Burned V3 cut stays preferred (rubric margin 0.06 < 0.10; the reviewer's rubric favoured the 128-134 cut at 0.81 vs 0.75; treat as noise-level). Exit-money: ending-first 23.0 s and a 29.6 s variant (same ending, 0.4 s under the Higgsfield minimum) score within noise; neither qualifies for Higgsfield 30-60 s; under "no limit" the short recut is eligible.

## 3. Serhant independent test: BLOCKED

- Campaign requirements confirmed (owner screenshots 2026-12-12 + public page 2026-12-13): $1.25/1K valid views, min 2,000 views ($2.50), max $400/clip, correct platform watermark away from corners, caption includes #TheInsideDeal and #SamSchneider, real footage, organic views, 0.8% engagement, 40% Tier-1 views (Instagram). **Duration: not stated** (Higgsfield's 30-60 s does not apply). **Music/effects: not stated.** Disclosure, editing rules, source: not stated. Public page now shows 120 creators and $1,661 of $5,000 left (screenshots: 71 and $3,867).
- Source: the campaign provides no episode file or link (public page: reference materials "visible once you join"; the owner's screenshots show a brief box, a Google Doc and three watermark PNGs). No yt-dlp installed; public YouTube availability is not authorisation; nothing was substituted. Spec written: `config/campaigns/serhant-insidedeal.json`.
- Needed from the owner: the episode as a file in `campaigns/serhant-insidedeal/source/` with where it came from, or the exact episode URL plus the campaign statement that clippers may use it and a named official method; or the Google Doc link if it holds a source link.
- Configuration frozen: `config/freeze/v3.2-FREEZE.json` (hashes of planner, rules, prompts, rubric, preset, specs; models; skill packs; fork commit). Serhant candidates evaluated: 0; clips: 0.

## 4. Audio experiments

- Assets (all CC0, licence text read on the source page, rights records in `config/audio/rights/`, files git-ignored under `assets/audio/`): Open Goldberg Variations "Aria" (Kimiko Ishizaka, archive.org, CC0 1.0), HoliznaCC0 "Burning In The Atmosphere" and "Boredom" (Free Music Archive, CC0 1.0, "AI generated? No", instrumental). Effects (`headline_in`, `figure_hit`, `payoff_soft`) are synthesised locally with FFmpeg (no third-party material). Content ID: UNKNOWN for all (not checked). The business-documentary slot is a weak fit (a lo-fi bed); no verified-CC0 corporate-documentary track was found. Kenney.nl packs are CC0 but have no stable download URL (signed link); not used.
- `clipcore/audio_mix.py` + `config/audio/presets.json` 0.2.0 (A clean, B business documentary, C cinematic tension, D emotional): video copied bit-for-bit, music loudness-referenced to the dialogue, dialogue-aware ducking, fades, effects capped (<= 2, >= 2 s apart, never in the last 1.5 s, at the headline entrance and first stated figure), loudness matched to the control within 0.5 LU, peak limiter, rebuilt audio timestamps.
- Comparison set (`runs/v32/audio/`): Burned original (cinematic tension), exit-money recut (emotional), Clip 06 "4M+ monthly model spend" (owner-approved; business documentary); each A control (unchanged copy), B music, C music + effects = 6 new files. Measurements: video stream MD5 identical to the control in all 6; loudness equal to the control (-14.3 / -13.9 / -14.4 LUFS); true peak -3.9 to -1.5 dBFS; ducked music stem about 34 LUFS (about 20 LU under dialogue); audio timestamps regular; dialogue lag vs control 5 ms; 1 video + 1 audio stream, no chapters, clean decode. Clip 06's original control has the pre-V3 audio packet jitter (118 irregular gaps, inaudible per the V3 check); the new B/C versions are regular. Model_spend B/C audio is 0.07 s shorter than the control's audio (equal to its video).
- Campaign permission for music and effects: Higgsfield unknown; Serhant not stated. Every audio-enhanced file is labelled "Experimental audio - not cleared for campaign submission."

## 5. Limits

Planner and rubric rely on local models (variance, over-strict reviewer); the headline fix is a visual trade-off; Serhant generalisation is untested; music's effect on engagement is unknown until the owner rates the comparisons.

Review page: `runs/v32/REVIEW/index.html`.
