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


def default_sampler() -> dict:
    out = subprocess.run(["nvidia-smi", "--query-gpu=memory.used,utilization.gpu,temperature.gpu,power.draw",
                          "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=10).stdout
    vram, util, temp, power = [float(x) for x in out.strip().split(", ")]
    return {"vram_mib": vram, "gpu_util": util, "temp_c": temp, "power_w": power, "ram_gb": ram_used_gb()}


def summarize_samples(samples: list[dict]) -> dict:
    if not samples:
        return {"samples": 0}
    peak = lambda k: max(s[k] for s in samples)  # noqa: E731
    return {"samples": len(samples), "peak_vram_mib": peak("vram_mib"), "peak_gpu_util": peak("gpu_util"),
            "peak_ram_gb": round(peak("ram_gb"), 2), "start_ram_gb": samples[0]["ram_gb"],
            "peak_temp_c": peak("temp_c"), "peak_power_w": peak("power_w")}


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
        return summarize_samples(self.samples)
