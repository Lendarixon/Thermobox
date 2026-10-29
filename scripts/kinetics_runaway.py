"""K3b runaway scan: one fuel lump + atmosphere, pulse-size bisection.

One cell (1x1), one fuel lump (exothermic exchange partner of the
atmosphere, seed 3 cid 52, Ea>0), atmosphere present via infinite ox
reservoir. No threshold is set: a single heat pulse of varying size is
deposited into the fuel lump, the sim runs N ticks, and peak lump T and
burned mass are reported. Critical pulse (runaway) is found by bisection
on peak-T crossing 1.2 (below decays, above runs away). Do not set any
threshold.
"""
import sys

sys.path.insert(0, ".")

import numpy as np

from thermobox.contracts import WorldConfig
from thermobox.sim import Sim
from thermobox.world_pool import enable_pool

SEED = 3
FUEL_CID = 52
FUEL_QTY = 8.0
TICKS = 120
PEAK_THRESHOLD = 1.2


def run_once(pulse, ticks=TICKS, seed=SEED, fuel_cid=FUEL_CID, fuel_qty=FUEL_QTY):
    s = Sim(WorldConfig(seed=seed, width=1, height=1, n_agents=0, max_agents=12),
            thermodynamics="formation")
    s.chem.barrier = "bonds"
    p = enable_pool(s, heat_capacity="composition", kinetics="unified")
    cell = 0
    p.pool_cid[cell, :] = -1
    p.pool_qty[cell, :] = 0.0
    try:
        p.U_lump[cell, :] = 0.0
    except Exception:
        pass
    p._refresh_C()
    p.put(cell, int(fuel_cid), float(fuel_qty))
    p._refresh_C()
    for sl in range(p.K):
        if int(p.pool_cid[cell, sl]) == int(fuel_cid):
            p.U_lump[cell, sl] = float(p.U_lump[cell, sl]) + float(pulse)
            break
    peak = 0.0
    for _ in range(int(ticks)):
        s.step()
        try:
            tl = float(np.asarray(p.lump_T(cell)).max())
        except Exception:
            tl = 0.0
        if tl > peak:
            peak = tl
    rem = 0.0
    for sl in range(p.K):
        if int(p.pool_cid[cell, sl]) == int(fuel_cid):
            rem += float(p.pool_qty[cell, sl])
    burned = float(fuel_qty) - rem
    try:
        tf = float(np.asarray(p.lump_T(cell)).max())
    except Exception:
        tf = 0.0
    return tf, burned, peak


def find_critical(lo=0.0, hi=200.0, iters=24):
    for _ in range(int(iters)):
        mid = 0.5 * (float(lo) + float(hi))
        _, _, peak = run_once(mid)
        if peak > PEAK_THRESHOLD:
            hi = mid
        else:
            lo = mid
    return 0.5 * (float(lo) + float(hi))


def main():
    pulses = [0, 2, 5, 10, 20, 40, 80, 160]
    print("pulse final_T burned peak_T")
    for pulse in pulses:
        tf, burned, peak = run_once(float(pulse))
        print(f"{pulse} {tf:.4f} {burned:.4f} {peak:.4f}")
    crit = find_critical()
    print(f"critical {crit:.4f}")


if __name__ == "__main__":
    main()
