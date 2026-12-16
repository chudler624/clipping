# Pilot implementation status

Plan: `C:\Users\chudl\.claude\plans\please-follow-the-attached-shimmering-dragonfly-of-1b0b4bac-a203-49db-b162-59a7ae283d72.md` plus the owner addendum (2026-12-15: autonomy, priorities, preserve editorial intelligence, simple Claude handoff, Promising Campaigns live acceptance, advisory edit recommendations persisted and shown, advisory headline word counts, visual brand validation, reuse separation, this status file).

## Where things are
- Worktree `C:\dev\clipping-biz-pilot`, branch `app-pilot` (from `97021c1`). Junctions to `.venv`, `app\.venv`, `app\frontend\node_modules`, `runs`, `assets`, `tmp`, `campaigns\serhant-insidedeal`, `campaigns\higgsfield-20vc`. Never junction `app\data`.
- Live app :8765 = `C:\dev\clipping-biz` on `app-content-ops` (commit a930956, DB revision 0012, data `app\data`). Do NOT switch that tree's branch while it runs.
- Doctorow test instance :18785, data `C:\dev\clipping-biz\app\data-doctorow-local-test-20261215` (old code, still running until Checkpoint B).
- Baseline: app suite 886 passed (-m "not engine"), engine identity test 1 passed (P05 byte-for-byte).

## Checkpoints
- [ ] A  repair non-Serhant import/verify (in progress)
- [ ] B  resume + Doctorow recovery
- [ ] C  Claude editorial stage
- [ ] D  readiness + Promising Campaigns live acceptance
- [ ] E  Business & Tech template, private download
- [ ] G  deploy :8765
- [ ] F  fresh-source go-live (needs owner)

## Log
- A: failing tests written first (`tests/test_adapter_cli.py::test_sentences_command_works_for_a_non_serhant_production_profile`, `tests/test_worker.py::test_manual_reverify_*`), reproduced `KeyError: 'files'`; fixed `engine_adapter/render.py:load_engine` (default wm from profile) and `backend/worker.py:verify_version`. Targeted tests and the engine identity test pass.

## Blockers / owner actions
(none yet)
