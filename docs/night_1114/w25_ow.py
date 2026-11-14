import os, sys, json
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from thermobox.presets import preset_args
from thermobox.godot_bridge import WorldSession
s = WorldSession.create(**preset_args("reference"))
ow = s.rpc({"id":1,"cmd":"overworld"})["data"]
print("OW_KEYS", sorted(ow.keys()))
pl = ow.get("planet", {})
print("PLANET_KEYS", sorted(pl.keys()))
for k in ("solvent","life","star","atmosphere","summary"):
    print(k, json.dumps(pl.get(k), default=str)[:600])
print("T_range", pl.get("T_range"), "mean", pl.get("mean_T_K"))
