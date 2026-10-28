import numpy as np
from thermobox.contracts import WorldConfig
from thermobox.sim import Sim
from thermobox import world_planet
cfg = WorldConfig(seed=1, n_agents=2000, width=180, height=90, max_agents=8000)
s = Sim(cfg)
base = s.eco.cap.sum(axis=1).copy()
print("before layer: cap/cell mean %.1f" % base.mean())
s.cfg.geography = True
layer = world_planet.make_layer(s); s.layers.append(layer); layer.on_init()
cap = s.eco.cap.sum(axis=1); land = cap > 0
c = layer.terrain["capacity"]
print("capacity map: min %.3f max %.3f mean(land) %.3f; land cells %d" % (c.min(), c.max(), c[c > 0].mean(), (c > 0).sum()))
print("after layer: eco cap/land-cell mean %.1f median %.1f p10 %.1f p90 %.1f ; stock/land-cell %.1f" % (
    cap[land].mean(), np.median(cap[land]), np.percentile(cap[land], 10), np.percentile(cap[land], 90), s.eco.stock.sum(axis=1)[land].mean()))
a = s.a; al = a["alive"].astype(bool)
cells = a["y"][al].astype(int) * 180 + a["x"][al].astype(int)
print("agents on cells with cap==0:", int((cap[cells] <= 0).sum()), "of", int(al.sum()), " | energy mean %.1f" % a["energy"][al].mean())
