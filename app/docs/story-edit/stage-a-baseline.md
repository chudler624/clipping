# Stage A: baseline and assessment (2026-12-14)

## Starting state (VERIFIED)
- Branch `app-operational-mvp` @ `67a9b4b`, working tree clean; new branch `app-story-edit` created from it (nothing newer existed to preserve).
- Engine: project HEAD = branch head; Clipsmith fork `C:\dev\clipsmith` HEAD `a4e547e` (= `app/baseline-2026-12-14.json` `fork_head`), clean. FFmpeg 9.1 full (NVENC, libass). No Pillow in either venv (graphics will be made with FFmpeg `drawtext`/`drawbox`, no new dependency).
- Baseline suites: app 401 passed (1 deselected `engine` marker); project 459 passed; fork 469 passed + 1 skipped.
- Owner instance on :8765 running with `app/data` (migration 0004). Owner decisions at start: approve P01, P02, P03 (twice), P04, P06; defer P05; no decision on P07, P08, S1, S2. 11 revision requests and 2 feedback events exist (P04 has an owner-made v2). These are the calibration set (7 decisions; small).

## Reusable assets and code (inspected before writing any)
- Renderer (fork): one FFmpeg filtergraph = reframe (face crop / blur / split) -> optional `zoompan` punch-ins (`punch.py`, `_zoompan`) -> speaker band (`reserve`) -> ASS captions/headline/disclosure; watermark and loudness in the project's finishing step. Two-face stacked panels exist (`two_shot_chains`). **Punch-ins and split layouts exist but are driven by automatic signals, not per-moment editorial times; there is no image/graphic insert.** Both need narrow fork patches (11+), not a rewrite.
- `clipcore/audio_mix.py` / `music.py`: dialogue-aware ducked music bed, sparing SFX, loudness-matched to the dialogue-only control, `-c:v copy`, per-file rights records (`check_rights`). Reusable as the audio stage.
- `config/audio/rights/*.json`: rights records for 3 CC0 music tracks (HoliznaCC0 "Boredom", "Burning In The Atmosphere"; Ishizaka Goldberg Aria, source pages retained in `assets/audio/_raw`) and 3 locally synthesised SFX (`headline_in`, `figure_hit`, `payoff_soft`), all labelled "experimental, not cleared for campaign submission". Content-ID risk UNKNOWN. Campaign music permission for Serhant is UNKNOWN (brief states no audio rule).
- `clipcore/story_plan.py`, `skills/clip-story`, `skills/clip-editorial`, `skills/headline-intelligence`: story-first planning and review rubrics (reuse for narrative beats; Story Edit planning is a new layer on top).
- App: immutable `ClipVersion` + `spec_json`/`meta_json`, `Approval` bound to hash, `CheckResult` (mandatory vs advisory), `RevisionRequest`, interpreter 2.0 (ops catalog), headline sets, packages with checks, `feedback_event`, jobs/worker with GPU serialisation, production orchestration, Review Studio and Library UI. New work extends these (new tables via migration 0005+).

## Reference videos (section 3)
Both Shorts were fetched for page text only. Result (VERIFIED, WebFetch): the pages return a title line plus site boilerplate; no description, channel label, duration, date or music attribution. Titles: "Ryan Serhant's First Reaction to PTO" (Momentrix reference) and "Why IShowSpeed Can't Go Anywhere on Earth Anymore @EmmaGrede" (Voice Tap reference).
**Limitation:** playback was not possible from this environment, and downloading or ripping audio/video is prohibited, so **no observation of music, SFX, camera moves, cutaways, captions or pacing in either reference was made.** Nothing about them is asserted here. Technique design therefore rests on the brief's own description of what those references show (the owner's characterisation, ASSUMPTION about specifics), general short-form editing practice (INFERRED). (The project's earlier reference-edit measurements, `runs/reference-edits/higgsfield-20vc`, concern a different brand's official edits, not these two Shorts.) The owner can supply observations through the feedback box; these would be recorded as owner observations.

## Meta Reels audio research (section 9)
Run by a research subagent against official Meta documentation; report: `research/meta-reels-audio-2026-12-14.md` (see its findings table). Status of the report is recorded in the Stage C section of this log.
