"""Unattended batch runner for the selection benchmark: GPU-safe job order, isolated per-arm work directories,
resume, bounded retries, a duplicate-run lock and a machine-time log. No orchestration framework: a list of jobs,
one runner callable, one CSV log."""
from __future__ import annotations

import csv
import json
import os
import shutil
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .resources import ResourceMonitor
from .llm import BudgetExceeded

LOG_COLUMNS = ["job", "episode", "arm", "start", "end", "minutes", "ok", "error"]
LOCAL_ARMS = {"C", "D"}
PREMIUM_ARMS = {"E"}
EXTERNAL_ARMS = {"B", "F"}
BIG_FILE_BYTES = 5_000_000


class AlreadyRunning(RuntimeError):
    pass


@dataclass(frozen=True)
class Job:
    kind: str
    episode: str
    arm: str = ""
    gpu: bool = False
    paid: bool = False

    @property
    def id(self) -> str:
        return f"{self.kind}:{self.episode}:{self.arm}"


def plan_jobs(episodes: list[str], arms: list[str]) -> list[Job]:
    """Order matters on an 8 GB GPU: transcribe everything first, then local LLM arms (each unloads its model),
    a safety-net unload, then premium arms, then all renders (CPU) in per-arm directories."""
    jobs = [Job("prepare", e, gpu=True) for e in episodes]
    jobs += [Job("candidates", e) for e in episodes]
    if "A" in arms:
        jobs += [Job("select_random", e, "A") for e in episodes]
    local = [a for a in arms if a in LOCAL_ARMS]
    jobs += [Job("select_local", e, a, gpu=True) for e in episodes for a in local]
    if local:
        jobs.append(Job("unload_all", "", gpu=True))
    jobs += [Job("select_premium", e, a, paid=True) for e in episodes for a in arms if a in PREMIUM_ARMS]
    jobs += [Job("locate", e, a) for e in episodes for a in arms if a in EXTERNAL_ARMS]
    jobs += [Job("render", e, a) for e in episodes for a in arms]
    return jobs


def arm_dir(root: Path, episode: str, arm: str) -> Path:
    """Each arm renders in its own directory because `render --moments` replaces the folder's clips/."""
    return Path(root) / episode / arm


def make_arm_workdir(prepared: Path, dest: Path) -> Path:
    """Copy a prepared episode folder (small files copied, big ones hard-linked, clips/ never copied)."""
    prepared, dest = Path(prepared), Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    for f in prepared.iterdir():
        if f.is_dir():
            continue
        target = dest / f.name
        if target.exists():
            target.unlink()
        if f.stat().st_size >= BIG_FILE_BYTES:
            try:
                os.link(f, target)
                continue
            except OSError:
                pass
        shutil.copyfile(f, target)
    return dest


def acquire_lock(path: Path) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        raise AlreadyRunning(f"{path} exists: another batch is running (or crashed). If it crashed, delete the "
                             "lock file and re-run; completed jobs are skipped.") from None
    with os.fdopen(fd, "w") as f:
        f.write(f"{os.getpid()} {time.strftime('%Y-%m-%dT%H:%M:%S')}\n")


def release_lock(path: Path) -> None:
    Path(path).unlink(missing_ok=True)


def _history(log: Path) -> dict[str, dict[str, int]]:
    h: dict[str, dict[str, int]] = {}
    if Path(log).exists():
        with open(log, encoding="utf-8", newline="") as f:
            for r in csv.DictReader(f):
                d = h.setdefault(r["job"], {"ok": 0, "fail": 0})
                if r["ok"] == "True":
                    d["ok"] += 1
                elif r["ok"] == "False":
                    d["fail"] += 1
    return h


def _append(log: Path, row: list) -> None:
    new = not Path(log).exists()
    Path(log).parent.mkdir(parents=True, exist_ok=True)
    with open(log, "a", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(LOG_COLUMNS)
        w.writerow(row)


def run_jobs(jobs: list[Job], runner: Callable[[Job], None], log: Path, max_attempts: int = 2,
             echo: Callable[[str], None] = print, sampler: "Callable[[], dict] | None" = None,
             monitor_interval_s: float = 2.0) -> dict:
    """Run jobs in order. Completed jobs are skipped (resume); failed jobs are retried on later runs up to
    ``max_attempts``; one failure never stops the batch; BudgetExceeded stops only the remaining paid jobs."""
    hist = _history(log)
    summary = {"ok": 0, "failed": 0, "skipped": 0, "budget_stop": False}
    stamp = lambda t: time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(t))  # noqa: E731
    for n, job in enumerate(jobs, 1):
        h = hist.get(job.id, {"ok": 0, "fail": 0})
        if h["ok"] or h["fail"] >= max_attempts:
            continue
        if job.paid and summary["budget_stop"]:
            _append(log, [job.id, job.episode, job.arm, stamp(time.time()), stamp(time.time()), 0, "skipped",
                          "skipped: spending cap reached earlier in this run"])
            summary["skipped"] += 1
            continue
        t0 = time.time()
        err = ""
        mon = ResourceMonitor(monitor_interval_s, sampler) if sampler else None
        if mon:
            mon.__enter__()
        try:
            runner(job)
        except BudgetExceeded as e:
            err, summary["budget_stop"] = f"BudgetExceeded: {e}", True
        except Exception as e:  # recoverable: log and carry on with the next job
            err = f"{type(e).__name__}: {e}"
        finally:
            if mon:
                mon.__exit__(None, None, None)
        t1 = time.time()
        ok = not err
        if mon:  # one JSON line per job: temperature, throttling, load, memory (sits next to the CSV log)
            hw = Path(log).with_suffix(".hardware.jsonl")
            with open(hw, "a", encoding="utf-8") as f:
                f.write(json.dumps({"job": job.id, "start": stamp(t0), "end": stamp(t1), "ok": ok,
                                    "hardware": mon.summary()}) + "\n")
        _append(log, [job.id, job.episode, job.arm, stamp(t0), stamp(t1), round((t1 - t0) / 60, 3), ok, err])
        summary["ok" if ok else "failed"] += 1
        echo(f"[{time.strftime('%H:%M:%S')}] {n}/{len(jobs)} {job.id} {'ok' if ok else 'FAILED: ' + err} "
             f"({(t1 - t0) / 60:.1f} min)")
    return summary
