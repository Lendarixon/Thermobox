"""Climate coupled into Sim.step (W22): ledger closes, run is deterministic, overlay is served."""
import hashlib

import numpy as np

from thermobox.godot_bridge import WorldSession

FLAGS = "matter_effects,modifiers,diurnal,climate"


def _run(ticks: int):
    s = WorldSession.create(seed=1, size="small", with_player=False, flags=FLAGS)
    d = s.rpc({"cmd": "step", "ticks": ticks})["data"]
    co = s.rpc({"cmd": "climate_overlay"})
    h = hashlib.sha256()
    a = s.sim.a
    for key in sorted(a.keys()):
        h.update(np.ascontiguousarray(a[key]).tobytes())
    return d, co, h.hexdigest()


def test_climate_sim_ledger_determinism_overlay():
    d1, co, h1 = _run(40)
    _, _, h2 = _run(40)
    assert h1 == h2
    ld = d1["ledger"]
    assert abs(ld["mass_drift"]) < 1e-12
    assert ld["max_elem_rel_err"] < 1e-9
    assert co["ok"] is True
    data = co["data"]
    assert data["enabled"] is True
    for key in ("T_air_K", "precip_mm", "fire"):
        assert key in data
