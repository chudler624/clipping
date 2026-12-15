"""Content-operations app backend (FastAPI + SQLite). Orchestrates the clipping engine through app/engine_adapter; never imports the engine."""

import sys as _sys
from pathlib import Path as _Path

_ROOT = str(_Path(__file__).resolve().parents[2])
if _ROOT not in _sys.path:       # clipcore (the project's stdlib-only text/grounding library) for headline checks; the API and the worker process both need it
    _sys.path.insert(0, _ROOT)
