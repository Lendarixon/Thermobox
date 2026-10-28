import numpy as np
from thermobox.contracts import WorldConfig
from thermobox.sim import Sim
def stats(tag, cfg):
    s = Sim(cfg)
    cap = s.eco.cap.sum(axis=1)
    land = cap > 0
    print(tag, "cells", cfg.width * cfg.height, "land", int(land.sum()), "agents", int(s.a['alive'].sum()),
          "agents/land-cell %.2f" % (s.a['alive'].sum() / max(1, land.sum())), "cap/land-cell %.1f" % cap[land].mean(),
          "stock/land-cell %.1f" % s.eco.stock.sum(axis=1)[land].mean())
    return s
stats("baseline 48x48 1000 agents", WorldConfig(seed=1, n_agents=1000, width=48, height=48, max_agents=4000))
c = WorldConfig(seed=1, n_agents=2000, width=360, height=180, max_agents=8000); c.geography = True
s = Sim(c)
cap = s.eco.cap.sum(axis=1); land = cap > 0
print("planet 360x180 geography=True 2000 agents: land cells", int(land.sum()), "cap/land-cell %.1f" % cap[land].mean(),
      "stock/land-cell %.1f" % s.eco.stock.sum(axis=1)[land].mean(), "agents/land-cell %.3f" % (2000 / land.sum()))
