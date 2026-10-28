import sys
from thermobox.contracts import WorldConfig
from thermobox.sim import Sim
for f in ["geography","modifiers","matter_effects","info_channels","sexes","discovery_metrics"]:
    cfg = WorldConfig(seed=1, n_agents=200, width=24, height=24, max_agents=800); setattr(cfg, f, True)
    s = Sim(cfg)
    for _ in range(60): s.step()
    m = {}
    for l in s.layers: m.update(l.metrics())
    print(f, [type(l).__name__ for l in s.layers], {k: round(float(v),3) for k, v in list(m.items())[:5]})
