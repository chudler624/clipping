"""Concrete job runner and CLI for the selection benchmark (glue around the tested pieces).

    python -m clipcore.e1_run --root runs/e1 --source ep1=C:\\path\\ep1.mp4 --arms A,C,D,E --mock-premium

Premium arm E uses the deterministic mock unless --real-premium is given (needs the owner's key and budget).
Every arm renders in its own directory with the identical benchmark config (no hook text, no disclosure).
"""
from __future__ import annotations

import argparse
import json
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from . import e1_batch as B
from . import locate as L
from . import source as SRC
from . import selection as S
from .llm import Budget, LLMError, anthropic_chat, ollama_ps, unload
from .mock_premium import MockPremium
from .resources import default_sampler
from .run_selection import run_ollama_arm

ROOT = Path(__file__).resolve().parents[1]


@dataclass
class E1Config:
    root: Path
    sources: dict
    arms: list
    k: int = 5
    pool_k: int = 30
    local_model: str = "gpt-oss:20b"
    num_ctx: int = 32768
    orders: tuple = ("chrono", "reversed", "shuffle-1", "shuffle-2", "shuffle-3")  # models favour early-listed candidates: vote
    premium_model: str = "claude-sonnet-5-5"
    mock_premium: bool = True
    budget_cap: float = 9.5
    budget_ledger: Path = ROOT / "runs" / "llm_ledger.csv"   # one ledger for the whole project, not per run
    pack: Path = ROOT / "skills" / "clip-selection"
    benchmark_yaml: Path = ROOT / "config" / "clipsmith" / "benchmark.yaml"
    clipsmith_python: Path = Path(r"C:\dev\clipsmith\.venv\Scripts\python.exe")
    launcher: Path = ROOT / "tools" / "clipper.py"
    extra: dict = field(default_factory=dict)

    def prepared(self, ep: str) -> Path:
        return self.root / ep / "prepared"


def require_ok(sel, arm: str) -> None:
    """A selection that failed validation must fail the job (so it is logged, retried and visible), not pass silently."""
    if not sel.ok:
        raise RuntimeError(f"arm {arm} failed: {sel.error}")


def _unload_loaded() -> None:
    """Free GPU memory before transcription/rendering, whatever an earlier crashed job left loaded."""
    try:
        for m in ollama_ps():
            unload(m["model"])
    except LLMError:
        pass


def _clipper(cfg: E1Config, args: list, cwd: Path) -> None:
    cwd.mkdir(parents=True, exist_ok=True)
    r = subprocess.run([str(cfg.clipsmith_python), str(cfg.launcher), *map(str, args)], cwd=cwd, capture_output=True,
                       text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise RuntimeError(f"clipper {args[0]} failed (exit {r.returncode}): {(r.stderr or r.stdout)[-600:]}")


def _usable_source(cfg: E1Config, ep: str) -> str:
    """The source path to process. Sources that OpenCV mis-reads (fps 1000, broken seeking) are first re-encoded to
    constant-frame-rate MP4 so face tracking samples the right moments (see clipcore.source)."""
    src = cfg.sources[ep]
    probe = subprocess.run([str(cfg.clipsmith_python), str(ROOT / "tools" / "probe_source.py"), str(src)],
                           capture_output=True, text=True)
    info = json.loads(probe.stdout.strip().splitlines()[-1])
    if not SRC.needs_normalization(info):
        return src
    dst = cfg.root / ep / "source_cfr.mp4"
    if not dst.exists():
        dst.parent.mkdir(parents=True, exist_ok=True)
        r = subprocess.run(SRC.normalize_command(src, dst), capture_output=True, text=True)
        if r.returncode:
            raise RuntimeError(f"normalizing {src} failed: {r.stderr[-400:]}")
    (cfg.root / ep / "normalized.txt").write_text(f"{src} -> {dst} ({info})\n", encoding="utf-8")
    return str(dst)


def _write_config(cfg: E1Config, folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "clipper.yaml").write_bytes(Path(cfg.benchmark_yaml).read_bytes())


def make_runner(cfg: E1Config):
    budget = Budget(cfg.budget_cap, cfg.budget_ledger)

    def premium_call(system: str, user: str, schema=None):
        return anthropic_chat(cfg.premium_model, system, user, max_tokens=8000, temperature=0.2, budget=budget,
                              arm="E", purpose="select")

    def runner(job: B.Job) -> None:
        ep, arm = job.episode, job.arm
        if job.kind in ("prepare", "render"):
            _unload_loaded()
        if job.kind == "prepare":
            _write_config(cfg, cfg.root / ep)
            _clipper(cfg, ["prepare", _usable_source(cfg, ep), "--out", cfg.prepared(ep)], cfg.root / ep)
        elif job.kind == "candidates":
            _clipper(cfg, ["candidates", cfg.prepared(ep), "--k", cfg.pool_k], cfg.root / ep)
        elif job.kind == "select_random":
            pool, meta = S.load_pool(cfg.prepared(ep) / "candidates.json")
            sel = S.pick_random(pool, cfg.k, seed=1, min_s=meta["min_seconds"], max_s=meta["max_seconds"], episode=ep)
            out = B.arm_dir(cfg.root, ep, arm)
            S.save_selection(sel, out / f"selection_{arm}.json")
            S.write_moments(sel, pool, out / f"moments_{arm}.json")
        elif job.kind == "select_local":
            sel = run_ollama_arm(arm, "basic" if arm == "C" else "skilled", cfg.local_model, cfg.prepared(ep),
                                 k=cfg.k, out_dir=B.arm_dir(cfg.root, ep, arm), pack=cfg.pack, episode=ep,
                                 num_ctx=cfg.num_ctx, orders=cfg.orders)
            require_ok(sel, arm)
        elif job.kind == "unload_all":
            for m in ollama_ps():
                unload(m["model"])
        elif job.kind == "select_premium":
            pool, meta = S.load_pool(cfg.prepared(ep) / "candidates.json")
            call = MockPremium() if cfg.mock_premium else premium_call
            sel = S.run_arm(arm, "skilled", call, pool, "", cfg.k, cfg.pack, episode=ep,
                            min_s=meta["min_seconds"], max_s=meta["max_seconds"], orders=cfg.orders)
            sel.settings.update({"model": "mock-premium" if cfg.mock_premium else cfg.premium_model,
                                 "mock_premium": cfg.mock_premium})
            out = B.arm_dir(cfg.root, ep, arm)
            S.save_selection(sel, out / f"selection_{arm}.json")
            require_ok(sel, arm)
            S.write_moments(sel, pool, out / f"moments_{arm}.json")
        elif job.kind == "locate":
            snippets = (cfg.root / ep / f"external_{arm}.txt").read_text(encoding="utf-8").splitlines()
            words = L.flatten_words(json.loads((cfg.prepared(ep) / "transcript.json").read_text(encoding="utf-8")))
            _, meta = S.load_pool(cfg.prepared(ep) / "candidates.json")      # same length limits as the pool arms
            res = L.build_external_moments([x.strip() for x in snippets if x.strip()], words, meta["min_seconds"],
                                           meta["max_seconds"], cfg.k)
            out = B.arm_dir(cfg.root, ep, arm)
            out.mkdir(parents=True, exist_ok=True)
            (out / f"moments_{arm}.json").write_text(json.dumps(res["moments"], indent=1), encoding="utf-8")
            (out / f"locate_{arm}.json").write_text(json.dumps({k_: v for k_, v in res.items() if k_ != "moments"}
                                                               | {"located": len(res["moments"])}, indent=1),
                                                    encoding="utf-8")
        elif job.kind == "render":
            out = B.arm_dir(cfg.root, ep, arm)
            if not (out / f"moments_{arm}.json").exists():
                raise RuntimeError(f"no moments_{arm}.json for {ep}/{arm}")
            work = B.make_arm_workdir(cfg.prepared(ep), out / "ep")
            (work / "moments.json").write_bytes((out / f"moments_{arm}.json").read_bytes())
            _write_config(cfg, out)
            _clipper(cfg, ["render", "ep", "--moments", "ep/moments.json"], out)
        else:
            raise ValueError(f"unknown job kind {job.kind}")

    return runner


def main(argv: "list[str] | None" = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", type=Path, required=True)
    ap.add_argument("--source", action="append", required=True, help="episode=path (repeatable)")
    ap.add_argument("--arms", default="A,C,D,E")
    ap.add_argument("--k", type=int, default=5)
    ap.add_argument("--real-premium", action="store_true", help="use the paid Sonnet client (needs key + budget)")
    ap.add_argument("--orders", default="chrono,reversed,shuffle-1,shuffle-2,shuffle-3",
                    help="presentation orders voted over by the model arms (use chrono for a single-order debug run)")
    ap.add_argument("--plan", action="store_true", help="print the job plan and exit")
    a = ap.parse_args(argv)
    sources = dict(s.split("=", 1) for s in a.source)
    cfg = E1Config(root=a.root.resolve(), sources=sources, arms=a.arms.split(","), k=a.k,
                   mock_premium=not a.real_premium, orders=tuple(a.orders.split(",")))
    jobs = B.plan_jobs(list(sources), cfg.arms)
    if a.plan:
        for j in jobs:
            print(j.id, "(gpu)" if j.gpu else "", "(paid)" if j.paid else "")
        return 0
    B.acquire_lock(cfg.root / ".lock")
    try:
        summary = B.run_jobs(jobs, make_runner(cfg), cfg.root / "machine_log.csv", sampler=default_sampler)
    finally:
        B.release_lock(cfg.root / ".lock")
    print(json.dumps(summary))
    return 0 if not summary["failed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
