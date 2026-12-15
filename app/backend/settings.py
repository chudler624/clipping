from __future__ import annotations
import os, sys
from dataclasses import dataclass, field
from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[1]
PROJECT_ROOT = APP_DIR.parent


@dataclass
class Settings:
    data_dir: Path = field(default_factory=lambda: Path(os.environ.get("CLIPOPS_DATA_DIR", APP_DIR / "data")))
    host: str = "127.0.0.1"
    port: int = int(os.environ.get("CLIPOPS_PORT", "8765"))
    engine_python: Path = PROJECT_ROOT / ".venv" / "Scripts" / "python.exe"
    chip_safezone: bool = True                                # place figure chips against measured face boxes (off only in unit tests with synthetic video)
    adapter_cmd: list[str] | None = None                      # tests substitute a fake adapter
    ollama_url: str = os.environ.get("CLIPOPS_OLLAMA_URL", "http://127.0.0.1:11434")
    interpreter_model: str = os.environ.get("CLIPOPS_INTERPRETER_MODEL", "qwen3.5:9b")   # reads what the precise rules cannot; empty = rules only (local, $0)
    headline_model: str = os.environ.get("CLIPOPS_HEADLINE_MODEL", "gpt-oss:20b")       # Headline Intelligence; empty = headlines unavailable (nothing is invented)
    assessment_model: str = os.environ.get("CLIPOPS_ASSESSMENT_MODEL", "qwen3.5:9b")      # judges hook / payoff / headline aspects of the editorial score; empty = those aspects stay unassessed
    vision_model: str = os.environ.get("CLIPOPS_VISION_MODEL", "qwen3.5:9b")                # describes candidate B-roll stills locally; empty = no episode shot can be matched
    story_model: str = os.environ.get("CLIPOPS_STORY_MODEL", "qwen3.5:9b")                 # proposes Story Edit plans (which moment, which technique, why); empty = no plan is proposed
    headline_fallback_model: str = os.environ.get("CLIPOPS_HEADLINE_FALLBACK_MODEL", "qwen3.5:9b")   # used only when the primary model cannot be reached
    owner_prefs: dict = field(default_factory=lambda: {"owner_duration_s": [30, 45], "campaign_duration_s": None})
    lease_seconds: int = 90
    max_attempts: int = 2
    frontend_dir: Path = field(default_factory=lambda: Path(os.environ.get("CLIPOPS_FRONTEND_DIR", APP_DIR / "frontend" / "dist")))   # an isolated test instance can serve its own build without touching the owner's dist
    auto_discovery: bool = os.environ.get("CLIPOPS_AUTO_DISCOVERY", "1") == "1"    # Today may refresh Promising Campaigns in the background when the saved list is over 6 hours old (one list page + a few detail pages)
    external_ai_enabled: bool = False                          # P6: the optional Anthropic API integration stays off until separately authorised

    def __post_init__(self):
        self.data_dir = Path(self.data_dir).resolve()

    @property
    def db_path(self) -> Path: return self.data_dir / "clipops.sqlite3"
    @property
    def versions_dir(self) -> Path: return self.data_dir / "versions"
    @property
    def failed_dir(self) -> Path: return self.data_dir / "failed"
    @property
    def work_dir(self) -> Path: return self.data_dir / "work"
    @property
    def token_file(self) -> Path: return self.data_dir / "auth" / "session-token"

    def adapter_command(self) -> list[str]:
        return self.adapter_cmd or [str(self.engine_python), "-m", "engine_adapter"]

    def ensure_dirs(self) -> None:
        for d in (self.data_dir, self.versions_dir, self.failed_dir, self.work_dir, self.token_file.parent):
            d.mkdir(parents=True, exist_ok=True)

    def media_roots(self) -> list[Path]:
        """Folders the app may serve video from: its own version storage and the read-only production renders it imported."""
        return [self.versions_dir.resolve(), (PROJECT_ROOT / "runs").resolve()]
