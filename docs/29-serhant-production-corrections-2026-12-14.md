# Serhant: production corrections and publication readiness (2026-12-14)

Branch `prod-serhant-v1` (local only; nothing pushed). Fork branch `serhant-production-layout` (`6370d26` + follow-up `a4e547e`, patch 10; the batch was rendered with the follow-up code).
Cost $0. Nothing was uploaded, published, submitted, joined or pushed. Human review remains mandatory.

Review page: `C:\dev\clipping-biz\runs\v35\REVIEW\index.html` (file://, MP4s are local copies in `REVIEW\clips`).

## 1. Owner feedback addressed
(1) headline covers the face in the thumbnail and opening seconds; (2) head slightly cropped at the top; (3) many clips under 30 s.
The feedback is not approval of every diagnostic clip. 30 s is an OWNER PREFERENCE, not a campaign rule (the brief states no duration).

## 2. Root causes (VERIFIED on rendered frames and source)
- **Headline on the face.** The renderer made a full-bleed 9:16 crop of a 4K 16:9 studio frame. The head is ~40% of source height and sits
  near the top, so the fixed headline (y 0.167) and `#ad` disclosure (y 0.123) fell on forehead and eyes. No scale or position change can clear
  that: the fork's placement search (patch 8) already reported "no free position". Measured on 9 earlier exports: headline-face overlap on 9/9.
- **Cropped heads.** `face.avoid_overlays: true` (built for the Higgsfield sponsor strip) detected 25 static background objects (shelves, plants,
  lamps) in the upper half. `framing.overlay_limits` then forced the crop's top edge below them and `least_visible_y` chose a y that slices the hair.
  Measured head-top headroom on the 9 earlier exports: -74 to -201 px (negative = hair cut off).

## 3. Production corrections (no engine rebuild, no model change)
- **Fork patch 10 `layout.top_reserve`** (6 tests written first, fork suite 469 passed + 1 skipped). A band at the top of the canvas is reserved
  *before* the speaker crop is calculated; the speaker is cropped for the remaining height and placed below it. The band is the picture's own top
  24 rows, vertically flipped, stretched and blurred, so it continues the room rather than looking like a bar. Headline, `#ad` disclosure sit in the
  band and the area just under it; captions and watermark use the full canvas. Old render caches stay valid (layout enters the fingerprint only when set).
- **New preset** `config/clipsmith/campaign-serhant-v4.yaml` (the frozen v3 preset is untouched): `top_reserve 0.235` (450 px), `avoid_overlays false`,
  headline `position_y 0.150`, captions `position_y 0.675`. Watermark centre y 0.72 (override in the production render script only; box y 1329-1435,
  outside both Instagram UI zones and away from corners).
- **Duration without padding.** Four clips were extended along their own story (start moved earlier or end extended by whole sentences). END_PAD is
  capped by the gap to the next sentence (transcript sentence-end timestamps can precede the real end of speech).

## 4. Measured before / after (actual exported frames at 0, 0.5, 1, 2 s, every 0.5 s through the headline, then every 3 s; YuNet)
| | before (9 diagnostic exports) | after (10 production exports) |
|---|---|---|
| headline overlaps face/head | 9 of 9 | **0 of 10** |
| min headline-to-head gap | negative | 36-143 px (P03 smallest at 36) |
| head-top clearance | -74 to -201 px (hair cut) | whole head in frame, head top 453-510 px from the top |
Caveat: head-top clearance is measured against the band edge; the band (blurred continuation of the room) supplies the headroom, about 23% of the
canvas, i.e. more than the 5-10% asked for. The speaker is about 0.29-0.32 of canvas height (not a tight close-up). Camera movement is unchanged.

## 5. Reviewer recalibration (`clipcore/review_policy.py`, 13 tests)
The reviewer stays an advisory critic. Mandatory rejection only for confirmed defects (export-check failure, boundary defects, campaign violations,
unauthorized footage, headline misgrounding, missing watermark, gate failure). Subjective findings (opening unclear, ending incomplete in the reviewer's opinion,
headline not delivered) become review flags with a small rank penalty. A missing full stop alone is a flag; only a dangling-word ending is a boundary defect.
Result on the 19 reviewer-rejected diagnostics (`runs/v35/recalibration.json`): 14 become `publish_candidate_with_flags`, 5 `fix_required`; originals and reasons kept.
Production cuts (advisory reviewer rerun with the frozen prompt, qwen3.5:9b local): all 10 `publish_candidate_with_flags`, 0 mandatory; flags are
reviewer opening-unclear (P01, P02, P05, P08) and ending-incomplete (P01, P03-P07, S1, S2). Nothing is auto-approved; the owner decides.

## 6. Selection (existing diagnostic moments only)
| ID | from | headline | duration | change |
|---|---|---|---|---|
| P01 | D12 | PTO means you pay employees to not work | 45.63 s | layout only |
| P02 | D05 | AI knows a kitchen renovation 5 years ago | 45.30 s | start earlier (+7.9 s of setup) |
| P03 | D15 | 20M watched our LA property tour | 36.33 s | layout only |
| P04 | D02 | Three recommendations required | 34.13 s | end extended |
| P05 | D10 | Regret what you did, not what you missed | 39.03 s | start earlier |
| P06 | D16 | 2M viewers watched live weekly | 39.70 s | start earlier |
| P07 | D20 | No investor capital at first | 33.00 s | end extended |
| P08 | D09 | Unbridled confidence | 33.00 s | layout only |
| S1 | D01 | Serhant AI real estate with bells & whistles | 18.30 s | shorter alternative (needs approval) |
| S2 | D20 | No investor capital at first | 20.63 s | shorter alternative (needs approval) |
8 of 8 main clips meet the 30 s preference; S1/S2 are kept because each is a complete short thought and stretching either would need unrelated material.
Every original diagnostic export is preserved (`runs/v34`). Headlines pass the grounding check against the transcript.

## 7. Verification (what is and is not established)
- Automated (VERIFIED, execution): export gate (durations, timestamps, decode) ok on all 10; 1 video + 1 audio, 1080x1920; A/V start skew; caption-vs-audio match;
  loudness; watermark present in 92/92 sampled frames on P01; watermark not in a corner; project tests 459 passed; fork tests 469 passed + 1 skipped.
- Real browser (Edge, Playwright): 29 videos on the page load, 16 images load, no JS errors, JSON export downloads.
- Known residual: **P07 and S2** (same moment) have 3 caption-vs-face flags between 3.2 and 3.7 s ("FOUR YEARS," / "WAS IT?"): in a closer shot the caption sits at the chin/beard,
  not over the mouth (frame viewed). Left as a flag for the owner; the page marks both as FLAG, not pass.
- Frozen: `freeze-check` reports every frozen file unchanged **except the fork commit** (intentional: patch 10 on a new branch); the 7 frozen result files are byte-identical to
  `runs/v34/frozen_results_hashes_before.json`. The v3 preset and campaign specs were not edited.
- NOT done: nobody has watched or listened to the clips (my checks are on frames and measurements only). A/V sync is measured, not heard.

## 8. Audio
Nine earlier experimental files (3 clips x clean / music / music+SFX) completed in the diagnostic and are preserved and playable in Section D, labelled
"Experimental audio - not cleared for campaign submission". CC0 music and locally synthesised SFX; Content ID status UNKNOWN; no assets purchased; no new audio rendered.

## 9. Remaining publication blockers
1. No owner approval yet; the page records approvals as JSON for you to export.
2. Duration is an owner preference only; S1/S2 need explicit approval.
3. The campaign brief is the owner's transcription; not re-verified against the campaign page.
4. Suggested captions are drafts (#TheInsideDeal, #SamSchneider, The Inside Deal credit, YouTube call to action): not posted anywhere.
5. The `#ad` disclosure is a project default, not a stated campaign requirement.
6. Watermark byte-equality with the platform's official asset is unverified.
7. Music/SFX not cleared (blocker for the audio variants only).
8. Instagram screen-recording submission and post-publication rules (engagement, payout) are separate from these pre-publication checks and untested.
9. Fork patch 10 and the v4 preset are new and covered by tests plus this batch only.
10. P07/S2 caption-at-chin flags (section 7).

## 10. Recommended for human approval
Judge on playback first. Strongest candidates by the measurements (not a virality prediction): P05, P08, P06 (largest headline clearance, no visual flags), then P01, P02, P04, P03.
P07 only after looking at the 3.2-3.7 s captions. S1/S2 only if you want shorter variants.
