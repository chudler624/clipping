# Pilot implementation status

Plan: `C:\Users\chudl\.claude\plans\please-follow-the-attached-shimmering-dragonfly-of-1b0b4bac-a203-49db-b162-59a7ae283d72.md` plus the owner addendum (2026-12-15: autonomy, priorities, preserve editorial intelligence, simple Claude handoff, Promising Campaigns live acceptance, advisory edit recommendations persisted and shown, advisory headline word counts, visual brand validation, reuse separation, this status file).

## Where things are
- Worktree `C:\dev\clipping-biz-pilot`, branch `app-pilot` (from `97021c1`). Junctions to `.venv`, `app\.venv`, `app\frontend\node_modules`, `runs`, `assets`, `tmp`, `campaigns\serhant-insidedeal`, `campaigns\higgsfield-20vc`. Never junction `app\data`.
- **Live app :8765 now runs the pilot from the WORKTREE `C:\dev\clipping-biz-pilot`** (branch `app-pilot-wt`) with `CLIPOPS_DATA_DIR=C:\dev\clipping-biz\app\data` (DB revision 0012, unchanged). The main tree `C:\dev\clipping-biz` (branch app-content-ops) holds ANOTHER session's uncommitted edits; do not switch its branch or touch those files. Start: `cd C:\dev\clipping-biz-pilot\app; $env:CLIPOPS_DATA_DIR='C:\dev\clipping-biz\app\data'; .venv\Scripts\python -m backend.run --no-browser`. Rollback: stop the tree on 8765, then start `C:\dev\clipping-biz\app` the usual way. Backup: `app\data\deploy-pilot-20261215-204719\`.
- Doctorow test instance :18785, data `C:\dev\clipping-biz\app\data-doctorow-local-test-20261215` (old code, still running until Checkpoint B).
- Baseline: app suite 886 passed (-m "not engine"), engine identity test 1 passed (P05 byte-for-byte).

## Checkpoints
- [x] A  repair non-Serhant import/verify (commit 3ca6c06)
- [x] B  resume + Doctorow recovery (commit f14c4f8; recovery run on :18785)
- [x] C  Claude editorial stage (real Doctorow Claude pass accepted; clips rendered)
- [x] D  readiness (mode-aware) + Promising Campaigns live acceptance (8/8 on :8765)
- [x] E  Business & Tech template (frame-inspected), private download
- [x] G  deploy :8765 (from the worktree; see Where things are)
- [ ] F  fresh-source go-live (BLOCKED on owner: see GO-LIVE-RUNBOOK.md)

## Log
- A: failing tests written first (`tests/test_adapter_cli.py::test_sentences_command_works_for_a_non_serhant_production_profile`, `tests/test_worker.py::test_manual_reverify_*`), reproduced `KeyError: 'files'`; fixed `engine_adapter/render.py:load_engine` (default wm from profile) and `backend/worker.py:verify_version`. Targeted tests and the engine identity test pass.

- B: `production.resume` + `POST /api/productions/{id}/resume` + Resume button; production assessment priority 20. Doctorow recovered IN PLACE (backup `data-doctorow-local-test-20261215/backup-pre-recovery-20261215-195700`): after the fix the only new job is `produce:run_baaa46f67e:import:retry1`; prepare/select/plan each still 1 job; manifest of `productions/**` unchanged (0 added/removed/changed); source sha unchanged; 600 transcript lines stored; 3 near-miss clips G01-G03 rendered+verified (1080x1920 30fps h264/aac, full decode clean, wm treatment none, disclosure none, render 30-44 s); all 3 play in Review (e2e/pilot-play.cjs, shots-doctorow-recovery/). G01 has one mandatory engine check failing (change.first_cue: first caption 'right?'), shown honestly. The existing preset frames this 4:3 virtual-background stream poorly (captions over the chin; small tile): Business & Tech template to be checked on these frames (Checkpoint E).
- Running now: :8765 = live (old code, main tree). :18785 = worktree code (commit f14c4f8) on the Doctorow data dir, started with nohup from `C:\dev\clipping-biz-pilot\app` (CLIPOPS_PORT=18785, CLIPOPS_AUTO_DISCOVERY=0).
- Test helper (not committed): scratchpad `api.py` (authenticated API client). Use `-I -X utf8` and `MSYS_NO_PATHCONV=1` from Git Bash.

- C: `backend/editorial.py` (pack builder, validator, atomic/idempotent/CAS submit, reuse, CLI), `production.py` (claude mode chain prepare->transcript->awaiting_editorial->import->render, `register_editorial`, `use_local_editorial`, mode-aware readiness, brand presets), `worker.py` (`produce_transcript`, `_provenance_meta`, Claude headline set), `headlines.check_option(strict_length)`, `skills/clip-editorial-claude/*`, `.claude/skills/clip-editorial-run/SKILL.md`, UI (production form, awaiting card with Copy, Origin tab). Server default editorial is `local` (back-compat); UI default is `claude`. Tests: `tests/test_editorial.py` (30).
- Doctorow Claude run: `run_4e81deca63` on :18785 (prepared transcript reused, no new prepare job), pack written, Sonnet subagent dispatched; answer path `...\productions\run_4e81deca63\editorial\answer-1.json`. Continue: `python -m backend.editorial show/submit run_4e81deca63 --data-dir <Doctorow dir>`.

## Blockers / owner actions
(none yet)
