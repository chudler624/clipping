"""Command line entry: ``python -m engine_adapter.cli <command> --request request.json --storage-root DIR``.

stdout carries JSON lines only: progress events, then one final line ``{"event":"result", ...}``. Human-readable logs go to stderr.
Exit codes: 0 ok, 2 request rejected, 1 engine/verification failure.
"""
from __future__ import annotations
import argparse, json, sys, threading
from pathlib import Path
from . import CONTRACT
from .contract import ContractError, validate_render_request, validate_verify_request

_lock = threading.Lock()
_REAL_STDOUT = sys.stdout


def emit(obj: dict) -> None:
    with _lock:
        _REAL_STDOUT.write(json.dumps(obj) + "\n")
        _REAL_STDOUT.flush()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="engine_adapter")
    ap.add_argument("command", choices=["render-version", "verify-version", "sentences", "produce-stage"])
    ap.add_argument("--request", help="path of the JSON request file")
    ap.add_argument("--storage-root", required=True, help="the application storage root; every write must be inside it")
    ap.add_argument("--profile", default="serhant-v35", help="for 'sentences'")
    ap.add_argument("--out", help="for 'sentences': output JSON file (inside the storage root)")
    a = ap.parse_args(argv)
    root = Path(a.storage_root).resolve()
    from . import profiles
    profiles.STORAGE_ROOT = root
    try:
        if a.command == "sentences":
            from .render import sentences_payload
            out = Path(a.out).resolve()
            out.relative_to(root)
            import contextlib
            with contextlib.redirect_stdout(sys.stderr):
                payload = sentences_payload(a.profile, out.parent)
            out.write_text(json.dumps(payload), encoding="utf-8")
            emit({"event": "result", "contract": CONTRACT, "status": "ok", "sentences": len(payload["sentences"]), "out": str(out)})
            return 0
        raw = json.loads(Path(a.request).read_text(encoding="utf-8"))
        if a.command == "produce-stage":
            from .produce import run_stage, StageFailure
            try:
                result = run_stage(raw, root, emit)
            except StageFailure as e:
                emit({"event": "result", "contract": CONTRACT, "status": "failed", "request_id": raw.get("request_id"), "error": {"code": e.code, "message": e.message, "stage": raw.get("stage")}})
                return 1
            emit({"event": "result", **result})
            return 0
        if a.command == "render-version":
            req = validate_render_request(raw, storage_root=root)
            from .render import render_version, AdapterFailure
            try:
                result = render_version(req, emit)
            except AdapterFailure as e:
                fail = {"event": "result", "contract": CONTRACT, "status": "failed", "request_id": raw.get("request_id"),
                        "error": {"code": e.code, "message": e.message, "stage": e.stage}}
                d = Path(req["out_dir"])
                if d.exists():
                    (d / "FAILED.json").write_text(json.dumps(fail, indent=1), encoding="utf-8")
                emit(fail)
                return 1
            emit({"event": "result", **result})
            return 0
        req = validate_verify_request(raw, storage_root=root)
        from .verify import verify_version
        result = verify_version(req, emit)
        emit({"event": "result", **result})
        return 0
    except ContractError as e:
        emit({"event": "result", "contract": CONTRACT, "status": "rejected", "error": {"code": e.code, "message": e.message}})
        return 2
    except Exception as e:  # last resort: never a bare traceback on stdout
        emit({"event": "result", "contract": CONTRACT, "status": "failed", "error": {"code": "adapter_crash", "message": f"{type(e).__name__}: {str(e)[-500:]}", "stage": "unknown"}})
        import traceback; traceback.print_exc(file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
