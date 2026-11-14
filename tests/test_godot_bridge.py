"""Tests for deterministic Godot 4 bridge, derived SI / TRPG stats, and IPC protocol."""
from __future__ import annotations

import io
import json
import re

import numpy as np
import pytest

from thermobox.contracts import A_MOVE, A_REST
from thermobox.godot_bridge import (
    WorldSession,
    derive_agent_stats,
    mix_seed,
    normalize_action,
    reconstruct_chunk,
)


def test_splitmix_and_chunk_visit_order_invariance():
    snap_a = {
        "elevation": 0.62,
        "water": False,
        "river": 0.4,
        "roughness": 0.35,
        "temperature_K": 291.5,
        "liquid": 0.8,
        "zone_label": 4,
        "food_cid": 29,
        "bio": [12.5, 4.0],
        "waste": [[2, 1.25], [8, 0.5]],
        "agents": [{"id": 7, "is_player": True, "energy": 50.0}],
    }
    snap_b = {
        "elevation": 0.2,
        "water": True,
        "river": 0.0,
        "roughness": 0.05,
        "temperature_K": 280.0,
        "liquid": 1.0,
        "zone_label": 0,
        "food_cid": 29,
        "bio": [0.0, 0.0],
        "waste": [],
        "agents": [],
    }
    assert mix_seed("k", 1, 5, 7) != mix_seed("k", 1, 7, 5)
    c_first = reconstruct_chunk(42, "abc123", 5, 7, snap_a)
    _other = reconstruct_chunk(42, "abc123", 1, 2, snap_b)
    c_again = reconstruct_chunk(42, "abc123", 5, 7, snap_a)
    assert json.dumps(c_first, sort_keys=True) == json.dumps(c_again, sort_keys=True)
    assert c_first["zone_name"] == "temperate_forest"
    assert len(c_first["tiles"]) == 16 and len(c_first["tiles"][0]) == 16
    assert any(p["kind"] == "flora" for p in c_first["props"])
    assert any(p["kind"] == "waste_drop" for p in c_first["props"])
    assert len(c_first["actors"]) == 1
    assert _other["zone_name"] == "ocean"
    assert not any(p["kind"] == "flora" for p in _other["props"])


def test_chunk_delta_journal_conservation():
    snap = {
        "elevation": 0.55,
        "water": False,
        "river": 0.0,
        "roughness": 0.2,
        "zone_label": 5,
        "food_cid": 29,
        "bio": [10.0, 5.0],
        "waste": [[4, 2.5]],
        "agents": [],
    }
    base = reconstruct_chunk(9, "chem0", 3, 4, snap)
    flora_prop = next(p for p in base["props"] if p["kind"] == "flora")
    drop_prop = next(p for p in base["props"] if p["kind"] == "waste_drop")
    deltas = [
        {"op": "harvest_flora", "prop_id": flora_prop["prop_id"], "qty": 0.5},
        {"op": "take_drop", "prop_id": drop_prop["prop_id"], "qty": 1.0},
        {"op": "drop_item", "cid": 7, "qty": 3.25, "lx": 2, "ly": 3},
        {"op": "drop_item", "cid": 4, "qty": 0.75, "lx": 4, "ly": 5},
    ]
    patched = reconstruct_chunk(9, "chem0", 3, 4, snap, deltas=deltas)
    cons = patched["conservation"]
    assert cons["bio_initial"] == pytest.approx(15.0)
    assert cons["bio_taken"] == pytest.approx(0.5)
    assert cons["bio_error"] == pytest.approx(0.0, abs=1e-12)
    for cid_s, err in cons["cid_balance_error"].items():
        assert err == pytest.approx(0.0, abs=1e-12), cid_s


def test_normalize_action_names_and_vectors():
    assert normalize_action({"act": "move", "dx": 1, "dy": 0}) == {"act": A_MOVE, "dir": (1, 0)}
    assert normalize_action({"act": "REST"}) == {"act": A_REST}
    assert normalize_action({"act": A_MOVE, "dir": [0, -1]}) == {"act": A_MOVE, "dir": (0, -1)}
    assert normalize_action({"act": "harvest", "target": ["elem", 1], "qty": 4.0}) == {
        "act": 2,
        "target": ("elem", 1),
        "qty": 4.0,
    }
    with pytest.raises(ValueError):
        normalize_action({"act": "fly_to_orbit"})
    with pytest.raises(ValueError):
        normalize_action({"act": "consume", "qty": -1.0})


def test_world_session_derived_si_trpg_and_readonly():
    session = WorldSession.create(seed=1, size="small", agents=12)
    sim = session.sim
    before_a = {k: sim.a[k].copy() for k in sim.a}

    over = session.overworld_snapshot()
    player = session.player_state()
    stats = player["derived"]

    for key in before_a:
        np.testing.assert_array_equal(sim.a[key], before_a[key])

    # Strict JSON round-trip check
    json.loads(json.dumps(over))
    json.loads(json.dumps(player))

    assert over["width"] == sim.cfg.width
    assert over["height"] == sim.cfg.height
    assert stats["is_player"] is True
    assert stats["si"]["physical_units"] is True
    assert stats["si"]["energy_kJ"] > 0
    assert stats["si"]["energy_cap_kJ"] > stats["si"]["energy_kJ"]
    assert stats["si"]["elemental_mass_kg"] == pytest.approx(68.72, rel=1e-2)
    assert over["food_formula"] == "C2H6O"
    assert player["food_formula"] == "C2H6O"
    assert "cargo_formulas" in stats
    assert "goals" not in player
    assert isinstance(player["autopilot"], bool)
    assert isinstance(player["nearby_targets"], list)
    assert isinstance(player["element_symbols"], list) and len(player["element_symbols"]) == sim.cfg.n_elements
    assert player["world_shape"] == [sim.cfg.width, sim.cfg.height]
    ack = session.submit_action({"act": "rest"}, until_turn=True)
    assert ack["step"] is not None
    assert session.sim._player_action is None
    for axis in ("STR", "END", "DEX", "INT", "WIS", "CHA", "VIT", "STA"):
        entry = stats["trpg"][axis]
        assert 0 <= entry["score"] <= 128
        assert re.match(r"^\d+/128 # ", entry["text"]), entry["text"]


def test_world_session_save_load_deltas_and_rpc_server(tmp_path):
    from scripts.godot_server import handle_stream

    session = WorldSession.create(seed=2, size="small", agents=8)
    session.step(4)
    p = session.player_state()
    cx, cy = p["derived"]["pos"]
    chunk0 = session.chunk_snapshot(cx, cy)
    session.record_chunk_delta(cx, cy, {"op": "drop_item", "cid": 2, "qty": 1.5, "lx": 1, "ly": 1})

    ckpt = tmp_path / "world.npz"
    session.save(ckpt)
    restored = WorldSession.load(ckpt)

    # Chunk with saved delta matches identically
    chunk_r = restored.chunk_snapshot(cx, cy)
    assert json.dumps(chunk_r, sort_keys=True) != json.dumps(chunk0, sort_keys=True)
    assert any(prop["kind"] == "player_drop" and prop["cid"] == 2 for prop in chunk_r["props"])

    # Identical simulation stepping after checkpoint
    s1 = session.step(3)
    s2 = restored.step(3)
    assert s1["tick"] == s2["tick"]
    for key in session.sim.a:
        np.testing.assert_array_equal(session.sim.a[key], restored.sim.a[key])

    # JSON-lines IPC protocol smoke test
    requests = "\n".join([
        json.dumps({"id": 1, "cmd": "ping"}),
        json.dumps({"id": 2, "cmd": "status"}),
        json.dumps({"id": 3, "cmd": "action", "action": {"act": "move", "dx": 1, "dy": 0}, "auto_step": True}),
        json.dumps({"id": 4, "cmd": "chunk", "cx": cx, "cy": cy}),
        json.dumps({"id": 5, "cmd": "save", "path": str(tmp_path / "rpc_ckpt.npz")}),
        json.dumps({"id": 6, "cmd": "step", "ticks": 2}),
        json.dumps({"id": 7, "cmd": "load", "path": str(tmp_path / "rpc_ckpt.npz")}),
        json.dumps({"id": 8, "cmd": "autopilot", "enabled": False}),
        json.dumps({"id": 9, "cmd": "quit"}),
    ]) + "\n"
    out = io.StringIO()
    rc = handle_stream(restored, io.StringIO(requests), out)
    assert rc == 0
    lines = [json.loads(line) for line in out.getvalue().strip().splitlines()]
    assert [line["id"] for line in lines] == [1, 2, 3, 4, 5, 6, 7, 8, 9]
    assert all(line["ok"] is True for line in lines)
    assert lines[2]["data"]["step"]["tick"] == restored.sim.tick
    assert lines[6]["data"]["tick"] == lines[2]["data"]["step"]["tick"]
    assert lines[7]["autopilot"] is False


def test_compounds_rpc_schema_determinism_colors_and_roles():
    from thermobox.contracts import PROP_NAMES

    session = WorldSession.create(seed=1, size="small", agents=12, flags="matter_effects,modifiers")
    res1 = session.rpc({"cmd": "compounds"})
    res2 = session.rpc({"cmd": "compounds"})
    assert res1["ok"] is True
    assert res1 == res2

    data = res1["data"]
    assert data["element_symbols"] == list(session.sim.chem.element_symbols[:session.sim.cfg.n_elements])
    compounds = data["compounds"]
    assert len(compounds) >= 10
    colors = set()
    h2o_checked = False
    roles_seen = set()
    baselines = {"move": 1.38, "store": 1.18, "defend": 1.92, "react": 2.30, "harvest": 1.24}
    for comp in compounds:
        assert isinstance(comp["cid"], int)
        assert isinstance(comp["formula"], str) and comp["formula"]
        assert isinstance(comp["atoms"], dict) and len(comp["atoms"]) >= 1
        assert set(comp["props"].keys()) == set(PROP_NAMES)
        assert all(isinstance(v, float) for v in comp["props"].values())
        col = comp["color"]
        assert len(col) == 3 and all(isinstance(c, float) and 0.0 <= c <= 1.0 for c in col)
        colors.add(tuple(col))
        if comp["formula"] == "H2O":
            assert 150.0 < comp["melt_K"] < comp["boil_K"] < 500.0
            h2o_checked = True
        else:
            assert 0.0 < comp["melt_K"] < comp["boil_K"]
        roles = comp["roles"]
        assert set(roles.keys()) == {"move", "store", "defend", "react", "harvest"}
        assert all(0.2 <= float(v) <= 5.0 for v in roles.values())
        expected_dom = max(
            roles.items(),
            key=lambda kv: ((kv[1] - baselines[kv[0]]) / baselines[kv[0]], kv[0]),
        )[0]
        assert comp["dominant_role"] == expected_dom
        roles_seen.add(comp["dominant_role"])
    assert h2o_checked
    assert len(colors) > 3
    assert len(roles_seen) >= 2


def test_chunk_snapshot_chemistry_matter_deposits_and_mults():
    session_plain = WorldSession.create(seed=1, size="small", agents=12)
    pv0 = session_plain.player_state()["view"]
    chunk_plain = session_plain.chunk_snapshot(pv0["x"], pv0["y"])
    assert chunk_plain["matter_deposits"] == []
    assert chunk_plain["matter_mults"] == {"move": 1.0, "store": 1.0, "defend": 1.0, "react": 1.0}
    assert chunk_plain["food_cid"] == int(session_plain.sim.food_cid)
    assert isinstance(chunk_plain["cell_temp_K"], float) and chunk_plain["cell_temp_K"] > 0.0
    assert set(chunk_plain["element_stock"].keys()) == set(session_plain.sim.chem.element_symbols[:session_plain.sim.cfg.n_elements])
    assert str(chunk_plain["food_cid"]) in chunk_plain["compounds"]

    session = WorldSession.create(seed=1, size="small", agents=12, flags="matter_effects,modifiers")
    assert session.sim.matter is not None
    pv = session.player_state()["view"]
    cx, cy = int(pv["x"]), int(pv["y"])
    chunk0 = session.chunk_snapshot(cx, cy)
    assert chunk0["schema"] == "thermobox.chunk.v1"
    assert chunk0["matter_deposits"] == []
    assert chunk0["matter_mults"] == {"move": 1.0, "store": 1.0, "defend": 1.0, "react": 1.0}

    # Deposit food compound creatively and check MatterLayer + matter_mults update
    dep = session.rpc({"cmd": "matter_deposit", "cx": cx, "cy": cy, "cid": session.sim.food_cid, "qty": 2.0, "creative": True})
    assert dep["ok"] is True
    assert dep["data"]["deposited_qty"] == pytest.approx(2.0)
    ch1 = dep["data"]["chunk"]
    assert len(ch1["matter_deposits"]) == 1
    assert ch1["matter_deposits"][0]["cid"] == int(session.sim.food_cid)
    assert ch1["matter_deposits"][0]["qty"] == pytest.approx(2.0)
    assert ch1["matter_mults"] != {"move": 1.0, "store": 1.0, "defend": 1.0, "react": 1.0}
    assert ch1["conservation"]["bio_error"] == 0.0
    assert all(v == 0.0 for v in ch1["conservation"]["cid_balance_error"].values())


def test_matter_deposit_and_pickup_conservation():
    # Enabled MatterLayer: elemental eco.stock harvest -> deposit -> pickup
    session = WorldSession.create(seed=1, size="small", agents=12, flags="matter_effects,modifiers")
    sim = session.sim
    pv = session.player_state()["view"]
    cx, cy = int(pv["x"]), int(pv["y"])

    # Empty inventory deposit fails gracefully with 0.0 deposited
    fail_dep = session.rpc({"cmd": "matter_deposit", "cx": cx, "cy": cy, "cid": sim.food_cid, "qty": 1.0})
    assert fail_dep["ok"] is True
    assert fail_dep["data"]["deposited_qty"] == 0.0

    # Find an elemental compound (e.g. H2 cid=9) and harvest from eco.stock
    h2_cid = next(c["cid"] for c in session.compounds_catalog()["compounds"] if c["formula"] == "H2")
    pk = session.rpc({"cmd": "matter_pickup", "cx": cx, "cy": cy, "cid": h2_cid, "qty": 2.0})["data"]
    assert pk["picked_qty"] == pytest.approx(2.0)
    assert "eco_stock" in pk["source"]

    dep = session.rpc({"cmd": "matter_deposit", "cx": cx, "cy": cy, "cid": h2_cid, "qty": 2.0})["data"]
    assert dep["deposited_qty"] == pytest.approx(2.0)
    assert any(d["cid"] == h2_cid and abs(d["qty"] - 2.0) < 1e-6 for d in dep["chunk"]["matter_deposits"])

    pk2 = session.rpc({"cmd": "matter_pickup", "cx": cx, "cy": cy, "cid": h2_cid, "qty": 2.0})["data"]
    assert pk2["picked_qty"] == pytest.approx(2.0)
    assert "matter_layer" in pk2["source"]
    assert pk2["chunk"]["matter_deposits"] == []

    ledger = sim.ledger()
    assert abs(ledger["mass_drift"]) < 1e-10
    assert abs(ledger["energy_balance_err"]) < 1e-5
    assert max(abs(x) for x in ledger["element_relative_error"]) < 1e-12

    # Disabled MatterLayer fallback to delta_journal while keeping conservation exact
    plain = WorldSession.create(seed=1, size="small", agents=12, flags="")
    pp = plain.player_state()["view"]
    px, py = int(pp["x"]), int(pp["y"])
    pk_plain = plain.rpc({"cmd": "matter_pickup", "cx": px, "cy": py, "cid": h2_cid, "qty": 1.5})["data"]
    assert pk_plain["picked_qty"] == pytest.approx(1.5)
    dep_plain = plain.rpc({"cmd": "matter_deposit", "cx": px, "cy": py, "cid": h2_cid, "qty": 1.5})["data"]
    assert dep_plain["deposited_qty"] == pytest.approx(1.5)
    assert dep_plain["chunk"]["deltas_applied"] == 1
    assert dep_plain["chunk"]["conservation"]["cid_balance_error"][str(h2_cid)] == 0.0
    pk_back = plain.rpc({"cmd": "matter_pickup", "cx": px, "cy": py, "cid": h2_cid, "qty": 1.5})["data"]
    assert pk_back["picked_qty"] == pytest.approx(1.5)
    assert pk_back["chunk"]["conservation"]["cid_balance_error"][str(h2_cid)] == 0.0
    l_plain = plain.sim.ledger()
    assert abs(l_plain["mass_drift"]) < 1e-10
    assert max(abs(x) for x in l_plain["element_relative_error"]) < 1e-12


def test_voxel_react_threshold_discovery_and_conservation():
    session = WorldSession.create(seed=1, size="small", agents=12, flags="matter_effects,modifiers")
    sim = session.sim
    pv = session.player_state()["view"]
    cx, cy = int(pv["x"]), int(pv["y"])
    food_cid = int(sim.food_cid)
    f2_cid = next(c["cid"] for c in session.compounds_catalog()["compounds"] if c["formula"] == "F2")

    # Sub-threshold temperature does not fire and reports reason cleanly
    cold = session.rpc({
        "cmd": "voxel_react", "cx": cx, "cy": cy, "cid_a": food_cid, "cid_b": f2_cid,
        "temp_K": 250.0, "creative": True,
    })["data"]
    assert cold["fired"] is False
    assert "below_threshold" in cold["reason"]
    assert cold["threshold_K"] > 250.0
    assert cold["heat_K"] == 0.0
    assert cold["consumes"] == {} and cold["produces"] == {}
    assert cold["discovered_cids"] == []

    base_temp = session._cell_temp_K(cx, cy)
    # Super-threshold creative reaction discovers new products and heats cell
    hot = session.rpc({
        "cmd": "voxel_react", "cx": cx, "cy": cy, "cid_a": food_cid, "cid_b": f2_cid,
        "temp_K": 900.0, "creative": True,
    })["data"]
    assert hot["fired"] is True
    assert hot["consumes"] == {str(food_cid): 1, str(f2_cid): 1}
    assert len(hot["produces"]) >= 1
    assert len(hot["discovered_cids"]) >= 1
    assert "compounds" in hot
    assert "->" in hot["formula_eq"]
    assert abs(hot["cell_temp_K"] - (base_temp + hot["heat_K"])) < 1e-5
    cat = session.rpc({"cmd": "compounds"})["data"]
    assert len(cat["reactions"]) >= 1
    rxn0 = cat["reactions"][0]
    assert rxn0["consumes"] == hot["consumes"]
    assert rxn0["produces"] == hot["produces"]
    assert rxn0["threshold_K"] > 250.0

    # Non-creative voxel_react using harvested/stored reactants preserves exact closed ledger
    h_cid = next(c["cid"] for c in session.compounds_catalog()["compounds"] if c["formula"] == "H")
    pk_h = session.rpc({"cmd": "matter_pickup", "cx": cx, "cy": cy, "cid": h_cid, "qty": 4.0})["data"]
    assert pk_h["picked_qty"] == pytest.approx(4.0)
    dep_h = session.rpc({"cmd": "matter_deposit", "cx": cx, "cy": cy, "cid": h_cid, "qty": 2.0})["data"]
    assert dep_h["deposited_qty"] == pytest.approx(2.0)

    # First check cold threshold on (H, H) -> no reaction fired, reactants untouched
    cold_h = session.rpc({
        "cmd": "voxel_react", "cx": cx, "cy": cy, "cid_a": h_cid, "cid_b": h_cid,
        "temp_K": 200.0, "creative": False,
    })["data"]
    assert cold_h["fired"] is False
    # Hot non-creative reaction on (H, H) or (H) -> fires and preserves exact conservation
    hot_h = session.rpc({
        "cmd": "voxel_react", "cx": cx, "cy": cy, "cid_a": h_cid, "cid_b": h_cid,
        "temp_K": 900.0, "creative": False,
    })["data"]
    assert hot_h["fired"] is True
    ledger = sim.ledger()
    assert abs(ledger["mass_drift"]) < 1e-10
    assert abs(ledger["energy_balance_err"]) < 1e-5
    assert max(abs(x) for x in ledger["element_relative_error"]) < 1e-12


def test_godot_server_default_flags_and_save_load(tmp_path):
    from scripts.godot_server import build_parser, handle_stream

    default_args = build_parser().parse_args([])
    assert default_args.flags == "matter_effects,modifiers"
    override_args = build_parser().parse_args(["--flags", ""])
    assert override_args.flags == ""

    session = WorldSession.create(seed=1, size="small", agents=12, flags=default_args.flags)
    assert [type(layer).__name__ for layer in session.sim.layers] == [
        "GeographyLayer", "ModifiersLayer", "MatterLayer"
    ]
    pv = session.player_state()["view"]
    cx, cy = int(pv["x"]), int(pv["y"])
    ckpt = tmp_path / "server_matter.npz"

    requests = "\n".join([
        json.dumps({"id": 1, "cmd": "compounds"}),
        json.dumps({"id": 2, "cmd": "chunk", "cx": cx, "cy": cy}),
        json.dumps({"id": 3, "cmd": "matter_deposit", "cx": cx, "cy": cy, "cid": session.sim.food_cid, "qty": 1.0, "creative": True}),
        json.dumps({"id": 4, "cmd": "save", "path": str(ckpt)}),
        json.dumps({"id": 5, "cmd": "step", "ticks": 3}),
        json.dumps({"id": 6, "cmd": "load", "path": str(ckpt)}),
        json.dumps({"id": 7, "cmd": "quit"}),
    ]) + "\n"
    out = io.StringIO()
    rc = handle_stream(session, io.StringIO(requests), out)
    assert rc == 0
    lines = [json.loads(line) for line in out.getvalue().strip().splitlines()]
    assert all(line["ok"] is True for line in lines)
    assert lines[2]["data"]["deposited_qty"] == pytest.approx(1.0)
    assert len(lines[2]["data"]["chunk"]["matter_deposits"]) == 1

    reloaded = WorldSession.load(ckpt)
    assert [type(layer).__name__ for layer in reloaded.sim.layers] == [
        "GeographyLayer", "ModifiersLayer", "MatterLayer"
    ]
    reloaded.step(4)
    ledger = reloaded.sim.ledger()
    assert abs(ledger["mass_drift"]) < 1e-10
    assert max(abs(x) for x in ledger["element_relative_error"]) < 1e-11


def test_blocks_flag_deposits_rpc_and_block_stats():
    from scripts.godot_server import build_parser
    from thermobox.world_geo import parcel_moles

    default_args = build_parser().parse_args([])
    assert "blocks" not in default_args.flags.split(",")
    blocks_args = build_parser().parse_args(["--flags", "matter_effects,modifiers,blocks"])
    assert "blocks" in blocks_args.flags.split(",")

    session = WorldSession.create(
        seed=1,
        size="small",
        with_player=False,
        flags="matter_effects,modifiers,diurnal,climate,blocks",
    )
    assert session.sim.cfg.blocks is True
    assert getattr(session.sim, "matter_state", None) is not None
    assert getattr(session.sim, "block_vm", None) is not None

    session.step(40)

    dep_resp = session.rpc({"cmd": "deposits"})
    assert dep_resp["ok"] is True
    dep_data = dep_resp["data"]
    assert dep_data["schema"] == "thermobox.deposits.v1"
    deposits = dep_data["deposits"]
    assert len(deposits) > 0

    required_keys = {
        "cx", "cy", "cid", "formula", "qty_mol",
        "mass_kg", "T_K", "cohesion", "density_kg_m3", "color_rgb",
    }
    for rec in deposits:
        assert required_keys.issubset(rec.keys())
        assert rec["qty_mol"] > 0.0
        assert rec["mass_kg"] > 0.0
        assert rec["density_kg_m3"] > 0.0
        assert rec["T_K"] is not None and rec["T_K"] > 0.0
        assert len(rec["color_rgb"]) == 3

    pm = float(getattr(session.sim.eco, "parcel_moles", 0.0) or parcel_moles())
    expected_mass_kg = float(session.sim.matter_state.total_deposited_mass(session.sim.chem)) * (pm / 1000.0)
    total_mass_kg = sum(float(rec["mass_kg"]) for rec in deposits)
    assert total_mass_kg == pytest.approx(expected_mass_kg, rel=1e-9, abs=1e-9)

    for cmd in ("status", "overworld"):
        resp = session.rpc({"cmd": cmd})
        assert resp["ok"] is True
        bs = resp["data"]["block_stats"]
        assert bs is not None
        assert bs["enabled"] is True
        for k in ("deposited_mass", "deposited_cells", "hot_cells", "opcodes"):
            assert k in bs
        assert bs["deposited_mass_kg"] == pytest.approx(expected_mass_kg, rel=1e-9, abs=1e-9)
        assert bs["deposited_cells"] > 0
        assert sum(bs["opcodes"].values()) > 0

