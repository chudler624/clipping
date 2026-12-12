import time

from clipcore.resources import ResourceMonitor, summarize_samples


def test_summarize_samples_reports_peaks():
    s = summarize_samples([
        {"vram_mib": 100, "gpu_util": 10, "ram_gb": 14.0, "temp_c": 50, "power_w": 20.0},
        {"vram_mib": 7000, "gpu_util": 95, "ram_gb": 21.5, "temp_c": 70, "power_w": 85.0},
        {"vram_mib": 300, "gpu_util": 20, "ram_gb": 15.0, "temp_c": 60, "power_w": 40.0},
    ])
    assert s["peak_vram_mib"] == 7000 and s["peak_ram_gb"] == 21.5 and s["peak_gpu_util"] == 95
    assert s["peak_temp_c"] == 70 and s["peak_power_w"] == 85.0 and s["samples"] == 3
    assert s["start_ram_gb"] == 14.0


def test_summarize_empty_samples_is_safe():
    assert summarize_samples([]) == {"samples": 0}


def test_monitor_collects_samples_in_background_and_stops():
    n = {"i": 0}

    def sampler():
        n["i"] += 1
        return {"vram_mib": n["i"], "gpu_util": 0, "ram_gb": 10.0, "temp_c": 40, "power_w": 10.0}

    with ResourceMonitor(interval_s=0.01, sampler=sampler) as m:
        time.sleep(0.12)
    s = m.summary()
    assert s["samples"] >= 3 and s["peak_vram_mib"] >= 3
    frozen = n["i"]
    time.sleep(0.05)
    assert n["i"] == frozen  # thread stopped after the with-block
