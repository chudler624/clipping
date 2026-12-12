# 09 — Results log

> Execution evidence only. Every figure below was measured in the session that wrote it; sources are named.
> Planning-phase claims stay in docs 01–14.

## Spike (Plan Task 1), 2026-12-11, Sonnet 5.5

**Verdict: PASS** against the plan's Task 1 criteria.
**Elapsed:** 11 minutes of wall-clock by the system clock (21:32:02 → 21:43:09, includes the one allowed retry, the write-up and the owner checklist) against the 4 h cap.

### Evidence summary

| Plan step | Result | Evidence |
|---|---|---|
| 1. Review | **Pass.** Pinned commit `9712f306bd5043c1e3b11aa0be9a339356859434` verified by `git rev-parse`. Only endpoints: Hugging Face (commit- and SHA-256-pinned), OpenCV Zoo, user-configured LLM base URLs. Model licenses: WeSpeaker ResNet34, MiniLM and CED-tiny all Apache-2.0 per Hugging Face metadata; Whisper large-v3-turbo conversion (`mobiuslabsgmbh/faster-whisper-large-v3-turbo`) MIT. Plugin manifests are metadata only. `setup_env.py` **not run** | `curl` on the HF API; greps in `C:\dev\clipsmith` |
| 2. Environment | **Pass.** `uv` 0.13.14 from the official GitHub release, SHA-256 matched the published `.sha256`. Python 3.12.16 venv. `scripts/requirements.lock` installed cleanly | `sha256sum`; `uv pip list` |
| 3. Test suite | **Pass: 410 passed, 1 skipped** in ~13 s. The skip is `test_regressions.py:65`, a read-only-folder test that can't apply on Windows | `pytest -q -rs`, log `C:\dev\clipsmith-spike-notes\pytest1.log` |
| 4. GPU transcription | **Pass after the one allowed retry.** 60 s sample, `large-v3-turbo`, float16 on CUDA, 15 segments, 180 words with per-word timestamps, English, accurate text | `step4b.log`; `transcript.json` |
| 5. End-to-end | **Pass.** 5:37 video, heuristic mode, 4 clips rendered, Clipsmith QA "all 4 clips passed" | `step5.log`; `qa.json`; independent `ffprobe`/`ebur128` checks below |
| `render --moments` / `candidates` | Both work. Field names recorded below | `render_test.log`, `candidates.json` |

### The one failure and its workaround (systematic-debugging)
- **Symptom:** `RuntimeError: Library cublas64_12.dll is not found or cannot be loaded` during the first encode.
- **Root cause:** CTranslate2 4.9.1 needs the CUDA 12 cuBLAS/cuDNN DLLs. The machine has only the driver's CUDA 13 runtime. The model had already downloaded and loaded, so only the runtime was missing.
- **Fix (D5-approved, one retry):** installed `nvidia-cublas-cu12 12.9.2.10`, `nvidia-cudnn-cu12 9.29.0.40` and its dependency `nvidia-cuda-nvrtc-cu12 12.9.86` into the isolated venv. The spike runner prepends their `bin` directories to `PATH` at process start. **A real deployment must do the same** (a launcher or PATH entry).
- **Result:** works on the RTX 5070 (Blackwell) in float16. The planned INT8-on-sm_120 problem never arose because float16 is the default.

### Installed software (isolated; nothing global)
Python 3.12.16 (uv-managed) · uv 0.13.14 · faster-whisper 1.2.1 · ctranslate2 4.9.1 · onnxruntime 1.32.0 · opencv-python-headless 4.14.0.94 · numpy 2.5.5 · av 19.0.2 · yt-dlp 2026.11.23 · huggingface-hub 2.5.0 · requests 2.34.2 · PyYAML 6.0.4 · pytest 9.2.0 · ruff 0.17.6 · nvidia-cublas-cu12 12.9.2.10 · nvidia-cudnn-cu12 9.29.0.40 · nvidia-cuda-nvrtc-cu12 12.9.86. GPU driver 610.91. FFmpeg 9.1 (existing).

### Machine changes (complete list)

| Location | What | Size |
|---|---|---|
| `C:\dev\clipsmith` | Clipsmith clone, branch `clipping-biz` at `9712f306`, **no local patches** (`git status` clean) | with `.venv` 2.4 GB |
| `C:\dev\tools\uv` (+ `uv-download`) | `uv` 0.13.14, **not on any global PATH** | 49 MB |
| `%APPDATA%\uv\python`, `%LOCALAPPDATA%\uv` | uv's Python 3.12.16 build and package cache | 2.4 GB |
| `C:\Users\chudl\.cache\huggingface` | Whisper large-v3-turbo (faster-whisper format) | 1.6 GB |
| `C:\dev\spike-run\home` | Clipsmith data folder (`AI_CLIPPER_HOME`): speaker, embedding, audio-event and face models | 55 MB |
| `C:\dev\spike-media` | Two public-domain test videos (below) | 248 MB |
| `C:\dev\spike-run`, `C:\dev\clipsmith-spike-notes` | Outputs, logs, my monitor and runner scripts | small |

No global config, PATH, registry or Ollama changes. No purchases, accounts, API calls or posting.

### Test footage (spike only; never for publishing)
President Obama's weekly addresses from Wikimedia Commons, marked **Public domain** (US government works): `2013-09-28 ... HD.webm` (5:37, 1080p) and `2016-03-12 ....webm` (3:09). SHA-1 of both downloads matched Commons. These are talking-head test material, not campaign footage. The real E1 episodes must come from joined campaigns.

### Performance (measured; monitor samples at 1 Hz)

| Run | Wall-clock | Peak VRAM | Peak GPU util | Peak GPU temp / power | RAM used (idle → peak) |
|---|---|---|---|---|---|
| 60 s transcription (cold model load included) | 23 s total; transcribe step 19 s | 2,270 MiB | 71% | 62 °C / 69 W | 14.9 → 16.0 GB |
| 5:37 end-to-end (transcribe + speakers + signals + 4 renders + QA) | **67 s** | 2,368 MiB | 100% | 66 °C / 82 W | 14.3 → 16.2 GB |
| `candidates` (11 for a 5:37 video) | < 1 s | - | - | - | - |
| 2-clip re-render via `--moments` | 19 s | - | - | - | - |

- **Transcription:** 5:37 of audio in **10 s** (~34× realtime) with warm model. The 60 s run's 19 s is dominated by model load. This is **faster than the 20–40× assumption** and VRAM is only ~2.3 GB.
- **Rendering:** 7–10 s per 45–54 s clip (libx264 CRF 20, `veryfast`, CPU), well within the ≤ 2 min/clip bar.
- **Extrapolation (INFERRED, not measured):** a 1-hour episode ≈ 2 min transcription + ~1 min speakers/signals + ~10 clips × 10 s render ≈ **5–8 min of machine time**, before any LLM selection.
- Memory headroom: ~17 GB free at idle, so sequential 13–18 GB local models still fit alongside. Not tested together.
- Ollama had **no model loaded** during all runs (`ollama ps` empty), so no GPU contention was tested.

### Output quality (independent checks, not Clipsmith's own QA)
Examples: `C:\dev\spike-run\examples\heuristic_4clips\` (4 clips + `.srt`) and `...\blur_fallback\`.
- **Format (ffprobe):** all four: H.264 High, yuv420p, **1080×1920**, 30 fps, AAC 48 kHz stereo, 45–54 s, 3.4–4.1 Mbps.
- **Loudness (ebur128):** **−17.3 to −17.9 LUFS**, peak −1.3 to −1.4 dBFS. Clipsmith's default target is −16 LUFS (±3), so it passes its own QA, but it is **not our −14 LUFS spec**. A config change is needed if we keep −14.
- **Visual (contact sheets inspected):** single speaker tracked in 100% of frames in three clips; face centered and large; bold white captions with yellow keyword highlights sitting below the face; word-level pops; no overlap with the face. Looks like a competent short, not a template-ugly one.
- **Observed weaknesses:**
  1. **Wide shots fall back to blur-fit.** Clip 2 of the hand-made test (3:19–4:00) had the speaker at ~7% of frame width; YuNet found no face ("faces in only 0% of frames -> blur fallback"). Result: a small letterboxed speaker over a blurred copy of the same video, which looks noticeably weaker. Podcasts with wide two-shots will hit this.
  2. **Tight crops.** Single-face HD sources produce very large heads; with 4–5 "punch-ins" per clip it is on the aggressive side. The plan's "restrained" templates will need `zoom_punch` tuning.
  3. **Heuristic mode picks:** clip 2 starts mid-sentence ("The President and the President of the …"). Expected from a no-LLM heuristic, and exactly what the benchmark's selection arms must beat.
  4. **No headline/hook text** in heuristic mode (it is LLM-provided), so framing (benchmark E2b) can't be tested until Task 3.

### Field names recorded (needed by Tasks 3 and 6)
- **`candidates.json`:** top keys `version, k, min_seconds, max_seconds, topic_method, candidates`. Each candidate: `id, start, end, duration, score, raw, fired, features, text, sentences[{t,text}], context_before, context_after`. **Pool size scales with video length and is capped by `--k`:** 11 candidates for 5:37 at `--k 30` (≈ 2/min).
- **`moments.json`:** a JSON **list** of objects with `start, end, title` required in practice (a hand-written file with only those three keys rendered fine); heuristic output adds `score, reason, captions`. Optional LLM fields per Clipsmith's prompt: `headline`, `segments` (up to 3 joined `[start,end]` pairs), `cold_open`.
- **`transcript.json`:** `{model, backend, language, offset, duration, segments[{start,end,text,words[{start,end,word,p}]}]}`.
- **Config:** `./clipper.yaml` in the working directory overrides `config.default.yaml`. Defaults of note: `video.encoder: libx264`, `crf: 20`, `preset: veryfast`; `qa.loudness_target: -16`; `ai.provider: heuristic`; `cold_open: off`.
- **Behavior that affects Task 6:** `render <folder> --moments X` **replaces the contents of `<folder>\clips`** (the first four clips vanished when I rendered two test moments). The benchmark must render each arm into a separate working copy of the prepared folder.
- **Launcher:** `clipper_cli.py` refuses to run outside its own `%LOCALAPPDATA%\ai-clipper\venv` (it expects `setup_env.py`). The spike used a 10-line runner (`C:\dev\clipsmith-spike-notes\run_clipper.py`) that imports `clipper.cli.main` directly. This should be kept (and committed into `clipcore` tooling) rather than patching the fork.

### Security and licensing notes
- `scripts/requirements.lock` has **no hashes**; `requirements.txt` is unpinned (`>=`). I installed the lock, then three unpinned NVIDIA wheels (versions above, now recorded). Pin and hash before any unattended deployment.
- Model downloads happen on first use from Hugging Face without authentication; the three auxiliary models are commit- and SHA-pinned in the code. The Whisper model is fetched by faster-whisper by name (not hash-pinned by Clipsmith).
- NVIDIA cuBLAS/cuDNN wheels are under NVIDIA's proprietary redistributable license. Fine for local use; **flag if this ever ships to someone else.**
- No `shell=True`, `eval`, `exec`, telemetry or cookie use found in review; the spike made network calls only to GitHub, PyPI, Hugging Face and Wikimedia.
- The 1.6 GB Whisper cache sits in the user profile (default Hugging Face location), outside the project.

### What the spike did not test
Local LLM selection (Ollama), the Anthropic path, `qwen3.5` vision QA, headline/disclosure overlays, multi-speaker or two-shot layouts, a real campaign episode, long (≥ 1 h) sources, concurrency with Ollama on the GPU, and yt-dlp downloads. All are later tasks.

## Open items carried forward
- Loudness: set `qa.loudness_target`/normalization to our −14 LUFS spec or update the spec to −16 (decision for the owner after seeing the clips).
- Encode quality: `crf: 18`, `preset: slow` for finals per the plan.
- Wide-shot fallback: evaluate a larger YuNet input scale in Task 6's rendering config, or accept blur-fit.

---

# Implementation session results (Sonnet 5.5, Tasks 2-7), 2026-12-11

All numbers below were measured in this session on the RTX 5070 Laptop (8 GB), 32 GB RAM, Ollama 0.40.21. Test footage is
public domain (Wikimedia Commons, SHA-1 verified): see the fixtures table at the end. **Nothing here establishes
creative effectiveness or commercial viability**; it shows the pipeline runs and what it costs.

## Environment preserved
- `tools/clipper.py` is the project-local launcher: puts the pinned NVIDIA CUDA-12 DLL dirs on `PATH`, sets
  `AI_CLIPPER_HOME=runs/clipsmith-home`, applies tested module-constant overrides, calls Clipsmith's real CLI entry.
  `env/README.md` has the rebuild steps; `env/clipsmith-freeze.txt` and `env/nvidia-cuda12.txt` are the exact pins;
  `env/spike-reference-artifacts.sha256` hashes the spike outputs. Clipsmith has **one local patch** (disclosure
  overlay, `PATCHES.md`), 8 tests, 418 upstream+local tests pass.
- Lockfile integrity limitation documented: no hashes in `scripts/requirements.lock`.

## Local LLM client (`clipcore.llm`): what was measured
- Explicit `num_ctx` every call; truncation guard (`prompt_eval_count >= 0.98 * num_ctx`); pre-flight size check;
  timeouts; one bounded connection retry; load/unload; `ollama ps` CPU/GPU split; timing breakdown from Ollama's
  nanosecond fields; images for vision; app-level `Budget` guard with a persistent CSV ledger (refuses *before*
  sending when the worst-case cost would pass the cap). 62+ unit tests, no network.
- **Token estimator:** my `chars/3` estimate over-counts by ~37% (9,176 real vs 12,575 estimated for the same
  prompt). It is a conservative guard, not a measurement; real counts come back in `prompt_eval_count`.
- **Spending guard verification:** unit tests show (a) a call whose estimate would exceed the cap raises
  `BudgetExceeded` and makes **no request**; (b) the ledger persists across instances; (c) an unpriced model is
  refused; (d) a missing key raises a clear error. No paid call was made in this session.
