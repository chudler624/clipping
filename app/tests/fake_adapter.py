"""A stand-in for the engine adapter used only by worker tests (fast, no GPU). Same CLI and JSON-lines protocol as engine_adapter.cli.
Headline text selects a behaviour: FAILRENDER -> failed result, CRASH -> exit without a result, BADCHECK -> a mandatory check fails."""
import argparse, hashlib, json, sys
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("command"); ap.add_argument("--request"); ap.add_argument("--storage-root")
a = ap.parse_args()
req = json.loads(Path(a.request).read_text())


def emit(o): print(json.dumps(o), flush=True)


if a.command == "render-version":
    h = req["spec"]["headline"]
    out = Path(req["out_dir"])
    if out.exists():
        emit({"event": "result", "status": "rejected", "error": {"code": "out_dir_exists", "message": "exists"}}); sys.exit(2)
    out.mkdir(parents=True)
    emit({"event": "stage", "stage": "render", "percent": 5})
    if "crash" in h.lower():
        (out / "partial.bin").write_bytes(b"x"); sys.exit(3)
    if "failrender" in h.lower():
        emit({"event": "result", "status": "failed", "error": {"code": "engine_error", "message": "simulated", "stage": "render"}}); sys.exit(1)
    payload = ("video:" + json.dumps(req["spec"], sort_keys=True)).encode()
    (out / "clip.mp4").write_bytes(payload)
    (out / "engine" / "render" / "v").mkdir(parents=True)
    plan = {"start": 1.0, "end": 31.0, "duration": 30.0, "start_k": req["spec"]["start_k"], "end_k": req["spec"]["end_k"], "payoff_k": req["spec"].get("payoff_k"),
            "first_line": "first", "last_line": "last.", "payoff_line": "p"}
    emit({"event": "result", "status": "rendered", "mp4": "clip.mp4", "sha256": hashlib.sha256(payload).hexdigest(), "bytes": len(payload), "duration_s": 30.0, "plan": plan,
          "headline": h, "emphasis": [], "preset": req["preset"], "preset_sha256": "0" * 64, "engine": {"project_head": "x", "fork_head": "y"},
          "engine_dir": "engine/render/v", "artifacts": {}, "wall_s": 0.1})
else:
    h = req["expected"]["headline"]
    sha = hashlib.sha256(Path(req["mp4"]).read_bytes()).hexdigest()
    checks = [{"id": "file.gate", "title": "gate", "severity": "mandatory", "status": "fail" if "badcheck" in h.lower() else "pass", "detail": "", "evidence": {}},
              {"id": "audio.loudness", "title": "loud", "severity": "advisory", "status": "pass", "detail": "", "evidence": {}}]
    Path(req["out_file"]).parent.mkdir(parents=True, exist_ok=True)
    Path(req["out_file"]).write_text("{}")
    emit({"event": "result", "status": "verified", "sha256": sha, "checks": checks,
          "summary": {"mandatory_failed": int("badcheck" in h.lower()), "advisory_flags": 0, "unchecked": 0, "approvable": "badcheck" not in h.lower()}})
