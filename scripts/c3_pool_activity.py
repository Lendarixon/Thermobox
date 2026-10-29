import sys, time; sys.path.insert(0, r'C:\Users\ninja\Desktop\Thermobox')
import numpy as np
from thermobox.sim import Sim
from thermobox.contracts import WorldConfig
for d in ('legacy', 'energy'):
    sim = Sim(WorldConfig(seed=1, width=24, height=24, n_agents=300, max_agents=1200, pool=True, decider=d))
    p = sim._pool_layer()
    for t in range(50): sim.step()
    m = p.metrics()
    sizes = [len(sim.chem._graphs[c][0]) for c in range(sim.chem.n_compounds)]
    print(d, 'compounds', sim.chem.n_compounds, 'max atoms', max(sizes), {k: round(float(v), 1) for k, v in m.items() if any(s in k for s in ('take', 'put', 'heat', 'ignit', 'lumps'))}, flush=True)
