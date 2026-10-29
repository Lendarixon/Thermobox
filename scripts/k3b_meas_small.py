import sys, time
sys.path.insert(0, '.')
import numpy as np
from thermobox.contracts import WorldConfig
from thermobox.sim import Sim
from thermobox.world_pool import enable_pool
for seed in (1, 2, 3):
    s = Sim(WorldConfig(seed=seed, width=4, height=3, n_agents=4, max_agents=12), thermodynamics='formation')
    s.chem.barrier = 'bonds'
    p = enable_pool(s, heat_capacity='composition', kinetics='unified')
    t0 = time.perf_counter()
    for _ in range(60):
        s.step()
    dt = time.perf_counter() - t0
    m = p.metrics()
    causes = {}
    for e in s.events:
        if e.get('type') == 'death':
            causes[str(e.get('cause', '?'))] = causes.get(str(e.get('cause', '?')), 0) + 1
    print(f'seed {seed} ign={m["pool_ignitions"]} burned={m["pool_burned_mass"]:.1f} ncomp={s.chem.n_compounds} deaths={dict(causes)} s_tick={dt/60:.3f} maxT={m.get("pool_max_T_lump", float("nan")):.3f}')
