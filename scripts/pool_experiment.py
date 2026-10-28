"""MatterPool experiments for the optional PoolLayer (CPU only).

Runs normal-agent simulations with enable_pool and reports viability
(alive >= 300), mass closure (abs mass_drift <= 1e-4), fire activity
(ignitions / fire events / burned mass) and lump density (lumps/cell).

Default: 3 seeds x 800 ticks x 1000 agents, 32x32 world, CPU only.
"""
import argparse
import sys
import time

import numpy as np

from thermobox.contracts import WorldConfig
from thermobox.sim import Sim
from thermobox.world_pool import enable_pool


def make_sim(seed, n_agents, width=32, height=32, **pool_kw):
    cfg = WorldConfig(seed=seed, width=width, height=height,
                      n_agents=n_agents, max_agents=2 * n_agents)
    sim = Sim(cfg)
    layer = enable_pool(sim, **pool_kw)
    return sim, layer


def run(seed, ticks, n_agents, **pool_kw):
    sim, layer = make_sim(seed, n_agents, **pool_kw)
    for _ in range(ticks):
        sim.step()
    m = layer.metrics()
    d = layer.diagnose()
    drift = abs(sim.ledger()["mass_drift"])
    alive = int(sim.a["alive"].sum())
    heats = m["pool_heats"]
    learned = m["pool_learning_updates"]
    expired = m["pool_expired"]
    wit_share = learned / max(1, learned + expired)
    return dict(seed=seed, alive=alive, drift=drift,
                ignitions=m["pool_ignitions"],
                fire_events=m["pool_fire_events"],
                burned_mass=m["pool_burned_mass"],
                lumps_per_cell=m["pool_lumps_per_cell"],
                frac_full=d["frac_cells_full"],
                qty_p50=d["lump_qty_p50"],
                qty_p90=d["lump_qty_p90"],
                qty_max=d["lump_qty_max"],
                top_share=d["mass_top_share"],
                max_T=m["pool_max_T"],
                merged_mass=m["pool_merged_mass"],
                mineralized=m["pool_mineralized_mass"],
                evictions=m["pool_evictions"],
                evicted_mass=m["pool_evicted_mass"],
                last_evict=(m["pool_last_evicted_cid"],
                            m["pool_last_evicted_qty"]),
                heats=heats,
                ign_per_heat=(m["pool_ignitions"] / heats if heats else 0.0),
                heats_no_fuel=m["pool_heats_no_fuel"],
                no_fuel=m["pool_fire_no_fuel"],
                no_ox=m["pool_fire_no_oxidiser"],
                below_barrier=m["pool_fire_below_barrier"],
                n_fuels=m["pool_n_fuels"],
                learning=learned,
                expired=expired,
                wit_share=wit_share)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ticks", type=int, default=800)
    ap.add_argument("--agents", type=int, default=1000)
    ap.add_argument("--seeds", default="1,2,3")
    ap.add_argument("--pool-k", default="8",
                    help="comma-separated PoolLayer K values to compare")
    ap.add_argument("--quick", action="store_true",
                    help="smoke: 1 seed x 150 ticks x 100 agents")
    args = ap.parse_args()
    seeds = [int(s) for s in args.seeds.split(",")]
    ks = [int(k) for k in args.pool_k.split(",")]
    if args.quick:
        seeds, ticks, nagents = seeds[:1], 150, 100
    else:
        ticks, nagents = args.ticks, args.agents
    t0 = time.time()
    ok = True
    gate_alive = 300 if not args.quick else 0  # quick smoke: drift only
    for K in ks:
        print("== K=%d ==" % K)
        for s in seeds:
            r = run(s, ticks, nagents, K=K)
            print("seed %(seed)d alive=%(alive)d drift=%(drift).2e "
                  "ignitions=%(ignitions)d fire_events=%(fire_events)d "
                  "burned=%(burned_mass).1f lumps/cell=%(lumps_per_cell).2f "
                  "full=%(frac_full).2f q50=%(qty_p50).1f q90=%(qty_p90).1f "
                  "qmax=%(qty_max).1f topshare=%(top_share).3f "
                  "maxT=%(max_T).2f merged=%(merged_mass).1f "
                  "mineralized=%(mineralized).1f "
                  "evict=%(evictions)d evmass=%(evicted_mass).1f "
                  "lastevict=%(last_evict)s "
                  "heats=%(heats)d ign/heat=%(ign_per_heat).4f "
                  "fuels=%(n_fuels)d "
                  "heats_nofuel=%(heats_no_fuel)d "
                  "fire{no_fuel=%(no_fuel)d,no_ox=%(no_ox)d,"
                  "below=%(below_barrier)d} "
                  "learn_wit=%(learning)d learn_exp=%(expired)d "
                  "wit_share=%(wit_share).2f" % r)
            ok &= r["drift"] <= 1e-4 and r["alive"] >= gate_alive
    print("elapsed %.0fs gates %s" % (time.time() - t0,
                                      "PASS" if ok else "FAIL"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
