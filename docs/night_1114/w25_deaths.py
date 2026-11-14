import os, sys, json, collections
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from thermobox.presets import preset_args
from thermobox.godot_bridge import WorldSession
s = WorldSession.create(**preset_args("reference"))
sim = s.sim
for i in range(300): s.step()
print("events", collections.Counter(e["type"] for e in sim.events))
print("body_trade_rejected sample", json.dumps([e for e in sim.events if e["type"]=="body_trade_rejected"][:2])[:600])
print("body_intake sample", json.dumps([e for e in sim.events if e["type"]=="body_intake"][:1])[:400])
