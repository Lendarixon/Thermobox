"""Viability of candidate default-world combos: alive/trades/deaths every 100 ticks (p8h stage 0)."""
import sys, time, json
from collections import Counter
from thermobox.contracts import WorldConfig
from thermobox.sim import Sim
seed = int(sys.argv[1]); flags = [f for f in sys.argv[2].split(",") if f]; ticks = int(sys.argv[3])
cfg = WorldConfig(seed=seed, n_agents=1500, width=48, height=48, max_agents=20000, decider="energy",
                  chem_elements="real", chem_canonical="fast", n_elements=9)
for f in flags: setattr(cfg, f, True)
s = Sim(cfg); t0 = time.time(); rows = []
for t in range(1, ticks + 1):
    s.step()
    if t % 100 == 0:
        causes = Counter(e.get("detail", {}).get("cause", "?") for e in s.events if e["type"] == "death")
        rows.append(dict(t=t, alive=int(s.a["alive"].sum()), trades=s.trades_total, births=s.births,
                         deaths=s.deaths, tps=round(t / (time.time() - t0), 1)))
print(json.dumps(dict(seed=seed, flags=flags, rows=rows)))
