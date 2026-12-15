"""Per-story shot index: what the authorised source recording shows around a story, found by the app (scene cuts + 'is a person on screen'), cached with hashes so a B-roll choice can be reproduced.
Needs the renderer fork's Python (OpenCV)."""
from __future__ import annotations
import json, subprocess
from pathlib import Path


class ShotIndexError(RuntimeError):
    pass


def index_window(video: str, start: float, end: float, outdir: Path, fork_python: Path | None = None, scene: float = 0.30) -> dict:
    from engine_adapter.profiles import CLIPSMITH_ROOT
    py = fork_python or CLIPSMITH_ROOT / ".venv" / "Scripts" / "python.exe"
    script = Path(__file__).resolve().parents[1] / "engine_adapter" / "shot_index.py"
    if not py.is_file():
        raise ShotIndexError("the shot finder (the renderer fork's Python with OpenCV) is not available")
    if not Path(video).is_file():
        raise ShotIndexError("the source recording is missing")
    r = subprocess.run([str(py), str(script), str(video), f"{start:.3f}", f"{end:.3f}", str(outdir), "--scene", str(scene)], capture_output=True, text=True, timeout=900)
    if r.returncode:
        raise ShotIndexError("shot indexing failed: " + (r.stderr or r.stdout)[-300:])
    idx = json.loads(r.stdout.strip().splitlines()[-1])
    (Path(outdir) / "shot-index.json").write_text(json.dumps(idx, indent=1), encoding="utf-8")
    return idx
