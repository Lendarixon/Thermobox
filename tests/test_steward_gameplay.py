"""Tests for Thermobox Steward gameplay: bio_grid, steward_action, milestones, and conservation."""
from __future__ import annotations

import numpy as np

from thermobox.godot_bridge import WorldSession


def _find_land_and_water(session: WorldSession):
    geo = session._geo_layer()
    assert geo is not None
    water = geo.terrain["water"]
    h, w = water.shape
    cell_edge = float(getattr(session.sim.eco, "cell_edge_m", 1000.0))
    land_xz = None
    water_xz = None
    for y in range(h):
        for x in range(w):
            pos = ((x + 0.5) * cell_edge, (y + 0.5) * cell_edge)
            if bool(water[y, x]) and water_xz is None:
                water_xz = pos
            elif not bool(water[y, x]) and land_xz is None:
                land_xz = pos
            if land_xz is not None and water_xz is not None:
                return land_xz, water_xz
    raise AssertionError("expected both land and water cells")


def test_bio_grid_and_status_steward():
    session = WorldSession.create(seed=1, size="small", flags="matter_effects,modifiers,diurnal,climate")
    bg = session.rpc({"cmd": "bio_grid"})
    assert bg["ok"] is True
    assert bg["data"]["schema"] == "thermobox.bio_grid.v1"
    assert len(bg["data"]["bio_kg"]) == int(session.sim.cfg.height)

    st = session.rpc({"cmd": "status"})
    assert st["ok"] is True
    steward = st["data"]["steward"]
    assert steward["energy"] == 100.0
    assert steward["sandbox"] is False
    assert steward["total_count"] == 6


def test_steward_tools_and_conservation():
    session = WorldSession.create(seed=1, size="small", flags="matter_effects,modifiers,diurnal,climate")
    land_xz, water_xz = _find_land_and_water(session)

    # Water rejection
    r_wat = session.rpc({"cmd": "steward_action", "tool": "seed_nutrients", "x_m": water_xz[0], "z_m": water_xz[1]})
    assert r_wat["ok"] is True
    assert r_wat["data"]["applied"] is False
    assert r_wat["data"]["reason"] == "water_cell"
    assert session.steward_energy == 100.0

    # Seed nutrients (25 SE)
    r_seed = session.rpc({"cmd": "steward_action", "tool": "seed_nutrients", "x_m": land_xz[0], "z_m": land_xz[1]})
    assert r_seed["ok"] is True and r_seed["data"]["applied"] is True
    assert session.steward_energy == 75.0

    # Thermal pulse (20 SE)
    r_therm = session.rpc({"cmd": "steward_action", "tool": "thermal_pulse", "x_m": land_xz[0], "z_m": land_xz[1]})
    assert r_therm["ok"] is True and r_therm["data"]["applied"] is True
    assert session.steward_energy == 55.0

    # Spawn founder (40 SE)
    alive_before = int(session.sim.a["alive"].sum())
    r_spawn = session.rpc({"cmd": "steward_action", "tool": "spawn_founder", "x_m": land_xz[0], "z_m": land_xz[1]})
    assert r_spawn["ok"] is True and r_spawn["data"]["applied"] is True
    assert int(session.sim.a["alive"].sum()) == alive_before + 1
    assert session.steward_energy == 15.0

    # Insufficient energy for another spawn_founder (needs 40, has 15)
    r_fail = session.rpc({"cmd": "steward_action", "tool": "spawn_founder", "x_m": land_xz[0], "z_m": land_xz[1]})
    assert r_fail["ok"] is True
    assert r_fail["data"]["applied"] is False
    assert r_fail["data"]["reason"] == "insufficient_energy"

    # Reclaim (+20 SE) on the seeded land cell
    r_rec = session.rpc({"cmd": "steward_action", "tool": "reclaim", "x_m": land_xz[0], "z_m": land_xz[1]})
    assert r_rec["ok"] is True and r_rec["data"]["applied"] is True
    assert session.steward_energy == 35.0

    # Sandbox mode ignores SE cost
    r_sb = session.rpc({"cmd": "steward_action", "tool": "spawn_founder", "x_m": land_xz[0], "z_m": land_xz[1], "sandbox": True})
    assert r_sb["ok"] is True and r_sb["data"]["applied"] is True
    assert session.steward_energy == 35.0

    # Step and verify conservation ledger remains closed
    st = session.step(5)
    led = st["ledger"]
    assert abs(led["mass_drift"]) < 1e-9
    assert abs(led["max_elem_rel_err"]) < 1e-6


def test_milestones_progress_and_recharge():
    session = WorldSession.create(seed=1, size="small", flags="matter_effects,modifiers")
    session.steward_energy = 50.0
    session.step(2)
    assert session.steward_energy >= 53.0
    # Force equilibrium streak milestone check
    session._equilibrium_streak = 29
    session.sim.a["alive"][:125] = True
    session._evaluate_steward_milestones()
    assert "equilibrium" in session._completed_milestones
