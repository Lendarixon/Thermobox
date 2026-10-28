"""Scratch: legacy-mode 250-tick hash (stage-C compatibility gate).

Definition: Sim(WorldConfig(seed=3, width=24, height=24, n_agents=300,
max_agents=600)) + enable_pool() defaults, 250 steps, CPU.
sha1 over sorted float64 agent arrays (AGENT_FIELDS order) + sorted eco.stock.
Run: venv\\Scripts\\python.exe -B scripts/pool_legacy_hash.py
"""
import hashlib
import numpy as np

from thermobox.contracts import WorldConfig, AGENT_FIELDS
from thermobox.sim import Sim
from thermobox.world_pool import enable_pool


def legacy_hash(ticks=250):
    s = Sim(WorldConfig(seed=3, width=24, height=24, n_agents=300, max_agents=600))
    enable_pool(s)
    for _ in range(ticks):
        s.step()
    h = hashlib.sha1()
    for name in sorted(AGENT_FIELDS.keys()):
        arr = np.sort(np.asarray(s.a[name]).ravel().astype(np.float64))
        h.update(arr.tobytes())
    h.update(np.sort(np.asarray(s.eco.stock).ravel().astype(np.float64)).tobytes())
    return h.hexdigest()


if __name__ == "__main__":
    print(legacy_hash())
