"""A stand-in for the engine adapter used only by worker tests (fast, no GPU). Same CLI and JSON-lines protocol as engine_adapter.cli.
Headline text selects a behaviour: FAILRENDER -> failed result, CRASH -> exit without a result, BADCHECK -> a mandatory check fails."""
import argparse, hashlib, json, sys
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("command"); ap.add_argument("--request"); ap.add_argument("--storage-root"); ap.add_argument("--profile"); ap.add_argument("--out")
a = ap.parse_args()
if a.command == "sentences":
    pf = Path(a.storage_root) / "productions" / a.profile / "profile.json" if a.storage_root and a.profile else None
    once = Path(a.storage_root) / "work" / f"{a.profile}-sentences-failed-once"
    if pf is not None and pf.exists() and "FAIL_SENTENCES" in pf.read_text() and not once.exists():      # fails the first time only, like a transient crash
        once.parent.mkdir(parents=True, exist_ok=True); once.write_text("x"); print("simulated sentences crash", file=sys.stderr); sys.exit(1)
    lines = [{"k": k, "start": k * 4.0, "end": k * 4.0 + 3.8, "speaker": "S1", "text": f"This is sentence number {k} of the new episode."} for k in range(40)]
    Path(a.out).write_text(json.dumps({"profile": a.profile, "campaign_key": "x", "aliases": {}, "sentences": lines})); sys.exit(0)
req = json.loads(Path(a.request).read_text())


def emit(o): print(json.dumps(o), flush=True)


if a.command == "produce-stage":
    emit({"event": "stage", "stage": req["stage"]})
    prof_file = Path(a.storage_root) / "productions" / req["profile"] / "profile.json" if a.storage_root else None
    if req["stage"] == "select" and prof_file and prof_file.exists() and "FAIL_SELECT" in prof_file.read_text():
        emit({"event": "result", "status": "failed", "error": {"code": "engine_error", "message": "simulated select failure", "stage": "select"}}); sys.exit(1)
    res = {"status": "stage_done", "stage": req["stage"], "wall_s": 0.1}
    arm = Path(a.storage_root) / "productions" / req["profile"] / "engine" / "ep" / "arm_D"
    if req["stage"] == "select":
        arm.mkdir(parents=True, exist_ok=True); (arm / "selection_D.json").write_text('{"settings": {"votes": {}}}'); (arm / "moments_D.json").write_text("{}")
    if req["stage"] == "plan":
        res["evaluated"], res["pool_size"], res["skipped"] = 6, 30, []
        none = prof_file is not None and prof_file.exists() and "NO_CLIPS" in prof_file.read_text()
        res["rejected"] = [{"candidate_id": 1, "reason": "the opening begins in the middle of a thought"}, {"candidate_id": 2, "reason": "no ending that leaves a finished thought"}]
        near = prof_file is not None and prof_file.exists() and "NEAR_MISS" in prof_file.read_text()
        if near:
            none = True
            cand = lambda i, rec: {"candidate_id": 20 + i, "path": "v3", "start_k": 6 * i, "end_k": 6 * i + 3, "payoff_k": 6 * i + 3, "headline": f"Near miss number {i}", "emphasis": [], "duration_s": 30.0,
                                   "first_line": "first", "last_line": "last.", "votes": 3, "recommendation": rec, "mandatory": [], "original_verdict": "reject", "original_reason": "opening is weak",
                                   "rank_penalty": 1.0 + i, "flags": [{"code": "reviewer_opening", "severity": "advisory", "detail": "the opening is weak"}] if rec != "fix_required" else []}
            res["near_misses"] = {"candidates": [cand(0, "publish_candidate_with_flags"), cand(1, "publish_candidate_with_flags")], "fix_required": [{**cand(2, "fix_required"), "mandatory": [{"code": "starts_mid_sentence"}]}],
                                  "excluded": [], "infrastructure": [], "deferred": 0, "note": "2 flagged near misses offered"}
        res["clips"] = [] if none else [{"candidate_id": 10 + i, "start_k": 5 * i, "end_k": 5 * i + 3, "payoff_k": 5 * i + 3, "headline": f"Clip number {i} headline", "emphasis": [], "votes": 3, "rank_score": 0.9, "reason": "r", "issues": []} for i in range(5)]
    emit({"event": "result", **res}); sys.exit(0)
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
    Path(req["out_file"]).write_text(json.dumps({"expected": req["expected"]}))     # tests read what the worker asked to verify
    emit({"event": "result", "status": "verified", "sha256": sha, "checks": checks,
          "summary": {"mandatory_failed": int("badcheck" in h.lower()), "advisory_flags": 0, "unchecked": 0, "approvable": "badcheck" not in h.lower()}})
