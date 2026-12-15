"""Cut a few real alternate shots (the host listening / smiling) out of the campaign-authorised Serhant episode, as small silent video files for the asset library.

Why this exists: a Story Edit cutaway must show REAL footage from authorised material, never generated or stock footage that pretends to be the subject.
The episode has two close cameras. The program cut shows the host for a moment while the guest is speaking; those are the shots used here.
The shot times were found by scene detection over the whole episode and then checked by eye (frames in tmp/broll are not kept).

Run with the Clipsmith fork's Python (it has OpenCV for the face position):  C:/dev/clipsmith/.venv/Scripts/python.exe scripts/make_serhant_shots.py
Writes assets/broll/serhant/*.mp4 (git-ignored: they are derived from campaign footage) and config/broll/rights/serhant_shots_v1.json (the tracked record).
Nothing is downloaded, uploaded or generated. Existing files are never overwritten.
"""
from __future__ import annotations

import hashlib, json, statistics, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "campaigns" / "serhant-insidedeal" / "source" / "idp-serhant-release-4k.mp4"
SRC_SHA256 = "bd5441f98798895e20df646f084c09343912f1bbef78a538a3b440d1172640d6"          # from campaigns/serhant-insidedeal/evidence/source-verification-2026-12-13.json
OUT = ROOT / "assets" / "broll" / "serhant"
REC = ROOT / "config" / "broll" / "rights" / "serhant_shots_v1.json"

SHOTS = {
    "host_smiling_listening_1717": {"title": "Host listening, smiling (episode 28:37)", "start": 1717.85, "end": 1719.65, "tags": ["listening", "smile", "reaction", "host"], "scene": "close shot of the host, mouth closed or smiling, while the guest speaks"},
    "host_laughing_1712": {"title": "Host laughing (episode 28:32)", "start": 1712.15, "end": 1713.75, "tags": ["laugh", "reaction", "host"], "scene": "close shot of the host laughing while the guest speaks"},
    "host_smiling_2873": {"title": "Host smiling (episode 47:53)", "start": 2873.08, "end": 2874.25, "tags": ["smile", "listening", "reaction", "host"], "scene": "close shot of the host smiling while the guest speaks"},
}


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def face_focus(mp4: Path) -> float:
    """Median horizontal centre of the face (0-1 of the frame width) over a few frames, found by the same detector the renderer's reframing uses."""
    sys.path.insert(0, "C:/dev/clipsmith/scripts")
    import cv2
    from clipper import faces
    det = faces.get_detector()
    cap = cv2.VideoCapture(str(mp4))
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    xs = []
    for i in range(2, max(3, n - 2), max(1, n // 6)):
        cap.set(cv2.CAP_PROP_POS_FRAMES, i)
        ok, fr = cap.read()
        if not ok:
            continue
        h, w = fr.shape[:2]
        small = cv2.resize(fr, (faces.DET_W, int(h * faces.DET_W / w)))
        ds = det(small)
        if ds:
            b = max(ds, key=lambda d: d["score"])["box"]
            xs.append((b[0] + b[2] / 2) / small.shape[1])
    cap.release()
    if not xs:
        raise SystemExit(f"no face found in {mp4.name}")
    return round(statistics.median(xs), 3)


def main() -> None:
    assert SRC.is_file(), SRC
    OUT.mkdir(parents=True, exist_ok=True)
    REC.parent.mkdir(parents=True, exist_ok=True)
    files = {}
    for sid, s in SHOTS.items():
        mp4 = OUT / f"{sid}.mp4"
        if not mp4.exists():
            subprocess.run(["ffmpeg", "-v", "error", "-n", "-ss", f"{s['start']}", "-i", str(SRC), "-t", f"{s['end'] - s['start']:.3f}", "-an", "-c:v", "libx264", "-crf", "14", "-preset", "slow", "-pix_fmt", "yuv420p", str(mp4)], check=True)
        dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(mp4)], capture_output=True, text=True).stdout)
        fx = face_focus(mp4)
        files[sid] = {"file": f"assets/broll/serhant/{sid}.mp4", "type": "broll", "title": s["title"], "sha256": sha256_file(mp4), "duration_s": round(dur, 3), "source_start_s": s["start"], "source_end_s": s["end"],
                      "scene": s["scene"], "tags": s["tags"], "subject": "Sam Schneider (host), as identified by the campaign description", "focus_x": fx}
        print(sid, round(dur, 2), "s focus_x", fx, files[sid]["sha256"][:12])
    rec = {"id": "serhant_shots_v1", "kind": "broll", "created": "2026-12-15",
           "creator": "The Inside Deal (episode with Ryan Serhant); footage supplied by the campaign",
           "source": {"file": "campaigns/serhant-insidedeal/source/idp-serhant-release-4k.mp4", "sha256": SRC_SHA256, "duration_s": 3074.333, "evidence": "campaigns/serhant-insidedeal/evidence/source-verification-2026-12-13.json"},
           "license": "Campaign-provided episode footage. The official Inside Deal brief lists this episode as the campaign's source footage (owner statement 2026-12-13 and the owner's transcription of the brief, 2026-12-14). The system could not read the brief document itself (Google sign-in), so the authorisation is the owner's statement, not independently verified.",
           "provenance": "Verbatim excerpt cut from the source file with FFmpeg (re-encoded at CRF 14, audio removed). Nothing generated, nothing from another creator, no stock footage.",
           "commercial_use": "unknown", "synchronization_allowed": "yes", "modification_allowed": "yes", "attribution_required": "yes", "attribution_text": "Credit The Inside Deal in the caption (a campaign requirement).",
           "has_lyrics": "no", "restrictions": "The shot shows the host at a different moment of the same conversation. It must not be presented as a reaction to what the guest is saying, nor as footage of anything being discussed. Campaign rules on use of the footage in a Story Edit are not stated in the brief; the owner confirms before posting.",
           "files": files}
    REC.write_text(json.dumps(rec, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("wrote", REC)


if __name__ == "__main__":
    main()
