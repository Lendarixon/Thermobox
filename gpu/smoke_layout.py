"""Vulkan smoke for gpu.layout (run via: python scripts/gpu_run.py 120 gpu/smoke_layout.py)."""
import numpy as np
import taichi as ti
from gpu import layout
from thermobox.contracts import alloc_agents, WorldConfig
from thermobox.ecology import Ecology
from thermobox.chem import Chem

print("arch", layout.init("vulkan"))
cfg = WorldConfig(seed=1, n_agents=50, width=32, height=32, max_agents=200000)
chem = Chem(1, cfg.n_elements)
eco = Ecology(cfg, chem, np.random.default_rng(1))
N = 200000
st = layout.GpuState(N, 32, 32, cfg.n_elements)
a = alloc_agents(N)
a["energy"][:] = 5.0
a["alive"][:] = True
a["x"][:] = np.arange(N) % 32
a["genome"][:] = 9
st.upload_agents(a)
st.upload_cells(eco)
E = st.agents["energy"]
X = st.agents["x"]


@ti.kernel
def step():
    for i in range(E.shape[0]):
        E[i] = E[i] * 0.99 + ti.cast(X[i], ti.f32) * 0.001


import time
step()
ti.sync()
t = time.time()
for _ in range(50):
    step()
ti.sync()
print("ms/step for 200k agents:", (time.time() - t) / 50 * 1000)
b = st.download_agents()
print("energy[0..3]", b["energy"][:3], "genome", b["genome"][0, :3])
c = st.download_cells()
print("stock sum match:", abs(c["stock"].sum() - eco.stock.sum()) < 1e-2)
