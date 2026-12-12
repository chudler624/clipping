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


def test_summary_reports_thermal_fields_when_present():
    base = {"vram_mib": 1, "gpu_util": 50, "ram_gb": 10.0, "power_w": 10.0}
    s = summarize_samples([
        {**base, "temp_c": 70, "cpu_util": 20.0, "gpu_clock_mhz": 2500, "throttle": []},
        {**base, "temp_c": 87, "cpu_util": 90.0, "gpu_clock_mhz": 1900, "throttle": ["sw_thermal_slowdown"]},
        {**base, "temp_c": 88, "cpu_util": 60.0, "gpu_clock_mhz": 1800, "throttle": ["sw_thermal_slowdown", "sw_power_cap"]},
        {**base, "temp_c": 80, "cpu_util": 40.0, "gpu_clock_mhz": 2400, "throttle": []},
    ], interval_s=2.0, temp_limit_c=87)
    assert s["peak_cpu_util"] == 90.0 and s["mean_cpu_util"] == 52.5
    assert s["min_gpu_clock_mhz"] == 1800 and s["max_gpu_clock_mhz"] == 2500
    assert s["samples_at_or_above_temp_limit"] == 2 and s["seconds_at_or_above_temp_limit"] == 4.0
    assert s["throttle_seconds"] == {"sw_thermal_slowdown": 4.0, "sw_power_cap": 2.0}
    assert s["hw_thermal_slowdown_seen"] is False
    assert s["mean_temp_c"] == 81.25


def test_parse_nvidia_row_decodes_throttle_bitmask():
    from clipcore.resources import parse_nvidia_row
    row = parse_nvidia_row("4096, 55, 80, 70.5, 2100, 0x0000000000000024")  # NVML: 0x20 sw_thermal_slowdown, 0x04 sw_power_cap
    assert row["vram_mib"] == 4096 and row["gpu_util"] == 55 and row["temp_c"] == 80 and row["gpu_clock_mhz"] == 2100
    assert row["throttle"] == ["sw_power_cap", "sw_thermal_slowdown"]
    assert parse_nvidia_row("1, 2, 3, 4.0, 5, 0x0000000000000001")["throttle"] == []  # bit 1 = GPU idle: not a throttle


def test_driver_thermal_counters_are_parsed_and_reported_as_deltas():
    from clipcore.resources import parse_nvidia_row
    a = {**parse_nvidia_row("1, 2, 80, 4.0, 5, 0x0, 1000000, 0, 500000"), "ram_gb": 1.0}
    assert a["sw_thermal_us"] == 1_000_000 and a["hw_thermal_us"] == 0 and a["sw_power_us"] == 500_000
    b = {**a, "sw_thermal_us": 4_500_000, "hw_thermal_us": 0, "sw_power_us": 900_000}
    s = summarize_samples([a, b])
    assert s["driver_sw_thermal_slowdown_s"] == 3.5 and s["driver_hw_thermal_slowdown_s"] == 0.0
    assert s["driver_sw_power_cap_s"] == 0.4 and s["hw_thermal_slowdown_seen"] is False
    b2 = {**a, "hw_thermal_us": 2_000_000}
    assert summarize_samples([a, b2])["hw_thermal_slowdown_seen"] is True


def test_implausible_clock_readings_are_ignored():
    base = {"vram_mib": 1, "gpu_util": 5, "ram_gb": 1.0, "temp_c": 50, "power_w": 5.0}
    s = summarize_samples([{**base, "gpu_clock_mhz": 2500}, {**base, "gpu_clock_mhz": 22170}, {**base, "gpu_clock_mhz": 180}])
    assert s["max_gpu_clock_mhz"] == 2500 and s["min_gpu_clock_mhz"] == 180 and s["clock_glitches_ignored"] == 1
