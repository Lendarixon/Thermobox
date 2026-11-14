"""Tests for observer bridge RPCs, --no-player end-to-end, diurnal/seasonal insolation, and continuous roughness."""
from __future__ import annotations

import json
import math
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

from thermobox import planet_gen, producers, terrain
from thermobox.godot_bridge import WorldSession


def test_agents_all_schema_positions_and_1000_perf():
    sess = WorldSession.create(
        seed=1,
        size="small",
        agents=1050,
        with_player=False,
        flags="matter_effects,modifiers,diurnal",
    )
    sess.step(4)
    # Warm-up populates shape cache
    warm = sess.agents_all()
    assert len(warm["agents"]) >= 1000
    a0 = warm["agents"][0]
    for key in (
        "id", "cx", "cy", "x_m", "z_m", "act",
        "target_cx", "target_cy", "mass_kg", "gen",
        "parents", "energy_frac", "limiting", "shape",
    ):
        assert key in a0, f"missing key {key}"
    assert a0["cx"] * 1000.0 <= a0["x_m"] <= (a0["cx"] + 1) * 1000.0
    assert a0["cy"] * 1000.0 <= a0["z_m"] <= (a0["cy"] + 1) * 1000.0
    assert 0.0 <= a0["energy_frac"] <= 1.0
    assert a0["shape"]["kind"] == "body"

    # Cached steady-state call for 1000 agents must be < 10 ms
    t0 = time.perf_counter()
    res = sess.agents_all()
    dt_ms = (time.perf_counter() - t0) * 1000.0
    assert len(res["agents"]) >= 1000
    assert dt_ms < 10.0, f"agents_all took {dt_ms:.2f} ms (>= 10 ms)"


def test_events_since_chronicle():
    sess = WorldSession.create(seed=1, size="small", with_player=False, flags="matter_effects,modifiers,diurnal")
    sess.step(120)
    ev = sess.events_since(0)
    assert ev["tick"] == 120
    types = {e["type"] for e in ev["events"]}
    assert "birth" in types
    assert "trade" in types
    assert "gen_record" in types
    for e in ev["events"]:
        for key in ("tick", "type", "cx", "cy", "x_m", "z_m"):
            assert key in e
        if e["type"] == "birth":
            assert isinstance(e["parents"], list)
        elif e["type"] == "death":
            assert "cause" in e
        elif e["type"] == "trade":
            assert "who" in e and "what" in e and "how_much" in e
    # Filtering by tick works
    later = sess.events_since(80)
    assert all(e["tick"] >= 80 for e in later["events"])


def test_mechanisms_patch_62_5m_tiling_conserves_biomass():
    sess = WorldSession.create(seed=1, size="small", with_player=False, flags="matter_effects,modifiers")
    sess.step(12)
    w = int(sess.sim.cfg.width)
    bio_cells = np.asarray(sess.sim.eco.bio, dtype=np.float64).sum(axis=1)
    best_cell = int(np.argmax(bio_cells))
    cy, cx = divmod(best_cell, w)

    from thermobox.world_geo import parcel_moles
    pm = float(getattr(sess.sim.eco, "parcel_moles", 0.0) or parcel_moles())
    expected_kg = sum(
        float(sess.sim.eco.bio[best_cell, slot]) * float(sess.sim.chem.mass(int(cid))) * (pm / 1000.0)
        for slot, cid in enumerate(sess.sim.eco.bio_cids)
        if float(sess.sim.eco.bio[best_cell, slot]) > 0.0
    )
    assert expected_kg > 0.0

    # Tile the 1000m x 1000m cell into 16x16 = 256 patches of 62.5m x 62.5m
    tile_m = 62.5
    total_prod_kg = 0.0
    for ix in range(16):
        for iz in range(16):
            patch = sess.mechanisms_patch(cx * 1000.0 + ix * tile_m, cy * 1000.0 + iz * tile_m, tile_m)
            for rec in patch["producers"]:
                total_prod_kg += float(rec["mass_kg"])
                assert "label_en" in rec and "label_ru" in rec and "why" in rec
                assert cx * 1000.0 <= rec["x_m"] <= (cx + 1) * 1000.0
                assert cy * 1000.0 <= rec["z_m"] <= (cy + 1) * 1000.0
            gc = patch.get("ground_cover")
            if gc:
                # Unresolved small producers (WBE spectrum tail) carried as an areal aggregate.
                total_prod_kg += float(gc["mass_kg_m2"]) * tile_m * tile_m
    rel_err = abs(total_prod_kg - expected_kg) / expected_kg
    assert rel_err < 1e-9, f"tile biomass sum mismatch: rel_err={rel_err}"


def test_diurnal_seasonal_insolation_and_night_zero_photosynthesis():
    # Default world has diurnal_cycle=False (preserves legacy hashes)
    sess_off = WorldSession.create(seed=1, size="small", with_player=False, flags="matter_effects,modifiers")
    assert not getattr(sess_off.sim, "diurnal_cycle", False)

    # Diurnal enabled
    sess = WorldSession.create(seed=1, size="small", with_player=False, flags="matter_effects,modifiers,diurnal")
    assert getattr(sess.sim, "diurnal_cycle", False)
    tpd = int(sess.sim.cfg.ticks_per_day)

    # Step to midnight (tick % tpd == 0)
    sess.step(tpd)
    st_night = sess.status_summary()
    assert st_night["hour"] == 0
    assert len(st_night["sun_dir"]) == 3
    assert math.isclose(sum(v * v for v in st_night["sun_dir"]), 1.0, rel_tol=1e-6)
    # At midnight, sun_dir[1] (zenith) <= 0 and equatorial/mid-lat insolation == 0 -> fixation_rate == 0
    geo = sess._geo_layer()
    assert geo is not None
    # Check solar budget at night: open_solar_budget yields 0 on night cells
    sess.sim.eco.open_solar_budget()
    night_cells = np.asarray(geo.terrain["insol"]).ravel() == 0.0
    assert np.any(night_cells)
    rate = producers.fixation_rate(sess.sim.eco)
    assert np.all(rate[night_cells] == 0.0)
    sess.sim.eco.finalize_solar_budget()

    # Step to noon (tpd // 2)
    sess.step(tpd // 2)
    st_noon = sess.status_summary()
    assert st_noon["hour"] == tpd // 2
    assert st_noon["sun_dir"][1] > 0.0
    assert float(np.max(geo.terrain["insol"])) > 1.0
    assert abs(st_noon["ledger"]["energy_balance_err"]) < 1e-2


def test_continuous_roughness_and_planet_params():
    params = planet_gen.draw_params(1)
    assert "day_length_h" in params and "year_length_days" in params
    assert "day_length_h" in planet_gen.PARAM_DOCS
    assert "year_length_days" in planet_gen.PARAM_DOCS

    t_cont = terrain.generate_planet(32, 32, n_elements=9, rng=1)
    t_leg = terrain.generate_planet(32, 32, n_elements=9, rng=1, legacy_biome_roughness=True)
    assert t_cont["roughness"].dtype == np.float32
    assert float(t_cont["roughness"].min()) >= 1.0
    assert len(np.unique(t_cont["roughness"])) > 50
    assert not np.allclose(t_cont["roughness"], t_leg["roughness"])


def test_godot_server_no_player_end_to_end(tmp_path: Path):
    ckpt = tmp_path / "observer_ckpt.npz"
    requests = [
        {"id": 1, "cmd": "ping"},
        {"id": 2, "cmd": "status"},
        {"id": 3, "cmd": "overworld"},
        {"id": 4, "cmd": "step", "ticks": 200},
        {"id": 5, "cmd": "agents_all"},
        {"id": 6, "cmd": "events_since", "tick": 0},
        {"id": 7, "cmd": "mechanisms_patch", "x0_m": 15000.0, "z0_m": 15000.0, "size_m": 250.0},
        {"id": 8, "cmd": "agent", "agent_idx": 0},
        {"id": 9, "cmd": "save", "path": str(ckpt)},
        {"id": 10, "cmd": "load", "path": str(ckpt)},
        {"id": 11, "cmd": "quit"},
    ]
    stdin_payload = "\n".join(json.dumps(r) for r in requests) + "\n"
    root = Path(__file__).resolve().parent.parent
    proc = subprocess.run(
        [sys.executable, "-B", str(root / "scripts" / "godot_server.py"), "--seed", "1", "--size", "small", "--no-player", "--mode", "stdio"],
        input=stdin_payload,
        text=True,
        capture_output=True,
        cwd=str(root),
        timeout=120,
    )
    assert proc.returncode == 0, f"stderr: {proc.stderr}"
    lines = [json.loads(line) for line in proc.stdout.strip().splitlines() if line.strip()]
    assert len(lines) == len(requests)
    for resp in lines:
        assert resp["ok"] is True, f"RPC failed: {resp}"

    by_id = {r["id"]: r for r in lines}
    st = by_id[4]["data"]
    assert st["tick"] == 200
    assert abs(st["ledger"]["mass_drift"]) < 1e-12
    assert st["ledger"]["max_elem_rel_err"] < 1e-9
    # Relative to the energy turnover: the residual is float64 rounding of ~1e11 J books.
    assert abs(st["ledger"]["energy_balance_err"]) <= 1e-12 * max(1.0, st["ledger"]["energy_turnover"])

    ov = by_id[3]["data"]
    assert "hour" in ov and "day" in ov and "season_phase" in ov and "sun_dir" in ov
    assert len(by_id[5]["data"]["agents"]) > 0
    assert len(by_id[6]["data"]["events"]) > 0
    assert ckpt.exists()
