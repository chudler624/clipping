# Changelog

## 0.1.0 - 2026-12-11
- Initial pack: basic baseline prompt; 6 hard gates; 12-dimension rubric with evidence quotes; ranking and diversity
  rules; attributed knowledge notes. Output schema generated in `clipcore.selection`.

## 0.2.0 - 2026-12-12
- Added `evaluate.md` (one-candidate-at-a-time rubric: same gates and dimensions as `rubric.md`, plus `overall_1_10`) and
  `evaluate_basic.md` (one-line rating prompt) for independent evaluation with deterministic ranking
  (`clipcore/independent.py`). Comparative `rubric.md`/`basic.md` unchanged.
