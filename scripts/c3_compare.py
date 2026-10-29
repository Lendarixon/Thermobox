"""Lead comparison for C3: legacy vs energy decider with the pool layer on (legacy thermodynamics)."""
import argparse, json, sys, time
from collections import Counter
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import numpy as np
from thermobox.sim import Sim
from thermobox.contracts import WorldConfig

def run(seed, decider, ticks, n):
    sim = Sim(WorldConfig(seed=seed, width=24, height=24, n_agents=n, max_agents=4 * n, pool=True, decider=decider))
    pool = sim._pool_layer()
    deaths = Counter()
    orig = sim._die
    def die(i, cause):
        deaths[cause] += 1
        return orig(i, cause)
    sim._die = die
    births0 = None; amin = n; t0 = time.time()
    for _ in range(ticks):
        sim.step(); amin = min(amin, int(sim.a['alive'].sum()))
    m = pool.metrics()
    pm = {k: float(v) for k, v in m.items() if any(s in k for s in ('take', 'put', 'heat', 'ignit', 'burn'))}
    return dict(seed=seed, decider=decider, alive=int(sim.a['alive'].sum()), alive_min=amin,
                deaths=dict(deaths), sec=round(time.time() - t0, 1), pool=pm,
                action_counts={i: int(c) for i, c in enumerate(sim.action_counts)})

if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--ticks', type=int, default=300); ap.add_argument('--n', type=int, default=300)
    ap.add_argument('--seeds', default='1,2,3'); ap.add_argument('--out', default='reports/c3/compare.json')
    a = ap.parse_args(); res = []
    for s in [int(x) for x in a.seeds.split(',')]:
        for d in ('legacy', 'energy'):
            r = run(s, d, a.ticks, a.n); res.append(r); print(json.dumps({k: r[k] for k in ('seed', 'decider', 'alive', 'alive_min', 'deaths', 'sec')}), flush=True)
    Path(a.out).write_text(json.dumps(res, indent=1), encoding='utf-8')
