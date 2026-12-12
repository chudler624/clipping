"""Resource measurement: samples GPU memory (nvidia-smi) and system RAM once per interval in a thread."""
from __future__ import annotations

import ctypes
import subprocess
import threading
import time
from typing import Callable


class _MemStatus(ctypes.Structure):
    _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong), ("total", ctypes.c_ulonglong),
                ("avail", ctypes.c_ulonglong), ("tpf", ctypes.c_ulonglong), ("apf", ctypes.c_ulonglong),
                ("tv", ctypes.c_ulonglong), ("av", ctypes.c_ulonglong), ("ae", ctypes.c_ulonglong)]


def ram_used_gb() -> float:
    m = _MemStatus()
    m.length = ctypes.sizeof(_MemStatus)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
    return (m.total - m.avail) / 2 ** 30


# NVML clocks-event bits that mean the GPU is being slowed (idle / application-clock / sync-boost / display bits are not).
THROTTLE_BITS = {0x04: "sw_power_cap", 0x08: "hw_slowdown", 0x20: "sw_thermal_slowdown",
                 0x40: "hw_thermal_slowdown", 0x80: "hw_power_brake_slowdown"}


def parse_nvidia_row(line: str) -> dict:
    f = [x.strip() for x in line.strip().split(",")]
    vram, util, temp, power, clock, mask = f[:6]
    bits = int(mask, 16)
    row = {"vram_mib": float(vram), "gpu_util": float(util), "temp_c": float(temp), "power_w": float(power),
           "gpu_clock_mhz": float(clock), "throttle": [name for bit, name in sorted(THROTTLE_BITS.items()) if bits & bit]}
    if len(f) >= 9:  # the driver's own cumulative slowdown counters (microseconds since the driver loaded)
        row.update({"sw_thermal_us": int(f[6]), "hw_thermal_us": int(f[7]), "sw_power_us": int(f[8])})
    return row


class _FileTime(ctypes.Structure):
    _fields_ = [("lo", ctypes.c_ulong), ("hi", ctypes.c_ulong)]


_last_cpu: "tuple[int, int] | None" = None


def cpu_util_pct() -> float:
    """Whole-system CPU load since the previous call (Windows GetSystemTimes); 0.0 on the first call."""
    global _last_cpu
    idle, kern, user = _FileTime(), _FileTime(), _FileTime()
    ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kern), ctypes.byref(user))
    val = lambda f: (f.hi << 32) | f.lo  # noqa: E731
    idle_t, total = val(idle), val(kern) + val(user)  # kernel time includes idle time
    prev, _last_cpu = _last_cpu, (idle_t, total)
    if prev is None or total == prev[1]:
        return 0.0
    return round(100.0 * (1 - (idle_t - prev[0]) / (total - prev[1])), 1)


def default_sampler() -> dict:
    out = subprocess.run(["nvidia-smi", "--query-gpu=memory.used,utilization.gpu,temperature.gpu,power.draw,"
                          "clocks.current.graphics,clocks_throttle_reasons.active,"
                          "clocks_event_reasons_counters.sw_thermal_slowdown,"
                          "clocks_event_reasons_counters.hw_thermal_slowdown,"
                          "clocks_event_reasons_counters.sw_power_cap", "--format=csv,noheader,nounits"],
                         capture_output=True, text=True, timeout=10).stdout
    row = parse_nvidia_row(out.splitlines()[0])
    row.update({"ram_gb": ram_used_gb(), "cpu_util": cpu_util_pct()})
    return row


MAX_PLAUSIBLE_CLOCK_MHZ = 4000  # the RTX 5070 Laptop boosts to ~3090 MHz
GPU_TARGET_TEMP_C = 87  # "GPU Target Temperature Specification" reported by nvidia-smi -q -d TEMPERATURE on this laptop


def summarize_samples(samples: list[dict], interval_s: float = 1.0, temp_limit_c: float = GPU_TARGET_TEMP_C) -> dict:
    if not samples:
        return {"samples": 0}
    peak = lambda k: max(s[k] for s in samples)  # noqa: E731
    out = {"samples": len(samples), "peak_vram_mib": peak("vram_mib"), "peak_gpu_util": peak("gpu_util"),
           "peak_ram_gb": round(peak("ram_gb"), 2), "start_ram_gb": samples[0]["ram_gb"],
           "peak_temp_c": peak("temp_c"), "peak_power_w": peak("power_w"),
           "mean_temp_c": round(sum(s["temp_c"] for s in samples) / len(samples), 2)}
    hot = sum(1 for s in samples if s["temp_c"] >= temp_limit_c)
    out.update({"temp_limit_c": temp_limit_c, "samples_at_or_above_temp_limit": hot,
                "seconds_at_or_above_temp_limit": round(hot * interval_s, 1)})
    cpu = [s["cpu_util"] for s in samples if "cpu_util" in s]
    if cpu:
        out.update({"peak_cpu_util": max(cpu), "mean_cpu_util": round(sum(cpu) / len(cpu), 2)})
    raw = [s["gpu_clock_mhz"] for s in samples if "gpu_clock_mhz" in s]
    clk = [c for c in raw if 0 < c <= MAX_PLAUSIBLE_CLOCK_MHZ]   # nvidia-smi occasionally returns garbage under load
    if clk:
        out.update({"min_gpu_clock_mhz": min(clk), "max_gpu_clock_mhz": max(clk),
                    "clock_glitches_ignored": len(raw) - len(clk)})
    secs: dict = {}
    for s in samples:
        for name in s.get("throttle", []):
            secs[name] = round(secs.get(name, 0.0) + interval_s, 1)
    out["throttle_seconds"] = secs
    out["hw_thermal_slowdown_seen"] = "hw_thermal_slowdown" in secs
    if "sw_thermal_us" in samples[0] and "sw_thermal_us" in samples[-1]:
        delta = lambda k: round((samples[-1][k] - samples[0][k]) / 1e6, 2)  # noqa: E731
        out.update({"driver_sw_thermal_slowdown_s": delta("sw_thermal_us"),
                    "driver_hw_thermal_slowdown_s": delta("hw_thermal_us"),
                    "driver_sw_power_cap_s": delta("sw_power_us")})
        out["hw_thermal_slowdown_seen"] = out["hw_thermal_slowdown_seen"] or out["driver_hw_thermal_slowdown_s"] > 0
    return out


class ResourceMonitor:
    """``with ResourceMonitor() as m: ...; m.summary()`` -> peaks observed while the block ran."""

    def __init__(self, interval_s: float = 1.0, sampler: Callable[[], dict] = default_sampler):
        self.interval_s, self.sampler = interval_s, sampler
        self.samples: list[dict] = []
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                self.samples.append(self.sampler())
            except Exception:  # a failed sample must never break the measured work
                pass
            self._stop.wait(self.interval_s)

    def __enter__(self) -> "ResourceMonitor":
        self._thread.start()
        return self

    def __exit__(self, *exc) -> None:
        self._stop.set()
        self._thread.join(timeout=5)

    def summary(self) -> dict:
        return summarize_samples(self.samples, self.interval_s)
