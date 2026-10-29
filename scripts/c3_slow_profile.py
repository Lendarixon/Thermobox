import sys, time, cProfile, pstats; sys.path.insert(0, r'C:\Users\ninja\Desktop\Thermobox')
from thermobox.sim import Sim
from thermobox.contracts import WorldConfig
sim = Sim(WorldConfig(seed=1, width=24, height=24, n_agents=300, max_agents=1200, pool=True, decider='energy', chem_canonical=sys.argv[1] if len(sys.argv) > 1 else 'legacy'))
t0 = time.time()
for t in range(1, 201):
    s = time.time(); sim.step(); dt = time.time() - s
    if t % 20 == 0 or dt > 5: print(t, 'tick sec', round(dt, 2), 'alive', int(sim.a['alive'].sum()), 'total', round(time.time() - t0), flush=True)
    if dt > 5 or time.time() - t0 > 200: break
pr = cProfile.Profile(); pr.enable(); sim.step(); pr.disable()
pstats.Stats(pr).sort_stats('cumulative').print_stats(14)
