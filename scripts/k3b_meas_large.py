import sys, time
sys.path.insert(0, '.')
from thermobox.contracts import WorldConfig
from thermobox.sim import Sim
from thermobox.world_pool import enable_pool
import numpy as np
seed=1
s = Sim(WorldConfig(seed=seed, width=24, height=24, n_agents=300, max_agents=600), thermodynamics='formation')
s.chem.barrier='bonds'
p = enable_pool(s, heat_capacity='composition', kinetics='unified')
t0=time.perf_counter()
for i in range(50):
    s.step()
    if (i+1)%10==0:
        print(f'tick {i+1}', flush=True)
dt=time.perf_counter()-t0
m=p.metrics()
causes={}
for e in s.events:
    if e.get('type')=='death':
        causes[str(e.get('cause','?'))]=causes.get(str(e.get('cause','?')),0)+1
print(f'large seed {seed} ign={m["pool_ignitions"]} burned={m["pool_burned_mass"]:.1f} ncomp={s.chem.n_compounds} deaths={dict(causes)} s_tick={dt/50:.3f} maxT={m.get("pool_max_T_lump", float("nan")):.3f}')
