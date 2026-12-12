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
  sending when the worst-case cost would pass the cap). 23 unit tests for the client and monitor, no network.
- **Token estimator:** my `chars/3` estimate over-counts by ~37% (9,176 real vs 12,575 estimated for the same
  prompt). It is a conservative guard, not a measurement; real counts come back in `prompt_eval_count`.
- **Spending guard verification:** unit tests show (a) a call whose estimate would exceed the cap raises
  `BudgetExceeded` and makes **no request**; (b) the ledger persists across instances; (c) an unpriced model is
  refused; (d) a missing key raises a clear error. No paid call was made in this session.

## GPT-OSS 20B selection: smoke tests (5:37 episode, 11 candidates)
| | Arm C (basic prompt) | Arm D (skill pack) |
|---|---|---|
| Valid output on first attempt | yes (after the contract fixes below) | yes |
| Wall time | 39 s | 120 s |
| Tokens in / out | 3,070 / 592 | 4,563 / 3,312 |
| Generation speed | ~35 tok/s | ~34 tok/s |
| Placement | 41% in VRAM, rest on CPU | same |
| Peak VRAM / RAM / GPU temp | 6.1 GB / 21.2 GB / 75 C | 6.1 GB / 21.2 GB / **87 C** |
- Cold model load 14-46 s (13-14 GB from disk). Prompt processing 1,400 tok/s warm (116 tok/s on the very first call,
  which includes warm-up).
- Gates: D failed candidates 1 and 3 with the right code (G1, dangling opener) but passed #5 ("And that's why...")
  and #6 ("But first..."), which the deterministic gate flags. The deterministic flags and the verbatim-quote check
  are now recorded for every run (cross-checks only; they never change picks).

### Findings that changed the design (systematic debugging, raw outputs saved)
1. **The first contract failed 3/3 for arm D.** (a) The model ignored the "OVERLAPS WITH" hints; overlap is a
   combinatorial constraint, so code now handles it. (b) With the JSON schema's `minItems` forcing one verdict per
   candidate, the model padded the list with repeated ids (`[2,4,9,5,10,2,4,9,5,10,2]`): the schema enforces count,
   not uniqueness. Fix: the model **ranks k+3, code keeps the top k that share no footage** (identical for every arm,
   including random), verdicts are only required for picks, duplicates tolerated.
2. **Ordering anchoring (position bias) is real.** With Clipsmith's score-ordered ids, k=30 *and* k=60 both returned
   exactly `[1,2,3,4,5]`. After presenting candidates **chronologically with neutral ids**, the picks were completely
   different (`[28,25,19,27,16]` and `[14,42,41,51,21]`). The earlier picks were an artifact. Without this fix the
   benchmark would have compared "heuristic rank" rather than model judgment.
3. **Silent clip loss.** Clipsmith's render drops moments that overlap *or sit within ~1 s*; my 30%-overlap rule let
   arms lose clips unequally. The clash rule now matches (2 s margin); **pool arms** (A, C, D, E) now render exactly the clips
   they picked. External arms (B, F) were corrected in the review fix pass: same length limits, clash filter, explicit shortfall.
4. Evidence-quote accuracy varied: 60/60, 60/60, 48/48 and then 48/60 (80%) verbatim across runs, so hallucinated
   quotes are a measurable, recurring failure (recorded per run).

## Long-transcript handling (131-minute public-domain press conference; labeled long-form fixture, not a podcast)
| Step | Result |
|---|---|
| Prepare (transcribe + speakers + signals) | **441 s** total: transcription 140 s (**~56x realtime**), speakers 83 s, signals ~220 s (scene cuts 142 s); 13,675 words; Clipsmith found only 2 speakers (a many-speaker Q&A) |
| Peak during prepare | VRAM 2.37 GB, RAM 16.0 GB (idle 11.9), GPU 83 C |
| Candidate pool scaling (`candidates --k`) | pool = k up to 120 (~340 estimated tokens per candidate): k=30 -> ~9.2K real tokens, k=60 -> ~18K, k=120 -> ~35K (my estimator over-counts ~37%); pool footage 21 / 43 / 86 min of 131 |
| gpt-oss + skill pack, k=30 single call | **105-112 s**, valid, 9,176 prompt tokens, `num_ctx` 32,768 |
| k=60 staged (2 screening batches of 30 + final) | **151-259 s**; one run needed a retry on the final call |
| k=120 staged (4 batches + final) | **281 s**, valid |
| Memory at `num_ctx` 32,768 | **62% CPU / 38% GPU** split; peak VRAM 6.1 GB, RAM ~21-22 GB; nothing swapped or crashed; no truncation (guard active) |
- **Conclusion (this fixture only):** a 2-hour episode through arm D takes **under 5 minutes** locally, far inside the
  30-minute threshold (B6). Chunking/staging is only needed above k~30 (prompt size), not for the transcript itself,
  because candidates carry their own text and context rather than the whole transcript.
- **Staged-selection defect found and fixed:** when few candidates passed the screening gates, the final round saw only
  `k` finalists and had no choice; finalists are now topped up to the batch size with the best failing candidates.
- **Caveat:** these timings measure model speed, not quality; and selection consistency across repeated runs of the
  same prompt was **not** measured (single run per setting).

## Local models as evaluators (seeded-defect tests; advisory only)
Method: defects are injected into known-clean inputs, so ground truth is known by construction; models see **only** the
clip transcript (text) or **one still frame** (vision: no audio, no motion, no other frames, 2,178 prompt tokens per
frame incl. the image). Scripts: `scripts/run_evaluators.py`, `scripts/make_vision_fixtures.py`; raw outputs in `runs/eval/`.

**Transcript evaluator** (9 hand-screened clean passages from a prepared speech x 6 conditions = 54 items).
A first run used unscreened press-conference windows as "clean" and both models rejected 100% of them; that fixture was
**invalid** (the windows really were mid-conversation and incomplete) and was discarded (`INVALID_*.json`), not scored.
| | gpt-oss:20b (think low) | qwen3.5:9b (think off) |
|---|---|---|
| Valid JSON | 54/54, 0 retries | 54/54, 0 retries |
| Detects injected defects (flagged reject) | incomplete start 100%, incomplete end 89%, weak opening 100%, sponsor 100%, missing context 100% | 100% on all five |
| **False-reject rate on clean passages** | **22%** (2/9) | **67%** (6/9) |
| Names the right problem code | 78-100% | 100% except `missing_context` **22%** |
| Time per item / placement | 6.8 s; 43% in VRAM | 3.3 s; 85% in VRAM |
- **Reading:** gpt-oss is a usable *advisory* screen for obvious defects; qwen3.5:9b is trigger-happy (rejects most clean
  clips) and must not gate anything on its own. Limits: n=9 clean items, one speaker, blatant synthetic defects,
  so this shows a floor, not real-world accuracy.

**Vision evaluator** (qwen3.5:9b; 30 frames = 6 base frames x clean + 4 seeded defects; ground truth verified by eye):
| Condition | Result |
|---|---|
| Clean frames | **0 false alarms** (6/6 correct) |
| Caption covering the face | **6/6 caught** |
| Caption running off the frame edge | **6/6 caught** |
| Face half cropped out of frame | **1/6** caught |
| Near-invisible (low-contrast) caption | **0/6** caught |
- 5.6 s per frame; peak VRAM 6.3 GB. **Conclusion:** vision is useful for caption placement faults only; face-in-frame and
  caption contrast must be checked **deterministically** (YuNet on output frames, measured contrast). It also cannot see
  motion jitter, audio, sync or timing.

## Multi-speaker and wide-shot editing (Clipsmith defaults + config; no custom tracking)
| Fixture | Result |
|---|---|
| **Two-person panel** (public domain, 20 min, 1280x720, 6 clips, 161 s end to end) | Faces tracked in 100% of frames in all 6 clips; up to 5 speaker switches per clip; **two-shot stacked layout** (guest on top, host below) during back-and-forth, then back to single-speaker framing; stable, no jitter; QA clean |
| NASA astronaut downlink (23 min; one person on camera, questioners audio-only) | Tracks a *floating, moving* subject in 91-100% of frames; "4 speakers" detected from audio but only 1 face (not a two-person visual test) |
| Obama address medium/wide shot | **Blur fallback ("faces in only 0% of frames")**: traced to a **source-file bug, not the detector**: see next |
- **Source guard (important finding):** OpenCV reads some WebM files with **fps = 1000** and seeks to the wrong time
  (asked for 100 s, landed at 258.8 s; some seeks fail). Clipsmith's face sampling then looks at the wrong moments or none,
  so framing can silently be wrong. Only 1 of the 5 test sources was affected, but campaign downloads may be WebM.
  Fix (test-first, mutation-checked): `clipcore.source.needs_normalization` + `tools/probe_source.py`; the batch runner
  probes each source and re-encodes affected ones once to constant-frame-rate H.264 MP4 (~16 s for a 5-minute file).
  Verified: after normalization faces were found in 16/16 samples of the previously failing window.
- Caption placement in the two-shot layout falls across the lower panel (legible, but not ideal); no tuning attempted.
- Not tested: more than two people in one wide shot, split-screen gameplay layouts, active-speaker tracking when the
  speaker is off camera (the NASA case), or custom detectors. These are out of scope for this phase.

## Video quality changes
- **Loudness:** cannot be reached by configuration (`LOUDNESS_TARGET` is a hard-coded constant). The override layer sets
  -14 and measured output went from **-17.3..-17.9** to **-16.4..-17.0 LUFS** (peak -1.4 dBFS): the true-peak ceiling
  (`TP=-1.5`, also hard-coded) limits speech with ~15 LU peak-to-loudness. Reaching -14 needs compression/limiting and an
  upstream patch. **Recommendation:** accept about -16.5 LUFS (YouTube does not boost quiet audio; TikTok/Reels
  behavior unverified) or approve a limiter step later.
- **Zoom/crop:** `zoom_punch: "off"` removes punch-ins (quote it: bare `off` parses as YAML false); Clipsmith's per-clip
  `variation` jitter is **off** in both configs. Head size in close-ups is the source framing under a full-height 9:16 crop,
  not an editing choice; no config exists to loosen it.
- **Overlays:** disclosure + headline verified on a rendered frame (disclosure top-left in the safe area, headline below
  it, both gone after 3 s). Benchmark config has both **off**, so no hook text can confound selection.
- **Encode:** `crf 18 preset slow` costs ~15 s per 45 s clip (CPU), within the 2 min bar.

## Benchmark tooling readiness
- **Pipeline:** `python -m clipcore.e1_run` ran **11 of 11 jobs unattended in ~7.3 min** on the 5:37 episode (arms A, C, D and
  mock-E): prepare, candidates, random, gpt-oss basic, gpt-oss + skill pack, unload, mock premium, 4 renders in isolated
  per-arm directories; re-running skips everything (resume), the lock is released, failures are logged and don't stop the
  batch, `BudgetExceeded` stops only remaining paid jobs. Machine minutes per job in `runs/<root>/machine_log.csv`.
- **Arm E is the deterministic mock** (`mock_premium`): it exercises the pipeline but has no editorial judgment. **Real
  Sonnet results do not exist yet** (needs the owner's key and budget); mock output must never be reported as Sonnet's.
- **Rating tools:** blind single-clip and side-by-side pages work from `file://` in Edge: videos play, ratings/choices are
  captured and exported with the session id, **a second rater in the same browser sees nothing from the first, and a returning
  rater gets their own answers back** (`scripts/browser_check.js`, re-run after the review fix below).
- **Statistics:** see docs/09-benchmarking-strategy.md "Power and episode count": 3 episodes = pilot only; 6 episodes ~67%
  power for a 1-point gap. Owner decision D14.
- **Tests:** 173 unit tests pass (stdlib only, no network); Clipsmith's own suite + 8 local tests: 418 pass.

## Independent code review and fix pass (fresh Opus reviewer, whole branch `35bb227..60b0700`)
Verdict: **ready with fixes**. Strengths it confirmed: selection fairness (neutral ids, shared rule, neutral titles), clustered
statistics (its own null simulation gave a 1.0-1.7% one-sided false-positive rate at 6-8 episodes, i.e. conservative),
spending guard, tracker robustness, subprocess/secret handling, the Clipsmith patch.
| # | Finding | Grade | Outcome |
|---|---|---|---|
| 1 | Rating pages shared browser storage between sessions and raters (a second rater saw the first rater's answers and exported them under their own name); my browser test could not have caught it | Critical | **Fixed**: storage keyed by session id + rater name; name required before the first clip; export filtered to this session's ids and stamped with the session id; scoring rejects other-session, unnamed and duplicate raters; pair ids must be neutral ASCII. Verified in Edge |
| 2 | Truncation guards incomplete (output budget ignored in the preflight; `done_reason: length` unchecked; CLI default context too small) | Important | **Fixed**: preflight counts `max_output`; `OutputTruncated` raised on `length`; CLI default `num_ctx` 32,768. Known residual: when Ollama reuses a cached prompt prefix, `prompt_eval_count` can be small, so that particular signal can under-report |
| 3 | A failed local arm was logged as success and never retried; model left loaded after an exception; nothing unloaded before transcription | Important | **Fixed**: failed selection raises; unload is in `finally`; loaded models are unloaded before prepare and render |
| 4 | Spending cap was per run directory; a timed-out paid call was not recorded | Important | **Fixed**: one project-wide ledger (`runs/llm_ledger.csv`); timeout/connection failure on a paid call records the worst-case estimate |
| 5 | Gates diverged from docs/10 section 8 (G2b cohort; 80% received check; payout by day 35; partial clawbacks) | Important | **Fixed**: `g2b_metrics`/`g2b_decision` (cohort days 15-28, GO bands downgraded unless >= 80% of approved money is received); first payout after day 35 = NO-GO; new `clawback_usd` column |
| 6 | External arms (B/F) did not follow the pool arms' mechanics | Important | **Fixed**: `build_external_moments` applies the episode's length limits, drops clashes, lists every skipped snippet and reports shortfall |
Deferred minors (not fixed this pass; listed in the final message): episodes missing an arm are silently excluded from a comparison;
pair-mode preferences are bootstrapped without episode clustering; screening verdicts not required for every candidate; string
`score_1_10` raises a raw `TypeError`; `bool("false")` is True; a `BudgetExceeded` stop counts toward the retry cap; Excel's default
cp1252 CSV raises a raw decode error; `ops report` default machine-log path differs from `e1_run`'s; disclosure position comment vs
clamp; `extract_json_object` returns the first dict found; an unanswered yes/no checkbox is recorded as "no".

## Pilot preparation (2026-12-12, Sonnet 5.5 session)

Details, tables and caveats: [16-pilot-readiness.md](16-pilot-readiness.md) (reliability, integrity, hardware, spend),
[15-campaign-survey-2026-12-12.md](15-campaign-survey-2026-12-12.md) (24 campaigns reviewed; niche gate **fails**),
[17-owner-actions-and-brand.md](17-owner-actions-and-brand.md) (owner steps, brand shortlist).

- **Repeatability (VERIFIED):** same input and settings, three runs: identical picks (Jaccard 1.0).
- **Order sensitivity (VERIFIED, one pool, 131-min fixture):** large; chrono vs reversed picks share nothing; picks
  concentrate at the top of the list. Fixed by order-balanced voting (ADR-021), which improves but does not
  stabilise (two 3-order votes: 0.25). Default raised to 5 orders; 5-order stability unmeasured.
- **Defect found and fixed:** the blind-rating answer key sat inside the folder given to raters. It is now written
  beside it; tests assert the rater folder contains no JSON.
- **Mock arm safety:** mock Sonnet is labelled in build output and in the key, and every comparison including it is
  marked INVALID in the score report.
- **Shortage reporting:** `e1_rate build` prints picks/k per arm and episode and stores it in the key.
- **Hardware monitoring:** per-job JSONL with temperature, throttle reasons, driver slowdown counters, CPU, RAM, VRAM.
  GPU driver target 87 °C; hardware thermal slowdown counter 0; peak 79 °C in these runs.
- **Tests:** 231 project tests pass (was 195).
- **Not established:** any creative effectiveness or commercial viability.

## Candidate-order investigation (2026-12-12)
No-cost comparison of single-order, 5-order voting, independent and independent+review selection on one engineering fixture: see [16-pilot-readiness.md](16-pilot-readiness.md) §3b. No method was clearly more stable; 5-order voting stays the pilot default. Engineering fixture only; says nothing about quality or representative podcasts.
