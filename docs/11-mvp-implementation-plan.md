# Clipping Validation (Phase 0–2) Implementation Plan — Revision 2

> **For agentic workers:** REQUIRED SUB-SKILL: use the `subagent-driven-development` or `executing-plans` skill
> (plain skill names in this harness) to implement this plan task by task. Steps use checkbox (`- [ ]`) syntax.
> **Authorization (owner, 2026-12-11):** D1–D13 resolved ([13](13-risks-and-open-questions.md)).
> - **Approved:** the Clipsmith spike and the reviewed dependencies, to begin in the **Sonnet implementation session**.
> - **Separate owner action required:** paid purchases, API credits and account creation. See Phase 0 owner steps.
> - **Not authorized:** remote repos, pushes, publishing automation, browser automation.

**Goal:** With ≤ $50 and minimal owner time, produce two independent verdicts:
- **Objective A (commercial):** does paid clipping pay? Decided by E3 + G2a/G2b.
- **Objective B (technical):** can local models with skills select and produce competitive clips? Decided by E1 + E2
  + G1-T.

**Architecture:**
- E3 runs on OpusClip + manual posting + tracker CSVs.
- The PoC spikes Clipsmith for transcription, candidate pools and rendering.
- A small stdlib-only package `clipcore/` holds the generic, campaign-agnostic parts: LLM clients with budget
  guard, selection runner, moment locator, blind rating and scoring.
- A separate `ops/` package holds the Content Rewards–specific tracker, gates and report.
- Design: [05](05-system-architecture.md). Experiment design: [09](09-benchmarking-strategy.md).

**Tech Stack:** Python 3.12 via `uv`; Clipsmith @ `9712f306` (faster-whisper large-v3-turbo fp16, OpenCV YuNet,
FFmpeg 9.1 + libass); Ollama 0.40.21 native `/api/chat`; Anthropic Messages API over HTTPS (stdlib `urllib`, no
SDK); pytest; CSV/JSON files.

**Spec:** [09-benchmarking-strategy.md](09-benchmarking-strategy.md) (primary), [10](10-financial-model.md) §8 (gates),
[06](06-content-intelligence.md) (rubric), [08](08-compliance-and-security.md) (rules).

## Execution status (Sonnet session, 2026-12-11; evidence in [09-results.md](09-results.md))

| Task | Status | Deviations (ruled; see ledger in `.superpowers/`, summarized in 09-results) |
|---|---|---|
| 1 Spike | **Done: PASS** | none |
| 2 `clipcore.llm` | **Done** | native Ollama client; `images`, retries, `ollama_ps`; resource monitor added |
| 3 Selection runner + skill pack | **Done** | contract changed to "rank k+3, code keeps top k non-overlapping"; chronological neutral ids (position-bias fix); deterministic gate + quote cross-checks |
| 4 Locator | **Done** (unit-tested; not yet run on real OpusClip/proven snippets) | char-level similarity |
| 5 Rating | **Done** | clip is the unit; **episode-clustered** CI; "pilot" status unless >=6 episodes (owner D14) |
| 6 Batch runner | **Done** (real run: 11/11 jobs) | + source guard, lock, retry cap, mock premium |
| 7 `ops` | **Done** | revised columns/time categories; explicit-assertion report tests |
| 8 Disclosure overlay | **Done** (pulled forward per owner) | one upstream patch, 8 tests |
| 9 Publication package | **Not built** (Tier-S: no measured bottleneck yet) | |
| 10 G1-T analysis | **Blocked**: needs real arms + human ratings | |
| 11 Offer docs | **Not started** (after G1-T) | |

## Global Constraints

- **Location:**
  - Project root `C:\dev\clipping-biz` (git, local only).
  - Clipsmith clone at `C:\dev\clipsmith`, local branch `clipping-biz` from `9712f306`.
  - No GitHub fork, no remote, no push.
- **Python:** 3.12 via `uv` in each repo's `.venv`. `clipcore/` and `ops/` use the **standard library only**; pytest
  is the only dev dependency.
- **Clipsmith:** never run its `scripts/setup_env.py`; never install it as a Claude Code plugin. No browser cookies
  for yt-dlp; prefer campaign-provided files.
- **GPU:**
  - Strictly sequential GPU work.
  - Unload Ollama models (`keep_alive: 0`) before transcription or rendering.
  - Never assume a model fits in VRAM: record the `ollama ps` processor split.
- **Ollama:** use the native `/api/chat` only, with explicit `options.num_ctx`. Raise `TruncationError` when
  `prompt_eval_count >= 0.98 * num_ctx`.
- **Anthropic:**
  - Model `claude-sonnet-5-5`; pricing constants $2 / $10 per million input/output tokens.
  - Key in `ANTHROPIC_API_KEY`, stored in Windows Credential Manager.
  - Provider side: **prepaid credits of $10 with auto-reload off.**
  - App side: `Budget(cap_usd=9.50)` refuses calls whose estimated cost would exceed the cap.
  - Sonnet never evaluates its own picks in a decision.
- **Metered services:** no Higgsfield, Seedance, ElevenLabs or other metered creative services.
- **Selection benchmark:**
  - Pool = Clipsmith `candidates` with `k=30`.
  - Every arm picks **5**.
  - Temperature `0.2`, seeds `1`, gpt-oss `think: "low"`.
  - Benchmark renders use `config/clipsmith/benchmark.yaml` (headline **off**, disclosure **off**, one caption style).
- **Disclosure (production only):** on-screen `#ad · paid promotion` for the first 3.0 s; captions start with `#ad`.
- **Clip length:** 20–60 s unless a brief says otherwise (hard 15–90 s).
- **Time categories** (`time_log.csv`, one row per activity, per day):
  - Operating: `campaign_discovery, campaign_evaluation, source_acquisition, creative_evaluation, video_review,
    editing_corrections, publication, submission, analytics, troubleshooting, maintenance`.
  - Separate: `retainer, technical_evaluation, dev`.
  - Operating $/hour uses only the operating categories.
- **Gate thresholds:** exactly as in [10](10-financial-model.md) §8 and [09](09-benchmarking-strategy.md)
  (B1: 95% CI lower bound > 50%, ≥ 30 decided derived pairs).
- **Git:** media, models, `runs/`, tracker data and credentials stay out of git.

## Review Focus

1. **Silent context truncation** on long transcripts. Expected: refuse, never return partial-context picks (Task 2).
2. **LLM returns ids not in the pool, duplicates, fewer than 5 picks, or prose around JSON.** Expected: ≤ 2 retries
   with the validation error, then the arm is marked failed for that episode, never filled with guesses (Task 3).
3. **Budget cap reached mid-batch.** Expected: stop cleanly, log the remaining work, never exceed the cap (Task 2).
4. **Rating page on `file://`** with awkward filenames; ties and repeats. Expected: no arm or filename leakage;
   ties excluded from win share (Task 5).
5. **Excel-edited tracker CSVs** (BOM, US dates, `1,234`) and pending metrics. Expected: load or fail with the row
   number; pending is never zero (Task 7).

---

## Phase 0 — Owner setup (days 0–1; owner ≈ 3 h one-off)

- [ ] **0.1 Done:** decisions recorded; relocation + first commit `2a8bd42`. Owner may delete the OneDrive copy after
  checking `C:\dev\clipping-biz`.
- [ ] **0.2 Brief survey (≈ 1.5 h, by hand; the Sonnet session may draft the sheet).** Read 10–20 live briefs on
  contentrewards.com in business / technology / AI / entrepreneurship podcasts (exclude finance, investing and
  restricted categories). Record in `tracker/campaigns.csv`:
  - freshness and new-account eligibility;
  - approved source material;
  - minimum views, budget remaining, CPM and per-clip cap;
  - cross-posting permission;
  - originality / editing rules;
  - disclosure wording;
  - submission deadline;
  - platform restrictions.
  *Gate:* ≥ 5 fresh open-join campaigns in the last 7 days and new accounts eligible. If it fails, the survey
  sheet recommends alternative niches; **no accounts are created** until the owner picks.
- [ ] **0.3 Brand identity.** After the gate passes, the Sonnet session proposes 3 independent brand names, bios and
  avatar concepts. The owner picks one. Never the owner's name or Presto accounts.
- [ ] **0.4 Pricing check before any purchase (≈ 20 min).** Confirm on the live pages:
  - OpusClip Starter: monthly price, credit limit, watermark-free output, commercial use on paid plans, auto-renew
    and cancellation terms; choose **monthly, not annual**.
  - Anthropic: prepaid credit minimum, and that auto-reload is **off**.
  Record in `docs/10-financial-model.md` §1.
- [ ] **0.5 Owner purchases and accounts (owner only).**
  - Buy OpusClip Starter and set a cancellation reminder 3 days before renewal.
  - Buy $10 of Anthropic credits and create a dedicated key.
  - Create TikTok, YouTube and Instagram Professional accounts for the brand and link them to Content Rewards.
  - Check each platform's paid-promotion toggle and record what it requires.
  - Join 2–3 campaigns whose sources are podcast episodes; save brief snapshots and SHA-256 to `tracker/briefs/`.
  - Log costs in `tracker/costs.csv`.
- [ ] **0.6 Start E3 (day 2).** 1 edit/day for days 2–3, then 2 edits/day; each edit to every platform its brief
  allows. ≈ 15% positive control. Disclosure on every clip. Submit within 30 min; log in the tracker.
- [ ] **0.7 Positive-control moments (≈ 10 min per benchmark episode).** For each E1 episode, the owner watches the
  creator's top Shorts and writes their first spoken line into `runs/e1/<episode>/proven.txt`.

## Phase 1 — PoC (build ≈ 15 h core + ≤ 2 h conditional)

### Task 1: Clipsmith spike (≤ 4 h; throwaway exploration; stop at the cap)

**Files:** Create `C:\dev\clipsmith` (clone + `.venv`), `docs/09-results.md` § Spike.
**Interfaces:** Produces a working `C:\dev\clipsmith\.venv\Scripts\python scripts\clipper_cli.py` with `prepare`,
`candidates`, `render --moments`, and `qa` verified; it records the real `candidates.json` and `moments.json` field
names used by Tasks 3 and 6.

- [ ] **Step 1: Review (≤ 30 min).**
  - Confirm `git rev-parse HEAD == 9712f306bd5043c1e3b11aa0be9a339356859434`.
  - Read `scripts/setup_env.py`, `scripts/clipper/download.py`, `select.py:1052-1075`, `.claude-plugin/*`,
    `commands/*.md`, `skills/ai-clipping/SKILL.md`.
  - Check the licenses of WeSpeaker ResNet34 (`diarize.py:43`), MiniLM (`topics.py:29`) and CED-tiny
    (`signals.py:51`) before any download.
  - *Pass:* no endpoints beyond [03](03-repository-evaluation.md) §3; licenses permit commercial use.
- [ ] **Step 2: Environment.**
  - Install `uv` from its official GitHub release, with the checksum verified.
  - `uv venv --python 3.12`, then `uv pip install -r scripts\requirements.lock`.
  - Record versions in `docs/09-results.md` (Python, uv, faster-whisper, ctranslate2, onnxruntime, opencv, numpy,
    yt-dlp, any NVIDIA runtime wheels).
- [ ] **Step 3:** run `python -m pytest -q`. *Pass:* all green, or failures listed by name and unrelated to
  prepare/candidates/render.
- [ ] **Step 4: GPU transcription** of a 60 s authorized sample with `whisper_model: large-v3-turbo`,
  `whisper_device: cuda`. *Pass:* word timestamps; log shows cuda/float16. At most one retry after adding the CUDA 12
  cuBLAS/cuDNN runtime wheels.
- [ ] **Step 5: End-to-end** `run <5-minute sample> --ai heuristic`, then `qa`. *Pass:* ≥ 1 clip at 1080×1920 with
  captions and audio; `qa` clean. Record wall-clock, peak VRAM (`nvidia-smi`) and peak RAM.
- [ ] **Step 6: Decide.**
  - **Pass:** keep branch `clipping-biz`.
  - **Fail, or 4 h reached:** **D-PoC-1**. Stop, document, and recommend the simplest fallback. Usually:
    E1 continues with OpusClip-only rendering and arms C/D/E select from **transcripts produced by faster-whisper
    installed alone** (owner approval needed). Never spend extra hours rescuing the repo without approval.

### Task 2: `clipcore.llm`: clients, truncation guard, budget guard (TDD)

**Files:** Create `pyproject.toml` (project `clipping-biz`, `requires-python = ">=3.12"`, dev `pytest`),
`clipcore/__init__.py`, `clipcore/llm.py`. Test: `tests/clipcore/test_llm.py`.

**Interfaces (Produces):**
- `@dataclass LLMResult(text: str, model: str, prompt_tokens: int, output_tokens: int, seconds: float, usd: float, settings: dict)`
- `class TruncationError(RuntimeError)`
- `class BudgetExceeded(RuntimeError)`
- `class Budget`, constructed as `Budget(cap_usd: float, ledger: Path)`:
  - `.spent() -> float` (sums the `usd` column of the ledger CSV);
  - `.check(estimated_usd: float) -> None` (raises when `spent + estimated > cap`);
  - `.record(r: LLMResult, arm: str, purpose: str) -> None`.
- `estimate_tokens(text: str) -> int` (= `ceil(len(text) / 3)`).
- `ollama_chat(model: str, system: str, user: str, *, num_ctx: int, temperature: float, seed: int, think: str | bool | None, schema: dict | None, keep_alive: int | str = "5m", host: str = "http://localhost:11434", http=None) -> LLMResult` (usd = 0.0)
- `unload(model: str, host: str = ..., http=None) -> None` (sends `keep_alive: 0`).
- `anthropic_chat(model: str, system: str, user: str, *, max_tokens: int, temperature: float, budget: Budget, http=None) -> LLMResult`
- `PRICES = {"claude-sonnet-5-5": (2.0, 10.0)}` (USD per million tokens).
- The `http` parameter is an injectable callable `(url, payload: dict, headers: dict) -> dict` for tests. The
  default uses `urllib.request`.

- [ ] **Step 1: Failing tests:**
  - `test_ollama_payload_sets_num_ctx_seed_temperature_think`;
  - `test_truncation_error_when_prompt_fills_context` (`prompt_eval_count=4090, num_ctx=4096` → raises);
  - `test_no_truncation_below_threshold`;
  - `test_anthropic_cost_computed_from_usage` (1,000,000 in + 100,000 out → $3.00);
  - `test_budget_blocks_call_that_would_exceed_cap` (spent 9.40, estimate 0.20, cap 9.50 → `BudgetExceeded`, and `http` never called);
  - `test_budget_record_appends_ledger_row`;
  - `test_missing_api_key_raises_clear_error`.
- [ ] **Step 2:** run `python -m pytest tests/clipcore/test_llm.py -v`. Expected: FAIL (module missing).
- [ ] **Step 3: Implement.**
  - Anthropic: POST `https://api.anthropic.com/v1/messages` with headers `x-api-key`, `anthropic-version: 2023-06-01`.
  - Estimate = `estimate_tokens(system+user) * in_price + max_tokens * out_price`.
- [ ] **Step 4:** full suite PASS. **Step 5:** commit `"clipcore llm clients with truncation and budget guards"`.

### Task 3: `clip-selection` skill pack + selection runner (TDD for code; pack content reviewed)

**Files:**
- Create `skills/clip-selection/` (`SKILL.md`, `basic.md`, `rubric.md`, `knowledge.md`, `schema.json`, `CHANGELOG.md`)
  and `clipcore/selection.py`.
- Test: `tests/clipcore/test_selection.py` + fixture `tests/clipcore/fixtures/candidates.json` (copied from Task 1).

**Pack content:**
- `rubric.md`:
  - The 7 hard gates from [06](06-content-intelligence.md).
  - 12 dimensions scored 1–5 with an evidence quote: hook strength, immediate comprehension, standalone coherence,
    curiosity, emotional relevance, audience relevance, specificity, setup and payoff, truthfulness, context
    preservation, shareability, editorial-transformation potential.
  - Stated as **editorial signals, not virality predictions**.
- `knowledge.md`: concise, attributed adaptations of clipping-agency-skill (gates, edge snapping, diversity),
  reverse-niche-skill ("recipe vs luck", judge against the niche's norm) and Clipsmith's ai-clipping rules
  (read in Task 1).
- `basic.md`: one paragraph, no rubric.
- `schema.json`:
  - `picks`: exactly k items `{id, rank, title, reason, rubric{12 dims: {score, quote}}}`; `rubric` required only in
    skilled mode.
  - `verdicts`: one `{id, gate_pass, score_1_10, reason}` per pool id; skilled mode only.

**Interfaces (Produces):**
- `@dataclass Candidate(id: int, start: float, end: float, text: str)`
- `@dataclass Selection(arm: str, episode: str, picks: list[dict], verdicts: list[dict], settings: dict, ok: bool, error: str | None)`
- `class SelectionError(ValueError)`
- `load_pool(candidates_json: Path, transcript_json: Path) -> list[Candidate]` (field names per Task 1).
- `pick_random(pool: list[Candidate], k: int, seed: int) -> Selection` (arm `A`).
- `build_prompt(mode: Literal["basic", "skilled"], pack: Path, pool: list[Candidate], brief: str, k: int) -> tuple[str, str]`
- `parse_selection(text: str, pool_ids: set[int], k: int, mode: str) -> tuple[list[dict], list[dict]]`
  - Tolerates prose around a single JSON object.
  - Rejects unknown or duplicate ids and wrong pick counts.
  - In skilled mode, rejects missing verdicts.
- `run_arm(arm: str, mode: str, call: Callable[[str, str], LLMResult], pool, brief, k, pack, retries=2) -> Selection`
  (on a validation failure, re-asks with the error appended).
- `write_moments(sel: Selection, pool: list[Candidate], out: Path) -> Path` (Clipsmith format
  `[{"start","end","title"}]`).
- `save_selection(sel: Selection, out: Path) -> Path` (JSON with settings, picks, verdicts: the record of
  rejected candidates and reasoning).

- [ ] **Step 1: Failing tests:**
  - `test_random_pick_deterministic_and_k`;
  - `test_parse_accepts_json_wrapped_in_prose`;
  - `test_parse_rejects_unknown_id`;
  - `test_parse_rejects_duplicate_ids`;
  - `test_parse_rejects_wrong_count`;
  - `test_skilled_requires_verdict_for_every_pool_id`;
  - `test_run_arm_retries_with_error_then_succeeds` (fake `call` returns bad then good);
  - `test_run_arm_marks_failed_after_retries` (`ok=False`, no fabricated picks);
  - `test_basic_and_skilled_prompts_differ_only_in_instructions` (same pool block, same output section);
  - `test_write_moments_uses_candidate_times`.
- [ ] **Step 2:** run them. Expected: FAIL.
- [ ] **Step 3:** implement; write the pack files.
- [ ] **Step 4:** full suite PASS.
- [ ] **Step 5:** run arm D on one real episode **unattended**, by hand once, and record runtime and the `ollama ps`
  split.
- [ ] **Step 6:** commit `"clip-selection skill pack and selection runner"`.

### Task 4: `clipcore.locate`: put OpusClip and proven moments on the source timeline (TDD)

**Files:** `clipcore/locate.py`; test `tests/clipcore/test_locate.py`.
**Interfaces:** `locate(snippet: str, source_words: list[dict], min_ratio: float = 0.8) -> tuple[float, float] | None`
(word-level `difflib.SequenceMatcher` over lowercased, punctuation-stripped tokens; returns the source start/end
seconds of the best window, or None below `min_ratio`). OpusClip clips are transcribed with Clipsmith's
`prepare`; the `proven.txt` first lines are extended to the next sentence end and then clipped to 20–60 s.

- [ ] **Step 1: Failing tests:** `test_exact_snippet_found`, `test_snippet_with_asr_differences_found` (two words
  changed), `test_unrelated_snippet_returns_none`, `test_returns_earliest_of_equal_matches`.
- [ ] **Steps 2–4:** run FAIL → implement → full suite PASS. **Step 5:** commit `"moment locator"`.

### Task 5: `clipcore.rating`: blind rating session and scoring (TDD)

**Files:** `clipcore/rating.py`, `clipcore/rating_page.html`; test `tests/clipcore/test_rating.py`.

**Interfaces (Produces):**
- `build_session(clips: dict[str, list[Path]], out_dir: Path, seed: int, repeat_frac: float = 0.1, mode: Literal["clips", "pairs"] = "clips", pairs: list[tuple[Path, Path]] | None = None) -> Path`
  - `clips` maps a moment key to its file; `key.json` maps the moment key to its arms.
  - Copies each file once as `c###.mp4`, shuffled; writes `index.html` (videos + 1–7 rating + 3 yes/no, or
    left/right/tie in pairs mode) and `key.json` (never referenced by the page).
  - Exports results JSON with a rater name.
- `win_share(ratings: list[dict], key: dict, arm_x: str, arm_y: str) -> tuple[int, int, int]` (wins, losses, ties
  over within-rater, within-episode clip pairs).
- `bootstrap_ci(ratings, key, arm_x, arm_y, n_boot: int = 2000, seed: int = 0) -> tuple[float, float]` (resamples
  clips within rater).
- `passes_formal_bar(wins: int, losses: int, ci_low: float, min_decided: int = 30) -> bool`
- `wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]` (pairs mode)
- `spearman(x: list[float], y: list[float]) -> float`
- `rater_consistency(ratings) -> float` (share of repeated clips rated within ±1)

- [ ] **Step 1: Failing tests:**
  - `test_page_hides_arms_and_original_filenames` (names with spaces and non-ASCII);
  - `test_shared_moment_rated_once_credited_to_each_arm`;
  - `test_win_share_excludes_ties`;
  - `test_formal_bar_requires_30_decided_and_ci_above_half`;
  - `test_wilson_known_value` (`wilson(20,30)` ≈ (0.488, 0.808));
  - `test_bootstrap_ci_deterministic_for_seed`;
  - `test_spearman_known_value`;
  - `test_repeats_count_is_round_ten_percent`.
- [ ] **Steps 2–4:** FAIL → implement → full suite PASS. Open `index.html` via `file://` with two sample clips:
  playback and export work.
- [ ] **Step 5:** commit `"blind rating sessions and scoring"`.

### Task 6: E1 batch runner + machine-time log (unattended overnight)

**Files:**
- `clipcore/e1_batch.py`; `config/clipsmith/benchmark.yaml`; `config/clipsmith/production.yaml`.
- Test: `tests/clipcore/test_e1_batch.py` (planning logic only; the external commands are injected).

**Interfaces:** `plan_jobs(episodes: list[Path], arms: list[str]) -> list[Job]` orders jobs GPU-safely:
1. transcription for all episodes;
2. `candidates`;
3. Ollama arms C, D grouped by model, followed by `unload`;
4. Sonnet arm E;
5. random arm A;
6. render of every arm's moments (and the located B/F moments) with `benchmark.yaml`;
7. `qa`;
8. LLM-as-evaluator scoring (gpt-oss, then qwen3.5 with `think: false`, then Sonnet) of every rated clip's
   transcript.

`run_jobs(jobs, runner, log: Path) -> None` appends `job, episode, arm, start, end, minutes, ok, error` to
`runs/machine_log.csv` and resumes by skipping jobs already marked ok. The CLI is `python -m clipcore.e1_batch
runs/e1 --arms A,C,D,E`.

- [ ] **Step 1: Failing tests:**
  - `test_transcription_before_any_llm_job`;
  - `test_ollama_jobs_followed_by_unload_before_render`;
  - `test_resume_skips_completed_jobs`;
  - `test_failed_job_logged_and_batch_continues`;
  - `test_budget_exceeded_stops_remaining_paid_jobs_only`.
- [ ] **Steps 2–4:** FAIL → implement → full suite PASS.
- [ ] **Step 5:** run 3 episodes overnight; morning check of `machine_log.csv` and `docs/09-results.md` § Runtime.
  Commit `"E1 batch runner"`.

### Task 7: `ops`: tracker, gates, report (TDD; needed by day 14)

As specified in Revision 1, Tasks 4–6. Read them with `git show 2a8bd42:docs/11-mvp-implementation-plan.md`; their exact columns, thresholds and tests still apply ( loaders, `g2a_metrics`/`g2a_decision`, `early_warning`, `g2b_band`,
`payback_ok`, `render_report`, CLI `python -m ops report`), with these changes:

- **posts.csv** adds `edit_id, selection_arm, eligible_views, paid_views, budget_exhausted (Y/N/unknown)`.
- **time_log.csv** uses the activity categories in Global Constraints.
- **New `runs/machine_log.csv`** (read only).
- **Report** adds:
  - views in three tiers (raw / eligible / paid);
  - counts of rejected submissions and budget-exhausted posts;
  - **operating profit per operating hour** and **cumulative project profitability** (received − all costs, with
    dev + setup + technical-evaluation hours shown);
  - machine hours and estimated electricity (kWh × $0.15, ASSUMPTION);
  - approved-but-unsettled separate from received;
  - retainer hours and revenue in their own section.
- **Extra failing tests:**
  - `test_operating_hours_exclude_dev_retainer_and_technical_evaluation`;
  - `test_three_view_tiers_reported_separately`;
  - `test_cumulative_profitability_includes_setup_hours`.

Commit `"validation tracker, gates and report"`.

### Task 8 (conditional on G1-T pass): disclosure overlay patch in the fork

Unchanged from Revision 1 Task 3 (`git show 2a8bd42:docs/11-mvp-implementation-plan.md`): `disclosure_ass(...)` in `captions.py`, 5 tests, `PATCHES.md`. Only needed when the
pipeline takes over E3 production.

### Task 9 (conditional, Tier-S automation): publication package

**Built only if** the day-1–7 time log shows `publication + submission + editing_corrections` ≥ 15 min/day **and**
the item meets the Tier-S criteria ([14](14-architecture-decisions.md) ADR-020).

`python -m ops package <clip folder> --campaign <id>` writes, per platform:
- the final video;
- title and description;
- required hashtags with `#ad` first;
- the disclosure note;
- the campaign id and submission URL;
- the authorization record path;
- a checklist.

It reuses Clipsmith's `post_queue.csv` generation where possible. Tests:
`test_caption_starts_with_ad`, `test_required_hashtags_present`, `test_only_brief_allowed_platforms_packaged`.

### Task 10: G1-T analysis (≈ 1 h build-side + owner rating)

- [ ] Build the clip rating session (arms A–F, de-duplicated) and the E2 pair sessions (E2a, E2b). Ratings:
  owner + ≥ 1 non-owner rater.
- [ ] Score B1–B6, the LLM-as-evaluator correlations and E2. Write `docs/09-results.md` with settings, CIs and what is
  **not** concluded.
- [ ] Apply G1-T ([09](09-benchmarking-strategy.md)). Switch the E3 producer only if B4 allows.

### Task 11 (docs only, week 2–3, after G1-T): Presto / retainer offer package (D2)

Write `docs/15-short-form-offer.md`:
- the offer (deliverables, turnaround, revisions);
- illustrative pricing tiers;
- prospect criteria and a list *method* (no contact);
- 2 outreach templates;
- the sample-quality bar (≥ G1-T pass);
- realistic production / revision / sales / admin hours per client per month;
- separate retainer economics.

Portfolio links point to our published posts only. Reusing campaign footage as marketing needs creator permission.
**No outreach without approval.**

## Week 1 schedule (who does what)

| Day | Owner (active) | Sonnet session (build) | Unattended machine |
|---|---|---|---|
| 0 | Brief survey 0.2 (~1.5 h), pricing check 0.4 (~20 min) | Draft the survey sheet; Task 1 spike (≤ 4 h; owner approves installs) | — |
| 1 | Brand pick 0.3; purchases, accounts, joins 0.5 (~1 h) | Tasks 2–3 | Spike leftovers (model downloads) |
| 2 | E3 starts: 1 edit (~40 min) | Tasks 4, 6 | — |
| 3 | E3: 1 edit (~40 min); proven lines 0.7 (~30 min) | Task 5 | **E1 batch: 3 episodes** (~5–7 h) |
| 4 | E3: 2 edits (~55 min) | Task 7 | LLM-as-evaluator scoring (if not finished) |
| 5 | E3 (~55 min) + rating sitting 1 (~25 min) | Task 10 prep; send the page to a non-owner rater | — |
| 6 | E3 (~55 min) + rating sitting 2 (~25 min) + E2 pairs (~30 min) | — | — |
| 7 | E3 (~55 min) + rating sitting 3 (~25 min) | Task 10 scoring → G1-T; weekly report | Re-renders if the producer switches |

**Week-1 owner time:**
- Operating time ≈ 40–55 min/day, within the 60–75 target.
- **Plus one-off setup ≈ 3 h (days 0–1) and technical evaluation ≈ 1.5–2 h (days 5–7).**
- On days 5–7 the total exceeds 75 min. That is the cost of Objective B's human ratings. The lighter 2-episode
  option saves ~25–30 min ([09](09-benchmarking-strategy.md)).

## Effort and cost summary

| Block | Build hours | Owner hours | Cash |
|---|---|---|---|
| Spike (Task 1) | ≤ 4 | ~0.5 | — |
| Tasks 2–6 (clipcore + batch) | ~8 | ~0.5 review | Sonnet ≈ $1–2 |
| Task 7 (ops) | ~3 | — | — |
| **Core total** | **≈ 15** | | |
| Conditional Tasks 8–9 | ≤ 2 | — | — |
| Task 10 (G1-T) | ~1 | 1.5–2 rating | ≈ $0.5 |
| Task 11 (docs) | ~1–2 (Claude) | ~0.5 review | — |
| Phase 0 | — | ~3 | OpusClip $15; credits $10 |
| E3 operations, days 2–45 | — | per the D11 targets | — |

**Over-budget simplification order** (if core > 16 h):
1. Enter B/F moments manually by timestamp instead of Task 4 (−1 h).
2. Run the LLM-as-evaluator only for gpt-oss (−0.5 h compute).
3. Drop Task 9.

**Never cut:** B1 (D vs A), C vs D, D vs E, or E2.

## Risks specific to this revision

- **Pool ceiling:** all LLM arms pick from a heuristic pool of 30, so a moment the pool misses can't be chosen.
  Arms B and F come from outside the pool; their comparison partly measures the pool. Reported as a limitation.
- **gpt-oss speed:** a 25–35K-token prompt on 8 GB with CPU offload may exceed 30 min (B6 fails). Mitigation:
  shrink `candidates --context`. llama.cpp `--n-cpu-moe` stays out of scope without approval.
- **Rater availability:** with no non-owner rater, results are labeled single-rater and B1 is reported as
  provisional.
- **Anthropic's raw-HTTP client:** API changes could break it. It is small, pinned to `anthropic-version`, and
  covered by tests with an injected `http`.

## Handoff to the Sonnet implementation session

1. Open `C:\dev\clipping-biz` (not the OneDrive copy). Read `CLAUDE.md`, this plan, and [09](09-benchmarking-strategy.md).
2. Confirm with the owner which Phase 0 steps are done. Purchases, accounts and credits are **owner actions**.
3. Execute Task 1, then 2 → 7 in order. Use the `subagent-driven-development` skill (recommended: interfaces are
   shared across 6 tasks, and an independent per-task review catches drift) or `executing-plans`.
4. Stop and ask the owner at:
   - the end of the Task 1 spike;
   - any installation not listed in D5;
   - any budget-guard stop;
   - G1-T;
   - anything requiring accounts, purchases or contact.
5. At the end of each session, update the `CLAUDE.md` status block and `docs/research/00-research-log.md`.
