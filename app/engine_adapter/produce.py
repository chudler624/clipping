"""produce-stage: run ONE stage (prepare | select | plan) of the existing discovery pipeline for a registered source, in this single-use subprocess.

It drives scripts/serhant_run.py (frozen, not edited) by pointing its module constants at the production profile in memory. Everything it writes goes under the production folder
inside the storage root. The engine's own console lines that report real progress (batch / evaluated / picks) are forwarded as events; between them a heartbeat names the stage and
its elapsed time. No percentage is ever estimated."""
from __future__ import annotations
import contextlib, io, json, subprocess, sys, threading, time
from pathlib import Path
from types import SimpleNamespace
from . import CONTRACT
from .profiles import PROJECT_ROOT, get_profile, require_prepared

STAGES = ("prepare", "select", "plan")
FORWARD = ("batch:", "evaluated", "picks", "chosen candidates", "prepare", "candidates", "final render")


class StageFailure(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(f"{code}: {message}")
        self.code, self.message = code, message


class _Tee(io.TextIOBase):
    def __init__(self, emit, stage, sink):
        self.emit, self.stage, self.sink, self.buf = emit, stage, sink, ""

    def write(self, s):
        self.sink.write(s)
        self.buf += s
        while "\n" in self.buf:
            line, self.buf = self.buf.split("\n", 1)
            line = line.strip()
            if line.lower().startswith(FORWARD):
                self.emit({"event": "engine_line", "stage": self.stage, "text": line[:200]})
        return len(s)

    def flush(self):
        self.sink.flush()


def _junction(link: Path, target: Path) -> None:
    """Make <link> show <target> without copying it (a directory junction needs no privilege). The target is only read by select/plan."""
    if link.exists():
        return
    link.parent.mkdir(parents=True, exist_ok=True)
    r = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)], capture_output=True, text=True)
    if r.returncode:
        raise StageFailure("prepared_link_failed", (r.stderr or r.stdout)[-300:])


def clips_from_plan(plan: dict) -> list[dict]:
    """The moments the planner chose, as plain data (positions are transcript sentence numbers, never invented)."""
    byid = {r["candidate_id"]: r for r in plan["records"]}
    clips = []
    for cid in plan["chosen"]:
        d = byid[cid]["final"]["render_decision"]
        p = d["plan"]
        clips.append({"candidate_id": cid, "start_k": p["start_k"], "end_k": p["end_k"], "payoff_k": p.get("payoff_k"), "headline": d["headline"], "emphasis": d.get("emphasis") or [],
                      "votes": d.get("votes"), "rank_score": d.get("rank_score"), "reason": (d.get("reason") or "")[:300], "issues": d.get("issues") or []})
    return clips


def _near_misses(plan: dict, req: dict, prof: dict) -> dict:
    """Cuts the engine's rule planners accepted but its reviewer vetoed, triaged by the project's review policy. Reads only; an error here never fails the stage."""
    if plan.get("chosen") or not req.get("near_misses", True):
        return {"candidates": [], "fix_required": [], "excluded": [], "infrastructure": [], "deferred": 0,
                "note": "the engine accepted clips; near misses are not needed" if plan.get("chosen") else "near-miss triage is switched off"}
    try:
        import serhant_run as SR
        from clipcore import editorial as E
        from . import near_miss as NM
        _spec, aliases, _words, sents, _legacy, _rules3 = SR.setup()
        return NM.near_misses_from_plan(plan, sents=sents, ground=lambda h, t: E.ground(h, t, aliases), aliases=aliases, cap=int(req.get("near_miss_max", 6)))
    except Exception as e:                                                  # advisory: the accepted-clips path must not depend on it
        return {"candidates": [], "fix_required": [], "excluded": [], "infrastructure": [], "deferred": 0, "note": f"near-miss triage could not run: {type(e).__name__}: {str(e)[:200]}"}


def run_stage(req: dict, root: Path, emit) -> dict:
    stage = req.get("stage")
    if stage not in STAGES:
        raise StageFailure("bad_stage", f"unknown stage {stage!r}")
    prof = get_profile(req["profile"])
    if not prof.get("dynamic"):
        raise StageFailure("bad_profile", "production stages run only for a production profile")
    if stage != "prepare":
        try:
            require_prepared(prof, req["profile"])
        except KeyError as e:
            raise StageFailure("not_prepared", str(e).strip("'\""))
    out_root = Path(prof["out_root"]).resolve()
    out_root.relative_to(root)                                 # every write stays inside the storage root
    out_root.mkdir(parents=True, exist_ok=True)
    sys.path[:0] = [str(PROJECT_ROOT), str(PROJECT_ROOT / "scripts")]
    t0 = time.perf_counter()
    emit({"event": "stage", "stage": stage, "label": {"prepare": "Transcribing the source", "select": "Choosing the strongest moments", "plan": "Planning cuts and headlines"}[stage]})
    stop = threading.Event()

    def beat():
        while not stop.wait(15):
            emit({"event": "heartbeat", "stage": stage, "elapsed_s": round(time.perf_counter() - t0)})
    threading.Thread(target=beat, daemon=True).start()
    try:
        with contextlib.redirect_stdout(_Tee(emit, stage, sys.stderr)):
            import serhant_run as SR
            from .render import bind_profile
            bind_profile(SR, prof)
            if prof.get("watermark"):
                from .render import _apply_treatment
                _apply_treatment(SR, None, prof["watermark"], prof)       # the stages derive their runtime spec without demanding a watermark file when none is used
            SR.RUNTIME_SPEC = out_root / "inputs" / "run-spec.json"
            SR.RUNTIME_SPEC.parent.mkdir(parents=True, exist_ok=True)
            link = out_root / SR.EP_ID / "prepared"
            if Path(prof["prepared"]).resolve() != link.resolve():
                _junction(link, Path(prof["prepared"]))
            a = SimpleNamespace(n=int(req.get("n", 3)), batch=int(req.get("batch", 4)), max_eval=int(req.get("max_eval", 8)))
            getattr(SR, "run_" + stage)(a)
    except StageFailure:
        raise
    except Exception as e:
        raise StageFailure("engine_error", f"{type(e).__name__}: {str(e)[-500:]}")
    finally:
        stop.set()
    result = {"contract": CONTRACT, "status": "stage_done", "stage": stage, "wall_s": round(time.perf_counter() - t0, 1), "request_id": req.get("request_id")}
    if stage == "plan":
        plan = json.loads((out_root / "plan.json").read_text(encoding="utf-8"))
        clips = clips_from_plan(plan)
        rejected = [{"candidate_id": r["candidate_id"], "reason": str((r.get("final") or {}).get("reject_reason") or (r.get("final") or {}).get("status") or "")[:240]}
                    for r in plan["records"] if (r.get("final") or {}).get("status") != "ok"]
        result.update(evaluated=plan["evaluated"], pool_size=plan["pool_size"], clips=clips, skipped=plan.get("skipped", []), rejected=rejected)
        result["near_misses"] = _near_misses(plan, req, prof)
    elif stage == "select":
        sel = json.loads((out_root / prof["episode_id"] / "arm_D" / "selection_D.json").read_text(encoding="utf-8"))
        result["picks"] = len(sel.get("picks", []))
    else:
        meta = json.loads((Path(prof["prepared"]) / "meta.json").read_text(encoding="utf-8"))
        result["duration_s"] = meta.get("duration")
    return result
