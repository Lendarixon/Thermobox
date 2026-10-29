import sys; sys.path.insert(0, r'C:\Users\ninja\Desktop\Thermobox'); sys.path.insert(0, r'C:\Users\ninja\Desktop\Thermobox\scripts')
import formation_diag as fd
from thermobox.sim import Sim
from thermobox.contracts import WorldConfig
orig = Sim._die
log = []
def die(self, i, cause):
    a = self.a
    log.append((self.tick, int(i), cause, round(float(a['energy'][i]), 1), round(float(a['health'][i]), 3), int(a['age_ticks'][i])))
    return orig(self, i, cause)
Sim._die = die
for seed in (1, 3):
    for thermo in ('formation', 'legacy'):
        log.clear()
        cfg = WorldConfig(seed=seed, width=4, height=3, n_agents=4, max_agents=12)
        sim = Sim(cfg, thermodynamics=thermo); fd.enable_pool(sim)
        h = []
        for t in range(40):
            sim.step()
            if t in (5, 15, 25): h.append([round(float(x), 2) for x in sim.a['health'][:4]])
        print(seed, thermo, log, 'health@5/15/25', h)
