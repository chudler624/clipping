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
