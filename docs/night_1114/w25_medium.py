import os, sys, json, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from thermobox.godot_bridge import WorldSession
for size in ("medium",):
    t=time.perf_counter(); s = WorldSession.create(seed=1, size=size, flags=["matter_effects","modifiers"]); c=time.perf_counter()-t
    t=time.perf_counter()
    for _ in range(100): s.step()
    d=time.perf_counter()-t
    print(size, "create_s", round(c,2), "ticks_per_s_100", round(100/d,2), "alive", s.status_summary()["alive"])
