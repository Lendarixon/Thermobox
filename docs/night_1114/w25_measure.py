"""W25 measurement: server RSS / tick rate on the reference world (small, 300 ticks).

Run: cd repo && unset PYTHONHOME; export PYTHONIOENCODING=utf-8 PYTHONPATH=$(pwd); ./venv/Scripts/python.exe docs/night_1114/w25_measure.py
Prints JSON. Working set via kernel32 K32GetProcessMemoryInfo (psutil is not installed in venv).
"""
from __future__ import annotations

import json
import os
import sys
import time

_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)


def rss_bytes() -> int:
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes

        class PMC(ctypes.Structure):
            _fields_ = [
                ("cb", wintypes.DWORD),
                ("PageFaultCount", wintypes.DWORD),
                ("PeakWorkingSetSize", ctypes.c_size_t),
                ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t),
                ("PeakPagefileUsage", ctypes.c_size_t),
            ]

        pmc = PMC()
        pmc.cb = ctypes.sizeof(PMC)
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.K32GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(PMC), wintypes.DWORD]
        k32.K32GetProcessMemoryInfo.restype = wintypes.BOOL
        k32.GetCurrentProcess.restype = wintypes.HANDLE
        if not k32.K32GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(pmc), pmc.cb):
            return -1
        return int(pmc.WorkingSetSize)
    return -1


def main() -> None:
    from thermobox.presets import preset_args
    from thermobox.godot_bridge import WorldSession

    args = preset_args("reference")
    t0 = time.perf_counter()
    session = WorldSession.create(**args)
    create_s = time.perf_counter() - t0
    rss_after_create = rss_bytes()
    rss_peak = rss_after_create

    t1 = time.perf_counter()
    for i in range(300):
        session.step()
        if i % 25 == 0:
            rss_peak = max(rss_peak, rss_bytes())
    step_s = time.perf_counter() - t1
    rss_after = rss_bytes()

    st = session.status_summary()
    out = {
        "preset": args,
        "create_s": round(create_s, 2),
        "step_300_s": round(step_s, 2),
        "ticks_per_s": round(300 / step_s, 2),
        "rss_after_create_mb": round(rss_after_create / 2**20, 1),
        "rss_after_300_mb": round(rss_after / 2**20, 1),
        "rss_peak_sampled_mb": round(rss_peak / 2**20, 1),
        "status": {k: st[k] for k in ("alive", "births", "deaths", "max_generation", "mean_energy", "ledger") if k in st},
    }
    print(json.dumps(out, indent=1, default=str))


if __name__ == "__main__":
    main()
