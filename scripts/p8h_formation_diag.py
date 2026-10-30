"""Why do formation-mode agents starve without the pool? Actions, biomass, food, ox, consume outcomes (p8h)."""
import sys, json
import numpy as np
from thermobox.contracts import WorldConfig, N_ACTIONS
from thermobox.sim import Sim
seed = int(sys.argv[1])
cfg = WorldConfig(seed=seed, n_agents=300, width=24, height=24, max_agents=5000, decider="energy",
                  chem_elements="real", chem_canonical="fast", n_elements=9)
s = Sim(cfg, thermodynamics="formation")
sym = s.chem.element_symbols
def name(c):
    a, b = s.chem.graph(int(c)); return "".join(sym[x] for x in a)
print("food_cids", [(c, name(c), round(float(s.chem.formation_energy(c)),1)) for c in s.food_cids], "food", s.food_cid, name(s.food_cid))
print("ox", s.chem.ox_cid, name(s.chem.ox_cid), "food_element", sym[s.eco.food_element])
r = s.chem.contact_routes(s.food_cid, s.chem.ox_cid)
for rx in r[:6]:
    dH = sum(s.chem.formation_energy(c)*q for c,q in rx.produces.items()) - sum(s.chem.formation_energy(c)*q for c,q in rx.consumes.items())
    print(" route", {name(c):q for c,q in rx.consumes.items()}, "->", {name(c):q for c,q in rx.produces.items()}, "dH", round(dH,1), "barrier", round(float(rx.barrier),1))
e0 = s.a["energy"].copy()
cnt = np.zeros(N_ACTIONS, int)
for t in range(60):
    before = s.action_counts.copy(); s.step()
    if t % 10 == 9:
        al = s.a["alive"]
        print(t+1, "alive", int(al.sum()), "E", round(float(s.a["energy"][al].mean()),1), "bio", round(float(s.eco.bio[:,0].sum()),1), round(float(s.eco.bio[:,1].sum()),1),
              "inv", round(float(s.a["inv_qty"][al].sum()),1), "acts", (s.action_counts).tolist())
