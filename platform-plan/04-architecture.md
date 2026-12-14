# 04 · Technical architecture

Covers:

- the recommended architecture and its alternatives
- the data model
- job orchestration
- the AI revision system
- security

## 1. Constraints that decide the architecture

- **The engine is Python** and runs in a separate venv (CUDA, OpenCV, faster-whisper).
  - Its scripts hold global state.
  - They block for seconds (render) up to hours (discovery).
- **One 8 GB GPU** is shared by Ollama, Whisper and face tracking. **One GPU job runs at a time.**
- **One user, one Windows laptop.**
  - Modern Standby only, so sleep is likely during long jobs.
  - Remote access later, never public exposure.
- **The owner knows C#, .NET, JS, HTML, CSS and SQL;** the project's code is Python.

## 2. Alternatives

| | A. React + Python (FastAPI) API + Python worker | B. React + ASP.NET Core API + Python worker | C. Python server-rendered (FastAPI + Jinja + htmx) + small JS player island |
|---|---|---|---|
| Engine reuse | Direct: same language for validators (`editorial.ground`, `review_policy`, `story_plan` snap), and the adapter is shared code | Validators must be called across the boundary or re-implemented in C# | Direct |
| Moving parts | 1 API process + 1 worker process + Vite build | 1 .NET process + 1 Python worker + Vite build; **two domain models** (C# + Python JSON contracts) | 1 API process + 1 worker; no SPA build |
| Review Studio richness | Excellent (React state for player, comments, compare) | Excellent | Adequate. A video editor-like UI in htmx gets awkward fast |
| Owner can read/maintain | Python + TypeScript | C# + TypeScript + Python | Python + HTML |
| Job orchestration | SQLite job table + worker (Python) | Hangfire/Quartz in .NET + Python subprocesses; orchestration split across languages | Same as A |
| Real-time updates | SSE from FastAPI | SignalR (very good) | SSE + htmx swaps |
| Testing | pytest (existing 459 tests) + Vitest + Playwright | xUnit + pytest + Vitest + Playwright | pytest + Playwright |
| Remote later | Same | Same | Same |

**Recommendation: A.**

- **Why A:**
  - It keeps one backend language, the one the engine and its deterministic validators are written in.
  - It reuses `clipcore` directly for validation.
  - It needs no cross-language domain model.
  - It reuses the project's pytest discipline.
- **Why not B:**
  - B is the right choice only if the owner wants to maintain the app layer personally in C# and accepts the duplicated model.
  - SignalR's advantage over SSE is irrelevant for one user.
- **Why not C:**
  - C is simplest, but the Review workspace is the product, and it needs rich client state: synced compare, keyboard model, range comments, transcript markup.
  - React is justified exactly there, and only there.

**Stack under A:**

- **API:** Python 3.12 + FastAPI + Pydantic v2 + SQLAlchemy 2 (or SQLModel) + Alembic.
- **Database:** SQLite in WAL mode.
- **Worker:** a separate Python process in the **project** venv. It spawns engine commands in the **Clipsmith** venv as subprocesses.
- **Frontend:** React + TypeScript + Vite + Tailwind + shadcn/ui (Radix primitives, copied into the repo).
- **Media:** served by the API with HTTP range support from local paths, via a path allow-list.
- **No** Redis, Celery, Docker, Kubernetes or cloud services. Nothing in the workload needs them.

**New dependencies need the owner's approval** (D5-style list):

- fastapi, uvicorn, pydantic, sqlalchemy, alembic
- react, vite, tailwind, radix
- playwright (already present globally)

## 3. Component view

```mermaid
flowchart LR
  subgraph Browser
    UI[React app<br/>Today · Campaigns · Review · Library · Publish · Money]
  end
  subgraph Local["Laptop (127.0.0.1 only)"]
    API[FastAPI app<br/>auth token, REST, SSE, media range]
    DB[(SQLite WAL<br/>app.db)]
    W[Worker process<br/>job leases, GPU slot, events]
    AD[Engine adapter CLI<br/>JSON in / JSON out]
    ENG[Clipsmith fork + clipcore<br/>Clipsmith venv]
    OL[Ollama :11434]
    FS[[Storage roots<br/>campaigns/ · runs/app/ · runs/v35 read-only]]
  end
  ANTH[(Anthropic API<br/>optional, capped)]
  UI <--> API
  API <--> DB
  W <--> DB
  W --> AD --> ENG
  ENG --> FS
  W --> OL
  W -. key + Budget .-> ANTH
  API --> FS
```

**Rules:**

- **The API never runs engine code.** The worker never serves HTTP.
- The **adapter is the only code that knows engine paths.** Its contract is versioned (`engine_contract: 1`).

## 4. Data model

```mermaid
erDiagram
  WORKSPACE ||--o{ CAMPAIGN : has
  WORKSPACE ||--o{ SOCIAL_ACCOUNT : owns
  MARKETPLACE ||--o{ CAMPAIGN : lists
  CAMPAIGN ||--o{ RULESET : "versioned rules"
  CAMPAIGN ||--o{ DECISION : "join / authorize / spend"
  CAMPAIGN ||--o{ SOURCE : uses
  CAMPAIGN ||--o{ JOB : runs
  SOURCE ||--o{ CLIP : "cut from"
  JOB ||--o{ JOB_EVENT : emits
  CLIP ||--o{ CLIP_VERSION : "immutable versions"
  CLIP_VERSION ||--o{ CHECK_RESULT : "mandatory/advisory"
  CLIP_VERSION ||--o{ COMMENT : "on version"
  REVISION_REQUEST ||--|{ COMMENT : bundles
  REVISION_REQUEST ||--o| CLIP_VERSION : produces
  CLIP_VERSION ||--o{ APPROVAL : "decided on sha256"
  CLIP_VERSION ||--o{ PLATFORM_EXPORT : "per platform"
  PLATFORM_EXPORT ||--o{ PUBLICATION : "export x account"
  SOCIAL_ACCOUNT ||--o{ PUBLICATION : on
  PUBLICATION ||--o{ METRIC_SNAPSHOT : measured
  PUBLICATION ||--o| SUBMISSION : "submitted to"
  SUBMISSION ||--o{ PAYOUT : "approved / received"
  ASSET ||--o{ PLATFORM_EXPORT : "watermark / music"
  AI_CALL }o--|| JOB : "cost, model, prompt version"
  AUDIT_EVENT }o--|| WORKSPACE : "append-only"
```

### Entities

Fields are abbreviated; every table has `id` (ULID), `workspace_id`, `created_at`.

| Entity | Key fields | Lifecycle / constraints |
|---|---|---|
| **Campaign** | marketplace_id, external_id, url, name, owner_name, status, last_verified_at | `UNIQUE(marketplace_id, external_id)`. Importing ≠ joined ≠ authorized |
| **RuleSet** | campaign_id, version, source_doc (raw text/screenshot paths + sha256), rules_json (each field: value, provenance ∈ {confirmed, owner_preference, ai_reading, unknown}, quote), confirmed_by, confirmed_at | Immutable once confirmed; a correction is version n+1. Jobs, checks and approvals reference a RuleSet version |
| **Decision** | campaign_id, kind ∈ {joined, production_authorized, spend_authorized, withdrawn}, params (cost ceiling), decided_by, at | Human-only. The AI cannot write this table (enforced in the service layer) |
| **Source** | campaign_id, path, sha256, duration, probe_json, authorization_evidence, authorized | No job starts on an unauthorized source |
| **Job** | kind, campaign_id, input_json, input_hash, state, priority, attempts, lease_owner, lease_expires_at, gpu, cost_ceiling, result_json, error | See §5. `UNIQUE(kind, input_hash)` for idempotent kinds |
| **JobEvent** | job_id, seq, stage, kind ∈ {stage_start, stage_end, progress, log, needs_input, error}, data | Append-only; drives the UI |
| **Clip** | source_id, job_id, current_version_id, state (derived) | A clip is the identity; versions carry content |
| **ClipVersion** | clip_id, n, parent_version_id, edit_spec_json, spec_hash, preset_json, engine_contract, engine_commit (fork + project), dir, file_sha256, duration, ruleset_version | **Immutable**: `UNIQUE(clip_id, n)`, `UNIQUE(clip_id, spec_hash)` (same spec is never rendered twice). Files are never overwritten |
| **CheckResult** | version_id, check, level ∈ {mandatory, advisory}, status ∈ {pass, fail, flag}, data, ruleset_version | A mandatory fail blocks approval and export |
| **Comment** | version_id, author, t_start, t_end?, text, revision_request_id?, interpretation_json | Kept forever, linked to the version watched |
| **RevisionRequest** | clip_id, base_version_id, ops_json (validated), refusals_json, ai_call_id, state ∈ {draft, interpreted, confirmed, rendering, done, failed}, result_version_id | One render per request |
| **Approval** | version_id, file_sha256, decided_by, at, scope (platforms), revoked_at | Valid only if `file_sha256` matches the version file and no mandatory fail exists. **Never inherited by a new version** |
| **PlatformExport** | version_id, platform, watermark_asset_id, file path + sha256, caption, hashtags, disclosure, thumbnail, checks | `UNIQUE(version_id, platform, export_settings_hash)` |
| **SocialAccount** | platform, handle, kind (manual/api), token_ref (Credential Manager key, never the token) | |
| **Publication** | export_id, account_id, authorized_by, authorized_at, scheduled_for, state, post_url, posted_at, idempotency_key | `UNIQUE(export_id, account_id)` blocks duplicate posts. Requires a valid approval + export + eligible platform or an explicit "distribution only" flag |
| **MetricSnapshot** | publication_id, at, source (manual/api), views, likes, comments, shares, geo_json | Append-only |
| **Submission** | publication_id, campaign_id, ruleset_version, submitted_at, deadline_at (= posted_at + 30 min for Content Rewards), state, marketplace_ref | |
| **Payout** | submission_id, kind ∈ {estimated, approved, received}, amount, currency, at, evidence | Only `received` counts as realized |
| **CostRecord / AiCall** | job_id?, provider, model, prompt_version, tokens, usd, at | Mirrors `runs/llm_ledger.csv` |
| **ActiveTime** | user, workspace_area, clip_id?, started_at, ended_at | Feeds revenue per active hour |
| **Asset** | kind ∈ {watermark, music, sfx, font}, path, sha256, rights_record | Music requires a rights record + campaign permission |
| **AuditEvent** | actor (user/ai/system), action, entity, before/after hash, at | Append-only; every human decision and every side effect |

Brand and Project are deliberately absent:

- A **Campaign** already belongs to a marketplace owner.
- A **Workspace** is the multi-brand boundary.
- A `brand` text field on Campaign is enough until a second business line exists.

## 5. Job orchestration

**Design:**

- **Durable queue in SQLite.**
- **One worker process with two slots:**
  - `gpu`: concurrency 1, for transcription, discovery and render.
  - `cpu`: concurrency 2, for exports, checks, imports and AI calls to remote providers.
- **The worker claims a job atomically:** `UPDATE … SET lease_owner=?, lease_expires_at=now+60s WHERE id=? AND state='queued'`, then heartbeats every 15 s.

### Job kinds and dependencies

| Kind | Slot | Idempotency key | Typical duration |
|---|---|---|---|
| `import_brief` | cpu | hash(raw input) | seconds (AI) |
| `register_source` | cpu | sha256 | 1–2 min (hash 4K file) |
| `prepare_episode` (transcribe, speakers, signals) | gpu | source sha256 + engine commit + preset hash | ≈ 4–5 min |
| `discover` (select + plan + review) | gpu | prepare output + params hash | 1.5–4 h |
| `render_version` | gpu | spec_hash + preset hash + engine commit | ≈ 30–50 s |
| `verify_version` | gpu (Whisper) | version id | ~1 min (to measure) |
| `interpret_revision` | cpu or gpu (if local model) | comments hash + base version | 10–120 s |
| `platform_export` | cpu | version + platform + settings hash | ~10 s |
| `publish` (later, API) | cpu | publication idempotency_key | seconds |
| `sync_metrics` (later) | cpu | account + window | seconds |

Dependencies are rows in `job_dependency(job_id, depends_on)`. A revision runs `interpret → (owner confirm if needed) → render →
verify → export (if previously exported)`.

**States:**

```
queued → running → succeeded
                 → failed (retryable | permanent)
                 → needs_input
                 → cancelled
running → interrupted (lease expired) → queued (if idempotent) | needs_input
```

`paused` is offered only between stages. The engine cannot pause mid-render safely.

**Recovery and safety:**

- **Crash or restart:** on start, the worker finds `running` jobs with expired leases.
  - Idempotent kinds are re-queued with attempt + 1.
  - Others go to `needs_input` with the last event.
  - Outputs go to `runs/app/jobs/<job_id>.partial/` and are renamed to the final directory only after success. A half-written version cannot exist.
- **Sleep:** while a GPU job runs, the worker calls `SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)`. Display sleep is still allowed.
  - The UI shows "keeps the laptop awake while rendering" before launch.
  - On resume, expired leases are handled as above.
- **Cancellation:** a cooperative flag is checked between stages. Hard cancel kills the subprocess tree via a Windows Job Object, then the partial directory is removed.
- **GPU contention:**
  - Before a GPU job, call `llm.unload()` and check `nvidia-smi` free memory.
  - If an external process holds over 2 GB, the job waits with the reason "GPU busy: <process>".
- **Retries:** exponential backoff, at most 2 for transient errors (Ollama timeout, file lock). Never for validation failures or mandatory check failures.
- **Duplicate prevention:** `UNIQUE(kind, input_hash)` on active jobs; `UNIQUE(clip_id, spec_hash)` on versions; `UNIQUE(export_id, account_id)` on publications.
- **Cost authorization:**
  - Jobs that can call a paid provider carry `cost_ceiling` from an owner Decision.
  - `Budget` enforces it per call (pre-call worst-case estimate, as today).
  - Exceeding it sets `needs_input`; it never silently degrades.
- **Progress:**
  - The adapter emits JSON lines (`{"stage":"render","event":"start"}`) at stage boundaries, and forwards `ep/progress.json` percent only where Clipsmith writes real values.
  - The UI shows stage n of m with elapsed time. It shows **no invented percentages**.
- **Remote later:**
  - The API and DB stay on the laptop.
  - A remote browser reaches it through a private overlay network (e.g. Tailscale), with app auth on top.
  - Alternatively, a future cloud dashboard *pulls* summaries from a worker-initiated outbound connection.
  - Never an open inbound port.

## 6. AI revision architecture

```mermaid
sequenceDiagram
  participant O as Owner
  participant API
  participant AI as Interpreter (LLM, no tools)
  participant V as Validator (deterministic)
  participant W as Worker + engine adapter
  O->>API: comments on v2 (t, range, text) → Send revisions
  API->>AI: comments + v2 spec + transcript window ±30 s + rules r2
  AI-->>API: EditOps JSON + summary + refusals
  API->>V: validate ops against spec, transcript, rules, op catalog
  V-->>API: normalized ops (snapped times) | refusals with reasons
  API-->>O: preview: "Start moves to 23.47 s (sentence start). Clip becomes 15.8 s. Music refused: rights unknown."
  O->>API: confirm (or auto-confirm if all ops are 'safe' and owner enabled it)
  API->>W: render_version(spec v3 = v2 spec + ops)
  W-->>API: v3 files, checks, request-verification, regression diff
  API-->>O: v3 in queue with change report
```

### EditSpec

EditSpec is the full, immutable description of a version. Today's `moments_final.json` + preset overlay is extended into one
document:

```json
{
  "engine_contract": 1,
  "source": {"sha256": "…", "segments": [{"start": 2958.54, "end": 2974.33}]},
  "headline": {"text": "Regret what you did, not what you missed", "emphasis": ["regret"], "layout": {"position_y": 0.150}},
  "captions": {"overrides": [{"word_index": 41, "text": "Schneider"}], "position_y": 0.675},
  "framing": {"top_reserve": 0.235, "min_shot_seconds": 3.0, "zoom": null},
  "audio": {"loudness_lufs": -14, "music": null, "sfx": []},
  "platform": {"watermarks": "per_export"},
  "preset_base": "campaign-serhant-v4.yaml@sha256:…"
}
```

### Operation catalog

Status is from [01 §6](01-engine-assessment.md).

| Op | Params | Status | Request verification after render |
|---|---|---|---|
| `set_start` / `set_end` | source time or transcript anchor | Supported | `export_verify` opening/ending text matches the anchor sentence |
| `extend` | ± sentences | Supported | Same |
| `cut_range` | source range inside the clip | Likely via `segments`; **spike** | Duration delta, transcript diff |
| `set_headline` | text | Supported | `editorial.ground` + drawn-text visual check |
| `move_headline` | position_y / band | Supported | `headline_place` face clearance |
| `set_headroom` / `set_crop` / `set_zoom` | top_reserve, zoom | Supported via per-version preset overlay | `frame_check` head-top / headline gap |
| `set_shot_pacing` | min_shot_seconds | Supported via overlay | Count of camera switches |
| `fix_caption_word` | word index, text | **Gap** (transcript override needed) | Rendered caption text matches |
| `set_caption_position` | position_y | Supported via overlay | `visual_check` collisions |
| `set_loudness` | LUFS | Supported | Measured loudness |
| `add_music` / `add_sfx` | asset id, level, start | Supported, **gated** by rights + RuleSet permission | Rights record present; level measured |
| `regenerate_exports` | platforms | Supported (no re-render) | Watermark presence |
| `keep_everything_else` | — | Implicit: every op is a delta; unchanged fields are compared | Regression diff |

### Rules

- **Validation:**
  - Times snap to sentence boundaries (`story_plan.build_cut`).
  - Durations are checked against RuleSet limits and labelled owner preferences.
  - A preference is only a warning; a rule is a hard stop.
  - Headlines are grounded.
  - Unknown permissions refuse the op with the reason.
  - Anything not in the catalog becomes a **refusal with a clarifying question**. There is no fallback to a free-form agent.
- **Regression:**
  - After rendering vN+1, the change report diffs spec fields.
  - It also diffs measured properties (duration, headline text, head-top clearance, loudness, watermark).
  - Anything that changed but was not requested is flagged.
- **Version control:**
  - vN+1 records parent vN, its comments, the AI call, the validated ops, the engine commits, checks and file hash.
  - Restore sets `current_version_id`; nothing is deleted.
  - Approvals stay attached to the version they were given for.
- **Recurring feedback:**
  - Every comment is tagged with an op and a target component (planner / layout / captions / headline / audio).
  - When one tag reaches **≥ 3 clips in a batch or ≥ 5 across 2 campaigns**, the app opens a *production proposal* with evidence links.
  - Accepting it creates a task for a preset or engine change. It is tested like any change and versioned as a new preset.
  - The existing `feedback.py` scoping (evidence ≥ 2, scope general / campaign / source) is the model.
  - Nothing is applied automatically.

## 7. Security and authorization

| Area | Design |
|---|---|
| **Exposure** | Bind `127.0.0.1` only. Check the `Host` header (defeats DNS rebinding). No CORS. Firewall rule not needed because there is no LAN bind |
| **App auth** | A random token generated at install and stored in Windows Credential Manager. The browser gets an HttpOnly SameSite=Strict cookie via a one-time launch URL; CSRF token on mutations. Remote access later: Tailscale + the same auth + per-device sessions |
| **Roles** | `owner` now; `editor` later (can comment and request revisions, cannot approve, publish, authorize spend). Checked in the service layer, not only in the UI |
| **Authorization records** | Join, authorize production, spend, approve, publish and submit are Decision/Approval/Publication rows written only by authenticated human actions; every one emits an AuditEvent. The AI's service account has no write path to those tables |
| **Secrets** | API keys and OAuth refresh tokens in Credential Manager (already used by `clipcore/llm.py`), referenced by key name in the DB. Never in YAML, `.env` or logs. Rotation = replace the credential; tokens are re-fetched |
| **Prompt injection** | Briefs, transcripts and web pages are data. Extraction prompts wrap them in delimiters and state the role. Model calls have no tools. Outputs are schema-validated and every extracted field carries a source quote the owner confirms. An instruction-like string in a brief can at worst produce a wrong draft field, which is visible and unconfirmed |
| **AI edits** | Ops are a closed enum with typed params. The validator rejects anything else. No shell, no file paths and no code ever come from model output |
| **Subprocesses** | Argument lists only (`shell=False`). Executables are resolved from configured absolute paths. Inputs are file paths inside storage roots (resolved and checked: no `..`, no symlinks out) |
| **Media** | `ffprobe` validation before processing (container, codecs, duration, stream count). Size limits. Decode inside the worker only. Filenames are generated, never taken from user input |
| **URLs** | Import may fetch a campaign URL as **text only**, via an allow-list (contentrewards.com, whop.com). No auto-download of media from URLs in MVP; sources are files the owner provides |
| **Data retention** | Source footage and renders stay local under git-ignored roots. Audit, decisions and metrics are kept forever. Cleanup policy in [06](06-roadmap-and-delivery.md) |
| **Third parties** | Each new integration needs a written data-flow note and owner approval before enabling |
