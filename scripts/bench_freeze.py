"""Record the exact engine-v2.1.1 baseline (versions, prompt/config hashes, source hash, the 14 review videos,
performance) before the creative-intelligence benchmark changes anything. Read-only on everything it records."""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "runs" / "bench-creative-v1"


def sha(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def run(*cmd: str, cwd: Path = ROOT) -> str:
    r = subprocess.run(cmd, capture_output=True, text=True, cwd=cwd, encoding="utf-8", errors="replace")
    return (r.stdout or r.stderr).strip()


def main() -> None:
    files = {
        "source": ROOT / "campaigns/higgsfield-20vc/source/higgsfield-mashrabov-4k.mp4",
    }
    for rel in ["config/campaigns/higgsfield-20vc.json", "config/clipsmith/campaign-higgsfield-v2.yaml",
                "config/editorial/rules.json", "config/holdout/higgsfield-20vc.json",
                "skills/clip-editorial/SKILL.md", "skills/clip-editorial/prompt.md",
                "skills/clip-selection/SKILL.md", "skills/clip-selection/rubric.md", "skills/clip-selection/knowledge.md",
                "runs/explore-hf/hf20vc/prepared/candidates.json", "runs/explore-hf/hf20vc/prepared/transcript.json",
                "runs/explore-hf/hf20vc/arm_D/selection_D.json",
                "campaigns/higgsfield-20vc/reference-isolated/suggested_moments.json"]:
        files[rel] = ROOT / rel
    videos = {}
    for p in sorted((ROOT / "runs/engine-v2/REVIEW").glob("[ABC]-*/*.mp4")) + sorted((ROOT / "runs/explore-hf/REVIEW").rglob("*.mp4")):
        videos[str(p.relative_to(ROOT))] = {"sha256": sha(p), "bytes": p.stat().st_size}
    perf = {}
    for run_name in ["rerender-v2.1", "holdout", "holdout-v2.1.1-postfix"]:
        d = ROOT / "runs/engine-v2" / run_name
        entry = {}
        for f in ("render_timing.json",):
            if (d / f).exists():
                entry["render"] = json.loads((d / f).read_text(encoding="utf-8"))
        if (d / "selection.json").exists():
            sel = json.loads((d / "selection.json").read_text(encoding="utf-8"))
            entry["selection_timing"] = sel.get("timing") or sel.get("timings")
        perf[run_name] = entry
    ollama = run("ollama", "list")
    out = {
        "frozen_at": run("git", "log", "-1", "--format=%H %cI"),
        "branch_at_freeze": run("git", "branch", "--show-current"),
        "tags": run("git", "tag", "--points-at", "HEAD") or run("git", "tag", "-l", "engine-v2*"),
        "clipsmith_fork": {"head": run("git", "log", "-1", "--format=%H %s", cwd=Path("C:/dev/clipsmith")),
                           "tag": run("git", "tag", "-l", "engine-v2*", cwd=Path("C:/dev/clipsmith"))},
        "models": {"selection_and_editorial": "gpt-oss:20b via Ollama (num_ctx 16384, temp 0.2, seed 1, think low)",
                   "ollama_list": ollama, "asr": "faster-whisper large-v3-turbo fp16 (as recorded in prepared/meta.json)",
                   "ffmpeg": run("ffmpeg", "-version").splitlines()[0]},
        "file_hashes": {k: {"sha256": sha(p), "bytes": p.stat().st_size} for k, p in files.items() if p.exists()},
        "videos_14": videos,
        "performance_recorded": perf,
        "note": "Baseline preserved as recorded; nothing here is modified by the benchmark.",
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "baseline-freeze.json").write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    print("videos:", len(videos), "files:", len(out["file_hashes"]))


if __name__ == "__main__":
    main()
