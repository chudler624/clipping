# 07 — Video Production

> Synthesis of [research/D-video-production.md](research/D-video-production.md) and the Clipsmith source
> inspection ([research/C-repositories.md](research/C-repositories.md) §4.1). **Nothing has been rendered yet.**
> All timings are assumptions until PoC Task 5.

## Principle

**The AI decides *what*; deterministic code decides *how*.**
- The LLM outputs selections and creative parameters as schema-validated JSON.
- The renderer owns every FFmpeg argument, and the AI never writes shell commands.
- Every render is reproducible from (source hash, edit plan, template version, tool versions).

## Rendering foundation: FFmpeg + libass (Remotion deferred)

| Option | Speed per 45 s clip (ASSUMPTION) | Quality ceiling | Complexity | Decision |
|---|---|---|---|---|
| **FFmpeg filtergraph + ASS captions** (Clipsmith already does this) | ~20–40 s (x264 slow); ~8–15 s NVENC | Word-level karaoke, pop/scale, color emphasis, outlines, hook boxes | Low–medium | **Primary** |
| Remotion 4.x | ~2–4 min (headless Chrome) | Highest (kinetic type, emoji, gradients, React templates) | Node + Chrome + license check | Deferred: only if a GO decision shows motion templates measurably help |
| MoviePy / PyAV | Slow / low-level | Medium | Medium | Not used |

The brief prefers one primary engine; that engine is FFmpeg. Remotion's license allows a solo operator (free for
individuals and companies with ≤ 3 employees). Its FAQ says "4-person threshold", which conflicts, and
the license changes in 5.0. It stays an optional second backend behind the same edit plan.

## Pipeline stages

| Stage | Tool | Notes |
|---|---|---|
| Transcribe | faster-whisper `large-v3-turbo`, fp16, word timestamps, Silero VAD | ~2–4 min per hour of audio (ASSUMPTION). INT8 disabled on Blackwell. Smoke test 60 s first |
| Shots | PySceneDetect | Merge shots < 0.5 s |
| Faces and speaker | OpenCV YuNet tracklets at ~5 fps; mouth-motion × audio-energy correlation picks the speaker; hysteresis ≥ 1.5 s | Clipsmith `faces.py` implements YuNet tracks, mouth motion, smoothing, dead zone, max pan, two-shot stack |
| Layout per shot | `single` (9:16 crop on subject), `split` (two faces → stacked 1080×960 halves), `fit_blur` (no face / screen share / low-res source) | Written into the edit plan |
| Crop path | One Euro or exponential smoothing, ~4% dead zone, max pan speed, hard snap at shot boundaries, eyes at ~35–40% height | Keyframes kept < 200 per clip |
| Tighten | Shrink pauses > 0.35 s to ~0.2 s; cut fillers only if transcribed; cuts at word boundaries ± 20 ms with 4–10 ms audio fades | Clipsmith `tighten.py` |
| Captions | ASS via libass: ≤ 3–4 words per chunk, ≤ 2 lines, active-word highlight, keyword color, OFL fonts (Montserrat / Poppins / Inter); widths measured with Pillow before render | Clipsmith `captions.py` |
| Overlays | Hook text (first ~3 s, inside safe zone); **disclosure** ("#ad · paid promotion") in the first seconds when the campaign requires it | Added by our ops layer if Clipsmith lacks it |
| Audio | 80 Hz high-pass; two-pass `loudnorm` to −14 LUFS integrated, −1 dBTP, LRA 11; no music by default | Music only with a verified license; `sidechaincompress` ducking |
| Encode | Final: `libx264 -preset slow -crf 18`, 1080×1920, 30 fps CFR, yuv420p, BT.709 tags, AAC 192k 48 kHz, `+faststart`. Drafts: `h264_nvenc -preset p5 -cq 21` | Platforms re-encode anyway |

## Safe zones (vendor consensus, not official; verify in each app's preview)

Canvas is 1080×1920.
- **Captions:** inside x 90–900, y 290–1500, with the caption block's bottom at y ≤ 1500.
- **Faces:** keep them out of the bottom 320 px and the right 120 px.
- **Conservative option** (video-to-shorts-skill): x 180–900, y 290–1250.

## Editing styles (templates, chosen by rule, not improvised)

| Template | When chosen | Captions | Motion | Layout |
|---|---|---|---|---|
| `clean_podcast` (**default**) | Interview/advice/business content; campaign brief silent on style | 3-word chunks, white + one accent color, mid-lower placement | Punch-in 1.0→1.1 on emphasis only (≤ 1 per 8 s) | single / split |
| `high_energy` | Humor, conflict, contrarian; younger-skewing niche | 1–2-word pops, keyword color, slight scale pop | Punch-ins on beats (≤ 1 per 4 s) | single |
| `educational` | Advice/surprising-fact with numbers | 3–4-word chunks; numbers emphasized; optional title bar | Minimal | single / fit_blur |
| `minimal_interview` | Emotional/story clips; premium brands | Sentence-case, smaller, no color pops | None | single |
| `multi_speaker` | Conflict/debate with frequent turns | Speaker-colored captions | None | split |

- **Rule of restraint:** default to `clean_podcast`. Effects are added only where the template allows; no
  B-roll, SFX or music in the PoC. Originality comes from editorial structure (below), not from effects.
- **Selection:** a deterministic rule maps the clip's `pattern_type`, the campaign brief and the source format to
  a template.
- **Variation:** the learning loop may later vary templates as an explicit experiment arm, not randomly.

## Meaningful edits: transformation features {#transformation}

*(Added after the Stage D review.)* The platforms' own policies say captions, subtitles, credits and template
punch-ins **do not** make content original (YouTube Oct 2026; Instagram Apr 2026). Effects cannot meet the
"meaningful edit" bar. Editorial structure can. These features are rotated by rule in the market test and logged
per post, so their effect on reach (especially % non-followers) can be compared:

| Feature | What it adds | Implementation |
|---|---|---|
| **Context card** | 2–3 s opening card or lower-third: who is speaking, why this moment matters ("Ex-Google PM on why most startups die") | Hook-text overlay generated by Sonnet, truthfulness-checked by the critic |
| **Setup → payoff structure** | Joins a setup and its payoff from different parts of the episode into one coherent clip | Clipsmith already supports up to 3 joined segments (`select.py` rules) |
| **Series framing** | A recurring series identity across posts ("Founder Lessons #12"), consistent with the account's niche identity | Template field + caption convention |
| **Per-platform variants** | Different hook text, caption and cut length per platform instead of identical uploads | Packaging step emits 3 variants |
| **Commentary card** (Phase 3+) | A short original text takeaway at the end ("The lesson: …") | Optional; only if the brief allows |

Whether *authorized* clips are exempt from originality systems is UNKNOWN. These features are the plan's test of
it, and the diagnostics (non-follower reach, Shorts-feed share) are how we'll know.

## Natural-language revisions (Phase 3)

Owner requests map to edit-plan or config changes, never to free-form commands:

| Request | Change |
|---|---|
| "Start two seconds earlier" | `segments[0].in -= 2.0`, then snap to a word boundary |
| "Fewer zooms" | Template `zoom_max_per_8s -= 1` for this clip |
| "Different caption style" | `captions.style = <next template>` |
| "Remove music" | `audio.music = null` |
| "Better framing" | Re-run the reframe stage with a tighter dead zone, or force `split`/`single` for a shot range |
| "More professional" | `style_template = clean_podcast` or `minimal_interview` |

An LLM (Haiku/Sonnet) converts the sentence into a **JSON patch** that is validated against the edit-plan schema.
The patched plan is re-rendered.

## Edit plan (EDL) schema, v1 sketch {#edl}

```json
{
  "version": 1, "id": "clip_0007",
  "source": {"path": "...", "sha256": "...", "width": 1920, "height": 1080, "fps": 29.97},
  "rights": {"campaign_id": "...", "evidence": "brief_sha256"},
  "segments": [{"in": 812.40, "out": 829.10, "layout": "single",
                "crop_keyframes": [{"t": 0.0, "cx": 0.46, "cy": 0.38, "zoom": 1.0}], "background": "blur"}],
  "cuts": [{"src_in": 820.2, "src_out": 820.9, "reason": "silence"}],
  "captions": {"template": "clean_podcast", "font": "Montserrat-ExtraBold", "max_words": 3,
               "words": [{"w": "Honestly", "s": 0.00, "e": 0.41, "emph": false}]},
  "zooms": [{"t": 6.2, "dur": 0.4, "to": 1.10, "ease": "out_cubic"}],
  "overlays": [{"type": "hook_text", "text": "...", "t": 0.0, "dur": 3.0, "pos": "safe_top"},
               {"type": "disclosure", "text": "#ad · paid promotion", "t": 0.0, "dur": 3.0, "pos": "safe_top_right"}],
  "audio": {"highpass_hz": 80, "loudnorm": {"I": -14, "TP": -1, "LRA": 11, "two_pass": true}, "music": null, "fade_ms": 6},
  "export": {"profile": "final_x264", "w": 1080, "h": 1920, "fps": 30, "crf": 18},
  "qa": {"min_dur": 15, "max_dur": 90, "safe_box": [90, 290, 900, 1500]}
}
```

In the PoC, Clipsmith's internal config plays this role. Our adapter exports the equivalent fields to the ledger
(`clip.config_hash`) so renders are reproducible. A standalone EDL renderer is only built if the fork is replaced
([05](05-system-architecture.md) §9).

## Quality assurance {#qa}

**Technical (deterministic, automatic):**

| Check | Tool | Pass criterion |
|---|---|---|
| Container | `ffprobe` | 1080×1920, 30 fps CFR, H.264 High yuv420p, BT.709, one AAC 48 kHz stream; duration within campaign limits and ± 0.1 s of plan |
| Black frames | `blackdetect=d=0.2:pix_th=0.10` | none > 0.2 s |
| Frozen frames | `freezedetect=n=-60dB:d=1.0` | none > 1.0 s (flag) |
| Silence | `silencedetect=n=-45dB:d=1.5` | none > 1.5 s mid-clip; head/tail < 0.3 s |
| Loudness | `ebur128=peak=true` | −14 ± 1 LUFS; TP ≤ −1.0 dBTP |
| Clipping | `astats` | zero samples at 0 dBFS |
| Letterbox | `cropdetect` on samples | no bars > 2% |
| Caption overflow | Pillow width with actual font | every line ≤ safe width; ≤ 2 lines; no word on screen < 120 ms |
| Face in frame | YuNet on 1 fps of output | face center inside safe box ≥ 90% of sampled frames for `single` shots |
| Cut hygiene | Edit plan vs word timings | no cut mid-word (> 80 ms from a word boundary) |
| Source resolution | `ffprobe` | warn if source < 1080p with zoom > 1.5× |
| Campaign | Rules YAML | duration, disclosure overlay present, platform eligible, required mentions in caption |

**Creative (advisory, then human):**
- qwen3.5:9b looks at ~6 frames plus a contact sheet. It can catch an off-center face, a caption over a face,
  illegible text or a wrong layout. It **cannot** catch motion jitter, audio problems, sync, timing, mid-word cuts
  or misrepresentation.
- The owner's review is the final gate: first 3 s and last 3 s, framing and the hook-text truthfulness flag.

**Auto-repair (Phase 3):**

| Failure | Repair |
|---|---|
| Loudness out of range | Re-run loudnorm |
| Caption overflow | Reduce `max_words` |
| Face off-center | Force `fit_blur` for that shot |
| Mid-word cut | Re-snap boundary |

Maximum 2 attempts; then the clip goes to human review with the QA report.

## Compute estimate per 1-hour episode (~10 clips; ASSUMPTION)

| Stage | Estimate |
|---|---|
| Transcription | 2–4 min |
| Scene/face analysis | 3–8 min |
| Selection | Claude: ~1–3 min wall-clock; local: 2–10 min |
| Rendering + QA | ~5–8 min |
| **Total** | **~15–25 min**, plus the owner's review (5–10 min per episode) |
