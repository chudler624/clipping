# 05 — System Architecture (design document)

> This is the project's design document. The brainstorming skill would normally put it in
> `docs/superpowers/specs/`; the owner's numbered doc structure takes precedence, so it lives here.
> Status: **accepted by the owner 2026-12-11 (Revision 2, with amendments in §5 and ADR-018–020).** Decisions are recorded in [14](14-architecture-decisions.md).
> Evidence: research files A–F in [research/](research/).

## 1. Intent

Answer three questions as cheaply as possible. Then grow automation only where measured results justify it.

1. Can the system find moments worth watching without the owner's creative judgment?
2. Can it turn them into professional clips with only a few minutes of human time each?
3. Do those clips earn **realized** money from paid clipping campaigns at an acceptable $/active hour?

Research changed the order of priority. **Question 3 is the binding one.** The money depends on paid views per
post, and paid views depend mostly on account state and distribution, not on production quality
([02](02-market-research.md); [06](06-content-intelligence.md) §evidence). So the architecture is built to
**measure** the business early. It does not try to perfect production first.

## 2. Goals, non-goals, anti-goals

**Goals**
- A reproducible pipeline: authorized source in, ranked, QA-checked, compliance-checked vertical clips out, with the
  owner spending ≤ 5 minutes per approved clip.
- One ledger linking source → authorization → candidate → clip → review → post → submission → metrics → payout →
  costs → human minutes, so $/active hour can be computed from facts.
- Selection that is *explainable*: rationale, rubric evidence and model versions stored per clip.
- A learning loop that ranks by our own outcomes, with deliberate exploration.

**Non-goals (for PoC and validation)**
- A dashboard, SaaS, multi-user features, a vector database, a multi-agent framework, custom ML training,
  automated campaign submission, automated account management.

**Anti-goals (failure even if the software works)**
- Spending weeks on production polish before learning whether views turn into money.
- Presenting LLM scores as "virality probabilities".
- Any publishing or submission without human approval; any evasion of platform limits or detection.
- Using footage without recorded authorization.
- Overfitting strategy to a handful of viral outliers.

## 3. Constraints that shape the design (verified)

| Constraint | Consequence |
|---|---|
| 8 GB VRAM, 32 GB RAM ([04](04-skills-and-models.md#hardware-verified)) | Pipeline stages run **sequentially**: transcribe (GPU), then unload, then LLM, then unload, then render. Never two large models at once |
| Python 3.15 is the only interpreter; key wheels (onnxruntime, whisperx) lack cp315 builds | Isolated **Python 3.12** venv managed by `uv` (D §2) |
| CTranslate2 disables INT8 on Blackwell (sm_120) | faster-whisper runs in **fp16**; first smoke test is on 60 s of audio (D §3) |
| FFmpeg 9.1's `whisper` filter has no word-level timestamps | Not usable for captions; faster-whisper is primary (D §3) |
| Ollama defaults to `num_ctx` 4096 on this GPU and truncates silently | Every local call sets `num_ctx` and checks `prompt_eval_count` (F §2.1) |
| TikTok unaudited API clients can only post privately | No TikTok API publishing in validation; manual upload or an audited scheduler (E §2) |
| Content Rewards needs posts from linked accounts, submitted by link within 30 min, with human approval | Submission stays human; the system prepares everything (A §3, E §6) |
| Originality policies on all three platforms | Every clip needs **meaningful edits** (hook framing, context, structure), not just crop and subtitles (A §5) |
| YouTube API policy: competitor stats ≤ 30-day storage; no cross-channel derived scores without approval | Outlier research is limited to transient, within-channel evaluation until Derived Metrics approval (B §2) |
| Modern Standby; Windows Update restarts allowed 00:00–09:00; project under OneDrive | Unattended operation needs power/update changes and relocation (E §9); not needed for the PoC |

## 4. Approaches considered

| Dimension | **0. Commercial tool + manual posting** | **1. Adapt an existing OSS clipper (Clipsmith fork) + thin ops layer** | **2. Compose components into our own pipeline** | **3. Custom content-intelligence engine** |
|---|---|---|---|---|
| What it is | OpusClip/Klap make the clips; owner posts and logs | Fork `Mocdew/ai-clipper` (MIT) at a pinned commit; add our ledger, campaign rules, review flow, bake-off harness | faster-whisper + PySceneDetect/YuNet + our selection pipeline + EDL + FFmpeg/ASS renderer, lifting MIT code | Research crawler, outlier detection, pattern library, Bayesian allocation, multi-judge tournament, campaign watcher, unattended orchestration |
| Dev effort to first usable clips | ≈ 0 h | **8–16 h** (estimate; nothing executed yet) | 30–50 h | 80–150 h |
| Operating cost / month | $15–59 subscription, more at volume | $5–30 API (Sonnet); $0 if local-only | Same as 1 | $10–60 API + possible data vendors |
| Output quality | Good production; vendor selection is a black box (scores unvalidated) | Unknown until run; design matches best practice (rubric → pairwise → critic, YuNet speaker tracking, ASS captions, NVENC) | Unknown; fully under our control | Highest ceiling, unproven |
| Selection capability | Fixed | Configurable (local or Claude via OpenAI-compatible API); our rubric and gates plug in | Fully ours | Fully ours + research signals |
| Creative expertise needed from owner | Medium (pick from vendor suggestions) | Low (approve/reject) | Low | Low |
| Local-model compatibility | None | Yes (`ai.base_url` → Ollama), untested | Yes | Yes |
| Automation potential | Low (no API on cheap tiers) | High | High | Highest |
| Maintenance burden | None | Medium: we own a fork of a 3-week-old single-author codebase | Medium–high: all code ours | High |
| Reliability | High | Unknown (34 open issues; 31 test files) | Depends on us | Depends on us |
| Licensing | Vendor ToS (not yet read) | MIT; models YuNet (MIT/Apache), faster-whisper (MIT); no AGPL deps found | MIT/BSD/Apache components (avoid `ultralytics` AGPL, InsightFace weights) | Same |
| Compliance support | None built in | Has campaign YAML; we add ledger and rule checks | We build | We build |
| Learning from results | Spreadsheet | Has analytics CSV import; we add ledger and stats | We build | Core feature |
| Time to business validation | **Days** | **~1 week** | 3–5 weeks part-time | 2–3 months |

**Rejected or deferred:**
- Approach 3 now: it optimizes selection before we know whether selection is the constraint. Its learning-loop
  parts arrive in Phase 4 if the data warrants them.
- Approach 2 as a starting point: it costs 2–3× the effort of approach 1 for the same first answer.
- Approach 0 alone: it cannot answer questions 1–2, it can't learn, and it costs more per clip at scale.

## 5. Recommendation (revised after the Stage D adversarial review)

**Start the market test immediately with approach 0. Prove approach 1 with a ≤ 4-hour spike, and switch the
market test's production to it only when it beats random picks. Evolve toward approach 2 by replacement. Build
approach 3 only after the business gate.**

- **Approach 0 runs the market test from day 2–3** (OpusClip Starter; a paid plan is required for commercial use).
  The decisive question (does money arrive?) doesn't wait for any code. Research A recommended exactly this.
- **Approach 1 starts as a ≤ 4-hour spike, not an approved fork.** Pass criteria:
  - Clipsmith's own test suite passes on Python 3.12 / Windows.
  - A 60-second transcription works on the RTX 5070.
  - A 5-minute authorized sample renders end-to-end in heuristic mode.
  - If the spike passes, fork and pin commit `9712f306`. Our additions stay thin and separate: gate and rubric
    text through Clipsmith's `judge_extras` / `critic_questions` hooks; an LLM caller with cost logging; a
    disclosure overlay if missing; the A/B rating page; a tracker importer.
  - If the spike fails, the market test simply continues on approach 0 (rule D-PoC-1 in
    [11](11-mvp-implementation-plan.md)).
- **Revision 2 (owner decisions):**
  - Generic, campaign-agnostic code lives in `clipcore/`: LLM clients with budget/truncation guards, a uniform
    selection runner over a shared candidate pool, the moment locator, blind rating and scoring.
  - Content Rewards specifics live in `ops/` and campaign YAML.
  - A **lightweight local-model benchmark is required in the PoC** (ADR-007, ADR-018).
  - Commercial and technical verdicts are separate (ADR-019).
  - Small measured automation is allowed during validation (ADR-020).
- **Data during validation lives in a tracker spreadsheet** with fixed columns, imported into SQLite by a script for
  weekly analysis. The full ledger (§7) is the **Phase 3** target. It is built only if automation is approved.
- **Approach 3** comes piece by piece only after Gate G2b shows the business is worth optimizing:
  - Learning loop with exploration: Phase 4.
  - Local-model benchmark and portable skill packs: Phase 3.

Why the Clipsmith fork rather than another engine (C §4, §6; source inspected, not executed):
- It is the only candidate with all of these: Windows/NVIDIA support, light dependencies (no torch, no
  MediaPipe, no AGPL), and a selection design that matches the LLM-as-judge evidence (B §6).
- It already has campaign configuration, a local review page, QA, analytics import and a labeled bench harness.
- Runner-up: `hajdu-patrik/clippy` (Ollama-first, Windows). Rejected: AlphaNovaClip (committed binaries, no
  tests), SamurAI generator (paid API default), oneclip (third-party account required), openshorts and
  clips-studio (AGPL `ultralytics`, monolith size).

## 6. System overview

```mermaid
flowchart LR
  subgraph Intake["Intake (human-confirmed)"]
    CB[Campaign brief<br/>public page + owner] --> CR[(Campaign rules<br/>YAML + ledger)]
    SRC[Authorized source video] --> AUTH[(Authorization<br/>evidence)]
  end
  subgraph Engine["Production engine (Clipsmith fork, Python 3.12)"]
    T[Transcribe<br/>faster-whisper turbo fp16 GPU] --> C[Candidates<br/>LLM sweep + audio signals]
    C --> G[Hard gates<br/>deterministic + LLM yes/no]
    G --> R[Rubric pass<br/>sampled]
    R --> P[Pairwise tournament<br/>both orders]
    P --> K[Cold-viewer critic]
    K --> PF[Portfolio<br/>diversity; explore slots Phase 4]
    PF --> F[Reframe<br/>scenes + YuNet tracks + smoothing]
    F --> CAP[ASS captions + hook text<br/>+ disclosure overlay]
    CAP --> REN[FFmpeg render<br/>x264 final / NVENC draft]
    REN --> QA[Deterministic QA<br/>+ advisory vision check]
  end
  subgraph Ops["Operations layer (ours)"]
    QA --> CC[Compliance check<br/>rules, disclosure, duplicates, expiry]
    CC --> RV{Human review<br/>approve / reject / revise}
    RV -->|approve| PUB[Publish<br/>manual in validation]
    PUB --> SUB[Submit link to campaign<br/>manual]
    SUB --> M[Metrics + payouts<br/>24h/72h/7d/settlement]
    M --> L[(Tracker → SQLite<br/>full ledger Phase 3)]
    L --> LR[Weekly learning report<br/>stats with guardrails]
    LR -.priors, exploration Phase 4.-> PF
  end
  CR --> G
  CR --> CC
  AUTH --> T
```

### Components and ownership

| # | Component | PoC (Phase 1) | Validation (Phase 2) | MVP automation (Phase 3, gated) |
|---|---|---|---|---|
| 1 | **Data** | Tracker spreadsheet (fixed columns) + import script | Same; weekly SQLite import for the report | Full SQLite ledger (§7), worker reads/writes; backups |
| 2 | Campaign intake | Owner reads the brief and fills a campaign YAML (template); Clipsmith's campaign config consumes it | Same | Watcher reads public discover pages at low frequency (robots.txt allows `/c/`; no scraping ban in clipper terms, verified Stage F) and alerts on new open-join campaigns; LLM brief extraction with owner confirmation |
| 3 | Source authorization | Tracker row: campaign ID, source link, brief snapshot + hash; **campaign-provided files preferred**; yt-dlp only for campaign-linked YouTube sources, no cookies | Same | Allowlist enforced in code + expiry checks |
| 4 | Transcription | faster-whisper large-v3-turbo fp16 | Same | Same; queue-driven |
| 5 | Selection | *(Rev. 2)* `clipcore.selection` over the Clipsmith candidate pool: arms random / OpusClip / gpt-oss basic / gpt-oss + skills / Sonnet + skills / proven moments | Pipeline (if E1 passes) or OpusClip picks; ~15% positive-control re-cuts | Local benchmark T1–T7; 2-model jury (Phase 3); exploration slots + learning priors (Phase 4) |
| 6 | Reframing, captions, render | Clipsmith modules; style presets | Same | Template library; optional Remotion backend |
| 7 | QA | Clipsmith QA + our checklist ([07](07-video-production.md#qa)) | Same | Auto-repair with retry limits |
| 8 | Compliance check | Checklist in the review step: disclosure, hashtags, duration, platform, cross-posting allowed by brief, campaign still open | Same | Automated checks + duplicate ledger |
| 9 | Review | Clipsmith local review page (127.0.0.1, random token); owner minutes logged per activity in the tracker | Same | Per-clip timing; natural-language revision requests mapped to config changes |
| 10 | Publishing | None (owner posts natively and pastes the URL) | Same | YouTube Data API direct; audited scheduler for TikTok/IG |
| 11 | Submission | Owner | Owner | Owner (no API known; stays human) |
| 12 | Metrics | — | Weekly platform analytics CSV exports (parsed by Clipsmith's `analytics.py`) + payout states from the Content Rewards dashboard | YouTube Analytics API, IG Insights, scheduler analytics |
| 13 | Learning report | — | Weekly descriptive report with positive-control comparison | Phase 4: Bayesian hierarchical model, Thompson sampling |
| 14 | Orchestration | CLI commands run by owner/Claude Code | Same | One Python worker + SQLite job table, launched at logon; notifications |

## 7. Data model (full ledger, Phase 3 target; validation uses the tracker subset in [11](11-mvp-implementation-plan.md))

```mermaid
erDiagram
  CAMPAIGN ||--o{ SOURCE : authorizes
  SOURCE ||--o{ CANDIDATE : yields
  CANDIDATE ||--o| CLIP : becomes
  CLIP ||--o{ REVIEW : receives
  CLIP ||--o{ POST : "published as"
  POST ||--o| SUBMISSION : "submitted as"
  CAMPAIGN ||--o{ SUBMISSION : receives
  POST ||--o{ METRIC_SNAPSHOT : "measured by"
  SUBMISSION ||--o{ PAYOUT : earns
```

| Table | Key fields |
|---|---|
| `campaign` | id, marketplace, url, brief_snapshot_path, brief_sha256, cpm, min_views, max_payout_per_clip, platforms, rules_yaml, status, fetched_at, expires_at |
| `source` | id, campaign_id, url, local_path, sha256, authorization_evidence, authorized_at |
| `candidate` | id, source_id, start_s, end_s, start/end word idx, gate_results, rubric_json (scores + evidence quotes), bt_score, critic_flags, exploration_slot, selection_prob, pattern_type, hook_type, model_versions, prompt_hash |
| `clip` | id, candidate_id, config_hash, output_path, output_sha256, perceptual_hash, qa_json, compliance_json, style |
| `review` | id, clip_id, decision (approve/reject/revise), reason, human_seconds, at |
| `post` | id, clip_id, platform, account_id, url, posted_at, disclosure_ok, producer (pipeline / commercial tool) |
| `submission` | id, post_id, campaign_id, submitted_at, status, rejection_reason |
| `metric_snapshot` | post_id, horizon (1h/24h/72h/7d/28d/settlement), views, likes, comments, shares, saves, avg_view_pct, payable_views, at |
| `payout` | submission_id, state (queued/arriving/received/rejected/clawed_back), amount, at |
| `cost` | id, category (api/subscription/other), amount, note, at |
| `time_log` | id, activity (dev/review/posting/submission/admin/sales), minutes, at |

Rules:
- `POST` has a uniqueness key (clip_id, platform, account_id), and `SUBMISSION` a key on (post_id, campaign_id).
  This makes recording idempotent and blocks accidental duplicates.
- A clip's `output_sha256` and a perceptual hash of its first frames go into a duplicate ledger checked before
  approval.
- Payout states mirror the marketplace: `queued → arriving → received` (plus `rejected`, `clawed_back`). Only
  `received` counts toward realized profit.

## 8. Model routing (initial hypothesis; benchmark decides)

Details and justification in [04](04-skills-and-models.md#routing). Summary:

| Task | Default in PoC | Compared against (Phase 3 benchmark, after GO; PoC has only an optional overnight gpt-oss arm) | Deterministic alternative |
|---|---|---|---|
| Transcription | faster-whisper large-v3-turbo (not an LLM) | large-v3; whisper.cpp | — |
| Candidate sweep | Claude Sonnet 5.5 | gpt-oss:20b (low reasoning), qwen3.5:9b | Audio peaks, Q→A pairs, numbers/entities |
| Hard gates | Regex/length rules first, then qwen3.5:9b (think off) | Sonnet | Most gates are deterministic |
| Rubric + pairwise judging | Sonnet 5.5 | gpt-oss:20b; Opus 5.5 as reference judge | — |
| Cold-viewer critic, hook text, titles | Sonnet 5.5 | qwen3.5:9b | Lint rules (length, banned words, #ad first) |
| Campaign brief extraction | Sonnet 5.5 + owner confirmation | Haiku 5.5 | Regex for standard fields |
| Frame QA | Deterministic checks | qwen3.5:9b advisory | Face detector on output frames, caption bounds |
| Architecture, weekly strategy review | Opus 5.5 in Claude Code (interactive) | — | — |

Cost at PoC volume: < $10 of API for the whole bake-off; ≈ $0.25–0.70 per episode for the full judge pipeline on
Sonnet/Opus (F §5, INFERRED multi-call factor). **Selection quality is not traded away to save cents.** Local
models replace Claude only where the benchmark shows parity.

## 9. Interfaces that must stay stable (so parts can be swapped)

1. **Selection output (JSON, schema-validated):** list of `{source_id, start_word_idx, end_word_idx, start_s, end_s,
   pattern_type, hook_type, rubric{...with evidence quotes}, bt_score, critic_flags[], exploration_slot,
   selection_prob, rationale, model_versions, prompt_hash}`.
2. **Edit plan / EDL (JSON, schema-validated):** source, segments with layout and crop keyframes, cuts,
   captions with word timings and emphasis, zooms, overlays (hook text, disclosure), audio settings, style
   template, export profile, QA thresholds (sketch in [07](07-video-production.md#edl)). The LLM never emits shell
   commands; the renderer owns every FFmpeg argument.
3. **QA report (JSON):** check name, measured value, threshold, pass/fail, artifact paths (contact sheet).
4. **Ledger schema** (§7), versioned with simple numbered SQL migrations.

Clipsmith's internal formats are adapted to these interfaces at the boundary rather than rewritten.

## 10. Operational model

- **PoC and validation:** the owner (or Claude Code on their behalf) runs CLI commands. Heavy work (transcription,
  selection, render) runs as a batch the evening before or overnight. The laptop is plugged in and awake by
  manual setting; no scheduler is needed yet.
- **Phase 3+:** one long-running Python worker started at logon by Task Scheduler with restart-on-failure. It
  holds `SetThreadExecutionState` while jobs run. Jobs are stage-level and idempotent, recorded in a SQLite job
  table with attempts and backoff. Notifications go through ntfy or Telegram on failure, stalled queues, expired
  tokens or quota errors. No Windows service for GPU work (E §9).

## 11. What is left to the builder

- Exact Clipsmith config values (model sizes, beam size, caption preset) after the smoke tests.
- Whether our ops layer lives inside the fork or as a sibling package (recommendation: sibling package `ops/`
  in the same repo, importing nothing from Clipsmith except at a thin adapter).
- Contact-sheet layout and review page cosmetics.
- Migration tooling (plain numbered `.sql` files are enough).

## 12. Builder-check answers (from the brainstorming builder check, 2026-12-11)

A fresh "builder" reviewer read this document and raised 8 questions. None needs the owner beyond decisions
D1–D11 ([13](13-risks-and-open-questions.md)). Answers:

| Question | Answer | Type |
|---|---|---|
| Where are the PoC tasks and gate definitions? | Tasks: [11](11-mvp-implementation-plan.md). Gates G1 / G2a / G2b: [10](10-financial-model.md#go--no-go-criteria) | Answered already |
| What does the fork really provide vs what we build? | **In the fork (source-inspected):** transcription, `generate_candidates`, rubric judging, `pairwise`, `critic_pass`, `judge_pick`, multi-segment (≤ 3) clips, reframing, captions, tighten, QA, `review` local web editor (127.0.0.1 + random token), campaign YAML, analytics CSV import (YouTube/TikTok/IG export formats), bench harness. **Ours (PoC):** gate/rubric text via `judge_extras`/`critic_questions`, LLM caller with cost logging, disclosure overlay (if missing), blind A/B page, tracker importer. The ≤ 4 h spike confirms this list at runtime | Answered (C §4.1 + Stage F inspection) |
| Owner-facing interface; how are human minutes measured? | **The owner reviews in the browser** using Clipsmith's local review page; Claude Code runs the commands but doesn't judge video. *(Revised after Stage D.)* During validation, minutes are **logged per activity per day in the tracker** using a stopwatch (review, posting, submission, campaign selection, metrics, admin, sales). Per-clip timing is Phase 3 | My call |
| How is footage acquired and authorized? | From **campaign-provided files** where offered; otherwise the campaign-linked YouTube source via yt-dlp (no browser cookies; a ToS gray area, so prefer files). The brief snapshot + hash is stored as evidence. Bake-off episodes come from 2–3 campaigns the owner joins in Phase 0 (depends on D7) | My call |
| Which ledger tables in the PoC? | *(Revised after Stage D.)* **None in the PoC.** Validation uses a tracker spreadsheet with fixed columns ([11](11-mvp-implementation-plan.md)) plus an import script into SQLite for weekly analysis; the full ledger (§7) is Phase 3. **Canonical $/active hour:** operations minutes only; development hours excluded but reported as an all-in figure ([10](10-financial-model.md)) | My call |
| One or two LLM paths? | PoC: one, Clipsmith's own provider configured for Anthropic's compatibility endpoint. Phase 3: our `llm` client injected as Clipsmith's `caller` (§13) | My call |
| How are bake-off arms scored? | A generated **static HTML A/B page** (no server; pairs of clips with shuffled labels; choices exported as JSON). OpusClip picks are downloaded by hand from its free tier and aligned to the transcript by fuzzy text match | My call |
| Are local-model arms in the PoC? | *(Revised.)* **Optional:** one overnight gpt-oss:20b run via `ai.base_url` added to the A/B page. The full local benchmark is Phase 3, after GO | My call |

## 13. Open questions that change the build (consolidated in [13](13-risks-and-open-questions.md))

- Does the Clipsmith fork actually run on this machine (CTranslate2 fp16 on sm_120)? Smoke test in PoC Task 2.
- ~~Does Anthropic's OpenAI-compatible endpoint work with Clipsmith's provider?~~ **Mostly resolved in Stage F.**
  - The endpoint exists (stable). It accepts only `json_schema` with `strict: true` as `response_format`, has no
    prompt caching, and Anthropic calls it "not … production-ready for most use cases" (re-verified at source).
  - Clipsmith's `call_llm` (`select.py:1052`) sends plain `/chat/completions` without `response_format` and parses
    JSON from text, so the endpoint should work unchanged.
  - **PoC:** use the compatibility endpoint by configuration only (zero code); cost is tracked per dedicated API key
    in the Console ([11](11-mvp-implementation-plan.md) Task 2).
  - **Phase 3 (if kept):** `judge_pick(..., caller=…)` (`select.py:1463`) accepts an injected caller. Inject **our own
    `llm` client** (native `anthropic` SDK with prompt caching + Ollama native API with a `num_ctx` guard) so that
    every LLM call logs model, tokens, cost and prompt hash to the ledger.
- May Content Rewards' public pages be read programmatically under its terms? Owner decision before Phase 3.
