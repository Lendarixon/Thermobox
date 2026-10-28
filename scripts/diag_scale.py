import sys, numpy as np
from thermobox.contracts import WorldConfig
from thermobox.sim import Sim
tag, w, h, n, geo = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]), sys.argv[5] == "geo"
cfg = WorldConfig(seed=1, n_agents=n, width=w, height=h, max_agents=n * 4)
cfg.geography = geo
s = Sim(cfg)
for t in range(1, 301):
    s.step()
    if t in (50, 96, 150, 200, 300):
        print(tag, "tick", t, "alive", int(s.a["alive"].sum()), "births", s.births, "deaths", s.deaths, flush=True)
