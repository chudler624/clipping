# 04 — Hardware, Models, Routing & Skills

> Synthesis of [research/F-models-and-skills.md](research/F-models-and-skills.md), local environment
> verification ([research/00-research-log.md](research/00-research-log.md)) and D §2 (Python wheels).
> **No model inference was run.** All speeds are estimates until the PoC benchmark.

## Hardware (verified)

| Item | Verified value | Consequence |
|---|---|---|
| GPU | RTX 5070 Laptop, **8151 MiB VRAM**, Blackwell sm_120, driver 610.91, 86 W cap | Only qwen3.5:9b fits fully. Transcription and LLMs must not share the GPU concurrently |
| RAM | 32 GB DDR5-6400 | qwen3-coder:30b leaves ~8–10 GB free; run stages sequentially |
| CPU | Core Ultra 9 275HX, 24 cores | libx264 `slow` final encodes are practical (~20–40 s per 45 s clip, ASSUMPTION); scene/face analysis on CPU |
| Disk | ~831 GB free | Hours of source video fit easily; keep media outside OneDrive |
| Power | Modern Standby only; sleeps after 3 h idle on AC; Windows Update restarts allowed 00:00–09:00 | Unattended runs need settings changes (Phase 3) |
| Python | **3.15.2 only** | `onnxruntime` (needed by faster-whisper VAD) has no cp315 wheel; whisperx caps `<3.14` → **project venv on Python 3.12 via `uv`** |
| FFmpeg | 9.1 full: NVENC/NVDEC, libass, libvmaf, loudnorm, whisper filter (no word timestamps) | FFmpeg is the renderer; its whisper filter is not used for captions |

**Feasibility verdict:** the laptop is adequate for the PoC and for validation volume (≈ 1–3 episodes/day). The
estimated compute per 1-hour episode with ~10 clips is **15–25 min**, excluding LLM selection; local LLM selection
adds 2–10 min (ASSUMPTION). Things that could break this verdict, each with a PoC smoke test:
- CTranslate2 fp16 on sm_120 under native Windows (needs CUDA 12 / cuDNN 9 runtime DLLs).
- Ollama's handling of MoE offload on 8 GB.
- Thermals during long encodes.

## Local models (verified via `ollama show`)

| Model | Fit on this GPU | Capabilities | Best hypothesized role | Est. time for 25K in / 3K out |
|---|---|---|---|---|
| qwen3.5:9b (Q4_K_M, 6.6 GB) | Mostly/fully GPU | **Vision**, tools, thinking on/off | Gates (yes/no), rubric scoring, advisory frame QA, bulk caption variants | 1.2–2.2 min (2–4 with thinking) |
| gpt-oss:20b (MXFP4, 13 GB) | ~55–60% GPU | Tools, thinking low/med/high | Local candidate sweep and judge (fallback / jury member) | 2–5 min (3–7 with reasoning) |
| qwen3-coder:30b (Q4_K_M, 18 GB) | ~35–40% GPU | Tools; **no thinking, no vision** | Coding assistance only; coder-tuned, not an obvious creative judge | 3.5–10 min |
| qwen2.5-coder:7b (32K ctx) | GPU | Tools | Probably none: context too small for a transcript; superseded | — |

**Brief's hypotheses vs evidence:**
- *"GPT-OSS 20B for creative reasoning"*: plausible as a local judge, but there are reports of unreliable
  schema output under Ollama. Always validate.
- *"Qwen3-Coder 30B for structured editing instructions"*: unnecessary. The edit plan is mostly generated
  **deterministically** from the selected clip and a template (F §9).
- *"Qwen3.5 9B for lightweight research and frame analysis"*: confirmed as the only vision model.
- *"Qwen2.5-Coder 7B for cheap tasks"*: its 32K context and age make it the weakest choice.

**Newer local candidates worth a later benchmark (not pulled):** qwen3.6:35b (35B-A3B MoE, vision, 23 GB),
gemma4:12b (vision, ~8 GB) and gemma4:26b (MoE). Pulling models costs disk and time, so it's an owner decision.

### Required Ollama configuration (F §2; set at implementation time)

| Setting | Value | Why |
|---|---|---|
| `num_ctx` **per request** | prompt tokens + max output + margin | Default is **4096** on this GPU; longer prompts are truncated with only a server-log warning |
| Truncation guard | Reject responses where `prompt_eval_count` < 95% of expected | Catches silent truncation |
| `OLLAMA_FLASH_ATTENTION` | `1` | Enables KV quantization |
| `OLLAMA_KV_CACHE_TYPE` | `q8_0` only after a timestamp-accuracy check against f16 | Halves KV memory |
| `OLLAMA_MAX_LOADED_MODELS` / `OLLAMA_NUM_PARALLEL` | `1` / `1` | 8 GB cannot hold two models; parallel requests multiply KV |
| `keep_alive` | `0` before GPU transcription/rendering and during benchmarks | Frees VRAM |
| `think` | qwen3.5 `false` for extraction/scoring; gpt-oss `low` first | Thinking inflates latency |
| `format` | JSON schema, plus Pydantic validation and ≤ 2 retries | Grammar guarantees shape, not correct indices |

## Claude models: price and terms

Prices from the official pricing page (F §5.1, fetched 2026-12-11), USD per million tokens:

| Model | Input | Output | Batch (−50%) | Cache read |
|---|---|---|---|---|
| Opus 5.5 | $4 | $20 | $2 / $10 | $0.20 |
| Sonnet 5.5 | $2 | $10 | $1 / $5 | $0.10 |
| Haiku 5.5 (≤ 100K prompt) | $0.10 | $0.50 | $0.05 / $0.25 | $0.01 |

Notes:
- **Tokenizer:** the newer tokenizer produces ~30% more tokens for the same text, so budget +30% on input.
- **One selection pass** over a 1-hour transcript (25K in incl. rubric, 3K out): Opus **$0.16**, Sonnet **$0.08**,
  Haiku **$0.004** at list price. The full judge pipeline (10–25 requests) is ≈ 3–5× a single pass (INFERRED).
- At validation volume (1–3 episodes/day) the whole Claude bill is **≈ $5–25/month**.

**Conclusion:** at this scale **premium models are not a cost problem**. The case for local models is
independence, privacy, offline operation and bulk work, not savings. Routing is decided by measured quality.

**Subscription vs API key** (F §5.4; doc review, not legal advice):
- Anthropic's Claude Code legal page says plan limits assume "ordinary, individual usage". It tells anyone
  building products or services, including with the Agent SDK, to use API keys.
- A scheduled business pipeline is at best a gray area on a subscription.
- **Recommendation:** use the subscription (Claude Code) for interactive development and the **API key with a
  spend cap** for pipeline calls.

## Routing (initial hypotheses; the benchmark decides) {#routing}

| Task | First choice | Escalation / fallback | Deterministic alternative | What would change the decision |
|---|---|---|---|---|
| Timestamp snapping, index validation, durations, overlap, dedupe, FFmpeg arguments | **Code** | — | Always | Nothing: LLM output is always validated by code |
| Candidate sweep (T1) | Sonnet 5.5 | Opus on high-value episodes; gpt-oss:20b offline | Audio peaks, Q→A pairs, numbers/entities pre-filter | Local reaches ≥ 90% of Sonnet's gold overlap with blind-rating parity → move local |
| Gates (yes/no) | Deterministic first, then qwen3.5:9b (think off) | Haiku 5.5 | Length, pronoun-at-start regex, sponsor markers | Local false-pass rate on seeded bad clips > 5% → Haiku |
| Rubric scoring (T2) | qwen3.5:9b or gpt-oss:20b (low), sampled ×3 | Haiku → Sonnet | Feature rules | Local tau vs gold clearly below Haiku → Haiku (cost trivial) |
| Pairwise finalists (T3) | Sonnet 5.5 (both orders) | Opus | — | Local position-bias > 10% or tau < 0.4 vs owner → keep Claude |
| Cold-viewer critic, hook text, titles (T6) | Sonnet 5.5 | Opus for flagship clips | Lint: length, banned words, `#ad` first | Local blind win-rate ≥ 45% vs Sonnet → local for bulk |
| Edit plan (T4) | **Template generator** | Small LLM only for creative parameters | Template + rules | Template covers ≥ 95% → drop the LLM |
| Campaign brief extraction (T5) | Sonnet 5.5 + **owner confirms** | Opus for contradictory briefs | Regex for standard fields | Local field-F1 within 2 points and zero hallucinated rules → local |
| Frame QA (T7) | Deterministic geometry/contrast/face checks | qwen3.5:9b advisory → Claude vision on flagged frames | Face detector on output; caption bounds | Local recall on seeded defects < 90% → Claude on flagged frames |
| Architecture, weekly strategy review, difficult exceptions | Opus 5.5 in Claude Code (interactive) | — | — | — |
| Final approval | **Owner** | — | — | Never automated during validation |

**Escalation is based on measured quality, not model "confidence".** *(Revision 2.)*
- **The PoC includes a required lightweight benchmark** ([09](09-benchmarking-strategy.md) E1):
  - gpt-oss:20b with a basic prompt vs gpt-oss:20b with the skill pack vs Sonnet with the same pack;
  - random, OpusClip and proven-moment controls;
  - qwen3.5:9b and gpt-oss as blind evaluators against human ratings.
- Local calls go through Ollama's **native** `/api/chat` with explicit `num_ctx` and a truncation guard (not the
  OpenAI-compatible endpoint, which can't pass `num_ctx`).
- The rest of T1–T7 (edit plan, brief extraction, captions, frame QA) stays in Phase 3.

## Orchestration and frameworks

| Option | Verdict | Reason |
|---|---|---|
| Plain Python 3.12 + `ollama` + `anthropic` SDKs + Pydantic + SQLite + pytest | **Use** | Full control of `num_ctx`, schemas, retries, batching, caching; deterministic |
| Claude Code as production runtime | Development only | Production needs deterministic, unattended, auditable runs; subscription terms (above) |
| Claude Code against Ollama (`ANTHROPIC_BASE_URL`) | Optional offline experiment | Needs ≥ 64K context; slow and weaker on 8 GB; no caching or batches |
| PydanticAI + pydantic-evals | Optional later | Nice typed agents; not needed for a linear pipeline |
| n8n | Optional, Phase 3+, for notifications/webhooks only | Sustainable Use License permits own internal business use; keep logic in Python |
| promptfoo | Optional | Own SQLite eval runner first |
| LiteLLM | **Reject** | Not needed for two providers; PyPI supply-chain compromise in March 2026 (CVE-2026-33634) |
| LangGraph / LangChain / Langfuse / MLflow / vector DB | **Reject** | Overkill at this scale |
| DSPy | Revisit after a gold set exists | Prompt optimization needs a metric first |

## Skills: portability and custom skill packs {#custom-skill-packs}

**Portability findings (F §6):**
- `SKILL.md` follows the open Agent Skills spec (agentskills.io) and is read by many harnesses.
- **What ports:** instructions, rubrics, examples, schemas, reference docs, deterministic scripts.
- **What doesn't:** Claude Code tools, subagents, hooks, MCP and auto-triggering. These are replaced by the
  orchestrator: pre-assembled context, explicit loops, validators and direct API calls.

**Classification of evaluated third-party skills** (details in [03](03-repository-evaluation.md),
[06](06-content-intelligence.md)):

| Skill | Prompt-only | Structured workflow | Script-dependent | MCP-dependent | Claude-specific | Paid-service dependent |
|---|---|---|---|---|---|---|
| scrollmark/social-skills (understanding skills) | ✔ | | | editor skills | | media generators |
| clipping-agency-skill | | ✔ | ✔ | WoopSocial | | WoopSocial (freemium) |
| video-to-shorts-skill | | ✔ | ✔ | | | WoopSocial |
| video-editing-skill | | ✔ | ✔ | | | WoopSocial; Groq/OpenAI optional |
| claude-remotion-skill | ✔ | | small asset scripts | | ✔ (packaging) | |
| media-production-skills | | ✔ | ✔ | | plugin wrapper | ✔ (OpenAI, Gemini, FLUX, ElevenLabs) |
| reverse-niche-skill | | ✔ | ✔ (yt-dlp scraping) | | | |
| Clipsmith `ai-clipping` | | ✔ | ✔ (the engine) | | Claude Code plugin; also Antigravity/Gemini | Optional cloud LLM |

**Proposed custom skill packs** (portable: one pack per task, runnable by Claude or Ollama through the same
loader):

```
skills/<pack>/
  SKILL.md                 # Agent Skills frontmatter + procedure + hard rules + output contract
  schema/output.schema.json
  rubric.md                # anchored criteria, disqualifiers
  knowledge/               # short, cited reference notes (platform norms, campaign rules)
  examples/                # 2–4 good and bad few-shot cases
  evals/gold.jsonl         # inputs + labels + provenance
  config/models.yaml       # per-model num_ctx, temperature, think, retries
  CHANGELOG.md             # semantic version recorded with every run
```

| Pack | Purpose | Phase |
|---|---|---|
| `clip-selection` | Gates, rubric, pairwise prompt, cold-viewer critic (content from [06](06-content-intelligence.md); gates adapted from `clipping-agency-skill` with attribution) | PoC (feeds Clipsmith's judge prompts) |
| `campaign-brief` | Extract campaign rules into a schema; flag ambiguities for the owner | PoC (manual trigger) |
| `clip-packaging` | Truthful on-screen hook text, title, caption, hashtags, disclosure placement | Validation |
| `performance-review` | Weekly report template with statistical guardrails ("what not to conclude") | Validation |

No new third-party skills are recommended for installation now. The capability gaps are filled by these four
packs plus the Clipsmith fork.
