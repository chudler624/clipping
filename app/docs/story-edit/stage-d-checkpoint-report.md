# Story Edit, Stage D checkpoint report (stop for owner review)

Branch `app-story-edit` (local only, never pushed). Written 2026-12-14. Evidence labels: VERIFIED = measured or run here; INFERRED; UNKNOWN. This is the brief's first major delivery checkpoint (§44). Stages E (human controls), F (discovery gap) and G (repertoire) are NOT done.

## What you can open right now

`app/.venv/Scripts/python.exe app/e2e/serve_story_proof.py` starts an isolated copy of the app on port 8769 (data in `app/data-e2e-story`, never your real data) and prints a sign-in link. In **Review > P03** or **P05 > Story tab**: the plan, the three versions, and a side-by-side player.

- **P03 (property tour, "20 million people watched it")**: v1 clean original; v2 pictures only (a "20M" figure pill); v3 pictures and audio.
- **P05 (the regret clip, a deliberately contrasting, reflective story)**: v1 clean; v2 pictures only (two push-ins); v3 pictures and audio.

Your own instance (port 8765) is **untouched and still on the old code**: migrations 0005, 0006, 0007 and the Story tab will apply when you restart it on this branch (take a backup of `app/data` first; I did not do this without you).

## What was built in Stage D (VERIFIED by tests unless stated)

| Piece | State |
|---|---|
| Versioned technique catalog (`app/story/technique_catalog.json`, 1.1.0), honest status levels; `render_proven` needs real version ids | 13 techniques: 5 render_proven, 4 renderer_supported, 1 experimental, 3 cataloged |
| Planner: local model suggests quote + technique + reason; code finds the words on the clip's own caption timing, checks every figure against the quote, applies restraint rules, resolves conflicts, caps edits | `backend/story_edit.py`; 33 tests |
| Plan = validated JSON, insert-only rows, proposed vs applied recorded; absence of an edit is a valid plan | tests incl. tamper detection |
| Renderer extension (fork patch 11: timed zooms, figure pill, cards under captions) | 495 fork tests |
| Dialogue-first audio mix (ducking, fades, loudness within 0.25 LU, picture stream copied) | 16 adapter tests + real renders |
| Rights re-checked at render time in the worker; preview-only music labelled and cannot reach Ready to Post | tests + real renders |
| Story tab in Review (plan, evidence, left-out list, render buttons, compare list, side by side) | Playwright D1-D8 PASS, run 3 times, incl. a real restart |
| Editor's guide | `docs/story-edit/editors-guide.md` |

Catalog status counts: render_proven = emphasis_push_in, gradual_push_in, stat_chip, music_bed_ducked, tighten_dead_air (the last from the earlier P04 revision). renderer_supported (not proven on a real clip) = fact_card_cutaway, location_card, sfx_accent, dialogue_only. experimental = focal_reframe. cataloged = photo_cutaway, name_title, cold_open_hook.

## Real render evidence (isolated proof DB; measurements in `app/e2e/story-media-verification.json`, `story-control-P03.json`)

| | P03 | P05 |
|---|---|---|
| Version B (pictures only) | `ver_ad2c33b4ce` | `ver_8c36c32164` |
| Version C (pictures + audio) | `ver_8963192564` | `ver_c4fe5bb2c6` |
| Edits (model's plan) | stat_chip "20M" 2.8-5.4 s on "20 million people watched it" | emphasis push-in 23.37-26.02 s on the payoff line; gradual push-in 31.25-35.25 s |
| Picture inside edit windows vs clean (SSIM) | 0.959 | 0.83, 0.90 (clearly changed) |
| Picture outside windows vs clean | 0.97-0.98 vs the original; **0.998-0.999 vs a clean re-render** (see drift) | 0.9995 / 0.993 |
| Audio A vs B | not identical vs the original (drift); **bit-identical to the clean re-render** | bit-identical |
| Resolution, fps, frame count, duration, full decode | equal (1080x1920, 30 fps, 1090 frames, 36.33 s), clean decode | equal (1171 frames, 39.03 s), clean decode |
| C: picture stream vs B | bit-identical (audio step copies video) | bit-identical |
| C: loudness vs dialogue only | -14.5 vs -14.4 LUFS; true peak -1.4 dBTP | -14.4 vs -14.4; -1.5 dBTP |
| C: speech sync vs clean | within 5 ms (under one 33 ms frame) | within 5 ms |
| Originals' hashes | unchanged | unchanged |

Frames were inspected by me (before, during, after each edit, clean row against Story Edit row). **Retention or engagement effects are not claimed or measured.**

## Problems that only real renders exposed (all fixed, each with a regression test)

1. **The renderer silently ignored the story.** The real `clipper render` path drops unknown moment keys; unit tests had fed the story in directly. Both P03 and P05 "succeeded" with the original, byte for byte. Fixed in the fork (`select.py`); the adapter now refuses a render whose renderer record lacks the story (`story_not_applied`), and the worker refuses to register a Story version whose file equals the original's bytes.
2. The figure pill covered the speaker's forehead, then his mouth; it is now a one-line pill between chin and captions.
3. Location-card text sat under the captions and a two-word name wrapped. Text now stays above the caption zone, one line. (Not re-rendered on a real clip since, so location_card stays `renderer_supported`.)
4. The planner allowed overlapping graphics that the renderer forbids; planner and validator now treat any two overlapping graphics as a conflict.
5. The small model sometimes omits the figure for a chip; the code now takes the one number the speaker said, or drops the edit. It also invented a "24" chip once; the quote check refused it.

## Honest limits

- **A re-render today does not reproduce the P03 original exactly** (audio about 20 ms off, picture SSIM 0.98); P05 reproduces exactly. Cause UNKNOWN (INFERRED: the original came from an earlier engine state). I proved the Story Edit layer is the only difference by rendering a clean control through the same pipeline (`story_control_render.py`). The clean control is not registered as a version (identical spec would be a duplicate).
- **P03 Version C's music was chosen by me, not the model** (the model chose none for P03), so C differs from B only by the bed. The derived plan is labelled `planner.kind = operator`. For P05 the model chose music itself, on an emotional clip, against its prompt; I left that as the model's choice so you can judge it.
- **No audio was listened to by me.** The mix is measured (loudness, peak, sync, packets), not judged. All 18 seeded sound assets and the beds are original or CC0, marked experimental, none cleared for a campaign; C is "preview only".
- A faint streak can appear in the blurred headline band during a push-in (visible in P05 v2). Cosmetic, left in.
- Fact cards, location cards and sound accents are tested but not proven on a real clip. The browser test D7 (empty plan refused) did not exercise its branch in this run; the unit test does.
- Live trend retrieval from Meta was not tested (manual workflow is the deliverable, per Stage A).
- Fork head moved from the recorded baseline `a4e547e` to `38a5a43`, then patch commits up to the current head; all listed in `C:\dev\clipsmith\PATCHES.md` entry 11.

## Regression (VERIFIED, final code)

App suite 502 passed (baseline at start 401); project suite 459 passed (unchanged); fork suite 495 passed + 1 skipped (baseline 469 + 1). Playwright: stage B, C and D phases pass on isolated copies; owner approvals 7 before and 7 after; baseline-hash check shows no frozen file changed; every original clip MP4 unchanged.

## Attempts log (kept as evidence)

`app/e2e/story-proof-attempt1..4/`: earlier runs that exposed the problems above (attempt 1 had no-op renders and a wrong SSIM filter). The top-level `story-*.json/.log` are the final run.

## What I need from you, and what comes next

1. Open the proof (command above), watch v1/v2/v3 with the sound on, and tell me whether the edits are tasteful enough to continue, particularly the P05 push-ins and the P03 pill.
2. Decide whether to restart your instance on this branch (adds the Story tab, assets and scoring to your real data; migrations 0005-0007; backup first).
3. After your review: Stage E (human Story Edit controls, natural-language revisions mapped to validated operations, confirmed preferences), Stage F (discovery gap and near-miss integration), Stage G (repertoire), then the consolidated final report (§46).
