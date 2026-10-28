import sys, numpy as np
from thermobox.contracts import WorldConfig
from thermobox.sim import Sim
flag, ticks = sys.argv[1], int(sys.argv[2])
cfg = WorldConfig(seed=2, n_agents=600, width=32, height=32, max_agents=3000); setattr(cfg, flag, True)
s = Sim(cfg)
for t in range(ticks):
    s.step()
    if t % 250 == 249:
        m = {}
        for l in s.layers: m.update(l.metrics())
        print(t + 1, int(s.a['alive'].sum()), {k: round(float(v), 3) for k, v in m.items()}, flush=True)
