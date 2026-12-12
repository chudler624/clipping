import csv
import os
from pathlib import Path

import pytest

from clipcore import e1_batch as B
from clipcore.llm import BudgetExceeded

EPS = ["ep1", "ep2"]


def kinds(jobs):
    return [j.kind for j in jobs]


def test_transcription_precedes_every_llm_job():
    jobs = B.plan_jobs(EPS, ["A", "C", "D", "E"])
    first_llm = next(i for i, j in enumerate(jobs) if j.kind.startswith("select_") and j.kind != "select_random")
    assert all(jobs[i].kind in ("prepare", "candidates") for i in range(first_llm) if jobs[i].kind != "select_random")
    assert [j.episode for j in jobs if j.kind == "prepare"] == EPS


def test_local_llm_jobs_then_unload_then_premium_then_renders():
    jobs = B.plan_jobs(EPS, ["A", "C", "D", "E"])
    k = kinds(jobs)
    last_local = max(i for i, x in enumerate(k) if x == "select_local")
    unload = k.index("unload_all")
    first_render = k.index("render")
    assert last_local < unload < first_render
    assert max(i for i, x in enumerate(k) if x == "select_premium") < first_render


def test_gpu_jobs_are_never_adjacent_to_parallel_work_and_flagged():
    jobs = B.plan_jobs(EPS, ["C", "D"])
    assert all(j.gpu for j in jobs if j.kind in ("prepare", "select_local", "unload_all"))
    assert not any(j.gpu for j in jobs if j.kind in ("candidates", "render", "select_random"))


def test_paid_flag_only_on_premium_jobs():
    jobs = B.plan_jobs(EPS, ["A", "C", "D", "E"])
    assert {j.kind for j in jobs if j.paid} == {"select_premium"}


def test_each_arm_renders_in_its_own_workdir():
    jobs = B.plan_jobs(["ep1"], ["A", "C", "D", "E"])
    dirs = [B.arm_dir(Path("runs/e1"), j.episode, j.arm) for j in jobs if j.kind == "render"]
    assert len(dirs) == len(set(dirs)) == 4


def test_arm_workdir_copies_small_files_links_big_and_excludes_clips(tmp_path):
    prep = tmp_path / "prepared"
    (prep / "clips").mkdir(parents=True)
    (prep / "clips" / "old.mp4").write_bytes(b"x")
    (prep / "transcript.json").write_text("{}")
    (prep / "audio.wav").write_bytes(b"w" * 10)
    a = B.make_arm_workdir(prep, tmp_path / "arms" / "A" / "ep")
    b = B.make_arm_workdir(prep, tmp_path / "arms" / "C" / "ep")
    assert not (a / "clips").exists() and (a / "transcript.json").exists() and (a / "audio.wav").exists()
    (a / "transcript.json").write_text('{"changed": 1}')
    assert (b / "transcript.json").read_text() == "{}" and (prep / "transcript.json").read_text() == "{}"


def read_log(p):
    return list(csv.DictReader(open(p, encoding="utf-8")))


def test_resume_skips_completed_jobs(tmp_path):
    jobs = B.plan_jobs(["ep1"], ["A"])
    ran = []
    log = tmp_path / "machine_log.csv"
    B.run_jobs(jobs[:2], lambda j: ran.append(j.id), log)
    assert ran == [jobs[0].id, jobs[1].id]
    ran.clear()
    B.run_jobs(jobs, lambda j: ran.append(j.id), log)
    assert jobs[0].id not in ran and jobs[1].id not in ran and len(ran) == len(jobs) - 2


def test_failed_job_is_logged_and_batch_continues(tmp_path):
    jobs = B.plan_jobs(["ep1"], ["A"])
    def runner(j):
        if j.kind == "candidates":
            raise RuntimeError("boom")
    log = tmp_path / "log.csv"
    summary = B.run_jobs(jobs, runner, log)
    rows = read_log(log)
    bad = [r for r in rows if r["ok"] == "False"]
    assert len(bad) == 1 and "boom" in bad[0]["error"] and len(rows) == len(jobs)
    assert summary["failed"] == 1 and summary["ok"] == len(jobs) - 1


def test_failed_jobs_are_retried_on_rerun_up_to_the_attempt_cap(tmp_path):
    jobs = B.plan_jobs(["ep1"], ["A"])[:2]
    calls = {"n": 0}
    def flaky(j):
        if j.kind == "prepare":
            calls["n"] += 1
            raise RuntimeError("gpu hiccup")
    log = tmp_path / "log.csv"
    for _ in range(4):
        B.run_jobs(jobs, flaky, log, max_attempts=2)
    assert calls["n"] == 2                     # attempted twice in total, then left alone


def test_budget_exceeded_stops_remaining_paid_jobs_only(tmp_path):
    jobs = B.plan_jobs(["ep1", "ep2"], ["A", "E"])
    done = []
    def runner(j):
        if j.kind == "select_premium" and j.episode == "ep1":
            raise BudgetExceeded("cap")
        done.append(j.id)
    log = tmp_path / "log.csv"
    summary = B.run_jobs(jobs, runner, log)
    assert not any(i.startswith("select_premium") for i in done)               # ep2's paid job was skipped
    assert any(i.startswith("render") for i in done) and any(i.startswith("select_random") for i in done)
    skipped = [r for r in read_log(log) if r["error"].startswith("skipped")]
    assert len(skipped) == 1 and summary["budget_stop"] is True


def test_lock_prevents_a_second_concurrent_run(tmp_path):
    lock = tmp_path / ".lock"
    B.acquire_lock(lock)
    with pytest.raises(B.AlreadyRunning):
        B.acquire_lock(lock)
    B.release_lock(lock)
    B.acquire_lock(lock)
    B.release_lock(lock)


def test_log_records_minutes_and_columns(tmp_path):
    jobs = B.plan_jobs(["ep1"], ["A"])[:1]
    log = tmp_path / "log.csv"
    B.run_jobs(jobs, lambda j: None, log)
    r = read_log(log)[0]
    assert list(r) == B.LOG_COLUMNS and r["ok"] == "True" and float(r["minutes"]) >= 0


# ---- review fix #3/#4 (runner) -----------------------------------------------------------------------------------
def test_a_failed_arm_is_an_error_not_a_success():
    from clipcore import e1_run
    from clipcore.selection import Selection
    bad = Selection("D", "ep", [], [], {}, [], False, "no JSON object found")
    with pytest.raises(RuntimeError, match="no JSON object"):
        e1_run.require_ok(bad, "D")
    e1_run.require_ok(Selection("D", "ep", [{"id": 1}], [], {}, [], True, None), "D")


def test_budget_ledger_is_project_wide_not_per_run_directory(tmp_path):
    from clipcore import e1_run
    a = e1_run.E1Config(root=tmp_path / "pilot", sources={}, arms=[])
    b = e1_run.E1Config(root=tmp_path / "full", sources={}, arms=[])
    assert a.budget_ledger == b.budget_ledger and a.budget_ledger.name == "llm_ledger.csv"


def test_run_jobs_records_hardware_summary_per_job(tmp_path):
    import json
    jobs = [B.Job("select", "ep1", "A"), B.Job("select", "ep1", "C")]
    seen = []

    def runner(job):
        seen.append(job.id)
        if job.arm == "C":
            raise RuntimeError("boom")

    sampler = lambda: {"vram_mib": 10, "gpu_util": 5, "ram_gb": 9.0, "temp_c": 88, "power_w": 7.0,  # noqa: E731
                       "cpu_util": 30.0, "gpu_clock_mhz": 2000, "throttle": ["sw_thermal_slowdown"]}
    log = tmp_path / "machine_log.csv"
    B.run_jobs(jobs, runner, log, echo=lambda s: None, sampler=sampler, monitor_interval_s=0.01)
    lines = [json.loads(x) for x in (tmp_path / "machine_log.hardware.jsonl").read_text().splitlines()]
    assert [x["job"] for x in lines] == ["select:ep1:A", "select:ep1:C"]
    assert lines[0]["ok"] is True and lines[1]["ok"] is False
    assert lines[0]["hardware"]["peak_temp_c"] == 88 and lines[0]["hardware"]["throttle_seconds"]


def test_run_jobs_without_sampler_writes_no_hardware_file(tmp_path):
    B.run_jobs([B.Job("select", "e", "A")], lambda j: None, tmp_path / "m.csv", echo=lambda s: None)
    assert not (tmp_path / "m.hardware.jsonl").exists()
