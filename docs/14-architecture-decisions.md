# 14 — Architecture Decision Records

> Status values: Proposed · **Accepted** · Superseded. **ADR-001–020 accepted by the owner on 2026-12-11 (Revision 2),
> with the amendments marked.** Each ADR: decision, why, alternatives, tradeoffs, evidence, remaining uncertainty.

---

### ADR-001 — Validate distribution first; the market test starts immediately without custom code
- **Decision:** Start the market test (E3) within ~3 days of approval using a commercial tool (OpusClip Starter). Run a small PoC in parallel; it only decides which *producer* feeds E3. No automation beyond the PoC before Gate G2b. *(Revised after Stage D: originally E3 waited for the PoC.)*
- **Why:** Paid views per post is the binding constraint, and no code answers that ([02](02-market-research.md)). Sequencing E3 behind a build would delay the decisive evidence by weeks.
- **Alternatives:** Build the full platform first (brief §§13–19); PoC first, then E3 (the original draft).
- **Tradeoffs:** $15–30 for OpusClip; the first week's clips aren't ours.
- **Evidence:** Realized CPM ≈ $0.65/1k; median clipper ≈ $24/campaign; new-account median views below payout minimums (A §§1, 8, 11).
- **Uncertainty:** Content Rewards data is operator-published.

### ADR-002 — Clipsmith via a ≤ 4 h spike, then a pinned fork with a thin separate layer
- **Decision:** Spike `Mocdew/ai-clipper` in an isolated Python 3.12 venv. Pass criteria: its test suite passes; a 60 s transcription on the RTX 5070; a 5-minute end-to-end heuristic render. Only on pass, fork and pin `9712f306`. Our additions are thin and separate: gate and rubric text through `judge_extras`/`critic_questions`, an injected LLM caller with cost logging, a disclosure overlay, the A/B page, a tracker importer. Replace engine parts piece by piece if needed (strangler pattern). *(Revised after Stage D: originally "approve the fork".)*
- **Why:** It is the only inspected engine with Windows/NVIDIA support, light permissive dependencies, an evidence-aligned judge pipeline, speaker-aware reframing, ASS captions, QA, campaign config and analytics-export parsing. But it is 3 weeks old and never executed, so it must earn trust.
- **Alternatives:** `hajdu-patrik/clippy` (partly inspected; license metadata NOASSERTION); composing our own (30–50 h); stay on OpusClip.
- **Tradeoffs:** We own maintenance of a young codebase. The business test doesn't depend on it.
- **Evidence:** Source inspection (C §4.1). Stage F: no `shell=True`/`eval`/`exec`/telemetry found; Claude Code plugin files (`.claude-plugin/*.json`) are metadata only, with no hooks or MCP servers. Do not install it as a Claude Code plugin; use it as a CLI/package.
- **Uncertainty:** Runtime behavior on Blackwell/Windows; output quality.

### ADR-003 — FFmpeg + libass is the rendering foundation; Remotion deferred
- **Decision:** One primary engine: an FFmpeg filtergraph with ASS captions (Clipsmith's approach). Remotion is an optional second backend behind the same edit plan, considered only after a GO.
- **Why:** ~5–10× faster renders (ASSUMPTION), no Chrome, no license ambiguity. Quality is sufficient for word-level animated captions.
- **Alternatives:** Remotion (higher motion-graphics ceiling); MoviePy.
- **Evidence:** D §§6–7; local FFmpeg build verified with libass and NVENC.
- **Uncertainty:** Whether motion templates measurably raise retention (untested).

### ADR-004 — Isolated Python 3.12 environment managed by `uv`
- **Decision:** The pipeline runs in a Python 3.12 venv created by `uv`. The system Python 3.15 is not used for the pipeline.
- **Why:** `onnxruntime` has no cp315 Windows wheel and `whisperx` caps `<3.14`. Clipsmith's CI targets 3.12.
- **Evidence:** PyPI metadata (D §2).
- **Uncertainty:** CUDA runtime DLL packaging for CTranslate2 on Windows.

### ADR-005 — faster-whisper large-v3-turbo fp16 for transcription
- **Decision:** Primary engine: faster-whisper large-v3-turbo in fp16 with word timestamps. Fallbacks: large-v3, then whisper.cpp. Not used: FFmpeg's built-in whisper filter, WhisperX, Parakeet (for now).
- **Why:** Word timestamps are required for captions and cuts. CTranslate2 disables INT8 on Blackwell. The FFmpeg filter has no word-level output.
- **Evidence:** D §3; local `ffmpeg -h filter=whisper` inspected by D.
- **Uncertainty:** Blackwell + Windows runtime (PoC smoke test).

### ADR-006 — LLMs gate and explain; ranking is learned from outcomes
- **Decision:** LLMs handle comprehension: candidates, hard gates, rubric evidence, pairwise judgments, a cold-viewer critic, truthful hook text. Final ranking is refined by our own outcomes, using 20% exploration slots with logged selection probabilities **from Phase 4 (n ≥ 150)**. During validation, a positive-control arm is used instead. Scores are never presented as virality probabilities.
- **Why:** Content features weakly predict views; prompted LLMs are near chance at picking winners, yet strong at comprehension.
- **Alternatives:** Persona agents ("hook specialist", "creative director"); multi-agent debate; trusting vendor virality scores.
- **Evidence:** B §§4, 6 (SMP 2025, Upworthy, Spotify, persona and debate studies).
- **Uncertainty:** Whether our backtest shows any ranking signal.

### ADR-007 — Model routing decided by a required PoC benchmark *(amended, Revision 2)*
- **Decision:** The PoC **must** benchmark local selection. Arms:
  - C: gpt-oss:20b, basic prompt.
  - D: gpt-oss:20b + skill pack.
  - E: Sonnet 5.5 + the same pack.
  - Controls: random (A), OpusClip (B), proven moments (F).
  - qwen3.5:9b and gpt-oss are also tested as **evaluators** (agreement with human ratings).
  - Production selection = D if it passes B1 and E is not clearly better (B3); otherwise E.
  - Opus is the interactive strategist and reviewer.
  - Pipeline calls use prepaid API credits plus an app-level budget guard.
- **Why:** The owner's core technical question ("can my local models, with skills, compensate for my lack of
  creative experience?") must not wait for commercial validation. Claude's low cost means the decision rests on
  quality and independence, not price.
- **Alternatives:** Defer to Phase 3 (Revision 1); a full T1–T7 benchmark platform (rejected: over budget).
- **Evidence:** F §§3, 5, 8; [09](09-benchmarking-strategy.md).
- **Uncertainty:** Small-sample power; gpt-oss runtime on 8 GB.

### ADR-008 — Tracker spreadsheet during validation; SQLite ledger in Phase 3
- **Decision:** During validation, one tracker spreadsheet with fixed columns (posts, campaigns, minutes, payouts; [11](11-mvp-implementation-plan.md)), imported into SQLite by a script for weekly analysis. The full SQLite ledger ([05](05-system-architecture.md) §7, WAL, numbered migrations) is built only in Phase 3. *(Revised after Stage D: originally a full ledger from the PoC.)*
- **Why:** About 150–250 posts don't need a database the owner must write through a CLI. The spreadsheet works with commercial-tool clips from day 2–3 and can be updated from a phone.
- **Alternatives:** Full ledger from day 1 (more dev time before the decisive experiment).
- **Uncertainty:** Data-entry discipline; mitigated by fixed columns and validation in the import script.

### ADR-009 — Plain Python orchestration; no agent framework
- **Decision:** Plain Python with the `ollama` and `anthropic` SDKs, Pydantic and pytest. No LangGraph, LiteLLM or multi-agent frameworks. Claude Code is the development environment, not the production runtime. n8n is optional later, for notifications only.
- **Why:** The pipeline is linear and deterministic. LiteLLM had a 2026 supply-chain compromise.
- **Evidence:** F §7.

### ADR-010 — Human approval gate; manual publishing and submission during validation
- **Decision:** Nothing is posted or submitted without an `approve` review. During validation, posting happens natively in each app and submission happens manually. Publishing automation is considered only after G2b, and only through official APIs or audited schedulers.
- **Why:** The brief's requirement; TikTok API restrictions on unaudited apps; it keeps the owner close to platform reality while learning.
- **Evidence:** E §§2, 11.

### ADR-011 — Disclosure standard for paid clips
- **Decision:** Every paid clip has on-screen `#ad · paid promotion` in the first seconds and a caption starting with `#ad`. Platform paid-promotion toggles are used where available and compatible with the brief: TikTok restricts financial-services branded content, and Instagram's partnership label mechanics are unverified.
- **Why:** Content Rewards terms require disclosure at clip start; FTC endorsement guidance (INFERRED applicable).
- **Evidence:** E §4; Stage F (TikTok Branded Content Policy, effective 2026-10-30).

### ADR-012 — One account per platform; no duplicates within a platform or across campaigns; no evasion
- **Decision:** One hand-created account per platform with one consistent niche identity. An edit goes to TikTok/Shorts/Reels for the same campaign only if the brief allows; per-platform variants are preferred. Never reuse an edit across campaigns (Content Rewards terms 7.11). Stop on rate-limit or spam errors.
- **Why:** Platform spam and originality policies; Content Rewards anti-fraud rules.
- **Evidence:** A §5, E §8; Stage F (terms 7.11, FAQ).

### ADR-013 — Research data only through official APIs; competitor-derived metrics restricted
- **Decision:** No scraping. YouTube Data API data about channels we don't own is used transiently (≤ 30 days), within one channel, for internal evaluation only, until Derived Metrics approval is obtained.
- **Why:** YouTube API developer policies (2026 Derived Metrics policy); TikTok Research API is academic-only.
- **Evidence:** B §2.
- **Uncertainty:** Whether a solo developer can obtain approval.

### ADR-014 — Project lives outside OneDrive; media never in git
- **Decision:** Move the project to `C:\dev\clipping-biz` before implementation. Media, models and databases stay excluded by the existing `.gitignore`.
- **Why:** OneDrive sync of large media and `.git` causes locks and possible corruption (E §9; setup notes).

### ADR-015 — Portable skill pack, minimal form now *(amended, Revision 2)*
- **Decision:** One pack, `skills/clip-selection/`, built in the PoC:
  - `SKILL.md`, `basic.md`, `rubric.md` (7 gates + 12 dimensions), `knowledge.md` (attributed adaptations of
    clipping-agency-skill, reverse-niche-skill and Clipsmith's ai-clipping), `schema.json`, `CHANGELOG.md`.
  - The same pack runs on Ollama and Claude through `clipcore.selection`.
  - Further packs (campaign-brief, packaging, performance-review) come only when a task needs them.
- **Why:** Testing whether skills help (C vs D) requires the skills to exist in a model-portable form. No loader
  framework or third-party plugins are needed.
- **Evidence:** F §6.

### ADR-016 — Restrained templates; originality from editorial structure, not effects
- **Decision:** Five style templates chosen by deterministic rule (default `clean_podcast`); no B-roll, SFX or music in the PoC. "Meaningful edits" come from **editorial transformation features**: context card, setup→payoff multi-segment, series framing, per-platform variants. These are rotated and logged as experiment arms in E3. *(Revised after Stage D: effects alone don't meet platform originality bars.)*
- **Why:** The platforms say subtitles, credits and template edits aren't original. Editorial structure is the defensible lever.
- **Evidence:** A §5; [07](07-video-production.md#transformation).
- **Uncertainty:** Whether authorized clips are suppressed at all; measured via non-follower reach.

### ADR-017 — Cohort-based gates with a positive control
- **Decision:** Evaluate the market test by submission cohort only once it is old enough: day-14 early warning; G2a at day 28 on posts from days 1–14; G2b at day ~45 on settled cohorts. Posting continues through G2b. About 15% of edits are a **positive control** (re-cuts of the creator's proven moments). Per-post diagnostics (% non-followers, Shorts-feed share, viewed-vs-swiped, average % viewed) come from platform analytics exports. Above $15/h realized, automation items are approved by a **3-month payback rule** alone. *(Added after Stage D.)*
- **Why:** Day-21 data would sit inside the 7-day review window and before first payouts. Without a control, a bad result can't be attributed to selection vs distribution. The original gate bands contradicted the payback logic.
- **Evidence:** Stage D review C2/I7; A §§3, 10.
- **Uncertainty:** Positive-control availability depends on creators having top Shorts and on brief rules.

### ADR-018 — Uniform selection runner over a shared candidate pool; generic `clipcore` package *(Revision 2)*
- **Decision:**
  - All LLM arms select from the same Clipsmith `candidates` pool (k=30) through one small runner
    (`clipcore.selection`), with identical output schema, settings logging and validation.
  - All selected moments are rendered with one benchmark template (no headline, no disclosure). OpusClip's and
    proven moments are located on the source timeline and re-rendered the same way.
  - Generic code (LLM clients, selection, locate, rating) lives in `clipcore/` with no Content Rewards concepts.
    Campaign tracking lives in `ops/`.
- **Why:**
  - It isolates selection judgment from candidate generation and from editing quality.
  - It keeps the technical findings reusable for Presto, retainers, original content or the owner's other
    projects.
  - It avoids depending on Clipsmith's prompt internals and on Anthropic's "not production-ready" OpenAI-compatible
    endpoint.
- **Alternatives:**
  - Use Clipsmith's built-in judge per arm (rejected: can't make a "basic" arm, and its prompts are fixed).
  - Let each tool generate its own candidates (rejected: confounds selection with generation).
- **Tradeoffs:**
  - The heuristic pool caps what arms can pick.
  - Clipsmith's multi-stage judge (rubric → pairwise → critic) isn't benchmarked in the PoC; it may be compared
    later.
- **Uncertainty:** Pool quality; small-sample power.

### ADR-019 — Two objectives, separate verdicts *(Revision 2)*
- **Decision:**
  - Objective A (commercial: E3 → G2a/G2b) and Objective B (technical: E1/E2 → G1-T) are evaluated and reported
    separately.
  - The combined-outcome table in [09](09-benchmarking-strategy.md) decides whether to retain, repurpose or abandon
    the technology.
  - No new business model starts without owner approval.
- **Why:** A failed paid-clipping test must not erase evidence that the technology works (or vice versa).

### ADR-020 — Tier-S automation allowed during validation *(Revision 2)*
- **Decision:** Small automation may be built during validation, without waiting for G2b, when **all** of these
  hold:
  1. It addresses a **measured** recurring bottleneck (from `time_log.csv`).
  2. It takes ≤ 2 h to build.
  3. It adds no paid service, no account connection and no auto publish/submit.
  4. It adds no material infrastructure.
  5. It has a credible short-term time saving.
  Examples: batch processing, file organization, structured brief extraction, publication packages, tracker
  population, checkpoint reports, deterministic QA, unattended model evaluation.
  Larger items keep the G2b payback rule.
- **Why:** Otherwise validation would measure a manual operation rather than the intended semi-automated one.
- **Guard:** The manual baseline is measured first (days 1–7) and the saving is reported afterwards.

### ADR-021 — Model arms vote over presentation orders *(2026-12-12)*
- **Context:** On a 30-candidate pool gpt-oss:20b returned identical picks for identical input (Jaccard 1.0) but picks
  changed almost completely with candidate order (mean cross-order Jaccard 0.16; chrono vs reversed 0.0). Picks
  concentrated at the top of the list (mean position 0.08 chronological vs 0.5 expected by chance). Neutral ids alone
  (ADR-018) did not remove this.
- **Decision:** Arms C, D and E run once per presentation order (default chrono, reversed, shuffle-1, -2, -3) and
  combine by vote (votes, then summed rank, then earlier start; no-clash rule unchanged). Any failed order fails the
  arm. Votes, per-order picks and mean pairwise agreement are saved. Random arm A and external arms are unaffected.
- **Alternatives rejected:** a single fixed order (confounds skill with list position); smaller pools per call (loses
  the global comparison); asking the model to ignore position (not reliable).
- **Tradeoffs:** about 5× selection time and Sonnet tokens (≈ $1–4 for the pilot). Voting reduced but did not remove
  instability (two 3-order votes overlapped 0.25); a 5-order vote is unmeasured.
- **Uncertainty:** the vote may smooth over genuinely good but order-fragile choices; `order_agreement` is reported so
  the data can say so.

### ADR-022 — Independent candidate evaluation: implemented, experimental, not the pilot default *(2026-12-12)*
- **Context:** ADR-021 voting reduces but does not remove order dependence. A no-cost comparison (docs/16 §3b) tested
  single-order ranking, 5-order voting, independent per-candidate evaluation, and independent evaluation followed by a
  finalist review, on one engineering fixture.
- **Decision:** keep 5-order voting as the pilot default. Add `clipcore/independent.py` (+ `evaluate.md`,
  `evaluate_basic.md`, skill pack 0.2.0) as an experimental alternative: each candidate is judged alone with the same
  gates and 12 dimensions, ranked by deterministic code, quote-verified, with optional finalist review.
- **Evidence:** top-5 agreement under perturbation 0.15 (single order), 0.25 (two disjoint 5-order votes), 0.11–0.25
  (independent), 0.11 (independent + review); independent scores correlate 0.79 across seeds; 30/30 coverage, 0 failures.
  No method is clearly more stable; stability is not quality.
- **Alternatives rejected:** switching the pilot now (rewiring and a matched baseline for an unproven gain); asking the
  model to ignore position; smaller pools per call.
- **Tradeoffs:** independent evaluation costs ≈ 30 calls per episode per arm (≈ 10 min locally) and needs a matched
  baseline; voting costs 5 comparative runs (≈ 9 min).
- **Uncertainty:** one fixture, two seeds, k = 5; whether instability costs quality is unknown until humans rate clips.

