"""Project-local launcher for Clipsmith (replaces the launcher + setup_env.py flow, which is never run).

Run with Clipsmith's isolated venv:
    C:\\dev\\clipsmith\\.venv\\Scripts\\python.exe tools\\clipper.py <clipsmith args>

It (1) puts the pip-installed NVIDIA CUDA-12 DLL directories on PATH so CTranslate2 can load
cuBLAS/cuDNN, (2) points Clipsmith's data folder at this project's runs/clipsmith-home, and (3) calls
Clipsmith's real CLI entry point. Nothing global is modified. Override with CLIPSMITH_DIR / AI_CLIPPER_HOME.
"""
from __future__ import annotations

import glob
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CLIPSMITH_DIR = Path(os.environ.get("CLIPSMITH_DIR", r"C:\dev\clipsmith"))


def cuda_dll_dirs(site_packages: Path) -> list[str]:
    return sorted(glob.glob(str(site_packages / "nvidia" / "*" / "bin")))


def prepare_environment(clipsmith_dir: Path = CLIPSMITH_DIR) -> None:
    sp = clipsmith_dir / ".venv" / "Lib" / "site-packages"
    dirs = cuda_dll_dirs(sp)
    os.environ["PATH"] = os.pathsep.join(dirs + [os.environ.get("PATH", "")])
    os.environ.setdefault("AI_CLIPPER_HOME", str(ROOT / "runs" / "clipsmith-home"))
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")
    os.environ.setdefault("PYTHONUNBUFFERED", "1")
    os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
    sys.path.insert(0, str(clipsmith_dir / "scripts"))


def main(argv: list[str]) -> int:
    prepare_environment()
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(encoding="utf-8")
    from clipper.cli import main as cli_main  # noqa: E402  (import after PATH/sys.path setup)
    return cli_main(argv)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
