"""Story Edit in the engine adapter: request validation, hand-off of zooms/graphics to the renderer (fork patch 11), and the dialogue-first audio mix.

The renderer (fork) draws the pictures. This module never decides what to show: it checks that a plan is well-formed, that every audio file it
names is the exact file that was cleared (sha256), mixes sound around the UNTOUCHED dialogue, loudness-matches the result to the dialogue-only
control, and reports measurements of the file it actually produced. The video stream is copied bit-for-bit by the audio step.
"""
from __future__ import annotations
import hashlib, json, re, subprocess
from pathlib import Path
from .profiles import PROJECT_ROOT

ZOOM_KEYS = {"start", "end", "zoom", "ramp", "fx", "fy"}
GRAPHIC_KEYS = {"kind", "start", "end", "figure", "label", "heading", "body", "palette", "position_x", "position_y", "scale"}
STORY_FIELDS = {"zooms", "graphics", "audio", "cutaways"}
CUTAWAY_KEYS = {"kind", "start", "end", "src_start", "focus_x", "asset_id", "title", "path", "sha256", "rights_state", "label"}
WIDE_KEYS = {"kind", "start", "end", "title", "label"}
AUDIO_FIELDS = {"music", "sfx", "ducking"}
MUSIC_KEYS = {"asset_id", "title", "path", "sha256", "start_s", "level_db_under_dialogue", "fade_in_s", "fade_out_s", "rights_state", "lowpass_hz", "highpass_hz"}
SFX_KEYS = {"asset_id", "title", "path", "sha256", "t", "db", "why"}
DUCK_KEYS = {"threshold", "ratio", "attack_ms", "release_ms"}
DEFAULT_DUCK = {"threshold": 0.04, "ratio": 4, "attack_ms": 25, "release_ms": 450}     # measured on a real clip: the earlier 0.12 / 2.5 ducked only about 1 dB, so "ducks under speech" was not true
LEGACY_DUCK = {"threshold": 0.12, "ratio": 2.5, "attack_ms": 40, "release_ms": 700}      # what versions rendered before 2026-12-15 used; kept so their records stay readable
LUFS_TOL = 0.25


def _am():
    """clipcore.audio_mix (project code), imported when first needed so request validation does not depend on the project root being importable."""
    import sys
    if str(PROJECT_ROOT) not in sys.path:
        sys.path.insert(0, str(PROJECT_ROOT))
    from clipcore import audio_mix
    return audio_mix


class StoryError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(f"{code}: {message}")
        self.code, self.message = code, message


def _num(v, lo, hi, what):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not lo <= v <= hi:
        raise StoryError("story", f"{what} must be a number between {lo} and {hi}")
    return float(v)


def _inside(p: Path, roots: list[Path]) -> bool:
    rp = p.resolve()
    return any(rp.is_relative_to(r.resolve()) for r in roots)


def asset_roots(storage_root: Path) -> list[Path]:
    return [PROJECT_ROOT / "assets", Path(storage_root) / "assets"]


def _file(d: dict, roots: list[Path], what: str) -> dict:
    p = d.get("path")
    if not isinstance(p, str) or not Path(p).is_absolute() or ".." in Path(p).parts or not _inside(Path(p), roots):
        raise StoryError("story_audio_path", f"{what}: the file must be an absolute path inside the asset library")
    if not re.fullmatch(r"[0-9a-f]{64}", str(d.get("sha256", ""))):
        raise StoryError("story_audio_hash", f"{what}: sha256 is required")
    return {"path": p, "sha256": d["sha256"]}


def validate_story(story, storage_root: Path) -> dict:
    """Strict shape check. (The renderer re-validates the zooms/graphics against the real clip duration; rights are decided by the app and re-checked by hash here.)"""
    if not isinstance(story, dict):
        raise StoryError("story", "story must be an object")
    extra = set(story) - STORY_FIELDS
    if extra:
        raise StoryError("story", f"unexpected story field(s): {sorted(extra)}")
    out: dict = {}
    zs = story.get("zooms") or []
    gs = story.get("graphics") or []
    if not isinstance(zs, list) or not isinstance(gs, list) or len(zs) > 12 or len(gs) > 12:
        raise StoryError("story", "zooms and graphics must be lists of at most 12")
    out["zooms"] = []
    for z in zs:
        if not isinstance(z, dict) or set(z) - ZOOM_KEYS or not {"start", "end", "zoom"} <= set(z):
            raise StoryError("story", f"a zoom needs start, end and zoom and only {sorted(ZOOM_KEYS)}")
        out["zooms"].append({k: _num(v, 0, 1000, f"zoom.{k}") for k, v in z.items()})
    out["graphics"] = []
    for g in gs:
        if not isinstance(g, dict) or set(g) - GRAPHIC_KEYS or g.get("kind") not in ("stat", "card"):
            raise StoryError("story", f"a graphic needs kind stat or card and only {sorted(GRAPHIC_KEYS)}")
        gg = {}
        for k, v in g.items():
            if k in ("start", "end", "position_x", "position_y", "scale"):
                gg[k] = _num(v, 0, 1000, f"graphic.{k}")
            else:
                if not isinstance(v, str) or re.search(r"[\x00-\x1f\x7f]", v) or len(v) > 160:
                    raise StoryError("story", f"graphic.{k} must be plain text of at most 160 characters")
                gg[k] = v
        out["graphics"].append(gg)
    cuts = story.get("cutaways") or []
    if not isinstance(cuts, list) or len(cuts) > 6:
        raise StoryError("story", "cutaways must be a list of at most 6")
    if cuts:
        roots = asset_roots(storage_root)
        out["cutaways"] = []
        for c in cuts:
            if isinstance(c, dict) and c.get("kind") == "wide":      # the same moment of the same shot shown whole: no file, no source time, nothing borrowed
                if set(c) - WIDE_KEYS or not {"start", "end"} <= set(c):
                    raise StoryError("story", f"a wide view needs start and end and only {sorted(WIDE_KEYS)}")
                a, b = _num(c["start"], 0, 1000, "cutaway.start"), _num(c["end"], 0, 1000, "cutaway.end")
                if not 0.8 <= b - a <= 5.0:
                    raise StoryError("story", "a cutaway must last 0.8 to 5 seconds")
                out["cutaways"].append({"kind": "wide", "start": a, "end": b, "title": str(c.get("title", ""))[:160], "label": str(c.get("label", ""))[:160]})
                continue
            if isinstance(c, dict) and c.get("kind", "shot") != "shot":
                raise StoryError("story", f"unknown cutaway kind {c.get('kind')!r}")
            if not isinstance(c, dict) or set(c) - CUTAWAY_KEYS or not {"start", "end", "src_start", "focus_x", "path", "sha256"} <= set(c):
                raise StoryError("story", f"a cutaway needs start, end, src_start, focus_x, path and sha256 and only {sorted(CUTAWAY_KEYS)}")
            a, b = _num(c["start"], 0, 1000, "cutaway.start"), _num(c["end"], 0, 1000, "cutaway.end")
            if not 0.8 <= b - a <= 5.0:
                raise StoryError("story", "a cutaway must last 0.8 to 5 seconds")
            if Path(str(c["path"])).suffix.lower() not in (".mp4", ".mov", ".webm"):
                raise StoryError("story", "a cutaway shot must be a video file")
            out["cutaways"].append({**_file(c, roots, "cutaway shot"), "start": a, "end": b, "src_start": _num(c["src_start"], 0, 100000, "cutaway.src_start"), "focus_x": _num(c["focus_x"], 0, 1, "cutaway.focus_x"),
                                    "asset_id": str(c.get("asset_id", ""))[:64], "title": str(c.get("title", ""))[:160], "rights_state": str(c.get("rights_state", ""))[:40], "label": str(c.get("label", ""))[:160]})
    au = story.get("audio")
    if au:
        if not isinstance(au, dict) or set(au) - AUDIO_FIELDS:
            raise StoryError("story", f"audio may only contain {sorted(AUDIO_FIELDS)}")
        roots = asset_roots(storage_root)
        a: dict = {}
        m = au.get("music")
        if m:
            if not isinstance(m, dict) or set(m) - MUSIC_KEYS:
                raise StoryError("story", f"music may only contain {sorted(MUSIC_KEYS)}")
            mm = {**_file(m, roots, "music"), "asset_id": str(m.get("asset_id", ""))[:64], "title": str(m.get("title", ""))[:160], "rights_state": str(m.get("rights_state", ""))[:40],
                  "start_s": _num(m.get("start_s", 0), 0, 3600, "music.start_s"), "level_db_under_dialogue": _num(m.get("level_db_under_dialogue", -17), -40, -6, "music.level_db_under_dialogue"),
                  "fade_in_s": _num(m.get("fade_in_s", 1.0), 0, 5, "music.fade_in_s"), "fade_out_s": _num(m.get("fade_out_s", 1.5), 0, 5, "music.fade_out_s")}
            if "lowpass_hz" in m:       # keeps the bed out of the consonant (sibilance) range so words stay crisp
                mm["lowpass_hz"] = _num(m["lowpass_hz"], 1500, 12000, "music.lowpass_hz")
            if "highpass_hz" in m:
                mm["highpass_hz"] = _num(m["highpass_hz"], 20, 400, "music.highpass_hz")
            a["music"] = mm
        sfx = au.get("sfx") or []
        if not isinstance(sfx, list) or len(sfx) > 8:
            raise StoryError("story", "at most 8 sound effects")
        a["sfx"] = []
        for e in sfx:
            if not isinstance(e, dict) or set(e) - SFX_KEYS or "t" not in e:
                raise StoryError("story", f"a sound effect needs t and only {sorted(SFX_KEYS)}")
            a["sfx"].append({**_file(e, roots, "sound effect"), "asset_id": str(e.get("asset_id", ""))[:64], "title": str(e.get("title", ""))[:160], "why": str(e.get("why", ""))[:200],
                             "t": _num(e["t"], 0, 1000, "sfx.t"), "db": _num(e.get("db", -12), -40, 0, "sfx.db")})
        d = au.get("ducking") or {}
        if set(d) - DUCK_KEYS:
            raise StoryError("story", f"ducking may only contain {sorted(DUCK_KEYS)}")
        a["ducking"] = {**DEFAULT_DUCK, **{k: _num(v, 0, 5000, f"ducking.{k}") for k, v in d.items()}}
        if a.get("music") or a["sfx"]:
            out["audio"] = a
    return out


def to_engine(story: dict) -> dict | None:
    """What the renderer (fork patch 11) is given: pictures only."""
    s = {k: story[k] for k in ("zooms", "graphics") if story.get(k)}
    if story.get("cutaways"):
        s["cutaways"] = [{"kind": "wide", "start": c["start"], "end": c["end"]} if c.get("kind") == "wide" else
                         {"start": c["start"], "end": c["end"], "src_start": c["src_start"], "focus_x": c["focus_x"], "file": c["path"]} for c in story["cutaways"]]
    return s or None


def story_reached_renderer(moments_final: Path, engine_story: dict) -> bool:
    """True only if the renderer's own record of the moment carries exactly the story we asked for (it once silently dropped it, and the job still 'succeeded')."""
    try:
        m = json.loads(Path(moments_final).read_text(encoding="utf-8"))
        return bool(m) and m[0].get("story") == engine_story
    except (OSError, ValueError, IndexError, AttributeError):
        return False


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def verify_files(audio: dict) -> list[str]:
    """Problems with the audio files: missing, or not the exact (cleared) file. A mismatched file is never mixed."""
    probs = []
    items = ([audio["music"]] if audio.get("music") else []) + list(audio.get("sfx") or [])
    for it in items:
        p = Path(it["path"])
        if not p.is_file():
            probs.append(f"{it.get('title') or p.name}: file is missing")
        elif sha256_file(p) != it["sha256"]:
            probs.append(f"{it.get('title') or p.name}: file does not match the hash that was cleared")
    return probs


def verify_cutaways(story: dict) -> list[str]:
    """Problems with the cutaway shot files: missing, or not the exact (cleared) file. A mismatched shot is never rendered."""
    probs = []
    for c in story.get("cutaways") or []:
        if c.get("kind") == "wide":
            continue
        p = Path(c["path"])
        if not p.is_file():
            probs.append(f"{c.get('title') or p.name}: shot file is missing")
        elif sha256_file(p) != c["sha256"]:
            probs.append(f"{c.get('title') or p.name}: shot file does not match the hash that was cleared")
    return probs


def _run(cmd: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True)


FMT = "aformat=sample_rates=48000:channel_layouts=stereo"


def build_graph(duration: float, audio: dict, music_gain_db: float | None, trim_db: float, mute_dialogue: bool = False) -> str:
    """Input 0 = the rendered video (dialogue), then music (if any, looped), then one input per effect. Dialogue is mixed in unchanged.
    ``mute_dialogue`` renders the SAME mix with the speech silenced (the music is still ducked by it): that is the exact signal the mix added, used to measure it."""
    m, dk = audio.get("music"), audio["ducking"]
    sfx = audio.get("sfx") or []
    g = [f"[0:a]{FMT},asplit=2[d][key]" if m else f"[0:a]{FMT}[d]"]
    labels = ["[d]"]
    if mute_dialogue:
        g.append("[d]volume=0[d0]")
        labels = ["[d0]"]
    idx = 1
    if m:
        fo = max(0.0, duration - m["fade_out_s"])
        eq = (f",highpass=f={m['highpass_hz']:.0f}" if m.get("highpass_hz") else "") + (f",lowpass=f={m['lowpass_hz']:.0f}" if m.get("lowpass_hz") else "")
        g.append(f"[1:a]{FMT},atrim=start={m['start_s']:.3f}:duration={duration:.3f},asetpts=PTS-STARTPTS{eq},volume={music_gain_db:.2f}dB,"
                 f"afade=t=in:st=0:d={m['fade_in_s']},afade=t=out:st={fo:.3f}:d={m['fade_out_s']}[m]")
        g.append(f"[m][key]sidechaincompress=threshold={dk['threshold']}:ratio={dk['ratio']}:attack={dk['attack_ms']}:release={dk['release_ms']}:makeup=1[md]")
        labels.append("[md]")
        idx = 2
    for i, e in enumerate(sfx):
        ms = int(round(e["t"] * 1000))
        g.append(f"[{idx + i}:a]{FMT},volume={e['db']}dB,adelay={ms}|{ms},atrim=duration={duration:.3f}[s{i}]")
        labels.append(f"[s{i}]")
    g.append(f"{''.join(labels)}amix=inputs={len(labels)}:duration=first:normalize=0:dropout_transition=0,volume={trim_db:.3f}dB,"
             f"alimiter=limit={_am().LIMIT}:level=disabled,aresample=48000,asetpts=N/SR/TB[a]")
    return ";".join(g)


def _frames_db(path: Path, rate: int = 8000, frame_s: float = 0.1) -> list[float]:
    """Level (dBFS RMS) of each 100 ms frame of the file's audio, mono at 8 kHz."""
    import array, math
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-map", "0:a", "-ac", "1", "-ar", str(rate), "-f", "s16le", "-"], capture_output=True)
    x = array.array("h"); x.frombytes(r.stdout[: len(r.stdout) // 2 * 2])
    n = int(rate * frame_s); out = []
    for i in range(len(x) // n):
        blk = x[i * n:(i + 1) * n]
        m = math.sqrt(sum(v * v for v in blk) / n) / 32768
        out.append(20 * math.log10(m) if m > 1e-6 else -120.0)
    return out


def _median(v: list[float]) -> float | None:
    v = sorted(v)
    return None if not v else (v[len(v) // 2] if len(v) % 2 else (v[len(v) // 2 - 1] + v[len(v) // 2]) / 2)


def measure_mix(video: Path, out: Path, audio: dict, duration: float, music_gain_db: float | None, trim_db: float, inputs: list[str]) -> dict:
    """Measure what the mix ADDED, exactly: render the same mix with the speech silenced (the bed is still ducked by it) and compare its level with the dialogue, frame by frame.
    Measurements only: they say how loud and how ducked, not how it sounds."""
    stem = out.with_name(out.stem + ".added-stem.wav")
    cmd = ["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", build_graph(duration, audio, music_gain_db, trim_db, mute_dialogue=True), "-map", "[a]", "-t", f"{duration:.3f}", str(stem)]
    r = _run(cmd)
    if r.returncode:
        return {"method": "stem: the same mix with the dialogue muted", "error": r.stderr[-300:]}
    try:
        dlg, add = _frames_db(video), _frames_db(stem)
    finally:
        stem.unlink(missing_ok=True)
    n = min(len(dlg), len(add))
    dlg, add = dlg[:n], add[:n]
    near_sfx = [any(abs(i * 0.1 + 0.05 - e["t"]) < 0.8 for e in (audio.get("sfx") or [])) for i in range(n)]
    speech = [i for i in range(n) if dlg[i] >= -32 and not near_sfx[i]]
    pause = [i for i in range(n) if dlg[i] <= -50 and not near_sfx[i] and 0.5 < i * 0.1 < duration - 1.6]       # inside the fades, not at the very ends
    ds, as_ = _median([dlg[i] for i in speech]), _median([add[i] for i in speech])
    ap = _median([add[i] for i in pause])
    peak = max(add) if add else None
    return {"method": "stem: the same mix with the dialogue muted", "speech_frames": len(speech), "pause_frames": len(pause),
            "dialogue_speech_db": None if ds is None else round(ds, 1), "added_speech_db": None if as_ is None else round(as_, 1), "added_pause_db": None if ap is None else round(ap, 1),
            "music_below_dialogue_db": None if ds is None or as_ is None else round(ds - as_, 1),
            "music_in_pauses_below_dialogue_db": None if ds is None or ap is None else round(ds - ap, 1),
            "ducking_db": None if as_ is None or ap is None else round(ap - as_, 1), "added_peak_db": None if peak is None else round(peak, 1)}


def mix(video: Path, out: Path, audio: dict, duration: float) -> dict:
    """Write ``out`` = the video stream copied untouched + dialogue-first audio. Returns what was measured on the written file."""
    probs = verify_files(audio)
    if probs:
        raise StoryError("story_audio_files", "; ".join(probs))
    m, sfx = audio.get("music"), audio.get("sfx") or []
    control = _am().loudness(video)
    if control["I"] is None:
        raise StoryError("story_audio", "could not measure the dialogue-only loudness")
    target = control["I"]
    mg = None
    track = None
    if m:
        track = _am().loudness(Path(m["path"]))["I"]
        if track is None:
            raise StoryError("story_audio", "could not measure the music loudness")
        mg = target + m["level_db_under_dialogue"] - track            # the track sits level_db_under_dialogue LU below the dialogue, before ducking
    inputs = ["-i", str(video)] + (["-stream_loop", "-1", "-i", m["path"]] if m else []) + [x for e in sfx for x in ("-i", e["path"])]
    out.parent.mkdir(parents=True, exist_ok=True)

    def render(trim: float) -> None:
        cmd = ["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", build_graph(duration, audio, mg, trim), "-map", "0:v:0", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
               "-ar", "48000", "-t", f"{duration:.3f}", "-map_chapters", "-1", "-map_metadata", "-1", "-dn", "-sn", "-movflags", "+faststart", str(out)]
        r = _run(cmd)
        if r.returncode:
            raise StoryError("story_audio", "ffmpeg failed: " + r.stderr[-400:])

    trim = 0.0
    render(trim)
    meas = _am().loudness(out)
    for _ in range(3):
        if meas["I"] is None or abs(meas["I"] - target) <= LUFS_TOL:
            break
        trim += target - meas["I"]
        render(trim)
        meas = _am().loudness(out)
    mixm = measure_mix(video, out, audio, duration, mg, trim, inputs)
    return {"mix": mixm, "dialogue_only_lufs": target, "final_lufs": meas["I"], "final_true_peak_dbtp": meas["TP"], "lufs_delta": None if meas["I"] is None else round(meas["I"] - target, 2),
            "gain_trim_db": round(trim, 2), "music_gain_db": None if mg is None else round(mg, 2), "music_track_lufs": track,
            "ducking": audio["ducking"] if m else None, "sfx_placed": [{"t": e["t"], "db": e["db"], "asset_id": e["asset_id"]} for e in sfx],
            "video_md5_before": _am().video_md5(video), "video_md5_after": _am().video_md5(out), "audio_packets": _am().audio_packet_check(out)}
