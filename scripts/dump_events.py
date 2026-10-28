"""Run a sim and dump all events (drained periodically) to a JSONL file for story mining."""
import json, sys
from thermobox.contracts import WorldConfig
from thermobox.sim import Sim
seed, ticks, n, out = int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
s = Sim(WorldConfig(seed=seed, n_agents=n, max_agents=5000))
last, rows = -1, 0
with open(out, 'w') as f:
    for t in range(ticks):
        s.step()
        if t % 20 == 19:
            for e in s.events:
                if e['tick'] > last:
                    f.write(json.dumps(e, default=str) + '\n'); rows += 1
            last = s.tick
        if t % 250 == 249:
            f.write(json.dumps(dict(tick=s.tick, type='SNAPSHOT', alive=int(s.a['alive'].sum()),
                    compounds=s.chem.n_compounds,
                    max_assembly=max(s.chem.assembly_index(c) for c in range(s.chem.n_compounds)))) + '\n')
print('events', rows)
