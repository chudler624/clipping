"""Generate the ORIGINAL (synthesised) sound effects and music beds for Story Edit with FFmpeg lavfi. No third-party material, $0, deterministic recipe.
Everything here is synthetic: the effects are intentionally simple and restrained, and NOBODY HAS LISTENED to them on this machine's behalf (only measured: duration, peak, level).
Outputs go to assets/audio/sfx/*.wav and assets/audio/original/*.mp3 (git-ignored); rights records are written to config/audio/rights/story_assets_v1.json (tracked).
    .venv/Scripts/python.exe scripts/make_story_assets.py"""
from __future__ import annotations
import hashlib, json, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SFX = ROOT / "assets" / "audio" / "sfx"
MUS = ROOT / "assets" / "audio" / "original"
SR = 48000


def ff(args: list[str]) -> None:
    r = subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", *args], capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(r.stderr[-600:])


def sine_env(freq: str, dur: float, attack: float, decay_tau: float, amp: float) -> str:
    return f"aevalsrc='{amp}*sin(2*PI*({freq})*t)*min(t/{attack},1)*exp(-t/{decay_tau})':s={SR}:d={dur}"


SFX_DEFS = {
    # name: (filtergraph args, mood, purposes, description)
    "camera_shutter": (["-filter_complex",
                        f"anoisesrc=d=0.05:c=white:a=0.6:s={SR},highpass=f=1800,afade=t=out:st=0.0:d=0.05[a];"
                        f"anoisesrc=d=0.09:c=white:a=0.5:s={SR},highpass=f=900,lowpass=f=6000,afade=t=out:st=0.0:d=0.09,adelay=70|70[b];"
                        "[a][b]amix=inputs=2:normalize=0,alimiter=limit=0.7"],
                       "neutral", ["introduce a contextual photograph"], "Two short filtered noise clicks (about 0.16 s), a stylised camera shutter."),
    "soft_reveal_accent": (["-filter_complex", f"{sine_env('660', 1.2, 0.02, 0.35, 0.35)}[a];{sine_env('990', 1.2, 0.02, 0.25, 0.18)}[b];[a][b]amix=inputs=2:normalize=0,lowpass=f=5000"],
                           "positive", ["reveal accent for a meaningful figure or payoff"], "A soft two-partial tonal swell with a short decay (1.2 s)."),
    "subtle_impact": (["-filter_complex", f"{sine_env('55', 0.7, 0.004, 0.15, 0.7)}[a];anoisesrc=d=0.7:c=brown:a=0.25:s={SR},lowpass=f=300,afade=t=out:st=0.05:d=0.5[b];[a][b]amix=inputs=2:normalize=0,alimiter=limit=0.7"],
                       "serious", ["restrained impact on an important statement"], "A low sine thump with a little brown-noise body (0.7 s)."),
    "light_whoosh": (["-filter_complex", f"anoisesrc=d=0.7:c=pink:a=0.5:s={SR},bandpass=f=1800:width_type=h:w=1400,afade=t=in:st=0:d=0.3,afade=t=out:st=0.3:d=0.4,volume=2.6"],
                     "neutral", ["subtle transition between visuals"], "Band-passed pink noise swelling in and out (0.7 s)."),
    "gentle_riser": (["-filter_complex", f"aevalsrc='0.4*sin(2*PI*(260*t+90*t*t))*(t/2.0)':s={SR}:d=2.0,lowpass=f=3500,afade=t=out:st=1.8:d=0.2"],
                     "tension", ["short build into a reveal"], "A 2.0 s rising sine sweep with growing level, ending softly."),
    "transition_tick": (["-filter_complex", f"anoisesrc=d=0.06:c=white:a=0.5:s={SR},bandpass=f=2500:width_type=h:w=2000,afade=t=out:st=0:d=0.06,volume=0.7"],
                        "neutral", ["restrained transition sound"], "A very short filtered click (0.06 s)."),
    "tonal_accent": (["-filter_complex", f"{sine_env('880', 1.0, 0.003, 0.3, 0.3)}[a];{sine_env('1760', 1.0, 0.003, 0.12, 0.1)}[b];[a][b]amix=inputs=2:normalize=0"],
                     "positive", ["short tonal accent on a key word"], "A bell-like pair of partials with a short decay (1.0 s)."),
    "interface_cue": (["-filter_complex", f"{sine_env('1200', 0.1, 0.003, 0.04, 0.35)}[a];{sine_env('1600', 0.12, 0.003, 0.05, 0.35)},adelay=90|90[b];[a][b]amix=inputs=2:normalize=0"],
                      "neutral", ["information or interface cue for a graphic or number"], "Two short rising blips (about 0.2 s)."),
}

# music beds: 45 s, stereo, faded; synthesised pads / plucks. "neutral rhythmic" uses a very soft pulse.
def pad(freqs: list[float], lfo: float) -> str:
    return "+".join(f"0.12*sin(2*PI*{f}*t)*(0.75+0.25*sin(2*PI*{lfo}*t))" for f in freqs)


MUSIC_DEFS = {
    "interview_bed_pad": (f"aevalsrc='{pad([110, 164.8, 220, 277.2], 0.11)}':s={SR}:d=45,lowpass=f=1800", "neutral", ["modern interview bed"], "A warm sustained A-minor pad with a slow tremolo; no melody, no rhythm."),
    "reflective_pad": (f"aevalsrc='{pad([130.8, 196.0, 261.6, 329.6], 0.07)}':s={SR}:d=45,lowpass=f=2200", "reflective", ["reflective or emotional story"], "A slow C-major-seventh pad with a very slow swell."),
    "tension_drone": (f"aevalsrc='0.16*sin(2*PI*55*t)*(0.7+0.3*sin(2*PI*0.09*t))+0.1*sin(2*PI*82.4*t)*(0.6+0.4*sin(2*PI*0.13*t))+0.05*sin(2*PI*58.3*t)':s={SR}:d=45,lowpass=f=700", "tension", ["understated tension before a reveal"], "A low drone with two slowly beating partials; no rhythm."),
    "motivational_pulse": (f"aevalsrc='(0.2*sin(2*PI*(if(lt(mod(t,2),0.5),261.6,if(lt(mod(t,2),1.0),329.6,if(lt(mod(t,2),1.5),392.0,329.6)))*t)))*exp(-mod(t,0.5)*5)+0.08*sin(2*PI*130.8*t)':s={SR}:d=45,lowpass=f=3000", "uplifting", ["motivational or forward-moving story"], "A soft four-note major arpeggio (C-E-G-E) over a low C pad at 120 bpm."),
}


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def measure(p: Path) -> dict:
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(p), "-af", "astats=measure_perchannel=none:measure_overall=Peak_level+RMS_level,ebur128=peak=true", "-f", "null", "-"], capture_output=True, text=True)
    import re
    g = lambda pat: (re.findall(pat, r.stderr) or [None])[-1]
    d = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)], capture_output=True, text=True).stdout.strip()
    return {"duration_s": round(float(d), 3), "peak_db": float(g(r"Peak level dB:\s*(-?[\d.]+)") or 0), "rms_db": float(g(r"RMS level dB:\s*(-?[\d.]+)") or 0)}


def main() -> None:
    SFX.mkdir(parents=True, exist_ok=True); MUS.mkdir(parents=True, exist_ok=True)
    recs = {"id": "story_assets_v1", "creator": "this project (synthesised locally with FFmpeg lavfi by scripts/make_story_assets.py)", "source_url": "none: synthesised",
            "license": "no third-party material; generated on the owner's machine from the recipe in scripts/make_story_assets.py", "commercial_use": True, "synchronization_allowed": True,
            "modification_allowed": True, "attribution_required": False, "has_lyrics": False, "acquired": "2026-12-14", "cost_usd": 0,
            "content_id_risk": "none expected (synthetic, not sampled); not checked",
            "listening_note": "Not listened to by the assistant. Measured only (duration, peak, RMS). The owner should listen before relying on any of these.",
            "campaign_compatibility": {"label": "Experimental audio - not cleared for campaign submission."}, "files": {}}
    for name, (args, mood, purposes, desc) in SFX_DEFS.items():
        out = SFX / f"{name}.wav"
        ff([*args, "-ar", str(SR), "-ac", "2", "-c:a", "pcm_s16le", str(out)])
        m = measure(out)
        recs["files"][name] = {"type": "sfx", "file": f"assets/audio/sfx/{name}.wav", "sha256": sha(out), "mood": mood, "purposes": purposes, "description": desc, **m}
    for name, (src, mood, purposes, desc) in MUSIC_DEFS.items():
        out = MUS / f"{name}.mp3"
        ff(["-filter_complex", f"{src},afade=t=in:st=0:d=2,afade=t=out:st=42:d=3,volume=1.0[a]", "-map", "[a]", "-ar", str(SR), "-ac", "2", "-c:a", "libmp3lame", "-b:a", "192k", str(out)])
        m = measure(out)
        recs["files"][name] = {"type": "music", "file": f"assets/audio/original/{name}.mp3", "sha256": sha(out), "mood": mood, "purposes": purposes, "description": desc, **m}
    (ROOT / "config" / "audio" / "rights" / "story_assets_v1.json").write_text(json.dumps(recs, indent=1), encoding="utf-8")
    for n, f in recs["files"].items():
        print(f"{n:22} {f['type']:6} {f['duration_s']:6.2f}s peak {f['peak_db']:6.1f} dB rms {f['rms_db']:6.1f} dB  {f['sha256'][:10]}")


if __name__ == "__main__":
    main()
