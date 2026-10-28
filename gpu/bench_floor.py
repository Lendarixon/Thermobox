"""Floor benchmark for G1 ecology and G2 life kernels (CPU by default).

Builds the 64x64 world with N agents (env THERMOBOX_BENCH_N, default 5000),
times each kernel separately and the total per tick with ti.sync, and prints
a table plus the number of kernel launches per tick.

  PYTHONPATH=<repo> venv\\Scripts\\python.exe gpu\\bench_floor.py
  THERMOBOX_BENCH_N=20000 THERMOBOX_BENCH_TICKS=10 venv\\Scripts\\python.exe gpu\\bench_floor.py
  THERMOBOX_FLOOR_LEGACY=1 ...   # compare the old launch sequence

Vulkan is used ONLY when started by scripts/gpu_run.py (THERMOBOX_GPU=1 with
its held lock); otherwise the Taichi CPU backend is used. ASCII only.
"""
import os
import time
from pathlib import Path

import numpy as np
import taichi as ti

N = int(os.environ.get("THERMOBOX_BENCH_N", "5000"))
TICKS = int(os.environ.get("THERMOBOX_BENCH_TICKS", "10"))
LEGACY = os.environ.get("THERMOBOX_FLOOR_LEGACY", "0") == "1"


def init_backend():
    from gpu import layout
    if os.environ.get("THERMOBOX_GPU") == "1":
        from gpu.gpu_lock import LOCK
        owner = os.environ.get("THERMOBOX_LOCK_PID", "")
        if not owner or not Path(LOCK).exists() or Path(LOCK).read_text().strip() != owner:
            raise RuntimeError("Vulkan benchmark requires scripts/gpu_run.py and its held lock")
        layout.init("vulkan")
        return "vulkan"
    layout.init("cpu")
    return "cpu"


def med(xs):
    return float(np.median(np.asarray(xs, dtype=np.float64)))


def time_stages(stages, ticks, tick0=1):
    """Run stage callables in order per tick; return {name: median ms}."""
    samples = {name: [] for name, _ in stages}
    for t in range(tick0, tick0 + ticks):
        for name, fn in stages:
            start = time.perf_counter()
            fn(t)
            ti.sync()
            samples[name].append((time.perf_counter() - start) * 1000.0)
    return {name: med(v) for name, v in samples.items()}


def main():
    backend = init_backend()
    from gpu import k_ecology, k_life
    from gpu.verify_support import world

    width = height = 64
    n_cap = N + 512
    cfg, chem, eco, st, a = world(n=n_cap, alive=N, width=width, height=height, seed=13)
    a["age_ticks"][:N] = 100
    st.upload_agents(a)

    eco_eng = k_ecology.build(st, cfg, chem=chem)
    life = k_life.build(st, cfg, chem=chem)
    life.bin_agents()
    life.init_free_list()

    # Compile all paths once.
    eco_eng.step(0)
    life.bin_agents()
    life.step_device(0)
    ti.sync()

    # Fresh bins for the timed region.
    life.bin_agents()

    eco_stages = [(name, fn) for name, fn in eco_eng.floor_stages]

    sk = life.stage_kernels

    # Time G1 stages (prepare+gather argless kernels = one ecology tick).
    eco_times = time_stages(
        [(n, (lambda f: (lambda t: f()))(f)) for n, f in eco_stages], TICKS)

    # Time G2 stages in tick order (one life tick per iteration).
    # Legacy order mirrors the old step_device sequence (8 launches incl.
    # the pre-metabolism free rebuild); snapshot+clear_heat are timed via
    # their exact legacy kernels.
    if LEGACY:
        g2_times = time_stages(
            [("bin", lambda t: life.bin_agents()),
             ("device_free_pre", lambda t: sk["device_free"]()),
             ("cache_tox", lambda t: sk["cache_toxicity"]()),
             ("metabolism", lambda t: sk["metabolism"](int(t))),
             ("snapshot", lambda t: sk["snapshot"]()),
             ("clear_heat", lambda t: sk["clear_heat"]()),
             ("device_free", lambda t: sk["device_free"]()),
             ("births", lambda t: sk["births"](int(t))),
             ("device_totals", lambda t: sk["device_totals"]())], TICKS)
    else:
        g2_times = time_stages(
            [("bin", lambda t: life.bin_agents()),
             ("metab_device", lambda t: sk["metab_device"](int(t))),
             ("birth_prep", lambda t: sk["birth_prep"]()),
             ("device_free", lambda t: sk["device_free"]()),
             ("births", lambda t: sk["births"](int(t))),
             ("device_totals", lambda t: sk["device_totals"]())], TICKS)

    # Total per tick with a single trailing sync.
    totals = []
    for t in range(1000, 1000 + TICKS):
        start = time.perf_counter()
        eco_eng.step(t)
        life.bin_agents()
        life.step_device(t)
        ti.sync()
        totals.append((time.perf_counter() - start) * 1000.0)

    eco_launches = getattr(eco_eng, "kernel_launches_per_tick", len(eco_stages))
    g2_bin_launches = 5 if LEGACY else 4
    g2_step_launches = 8 if LEGACY else 5
    g2_launches = g2_bin_launches + g2_step_launches

    print("backend=%s N=%d ticks=%d legacy=%d" % (backend, N, TICKS, int(LEGACY)))
    print("%-16s %12s" % ("stage", "median_ms"))
    for name, _ in eco_stages:
        print("%-16s %12.4f" % ("g1/" + name, eco_times[name]))
    print("%-16s %12.4f" % ("g1/total_tick", sum(eco_times.values())))
    for name in g2_times:
        print("%-16s %12.4f" % ("g2/" + name, g2_times[name]))
    print("%-16s %12.4f" % ("g2/total_tick", med(totals)))
    print("launches_per_tick: g1=%d g2=%d (bin=%d step=%d)" % (
        eco_launches, g2_launches, g2_bin_launches, g2_step_launches))


if __name__ == "__main__":
    main()
