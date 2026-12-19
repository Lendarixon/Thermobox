"""Chunked equivalent of body_trade_check.run for this environment.

The harness restarts long tool calls, so each invocation loads the previous
checkpoint, advances --n ticks with the same Sim.step(), saves and appends one
row.  No simulation parameter changes between chunks.
"""
import argparse
import json
import time
from pathlib import Path

from thermobox.contracts import WorldConfig
from thermobox.sim import Sim

SIZES = {'small': (32, 32, 24, 200), 'medium': (48, 48, 300, 2000)}

ap = argparse.ArgumentParser()
ap.add_argument('--seed', type=int, required=True)
ap.add_argument('--start', type=int, required=True)
ap.add_argument('--n', type=int, default=250)
ap.add_argument('--size', default='medium')
ap.add_argument('--ckpt', required=True)
ap.add_argument('--log', required=True)
a = ap.parse_args()
w, h, n_agents, max_agents = SIZES[a.size]
cfg = WorldConfig(seed=a.seed, width=w, height=h, n_agents=n_agents, max_agents=max_agents,
                  decider='energy', chem_elements='real', chem_canonical='fast',
                  n_elements=9, geography=True, body_model='chnops_v1',
                  thermodynamics='formation', established_population=True)
if a.start == 0:
    s = Sim(cfg, thermodynamics='formation')
else:
    s = Sim.load(a.ckpt)
start_tick = s.tick
t0 = time.perf_counter()
for _ in range(a.n):
    s.step()
elapsed = time.perf_counter() - t0
s.save(a.ckpt)
ledger = s.ledger()
row = dict(seed=a.seed, start=start_tick, end=s.tick, alive=int(s.a['alive'].sum()),
           births=int(s.births), deaths=int(s.deaths), trades=int(s.trades_total),
           mass_drift=abs(float(ledger['mass_drift'])),
           element_error=max(abs(x) for x in ledger['element_relative_error']),
           energy_error=abs(float(ledger['energy_balance_err'])),
           ticks_per_second=a.n / elapsed,
           causes={}, rejected=getattr(s, 'body_rejections', {}),
           intake=dict(getattr(s, 'body_intake', {})),
           body_agent_ticks=int(getattr(s, 'body_agent_ticks', 0)),
           encounters=int(getattr(s, 'body_encounters', 0)))
seen = {}
for e in s.events:
    if e.get('type') == 'death':
        seen[e['cause']] = seen.get(e['cause'], 0) + 1
row['causes'] = seen
with Path(a.log).open('a', encoding='utf-8') as f:
    f.write(json.dumps(row, ensure_ascii=False) + '\n')
print(json.dumps(row, ensure_ascii=False))
