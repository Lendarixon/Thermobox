"""Mass/energy ledger of energy+real chemistry under formation thermodynamics, no pool (p8h)."""
import sys, json
from thermobox.contracts import WorldConfig
from thermobox.sim import Sim
seed, ticks = int(sys.argv[1]), int(sys.argv[2])
geo = len(sys.argv) > 3 and sys.argv[3] == "geo"
cfg = WorldConfig(seed=seed, n_agents=200, width=24, height=24, max_agents=5000, decider="energy",
                  chem_elements="real", chem_canonical="fast", n_elements=9, geography=geo)
s = Sim(cfg, thermodynamics="formation")
rows = []
for t in range(1, ticks + 1):
    s.step()
    if t % 25 == 0:
        L = s.ledger()
        rows.append({k: (round(v, 6) if isinstance(v, float) else v) for k, v in L.items()
                     if any(w in k for w in ("err", "drift", "balance", "mass"))} | {"t": t, "alive": int(s.a["alive"].sum())})
print(json.dumps(rows[-1]), json.dumps(rows[0]))
