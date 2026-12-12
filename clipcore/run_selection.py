"""Run one selection arm with a local Ollama model, with measurements; also the CLI used for smoke tests.

    python -m clipcore.run_selection --arm D --mode skilled --model gpt-oss:20b --prepared <folder> --k 5 --out <dir>
"""
from __future__ import annotations

import argparse
import json
import time
from dataclasses import asdict
from pathlib import Path

from . import selection as S
from .llm import OLLAMA_HOST, LLMError, LLMResult, ollama_chat, ollama_ps, unload
from .resources import ResourceMonitor, default_sampler

PACK = Path(__file__).resolve().parents[1] / "skills" / "clip-selection"


def make_ollama_call(model: str, *, num_ctx: int, temperature: float = 0.2, seed: int = 1,
                     think: "str | bool | None" = "low", max_output: int = 8192, timeout: float = 1800.0,
                     keep_alive: "int | str" = "10m", host: str = OLLAMA_HOST, http=None):
    def call(system: str, user: str, schema: "dict | None" = None) -> LLMResult:
        return ollama_chat(model, system, user, num_ctx=num_ctx, temperature=temperature, seed=seed, think=think,
                           schema=schema, max_output=max_output, timeout=timeout, keep_alive=keep_alive,
                           host=host, http=http)
    return call


def run_ollama_arm(arm: str, mode: str, model: str, prepared: Path, *, k: int, out_dir: Path, pack: Path = PACK,
                   episode: str = "", num_ctx: int = 32768, temperature: float = 0.2, seed: int = 1,
                   think: "str | bool | None" = "low", max_output: int = 8192, batch_size: int = 30,
                   brief: str = "", retries: int = 2, use_schema: bool = True, host: str = OLLAMA_HOST, http=None,
                   sampler=default_sampler, monitor_interval_s: float = 1.0,
                   orders: "tuple[str, ...]" = ("chrono",)) -> S.Selection:
    """Pick k from the prepared folder's candidates.json, measure, save, then unload the model."""
    pool, meta = S.load_pool(Path(prepared) / "candidates.json")
    call = make_ollama_call(model, num_ctx=num_ctx, temperature=temperature, seed=seed, think=think,
                            max_output=max_output, host=host, http=http)
    t0 = time.perf_counter()
    try:
        with ResourceMonitor(monitor_interval_s, sampler) as mon:
            sel = S.run_arm(arm, mode, call, pool, brief, k, Path(pack), episode=episode, retries=retries,
                            batch_size=batch_size, min_s=meta["min_seconds"], max_s=meta["max_seconds"],
                            with_schema=use_schema, orders=tuple(orders))
        wall = time.perf_counter() - t0
        ps = ollama_ps(host=host, http=http)  # the model is still loaded: records the GPU/CPU split
    finally:  # never leave the model in VRAM, even after a timeout or truncation error
        try:
            unload(model, host=host, http=http)
        except LLMError:
            pass
    sel.settings.update({"model": model, "num_ctx": num_ctx, "temperature": temperature, "seed": seed,
                         "think": think, "max_output": max_output, "structured_output": use_schema})
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    d = asdict(sel)
    d["measurements"] = {"wall_s": round(wall, 2), "resources": mon.summary(), "ollama_ps": ps,
                         "load_s": next((c["timings"].get("load_s") for c in sel.calls if c["timings"]), None)}
    (out / f"selection_{arm}.json").write_text(json.dumps(d, indent=1), encoding="utf-8")
    if sel.ok:
        S.write_moments(sel, pool, out / f"moments_{arm}.json")
    return sel


def main(argv: "list[str] | None" = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--arm", required=True)
    ap.add_argument("--mode", choices=["basic", "skilled"], required=True)
    ap.add_argument("--model", default="gpt-oss:20b")
    ap.add_argument("--prepared", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--k", type=int, default=5)
    ap.add_argument("--num-ctx", type=int, default=32768)
    ap.add_argument("--think", default="low", help="low|medium|high, or 'false'/'true' for qwen3.5, or 'none'")
    ap.add_argument("--max-output", type=int, default=8192)
    ap.add_argument("--batch-size", type=int, default=30)
    ap.add_argument("--no-schema", action="store_true", help="do not send a JSON-schema format constraint")
    ap.add_argument("--brief", type=Path)
    ap.add_argument("--episode", default="")
    ap.add_argument("--orders", default="chrono", help="comma list of presentation orders voted over: chrono,reversed,shuffle-<seed>")
    a = ap.parse_args(argv)
    think = {"none": None, "false": False, "true": True}.get(a.think, a.think)
    sel = run_ollama_arm(a.arm, a.mode, a.model, a.prepared, k=a.k, out_dir=a.out, episode=a.episode,
                         num_ctx=a.num_ctx, think=think, max_output=a.max_output, batch_size=a.batch_size,
                         brief=a.brief.read_text(encoding="utf-8") if a.brief else "", use_schema=not a.no_schema, orders=tuple(a.orders.split(",")))
    print(json.dumps({"ok": sel.ok, "error": sel.error, "picks": [p["id"] for p in sel.picks],
                      "calls": len(sel.calls)}))
    return 0 if sel.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
