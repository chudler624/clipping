# Clipping Validation (Phase 0–2) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: use the `subagent-driven-development` or `executing-plans` skill
> (plain skill names in this harness) to implement this plan task by task. Steps use checkbox (`- [ ]`) syntax.
> **Not authorized yet:** execution starts only after the owner approves D1–D13 in
> [13](13-risks-and-open-questions.md). Written with the `writing-plans` skill (location set by the owner's doc
> structure); acceptance criteria follow `test-driven-development` principles.

**Goal:** Answer, within ~45 days and ≤ $50, whether paid clipping can produce received money at an acceptable
$/active hour. A market test runs from day 2–3 on a commercial tool, while a ≤ 16 h PoC decides whether our own
pipeline should take over production.

**Architecture:**
- The market test runs on OpusClip + manual posting + a three-CSV tracker.
- The PoC spikes Clipsmith (MIT) and, on pass, pins a local fork with two thin patches: Sonnet via config, and a
  disclosure overlay.
- A small stdlib-only `ops/` package builds the blind A/B page, the random baseline, and the gate report. Doc 05
  covers the full design; this plan implements only the parts validation needs.

**Tech Stack:** Python 3.12 (uv venvs), Clipsmith @ `9712f306` (faster-whisper large-v3-turbo fp16, OpenCV YuNet,
FFmpeg 9.1 + libass), Claude Sonnet 5.5 via Anthropic's OpenAI-compatible endpoint, pytest, CSV + sqlite3 (stdlib).

**Spec:** [05-system-architecture.md](05-system-architecture.md), with [09](09-benchmarking-strategy.md) (experiment
design), [10](10-financial-model.md) §8 (gates) and [08](08-compliance-and-security.md) (rules).

## Global Constraints

- Project root `C:\dev\clipping-biz` (moved out of OneDrive, D6). Clipsmith clone at `C:\dev\clipsmith`, local branch `clipping-biz` from commit `9712f306`; no GitHub fork, no push.
- Python **3.12** via `uv` for both repos; the system Python 3.15 is not used. `ops/` uses the standard library only (pytest for tests).
- Never run Clipsmith's `scripts/setup_env.py`; never install Clipsmith as a Claude Code plugin; never pass browser cookies to yt-dlp; prefer campaign-provided source files.
- LLM: `claude-sonnet-5-5` through `base_url: https://api.anthropic.com/v1/`, key in env var `ANTHROPIC_API_KEY` (stored in Windows Credential Manager, exported per session); a dedicated API key with a **$25** monthly spend limit.
- Transcription: `whisper_model: large-v3-turbo`, device `cuda` (Clipsmith selects float16 on CUDA; INT8 is disabled on sm_120).
- Disclosure: on-screen text `#ad · paid promotion` for the first **3.0 s**; captions start with `#ad`. `cold_open: off`.
- Clip length 20–60 s unless the campaign brief says otherwise (hard limits 15–90 s).
- No publishing APIs, schedulers or submission automation; nothing is posted without the owner's approval.
- Gate thresholds exactly as in [10](10-financial-model.md) §8 (copied into Task 5).
- Media, models, tracker data and databases stay out of git (existing `.gitignore`, plus `tracker/*.csv` except `*.template.csv`).

## Review Focus

1. **Tracker CSVs saved by Excel**: UTF-8 with BOM, US dates (`12/31/2026`), thousands separators (`1,234`), trailing blank rows. Expect them to load or fail with the row number (Task 4).
2. **Metrics not yet in**: blank `views_7d`, `cleared_min = pending`, `approval = pending`. Expect them counted as pending, never as zero (Task 5).
3. **Money states**: only `received_usd` counts as realized; `approved_usd = arriving_usd + received_usd`; a clawed-back post (`received_usd` set back to 0, `flag = clawback`) must not count (Task 5).
4. **A/B page on `file://` with awkward clip paths** (spaces, non-ASCII, Windows backslashes): clips are copied under neutral names, and the page reveals neither arms nor original filenames (Task 7).
5. **Disclosure overlay edge cases**: ASS control characters (`{`, `}`, `\`) and `·` in the text; headline disabled; clips shorter than 3 s of disclosure. The overlay must still render, escaped, clamped to the clip length (Task 3).

---

## Phase 0 — Owner setup (no code; days 0–2; ~3–4 h of owner time)

- [ ] **0.1 Approvals.** Owner decides D1–D13 ([13](13-risks-and-open-questions.md)). *Done when:* decisions recorded in `docs/13` with date.
- [ ] **0.2 Relocate and commit.** Move the project to `C:\dev\clipping-biz`; `git add .gitignore .gitattributes .claude docs CLAUDE.md && git commit -m "planning package"`. *Done when:* `git log` shows one commit; `git status` clean.
- [ ] **0.3 Brief survey (≤ 2 h).** Read 10–20 live briefs on contentrewards.com by hand. Fill `tracker/campaigns.csv` (template from Task 4's header list) for the candidate niche (business/tech/entrepreneurship, no finance). *Done when:* the survey shows ≥ 5 fresh open-join campaigns in the last 7 days **and** `cross_post_allowed` is recorded for each. If < 5, choose another niche and repeat.
- [ ] **0.4 Identity and accounts.** Create TikTok, YouTube channel, Instagram Professional by hand with one niche identity (name, bio, avatar); link them to one Content Rewards account; check that each platform's paid-promotion toggle is available (TikTok branded content; YouTube paid promotion; Instagram partnership label: note what it requires). *Done when:* three linked accounts appear in the Content Rewards dashboard.
- [ ] **0.5 Tools.** OpusClip Starter ($15); Anthropic API key with a $25 limit stored in Credential Manager. *Done when:* both work; costs entered in `tracker/costs.csv` (columns: `date,item,usd`).
- [ ] **0.6 Join 2–3 campaigns** whose sources are podcast episodes; save brief snapshots + SHA-256 into `tracker/briefs/`. *Done when:* `campaigns.csv` rows have `joined_date`, `brief_snapshot`, `brief_sha256`.
- [ ] **0.7 Start the market test (E3).** From day 2–3: 1 edit/day per platform via OpusClip, ramping to 2–3 edits/day by day 7. About 15% of edits are positive-control re-cuts (the creator's proven moments). Every edit gets on-screen + caption `#ad` and is checked against the brief before posting. Submit within 30 min. Log each post in `tracker/posts.csv` and minutes in `tracker/time_log.csv` (columns in Task 4). *Done when:* the first 3 posts are logged with all required columns.

## Phase 1 — PoC (code; ~12 h to Gate G1, plus ~4 h of validation tooling due by day 14)

### Task 1: Clipsmith spike (≤ 4 h; throwaway exploration, no production code)

**Files:**
- Create: `C:\dev\clipsmith` (clone), `C:\dev\clipsmith\.venv`, `docs/09-results.md` (spike section)

**Interfaces:**
- Produces: a working `python scripts\clipper_cli.py` in `C:\dev\clipsmith\.venv`, a prepared folder for one episode (used by Tasks 2, 8, 9), and `candidates.json` from the `candidates` command.

- [ ] **Step 1: Pre-run review (30 min).** Read `scripts/setup_env.py`, `scripts/clipper/download.py`, `select.py:1052-1075` (`call_llm`), `.claude-plugin/*`, `commands/*.md`, `skills/ai-clipping/SKILL.md`. Check the licenses of the models downloaded at runtime: WeSpeaker ResNet34 (`diarize.py:43`), MiniLM (`topics.py:29`), CED-tiny (`signals.py:51`). *Pass:* no new network endpoints beyond those listed in [03](03-repository-evaluation.md) §3; licenses permit commercial use. Otherwise stop and report.
- [ ] **Step 2: Environment.** Install `uv` from its official GitHub release (verify the published checksum). Then:
  `git clone https://github.com/Mocdew/ai-clipper C:\dev\clipsmith && git -C C:\dev\clipsmith checkout -b clipping-biz 9712f306`
  `uv venv --python 3.12 C:\dev\clipsmith\.venv`
  `uv pip install --python C:\dev\clipsmith\.venv -r scripts\requirements.lock`
  *Pass:* install completes with no build-from-source errors.
- [ ] **Step 3: Their test suite.** Run `python -m pytest -q` in `C:\dev\clipsmith`. *Pass:* all tests pass, or failures are recorded by name in `docs/09-results.md` and are clearly unrelated to transcription/selection/render.
- [ ] **Step 4: GPU transcription smoke test.** Use `whisper_model: large-v3-turbo` and `whisper_device: cuda`, then `python scripts\clipper_cli.py prepare <60-second authorized sample>`. *Pass:* transcript has word timestamps; the log shows `cuda`/`float16`, not a CPU fallback. If CUDA DLLs are missing, install the NVIDIA cuBLAS/cuDNN runtime wheels for CUDA 12 into the venv (named in D5) and retry once.
- [ ] **Step 5: End-to-end heuristic render.** `python scripts\clipper_cli.py run <5-minute authorized sample> --ai heuristic`, then `qa`. *Pass:* ≥ 1 clip at 1080×1920 with captions and audio; `qa` reports no failures.
- [ ] **Step 6: Record and decide.** Write pass/fail per step and wall-clock times in `docs/09-results.md`. *Pass on all steps:* keep branch `clipping-biz` (fork pinned). *Any fail after one fix attempt:* **rule D-PoC-1**: stop the PoC; E3 continues on OpusClip; Tasks 4–6 still run.

### Task 2: Sonnet selection config + campaign template (config only; TDD exception for configuration)

**Files:**
- Create: `config/clipsmith/config.local.yaml`, `config/clipsmith/campaign.template.yaml`, `config/clipsmith/selection-rules.md`
- Copy at runtime: these into `C:\dev\clipsmith` (Clipsmith reads `config.local.yaml` and `campaigns/<name>.yaml`)

**Interfaces:**
- Consumes: Task 1's working CLI and prepared episode folder.
- Produces: `moments.json` per episode, judged by Sonnet (fields `start`, `end`, `title`, `score`, optional `headline`, optional `segments`).

- [ ] **Step 1:** In `config.local.yaml`, set `ai.provider` (custom), `ai.base_url: https://api.anthropic.com/v1/`, `ai.model: claude-sonnet-5-5`, `ai.api_key_env: ANTHROPIC_API_KEY`, `ai.selection: judge`, `ai.temperature: 0.4`, `whisper_model: large-v3-turbo`, `cold_open: off`, headline on.
- [ ] **Step 2:** `selection-rules.md` holds the 7 hard gates and the rubric priors from [06](06-content-intelligence.md) (attribution: adapted from `social-media-skills/clipping-agency-skill`, MIT). `campaign.template.yaml` sets `brief: |` to the campaign's own brief followed by the contents of `selection-rules.md` (injected into the judge prompt by `_brief_parts`, `select.py:1209`), plus `required_hashtags: ["#ad"]` and `banned_words: []`.
- [ ] **Step 3: Verify.** Run `python scripts\clipper_cli.py select <episode folder>` on one full episode. *Pass:* `moments.json` has ≥ 5 moments of 20–60 s with headlines; the Console usage for the dedicated key shows the episode's cost; record the cost in `docs/09-results.md`.
- [ ] **Step 4: Commit** `config/clipsmith/*` in clipping-biz: `git commit -m "clipsmith config for sonnet judge and campaign template"`.

### Task 3: Disclosure overlay (patch in the Clipsmith fork, TDD)

**Files:**
- Modify: `C:\dev\clipsmith\scripts\clipper\captions.py` (add `disclosure_ass`; call it from `build_ass`)
- Modify: `C:\dev\clipsmith\config.default.yaml` (add a `disclosure:` block, empty by default)
- Test: `C:\dev\clipsmith\tests\test_disclosure.py`
- Create: `C:\dev\clipsmith\PATCHES.md` (one line per local patch)

**Interfaces:**
- Produces: `disclosure_ass(text: str, seconds: float, dur: float, dst: dict) -> str`, which returns one ASS `Dialogue:` line using style `Disclosure` (plus the style line added to the `[V4+ Styles]` section by `build_ass`). Config `disclosure: {text: str, seconds: float, position: "top_right"|"top_left"}`.

- [ ] **Step 1: Write failing tests** in `tests/test_disclosure.py`:
  - `test_disclosure_event_spans_first_seconds`: `disclosure_ass("#ad · paid promotion", 3.0, 45.0, {})` contains `Dialogue: 2,0:00:00.00,0:00:03.00,Disclosure` and the text `#ad · paid promotion`.
  - `test_disclosure_clamped_to_short_clip`: `dur=2.0` → end time `0:00:02.00`.
  - `test_disclosure_escapes_ass_control_chars`: text `"{x}\\y"` appears with braces and backslash escaped; no unescaped `{` in the text part.
  - `test_build_ass_includes_disclosure_when_configured`: `build_ass(...)` with a style containing `disclosure.text` → output has the `Disclosure` style and event; with no disclosure → neither.
  - `test_disclosure_present_when_headline_disabled`.
- [ ] **Step 2: Run** `python -m pytest tests/test_disclosure.py -v`. Expected: FAIL (`disclosure_ass` not defined).
- [ ] **Step 3: Implement** `disclosure_ass` following `headline_ass` (`captions.py:132`): small bold white text with a dark box, `\an9` for top_right or `\an7` for top_left, inside the safe zone (x ≥ 90 px from the edge, y ≈ 290 px); hook it into `build_ass` (`captions.py:154`).
- [ ] **Step 4: Run** the new tests, then the full suite `python -m pytest -q`. Expected: all pass.
- [ ] **Step 5: Verify visually:** render one clip with `disclosure.text` set; open a frame at t = 1 s (`frames` command). The text is visible and doesn't overlap the headline.
- [ ] **Step 6: Commit** on branch `clipping-biz`: `git commit -m "add campaign disclosure overlay"`; add a line to `PATCHES.md`.

### Task 4: Tracker schema and loader (`ops/`, TDD)

**Files:**
- Create: `pyproject.toml` (project `clipping-ops`, `requires-python = ">=3.12"`, dev dependency `pytest`), `ops/__init__.py`, `ops/tracker.py`, `tracker/posts.template.csv`, `tracker/campaigns.template.csv`, `tracker/time_log.template.csv`, `tracker/costs.template.csv`
- Modify: `.gitignore` (add `tracker/*.csv`, `!tracker/*.template.csv`, `tracker/briefs/`)
- Test: `tests/ops/test_tracker.py`, `tests/ops/fixtures/`

**Interfaces:**
- Produces:
  - `POST_COLUMNS`, `CAMPAIGN_COLUMNS`, `TIME_COLUMNS`, `COST_COLUMNS` (each `list[str]`; exact lists below).
  - Dataclasses `PostRow`, `CampaignRow`, `TimeRow(date: date, activity: str, minutes: int)`, `CostRow(date: date, item: str, usd: float)`. Field names equal column names; dates as `datetime.date`; counts as `int | None`; USD as `float`, defaulting to 0.0.
  - `load_posts(path: Path) -> list[PostRow]`, `load_campaigns(path: Path) -> list[CampaignRow]`, `load_time_log(path: Path) -> list[TimeRow]`, `load_costs(path: Path) -> list[CostRow]`.
  - `TrackerError(ValueError)` with messages naming the file, row number and column.

Exact columns:
- `posts.csv`: `post_id, date_posted, campaign_id, platform, account, producer, arm, transformation, clip_file, post_url, submitted, submitted_at, views_7d, nonfollower_pct, shorts_feed_pct, viewed_vs_swiped_pct, avg_pct_viewed, cleared_min, approval, rejection_reason, queued_usd, arriving_usd, received_usd, first_received_date, flag, notes`
- Enums:
  - `platform ∈ {tiktok, youtube, instagram}`
  - `producer ∈ {opusclip, pipeline}`
  - `arm ∈ {standard, positive_control}`
  - `transformation` is a `;`-list from `{none, context_card, setup_payoff, series, variant}`
  - `submitted ∈ {Y, N}`
  - `cleared_min ∈ {Y, N, pending}`
  - `approval ∈ {pending, approved, rejected}`
  - `flag ∈ {none, originality, bot, restriction, clawback}`
- `campaigns.csv`: `campaign_id, name, url, niche, cpm_usd, min_views, max_payout_usd, platforms, cross_post_allowed, launched_date, joined_date, brief_snapshot, brief_sha256, status`
- `time_log.csv`: `date, activity, minutes` with `activity ∈ {review, posting, submission, campaign_selection, metrics, admin, sales, dev}`
- `costs.csv`: `date, item, usd`

- [ ] **Step 1: Write failing tests:**
  - `test_loads_valid_fixture` (3 rows; types correct)
  - `test_missing_column_names_column`
  - `test_bad_enum_reports_row_number` (`platform=facebook` at row 3 → message contains `row 3` and `platform`)
  - `test_excel_quirks_accepted` (UTF-8 BOM, `12/31/2026` → `date(2026,12,31)`, `"1,234"` → `1234`, trailing blank rows ignored)
  - `test_blank_metrics_are_none_not_zero`
- [ ] **Step 2: Run** `python -m pytest tests/ops/test_tracker.py -v`. Expected: FAIL (module missing).
- [ ] **Step 3: Implement** with `csv.DictReader(open(path, encoding="utf-8-sig", newline=""))`; accept ISO `YYYY-MM-DD` and `M/D/YYYY` dates only.
- [ ] **Step 4: Run** the tests, then `python -m pytest -q`. Expected: PASS.
- [ ] **Step 5: Commit** `git commit -m "tracker schema and loader"`.

### Task 5: Gate metrics and decisions (`ops/gates.py`, TDD)

**Files:**
- Create: `ops/gates.py`
- Test: `tests/ops/test_gates.py`

**Interfaces:**
- Consumes: `PostRow`, `TimeRow` (Task 4).
- Produces:
  - `study_day(d: date, start: date) -> int` (day 1 = start).
  - `cohort(posts, start: date, first_day: int, last_day: int) -> list[PostRow]` (submitted == Y only).
  - `g2a_metrics(posts, times, start: date) -> G2aMetrics` (fields `approved_usd, cleared_rate, approval_rate, approved_per_ops_hour, flagged_platforms: set[str], settlement_days: int | None`).
  - `g2a_decision(m: G2aMetrics, today_day: int) -> dict[str, str]` (values `GO | INVESTIGATE | NO_GO`, including key `overall`).
  - `early_warning(posts, start: date) -> bool`.
  - `g2b_band(net_per_ops_hour: float) -> str`.
  - `payback_ok(minutes_saved_per_day: float, realized_per_hour: float, build_hours: float, reservation_rate: float = 25.0, months: int = 3) -> bool`.

Definitions (from [10](10-financial-model.md) §8):
- G2a cohort = days 1–14.
- `approved_usd = Σ(arriving_usd + received_usd)` excluding `flag == clawback`.
- `cleared_rate = Y / (Y + N)` (pending excluded).
- `approval_rate = approved / (approved + rejected)`.
- `approved_per_ops_hour = approved_usd / (Σ minutes of non-`dev` activities on days 1–14 / 60)`.

Thresholds:

| Metric | GO | INVESTIGATE | NO_GO |
|---|---|---|---|
| approved_usd | ≥ 120 | 50–120 | < 50 |
| cleared_rate | ≥ 0.30 | 0.15–0.30 | < 0.15 |
| approval_rate | ≥ 0.75 | 0.50–0.75 | < 0.50 |
| approved_per_ops_hour | ≥ 10 | 5–10 | < 5 |

Combination rules:
- **Settlement:** GO if `settlement_days ≤ 17`; INVESTIGATE if still unpaid and `today_day ≤ 35`; NO_GO if unpaid after day 35.
- **Platforms:** a flagged platform is NO_GO for that platform; all three flagged → overall NO_GO.
- **`overall`:**
  - NO_GO if (approved_usd NO_GO and cleared_rate NO_GO), or all platforms are flagged, or settlement is NO_GO.
  - GO if no metric is NO_GO and approved_usd is GO.
  - Otherwise INVESTIGATE.

Early warning: on every platform, < 10% of day-1–14 posts have `views_7d > 500`, **and** the median `views_7d` of `positive_control` posts is < 500.

G2b bands: `< 5 STOP`; `5 ≤ x < 15 INVESTIGATE`; `15 ≤ x < 25 CONTINUE`; `25 ≤ x ≤ 40 CONTINUE_CONSIDER_NICHE`; `> 40 SCALE_REVIEW`.

Payback: `(minutes_saved_per_day * 30 / 60 * realized_per_hour) * months >= build_hours * reservation_rate`.

- [ ] **Step 1: Write failing tests:**
  - one per threshold boundary (e.g. `approved_usd=120 → GO`, `119.99 → INVESTIGATE`, `49.99 → NO_GO`)
  - `test_pending_rows_excluded_from_rates`
  - `test_clawback_not_counted`
  - `test_dev_minutes_excluded_from_ops_hours`
  - `test_overall_no_go_when_money_and_clearing_fail`
  - `test_overall_go_requires_money_go`
  - `test_all_platforms_flagged_is_no_go`
  - `test_settlement_unpaid_day_30_investigate_day_36_no_go`
  - `test_early_warning_requires_positive_control_also_low`
  - `test_g2b_band_boundaries` (4.99, 5, 14.99, 15, 25, 40, 40.01)
  - `test_payback_example` (30 min/day, $15/h, 27 h → True; 28 h → False)
- [ ] **Step 2: Run** `python -m pytest tests/ops/test_gates.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the full suite. Expected: PASS.
- [ ] **Step 5: Commit** `git commit -m "validation gate metrics"`.

### Task 6: Weekly report (`ops/report.py`, TDD)

**Files:**
- Create: `ops/report.py`, `ops/__main__.py` (dispatch `python -m ops report …`)
- Test: `tests/ops/test_report.py`, `tests/ops/fixtures/report_expected.md`

**Interfaces:**
- Consumes: Tasks 4–5 (`load_posts`, `load_campaigns`, `load_time_log`, `load_costs`, gate functions).
- Produces: `render_report(posts, times, campaigns, costs, start: date, today: date) -> str` (Markdown), and the CLI `python -m ops report --tracker tracker --start YYYY-MM-DD [--today YYYY-MM-DD]`, which writes `reports/week-<n>.md`.

Report sections, in order:
1. Totals (posts by platform/producer/arm; minutes by activity; ops hours; cost to date).
2. Gate status (the early warning from day 14; G2a from day 28; G2b band from day 45, with realized net $/ops hour **and** all-in $/hour including `dev`).
3. Positive control vs standard: median `views_7d`, share > 500, share cleared.
4. Transformation features: median `% non-followers` per feature, labeled "directional only (n < 150)".
5. "Not enough evidence to conclude", a fixed paragraph from [06](06-content-intelligence.md).

- [ ] **Step 1: Write failing test** `test_report_matches_golden` on the fixture tracker with `today` fixed; plus `test_report_marks_gates_not_yet_due` (day 10 → "G2a due on day 28").
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the full suite. Expected: PASS.
- [ ] **Step 5: Commit** `git commit -m "weekly validation report"`.

### Task 7: Blind A/B rating page and scorer (`ops/abtest.py`, TDD)

**Files:**
- Create: `ops/abtest.py`, `ops/abtest_page.html` (template with inline JS)
- Test: `tests/ops/test_abtest.py`

**Interfaces:**
- Produces:
  - `@dataclass Pair(id: str, episode: str, left: Path, right: Path, left_arm: str, right_arm: str, repeat_of: str | None)`.
  - `make_pairs(a: dict[str, list[Path]], b: dict[str, list[Path]], arm_a: str, arm_b: str, n_pairs: int, seed: int, repeat_frac: float = 0.1) -> list[Pair]`: pairs only within the same episode; random left/right; `round(repeat_frac * n_pairs)` repeats with sides swapped.
  - `write_page(pairs: list[Pair], out_dir: Path) -> Path`: copies clips to `out_dir/c###.mp4`, writes `index.html` and `key.json`. The page shows, per pair, two videos, choice buttons Left / Right / Tie, and 3 yes/no questions (understandable without context? keep watching after 3 s? send to someone?), and exports results JSON.
  - `wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]`.
  - `score(results: list[dict], key: dict, arm: str) -> ABResult` (fields `wins, losses, ties, win_share, ci_low, ci_high, rater_consistency`).
  - `passes_must_bar(wins: int, losses: int, min_decided: int = 30) -> bool`.
  - CLI `python -m ops abtest make …` and `python -m ops abtest score …`.

- [ ] **Step 1: Write failing tests:**
  - `test_wilson_known_value`: `wilson(20, 30)` ≈ `(0.488, 0.808)` ±0.001.
  - `test_must_bar`: `passes_must_bar(22, 8)` is True; `passes_must_bar(20, 10)` is False; `passes_must_bar(25, 4)` is False because decided < 30.
  - `test_pairs_stay_within_episode`.
  - `test_repeats_are_swapped_copies` (n_pairs=30 → 3 repeats).
  - `test_page_hides_arms_and_filenames` (`index.html` contains neither the arm names nor any original filename, including names with spaces/non-ASCII).
  - `test_ties_excluded_from_win_share`.
  - `test_rater_consistency_from_repeats`.
- [ ] **Step 2: Run** `python -m pytest tests/ops/test_abtest.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement**; `key.json` is written next to, but never referenced by, `index.html`.
- [ ] **Step 4: Run** the full suite. Expected: PASS. Then open `index.html` from `file://` in a browser with 2 sample clips to confirm the videos play and export works.
- [ ] **Step 5: Commit** `git commit -m "blind A/B rating page and scorer"`.

### Task 8: Random gated-candidate baseline (`ops/baseline.py`, TDD)

**Files:**
- Create: `ops/baseline.py`
- Test: `tests/ops/test_baseline.py`, with a fixture copied from a real `candidates.json` produced in Task 1

**Interfaces:**
- Consumes: Clipsmith `candidates.json` and `moments.json`. Field names are confirmed against Task 1's real file. Assumed: `candidates[*].start`, `candidates[*].end`, `min_seconds`, `max_seconds`.
- Produces: `pick_random_candidates(candidates_doc: dict, picked: list[dict], k: int, seed: int) -> list[dict]`, which returns moments `{start, end, title}` that don't overlap any picked moment, fall within `[min_seconds, max_seconds]`, and are deterministic for a given seed. CLI `python -m ops baseline <episode folder> --k 5 --seed 1` writes `moments.random.json`, rendered with `clipper_cli.py render <folder> --moments moments.random.json`.

- [ ] **Step 1: Write failing tests:** `test_excludes_overlaps_with_picks`, `test_respects_length_bounds`, `test_deterministic_for_seed`, `test_returns_fewer_when_not_enough`.
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the full suite. Expected: PASS.
- [ ] **Step 5: Commit** `git commit -m "random gated-candidate baseline"`.

### Task 9: Run E1/E2 and decide Gate G1 (operational; ~2 h incl. rating)

**Interfaces:**
- Consumes: Tasks 2, 3, 7, 8 and 2–3 authorized episodes from joined campaigns.

- [ ] **Step 1:** For each episode, run `prepare`, `candidates`, `select` (Sonnet) and `render` for the top 5 picks with the disclosure on. Then `python -m ops baseline` → render 5 random gated candidates. Download OpusClip's top 5 for the same episode by hand.
- [ ] **Step 2:** `python -m ops abtest make` with pipeline vs random (≥ 36 pairs to allow for ties) and pipeline vs OpusClip (≥ 20 pairs). The owner plus 1–2 target-audience raters rate.
- [ ] **Step 3:** `python -m ops abtest score`. Record the E1 results (win share, CI, consistency) and the E2 checks (QA pass ≥ 90%, would-post ≥ 70%, render ≤ 2 min/clip, hook truthfulness: 0 misleading among approved) in `docs/09-results.md`.
- [ ] **Step 4: Gate G1.**
  - Must bar met and E2 passed → switch E3 `producer` to `pipeline` from the next day.
  - Otherwise, apply the fix-once rule ([09](09-benchmarking-strategy.md)): one ≤ 2 h revision of `selection-rules.md`, then re-rate. If it still fails, stay on OpusClip.
- [ ] **Step 5 (optional, overnight):** set `OLLAMA_CONTEXT_LENGTH=32768` (Ollama's OpenAI-compatible endpoint can't pass `num_ctx`), run `select` with `ai.base_url: http://localhost:11434/v1`, `ai.model: gpt-oss:20b`, and add its picks as a third arm on one episode. Record its quality and time only; there is no decision attached.

## Phase 2 — Validation operations (days ~3–45)

- [ ] **Daily (~90 min budget):**
  - Pick fresh campaigns (< 72 h old or > 50% budget left) and read their briefs.
  - Produce 2–3 edits with ~15% positive control, rotating transformation features, and choosing per-platform variants where briefs allow.
  - Review the clips (pipeline: `clipper_cli.py review <folder>` opens the local review page; OpusClip: its editor) and run the review checklist: disclosure, hashtags, length, platform, cross-posting allowed, campaign still open, no misrepresentation.
  - Post natively, submit within 30 min, and log in the tracker.
- [ ] **Weekly (Sunday, ~30 min):**
  - Export platform analytics CSVs and update the 7-day views/diagnostics columns.
  - Update payout states from the Content Rewards dashboard.
  - Run `python -m ops report`.
  - Check account status pages for originality or restriction notices.
- [ ] **Day 14:** early-warning check (Task 5 rule). If it fires: stop, or change niche/identity (owner decision).
- [ ] **Day 28: Gate G2a** on the day 1–14 cohort. NO_GO → stop clipping (Track B continues). INVESTIGATE → continue with one named lever. GO → continue.
- [ ] **Day ~45: Gate G2b.** Apply the band. If ≥ $15/h, list candidate Phase 3 automation items and approve each by `payback_ok`. Write `docs/09-results.md` § Validation outcome and update [12](12-roadmap.md).

## Effort and cost summary

| Block | Owner time | Build time (Claude Code; Sonnet recommended for implementation) | Cash |
|---|---|---|---|
| Phase 0 | 3–4 h | — | OpusClip $15; API key setup |
| Task 1 spike | ~1 h attended | ≤ 4 h | — |
| Tasks 2–3, 7–8 | ~1 h review | ~6 h | ≈ $1–5 API |
| Task 9 (E1/E2, G1) | ~2 h (rating) | ~1 h | ≈ $2–5 API |
| Tasks 4–6 (by day 14) | ~0.5 h review | ~4 h | — |
| Phase 2 operations | ~90 min/day × up to 45 days | — | API ≤ $25 total; OpusClip month 2 only if the pipeline didn't take over |
| **Total** | **~70–80 h incl. operations** | **~15–16 h** | **≈ $41–57** |

If the spike fails (D-PoC-1), the build drops to ~8 h (Tasks 4–6 plus the spike) and E3 runs entirely on OpusClip.

## Risks specific to this plan

- Clipsmith config keys differ from the defaults read during planning: confirm in Task 1 and adjust Task 2 only.
- Anthropic's OpenAI-compatible endpoint is "not production-ready": acceptable for the PoC. A native caller with prompt caching is a Phase 3 item if the pipeline is kept.
- `candidates.json` field names: Task 8 confirms them against a real file before writing tests.
- Rater scarcity: if no target-audience rater is available, the owner rates alone and E1 results are marked "single rater".
