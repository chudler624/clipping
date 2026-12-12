# C - Repository & Commercial-Tool Due Diligence (AI clipping engines)

Date: 2026-12-11. Method: `gh api` read-only + shallow clones (read/grep only, nothing executed) of ai-clipper, AutoShorts, AlphaNovaClip, oneclip, openshorts; other repos inspected through `gh api` raw file reads. No installs, no accounts, no paid API calls.
Evidence tags: **[SRC path]** verified in source; **[README]** README-only; **[NF]** not found.
Caveat: the clones of clips-studio, FunClip, podcli, chopify, clippy, cutawan, SamurAI did not finish (slow disk); those were read file-by-file via the GitHub contents API, so depth is lower than for the first five (marked "partial").

## 1. Summary

- **Best single engine found: Mocdew/ai-clipper ("Clipsmith"), MIT, 5 stars but the most complete and best-engineered small codebase.** Pipeline is faster-whisper -> candidate shortlist + audio-event signals -> LLM judge (any OpenAI-compatible `base_url`, so Ollama works) -> YuNet face tracks + mouth-motion active speaker with smoothing, dead zone, max pan speed, two-shot stack -> one ffmpeg pass with ASS word-highlight captions, NVENC auto-detect. 31 test files, CI, pinned lockfile, 9.4k LOC of modules. [SRC scripts/clipper/*.py]
- **Risk of Clipsmith:** 98 of ~100 commits by one author, 5 stars, very young. It is a Claude-Code-plugin-first design (the host agent does the picking by default); standalone `--ai` mode exists via `judge_pick` [SRC select.py:927-1075]. Adopt-and-fork rather than depend on upstream.
- **Runner-up for Windows/Ollama: hajdu-patrik/clippy** (99 stars, license text is MIT though GitHub shows NOASSERTION): Windows-first, Qwen3-14B via Ollama, NVENC, ASS captions, voiceprint speaker labels, 175 py files, ~70 test files. Partial inspection; it is large and opinionated (own LLM modes, web UI, posting). Good reference/possible fork.
- **ColinGPT9/clips-studio** (858 stars, Apache-2.0, 786 commits, ~515 test-named files) is the most mature, but it is a full Windows desktop app (Gemma 4, TalkNet, YOLOv8 via `ultralytics` which is AGPL-3.0). Too heavy and AGPL-tainted to lift; useful design reference. Partial inspection.
- **OpenShorts (mutonby, 10.5k stars, MIT core)** is popular and feature-rich, MIT with a separate proprietary `cloud/` dir, supports `LLM_BASE_URL` for Ollama, NVENC, 179 test files; but app.py = 11,953 lines, main.py = 4,589 lines (monolith), hard dependency on `ultralytics` (AGPL) and mediapipe pins that already broke Docker builds (open issues). Reference only.
- **Rejected:** AlphaNovaClip (Rust+React; Deepgram/Gemini/OpenRouter default, committed binaries `yt-dlp.exe`, vosk DLLs, `yolo11n-seg.pt`; ultralytics; 0 Rust tests; 1 star), oneclip (hard dependency on a third-party "One" account + TypeSafe "Jev" scoring; no speaker-aware crop - listed on its own roadmap), SamurAI/Anil-matcha (default mode pushes users to paid MuAPI; local mode is a thin 2-file script with Haar crop + OpenAI/Gemini only), ShortGPT (stale since 2025-02), FunClip (Chinese/FunASR/Gradio, no 9:16 reframe or animated captions).
- **Build-vs-adopt:** No project is a drop-in "primary engine" for professional, audited output, but Clipsmith is close enough that the correct strategy is **fork-and-harden Clipsmith (ADAPT)** and replace/extend 2-3 modules, rather than writing from scratch. Compose-from-scratch would reimplement ~6k lines already tested (select/faces/render/captions).
- **Python 3.15 is a real risk** for everything above: no repo declares 3.15 support (CI tops out at 3.12-3.13; ctranslate2/faster-whisper/onnx/opencv wheel availability for 3.15 is unverified). Plan on a uv-managed 3.12 venv (a build-time decision, not done here). See Unknowns.
- **Commercial validation path is cheap:** Klap Basic $29/mo (month-to-month) or OpusClip Starter $15/mo, or Submagic $19/mo, for 2-4 weeks = ~$15-60 total, exportable watermark-free clips. APIs: OpusClip Video Editing API is Pro+ ($29), Vizard API on Creator+, Klap API pay-per-use ($0.44 input + $0.32/short + $0.48/export), Submagic API on all plans (10 min/mo).
- **License watch-list:** `ultralytics` (AGPL-3.0) is pulled by openshorts, clips-studio, AlphaNovaClip, opensource-clipping; `podcli` and `hotclip` are AGPL-3.0 themselves; InsightFace non-commercial weights were NOT found in the inspected code. Clipsmith uses YuNet (MIT) and faster-whisper (MIT) only.

## 2. Candidate verification (the user's 10)

| Repo | Exists | Stars | License | Last commit | Top level (abridged) | Note |
|---|---|---|---|---|---|---|
| Mocdew/ai-clipper | Yes (renamed "Clipsmith") | 5 | MIT | 2026-12-07 | scripts/clipper/, tests/, config.default.yaml, bench/, skills/, commands/, Dockerfile | 127 files; 34 open issues |
| shubhxtech/AutoShorts | Yes | 11 | MIT | 2026-10-25 | backend/autoshorts, frontend, macos, docker-compose.yml, tech-stack | Apple-Silicon-first; 78 commits, single author |
| Solacecash/AlphaNovaClip | Yes ("NovaClip", appears to be a copy of samolubukun/NovaClip, 24 stars) | 1 | MIT | 2026-09-01 | backend (Rust crates), frontend, src-tauri | 85 MB .git, committed binaries |
| janmm97/oneclip | Yes | 9 | MIT | 2026-12-07 | apps/web, packages/core, packages/remotion, python/transcribe.py, workers/ | TS monorepo; 60 commits |
| scrollmark/social-skills | Yes | 19 | MIT | 2026-12-09 | composer, packs, references, scripts, skills, src, tests, pyproject.toml, uv.lock | 427 files |
| haidrrrry/claude-remotion-skill | Yes | 1,761 | MIT | 2026-12-08 | examples, remotion-motion-graphics(.skill), scripts, demo.mp4 | 47 files |
| salomonMuriel/media-production-skills | Yes | 7 | MIT | 2026-11-02 | .claude-plugin, skills, CREDITS.md | 163 files |
| social-media-skills/clipping-agency-skill | Yes | 1 | MIT | 2026-11-17 (v1.0.0 initial) | skills, tests, gemini-extension.json | 131 files |
| social-media-skills/video-editing-skill | Yes | 43 | MIT | 2026-11-11 | skills, gemini-extension.json | 38 files |
| social-media-skills/video-to-shorts-skill | Yes | 5 | MIT | 2026-11-11 | skills, gemini-extension.json | 36 files |

None archived, none empty. Skill repos: content intentionally not reviewed here.

## 3. Discovered alternatives (searched by stars and recency)

| Repo | Stars | Last push | License | Considered serious? |
|---|---|---|---|---|
| mutonby/openshorts | 10,467 | 2026-12-10 | MIT (+ proprietary cloud/) | Yes (reference) |
| Anil-matcha/AI-Youtube-Shorts-Generator (SamurAIGPT) | 6,778 | 2026-12-11 | MIT | Checked, rejected |
| modelscope/FunClip | 6,694 | 2026-12-08 | MIT | Checked, reference |
| RayVentura/ShortGPT | 8,258 | 2025-02-10 | MIT | Stale, rejected |
| WyattBlue/auto-editor | 6,396 | 2026-12-08 | Unlicense | Utility (silence cut), not a clipper |
| ColinGPT9/clips-studio | 858 | 2026-12-11 | Apache-2.0 | Yes (reference) |
| NaufalRizqullah/opensource-clipping | 632 | 2026-12-11 | MIT | Yes (partial; reference) |
| xixihhhh/hotclip | 574 | 2026-12-07 | AGPL-3.0 | Chinese platforms, AGPL: skip |
| SamurAIGPT/Clip-Anything | 325 | 2026-07-21 | MIT | Prompt-clip API wrapper: skip |
| mehbul/chopify | 145 | 2026-11-21 | MIT | Yes (campaign brief feature; reference) |
| JeremySNR/cutawan | 108 | 2026-12-09 | MIT | Desktop (Electron/TS), cloud LLM required for picking |
| nmbrthirteen/podcli | 101 | 2026-12-05 | AGPL-3.0 | AGPL, uses Claude CLI; reference only |
| hajdu-patrik/clippy | 99 | 2026-12-09 | MIT text (GitHub: NOASSERTION) | Yes (runner-up) |
| fralapo/clippyme, kleZ799/clipmint, GrepCut/OpenClipper, ghost1412/shortsflow | 29-85 | 2026-10..12 | MIT | Small; not inspected (see Unknowns) |
| eddieoz/reels-clips-automator | 238 | 2023-09-23 | MIT | Stale, rejected |
| ClipsAI/clipsai | 831 | 2024-01-17 | MIT | Stale (no commits for ~3 years), rejected |

## 4. Per-repo deep dives

### 4.1 Mocdew/ai-clipper (Clipsmith) - ADAPT (primary base)
- Transcription: faster-whisper, GPU/CPU, model set in config; decodes samples itself to avoid a PyAV break [SRC transcribe.py:150-163, :220]. VERIFIED.
- Clip selection: candidate generator + audio-event signals (laughter/applause/loud/pitch/back-and-forth) [SRC signals.py, select.py `generate_candidates`], then `judge_pick` = rubric judging -> pairwise tie-breaks -> critic via OpenAI-compatible `/chat/completions` [SRC select.py:7-13, 1050-1075]. Providers groq/gemini/openai preset; `ai.base_url`+`ai.model` custom, no key required when provider not in preset, so **Ollama works** (config.default.yaml:381 `base_url`). Prompt includes hook/self-contained/length rules, snaps to word boundaries, up to 3 joined segments [SRC select.py SELECTION_RULES]. Also a no-AI heuristic mode and a Claude-Code-as-judge mode. Local models need a JSON-quality check (`parse_llm_json`).
- Reframing: YuNet via `cv2.FaceDetectorYN` (MIT model, SHA-256 checked), IoU tracks, active speaker from diarization + mouth motion, moving-average + dead zone + max pan speed, hard cut on far speaker change, two-shot stacked layout [SRC faces.py:1-17]; Haar fallback [SRC render.py:94-123].
- Captions: ASS (word-highlight, keyword colour, headline box) + SRT [SRC captions.py], burned via ffmpeg `subtitles=` filter in a single pass [SRC render.py:353]. Not remotion.
- Renderer: ffmpeg single pass; encoder probe `h264_nvenc`, qsv, amf on Windows [SRC render.py:46-72]; EBU R128 loudness [SRC render.py:557].
- Extras: filler/silence tightening, cold-open, zoom punch, QA module, analytics import, bench harness with labelled cases.
- Deps: yt-dlp, faster-whisper, opencv-python-headless<5, numpy, pyyaml, requests (light; no torch, no mediapipe) [SRC scripts/requirements.txt]; lockfile + `uv pip compile` setup script [SRC scripts/setup_env.py]. CI on Python 3.12.
- Tests: 31 files under tests/ plus bench [SRC tests/]. Quality: modular, docstrings explain why. Security: `subprocess` used with lists; no `shell=True`/`eval`/`exec` found by grep; model download checksum-pinned. Telemetry: none found. Cookies: yt-dlp options present (not audited in depth).
- Maintenance: last commit 2026-12-07; ~100 commits, 98 by owner; 34 open issues. Windows listed as supported. License MIT; README states "only clip videos you have permission to use ... clipping campaign (Whop Content Rewards...)", aligned with the user's use case.
- Gaps: no WhisperX-style forced alignment (uses whisper word timestamps), Haar/YuNet are not Remotion-grade visuals, host-agent coupling, tiny community.

### 4.2 shubhxtech/AutoShorts - REFERENCE ONLY
- Pipeline: mining (shortlist -> local LLM scoring -> refine -> creative/hooks) [SRC backend/autoshorts/mining/miner.py], active-speaker face framing (Apple Vision on mac, YuNet on Windows/Linux, Haar fallback) [SRC render/faces.py], six animated caption styles rendered with skia-python [SRC render/captions.py, text_skia.py], publishing to YouTube/Instagram, faceless studio, MCP server, FastAPI+DB+job queue.
- Transcription: mlx-whisper on Apple silicon, faster-whisper elsewhere [SRC understand/transcribe.py]. LLM: mlx-lm or any local OpenAI-compatible server incl. Ollama default `localhost:11434/v1` [SRC llm.py:4-5]. Cloud-LLM: not used (local-only design).
- Deps: torch, transformers, skia-python, scipy, google-api-python-client, optional pyannote/kokoro/diffusers [SRC backend/pyproject.toml]; `requires-python>=3.11`. Heavy, mac-first; Windows is a fallback path.
- Tests: 3 files only. 14.6k LOC, 78 commits single author, 11 stars. MIT.
- Value: caption style catalogue, miner prompts (backend/autoshorts/mining/prompts.py), `rights.py` (rights tracking idea).

### 4.3 Solacecash/AlphaNovaClip - REJECT
- Rust (Axum) + React + Tauri; Python sidecar `novaclip_reframe` using ultralytics YOLO11 + mediapipe [SRC backend/novaclip_reframe/novaclip_reframe/auto_reframe.py:19-31]. Transcription: Deepgram (default) or local Vosk [SRC transcribe.rs]. LLM: Gemini/OpenRouter (README badges). Captions: ASS [SRC caption.rs:212]. Ollama: [NF].
- 0 `#[test]` found. Committed binaries: `backend/yt-dlp.exe`, vosk DLLs, `yolo11n-seg.pt` (supply-chain smell, unreviewable). Copy of samolubukun/NovaClip; 1 star. Ultralytics = AGPL-3.0. MIT label on repo does not cover that dependency.

### 4.4 janmm97/oneclip - REJECT (reference for Remotion/ASS)
- Local faster-whisper [SRC python/transcribe.py, requirements.txt]; scoring **requires** TypeSafe "Jev" through the One CLI/account (README: "One is required"), ~34k tokens/video; edit-plan via OpenRouter/Claude Code/OpenCode; render via Remotion (default, ~107 s for a 46 s clip, Remotion company license for >3-person firms) or FFmpeg+ASS [SRC packages/core/src/render/ass.ts, ffmpeg-renderer.ts]. Face detection only to place captions (YuNet) [SRC vision/faces.ts]; speaker-aware cropping is on the roadmap (README), i.e. not implemented. Ollama: [NF]. 27 test files, 52 commits. Not suitable as engine; Remotion renderer is a possible later "premium captions" path.

### 4.5 mutonby/openshorts - REFERENCE ONLY
- Gemini default picker; `LLM_BASE_URL` for Ollama/LM Studio/vLLM, `LLM_SCORE_BATCH` [README]. faster-whisper large-v3-turbo or Parakeet; NVENC probe, auto CPU retry on CUDA OOM [README]. Reframe: scene detect + MediaPipe + YOLOv8 TRACK/GENERAL/SPLIT/SCREENCAST, `SmoothedCameraman` [SRC main.py:122-139], mouth-motion + audio active speaker [SRC active_speaker.py]. Captions burned in [SRC burned_subtitles.py].
- Deps pinned: torch 2.11, ultralytics 8.4.46 (AGPL), mediapipe 0.10.14 (issues report the pin vanished from PyPI and a migration to 1.3.0), transnetv2, google-genai, boto3 [SRC requirements.txt]. Windows only via Docker/WSL2 per README.
- Quality: app.py 11,953 lines + main.py 4,589 lines (monolith) but 179 test files; 3 active committers + bot. License: MIT core; `cloud/` is under a proprietary commercial license (NOTICE). Do not lift cloud/. Hosted SaaS is the maintainers' business, so expect upsell pressure.

### 4.6 hajdu-patrik/clippy - ADAPT/REFERENCE (partial)
- Faster-whisper large-v3 with pip cuBLAS/cuDNN (no CUDA toolkit) [SRC requirements-gpu.txt]; LLM backends: Ollama (Qwen3-14B Q6), OpenRouter/OpenAI-compatible, Claude/ChatGPT CLI, none [SRC clippy/llm.py]. ASS animated captions [SRC captions.py], NVENC presets [SRC render.py:90-107], Python compositing 1080x1920 frame-accurate [SRC render.py]. Voiceprint speaker grouping (WeSpeaker/MFCC) [SRC speakers.py]; Ollama vision for peaks [SRC vision.py]; burned-caption detection [SRC burned.py]; tournament ranking [SRC tournament.py]. Python 3.12; ~70 test files; ruff/precommit hooks; 182 commits by one person, 99 stars. MIT text in LICENSE.md. Larger and more tailored to streams/gaming; fork risk is higher than Clipsmith but fit with the RTX/Ollama setup is better. Not audited in depth.

### 4.7 ColinGPT9/clips-studio ("Clips Kitty") - REFERENCE (partial)
- Apache-2.0; Windows desktop; faster-whisper (cublas-cu12 pin explained), Gemma 4 via Ollama or OpenRouter, YOLOv8 pose + TalkNet active speaker (third_party/talknet license file), NVENC/AMF/QSV, 786 commits, many tests. Requires `ultralytics` (AGPL-3.0) [SRC requirements.txt], 16 GB RAM "not a suggestion" [SRC KNOWN-ISSUES.md]. The repo is ~1,700 files; extraction cost high. Useful for ideas: TalkNet-based active speaker, KNOWN-ISSUES style honesty.

### 4.8 NaufalRizqullah/opensource-clipping - REFERENCE (partial)
- Faster-whisper large-v3, providers: Gemini (default), NVIDIA NIM, vLLM, LiteLLM [SRC clipping/providers/]; MediaPipe BlazeFace or YOLOv8 [README]; pyannote diarization for split-screen/camera switch (HF token) [README]; modular `clipping/studio/` (render_split_screen, render_camera_switch, subtitles, typography). `numpy<2.0.0` and torch/ultralytics deps make Python 3.15 impossible without edits. Kaggle/Colab oriented; 46 test files; 271 commits by one author; MIT.

### 4.9 Others quickly
- **SamurAI Anil-matcha**: default mode proxies MuAPI (paid). Local mode: faster-whisper + OpenAI/Gemini picker + Haar face crop with smoothing 0.15 and OpenCV VideoWriter (mp4v, loses quality) [SRC shorts_generator/local/clipper.py]. 0 tests. REJECT.
- **FunClip**: Gradio, FunASR/Paraformer (strong for Chinese), moviepy==1.0.3, numpy==1.26.4 pins, LLM clipping through openai/g4f/dashscope; no 9:16 reframe, no animated captions [README, requirements.txt]. REFERENCE (CAM++ speaker ID only).
- **chopify**: Windows-first, faster-whisper + sherpa-onnx, local LLM optional (Ollama), ASS captions via ffmpeg, face tracking via YuNet (may download), split layout by fixed centers (no speaker ID), "campaign brief" rule extraction from reward platform briefs [README]. 35 test files, 137 commits, MIT. REFERENCE (campaign brief module idea is relevant to paid clipping campaigns).
- **podcli**: AGPL-3.0, Claude Code/Anthropic scoring, whisper.cpp, active speaker needs AssemblyAI (paid) or pyannote [README]. REFERENCE only (AGPL).
- **cutawan**: Electron/TS desktop, needs a cloud/OpenAI-compatible or Codex connection to find clips; on-device speaker detection [README]. REFERENCE.
- **auto-editor**: Nim, Unlicense; useful as a silence/dead-air cutter binary; not a clipper.

## 5. Commercial tools (official pages fetched 2026-12-11 unless noted)

| Tool | Free tier | Paid (monthly billing unless noted) | API | Notes |
|---|---|---|---|---|
| OpusClip (opus.pro/pricing) | $0; watermark, 3-day MP4 export, up to 1080p | Starter $15 (30-day export, no watermark), Pro $29 (no export limit), Business custom. Annual ~50% off per third parties (not on page) | Pro: Video Editing API, Scheduler API, MCP, Zapier (up to 300 credits/mo per Zapier note); Business adds CMS. Third-party sources disagree (some say Business only) | Credits per plan not published on page; commercial-use terms not stated on pricing page (read ToS) |
| Vizard (vizard.ai/pricing, docs.vizard.ai) | 60 credits/mo, 720p, 3-day storage, 60 min/1 GB upload | Creator/Business, 50% off yearly; exact prices not parseable from page (third parties: $14.50 annual / $29 monthly, Business ~$39) | API on Creator and Business, uses upload minutes; 600 min max video, 10 GB | Prices unverified |
| Klap (klap.app/pricing) | 1 trial video, no download | Basic $29 (100 clips), Pro $59 (300), Pro+ $189 (1000); yearly 50% off | Priced separately: $0.44/input video, $0.32/short, $0.48/export | Clip-count billing, not source minutes: cheapest per clip |
| Submagic (submagic.co/pricing) | none listed | Yearly-billed Starter $12 / Pro $23 / Business $41 (monthly rates $19/$39/$69 per third parties); long-video clipping limited to 5/15/37 per month, 3-hour sources | API on all plans: 10 min/mo (Starter/Pro), 100 min (Business); packs $0.10-0.23/min | Strong captions; weak for volume clipping |
| Munch (munchstudio.com/pricing) | none; 7-day trial | Essential $38 (500 repurposing min), Premium $60 (1,000 min) billed monthly per page ($456/$720 yearly) | Not on page | Third parties quote $49-$220; conflicting |
| Descript (descript.com/pricing) | 60 media min, 720p watermark | Hobbyist $24 (annual $16), Creator $35 ($24), Business $65 ($50) | "API and MCP" page, no pricing | Editor, not an auto-clipper |
| CapCut (capcut.com/pricing) | Yes, limited templates | Pro $19.99/mo or $179.99/yr; Ultra $79/mo | none | Manual editor; auto-reframe/ commercial terms not stated on page; ToS review needed |

Reputation (independent reviews): not verified in this pass; third-party aggregator pages were conflicting and not treated as evidence. ToS on commercial use of outputs: **not verified** for any vendor (pricing pages do not address it); read each ToS before relying on output for paid campaigns, in particular music/template licensing and AI-content labelling.

**Market-validation path:** yes. A 2-4 week validation using a commercial tool before building costs about:
- OpusClip Starter $15-30 (1-2 months) or Klap Basic $29-58 (clip-based billing, 100 clips/month), plus optionally Submagic $19 for caption quality comparison = **~$50-110 total**.
- It tests: whether campaign briefs accept the tool's output, how much manual editing remains, and a per-clip time/cost baseline. Caveat: output is template-bound; if campaigns require watermark-free, unique-looking clips, check each vendor's caption template for repetition and licensing.
- In parallel, set up a local Clipsmith run (zero cost) as a quality benchmark: this answers "is local good enough" with the same 3-5 episodes.

## 6. Comparison matrix

Code quality 1-5 is my judgment from source (structure, tests, pinning, security hygiene).

| Repo | Stars | Last commit | License | Transcription | Selection | Reframing | Captions | Renderer | Local LLM | Win/GPU fit (8 GB VRAM) | External deps | Quality | Verdict |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Mocdew/ai-clipper | 5 | 2026-12-07 | MIT | faster-whisper [SRC] | Candidates + audio signals + LLM rubric/pairwise/critic; OpenAI-compatible | YuNet tracks, mouth+diarize speaker, smooth, two-shot stack | ASS word highlight, burned | ffmpeg single pass, NVENC | Yes via `ai.base_url` (not tested) | Good: no torch; Win supported | yt-dlp; LLM optional | 4 | **ADAPT (primary base)** |
| hajdu-patrik/clippy | 99 | 2026-12-09 | MIT (text) | faster-whisper large-v3 | LLM rank + tournament, signals | face/virtual camera, voiceprint speakers | ASS animated | Python composite + NVENC | Yes, Ollama Qwen3-14B | Very good (Windows-first) | Node/Deno for yt-dlp; Ollama | 3.5 (partial) | ADAPT/REFERENCE |
| ColinGPT9/clips-studio | 858 | 2026-12-11 | Apache-2.0 | faster-whisper | LLM (Gemma 4) | YOLOv8 pose + TalkNet | burned, editable | ffmpeg NVENC | Yes | Good, needs 16 GB RAM | ultralytics AGPL | 4 (partial) | REFERENCE |
| mutonby/openshorts | 10,467 | 2026-12-10 | MIT core + proprietary cloud/ | faster-whisper / Parakeet | Gemini default, Ollama via env | scene + MediaPipe + YOLO, split, speaker | burned | ffmpeg, NVENC | Yes | Docker/WSL2 only | ultralytics AGPL, mediapipe pin, Gemini | 3 (monolith, many tests) | REFERENCE |
| shubhxtech/AutoShorts | 11 | 2026-10-25 | MIT | mlx-whisper / faster-whisper | local LLM miner | Vision/YuNet + mouth speaker | skia animated styles | skia frames -> ffmpeg | Yes (Ollama) | Mac-first | torch, skia-python | 3 | REFERENCE (captions, prompts) |
| NaufalRizqullah/opensource-clipping | 632 | 2026-12-11 | MIT | faster-whisper | Gemini/NIM/vLLM/LiteLLM | MediaPipe/YOLO, pyannote split | ASS-ish studio | ffmpeg | via vLLM/LiteLLM | Kaggle-oriented, numpy<2 | ultralytics, pyannote | 3 (partial) | REFERENCE |
| mehbul/chopify | 145 | 2026-11-21 | MIT | faster-whisper, sherpa-onnx | scoring + optional local LLM, campaign brief | YuNet face, fixed-centre split | ASS | ffmpeg | Yes (Ollama) | Windows primary | light | 3.5 (partial) | REFERENCE (campaign brief idea) |
| janmm97/oneclip | 9 | 2026-12-07 | MIT | faster-whisper | Jev (required, third-party) | none for crop | ASS or Remotion | Remotion/ffmpeg | No | CPU tested | One + TypeSafe accounts | 3.5 | REJECT |
| Solacecash/AlphaNovaClip | 1 | 2026-09-01 | MIT | Deepgram / Vosk | Gemini/OpenRouter | YOLO11 + MediaPipe | ASS | ffmpeg | No | Poor | Deepgram etc., binaries committed | 2 | REJECT |
| SamurAIGPT AI-Youtube-Shorts-Generator | 6,778 | 2026-12-11 | MIT | MuAPI or faster-whisper | OpenAI/Gemini | Haar crop | none seen | OpenCV mp4v + ffmpeg | No | Weak | MuAPI paid | 2 | REJECT |
| modelscope/FunClip | 6,694 | 2026-12-08 | MIT | FunASR | manual or LLM text | none | subtitles via Pillow | moviepy 1.0.3 | via OpenAI-compatible | Chinese focus | numpy 1.26 pin | 3 | REFERENCE ONLY |
| nmbrthirteen/podcli | 101 | 2026-12-05 | AGPL-3.0 | whisper.cpp | Claude/Anthropic | face track, speaker needs AssemblyAI | 4 styles | ffmpeg NVENC | No | OK | AGPL, paid speaker option | ? | REFERENCE ONLY |
| RayVentura/ShortGPT, ClipsAI/clipsai, reels-clips-automator | 8,258 / 831 / 238 | 2025-02 / 2024-01 / 2023-09 | MIT | - | - | - | - | - | - | stale | - | - | REJECT (unmaintained) |

## 7. Recommendations

**Is any existing engine good enough to adopt as the primary engine?** Not as-is and unmodified. The honest answer: **fork Clipsmith and treat it as a vendor-in codebase (ADAPT)**, because it already implements the hard, tested parts (selection pipeline, speaker-aware reframe with smoothing, ASS captions, single-pass NVENC render) with light, Windows-friendly dependencies and MIT license. Composing from scratch (faster-whisper + Ollama + FFmpeg) would mean rewriting ~6k lines Clipsmith already has. Where to compose ourselves: the orchestration layer (campaign/rights tracking, review queue, batch), a Claude-API judge option, and an optional Remotion captions renderer.

Order of action:
1. Run Clipsmith on 3 authorized episodes using Ollama (`gpt-oss:20b` / `qwen3.5:9b`) vs Claude API for selection; compare outputs (needs a uv-managed Python 3.12 venv; do not use 3.15).
2. In parallel, 2-4 weeks of Klap/OpusClip trial as the commercial baseline.
3. If Clipsmith quality is within reach, fork and harden; else pivot to clippy for the Windows/Ollama-first stack.

Per item:
- **ai-clipper: ADAPT.** Vendored modules: select.py (judge_pick/candidates), faces.py, captions.py, render.py, signals.py, tighten.py, qa.py, bench.py.
- **clippy: ADAPT/REFERENCE** (compare for NVENC render, llm.py backend abstraction, tournament.py, speakers.py).
- **clips-studio, openshorts, AutoShorts, opensource-clipping, chopify, FunClip, podcli, cutawan: REFERENCE ONLY.**
- **AlphaNovaClip, oneclip, SamurAI, ShortGPT, ClipsAI, reels-clips-automator: REJECT** (reasons above).
- **Commercial tool: use for validation only**, not as production engine, unless the validation shows local output cannot match; API-priced options (Klap per-short) are then a fallback.

## 8. Reusable modules (with license compatibility)

| Module | Source | License | Use |
|---|---|---|---|
| Selection pipeline | ai-clipper scripts/clipper/select.py (candidates, judge_pick, parse_llm_json) | MIT | Core; add Claude API provider and Ollama JSON-mode tuning |
| Face tracking / active speaker / smoothing | ai-clipper scripts/clipper/faces.py | MIT (YuNet model MIT) | Core reframe |
| ASS captions | ai-clipper captions.py; clippy captions.py; AutoShorts render/captions.py (styles) | MIT | Caption styles |
| Single-pass ffmpeg render + NVENC probe | ai-clipper render.py; clippy render.py | MIT | Render |
| Audio event signals | ai-clipper signals.py | MIT | Selection boosts |
| Quality/QA, bench with labelled cases | ai-clipper qa.py, bench.py | MIT | Regression tests |
| Campaign brief extraction | chopify campaign.py | MIT | Reference for brief->rules |
| Backend abstraction (Ollama/OpenRouter/CLI) | clippy llm.py | MIT | Reference |
| Active speaker via mouth motion + audio | openshorts active_speaker.py | MIT (not cloud/) | Reference; pure functions |
| TalkNet speaker model | clips-studio third_party/talknet | own license file | Only if needed; check license text |
| Avoid | ultralytics (AGPL), InsightFace weights (non-commercial), openshorts cloud/ (proprietary), podcli/hotclip (AGPL) | | |

## 9. Unknowns

- No test run: all claims are from reading code. Whether Clipsmith's selection with a local 9-20B model produces valid JSON/useful clips is untested.
- **Python 3.15**: no repo declares support; wheel availability for ctranslate2, onnxruntime, opencv, numpy, torch on 3.15 not verified. Needs a check before any install (uv + Python 3.12/3.13 recommended).
- RTX 5070 (Blackwell, CUDA 13.3): faster-whisper/CTranslate2 pins (cuBLAS 12 vs 13) are a known friction point (clips-studio notes it); not verified on this GPU.
- clips-studio, clippy, chopify, podcli, cutawan, FunClip, SamurAI, opensource-clipping: partially inspected via GitHub API only. fralapo/clippyme, kleZ799/clipmint, GrepCut/OpenClipper, ghost1412/shortsflow, hotclip not inspected.
- Clipsmith contributor count: only 5 contributors, ~98% from one author; bus factor 1. Open issues (34) not triaged.
- Vendor ToS on commercial use of outputs, current Vizard prices, OpusClip annual prices/credits, Munch API, and independent quality reviews were not verified from primary sources.
- Clipsmith clip-quality against professional editors (caption design, B-roll, hook headlines) is not assessed.

## 10. Sources

GitHub repos (via gh api): Mocdew/ai-clipper, shubhxtech/AutoShorts, Solacecash/AlphaNovaClip, janmm97/oneclip, mutonby/openshorts, NaufalRizqullah/opensource-clipping, ColinGPT9/clips-studio, hajdu-patrik/clippy, mehbul/chopify, nmbrthirteen/podcli, JeremySNR/cutawan, Anil-matcha/AI-Youtube-Shorts-Generator, modelscope/FunClip, RayVentura/ShortGPT, ClipsAI/clipsai, WyattBlue/auto-editor, scrollmark/social-skills, haidrrrry/claude-remotion-skill, salomonMuriel/media-production-skills, social-media-skills/{clipping-agency,video-editing,video-to-shorts}-skill.
Pricing pages: https://www.opus.pro/pricing, https://vizard.ai/pricing, https://docs.vizard.ai/docs/pricing.md, https://klap.app/pricing, https://www.submagic.co/pricing, https://www.munchstudio.com/pricing, https://www.descript.com/pricing, https://www.capcut.com/pricing. Third-party (conflicting, low weight): castmagic.io OpusClip pricing, creatify.ai, neuraplus-ai.github.io pricing roundup, aisotools.com.
