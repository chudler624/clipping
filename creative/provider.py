"""LLM provider abstraction for the creative director, critic and revision interpreter.

Every stage is a file contract: the orchestrator writes `request_<stage>.json` (+ images it references) and expects
`response_<stage>.json`, then validates it with `python -m creative.auto check <job> <stage>`. Providers only differ in HOW a
Claude instance is started on that contract:

- `session`   (default, $0): the attended Claude Code session dispatches a subagent with the stage prompt + request path.
               The orchestrator stops with status `awaiting_claude` and resumes when the response file exists.
- `claude_cli` (implemented, DISABLED until the owner decides D-1): headless `claude -p` on the owner's own subscription via
               `claude setup-token` / CLAUDE_CODE_OAUTH_TOKEN (documented for scripts). Refuses to run if an API key is present
               (it would be billed to the API), never uses --bare (it ignores subscription login), restricts tools.
- `anthropic_api` (implemented as a stub, DISABLED): Messages API with a hard budget; needs the owner's approval and a key.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROMPTS = {"read": "director.md", "plan": "director.md", "critic": "critic.md", "revise": "reviser.md"}
CONFIG = ROOT / "config" / "creative" / "provider.json"


class AwaitingClaude(Exception):
    """The session provider needs the attended session to run a subagent on this ticket."""


def config() -> dict:
    if CONFIG.exists():
        return json.loads(CONFIG.read_text(encoding="utf-8"))
    return {"provider": "session", "claude_cli": {"enabled": False, "model": "opus", "max_turns": 30}, "anthropic_api": {"enabled": False}}


def instructions(job: Path, stage: str) -> str:
    prompt = Path(__file__).resolve().parent / "director" / PROMPTS[stage]
    return (f"Read your instructions in {prompt}. Then read the request {job / f'request_{stage}.json'} and every image it lists "
            f"(contact sheets / frame sheets: look at them). Write your answer to {job / f'response_{stage}.json'} and validate it with: "
            f"C:\\dev\\clipsmith\\.venv\\Scripts\\python.exe -m creative.auto check {job} {stage}  (working directory "
            f"C:\\dev\\clipping-biz-creative). Fix only reported errors, at most 3 attempts. Do not modify any other file.")


def run(job: Path, stage: str) -> Path:
    resp = job / f"response_{stage}.json"
    if resp.exists():
        return resp
    cfg = config()
    prov = cfg.get("provider", "session")
    if prov == "session":
        ticket = {"job": str(job), "stage": stage, "model": cfg.get("session", {}).get("model", "opus"), "instructions": instructions(job, stage)}
        (job / f"ticket_{stage}.json").write_text(json.dumps(ticket, indent=1), encoding="utf-8")
        raise AwaitingClaude(json.dumps(ticket))
    if prov == "claude_cli":
        return _claude_cli(job, stage, cfg["claude_cli"])
    if prov == "anthropic_api":
        raise RuntimeError("anthropic_api provider is disabled: needs the owner's approval, an API credential and a budget cap")
    raise RuntimeError(f"unknown provider {prov}")


def _claude_cli(job: Path, stage: str, c: dict) -> Path:
    if not c.get("enabled"):
        raise RuntimeError("claude_cli provider is disabled (owner decision D-1 pending)")
    for k in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN"):
        if os.environ.get(k):
            raise RuntimeError(f"{k} is set: headless Claude Code would bill the API instead of the subscription; refusing")
    exe = c.get("exe") or shutil.which("claude")
    if not exe:
        raise RuntimeError("claude CLI not found on PATH")
    allowed = ["Read", f"Write({job.as_posix()}/response_{stage}.json)", "Bash(C:\\dev\\clipsmith\\.venv\\Scripts\\python.exe -m creative.auto check *)"]
    cmd = [exe, "-p", instructions(job, stage), "--output-format", "json", "--model", c.get("model", "opus"),
           "--max-turns", str(c.get("max_turns", 30)), "--permission-mode", "dontAsk", "--allowedTools", ",".join(allowed)]
    r = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, timeout=c.get("timeout_s", 1800))
    meta = {"returncode": r.returncode}
    try:
        out = json.loads(r.stdout)
        meta |= {k: out.get(k) for k in ("is_error", "total_cost_usd", "duration_ms", "num_turns", "session_id")}
        meta["usage"] = out.get("usage")
    except json.JSONDecodeError:
        meta["stdout_tail"] = r.stdout[-500:]
    (job / f"provider_{stage}.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    resp = job / f"response_{stage}.json"
    if r.returncode != 0 or not resp.exists():
        raise RuntimeError(f"headless run failed for {stage}: {meta}")
    return resp
