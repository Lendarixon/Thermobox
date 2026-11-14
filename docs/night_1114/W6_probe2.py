"""Scratch probe 2: cost profile of a longer run. Not a deliverable."""
import sys, time
sys.path.insert(0, r"C:\Users\ninja\Desktop\Thermobox")
from thermobox.godot_bridge import WorldSession
s = WorldSession.create(seed=2, size="small", with_player=True, flags="matter_effects,modifiers")
t0 = time.perf_counter()
for k in range(600):
    s.step(1)
    if (k + 1) % 100 == 0:
        st = s.status_summary()
        print(k + 1, round(time.perf_counter() - t0, 1), "alive", st["alive"], "births", st["births"],
              "deaths", st["deaths"], "trades", st["trades_total"], "gen", st["max_generation"],
              "led", {k2: round(v, 12) for k2, v in st["ledger"].items()}, flush=True)
