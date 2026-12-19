import time
from thermobox.contracts import WorldConfig
from thermobox.sim import Sim

cfg = WorldConfig(seed=1, width=48, height=48, n_agents=300, max_agents=2000,
                  decider='energy', chem_elements='real', chem_canonical='fast',
                  n_elements=9, geography=True, body_model='chnops_v1',
                  thermodynamics='formation', established_population=True)
s = Sim(cfg, thermodynamics='formation')
t0 = time.perf_counter()
with open('reports/B1_long.txt', 'w', encoding='utf-8') as f:
    for t in range(400):
        s.step()
        if (t + 1) % 50 == 0:
            f.write('%d %.1fs alive=%d trades=%d\n' % (t + 1, time.perf_counter() - t0,
                                                       s.a['alive'].sum(), s.trades_total))
            f.flush()
print('END', s.a['alive'].sum(), round(time.perf_counter() - t0, 1))
