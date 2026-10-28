"""Trace default player rules through the original player's death or horizon."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

p = argparse.ArgumentParser()
p.add_argument('--source', default=str(Path(__file__).resolve().parents[1]))
p.add_argument('--out', required=True)
p.add_argument('--seeds', type=int, nargs='+', default=[2])
args = p.parse_args()
sys.path.insert(0, args.source)
from thermobox.sim import Sim
from thermobox.contracts import WorldConfig

results = []
for seed in args.seeds:
    sim = Sim(WorldConfig(seed=seed, n_agents=1500, max_agents=20000))
    i = sim.add_player()
    identity = int(sim.a['id'][i])
    rows = []
    for _ in range(600):
        if (sim.tick + 1 + identity) % sim.decide_period == 0:
            view = sim.player_view()
            action = next((d for cond,d in sim.player_rules if sim._condition(i,cond)), {'act':12})
            action = sim._resolve_player_rule(i,action)
            here = next(c for c in view['cells'] if c['x']==view['x'] and c['y']==view['y'])
            rows.append(dict(tick=sim.tick+1, energy=view['energy'], x=view['x'], y=view['y'],
                inv=view['inv'], action=action, here=here['bio'], visible_competitors=len(here['agents']),
                visible_max=max(c['bio'][0] for c in view['cells'])))
        sim.step()
        if rows and rows[-1]['tick']==sim.tick:
            from thermobox import inventory as inv
            rows[-1].update(energy_after=float(sim.a['energy'][i]), inventory_after=inv.contents(sim.a,i),
                actual_action=int(sim.a['last_action'][i]), local_events=[e for e in sim.events if e['tick']==sim.tick
                    and (e['agent']==identity or e['detail'].get('victim')==identity)])
        if int(sim.a['id'][sim.player]) != identity:
            break
    results.append(dict(seed=seed, lifetime=sim.tick, censored=sim.tick==600, rows=rows,
        causes=[e for e in sim.events if e['type']=='death' and e['agent']==identity], ledger=sim.ledger()))
    print('seed=%d player_lifetime=%d censored=%s' % (seed, sim.tick, sim.tick==600),flush=True)
Path(args.out).write_text(json.dumps(results,indent=2),encoding='ascii')
