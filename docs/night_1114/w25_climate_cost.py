import os, sys, time, json
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from thermobox.presets import preset_args
from thermobox.godot_bridge import WorldSession
res={}
for flags in (["matter_effects","modifiers"], ["matter_effects","modifiers","climate"]):
    a=dict(preset_args("reference")); a["flags"]=flags
    s=WorldSession.create(**a)
    t=time.perf_counter()
    for i in range(100): s.step()
    dt=time.perf_counter()-t
    st=s.status_summary()
    res["+".join(flags)]={"s_100":round(dt,2),"ticks_per_s":round(100/dt,2),"alive":st["alive"],"births":st["births"],"deaths":st["deaths"]}
print(json.dumps(res,indent=1))
