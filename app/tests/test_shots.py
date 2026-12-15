"""The shot index on a real synthetic video made with ffmpeg: three hard cuts between flat colour scenes with no person on screen -> three shots, each with a cached excerpt and a hash."""
import hashlib, shutil, subprocess
from pathlib import Path
import pytest
from backend import shots as SH

try:
    from engine_adapter.profiles import CLIPSMITH_ROOT
    FORK = CLIPSMITH_ROOT / ".venv" / "Scripts" / "python.exe"
except Exception:                                      # pragma: no cover
    FORK = Path("missing")
pytestmark = pytest.mark.skipif(not FORK.is_file() or not shutil.which("ffmpeg"), reason="needs ffmpeg and the renderer fork's Python")


def make_video(p: Path):
    parts = ["color=c=0x204060:s=640x360:d=3", "testsrc2=s=640x360:d=3", "color=c=0xaa7733:s=640x360:d=3"]
    args = ["ffmpeg", "-v", "error", "-y"]
    for s in parts: args += ["-f", "lavfi", "-i", s + ":r=25" if "color" in s or "testsrc" in s else s]
    subprocess.run(args + ["-filter_complex", "concat=n=3:v=1:a=0,format=yuv420p", "-c:v", "libx264", str(p)], check=True)


def test_hard_cuts_become_shots_and_person_free_shots_get_hashed_excerpts(tmp_path):
    v = tmp_path / "src.mp4"; make_video(v)
    idx = SH.index_window(str(v), 0.0, 9.0, tmp_path / "cache")
    assert len(idx["shots"]) == 3 and idx["shots_without_a_person"] == 3
    for s in idx["shots"]:
        assert not s["person_visible"] and Path(s["excerpt"]).is_file()
        assert hashlib.sha256(Path(s["excerpt"]).read_bytes()).hexdigest() == s["excerpt_sha256"]
    assert (tmp_path / "cache" / "shot-index.json").is_file()
