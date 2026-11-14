"""Scratch probe: build the godot_server world and time it. Not a deliverable."""
import sys, time
sys.path.insert(0, r"C:\Users\ninja\Desktop\Thermobox")
t0 = time.perf_counter()
from thermobox.godot_bridge import WorldSession
s = WorldSession.create(seed=1, size="small", with_player=True, flags="matter_effects,modifiers")
print("create s", round(time.perf_counter() - t0, 2))
print("cfg", s.sim.cfg.width, s.sim.cfg.height, s.sim.cfg.n_agents, s.sim.cfg.max_agents,
      s.sim.cfg.decider, getattr(s.sim.cfg, "body_model", None), s.sim.thermodynamics,
      [type(l).__name__ for l in s.sim.layers])
t0 = time.perf_counter()
for k in range(50):
    s.step(1)
print("50 ticks", round(time.perf_counter() - t0, 2), "alive", s.status_summary()["alive"],
      "trades", s.sim.trades_total, "births", s.sim.births)
