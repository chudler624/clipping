# Pilot report (2026-12-15/16): hybrid Claude editorial stage, resume, Business & Tech template, deployment

Branch `app-pilot` (worktree `C:\dev\clipping-biz-pilot`, working branch `app-pilot-wt`), from `97021c1`. Cost $0; nothing posted, submitted, joined, approved or pushed; no paid API; no video left this computer.

## Verdict, honestly
- Built, tested and deployed to :8765: the non-Serhant production repair, stage-level resume, the Claude editorial stage (evidence pack, validator, session skill, one-click command), the Business & Tech template, a hash-checked private download, provenance and advisory-recommendation panels, five-option headlines, and a metrics report.
- **Not yet proven: the fresh-source go-live.** It needs a campaign, a source file, authorization and your approval (see GO-LIVE-RUNBOOK.md). The pilot is proven on a CC BY 4.0 test source (Doctorow) and on the live Promising Campaigns list. It is **not** proven that the clips are ones you would post, or that they earn money.

## What was wrong and is fixed
1. **Every non-Serhant production crashed at the import step** (`KeyError: 'files'`): `engine_adapter/render.py:load_engine` did not bind the production's watermark block when run by the `sentences` command, so the frozen Serhant code read a watermark-image list that other campaigns do not have. The manual re-verify job had the same gap (`worker.verify_version`). Fixed with failing tests first; Serhant output is byte-identical (the engine test reproduces the P05 hash).
2. **No resume**: a failed stage could never be re-queued. `production.resume` + `POST /api/productions/{id}/resume` + a button re-queue only the failed stage or failed clip renders (retry-suffixed keys, history recorded, finished work untouched).
3. **Headlines were silently cut by the renderer**: the renderer shows at most 2 lines of 22 characters and cuts the rest with an ellipsis; the app allowed 3 lines. Found when two Claude headlines failed `change.headline_in_render` on real renders. The checker now uses the renderer's own rule.
4. **"Change the headline font" was read as a request for new wording.** It is now unsupported and the words are never touched.

## Doctorow recovery (test data dir, in place)
Resumed run `run_baaa46f67e` after the fix: prepare/select/plan (4,895 s of local inference) were **not** repeated (still one job each); only `produce:...:import:retry1` ran; the artifact manifest of `productions/**` and the source hash were unchanged; 600 transcript lines stored; 3 flagged near-miss clips (G01-G03) rendered and verified (1080x1920, 30 fps, h264/aac, full decode clean, no watermark treatment, 28-44 s render each) and played in Review in a browser.

## Claude editorial pass (same source, new run `run_4e81deca63`)
Prepared transcript reused (no prepare job). One Sonnet subagent (declared `claude-sonnet-5-5`, 180 s, 135,159 tokens, reported by the session, not measured) read the full transcript and returned 3 clips on the first attempt; the validator accepted it and the app continued by itself. **Start to first playable draft: 4 min 29 s** (the local path took about 81 minutes and produced no clip). Rank 1 starts at sentence 219 (about 44 s), a hook the local planners never considered ("markets are actually pretty good at fighting monopolies if they're well regulated" through the capital-for-a-competitor payoff). Claude's favourite headline failed grounding ("VCs" is not said; the speaker says "venture capitalists") and the app substituted the best passing option and recorded it. Two of the three clips have a real mandatory check failure (headlines cut by the renderer, since prevented); one has a 1.6 s frozen picture in the source. These are not postable and are Doctorow test artifacts.

## Business & Tech template (`config/clipsmith/brand-business-tech-v1.yaml`)
Derived from the Serhant v4 preset. Rendered frames were inspected: the headline sits above the speaker's head on a navy box in Segoe UI Bold and reads clearly; at the first caption position (0.675) the captions crossed the speaker's eyes on this low-framed source, so captions were moved to 0.78 (below the chin, above the platform bottom bar) and re-rendered to confirm. No campaign watermark or wording lives in the template. This is engineering verification only; your creative approval is separate. The Doctorow source is a 4:3 virtual-stage stream with a small tile, so framing there is weaker than a normal interview.

## Live acceptance on :8765 (browser, real network)
Build `6c18112`, DB revision 0012 unchanged, 35 versions and 10 approvals identical before and after (manifest), backup `app/data/deploy-pilot-20261215-204719/` (integrity ok, rehearsal ok). Promising Campaigns: a live refresh read 58 listings (16 confirmed open on their own pages); open campaigns rank first then by score; each card shows rate, budget, platforms where stated, unknowns (now including "deadline: not shown on the listing"), last-checked time; original links open the exact campaign in a new tab; an imported campaign (Samsung) carries its requirements, authorised source and a ready production form with no re-entry. A fresh import of a new campaign was **not** done on the live data to avoid creating an unwanted record.

## Tests
App suite 929 passed (baseline 886, plus the engine test run separately); engine identity test passes. Browser: Doctorow playback 3/3, pilot UI 4/4 (isolated), live 8/8 (:8765).

## Measured vs not measured
Measured: machine time per stage, time to first draft, render time, reuse, retries (`python -m backend.editorial report <run>`). Not measured: owner hands-on time (none logged), clips the owner approves or would post (none decided), views or earnings. Selected, rendered, technically verified, approved and would-post are reported separately.
