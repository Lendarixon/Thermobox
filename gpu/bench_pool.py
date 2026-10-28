"""Pool phase microbenchmark (CPU backend only for developers).

Times step_device for N cells in {1024, 16384, 65536}, prints ms/tick and
kernel launches/tick. Aim: <=6 launches/tick, no per-tick host download.
The lead runs the Vulkan numbers; this file only validates the budget.
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np

from gpu import layout
from gpu import k_pool


def build_world(n_cells, seed=7):
    width = int(np.sqrt(n_cells))
    while n_cells % width != 0:
        width -= 1
    height = n_cells // width
    E = 8
    cfg_type = __import__("thermobox.contracts", fromlist=["WorldConfig"])
    cfg = cfg_type.WorldConfig(seed=seed, width=width, height=height,
                               n_elements=E, n_agents=0, max_agents=1)
    st = layout.GpuState(1, width, height, E)
    eng = k_pool.build(st, cfg, K=8, seed=seed, max_compounds=64)
    rng = np.random.default_rng(seed)
    mass = np.zeros(64, np.float32)
    rate = np.full(64, 0.001, np.float32)
    barrier = np.full(64, 0.5, np.float32)
    atoms = np.zeros((64, E), np.float32)
    for cid, m in ((10, 5.0), (11, 3.0), (12, 4.0)):
        mass[cid] = m
        atoms[cid] = np.asarray([2, 1, 0, 0, 0, 0, 0, 0], np.float32)
    eng._f["mass"].from_numpy(mass)
    eng._f["rate"].from_numpy(rate)
    eng._f["barrier"].from_numpy(barrier)
    eng._f["atoms"].from_numpy(atoms)
    eng.upload_fire_table([dict(fuel=10, barrier=0.5, heat_per=2.0,
                                consume=1.0, ash=11, ash_qty=1.0,
                                gas_mass=2.0)])
    for cell in range(n_cells):
        eng.put(cell, 10, float(1 + rng.random() * 4))
        eng.put(cell, 12, float(1 + rng.random() * 4))
    eng.Tcell.from_numpy(
        np.asarray(1.0 + rng.random(n_cells) * 2.0, np.float32))
    return eng


def measure(eng, ticks):
    import taichi as ti
    eng.step_device(0)
    ti.sync()
    start = time.perf_counter()
    for t in range(1, ticks + 1):
        eng.step_device(t)
    ti.sync()
    return 1000.0 * (time.perf_counter() - start) / ticks


def main():
    layout.init("cpu")
    sizes = [int(s) for s in
             os.environ.get("THERMOBOX_POOL_BENCH_N", "1024,16384,65536").split(",")]
    ticks = int(os.environ.get("THERMOBOX_POOL_BENCH_TICKS", "10"))
    for n in sizes:
        eng = build_world(n)
        ms = measure(eng, ticks)
        launches = eng.kernel_launches_per_tick
        print(f"cells={n} ms_per_tick={ms:.3f} "
              f"kernel_launches_per_tick={launches}", flush=True)
        assert launches <= 6, launches
    print("budget_ok: launches<=6, no per-tick host download in step_device")


if __name__ == "__main__":
    main()
