# Owner delivery report: Story Edit in your real workspace (port 8765)

Branch `app-story-edit`, local only, nothing pushed. Written 2026-12-15. Evidence labels: VERIFIED (measured or run here), INFERRED, UNKNOWN. This supersedes "your instance is untouched" in the Stage D checkpoint report.

## Why you saw nothing (VERIFIED)

Your instance on 8765 was still running the **pre-Story-Edit code on a database at migration 0004**. That database had no `assessment`, `asset`, `story_plan` or `asset_clearance` tables, so the API could return no scores, the Asset Library was empty, and no Story Edit version could exist. Everything in Stage D went to a separate proof instance on port 8769 with its own database. "Clips that appeared unchanged" was true: the clips in your workspace had not been changed. Test-only proof was the mistake.

## What is now true in your workspace (VERIFIED in the real browser against 8765, before and after a restart)

- **Review queue**: every card shows its persisted score from the clip's latest version, e.g. `86.5 /100 · provisional · 90% assessed`, or `Unscored` / `Blocked` when that is the case. Order is "Highest score": scored clips by points (unassessed points count 0), then unscored, then blocked last. Today: P05 86.5, P08 78.5, P06 76.5, P01 75, P04 74, S2 74, P03 73.5, P02 71, P07 70.5, S1 65.5. The detail view shows the score of the version you are watching; each version button carries its own score.
- **Asset Library** (Assets): 7 music, 11 sound effects, 3 footage shots, imported once from their rights records (all original or campaign-supplied; nothing bought, ripped, scraped or uploaded). All are **preview only**: playable in Review, blocked from posting.
- **Comparison versions** for two real clips, made by you in the normal Review Studio:

| Clip | Version | What it is | Edits (clip-relative) |
|---|---|---|---|
| P03 (property tour) | v1 | Clean original, approval untouched | none |
| | v2 `ver_57019c0a02` | Pictures only | "20M" chip 2.80-5.40 s; **real host shot 5.83-7.52 s** over "not that many people don't watch Bravo as a network" |
| | v3 `ver_bf3754c678` | Same pictures + audio | adds quiet music bed under the whole clip, light whoosh at 5.83 s |
| P05 (regret, reflective) | v1 | Clean original | none |
| | v2 `ver_427374991c` | Pictures only | push-in 23.37-26.02 s; **real host shot 26.11-27.22 s** on "That is my best advice to anyone" |
| | v3 `ver_cbdfdcfc65` | Same pictures + audio | adds a soft pad, no sound effect (restraint) |

## Where to click

Open `http://127.0.0.1:8765` (the sign-in link is at the top of `app/data/run-owner2.log`; keep it private).

1. **Review**: the queue on the left shows the numbers. Click **P05**, then the `v1`, `v2`, `v3` buttons at the top (each with its score; the large badge is the version you are watching). v2 shows the host shot at 26.11 s; v3 has the same picture plus sound.
2. **Compare with**: pick `v1` to see the clean clip and the Story version side by side. Play both. The **Story** tab names the edit, the exact quote, the time, why, and the disclosure that the shot is "from elsewhere in the same episode; not a reaction to this line".
3. Do the same on **P03**: chip at 2.8 s, host shot at 5.8 s (listen for the light whoosh in v3), then back to the speaker.
4. **Assets**: Music, Sound effects and Visuals tabs. Press play on any item (try "Interview bed pad", "Light whoosh", "Host listening, smiling"). **Rights and licence** shows provenance and restrictions. **Try in a preview** is allowed; **Try for a post** is refused.

What to hear: the speaker clearly first; the bed audible but ~12 to 14 dB below speech and ducking under it; one soft whoosh in P03 at the cut. **I cannot listen. A person has to: please listen to P03 v3 and P05 v3 and tell me if the music is too loud, too quiet or distracting.** The level was raised from -17 to -13 dB under dialogue because -17 measured about 16 dB under speech, which seemed too quiet for "clearly audible"; that is a judgement, not a listened result.

## Checks that passed (VERIFIED)

- **Backup and restore**: WAL-consistent SQLite backup `app/data-backups/clipops-pre-cutover-2026-12-15.sqlite3` (integrity ok, sha256 `808449dc...3148`, identical to the earlier backup, so nothing changed in between). Restore = stop the app, copy it over `app/data/clipops.sqlite3`, delete any `-wal`/`-shm`, start.
- **Rehearsal first** on a copy: migrations 0004 to 0007 applied, approvals and all 11 file hashes identical, then the same Story renders, media verification, browser flow and a posting-block test.
- **Real data afterwards**: 7 approvals identical, all 11 original versions and file hashes identical (`app/data-backups/post-story-snapshot.json` vs `pre-cutover-snapshot.json`), **0 approvals on the 4 new versions** (no inheritance), integrity ok. Only changes to the old rows: migration revision and 21 audit events from the library import.
- **Media routes** (`/media/versions/{id}`): route hash = stored hash = file on disk for A, B and C of both clips; all distinct; Range requests return 206; same resolution, fps and frame count; B and C have an identical video stream.
- **The cutaway is real**: against a clean control re-render, picture inside the cutaway differs (SSIM 0.757) and outside it matches (0.996 / 0.994; P05 0.9995 / 0.994); audio is PCM-identical to the control, so the speaker's voice runs on under the shot. Frames before / during / after inspected (`app/e2e/story-frames-owner/`): speaker, host close shot with captions and watermark still on screen, speaker. In the browser, pixel diff against the clean version: before 0.5, during 42 (P03) / 46 (P05), after 1.1 / 0.4.
- **Mix** (measured): loudness A / B / C -14.4 / -14.4 / -14.5 LUFS (P03), true peak -1.3 to -1.5 dBTP; dialogue is 14.0 dB (P03) and 12.5 dB (P05) above the added music while speaking; the whoosh peaks -13.9 dBFS against speech at -18.9 dB RMS.
- **Posting is blocked** (rehearsal copy only; I never approved anything in your data): a posting package for any of these versions fails `audio.assets_cleared` while the music, effect or footage is preview only. This test found a real bug: the gate looked only at music, so a footage cutaway or a sound effect would have passed. Fixed with a regression test (commit `068fe1a`).
- Tests: app 516, fork 508 (+1 skipped); 8 of 8 browser checks pass on 8765, including after a restart.

## Honest limits

1. **No property or B-roll exists in the Serhant episode** (scene detection over all 51 minutes plus frame inspection: Serhant, host, and twice a wide shot). The cutaways are real host shots from other moments of the same authorised episode. They are not reactions to the line and not the property; the library entry, the Story tab and the plan say so. I did not use stock, other creators' footage or generated imagery. An explanatory graphic (the "20M" chip) is a graphic and is not counted as the cutaway.
2. **Authorisation is your statement.** I could not read the brief (Google sign-in). Commercial use of the footage is recorded as "unknown", so posting stays blocked until you confirm the records and the campaign clearance.
3. **Story versions score lower than their clean originals** (P03 73.5 vs 78.5; P05 86.5 vs 91.5). This is an evidence gap, not a quality judgement: for a version with edits and music, "every visual edit is motivated" (3 pts) and "mix" (2 pts) are not assessed, because the render does not record a frame verification or a measured ducking depth, so those points count 0 for ordering and the badge says 90% assessed. I did not backfill them, because the app has no supported way to record that evidence and I will not enter it by hand. Fixing it means persisting the verification and the mix measurement at render time. Caption accuracy and intelligibility (5 pts) still need your review on every clip, which is why no score is "complete".
4. **Re-render drift (UNKNOWN cause)**: a clean re-render of P03 is not byte-identical to your original (audio offset about 20 ms, picture SSIM 0.98). P05 reproduces exactly. Story versions are compared with a same-day control re-render for that reason.
5. Only one sound effect type (the whoosh) and one music style were exercised. Fact cards and location cards are still not proven on a real clip. No retention, engagement or revenue claim is made anywhere.

## Decision log

| Decision | Why | Evidence | Approval |
|---|---|---|---|
| Diagnose before building | Three symptoms had one cause | DB at 0004, no new tables, old process | none needed |
| Rehearse on a copy, then migrate your data additively | Your brief | approvals and hashes identical before / after | your brief |
| Restart your instance (pid replaced twice) | You asked | backup + integrity first; second restart for persistence | your brief |
| Score badge on every card and version | You asked | 8/8 browser checks | your brief |
| Import the existing 21 rights-tracked files, all preview-only | Nothing in the library was commercial-cleared | rights JSONs, library tests | within brief |
| Use real host shots as cutaways | Only truthful real shots available | scene detection, frames | within brief |
| Music at -13 dB, whoosh only on P03 | Audible but dialogue-first; restraint on P05 | levels measured | routine, reversible |
| Fix the posting gate | Found by the rehearsal | failing test first | bug fix |

Blockers needing you: listen to the mix; confirm footage and music records and campaign clearance before any post; decide whether to fund the render-time evidence work (item 3 of the limits). Nothing was posted, submitted, purchased, pushed or deleted.
