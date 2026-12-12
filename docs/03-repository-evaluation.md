# 03 — Repository, Skill & Tool Evaluation

> Synthesis of [research/C-repositories.md](research/C-repositories.md) (engines and commercial tools),
> [research/D-video-production.md](research/D-video-production.md) (components and production skills) and
> [research/B-content-intelligence.md](research/B-content-intelligence.md) (content skills).
>
> **Verification level:** every verdict below rests on *source inspection* (reading code through `gh api` or a
> read-only clone) or *documentation review*. **Nothing was executed.** No repository, skill or model has been
> functionally tested; the PoC does that first.

## 1. The owner's ten candidate repositories

All ten exist, are MIT-licensed, and none is archived (verified via `gh api`, 2026-12-11).

| Repository | Stars | Last commit | What it actually is (source-inspected) | Verdict |
|---|---|---|---|---|
| **Mocdew/ai-clipper** ("Clipsmith") | 5 | 2026-12-07 | Full clipping pipeline: faster-whisper; candidate generation + audio-event signals; LLM judge (rubric → pairwise → critic) over any OpenAI-compatible API; YuNet face tracks + mouth-motion speaker choice with smoothing, dead zone and two-shot stack; ASS captions; single-pass FFmpeg with NVENC probe; QA; campaign YAML; local review page; analytics CSV import; bench harness. 31 test files. Light deps (no torch / MediaPipe). | **ADAPT: primary engine (fork)** |
| shubhxtech/AutoShorts | 11 | 2026-10-25 | Mac-first local pipeline (mlx; YuNet on Windows); skia captions; torch-heavy; 3 tests | Reference (caption style catalogue, `rights.py` idea) |
| Solacecash/AlphaNovaClip | 1 | 2026-09-01 | Rust/Tauri app; copy of samolubukun/NovaClip; Deepgram + Gemini; committed `yt-dlp.exe`, DLLs and `.pt` weights; 0 tests; AGPL `ultralytics` | **Reject** (supply-chain smell) |
| janmm97/oneclip | 9 | 2026-12-07 | Selection needs a third-party account; no speaker reframing | **Reject** (reference for Remotion/ASS) |
| scrollmark/social-skills | 19 | 2026-12-09 | Prompt-only "understanding" skills; uncited; some outdated claims | Glossary only ([06](06-content-intelligence.md)) |
| haidrrrry/claude-remotion-skill | 1,761 | 2026-12-08 | Motion-design rules for Remotion; Claude-specific; nothing on clipping; recommends a deprecated Remotion component | Not needed; official `remotion-dev/skills` is better if Remotion is ever adopted |
| salomonMuriel/media-production-skills | 7 | 2026-11-02 | Image/voice/sound skills depending on paid APIs (OpenAI, Gemini, FLUX, ElevenLabs) | Not relevant; `audio_qa.py` worth reading |
| social-media-skills/clipping-agency-skill | 1 | 2026-11-17 | Best concrete selection rubric (hard gates, edges, diversity); scripts; WoopSocial posting funnel | **Adopt content** (gates, edge snapping, diversity rules) |
| social-media-skills/video-editing-skill | 43 | 2026-11-11 | Real silence/filler/retake cutting scripts; −14 LUFS; punch-ins; WoopSocial posting | Reference for silence/filler logic |
| social-media-skills/video-to-shorts-skill | 5 | 2026-11-11 | Filtergraph renderer, rubric, safe-area numbers; weak Haar face detection with a static crop | Design reference only |

## 2. Discovered alternatives (engines)

| Repository | Stars / license | Notable | Problem | Verdict |
|---|---|---|---|---|
| hajdu-patrik/clippy | 99 / MIT text (GitHub: NOASSERTION) | Ollama-first, Windows; faster-whisper large-v3; LLM rank + tournament; voiceprint speakers; NVENC | License metadata unclear; partial inspection | **Runner-up / fallback base** |
| ColinGPT9/clips-studio | 858 / Apache-2.0 | YOLOv8 + TalkNet speaker detection; Gemma | Pulls AGPL `ultralytics`; ~1,700 files | Reference |
| mutonby/openshorts | 10.5k / MIT core + proprietary `cloud/` | Popular; Ollama via `LLM_BASE_URL` | 11,953-line `app.py`; AGPL `ultralytics`; MediaPipe pin broke builds | Reference |
| mehbul/chopify | 145 / MIT | **Campaign-brief rule extraction** module | Partial inspection | Reference (brief module) |
| NaufalRizqullah/opensource-clipping | 632 / MIT | Kaggle-oriented | `numpy<2` pin | Reference |
| SamurAIGPT/AI-Youtube-Shorts-Generator | 6.8k / MIT | Well known | Default mode pushes a paid API (MuAPI); Haar crop | Reject |
| modelscope/FunClip | 6.7k / MIT | FunASR (Chinese-first) | No reframing; moviepy 1.0.3 | Reference |
| podcli | 101 / **AGPL-3.0** | whisper.cpp | Speaker detection needs AssemblyAI | Reference |
| ShortGPT, ClipsAI, reels-clips-automator | 8.3k / 831 / 238 | Historically popular | Last commits 2025-02, 2024-01, 2023-09 | Reject (stale) |

**Not inspected:** fralapo/clippyme, kleZ799/clipmint, GrepCut/OpenClipper, ghost1412/shortsflow, hotclip.

## 3. Build-vs-adopt conclusion

No repository is a drop-in production system. **Clipsmith is the cheapest route to a working pipeline, subject to
a ≤ 4-hour spike.** It is
the only candidate combining: Windows + NVIDIA support, light and permissive dependencies, a selection design that
matches the LLM-as-judge evidence, speaker-aware reframing, word-level ASS captions, QA, and campaign
configuration.

**Its risks, and how the plan handles them:**

| Risk | Evidence | Mitigation |
|---|---|---|
| Very young, single maintainer | Created 2026-11-19; 98 of ~100 commits by one author; 34 open issues | ≤ 4 h spike first; fork and pin `9712f306` only on pass; our layer stays thin and separate (strangler path) |
| Never executed by us | — | Spike pass criteria: its test suite, a 60 s transcription, a 5-minute end-to-end render. The market test never depends on it |
| Claude Code surfaces | `.claude-plugin/plugin.json`, `marketplace.json` (metadata only, **no hooks, no MCP servers**: verified Stage F), `commands/*.md`, `skills/ai-clipping/SKILL.md`; no `.claude/` dir or `.mcp.json` | Use as a CLI/package; don't install as a Claude Code plugin; read the prompt files before any use |
| Setup script installs `uv` via `irm … \| iex` | `scripts/setup_env.py:114` | Install `uv` ourselves from a reviewed source; don't run `setup_env.py` unreviewed |
| Downloads models at runtime | YuNet (opencv_zoo, commit-pinned + SHA-256), WeSpeaker ResNet34, MiniLM, CED-tiny (Hugging Face, commit-pinned URLs) | Review each model's license before first run (WeSpeaker and CED-tiny licenses not yet verified) |
| yt-dlp download module | `download.py` | Use only for campaign-provided source links; cookie handling not audited, so don't pass browser cookies |
| Security | Grep found no `shell=True`, `eval`, `exec`, `os.system`, `pickle.load`, telemetry; `subprocess` uses argument lists (verified independently in this session) | Full security review before first execution (PoC Task 1) |

## 4. Production components (for the engine or for replacements)

| Component | Choice | License | Notes |
|---|---|---|---|
| Transcription | **faster-whisper 1.2.x + CTranslate2 4.9.x**, `large-v3-turbo`, fp16, word timestamps | MIT | INT8 disabled on sm_120; needs CUDA 12 / cuDNN 9 runtime DLLs; untested on this GPU |
| Transcription fallback | whisper.cpp (Windows CUDA 12.4 prebuilt) | MIT | Blackwell behavior unknown |
| Rejected | FFmpeg 9.1 `whisper` filter (no word timestamps); WhisperX for MVP (pins `<3.14` and torch ~2.8); Parakeet (NeMo, Linux-leaning) | — | Optional research tracks |
| Diarization | Not needed for MVP; pyannote community-1 later | MIT code / CC-BY-4.0 model, HF-gated | Sortformer license unclear; skip |
| Scene detection | PySceneDetect 0.7.x | BSD-3 | |
| Face detection | OpenCV YuNet | MIT (model) / Apache (zoo) | **Avoid InsightFace weights** (non-commercial) |
| Active speaker (advanced) | TalkNet / Light-ASD / LR-ASD | MIT code; weights' terms unknown | Phase 4 at best |
| Captions | ASS via libass in FFmpeg | — | OFL fonts (Montserrat, Poppins, Inter) |
| Renderer | FFmpeg filtergraph; libx264 `-crf 18 -preset slow` final, NVENC drafts | LGPL/GPL build (gyan) | See [07](07-video-production.md) |
| Silence cutting (optional) | auto-editor | Unlicense | Word-timestamp approach preferred |
| Remotion (deferred) | v4.0.549; free for individuals / ≤3 employees ("4-person" wording conflicts in FAQ); license changes planned for 5.0 | Remotion License | Only for rich motion templates; ~2–4 min per clip vs ~20–40 s FFmpeg (ASSUMPTION) |

**Dependency license traps to avoid:** `ultralytics` (AGPL-3.0), InsightFace pretrained models (non-commercial),
podcli/hotclip (AGPL).

## 5. Commercial tools (fast validation and benchmark)

Prices from official pages fetched 2026-12-11; ToS on commercial use of outputs **not yet read**.

| Tool | Free tier | Paid entry | API |
|---|---|---|---|
| OpusClip | Watermark, limited credits | Starter $15/mo, Pro $29/mo | Listed on Pro/Business (disputed) |
| Klap | 1 trial video | $29/mo (100 clips) | Pay-per-use API ($0.44/input video, $0.32/short, $0.48/export) |
| Submagic | None listed | $12–41/mo (annual) | All plans (minutes-based) |
| Vizard | 60 credits/mo, 720p | Unclear | Creator+ |
| Munch | 7-day trial | $38/mo | None |
| Descript | 60 min, watermark | $24/mo | None |
| CapCut | Limited | $19.99/mo | None |

**Use in this plan:** **OpusClip Starter ($15/month)** produces the market test's first clips from day 2–3 and is
the comparator in E1. Its terms allow commercial use **only on paid plans** and prohibit "get rich quick" content
(verified Stage F). Klap's pay-per-use API is the only cheap programmatic comparator if one is ever needed.

## 6. Recommended existing skills (none to be installed in the planning phase)

| Skill | Use | Status |
|---|---|---|
| Superpowers (11 skills, installed) | Development workflow: brainstorming, writing-plans, TDD, debugging, review, verification | Installed |
| Clipsmith `skills/ai-clipping/SKILL.md` | Comes with the fork; lets Claude Code drive the engine interactively | Review with the fork |
| `clipping-agency-skill` rubric | Content for our `clip-selection` skill pack | Copy text with attribution (MIT) |
| `reverse-niche-skill` method | Competitor research method on the official API | Phase 4 |
| `remotion-dev/skills` (official) | Only if Remotion is adopted. **GitHub detects no license file (Stage F check)**; confirm the terms before use | Deferred |
| `kirbah/mcp-youtube` | Official-API YouTube MCP for interactive research | Phase 4, after a storage check |

Proposed **custom** skill packs are in [04](04-skills-and-models.md#custom-skill-packs).
