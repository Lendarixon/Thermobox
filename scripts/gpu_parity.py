"""CPU/GPU parity over long runs. CPU backend unless run under scripts/gpu_run.py.

Usage: python scripts/gpu_parity.py --seeds 1,2,3 --n 2000 --ticks 300 --every 10 \
    --out reports/gpu_parity/<tag>.json
Backend is taken from the environment exactly as gpu/bench_gpu_sim.py does:
GpupSim init_backend() uses CPU unless THERMOBOX_GPU=1 (lead runs on the GPU
later via scripts/gpu_run.py, which sets that variable and holds the lock).
This script NEVER requests Vulkan itself.
"""
import argparse
import json
import os
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from gpu import layout
from gpu.gpu_sim import GpuSim
from thermobox.contracts import N_ACTIONS, WorldConfig
from thermobox.sim import Sim


def gini(values):
    v = np.sort(np.maximum(0.0, np.asarray(values, dtype=np.float64).ravel()))
    total = v.sum()
    if v.size == 0 or total == 0:
        return 0.0
    n = v.size
    return float(np.clip(2 * np.dot(np.arange(1, n + 1), v) / (n * total) - (n + 1) / n, 0, 1))


def ks_2samp(x, y):
    """Two-sample KS statistic with numpy only."""
    x = np.sort(np.asarray(x, dtype=np.float64).ravel())
    y = np.sort(np.asarray(y, dtype=np.float64).ravel())
    if x.size == 0 or y.size == 0:
        return 0.0
    grid = np.union1d(x, y)
    fx = np.searchsorted(x, grid, side="right") / x.size
    fy = np.searchsorted(y, grid, side="right") / y.size
    return float(np.max(np.abs(fx - fy)))


def _inv_mass(a, chem, alive):
    if alive.size == 0:
        return 0.0
    cids, qty = a["inv_cid"][alive], a["inv_qty"][alive].astype(np.float64)
    valid = (cids >= 0) & (qty > 0)
    if not np.any(valid):
        return 0.0
    masses = np.array([chem.mass(c) for c in range(chem.n_compounds)], dtype=np.float64)
    per_agent = np.sum(np.where(valid, qty * masses[np.maximum(0, cids)], 0.0), axis=1)
    return float(per_agent.mean())


def _current_action_shares(last_action, alive):
    shares = {str(k): 0.0 for k in range(N_ACTIONS)}
    if alive.size == 0:
        return shares
    counts = np.bincount(np.asarray(last_action[alive], dtype=int).ravel(),
                         minlength=N_ACTIONS).astype(np.float64)
    total = counts.sum()
    if total > 0:
        counts /= total
    return {str(k): float(counts[k]) for k in range(N_ACTIONS)}


def _death_causes_cpu(cpu):
    causes = {}
    for e in getattr(cpu, "events", []):
        if isinstance(e, dict) and e.get("type") == "death":
            c = str(e.get("cause", "unspecified"))
            causes[c] = causes.get(c, 0) + 1
    return causes


def sample_cpu(cpu):
    a, alive = cpu.a, np.flatnonzero(cpu.a["alive"])
    e = np.asarray(a["energy"][alive], dtype=np.float64) if alive.size else np.zeros(0)
    total = cpu.ledger()["mass_total"]
    counts = np.asarray(cpu.action_counts, dtype=np.float64)
    cum = counts / counts.sum() if counts.sum() > 0 else counts
    return dict(
        tick=int(cpu.tick), alive=int(alive.size),
        births=int(cpu.births), deaths=int(cpu.deaths),
        deaths_violence=int(cpu.violent_deaths),
        deaths_by_cause=_death_causes_cpu(cpu),
        mean_energy=float(e.mean()) if e.size else 0.0,
        median_energy=float(np.median(e)) if e.size else 0.0,
        gini_energy=gini(e), mass_total=float(total),
        mean_inv_mass=_inv_mass(a, cpu.chem, alive),
        action_shares_current=_current_action_shares(a["last_action"], alive),
        action_shares_cumulative={str(k): float(cum[k]) for k in range(N_ACTIONS)},
        final_energy=None,
    )


def sample_gpu(gsim):
    st = gsim.st
    alive = np.asarray(st.agents["alive"].to_numpy(), dtype=np.int32).nonzero()[0]
    energy = np.asarray(st.agents["energy"].to_numpy(), dtype=np.float64)[alive] \
        if alive.size else np.zeros(0)
    inv_cid = np.asarray(st.agents["inv_cid"].to_numpy(), dtype=np.int32)
    inv_qty = np.asarray(st.agents["inv_qty"].to_numpy(), dtype=np.float64)
    last = np.asarray(st.agents["last_action"].to_numpy())
    row = gsim.snapshot()
    valid = (inv_cid[alive] >= 0) & (inv_qty[alive] > 0) if alive.size else np.zeros((0, 8), bool)
    masses = np.asarray(gsim.tables.mass[:gsim.chem.n_compounds], dtype=np.float64)
    if alive.size and np.any(valid):
        per = np.sum(np.where(valid, inv_qty[alive] * masses[np.maximum(0, inv_cid[alive])], 0.0), axis=1)
        mean_inv = float(per.mean())
    else:
        mean_inv = 0.0
    violent = int(row.get("violent_deaths", 0))
    deaths = int(row.get("deaths", row.get("deaths_total", 0)))
    return dict(
        tick=int(gsim.tick), alive=int(alive.size),
        births=int(row.get("births", 0)), deaths=deaths,
        deaths_violence=violent,
        deaths_by_cause={"violence": violent, "other": max(0, deaths - violent)},
        mean_energy=float(energy.mean()) if energy.size else 0.0,
        median_energy=float(np.median(energy)) if energy.size else 0.0,
        gini_energy=float(row.get("gini_energy", gini(energy))),
        mass_total=float(row.get("mass_total", np.nan)),
        mean_inv_mass=mean_inv,
        action_shares_current=_current_action_shares(last, alive),
        action_shares_cumulative=None,
        final_energy=None,
    )


SUMMARY_METRICS = ("alive", "births", "deaths", "mean_energy", "median_energy",
                   "gini_energy", "mass_total", "mean_inv_mass")


def summarise(c, g):
    c, g = float(c), float(g)
    gap = abs(g - c)
    return gap, gap / max(abs(c), abs(g), 1e-9)


def run_seed(seed, n, ticks, every):
    cfg = WorldConfig(seed=seed, n_agents=n, max_agents=max(4 * n, n + 256))
    cpu = Sim(cfg)
    gsim = GpuSim(cfg)
    cpu_rows, gpu_rows = [sample_cpu(cpu)], [sample_gpu(gsim)]
    for _ in range(ticks):
        cpu.step()
        gsim.step()
        if gsim.tick % every == 0 or gsim.tick == ticks:
            cpu_rows.append(sample_cpu(cpu))
            gpu_rows.append(sample_gpu(gsim))
    for r in cpu_rows:
        r["final_energy"] = None
    cpu_e = np.asarray(cpu.a["energy"][np.flatnonzero(cpu.a["alive"])], dtype=np.float64)
    gpu_e = np.asarray(gsim.st.agents["energy"].to_numpy(), dtype=np.float64)[
        np.asarray(gsim.st.agents["alive"].to_numpy()).nonzero()[0]]
    summary = {}
    for m in SUMMARY_METRICS:
        cs = [r[m] for r in cpu_rows]
        gs = [r[m] for r in gpu_rows]
        gaps = [summarise(c, g) for c, g in zip(cs, gs)]
        summary[m] = dict(cpu=cs, gpu=gs,
                          max_abs_gap=float(max(g[0] for g in gaps)),
                          max_rel_gap=float(max(g[1] for g in gaps)),
                          cpu_final=float(cs[-1]), gpu_final=float(gs[-1]))
    return dict(seed=seed, ticks_sampled=[r["tick"] for r in cpu_rows],
                cpu=cpu_rows, gpu=gpu_rows,
                summary=summary,
                ks=dict(statistic=ks_2samp(cpu_e, gpu_e),
                        n_cpu=int(cpu_e.size), n_gpu=int(gpu_e.size),
                        mean_cpu=float(cpu_e.mean()) if cpu_e.size else 0.0,
                        mean_gpu=float(gpu_e.mean()) if gpu_e.size else 0.0,
                        median_cpu=float(np.median(cpu_e)) if cpu_e.size else 0.0,
                        median_gpu=float(np.median(gpu_e)) if gpu_e.size else 0.0))


def run_parity(seeds, n, ticks, every):
    out = [run_seed(s, n, ticks, every) for s in seeds]
    return dict(backend=layout._INIT.get("arch"),
                gpu_env=os.environ.get("THERMOBOX_GPU", "0"),
                config=dict(n=n, ticks=ticks, every=every),
                seeds=out)


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--seeds", default="1,2,3")
    p.add_argument("--n", type=int, default=2000)
    p.add_argument("--ticks", type=int, default=300)
    p.add_argument("--every", type=int, default=10)
    p.add_argument("--out", default=None)
    a = p.parse_args(argv)
    seeds = [int(s) for s in str(a.seeds).split(",") if str(s).strip() != ""]
    if not seeds or a.n < 1 or a.ticks < 1 or a.every < 1:
        raise ValueError("need >=1 seed and positive --n/--ticks/--every")
    result = run_parity(seeds, a.n, a.ticks, a.every)
    tag = Path(a.out).stem if a.out else "parity_%s" % "-".join(map(str, seeds))
    result["tag"] = tag
    if a.out:
        dest = Path(a.out)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(json.dumps(result, indent=2), encoding="utf-8")
        print("wrote %s backend=%s" % (dest, result["backend"]), flush=True)
    else:
        print(json.dumps({k: v for k, v in result.items() if k != "seeds"}, indent=2), flush=True)
    return result


if __name__ == "__main__":
    main()
