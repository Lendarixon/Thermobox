"""Sequential, reproducible spec-gap acceptance runs (ASCII output)."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ['NUMBA_CACHE_DIR'] = str(ROOT / '.numba_cache')
os.environ['NUMBA_NUM_THREADS'] = '6'
os.environ['OPENBLAS_NUM_THREADS'] = '1'
from thermobox.contracts import WorldConfig
from thermobox.sim import Sim


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('phase', choices=['before', 'after'])
    args = parser.parse_args()
    out = ROOT / 'reports' / ('gaps_' + args.phase)
    out.mkdir(parents=True, exist_ok=True)
    (out / 'source_sha256.json').write_text(json.dumps({
        p.name: hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted((ROOT / 'thermobox').glob('*.py'))}, indent=2), encoding='ascii')
    # Compile on a separate small world; the measured world starts untouched.
    warm = Sim(WorldConfig(n_agents=32, max_agents=64, width=6, height=6))
    for _ in range(8):
        warm.step()
    cases = [('scale_20000', 20000, 40000, 1, 64)]
    cases += [('seed%d_3000' % s, 1000, 2000, s, 3000) for s in (1, 2, 3)]
    summaries = {}
    for name, agents, capacity, seed, ticks in cases:
        sim = Sim(WorldConfig(seed=seed, n_agents=agents, max_agents=capacity))
        minimum = agents
        start = time.perf_counter()
        for _ in range(ticks):
            sim.step()
            minimum = min(minimum, int(sim.a['alive'].sum()))
            if sim.tick % 500 == 0:
                print('%s tick=%d alive=%d' % (name, sim.tick, sim.a['alive'].sum()), flush=True)
        elapsed = time.perf_counter() - start
        if sim.metrics.history[-1]['tick'] != sim.tick:
            sim._snapshot()
        summary = dict(initial=agents, capacity=capacity, seed=seed, ticks=ticks,
                       alive=int(sim.a['alive'].sum()), minimum=minimum,
                       seconds=elapsed, tps=ticks / elapsed, ledger=sim.ledger(),
                       actions=sim.action_counts.tolist(),
                       folded_primitives=len(sim.chem._folded),
                       latest=sim.metrics.history[-1])
        summaries[name] = summary
        (out / (name + '.json')).write_text(json.dumps(summary, indent=2), encoding='ascii')
        print('DONE %s tps=%.3f alive=%d minimum=%d' %
              (name, summary['tps'], summary['alive'], minimum), flush=True)
        if args.phase == 'after' and name == 'scale_20000':
            assert summary['tps'] >= 5, '20k speed gate failed'
    (out / 'summary.json').write_text(json.dumps(summaries, indent=2), encoding='ascii')
    if args.phase == 'after':
        assert summaries['scale_20000']['tps'] >= 5
        assert all(summaries['seed%d_3000' % s]['alive'] >= 300 for s in (1, 2, 3))
        for summary in summaries.values():
            assert abs(summary['ledger']['mass_drift']) < 1e-3
            assert abs(summary['ledger']['energy_balance_err']) / max(1, summary['ledger']['energy_in']) < 1e-6


if __name__ == '__main__':
    main()
