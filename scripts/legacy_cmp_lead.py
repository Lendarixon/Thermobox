import sys, hashlib
from thermobox.contracts import WorldConfig
from thermobox.sim import Sim
s = Sim(WorldConfig(seed=3, width=24, height=24, n_agents=300, max_agents=900))
for _ in range(250):
    s.step()
h = hashlib.sha1()
for k in sorted(s.a):
    v = s.a[k]
    try:
        h.update(v.tobytes())
    except Exception:
        pass
h.update(s.eco.stock.tobytes())
print(sys.path[0][-12:], s.metrics.history[-1].get("n_alive"), h.hexdigest())
