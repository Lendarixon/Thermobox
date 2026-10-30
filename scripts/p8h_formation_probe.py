"""Is energy+real chemistry viable under formation thermodynamics without the pool? (p8h, B1 prerequisite)"""
import sys, time, json, traceback
from collections import Counter
from thermobox.contracts import WorldConfig
from thermobox.sim import Sim
seed, n, w, ticks = int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4])
cfg = WorldConfig(seed=seed, n_agents=n, width=w, height=w, max_agents=20000, decider="energy",
                  chem_elements="real", chem_canonical="fast", n_elements=9)
out = dict(seed=seed, n=n, w=w, rows=[])
try:
    s = Sim(cfg, thermodynamics="formation"); t0 = time.time()
    for t in range(1, ticks + 1):
        s.step()
        if t % 50 == 0:
            causes = Counter(e.get("cause") for e in s.events if e["type"] == "death")
            out["rows"].append(dict(t=t, alive=int(s.a["alive"].sum()), births=s.births, deaths=s.deaths,
                                    causes=dict(causes), tps=round(t / (time.time() - t0), 1),
                                    E=round(float(s.a["energy"][s.a["alive"]].mean()), 1) if s.a["alive"].any() else 0))
except Exception:
    out["error"] = traceback.format_exc()[-1500:]
print(json.dumps(out))
