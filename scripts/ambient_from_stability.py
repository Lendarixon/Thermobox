"""Derive the world's ambient temperature from the stability of its matter (no tuned threshold).

Criterion (owner decision 2026-10-29): at ambient temperature a typical compound of the planet must outlive the
reference agent lifetime L = genetics.lifespan_ticks for a gene-neutral genome. For compound c with reaction
routes r (bond-exchange with every species present on the planet, incl. itself and the atmosphere), the loss
rate is sum_r exp(-Ea_r / T); lifetime tau_c(T) = 1 / that sum. T_ambient = the T at which the median tau over
the planet's compounds equals L (bisection). Barriers: Chem(barrier="bonds").

  python scripts/ambient_from_stability.py --seeds 1,2,3 [--out reports/ambient_T.json]
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from thermobox import genetics  # noqa: E402
from thermobox.contracts import WorldConfig  # noqa: E402
from thermobox.sim import Sim  # noqa: E402
from thermobox.world_pool import enable_pool  # noqa: E402


def planet_routes(seed, elements="random"):
    if elements == "real":
        cfg = WorldConfig(seed=seed, width=8, height=8, n_agents=0, max_agents=12,
                          n_elements=9, chem_elements="real")
    else:
        cfg = WorldConfig(seed=seed, width=8, height=8, n_agents=0, max_agents=12)
    sim = Sim(cfg, thermodynamics="formation")
    sim.chem.barrier = "bonds"
    pool = enable_pool(sim, heat_capacity="composition", kinetics="unified")
    present = sorted({int(c) for c in np.unique(pool.pool_cid) if c >= 0} | {int(pool.ox_cid)})
    neutral = np.full(len(sim.a["genome"][0]), 128, dtype=np.uint8)
    L = float(genetics.lifespan_ticks(neutral, cfg))
    barriers = {}
    for c in present:
        eas = []
        for p in present:
            for r in sim.chem.exchange_reactions(c, p):
                if c in r.consumes:
                    eas.append(max(0.0, float(r.barrier)))
        barriers[c] = eas
    return sim, present, barriers, L


def median_tau(barriers, T):
    taus = []
    for eas in barriers.values():
        k = float(np.sum(np.exp(-np.asarray(eas) / T))) if eas else 0.0
        taus.append(np.inf if k == 0 else 1.0 / k)
    return float(np.median(taus))


def derive(barriers, L):
    lo, hi = 1e-4, 10.0
    if median_tau(barriers, hi) >= L:
        return hi
    for _ in range(80):
        mid = (lo * hi) ** 0.5
        if median_tau(barriers, mid) >= L:
            lo = mid
        else:
            hi = mid
    return lo


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", default="1,2,3")
    ap.add_argument("--out", default="reports/ambient_T.json")
    ap.add_argument("--elements", default="random", choices=["random", "real"])
    a = ap.parse_args()
    res = []
    for s in [int(x) for x in a.seeds.split(",")]:
        sim, present, barriers, L = planet_routes(s, elements=a.elements)
        allea = np.array([e for v in barriers.values() for e in v]) if any(barriers.values()) else np.zeros(1)
        mins = np.array([min(v) for v in barriers.values() if v])
        T = derive(barriers, L)
        row = dict(seed=s, n_compounds=len(present), n_routes=int(allea.size), lifetime_L=L,
                   Ea_all_pct=[float(x) for x in np.percentile(allea, [5, 25, 50, 75, 95])],
                   Ea_min_per_compound_pct=[float(x) for x in np.percentile(mins, [5, 25, 50, 75, 95])],
                   no_route_compounds=int(sum(1 for v in barriers.values() if not v)),
                   T_ambient=T, median_tau_at_T1=median_tau(barriers, 1.0),
                   frac_Ea_zero=float(np.mean(allea <= 1e-12)))
        res.append(row)
        print(json.dumps(row), flush=True)
    Path(a.out).write_text(json.dumps(res, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
