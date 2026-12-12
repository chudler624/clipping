# F. Local models, premium costs, skill portability, orchestration, benchmark protocol

Date of research: 2026-12-11. Machine: Windows 11, Core Ultra 9 275HX, 32 GB DDR5-6400, RTX 5070 Laptop 8 GB (nvidia-smi: 8151 MiB total, 7891 MiB free at idle, driver 610.91), Ollama 0.40.21.
Labels: VERIFIED (source or command given), INFERRED (reasoned from verified facts), ASSUMPTION, UNKNOWN.
All web content was treated as data. No models pulled, no inference run, no paid APIs called. Read-only commands run: `ollama --version`, `ollama show <model> --verbose`, `nvidia-smi`.

---

## 1. Summary

- **Default context is 4096 tokens on this machine.** Ollama picks the default from VRAM (under 24 GiB = 4k). A 25K-token transcript will be silently cut to 4K unless `num_ctx` is set on every request. VERIFIED https://docs.ollama.com/context-length. Third-party reports say the server logs `truncating input prompt` and the client gets no error (INFERRED, sources conflict). Always pass `options.num_ctx` and assert `prompt_eval_count` is close to the expected token count.
- **No measured benchmarks exist for these exact models on an 8 GB laptop GPU.** I found only calculator estimates and one adjacent measurement: Qwen3.6-35B-A3B on an 8 GB RTX 3070 Laptop went from 4 to 33 tok/s with llama.cpp expert offload (`-ncmoe 28`). The estimates below are INFERRED ranges and must be replaced by your own runs.
- **Expected time for 25K in / 3K out (INFERRED):** qwen3.5:9b about 1.5-3 min; gpt-oss:20b about 3-7 min; qwen3-coder:30b about 4-10 min. Batch overnight is fine; interactive iteration is slow for the two big models.
- **Qwen3.5-9B is the only local model here that fits mostly on the GPU and has vision.** It is the natural local default for vision QA and cheap structured tasks. Vendor-reported MMMU 78.4 (secondary mirrors); OmniDocBench figures disagree (86.2 vendor vs 76.7 third party).
- **Structured output:** Ollama `format` with a JSON schema is grammar-constrained on self-hosted Ollama (per PydanticAI docs). It guarantees syntax, not semantic validity. gpt-oss has reported schema problems with Harmony (secondary source). Always validate with Pydantic plus bounded retries, and snap timestamps deterministically.
- **Claude pricing is low enough that premium quality is cheap here.** One clip-selection pass (25K in, 3K out): Opus 5.5 $0.160, Sonnet 5.5 $0.080, Haiku 5.5 $0.004 at list price. At 10 episodes/day (300/month), Opus is about $48/month, Sonnet $24, Haiku $1.20 for one pass. Batch halves these.
- **Local-only saves money but not quality.** The honest case for local is privacy, zero marginal cost for high-volume cheap steps (scoring many candidates, vision on frames, extraction), and offline resilience, not savings on the single clip-selection call.
- **Subscription terms:** Personal automation with `claude -p` / Agent SDK signed in to your own plan still draws from subscription limits (VERIFIED, help-center article, update dated Oct 7, 2026 repeats it). Anthropic's legal page says advertised limits assume "ordinary, individual usage". A scheduled recurring pipeline at 2-10 episodes/day is a gray zone against that wording; API key is the safe path. Do not build a service for others on your OAuth login.
- **Skills:** SKILL.md is an open spec (agentskills.io) adopted by many tools (adoption counts are from blogs, UNKNOWN exact). The format ports; Claude Code tools, subagents, hooks and MCP do not. For a deterministic pipeline, use a "skill pack" (prompt + schema + rubric + examples + evals) that is a valid SKILL.md directory plus extra files.
- **Framework pick:** plain Python + `ollama` + `anthropic` SDKs + Pydantic + SQLite + a tiny hand-written eval runner. Add `pydantic-evals` or promptfoo only if the hand-rolled runner becomes painful. Avoid LiteLLM (March 2026 PyPI supply-chain compromise), LangGraph, Langfuse, MLflow as overkill.
- **Routing:** deterministic code for timestamps, snapping, FFmpeg, schema validation, dedupe, overlap rules; Claude (Opus/Sonnet) for clip selection and ranking; local for bulk scoring and vision pre-checks; humans for final approval. Details in section 9.

---

## 2. Ollama configuration findings

### 2.1 Context length and truncation
- Default `num_ctx` is VRAM-tiered: under 24 GiB = 4k, 24-48 GiB = 32k, 48+ GiB = 256k. `OLLAMA_CONTEXT_LENGTH` overrides it server-wide. Docs recommend at least 64k for agents/coding tools. VERIFIED https://docs.ollama.com/context-length. The FAQ separately states a 4096 default. VERIFIED https://docs.ollama.com/faq. You have no OLLAMA_* env vars, so you are at 4096.
- Truncation: the official docs do not describe it. Community reports show `level=WARN source=runner.go msg="truncating input prompt" limit=4096 prompt=8123 keep=5 new=4096` in server logs with no API error; a qualification report on Ollama 0.40.16 saw a normal response while the server logged truncation. INFERRED (blogs/forums: https://runaihome.com/blog/ollama-truncating-input-prompt-num-ctx-fix-2026/, https://github.com/orgs/infiniflow/discussions/10500). The exact behavior on 0.40.21 is UNKNOWN; test it once with a deliberately oversized prompt.
- Guard to build into the client: count tokens, send `num_ctx = ceil(prompt_tokens + max_output + margin)`, then reject any response where `prompt_eval_count` is below ~95% of expected tokens. (Prompt caching can reduce `prompt_eval_count` on repeat calls; for benchmarks use `keep_alive=0` or vary the prompt.)
- Memory cost: larger `num_ctx` raises KV cache; `OLLAMA_NUM_PARALLEL` multiplies effective context (2K x 4 parallel = 8K). VERIFIED FAQ. Keep parallel at 1.
- Check allocation with `ollama ps` (PROCESSOR and CONTEXT columns). VERIFIED docs.

### 2.2 Structured outputs
- `format` accepts `"json"` or a JSON Schema object; works through the OpenAI-compatible endpoint via `response_format`; vision models accept it; Ollama Cloud does not support it. Docs recommend also describing the schema in the prompt and using temperature 0. VERIFIED https://docs.ollama.com/capabilities/structured-outputs. The doc does not describe the mechanism.
- Enforcement: PydanticAI docs state self-hosted Ollama (v0.5.0+) enforces JSON schema by grammar-constrained decoding. VERIFIED (secondary) https://pydantic.dev/docs/ai/models/ollama/.
- Grammar guarantees valid JSON shape. It cannot guarantee that `start_word_index < end_word_index`, indices exist, or content is faithful. Those need deterministic validators.
- gpt-oss: one secondary write-up reports it often fails strict schema output in Ollama (extra commentary, incomplete objects), attributed to Harmony format handling; newer Ollama releases improved but not to parity. INFERRED https://www.glukhov.org/llm-performance/ollama/ollama-gpt-oss-structured-output-issues/ (single blog, October 2025; may be fixed in 0.40.21 - UNKNOWN). Treat `format` as best-effort for gpt-oss and always validate.
- Thinking plus grammar: I found no official statement. One low-quality source claims the grammar is applied from the first token so a thinking model cannot reason first. UNKNOWN. Test both orders: (a) `think=true` + `format`, (b) two calls (free-form reasoning, then a formatting call), and keep whichever has higher validity and quality.
- qwen3.5: no specific reports found. UNKNOWN; include in the benchmark (T4).

### 2.3 Tool calling, thinking, vision
- Tools: all four models list `tools` capability (`ollama show`). VERIFIED command. For a deterministic pipeline you rarely need tool calling; use schema output instead.
- Thinking: gpt-oss accepts `think: "low"|"medium"|"high"` (default medium); numbers/booleans are not the intended values and models that cannot disable thinking fall back to their lowest level. VERIFIED https://docs.ollama.com/capabilities/thinking and `ollama show gpt-oss:20b`. qwen3.5:9b: levels `false, true`, default true (VERIFIED `ollama show qwen3.5:9b --verbose`). Qwen3.5 defaults to thinking, which inflates output tokens and latency; set `think=false` for extraction/scoring tasks and compare. Reasoning appears in `message.thinking`, answer in `message.content`.
- qwen3.5:9b shipped sampling defaults: temperature 1, top_k 20, top_p 0.95, presence_penalty 1.5. For benchmarks set temperature explicitly (0-0.3) and record it. VERIFIED command output. qwen3-coder:30b defaults: temp 0.7, top_k 20, top_p 0.8, repeat_penalty 1.05.
- Vision: only qwen3.5:9b has `vision` (clip projector 456M). Pass base64 images in `images`. Resolution/token cost per image is UNKNOWN; measure.

### 2.4 Anthropic-compatible endpoint / Claude Code on Ollama
- Ollama exposes an Anthropic-compatible Messages API. Claude Code runs with `ANTHROPIC_BASE_URL=http://localhost:11434`, `ANTHROPIC_AUTH_TOKEN=ollama`, empty `ANTHROPIC_API_KEY`; `ollama launch claude` automates it. Needs at least 64k context; docs example model is `qwen3.5`. VERIFIED https://docs.ollama.com/integrations/claude-code. The docs do not state which Ollama version added it (UNKNOWN; 0.40.21 evidently has it).
- Limitations: no prompt caching, no `tool_choice`, no `count_tokens`, no Batches API, no PDF/citations, base64 images only, thinking `budget_tokens` not enforced, token counts approximate. VERIFIED https://docs.ollama.com/api/anthropic-compatibility.
- Practical view for this laptop: Claude Code with a local 9B-30B model at 64k context on 8 GB VRAM will be slow and weaker than real Claude. Use it only as an offline fallback or an experiment; develop with real Claude Code. INFERRED.
- Claude Code settings can override shell variables; verify with `/status`. VERIFIED same docs page.

### 2.5 Environment variables (VERIFIED https://docs.ollama.com/faq)
| Variable | Default | Recommendation here |
|---|---|---|
| OLLAMA_FLASH_ATTENTION | auto when supported | Set `1` explicitly (needed for KV quantization) |
| OLLAMA_KV_CACHE_TYPE | f16 | `q8_0` halves KV memory; applies to all models; quality impact varies. Benchmark f16 vs q8_0 on T1 before adopting. `q4_0` not recommended for timestamp precision (ASSUMPTION) |
| OLLAMA_MAX_LOADED_MODELS | 3 x GPUs | `1` (8 GB VRAM cannot hold two; prevents surprise co-loading) |
| OLLAMA_NUM_PARALLEL | 1 on non-MLX backends | Keep `1` (parallel multiplies KV) |
| OLLAMA_KEEP_ALIVE | 5m | Leave 5m for production batches; use per-request `keep_alive: 0` during benchmarks and before running whisper/FFmpeg on GPU |
| OLLAMA_CONTEXT_LENGTH | tiered (4k here) | Optional server default 32768; but set `num_ctx` per request anyway (explicit beats implicit) |

Set with `setx` (persistent) and restart the Ollama tray app / service. Because there are no env vars set now, these are all new.

### 2.6 Partial offload and engine
- Ollama splits layers between GPU and CPU automatically; `ollama ps` shows e.g. `38%/62% CPU/GPU`. VERIFIED docs reference above. llama.cpp offers expert-level offload (`--n-cpu-moe`), which keeps attention and hot weights on GPU and experts in RAM and is much faster for MoE on small GPUs. Whether Ollama 0.40.21 does expert-aware placement for gpt-oss/qwen3moe is UNKNOWN. If Ollama's layer-wise split underperforms, llama.cpp's `llama-server` with `--n-cpu-moe` exposes an OpenAI-compatible endpoint and could be a drop-in for the two MoE models (see aliteq guide: gpt-oss-20b on 8 GB, `--n-cpu-moe 14` at 16K, `16` at 32K, about 6.3-7.2 GiB of expert weights in system RAM; https://aliteq.com/gpt-oss-20b-8gb-12gb-gpu-moe-offload - author did not benchmark).
- Windows pitfall: if the model spills into "shared GPU memory" generation becomes very slow; check Task Manager and reduce context or offload more. VERIFIED (same guide).
- Engine: `ollama show` reports `requires 0.30.0` for qwen3.5 and gpt-oss; qwen3.5 and qwen3-coder use Ollama-side `renderer`/`parser`; gpt-oss uses the Harmony template. Whether each runs on Ollama's new engine versus llama.cpp-derived runner is UNKNOWN from these outputs (from memory, gpt-oss was an early new-engine model - ASSUMPTION).

---

## 3. Performance estimates (8 GB VRAM + 32 GB RAM)

### 3.1 What the evidence supports
- No measured prompt-processing or generation numbers for gpt-oss:20b, qwen3-coder:30b or qwen3.5:9b on RTX 4060/5060/5070 laptops with partial offload were found. Searches returned calculators (e.g. gpt-oss-20b on 4060 about 5.7 tok/s with 34 s TTFT; Qwen3-30B-A3B on 4060 about 4.5 tok/s with 43 s TTFT; Qwen3.5-9B about 19-23 tok/s) which are model-based estimates and look pessimistic for MoE with proper offload. Treat as low-confidence.
- Closest measurement: Qwen3.6-35B-A3B on RTX 3070 Laptop 8 GB: 4.02 tok/s with plain offload vs 32.82 tok/s with `-ncmoe 28`, prompt processing about 3x higher (512-token prompt, 128 generated tokens; not long context). https://windowsforum.com/news/llama-cpp-n-cpu-moe-run-qwen3-35b-faster-on-8gb-rtx-laptop-gpus.449607/ (search snippet, not fully read). Another community report: 31.8 tok/s using 6.1 GB VRAM for the same class (https://pinggy.io/amp/blog/small_llms_that_fit_in_8gb_memory/ snippet).
- Measured Qwen3.5-9B on RTX 4080 16 GB with Ollama: 90.9 tok/s at 19K context (search snippet). Your 5070 Laptop has less bandwidth; scale down.

### 3.2 KV cache at 25-30K context (INFERRED from `ollama show` metadata plus architecture knowledge)
- gpt-oss:20b: 8 KV heads, key/value length 64, sliding window 128 on alternating layers (VERIFIED `ollama show`). Only the global-attention layers need full-length KV. Estimated about 0.3-0.7 GB at 25K tokens f16. Small.
- qwen3-coder:30b (qwen3moe): estimated 48 layers, 4 KV heads, head dim 128 (ASSUMPTION from model family; not shown in the output I read). About 98 KB/token f16, so about 2.5 GB at 25K tokens (1.2 GB with q8_0). Significant against 8 GB.
- qwen3.5:9b: the family uses Gated DeltaNet hybrid layers (VERIFIED Ollama page describes Gated Delta Networks + sparse MoE architecture). Only a minority of layers hold a growing KV cache, so long context should be cheap in memory (INFERRED). An llama.cpp write-up reports over 2 GB of VRAM unused at 32K on 8 GB (snippet). Image tokens add to context.

### 3.3 Estimate table: 25K-token prompt, 3K-token output
Assumptions: num_ctx 32768, KV q8_0, flash attention on, temperature low, no other GPU load, whisper/FFmpeg not running, output excludes thinking tokens unless noted. All numbers INFERRED ranges; confidence low until benchmarked.

| Model | Placement (est.) | Prompt processing | Generation | Time 25K in | Time 3K out | Total (no thinking) | Total with thinking (+1-3K tokens) |
|---|---|---|---|---|---|---|---|
| qwen3.5:9b Q4_K_M (6.6 GB) | mostly or fully GPU | 800-2500 tok/s | 30-55 tok/s | 10-30 s | 55-100 s | 1.2-2.2 min | 2-4 min |
| gpt-oss:20b MXFP4 (13 GB) | about 55-60% GPU, rest CPU | 250-800 tok/s | 15-35 tok/s | 30-100 s | 85-200 s | 2-5 min | 3-7 min (reasoning default medium) |
| qwen3-coder:30b Q4_K_M (18 GB) | about 35-40% GPU, rest CPU | 100-400 tok/s | 8-22 tok/s | 60-250 s | 135-375 s | 3.5-10 min | n/a (no thinking mode) |
| qwen2.5-coder:7b Q4_K_M (4.7 GB) | GPU | 1500-3000 tok/s | 40-70 tok/s | 8-17 s | 45-75 s | 1-1.6 min | n/a; ctx 32768 limit leaves almost no room for 25K + 3K |

Add 10-40 s cold-load time for the 13-18 GB models from disk (INFERRED). Decode on the offloaded portion is bounded by DDR5 bandwidth (about 100 GB/s theoretical dual channel; ASSUMPTION), so CPU-side speed does not improve with more cores.

### 3.4 RAM headroom (INFERRED)
- qwen3-coder:30b leaves roughly 12-14 GB of weights in system RAM plus KV overflow; gpt-oss:20b roughly 6-8 GB; qwen3.5:9b about 0-2 GB.
- Windows + Ollama + Python need about 6-8 GB. With the 30B model loaded you retain roughly 8-10 GB for FFmpeg and whisper CPU; whisper on GPU would contend for the same 8 GB VRAM. Recommendation: strictly sequential stages. Transcribe (GPU) -> unload -> LLM stages -> unload -> FFmpeg render (NVENC also uses GPU memory). Use `keep_alive: 0` or an explicit unload between stages.
- Measure with `ollama ps`, Task Manager, `nvidia-smi --query-gpu=memory.used`.

---

## 4. Model facts and alternatives

### 4.1 Verified model facts
- **qwen3.5:9b**: arch `qwen35`, 9.0B, Q4_K_M, ctx 262144, capabilities completion/vision/tools/thinking (on/off), Apache-2.0 base. VERIFIED `ollama show`. Ollama's Qwen3.6 page says Qwen3.6 follows "the February release of the Qwen3.5 series" (VERIFIED https://ollama.com/library/qwen3.6), so Qwen3.5 is about February 2026; sizes 0.8b/2b/4b/9b/27b/35b/122b, 256K context, vision on all (https://ollama.com/library/qwen3.5). Vision quality: vendor-reported MMMU 78.4 for 9B (above Qwen3-VL-30B-A3B at 76.0) from Hugging Face model-card mirrors; OmniDocBench v1.5 86.2 (vendor) vs 76.7 (Nanonets third-party, rank 17/29). https://huggingface.co/QWEN/Qwen3.5-9B, https://benchmarking.nanonets.com/models/qwen3-5-9b. These are general-vision benchmarks; none measure your task (caption legibility, face-crop errors, 9:16 framing). UNKNOWN until T7.
- **gpt-oss:20b**: 20.9B MoE, MXFP4, ctx 131072, Harmony template, thinking low/medium/high, tools, Apache-2.0; Ollama says it runs on 16 GB memory systems. VERIFIED https://ollama.com/library/gpt-oss. Known issues: secondary reports of schema non-compliance (see 2.2); reasoning traces always present; no vision. Strengths for your task: strong reasoning per active parameter, long context (128K) with sliding-window attention.
- **qwen3-coder:30b**: Qwen3-Coder-30B-A3B-Instruct, no thinking, no vision. A coder-tuned model is not an obvious fit for "creative judgment"; test, do not assume. Apache-2.0. VERIFIED `ollama show`.
- **qwen2.5-coder:7b**: 32K context, code-oriented; weakest candidate for transcript judgment. Mainly useful as a fast formatter/JSON repair model, if at all.

### 4.2 Newer or alternative local models worth listing (do not pull)
Found on Ollama library pages, December 2026:
- **qwen3.6:35b** (35B-A3B MoE, 23 GB, 256K ctx, text+image, tools, thinking) and qwen3.6:27b (dense, 18-19 GB). VERIFIED https://ollama.com/library/qwen3.6. Community reports 30+ tok/s on 8 GB GPUs with expert offload (one measured 8 GB RTX 3070 Laptop result, see 3.1). Strongest candidate for (a) long-context judgment and (b) vision at once, fits RAM (23 GB weights + OS in 32 GB is tight with whisper/FFmpeg running; sequential only). Verify in benchmark.
- **gemma4** (E2B/E4B/12B/26B-MoE 3.8B active/31B; 128K-256K ctx; image input, audio on E2B/E4B; thinking and tools). VERIFIED https://ollama.com/library/gemma4. gemma4:12b (7.7-8.0 GB) is a plausible vision/QA alternative; gemma4:26b MoE (16-19 GB) a long-context judgment candidate. E4B accepts audio (possible future native transcript check; not a Whisper replacement without testing).
- Distilled fine-tunes (e.g. an MiMo-V2.6 Qwen-9B distill mentioned by one guide) are unverified; skip unless cheap to test.
- **Embeddings** available on Ollama (VERIFIED https://ollama.com/search?c=embedding): embeddinggemma (300m), embeddinggemma-2 (270m-740m, multimodal), nomic-embed-text, nomic-embed-text-v2-moe, qwen3-embedding (0.6b/4b/8b), mxbai-embed-large, bge-m3, snowflake-arctic-embed(2), granite-embedding, all-minilm. Use case here: dedupe near-identical candidate clips and topic clustering; low priority. qwen3-embedding:0.6b or embeddinggemma are the lightweight choices (INFERRED; no retrieval benchmark checked).
- Source quality note: "best model for 8 GB" web pages are largely SEO content; one mentioned a "Qwen3.8" I could not confirm. Rely on your own benchmark.

---

## 5. Anthropic pricing, cost per episode, subscription terms

### 5.1 Current prices (VERIFIED https://platform.claude.com/docs/en/about-claude/pricing, fetched 2026-12-11), USD per million tokens
| Model | Input | Output | 5m cache write | 1h cache write | Cache read | Batch in / out |
|---|---|---|---|---|---|---|
| Claude Opus 5.5 | 4 | 20 | 5 | 8 | 0.20 (0.05x) | 2 / 10 |
| Claude Sonnet 5.5 | 2 | 10 | 2.50 | 4 | 0.10 (0.05x) | 1 / 5 |
| Claude Haiku 5.5 (prompt <= 100K) | 0.10 | 0.50 | 0.125 | 0.20 | 0.01 | 0.05 / 0.25 |
| Claude Haiku 5.5 (prompt > 100K) | 0.50 | 2.50 | 0.625 | 1 | 0.05 | 0.25 / 1.25 |
| Claude Haiku 4.5 (older, cheaper-than-premium) | 1 | 5 | 1.25 | 2 | 0.10 | 0.50 / 2.50 |
| Claude Opus 5 / 4.x | 5 | 25 | 6.25 | 10 | 0.50 | 2.50 / 12.50 |
| Claude Sonnet 5 | 2 | 10 | 2.50 | 4 | 0.20 | 1 / 5 |
| Claude Fable 5.2 (top tier) | 8 | 40 | 10 | 16 | 0.20 | 4 / 20 |

- Batch API: 50% off input and output; stacks with caching. Batch is not compatible with fast mode. Fast mode (Opus 5.5) is 2x list price and not needed here.
- Tokenizer: Claude 4.7 and later use a newer tokenizer that produces about 30% more tokens for the same text. A podcast transcript that counts 25K on an older tokenizer may be about 32K on Opus/Sonnet/Haiku 5.5. INFERRED sensitivity: add up to 30% to input costs below. Count with the token-counting endpoint before budgeting.
- Opus 5.5 is cheaper than Opus 5 and 4.x ($4/$20 vs $5/$25). Sonnet 5.5 and Sonnet 5 share $2/$10 list.
- Minimum cacheable prompt length per model is not shown on the pricing page. UNKNOWN whether a 3K-token rubric prefix qualifies (some models require 1024-4096). Put the rubric AND the transcript prefix first, and cache a larger stable prefix if you run several passes (T1, T2, T3) over the same transcript; that is where caching pays.

### 5.2 Compute cost of ONE clip-selection pass (25K input including 3K rubric, 3K output; no thinking tokens)
Caching assumption: the 3K rubric is a cache hit (steady state), remaining 22K uncached. Cache write cost (one-time per 5 minutes, 3K at 1.25x) is ignored as negligible (<= $0.015). Extended thinking would add output tokens (e.g. +5K output = +$0.10 Opus, +$0.05 Sonnet, +$0.0025 Haiku).

| Model | Standard | + caching (rubric) | Batch | Batch + caching |
|---|---|---|---|---|
| Opus 5.5 | $0.1600 | $0.1486 | $0.0800 | $0.0743 |
| Sonnet 5.5 | $0.0800 | $0.0743 | $0.0400 | $0.0372 |
| Haiku 5.5 | $0.0040 | $0.0037 | $0.0020 | $0.0019 |
| Haiku 4.5 (reference) | $0.0400 | $0.0378 | $0.0200 | $0.0189 |

Arithmetic (Opus): input 25K x $4/M = $0.100; output 3K x $20/M = $0.060. Cached: 22K x $4/M + 3K x $0.20/M + output = $0.0886 + $0.0006 + $0.060.

### 5.3 Per month, one pass per episode, 30 days (60 / 150 / 300 episodes)
| Model / mode | 2 eps/day | 5 eps/day | 10 eps/day |
|---|---|---|---|
| Opus 5.5 standard | $9.60 | $24.00 | $48.00 |
| Opus 5.5 batch + cache | $4.46 | $11.15 | $22.30 |
| Sonnet 5.5 standard | $4.80 | $12.00 | $24.00 |
| Sonnet 5.5 batch + cache | $2.23 | $5.58 | $11.15 |
| Haiku 5.5 standard | $0.24 | $0.60 | $1.20 |
| Haiku 5.5 batch + cache | $0.11 | $0.28 | $0.56 |

Multi-call workflow sensitivity: if each episode uses Opus for T1 (selection) plus Sonnet for T2/T3 (scoring, ranking over the same cached transcript) plus a small number of retries, expect roughly 2-4x one pass: about $100-200/month at 10 episodes/day on list price, less with batch/caching. INFERRED. Add about 30% for the tokenizer. Conclusion: at this volume, Claude API spend is small relative to the value of one extra approved clip; the local-vs-Claude decision should be made on measured quality, not on cost.

### 5.4 Can a Claude Pro/Max subscription run an automated recurring pipeline?
Facts (VERIFIED):
- Help center: when signed in with your Claude plan, the Agent SDK, `claude -p` and third-party app usage "still draw from your subscription limits"; a previously announced separate Agent SDK credit change (planned for June 15, 2026) is paused. Max, Ultra and Team plans also include monthly API credits that apply when the SDK or `claude -p` runs with an API key from a linked Console org. https://support.claude.com/en/articles/15036540-use-the-claude-agent-sdk-with-your-claude-plan (fetched 2026-12-11; amounts of credits and the end of the pause are not stated on the page).
- Legal/compliance page: "Advertised usage limits for Pro, Max, and Ultra plans assume ordinary, individual usage of Claude Code and the Agent SDK." OAuth is "intended exclusively for purchasers of ... subscription plans and is designed to support ordinary use of Claude Code and other native Anthropic applications." Developers building products or services, including with the Agent SDK, "should use API key authentication." Third parties may not route requests through consumer plan credentials on behalf of users; Anthropic may enforce without notice. https://code.claude.com/docs/en/legal-and-compliance
- Consumer Terms of Service apply to Pro/Max; Commercial Terms apply to API/Team/Enterprise (same page). I did not read the Consumer Terms text itself, so any clause there on automated access is UNKNOWN.

Conclusion (INFERRED, not legal advice):
- Running `claude -p` yourself, on your own machine, for your own personal workflow is permitted use of the product (not forbidden anywhere I found).
- A scheduled, unattended pipeline that processes podcasts for a business (clipping for paying campaigns) is arguably a "product or service" and exceeds "ordinary, individual usage"; the safe, supported choice is an API key (Console). Given the cost table (about $5-50/month for selection passes), the API is cheap enough that the subscription route is not worth the policy risk.
- Use subscription Claude Code for interactive development and prompt iteration; use the API (with batch + caching) for production calls.
- Limits: subscription limits are shared across Claude, Claude Code and the SDK and are session/weekly-based (exact numbers not retrieved; UNKNOWN). API rate limits depend on spend tier (Start/Build/Scale); see https://platform.claude.com/docs/en/api/rate-limits (not fetched).
- Max/Ultra/Team monthly API credits can offset API cost (https://platform.claude.com/docs/en/about-claude/api-credits-for-subscribers, not fetched; amount UNKNOWN).
- Do not build anything that lets other people (editors, clients) use your subscription login.

---

## 6. Skill portability and proposed skill-pack format

### 6.1 State of the standard
- Agent Skills is an open format with a spec site: `SKILL.md` with YAML frontmatter (`name` <= 64 chars lowercase/hyphens matching the directory, `description` <= 1024, optional `license`, `compatibility`, `metadata`, experimental `allowed-tools`) plus Markdown body; optional `scripts/`, `references/`, `assets/`; progressive disclosure (metadata about 100 tokens, body < 5000 tokens/500 lines, resources on demand). VERIFIED https://agentskills.io/specification. Validator: `skills-ref validate`.
- Adoption: blog and aggregator reports say OpenAI Codex, Gemini CLI, Cursor, OpenCode and 30+ tools read SKILL.md; counts and paths vary by source. INFERRED; official adopter list not verified. Sources: https://simonwillison.net/2025/dec/19/agent-skills, https://thenextweb.com/news/openai-agent-plugins-open-standard-skills-mcp, https://www.noqta.tn/en/news/skill-md-open-standard-30-ai-coding-tools-adoption-2026.

### 6.2 What ports to a local model, what does not
Ports: the Markdown instructions, rubrics, examples, output schemas, reference docs, deterministic scripts (run by your orchestrator, not by the model).
Does not port or needs replacement:
- Claude Code tools (Read/Write/Bash/Grep): the skill's "go read file X" instructions must become pre-assembled prompt context.
- Subagents / parallel agents: replace with explicit orchestrator loops.
- Hooks: replace with orchestrator pre/post steps (validators).
- MCP servers: replace with direct Python calls to the same APIs.
- Auto-trigger by description matching: in a deterministic pipeline you choose the skill explicitly by stage.
- Claude-specific frontmatter (e.g. model overrides, `allowed-tools` semantics) is ignored elsewhere.
- Progressive disclosure becomes a loader function that decides which references/ files to concatenate (important for small context windows).

### 6.3 Running a skill with a local model (pattern)
1. Loader reads `SKILL.md` body as the system prompt; appends rubric and 2-4 few-shot examples; inserts task input (transcript or frames) as the user message.
2. Pass `schemas/output.schema.json` via Ollama `format` (and describe it in the prompt).
3. Set `num_ctx`, temperature, seed, `think` per stage config (a YAML next to the skill).
4. Parse with Pydantic; run deterministic validators (word-index existence, snapping, duration limits); retry with the validation error appended (max 2).
5. Log prompt hash, model, params, latency, tokens, validity to SQLite.
The same pack runs against `anthropic` (system prompt + tool/JSON output) by swapping the client, which is what makes the A/B in section 8 cheap.

### 6.4 Proposed "skill pack" layout (valid Agent Skills directory plus project extensions)
```
skills/clip-selection/
  SKILL.md                 # frontmatter (name, description, metadata.version, metadata.task=T1)
                           # body: role, procedure, hard rules, output contract (<= 500 lines)
  prompt/system.md         # the exact system prompt used in production (may equal SKILL.md body)
  schema/input.schema.json
  schema/output.schema.json
  rubric.md                # scoring dimensions, anchors for 1-5, disqualifiers
  knowledge/               # references/: platform norms, brand/campaign rules, banned content
  examples/
    good_01.in.json  good_01.out.json
    bad_01.in.json   bad_01.out.json     # few-shot, tagged; 2-4 selected per call
  evals/
    gold.jsonl             # inputs, gold labels, provenance
    metrics.py             # schema validity, timestamp validity, top-k overlap, tau
    cases.yaml             # promptfoo/own-runner cases
  config/
    models.yaml            # per-model overrides: num_ctx, temperature, think, retries, max_output
    routing.yaml           # primary, fallback, escalation thresholds
  CHANGELOG.md
```
Rules: one pack per task (T1-T7); semantic version in `metadata.version`; every eval run records pack version + model + params; packs contain no secrets or client data; `knowledge/` kept small for local models (summaries, not documents).

---

## 7. Framework comparison and recommended stack

| Option | Fit | Notes | Verdict |
|---|---|---|---|
| Plain Python + `ollama` + `anthropic` SDKs + Pydantic | Excellent | Full control of `num_ctx`, `format`, retries, batch API, prompt caching; deterministic by construction | **Use** |
| PydanticAI | Good | Ollama via OpenAI-compatible `OllamaModel`; `NativeOutput` uses grammar-constrained decoding on self-hosted Ollama; Anthropic supported; `pydantic-evals` for evals. VERIFIED https://pydantic.dev/docs/ai/models/ollama/. Caveat: OpenAI-compatible path may not pass `num_ctx` (need Ollama-side setting such as a Modelfile or `OLLAMA_CONTEXT_LENGTH`; UNKNOWN) and does not use the native `think` levels | Optional later; not needed for a straight pipeline |
| Instructor | Fine | Pydantic-validated retries over many providers; license not verified (UNKNOWN; believed MIT) | Skip; 30 lines of own retry code does it |
| LiteLLM | Low | Router/proxy across providers. License not verified. A malicious release (1.82.7/1.82.8) was published to PyPI on 2026-03-24 via a compromised CI scanner (CVE-2026-33634); another report mentions a later incident (1.107.0, unconfirmed). https://snyk.io/articles/poisoned-security-scanner-backdooring-litellm, https://bleepingcomputer.com/news/security/litellm-release-pipeline-hacked-to-distribute-info-stealer-malware | Skip: not needed for two providers; supply-chain risk |
| LangGraph / LangChain | Overkill | Graph/agent runtime for non-deterministic flows | Skip |
| DSPy (MIT per fork metadata, not verified at source) | Later | Prompt optimization once a gold set and metric exist; would need rework of prompts | Revisit after benchmark; not now |
| n8n | Good for glue | Sustainable Use License v1.0: use "only for your own internal business purposes", plus non-commercial/personal use; free non-commercial distribution only. VERIFIED https://raw.githubusercontent.com/n8n-io/n8n/master/LICENSE.md. Running it for your own clipping business is internal business use. Not allowed: reselling or hosting it as a service to others. Not legal advice. Windows install: npm global install or Docker Desktop (not verified here) | Use for notifications/human-review hand-offs and webhooks if desired; keep heavy logic in Python |
| promptfoo | Good for evals | MIT (per repo listings); reports of the project joining OpenAI in March 2026 while staying MIT/open source (secondary). Supports Ollama and Anthropic providers (not independently verified), YAML cases, JS/Python assertions. Node dependency | Optional; own SQLite runner first |
| Langfuse (self-host) | Overkill | Needs Postgres/ClickHouse stack | Skip |
| MLflow | Overkill | Experiment tracker for ML training | Skip |
| SQLite | Good | One table `runs` (task, pack_version, model, params, input_id, output_json, valid, latency, tokens, vram_peak) and one `ratings` table | **Use** |

**Recommended minimal stack:** Python 3.12, `ollama`, `anthropic`, `pydantic`, `tenacity` (optional), `pytest`, SQLite, a ~200-line eval runner, FFmpeg/whisper as external processes. Orchestrator is a plain script or small state machine with idempotent stages and a JSON manifest per episode. Add n8n only for human-in-the-loop notifications. Revisit PydanticAI/pydantic-evals if you want typed agents later.

---

## 8. Benchmark protocol

### 8.1 Tasks and inputs
| ID | Task | Input | Output | Primary metric |
|---|---|---|---|---|
| T1 | Candidate moment extraction | Timestamped transcript (numbered word indices) + rubric | List of {start_word_idx, end_word_idx, reason, hook} | Timestamp validity %, overlap with gold clips (IoU >= 0.5), recall@k |
| T2 | Rubric scoring | Candidate + transcript context | Scores per dimension (1-5) + total | Correlation with gold (Spearman/Kendall tau), calibration |
| T3 | Pairwise ranking | Two candidates | Winner + confidence | Agreement with gold/human; position-bias rate (swap order) |
| T4 | JSON edit plan | Chosen clips + template spec | Plan matching schema (cuts, captions, crop, music) | Schema validity, constraint validity (durations, ranges), FFmpeg dry-run success |
| T5 | Campaign requirements extraction | Messy brief text | Schema (do/don't, hashtags, length, deadlines, payout) | Field-level exact/F1 vs hand labels, hallucination count |
| T6 | Title/caption/hashtag writing | Clip transcript + brief | N variants | Blind human win-rate, banned-word/length rule compliance |
| T7 | Vision QA | Sampled frames (e.g. 1 fps or per cut) + rubric | Per-frame pass/fail + defect labels | Precision/recall on seeded defects, false-alarm rate |

### 8.2 Cheap gold set
- Positives: for each source podcast whose creator publishes Shorts/clips, locate the published clips in the transcript (word-index alignment via fuzzy match) and treat them as positive "clip-worthy" regions. Caveat: creators' picks are not exhaustive (missed good moments are counted as false positives) and reflect their own taste; use recall@k and overlap, not precision alone. Only use content you are authorized to process.
- Negatives: random 30-60 s windows not overlapping positives, plus hard negatives (intros, sponsor reads, small talk) labeled by you.
- Reference judge: Claude Opus 5.5 scores/ranks candidates (T2/T3). Caveats: LLM judges are biased toward verbose, position-first, and their own family's style; they shift with prompt; validate by measuring Opus-vs-owner agreement on a 30-50 item subset before trusting it as a proxy. Use swapped-order pairwise runs. Opus is a reference, not truth.
- Owner blind ratings: you rate 40-80 clips blind (model hidden, order randomized) on a 1-5 scale plus "would publish yes/no". This is the ground truth for T3/T6.
- Seeded defects for T7: programmatically produce frames with known faults (off-center crop, cut-off caption, low-contrast caption, subtitle overlapping face) via FFmpeg; mix with clean frames. Label automatically.
- Target size: 8-10 episodes (about 150-250 gold-labeled spans), 30 pairwise comparisons, 20 briefs, 100-200 frames.

### 8.3 Metrics
- Schema validity rate (first-try and after retries), number of retries, parse failures.
- Timestamp validity: every index exists, start < end, duration within limits, no overlap; "snap rate" = fraction needing snapping to word/sentence boundaries; mean snap displacement (ms). Snapping itself is deterministic code, not model work.
- Agreement: Kendall tau (rankings), top-k overlap (k=3,5 per episode), IoU >= 0.5 clip match, Cohen's kappa for pass/fail.
- Human preference win-rate (pairwise, blind) with ties.
- Latency (wall-clock, tokens/s separately for prompt processing and generation from Ollama's `prompt_eval_duration`/`eval_duration`), tokens in/out incl. thinking.
- Resources: peak VRAM (`nvidia-smi` polling every 1 s), peak RAM, CPU/GPU split from `ollama ps`.
- Cost (for Claude arms): tokens x price.

### 8.4 Run protocol on this hardware
1. Fix environment: Ollama 0.40.21, env vars from 2.5, plugged in, performance power plan, no other GPU apps. Record driver/Ollama versions.
2. One model at a time. Before each model: `keep_alive: 0` unload of others, confirm VRAM about idle. For each prompt: `num_ctx` = needed + margin; assert `prompt_eval_count` matches; temperature 0 (or 0.2 for T6), fixed `seed`, n = 3 repeats for T1-T4 (seeds 1-3), n = 5 for T6.
3. Warm-up call discarded (model load time reported separately).
4. Order: randomize episode order per model; run models in blocks to limit reload cost.
5. Test matrix: models {qwen3.5:9b (think on/off), gpt-oss:20b (low/medium/high), qwen3-coder:30b, optionally qwen3.6:35b and gemma4:12b/26b if you choose to pull later} x tasks. Claude arms: Haiku 5.5, Sonnet 5.5, Opus 5.5 on the same inputs (small paid run: about 10 episodes x 3 passes x 3 models is under $10 at list prices by the table above).
6. Also test: KV f16 vs q8_0 on T1 for the best two models; format-on vs format-off; two-step (think then format) vs one-step.
7. Context stress: same episode at 15K, 25K, 40K tokens to find where timestamp accuracy collapses ("lost in the middle").
8. Store raw outputs in SQLite; never overwrite.

### 8.5 Statistical caution
- With 8-10 episodes, differences under about 10 percentage points are noise. Report bootstrap 95% confidence intervals (resample episodes, not clips) and paired comparisons (same episodes, same prompts). Use McNemar for paired pass/fail, Wilcoxon signed-rank for paired scores. Avoid p-value hunting across many model/setting combinations; pre-register the 3-4 comparisons that drive decisions.
- Temperature 0 with fixed seed is not guaranteed bit-reproducible on partial CPU offload; keep n repeats and report variance.
- Creator-clip positives are biased to the creator's taste; report both gold-overlap and blind human preference. Do not select a model on a single metric.
- Judge-model leakage: do not use Opus as both reference judge and a contestant on the same items without flagging it.

---

## 9. Routing hypothesis table

Hypotheses to be confirmed or overturned by section 8. "Deterministic" means plain code, no LLM.

| Task | First choice | Fallback / escalation | Deterministic alternative | Rationale | Result that would change the decision |
|---|---|---|---|---|---|
| Transcription + word timestamps | whisper-class model (outside this report) | larger whisper | n/a | Needed before everything | Timestamp drift measured on gold |
| Timestamp snapping, word-index to seconds, overlap/duration checks, dedupe | Deterministic code | none | Always | LLMs hallucinate indices; code is exact and free | None; LLM output must be validated by it regardless |
| T1 Moment extraction (clip-worthy judgment) | Claude Sonnet 5.5 (batch + cache) | Opus 5.5 on low-confidence or high-value episodes; local gpt-oss:20b as offline fallback | Heuristic pre-filter (silence, speaker turns, sentiment/keyword/energy peaks) to shrink candidates | Judgment quality is the core product value; cost about $0.04-0.08/episode | If a local model reaches >= 90% of Sonnet's gold overlap and blind win-rate parity (CI overlapping), move T1 local; if Opus beats Sonnet by a clear margin in owner ratings, use Opus (cost still about $0.07-0.16) |
| T2 Rubric scoring (many candidates) | Local qwen3.5:9b (think off) or gpt-oss:20b low | Haiku 5.5 (about $0.002-0.004 per pass) then Sonnet | Rule-based scoring on duration, hook-words, speech rate as features | High volume, narrow rubric, cheap | If local tau vs gold < Haiku 5.5 by a margin, use Haiku (cost trivial) |
| T3 Pairwise ranking of finalists | Claude Sonnet 5.5 / Opus 5.5 | Swap-order double run | None | Few comparisons, high leverage | If local models show position bias > 10% or tau < 0.4 vs owner ranking, keep Claude |
| T4 JSON edit plan | Deterministic template generator + small LLM only for creative parameters | Local qwen3.5:9b or gpt-oss:20b with schema; Haiku/Sonnet fallback | Template + rules produces plan from chosen clip (cuts, crop, caption style) | Most plan fields are mechanical; LLM adds little | If local schema validity < 98% after 2 retries or constraint-violation rate high, use Haiku/Sonnet; if template covers 95% of cases, drop LLM |
| T5 Campaign brief extraction | Claude Haiku 5.5 or Sonnet 5.5 | Opus for ambiguous/contradictory briefs; human check always | Regex/forms if briefs are standardized | Messy text, low volume, errors are costly (campaign compliance) | If local qwen3.5/gpt-oss field-F1 within 2 points of Haiku and zero hallucinated rules, go local |
| T6 Titles/captions/hashtags | Claude Sonnet 5.5 | Opus for flagship clips; local qwen3.5:9b for bulk variants | Template + banned-word lint (deterministic checks on top) | Creative quality is visible to audiences; cheap per clip | Blind win-rate: if local >= 45% vs Sonnet, use local for bulk and Sonnet for finalists |
| T7 Vision QA on frames | Local qwen3.5:9b (first pass on all frames) | Sonnet/Opus on flagged or uncertain frames; qwen3.6/gemma4 if tested better | Deterministic checks: crop bounds vs face detector, caption bounding box inside safe area, contrast ratio, OCR-based legibility check | Deterministic geometry/contrast checks catch most layout faults exactly; VLM only for subjective issues | If local recall on seeded defects < 90% or false-alarm rate high, escalate to Claude vision on sampled frames (cost: per image roughly a few thousand tokens, UNKNOWN exact) |
| Dedupe / topic clustering | Embeddings (embeddinggemma or qwen3-embedding:0.6b) + cosine threshold | none | String similarity / n-gram overlap | Cheap and sufficient | If near-dupes are missed on gold, add LLM check |
| Final approval | Human | none | none | Brand, legal and platform risk | n/a |

Where deterministic beats any LLM: word-index/timestamp validation and snapping, duration and overlap constraints, FFmpeg command generation from a validated plan, caption geometry/contrast/safe-area checks, banned-word and length linting, dedupe by transcript overlap, schema validation, idempotent job control.

Local-first position stated honestly: with Claude at about $0.004-0.08 per episode for Haiku/Sonnet selection passes, the case for local is privacy, volume, offline operation and optionality, not cost. The expected local wins are T2, T7 first pass, bulk T6 variants, T5 if tests pass.

---

## 10. Unknowns
- Actual tok/s (prompt processing and generation) for the three target models on this laptop under Ollama 0.40.21, with and without KV q8_0 and with long context.
- Whether Ollama 0.40.21 uses expert-aware offload for MoE models, and which engine each model uses.
- Exact prompt-truncation behavior in 0.40.21 (error vs warn-and-truncate).
- How grammar-constrained `format` interacts with thinking for gpt-oss and qwen3.5 in 0.40.21; whether gpt-oss Harmony schema issues are fixed.
- Ollama version that added the Anthropic-compatible endpoint.
- Minimum cacheable prompt length for Claude 5.5 models (does a 3K rubric cache?); real token counts with the new tokenizer.
- Vision token cost per frame for Claude and qwen3.5; Qwen3.5-9B accuracy on caption legibility/crop faults.
- Consumer Terms text on automated access; subscription numeric limits; amount of Max monthly API credits; end of the Agent SDK change pause.
- LiteLLM, Instructor, PydanticAI, DSPy licenses and promptfoo post-acquisition status not verified at source.
- Official adopter list for the Agent Skills spec.
- Qwen3.6/gemma4 real-world speed on this hardware and their long-context judgment quality.

---

## 11. Sources
Official docs and local commands:
- Ollama context length: https://docs.ollama.com/context-length
- Ollama FAQ (env vars): https://docs.ollama.com/faq
- Ollama structured outputs: https://docs.ollama.com/capabilities/structured-outputs
- Ollama thinking: https://docs.ollama.com/capabilities/thinking
- Ollama Claude Code integration: https://docs.ollama.com/integrations/claude-code
- Ollama Anthropic compatibility: https://docs.ollama.com/api/anthropic-compatibility
- Ollama library pages: https://ollama.com/library/qwen3.5, https://ollama.com/library/qwen3.6, https://ollama.com/library/gemma4, https://ollama.com/library/gpt-oss, https://ollama.com/search?c=embedding
- Anthropic pricing: https://platform.claude.com/docs/en/about-claude/pricing
- Agent SDK with Claude plan: https://support.claude.com/en/articles/15036540-use-the-claude-agent-sdk-with-your-claude-plan
- Claude Code legal and compliance: https://code.claude.com/docs/en/legal-and-compliance
- Agent Skills spec: https://agentskills.io/specification
- n8n Sustainable Use License text: https://raw.githubusercontent.com/n8n-io/n8n/master/LICENSE.md
- PydanticAI Ollama: https://pydantic.dev/docs/ai/models/ollama/
- Local commands (2026-12-11): `ollama --version` (0.40.21), `ollama show qwen3.5:9b|gpt-oss:20b|qwen3-coder:30b --verbose`, `nvidia-smi`.

Secondary/community (lower confidence):
- gpt-oss-20b 8 GB offload guide: https://aliteq.com/gpt-oss-20b-8gb-12gb-gpu-moe-offload
- gpt-oss structured output issues: https://www.glukhov.org/llm-performance/ollama/ollama-gpt-oss-structured-output-issues/
- n-cpu-moe on 8 GB laptop: https://windowsforum.com/news/llama-cpp-n-cpu-moe-run-qwen3-35b-faster-on-8gb-rtx-laptop-gpus.449607/
- 8 GB model roundup: https://pinggy.io/amp/blog/small_llms_that_fit_in_8gb_memory/
- Calculator estimates: https://willitrunai.com/can-run/qwen-3-30b-a3b-on-rtx-5060-8gb, https://modelfit.io/can-i-run/gpt-oss-20b-on-rtx-4060/
- Ollama silent truncation: https://runaihome.com/blog/ollama-truncating-input-prompt-num-ctx-fix-2026/, https://github.com/orgs/infiniflow/discussions/10500
- Qwen3.5-9B benchmarks: https://huggingface.co/QWEN/Qwen3.5-9B, https://benchmarking.nanonets.com/models/qwen3-5-9b
- Agent Skills adoption: https://simonwillison.net/2025/dec/19/agent-skills, https://thenextweb.com/news/openai-agent-plugins-open-standard-skills-mcp, https://www.noqta.tn/en/news/skill-md-open-standard-30-ai-coding-tools-adoption-2026
- LiteLLM compromise: https://snyk.io/articles/poisoned-security-scanner-backdooring-litellm, https://bleepingcomputer.com/news/security/litellm-release-pipeline-hacked-to-distribute-info-stealer-malware
