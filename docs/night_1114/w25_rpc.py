"""W25: RPC surface of the shipped server (scripts/godot_server.py) — count and smoke-test.

Run: cd repo && unset PYTHONHOME; export PYTHONIOENCODING=utf-8 PYTHONPATH=$(pwd); ./venv/Scripts/python.exe docs/night_1114/w25_rpc.py
"""
import json
import os
import re
import sys

_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, _ROOT)

src = open(os.path.join(_ROOT, "thermobox", "godot_bridge.py"), encoding="utf-8").read()
cmds = sorted(set(re.findall(r'if cmd == "([a-z_]+)"', src)))

from thermobox.presets import preset_args
from thermobox.godot_bridge import WorldSession

s = WorldSession.create(**preset_args("reference"))
for _ in range(20):
    s.step()
answers = {}
for c in cmds:
    req = {"id": c, "cmd": c}
    if c == "chunk":
        req.update(cx=0, cy=0)
    if c in ("agent", "player"):
        req.update(agent=0)
    try:
        r = s.rpc(req)
        answers[c] = "ok" if r.get("ok", True) else "error: " + str(r.get("error"))[:80]
    except Exception as exc:  # noqa: BLE001
        answers[c] = "raised " + type(exc).__name__ + ": " + str(exc)[:80]
print(json.dumps({"n_cmds": len(cmds), "cmds": cmds, "answers": answers}, indent=1))
