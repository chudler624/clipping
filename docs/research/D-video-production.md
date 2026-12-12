# D - Video production stack research (Windows laptop, RTX 5070 Laptop 8 GB)

Date: 2026-12-11. Method: read-only. Local `ffmpeg -h` inspection, `gh api` read-only, PyPI JSON, WebFetch/WebSearch.
Labels: **VERIFIED** (URL/command given), **INFERRED**, **ASSUMPTION**, **UNKNOWN**.

## 1. Summary

- **Python: use 3.12 (3.13 acceptable) in a uv-managed venv. Do NOT use 3.15.** onnxruntime 1.32.0 (hard dependency of faster-whisper, used for Silero VAD) has no cp315 win_amd64 wheel; whisperx 3.8.6 declares `<3.14`; torch cp315 wheels exist only for 2.14.x. (VERIFIED, section 2.)
- **Rendering engine: FFmpeg filtergraph driven by a deterministic Python renderer reading a JSON EDL, with ASS (libass) captions.** Remotion is an optional second backend only if a template needs rich motion graphics. Do not use MoviePy (per-frame Python compositing, slow) or PyAV (low-level, no filter ecosystem advantage) as the main engine. (INFERRED from the evidence below.)
- **Transcription primary: faster-whisper 1.2.1 + CTranslate2 4.9.2, `large-v3-turbo` (fallback `large-v3`), `compute_type="float16"`, word_timestamps=True, VAD on.** CTranslate2 disabled INT8 for sm_120 (Blackwell), so avoid int8 variants on this GPU until tested. Fallback: whisper.cpp prebuilt (CUDA 12.4 x64 or CPU) or WhisperX alignment pass.
- **The FFmpeg 9.1 built-in `whisper` filter is NOT suitable as primary**: options show only text/srt/json output with segment `max_len`; no word-timestamp option (VERIFIED local help). Useful only as a zero-dependency smoke test or fallback for rough segment timing.
- **Parakeet-TDT 0.6b v3**: CC-BY-4.0, word timestamps, strong leaderboard WER (6.3 avg), but needs NeMo (heavy, Linux-preferred) and 25 European languages only. Treat as an optional research track, not MVP.
- **Diarization is NOT needed for MVP.** Podcasts: scene detection + per-shot face detection + mouth-motion/audio-energy heuristics suffice for most shows. Add pyannote community-1 (MIT code, CC-BY-4.0 model, HF-gated token, needs Python >=3.11 and torch >=2.8) as Phase 2 for two-person off-screen/same-wide-shot cases.
- **Face detection: OpenCV YuNet (`cv2.FaceDetectorYN`, MIT, in opencv_zoo Apache-2.0 repo) as default**; MediaPipe 1.1.1 (Apache-2.0) as alternate. **Avoid InsightFace pretrained models for a commercial business** (non-commercial research license). TalkNet/Light-ASD/LR-ASD are MIT code but training data (AVA) licensing and weight terms need review; skip for MVP.
- **Captions: ASS karaoke via libass in FFmpeg.** Fast, deterministic, GPU-free, supports `\k`/`\kf`, `\t` scale pops, per-word color; bundled fonts under OFL (Montserrat/Poppins/Inter). Quality ceiling is below Remotion/CSS but sufficient for the dominant "3-word pop" style.
- **Remotion 4.0.549 (2026-12-07)**: free for individuals and for-profit orgs with up to 3 employees (LICENSE.md text); company license required above that ($25/seat/month Creators; Automators $0.01/render, $100/month min). The FAQ text says "4-person threshold" - discrepancy with LICENSE.md (3) - UNKNOWN which is authoritative; verify with Remotion before relying. License changes in Remotion 5.0.
- **Skill repos**: none of the four community repos should be installed as-is. The best-value one is `social-media-skills/video-to-shorts-skill` as a design reference (MIT, real scripts, safe-area numbers) but it ships WoopSocial promo/posting integration. Official `remotion-dev/skills` is the only trustworthy Remotion skill source.
- **Loudness**: -14 LUFS integrated / -1 dBTP is well supported for YouTube; TikTok/Reels official targets NOT found (UNKNOWN). Use -14/-1 for all; two-pass loudnorm.
- **Estimated throughput**: transcription ~3-6 min per hour of audio (ASSUMPTION), per-clip render ~20-60 s (ASSUMPTION), so ~10 clips from a 1-hour episode in about 15-25 min total compute, dominated by transcription + face detection pass.

## 2. Python / wheel compatibility (win_amd64, checked 2026-12-11)

| Package | Latest | requires_python | Windows wheels | Status for 3.12 / 3.13 / 3.15 |
|---|---|---|---|---|
| ctranslate2 | 4.9.2 (2026-12-04) | >=3.9 | cp39-cp315 incl. cp314t, cp315t (VERIFIED pypi.org/pypi/ctranslate2/4.9.2/json) | OK on all; CUDA 12 build (needs cuDNN 9 / CUDA 12 runtime DLLs) |
| faster-whisper | 1.2.1 (2025-10-31; repo main has Nov 2026 commits unreleased) | >=3.9 | py3-none-any | OK, but deps: onnxruntime, av |
| onnxruntime | 1.32.0 | >=3.11 | cp311, cp312, cp313, cp314 only (VERIFIED) | **No cp315** -> faster-whisper cannot install on 3.15 |
| av (PyAV) | 19.0.2 | >=3.12 | cp312-abi3, cp314t (VERIFIED) | OK on 3.12/3.13 (abi3); cp315 uncertain |
| torch | 2.15.0 on PyPI (requires >=3.11); cu130 index 2.14.1 | >=3.11 | cu130 index: cp312, cp313, cp314 for 2.12.1-2.14.x; cp315 only 2.14.x (VERIFIED download.pytorch.org/whl/cu130/torch/). cu128 index newest listed 2.11.0 cp310-cp314 | Blackwell sm_120 covered by CUDA 13.0 builds (PyTorch 2.12 blog/dev-discuss: Blackwell 12.0 in 13.0/13.2 matrix, CUDA 12.8 deprecated) |
| whisperx | 3.8.6 (2026-05-25) | `>=3.10,<3.14` | pure | OK 3.12/3.13; **blocked on 3.14/3.15**; pins torch~=2.8.0, pyannote-audio>=4.0.0, ctranslate2>=4.5.0, huggingface-hub<1.0 (version-conflict risk with newer torch) |
| pyannote.audio | 4.2.0 (2026-12-03) | >=3.11 | pure; MIT; needs torch>=2.8, torchcodec>=0.7 | OK |
| nemo-toolkit | 3.0.0 (2026-08-07) | >=3.10 (README says 3.12+) | py3-none-any; Apache-2.0; heavy deps (torch>=2.6, onnx, cuda-bindings...) | Possible, Linux-preferred; UNKNOWN Windows reliability |
| mediapipe | 1.1.1 (2026-10-14) | none | `py3-none-win_amd64` (version-independent) | OK all versions; Apache-2.0; pulls opencv-contrib-python, matplotlib, sounddevice |
| opencv-python | 5.1.0.95 (2026-11-17) | >=3.6 | `cp37-abi3-win_amd64` | OK all versions (OpenCV 5.x; verify `FaceDetectorYN` API unchanged - UNKNOWN) |
| scenedetect | 0.7.4 (2026-12-05) | >=3.10 | pure; BSD-3-Clause; deps opencv-python, numpy, click | OK |
| numpy 2.5.5, Pillow 13.0.0 | - | >=3.12 / >=3.11 | cp312-cp315 | OK |
| torchcodec | 1.0.0 | >=3.11 | py3 | OK |

Sources: PyPI JSON endpoints for each package (e.g. https://pypi.org/pypi/whisperx/json), https://download.pytorch.org/whl/cu130/torch/ .

**Recommendation (INFERRED):** Python **3.12** via `uv venv --python 3.12`. Rationale: every package above has a wheel; whisperx (if used) caps at <3.14; av's abi3 wheel starts at 3.12. Python 3.13 is the second choice. Python 3.15 is **not viable** today (onnxruntime). Keep torch out of the MVP environment if possible (faster-whisper + CTranslate2 do not need torch); put torch/pyannote/whisperx in a separate optional venv to avoid the whisperx torch~=2.8 pin conflicting with newer CUDA 13 torch. uv is not installed on this machine: installing it is a future action (not done here).

Blackwell/CUDA notes: CTranslate2 release notes (VERIFIED via `gh api repos/OpenNMT/CTranslate2/releases`) include "Support for CUDA 12.8 (#1937, #1940)", "Disable INT8 for sm120 - Blackwell GPUs (#1937)", and "Add Blackwell targets to the CUDA 12 release builds (#2156)". Windows user reports of `CUBLAS_STATUS_NOT_SUPPORTED` on RTX 5070 Ti with fix = cuDNN 9.11+ or float16 (unverified forum post). -> Use `float16`, run a 60-second smoke test before trusting. The driver (610.91, CUDA 13.3) is newer than needed; CTranslate2 CUDA 12 runtime DLLs (cublas64_12, cudnn 9) must be supplied (via pip `nvidia-cublas-cu12`, `nvidia-cudnn-cu12` or the Purfview whisper-standalone libs) - UNKNOWN exact packaging for 4.9.2 on Windows.

## 3. Transcription comparison

| Option | Word timestamps | Accuracy evidence | Speed/VRAM on 8 GB | Windows/Blackwell | License | Verdict |
|---|---|---|---|---|---|---|
| **faster-whisper + large-v3-turbo** (CT2) | Yes (`word_timestamps=True`, cross-attention DTW) | turbo mean WER 7.83 on Open ASR leaderboard (HF card, VERIFIED https://huggingface.co/openai/whisper-large-v3-turbo); pruned decoder 32->4 layers, "minor quality degradation" | ~1.1-1.8 GB int8, ~3-4 GB fp16 (third-party blog; ASSUMPTION for this GPU). Several times faster than large-v3 (RTX 3060 laptop batch test 46 s vs 231 s, third-party) | Needs cuDNN9/CUDA12; INT8 disabled on sm120 -> use fp16 | MIT (model), MIT (lib) | **PRIMARY** |
| faster-whisper + large-v3 | Yes | Best Whisper accuracy for English/accented | ~3.3-4.4 GB fp16; ~4-6x slower than turbo | same | MIT | Fallback for hard audio (crosstalk, heavy accents) |
| WhisperX | Yes + wav2vec2 forced alignment (tighter word edges) | Alignment typically gives better word boundaries than DTW; no independent WER number gathered (UNKNOWN) | Extra wav2vec2 model (~1-2 GB) | Pins torch~=2.8, py<3.14, pyannote>=4 -> heavy and conflict-prone | BSD-2 | Optional Phase 2 if caption sync from faster-whisper is not tight enough |
| whisper.cpp (v1.9.6; binaries in release b5907) | Yes: `-ml 1`, `-owts`, `-ojf` (full JSON) (INFERRED from CLI; not exercised) | Same Whisper weights | GPU via CUDA | Prebuilt Windows assets: `whisper-bin-win-cuda-11.8.0-x64`, `whisper-bin-win-cuda-12.4.0-x64`, `whisper-bin-x64`(CPU), BLAS; **no Vulkan prebuilt and no CUDA 13 x64** (VERIFIED `gh api repos/ggml-org/whisper.cpp/releases`). Whether CUDA 12.4 binary contains sm_120 code or PTX: UNKNOWN | MIT | Fallback only; building from source needed for reliable Blackwell |
| **FFmpeg 9.1 `whisper` filter** | **No word option.** Options (VERIFIED `ffmpeg -h filter=whisper`): model, language, translate, queue, use_gpu (default true), gpu_device, destination, format (text/srt/json), max_len, vad_model, vad_threshold, vad_min_speech_duration, vad_min_silence_duration | Whisper.cpp underneath | GPU capable (`use_gpu`), VAD supported via a separate VAD model file | Depends on how whisper.cpp was linked in the gyan build (UNKNOWN whether CUDA-enabled) | - | Smoke-test/fallback only; `max_len` + small value might approximate word-ish segments but undocumented (UNKNOWN) |
| NVIDIA Parakeet-TDT 0.6b v3 | Yes (word, segment, char) | Open ASR avg WER 6.34 (HF card, VERIFIED https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3) - better than Whisper turbo's 7.83 on that board | Small (2 GB RAM min; 24 min audio full attention on A100 80GB, 3 h local attention); very fast | Requires NeMo ("preferred on Linux"); Blackwell listed supported; Windows UNKNOWN | CC-BY-4.0 (attribution) | Research track; try via WSL or ONNX ports later. English-only business may benefit |

Caveats: Whisper hallucinates on silence/music; mitigate with Silero VAD (faster-whisper `vad_filter=True`), `condition_on_previous_text=False`, and an initial prompt with show/guest names. Word-timestamp drift of 50-150 ms is common with DTW (ASSUMPTION from experience); quantify on a 5-minute test clip before choosing WhisperX.

whisper.cpp release v1.9.6 notes show VAD-related fixes and no Blackwell mention (VERIFIED https://github.com/ggml-org/whisper.cpp/releases/tag/v1.9.6).

**Recommendation:** Primary = faster-whisper large-v3-turbo fp16 with Silero VAD, word timestamps. Fallback 1 = large-v3 on same runtime. Fallback 2 = whisper.cpp CPU/CUDA-12.4 binary with `-ojf -ml 1`. Optional = WhisperX forced alignment if A/B shows >80 ms median error.

## 4. Diarization

| Option | License / gating | Notes |
|---|---|---|
| pyannote speaker-diarization-community-1 | Model CC-BY-4.0; HF gated (accept conditions, HF token; can be cloned and used offline) (VERIFIED HF model card); pyannote.audio code MIT | Beats legacy 3.1 on 10/12 benchmarks (e.g. AMI 18.8->17.0 DER; REPERE slightly worse); deps torch>=2.8, torchcodec, lightning, opentelemetry. Hosted `precision-2` is paid - do not use. |
| pyannote 3.1 | MIT code; gated model | Older; use community-1 instead |
| NVIDIA Sortformer (4spk v2.1) | NVIDIA Open Model License ("other"); v2 card shows CC-BY-4.0; v1 is CC-BY-NC-4.0 (search result, conflicting - verify before use) | Needs NeMo; max 4 speakers; Windows UNKNOWN |
| Lighter | Energy/VAD-per-channel if separate mic tracks exist; ECAPA/Resemblyzer clustering; mouth-motion (below) | Not evaluated in depth |

ClipsAI's `resize` module itself uses pyannote diarization (requires HF token) + scene detection + MTCNN face detection (VERIFIED `gh api repos/ClipsAI/clipsai/contents/clipsai/resize/resize.py`). That repo is MIT but last pushed 2024-01-17 (stale).

**Needed for MVP? No (INFERRED).** For standard podcast video: shots are either single-speaker close-ups (just track the face) or a wide shot with two hosts (use a split-screen/stacked layout or center-on-active by mouth motion). Diarization only becomes necessary when (a) the cut shows both people and you must pick who is talking, or (b) you want speaker labels in captions. Mouth-motion + audio-energy per shot gets ~80% of that cheaply. Add pyannote in Phase 2 behind a flag.

## 5. Reframing / active-speaker algorithm

Components:
- **PySceneDetect 0.7.4**, BSD-3-Clause, `AdaptiveDetector`/`ContentDetector`; CPU decode, typically many times realtime when downscaled (speed number UNKNOWN; ASSUMPTION 5-20x realtime for 1080p with `downscale`).
- **YuNet** via `cv2.FaceDetectorYN` (model `face_detection_yunet_2023mar.onnx` from opencv_zoo; the zoo repo is Apache-2.0, YuNet source libfacedetection MIT at LICENSE; GitHub tagged it NOASSERTION - read file before shipping). Fast on CPU (hundreds of fps at low res). VERIFIED licenses via `gh api` (opencv_zoo Apache-2.0; libfacedetection LICENSE text "MIT License").
- **MediaPipe 1.1.1** (Apache-2.0) face detector; extra deps; API changed from 0.10 era (UNKNOWN details).
- **InsightFace**: code MIT but pretrained models "non-commercial research purposes only" (VERIFIED https://github.com/deepinsight/insightface). **FLAG: do not use for a commercial clipping business** without a license from contact@insightface.ai.
- **TalkNet-ASD, Light-ASD, LR-ASD**: MIT code (VERIFIED `gh api`), trained on AVA-ActiveSpeaker; last pushed 2023-10 / 2025-03; practical on 8 GB but needs face-track crops + audio features and a Python/torch stack; weights' redistribution terms UNKNOWN. Phase 3 only.

**MVP algorithm (deterministic, no AI improvisation):**
1. Decode at low res (e.g., 640 wide) at 5 fps; run PySceneDetect to get shots; merge shots <0.5 s.
2. Per shot, per sampled frame, run YuNet; track faces by IoU/center distance into tracklets (assign ids).
3. Per tracklet, compute (a) mean face area, (b) mouth-motion score (frame-diff variance in lower-face ROI, optionally from MediaPipe face-mesh lips) and (c) correlation with the clip's audio energy envelope (RMS from ffmpeg, 10 Hz).
4. Subject selection per shot: if one face -> it. If >=2 faces: choose by (in order) diarization label match if available, else highest mouth-motion x audio-energy correlation, else largest face. Hold a subject for min 1.5 s (hysteresis) to avoid ping-pong.
5. Layout per shot (written into EDL): `single` (crop 9:16 around subject), `split` (two faces each >=15% of width and separated >35% of frame width: stack two 1080x960 crops), `fit_blur` (no faces or very wide/screen-share: scaled source over blurred, darkened copy of itself - same trick the video-to-shorts-skill uses).
6. Crop path: target center x = face center (y biased so eyes at ~35-40% of height; headroom rule), crop width = source_h*9/16 (or smaller for punch-in). Smooth with exponential smoothing or **One Euro filter** (min_cutoff~1.0, beta~0.01 on 5-fps samples, upsampled to output fps), plus a **dead zone** (ignore movement < ~4% of crop width) and a max pan speed; snap (no smoothing) at shot boundaries. Clamp to frame edges.
7. Emit keyframes (t, x, y, w) in the EDL; the renderer converts to ffmpeg `crop` expressions (piecewise-linear `lerp`/`if(between())` over time, or pre-sample to a sendcmd file). Keep keyframe count modest (<200 per clip) to avoid expression-length limits.
8. Source <1080 px tall: 9:16 crop from 720p source is upscaled ~2.7x -> prefer `fit_blur` or flag in QA (video-to-shorts-skill does the same).

## 6. Captions comparison

| Approach | Quality ceiling | Speed | Complexity | Notes |
|---|---|---|---|---|
| **ASS + libass via FFmpeg `ass`/`subtitles` filter** (FFmpeg has `ass` filter VERIFIED locally; build lists --enable-libass, harfbuzz, freetype) | Karaoke `\k/\kf/\ko`, `\t` for scale pop/color change, `\fad`, `\pos`, `\an`, outline `\bord`, shadow, blur `\blur`, `\fscx/\fscy` animation, per-word colored active-word. No true rounded boxes (can use `\p` drawings), limited text effects. | Negligible overhead vs the encode (CPU). | Low-medium; one ASS generator in Python; need `fontsdir=` for bundled fonts | **Recommended.** Emoji and complex scripts: libass+harfbuzz OK for shaping, emoji color fonts weak (UNKNOWN). |
| Pillow-drawn overlay frames (video-to-shorts-skill approach) | Anything drawable | Slower (Python per-frame compositing/PNG overlays) | Medium | Avoids libass dependence - unneeded here |
| pycaps (francozanardi/pycaps, MIT, 238 stars, pushed 2026-09-30) | CSS-styled animated subtitles via Playwright/Chromium + openai-whisper | Slow (browser frames) | Pulls Playwright, openai-whisper (torch) | Interesting for styling, but heavy and duplicates our stack |
| captacity (unconv, MIT, last pushed 2024-06) | Basic MoviePy captions | Slow | Stale | Skip |
| Remotion `@remotion/captions` + `createTikTokStyleCaptions` | Highest: arbitrary React/CSS, per-word springs, emoji, shadows, gradient | Seconds per second of video (Chrome frame render + encode) | Node project, license, fonts via CSS | Use if brand templates need motion graphics |

Safe-zone for captions: see section 8. Fonts: Montserrat, Poppins, Inter are SIL OFL 1.1 (OK to bundle and embed in output; video-to-shorts-skill bundles Poppins with OFL text). Do not use Impact/Arial Black (commercial system fonts). ASS tip: set `PlayResX=1080 PlayResY=1920`, `WrapStyle=2`, `ScaledBorderAndShadow=yes`, pass `fontsdir`. Pre-measure with Pillow `ImageFont.getlength` at the same font file/size to wrap lines <=~820 px (libass wrap differs slightly; use a safety margin).

## 7. Remotion assessment + skill-repo verdicts

**Version/licensing (VERIFIED):** latest release v4.0.549 published 2026-12-07 (`gh api repos/remotion-dev/remotion/releases/latest`). LICENSE.md: Free License for individuals, for-profit orgs with up to 3 employees, non-profits, evaluators; Company License otherwise; notes license will change in Remotion 5.0. Pricing (https://www.remotion.dev/docs/license/pricing): Creators $25/seat/month; Automators $0.01/render in 1,000-render ($10) increments, $100/month minimum (batch rendering, Player embedding, render APIs); Enterprise from $500/month. FAQ (https://www.remotion.dev/docs/license/faq): solo individuals may use commercially, automate any number of renders, and sell videos; cannot sell Remotion itself; "4-person threshold" wording conflicts with LICENSE.md "up to 3 employees" (UNKNOWN which governs). Contractors' headcount aggregates. A solo operator is fine; hiring a 4th/5th person or running it as a product for customers changes this.

**Agent skills (VERIFIED):** official `remotion-dev/skills` ("Agent Skills", pushed 2026-12-07), installable via `npx remotion skills add` / `npx skills add remotion-dev/skills`; includes `remotion-best-practices`, `remotion-captions`, `remotion-create`, `remotion-docs`, `remotion-elements`, `remotion-license`, `remotion-markup` (cropping, silence-detection, video-editing, ffmpeg, transitions, text-highlights, ...) etc. The docs page recommends migrating from `<OffthreadVideo>` to `<Video>` from `@remotion/media` (https://www.remotion.dev/docs/performance) - community skills still tell agents to use OffthreadVideo (stale).

**Performance on this laptop (mostly UNKNOWN/ASSUMPTION):** Remotion docs give no benchmark numbers and say to use `npx remotion benchmark` to tune `--concurrency`. ASSUMPTION: 1350 frames at 1080x1920 with a 1920x1080 source video + caption layer renders at roughly 6-15 fps with ~8-12 concurrent tabs on 24 cores -> 2-4 minutes per 45-s clip, versus ~15-40 s for the FFmpeg path. GPU use in Remotion is limited to Chrome's GL for WebGL/CSS filters (`--gl=angle`); video decode happens in a separate ffmpeg (OffthreadVideo) and encoding is CPU x264 by default. Long sources: OffthreadVideo extracts frames on demand via a Rust-based ffmpeg and caches; for hour-long sources first stream-cut the segment with ffmpeg (`-ss/-to -c copy` or re-encode) and feed Remotion a short proxy file - INFERRED best practice.

**When is Remotion worth it?** Only if you need (a) complex kinetic typography/animated lower-thirds, emoji, gradients, (b) brand templates edited by designers in React, (c) data-driven overlays. Otherwise FFmpeg+ASS gives ~5-10x faster renders, no Chrome, no license question.

**Skill repo verdicts (inspected via `gh api`):**

| Repo | License / stars / pushed | Substance | Class | Verdict |
|---|---|---|---|---|
| haidrrrry/claude-remotion-skill | MIT / 1761 / 2026-12-08 | One SKILL.md (7.9 KB) + 2 reference docs (design-rules, motion-patterns), example Remotion projects, a packaged `.skill`, two small asset-gen scripts. Rules are motion-design craft (easing, springs, stagger, five-layer stack, "render, extract frames, look"). Claude-specific packaging. Tells agents to use `<OffthreadVideo>` (docs now prefer `@remotion/media` Video). Nothing about captions/reframing for clipping. | Prompt-only (+ examples), Claude-specific | Marginal; official remotion-dev/skills is better. Do not install for this pipeline |
| salomonMuriel/media-production-skills | MIT / 7 stars / 2026-11-02 | Five skills (video-director, scriptwriting, voice-direction, image-generation, sound-design) with real Python scripts (image providers: OpenAI, Gemini, BFL FLUX, Recraft; audio_qa.py, foley.py). Depends on official Remotion skills + `cinetic`; voice uses ElevenLabs. | Prompt + scripts; **paid-service dependent** (image/voice APIs); Claude Code plugin | Not relevant to the clipping core; sound-design `audio_qa.py` and mix/ducking notes may be worth reading. Do not install wholesale; low adoption (7 stars) |
| social-media-skills/video-editing-skill | MIT / 43 / 2026-11-11 | Real scripts: `edit_video.py` (38 KB), `transcribe.py` (faster-whisper/Groq/OpenAI/SRT), `check_setup.py`, `upload_parts.py`; evals; bundled Poppins (OFL); cuts silences/fillers/retakes, -14 LUFS, punch-ins. README promotes and integrates **WoopSocial** (author's posting service; free tier, paid beyond 2 accounts). | Scripts + prompts, multi-agent (Claude/Codex/Cursor); posting part **service dependent** | Good reference for filler/silence cutting logic; skip the posting/upload parts; read code before running. |
| social-media-skills/video-to-shorts-skill | MIT / 5 / 2026-11-11 | `make_shorts.py` (30 KB): ffmpeg filtergraph, OpenCV Haar-cascade face x-position (weak vs YuNet), crop/fit-blur modes, Pillow-drawn 3-word captions (96 px, accent word), hook box, 80 Hz HPass + loudnorm -14/-1, libx264 CRF 19-20. Clip rubric (score /100, gates). Safe area text box x 180-900, y 290-1250. Also WoopSocial posting. | Scripts + prompts; posting **service dependent** | Best design reference for our MVP (rubric, shorts-specs.md). Reimplement rather than install; its face detection is coarse (static focus_x, no smoothing). |

Common caution: all are third-party code that would execute shell/ffmpeg and network calls; treat as untrusted, review before any run. None encode the "LLM emits JSON, deterministic renderer executes" separation we want, except loosely `clips.json` in video-to-shorts-skill.

## 8. Editing ops & export specs

- **Silence/filler removal:** `auto-editor` (WyattBlue, **Unlicense**, 6.4k stars, pushed 2026-12-08) cuts by audio loudness/motion thresholds and can export timelines; our own approach is better for podcasts: use word timestamps + `silencedetect=noise=-35dB:d=0.4`; cut fillers ("um", "uh") only if the ASR actually transcribed them (Whisper often omits; the video-editing-skill prompts the transcriber to write them down). Keep pauses >0.35 s shrunk to ~0.2 s; place cuts at word boundaries +/- 20 ms at zero-crossings; 4-10 ms audio fades at cuts.
- **Jump cuts:** concatenate segments via `trim/atrim` + `setpts/asetpts` + `concat`; hide cuts with alternating punch-in (1.0x / 1.1-1.15x) as the video-editing skill does.
- **Punch-in zoom:** crop with time-varying expressions then `scale` (smooth, subpixel) beats `zoompan` (zoompan jitters on integer rounding and re-scales output; use only for stills). Use `crop=w='...':h='...':x='...':y='...'` with eased interpolation and scale with `flags=lanczos`; pre-round to even values.
- **Loudness:** two-pass `loudnorm=I=-14:TP=-1:LRA=11` using measured values (`measured_I, measured_TP, measured_LRA, measured_thresh, offset, linear=true`). -14 LUFS / -1 dBTP supported for YouTube by multiple audio sources (https://www.sweetwater.com/insync/how-to-master-audio-for-youtube/ and others); TikTok/Reels official numbers UNKNOWN (only blog claims). Local `ffmpeg -filters` confirms loudnorm, ebur128, sidechaincompress, silencedetect exist.
- **Music ducking:** `[music][voice]sidechaincompress=threshold=0.05:ratio=8:attack=20:release=300` then `amix`; music at -26 to -20 LUFS under speech; apply loudnorm after the mix. Only licensed music (see risks).
- **NVENC (h264_nvenc, VERIFIED present locally; also hevc_nvenc, av1_nvenc):** presets p1-p7, tune hq, rc vbr. Suggested: `-c:v h264_nvenc -preset p5 -tune hq -rc vbr -cq 21 -b:v 0 -maxrate 12M -bufsize 24M -profile:v high -pix_fmt yuv420p -rc-lookahead 20 -spatial-aq 1 -temporal-aq 1 -bf 2 -g 60 -r 30 -colorspace bt709 -color_primaries bt709 -color_trc bt709 -c:a aac -b:a 192k -ar 48000 -movflags +faststart`. With a 24-core CPU, `libx264 -preset slow -crf 18` yields better quality-per-bit and a 45 s clip encodes in ~15-30 s (ASSUMPTION); NVENC saves little. Use NVENC only for drafts/preview. The sourced cheat-sheets say MP4/H.264/AAC, 1080x1920, ~3.5-5 Mbps min; video-to-shorts-skill uses 4-9 Mbps (platform re-encodes anyway).
- **Platform limits (vendor blogs only, NOT official, UNKNOWN official):** Shorts in-app recording up to 3 min; Reels commonly <=90 s for reach, up to 15 min possible; TikTok in-app 10 min, upload limits vary by source. Verify on each platform's help center before shipping.
- **Safe zones (vendor consensus, not official; 1080x1920):** universal ~900x1400 centered; TikTok ~900x1492 (bottom & right UI), Reels ~996x1400 (top 210, bottom 310, right 84), Shorts ~984x1500 (bottom 300). Sources: https://adaptlypost.com/en/blog/social-media-safe-zones-2026-complete-guide, https://reap.video/blog/short-form-video-safe-zones . Use captions inside x 90-900, y 290-1500 with the **bottom of the caption block at y <= 1500** and keep faces off the lowest 320 px and the right 120 px; video-to-shorts-skill's stricter x 180-900, y 290-1250 is a conservative option. Always preview in-app (platform UIs change).

## 9. Deterministic QA checklist (proposed thresholds)

| Check | Tool | Pass criterion |
|---|---|---|
| Container/stream | `ffprobe -show_streams -show_format` | 1080x1920, 30 fps (CFR), h264 High yuv420p, BT.709 tags, one AAC 48 kHz stereo audio stream, duration within [15, 90] s (configurable) and within +/-0.1 s of EDL |
| Black frames | `blackdetect=d=0.2:pix_th=0.10` | none >0.2 s except intentional fades |
| Frozen frames | `freezedetect=n=-60dB:d=1.0` | none >1.0 s (flag, may be legit static slide) |
| Silence | `silencedetect=n=-45dB:d=1.5` | none >1.5 s mid-clip; leading/trailing silence <0.3 s |
| Loudness | `ebur128=peak=true` or loudnorm pass-2 stats | integrated -14 +/-1 LUFS; true peak <= -1.0 dBTP; LRA <= 15 LU |
| Clipping | `astats=metadata=1` | peak count of clipped samples (Number of peaks at 0 dBFS) = 0 |
| Letterbox/crop sanity | `cropdetect` on sample frames | no black bars > 2% |
| Caption overflow | Pillow `getlength` per line with the actual font before render | every line <= safe width (e.g. 820 px), <=2 lines, <=3-4 words/chunk, no word <120 ms on screen |
| Caption sync | compare ASS word times to transcript | max drift 0 by construction; spot-check re-transcribe 10 s of output audio, word match >=90% |
| Face in frame | re-run YuNet on 1 frame/s of output | face center inside safe box in >=90% of sampled frames for single-layout shots; face area >= 4% of frame |
| Cut hygiene | analyze audio around cuts | no click: |amplitude jump| below threshold at cut; no cut mid-word (EDL cut within 80 ms of a word boundary) |
| Source resolution | ffprobe source | warn if source <1080p when crop-zoom >1.5x |
| Vision spot check | qwen3.5:9b on ~6 frames + contact sheet | Can catch: face cut off/off-center, caption overlap with face, text legibility, wrong layout, obvious artifacts, ugly subtitles on top of burned-in text. Cannot catch: motion jitter, audio issues, sync, timing, subtle cuts mid-word, factual accuracy. Treat as advisory; human review gate remains final. |

## 10. Recommended stack, EDL schema, estimates

**Stack:** Python 3.12 venv: faster-whisper (large-v3-turbo fp16) -> word JSON; PySceneDetect + OpenCV YuNet -> tracks; deterministic Python renderer emitting a single ffmpeg `-filter_complex_script` (or per-segment renders + concat) with ASS captions; two-pass loudnorm; libx264 (final) / h264_nvenc (draft); ffprobe/ebur128/etc. QA; Ollama qwen3.5:9b only for moment scoring (JSON, validated against schema) and advisory frame review. LLM never writes shell commands: it only emits EDL JSON validated with jsonschema; renderer owns all ffmpeg arguments.

**EDL JSON sketch (v1):**
```json
{
  "version": 1,
  "id": "clip_0007",
  "source": {"path": "D:/ep12.mp4", "sha256": "...", "width": 1920, "height": 1080, "fps": 29.97},
  "rights": {"authorized": true, "evidence": "agreement_ref"},
  "segments": [
    {"in": 812.40, "out": 829.10, "layout": "single",
     "crop_keyframes": [{"t": 0.0, "cx": 0.46, "cy": 0.38, "zoom": 1.0, "ease": "oneeuro"}, {"t": 4.0, "cx": 0.48, "cy": 0.38, "zoom": 1.1}],
     "background": "blur"},
    {"in": 831.00, "out": 848.20, "layout": "split", "tracks": [0, 1]}
  ],
  "cuts": [{"src_in": 820.2, "src_out": 820.9, "reason": "silence"}],
  "captions": {"style": "pop3_bold", "font": "Montserrat-ExtraBold", "max_words": 3,
    "words": [{"w": "Honestly", "s": 0.00, "e": 0.41, "emph": false, "color": null}]},
  "zooms": [{"t": 6.2, "dur": 0.4, "to": 1.12, "ease": "out_cubic"}],
  "overlays": [{"type": "hook_text", "text": "...", "t": 0.0, "dur": 3.5, "pos": "safe_top"}],
  "audio": {"loudnorm": {"I": -14, "TP": -1, "LRA": 11, "two_pass": true}, "highpass_hz": 80,
            "music": {"path": null, "duck_db": -18}, "fade_ms": 6},
  "style_template": "brand_default_v1",
  "export": {"profile": "social_vertical_h264", "w": 1080, "h": 1920, "fps": 30, "crf": 18, "bitrate_cap": "12M"},
  "qa": {"max_dur": 90, "min_dur": 15, "safe_box": [90, 290, 900, 1500]}
}
```
Render steps: (1) validate EDL against schema and source hash; (2) extract segments (frame-accurate `trim`) per `segments`/`cuts`; (3) per-segment crop/scale/split filters from keyframes; (4) concat with 6 ms audio crossfades; (5) generate ASS from `captions`; burn with `ass=...:fontsdir=...`; (6) measure loudness pass 1; apply pass 2; (7) encode; (8) run QA suite; (9) write QA JSON + contact sheet for human review.

**Time estimates (ASSUMPTIONS; no benchmarks run):**
- Transcription, faster-whisper turbo fp16 on RTX 5070 Laptop: ~20-40x realtime -> 1 h audio in ~2-4 min (+ model load; plus VAD). large-v3 ~4-6x slower (~10-20 min/h).
- Scene detection + face tracking at 5 fps 640 px for 1 h: ~3-8 min CPU.
- Moment selection with local LLM: ~1-5 min per hour of transcript (qwen3.5:9b); context chunking required.
- Render per 45 s clip: libx264 slow ~20-40 s; NVENC ~8-15 s; QA ~5-10 s. 10 clips: ~5-8 min.
- Total: ~15-25 min compute per one-hour episode for ~10 clips, excluding human review.

## 11. Unknowns / to test first
1. CTranslate2 4.9.2 + large-v3-turbo fp16 on sm_120 under native Windows: needed DLL packaging (cuDNN 9 / CUDA 12) and whether INT8 works. Smoke test on 60 s audio.
2. Whether the gyan FFmpeg 9.1 `whisper` filter was built with CUDA (and any hidden word-level behavior).
3. whisper.cpp CUDA 12.4 binary behavior on sm_120 (PTX fallback?).
4. OpenCV 5.x `FaceDetectorYN` API stability; MediaPipe 1.x API.
5. Remotion license threshold (3 vs 4) and Remotion 5.0 license changes.
6. Official TikTok/Reels loudness and safe-zone numbers; official upload limits.
7. Real render timings (all estimates above are assumptions).
8. Music/B-roll licensing; podcast guest releases (authorization is an input, not something QA can verify).
9. Sortformer v2.1 license terms and Windows viability.
10. pyannote community-1 offline use/HF token handling for a business machine.

## 12. Sources
- PyPI JSON: faster-whisper, ctranslate2/4.9.2, mediapipe/1.1.1, opencv-python/5.1.0.95, scenedetect, whisperx, pyannote.audio, nemo-toolkit/3.0.0, onnxruntime, av, numpy, Pillow, torchcodec, torch (https://pypi.org/pypi/<pkg>/json)
- https://download.pytorch.org/whl/cu130/torch/ and /cu128/torch/
- https://dev-discuss.pytorch.org/t/introducing-cuda-13-2-and-deprecating-cuda-12-8-release-2-12/3337
- https://github.com/OpenNMT/CTranslate2/releases (via gh api); https://github.com/SYSTRAN/faster-whisper
- https://github.com/ggml-org/whisper.cpp/releases (v1.9.6, b5907)
- https://huggingface.co/openai/whisper-large-v3-turbo ; https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3 ; https://huggingface.co/pyannote/speaker-diarization-community-1 ; https://huggingface.co/nvidia/diar_streaming_sortformer_4spk-v2.1
- https://github.com/deepinsight/insightface ; https://github.com/opencv/opencv_zoo ; https://github.com/ShiqiYu/libfacedetection ; https://github.com/TaoRuijie/TalkNet-ASD ; https://github.com/Junhua-Liao/Light-ASD ; https://github.com/ClipsAI/clipsai ; https://github.com/WyattBlue/auto-editor ; https://github.com/francozanardi/pycaps ; https://github.com/unconv/captacity
- https://github.com/remotion-dev/remotion (LICENSE.md, releases) ; https://www.remotion.dev/docs/license/pricing ; https://www.remotion.dev/docs/license/faq ; https://www.remotion.dev/docs/performance ; https://github.com/remotion-dev/skills
- https://github.com/haidrrrry/claude-remotion-skill ; https://github.com/salomonMuriel/media-production-skills ; https://github.com/social-media-skills/video-editing-skill ; https://github.com/social-media-skills/video-to-shorts-skill
- Safe zones: https://adaptlypost.com/en/blog/social-media-safe-zones-2026-complete-guide ; https://reap.video/blog/short-form-video-safe-zones ; specs roundup https://sproutsocial.com/insights/social-media-video-specs/
- Loudness: https://www.sweetwater.com/insync/how-to-master-audio-for-youtube/ ; https://dev.to/arthurvalle1_a2586dd2b4bc/mastering-for-reels-tiktok-and-youtube-shorts-the-lufs-14-standard-2ck5
- Local commands: `ffmpeg -hide_banner -h filter=whisper`, `-encoders`, `-h encoder=h264_nvenc`, `-filters`.
