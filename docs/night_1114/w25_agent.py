import os, sys, json
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from thermobox.presets import preset_args
from thermobox.godot_bridge import WorldSession
s = WorldSession.create(**preset_args("reference"))
for _ in range(20): s.step()
d = s.rpc({"id":"a","cmd":"agent","agent_idx":0})["data"]
print("AGENT_KEYS", sorted(d.keys()))
print(json.dumps({k: d[k] for k in d if k in ("decision","label","body","energy","limiting","name")}, indent=1, default=str)[:2500])
