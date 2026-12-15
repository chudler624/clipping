"""Engine profiles: the fixed, reviewed set of inputs the adapter may use. A request names a profile; it never supplies engine paths."""
from __future__ import annotations
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
CLIPSMITH_ROOT = Path("C:/dev/clipsmith")

PROFILES = {
    "serhant-v35": {
        "campaign_key": "serhant-insidedeal",
        "episode_id": "serhant",
        "prepared": PROJECT_ROOT / "runs" / "v33" / "serhant" / "serhant" / "prepared",
        "campaign_spec": PROJECT_ROOT / "config" / "campaigns" / "serhant-insidedeal.json",
        "source_video": PROJECT_ROOT / "campaigns" / "serhant-insidedeal" / "source" / "idp-serhant-release-4k.mp4",
        "presets": {"serhant-v4": PROJECT_ROOT / "config" / "clipsmith" / "campaign-serhant-v4.yaml"},
        "wm_y_center": 0.72,
    },
}

# Paths no output or write target may be inside: production assets, frozen benchmark artifacts, code and configuration.
PROTECTED_DIRS = [PROJECT_ROOT / d for d in ("runs", "campaigns", "config", "docs", "clipcore", "scripts", "skills", "tests", "tracker", "ops", "assets", "env", "tools")]


# ---- production profiles: written by the application for one registered source, inside its own storage root, never supplied by a request ------------------------------------
import json as _json, re as _re
RUN_ID = _re.compile(r"^run_[a-f0-9]{10}$")
STORAGE_ROOT: Path | None = None            # set by the CLI from --storage-root


def get_profile(profile_id: str) -> dict:
    """A fixed profile, or a production profile (run_<id>) the app wrote under <storage>/productions/<id>/profile.json."""
    if profile_id in PROFILES:
        return PROFILES[profile_id]
    if not (isinstance(profile_id, str) and RUN_ID.match(profile_id)) or STORAGE_ROOT is None:
        raise KeyError(profile_id)
    f = STORAGE_ROOT / "productions" / profile_id / "profile.json"
    d = _json.loads(f.read_text(encoding="utf-8"))
    for k in ("prepared", "campaign_spec", "source_video"):
        d[k] = Path(d[k])
    d["presets"] = {k: Path(v) for k, v in d["presets"].items()}
    d["dynamic"] = True
    if not d["source_video"].is_file() or not d["campaign_spec"].is_file():
        raise KeyError(profile_id + " (its inputs are missing)")
    return d


def require_prepared(prof: dict, profile_id: str = "") -> None:
    """Every stage after 'prepare' (and every render) needs the transcript the prepare stage writes. 'prepare' itself must be allowed to start without it: a freshly registered source has
    no transcript yet, and demanding one in the profile loader made every new source fail before its first stage."""
    if not (Path(prof["prepared"]) / "transcript.json").is_file():
        raise KeyError((profile_id or "profile") + " (the transcript has not been prepared yet)")


def known(profile_id) -> bool:
    try:
        get_profile(profile_id)
        return True
    except (KeyError, OSError, ValueError):
        return False
