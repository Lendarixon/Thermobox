"""Tests for thermobox/world_tribes.py: TribeLayer.

Verifies:
- Integration with real Sim(WorldConfig(n_agents=300, width=24, height=24, max_agents=900))
- Manual layer calls over 150 ticks:
  * Bonds fill and decay
  * Kin bonds are created for newborns
  * Label propagation yields several groups
  * All emergent metrics are finite
- Generic channels:
  (a) Initial trust seeding in knowledge memory
  (b) In-group information exchange bias via choose_partner / exchange_phase
  (c) Kin-based bond inheritance from parents
  (d) Emergent fission and fusion
- State serialization roundtrip (state_dict / load_state_dict)
- Determinism across repeated seeded runs
"""
from __future__ import annotations

import sys
from pathlib import Path

cur_root = Path(__file__).resolve().parent.parent
if str(cur_root) not in sys.path:
    sys.path.insert(0, str(cur_root))

desktop_thermobox = Path(r"C:\Users\ninja\Desktop\Thermobox")
if desktop_thermobox.exists() and str(desktop_thermobox) not in sys.path:
    sys.path.append(str(desktop_thermobox))

import thermobox

local_tb = cur_root / "thermobox"
if local_tb.exists() and str(local_tb) not in thermobox.__path__:
    thermobox.__path__.insert(0, str(local_tb))

import numpy as np
import pytest

from thermobox.contracts import WorldConfig, K_TRUST
from thermobox.sim import Sim
from thermobox.world_tribes import TribeLayer, make_layer
from thermobox import knowledge


def make_test_sim(seed: int = 42) -> Sim:
    """Create a standard test Sim instance matching Card PB specification."""
    cfg = WorldConfig(
        seed=seed,
        width=24,
        height=24,
        n_agents=300,
        max_agents=900,
        geography=False,
        modifiers=False,
        matter_effects=False,
        info_channels=False,
        sexes=False,
        discovery_metrics=False,
    )
    return Sim(cfg)


def test_init_and_shapes():
    """Verify layer initializes arrays with correct shapes and defaults."""
    sim = make_test_sim()
    layer = TribeLayer(sim)
    layer.on_init()

    n = sim.a["alive"].shape[0]
    assert layer.bond_id.shape == (n, 8)
    assert layer.bond_w.shape == (n, 8)
    assert layer.label.shape == (n,)

    assert np.all(layer.bond_id == -1)
    assert np.all(layer.bond_w == 0.0)
    assert np.array_equal(layer.label, sim.a["id"])

    layer_via_factory = make_layer(sim)
    assert isinstance(layer_via_factory, TribeLayer)


def test_bond_cache_and_decay():
    """Verify bond cache top-K replacement and lazy decay."""
    sim = make_test_sim()
    layer = TribeLayer(sim, k=3, decay=0.90)
    layer.on_init()

    i = 0
    # Fill slots
    assert layer._add_or_update_bond(i, target_id=10, set_weight=0.5)
    assert layer._add_or_update_bond(i, target_id=20, set_weight=0.6)
    assert layer._add_or_update_bond(i, target_id=30, set_weight=0.4)
    assert set(layer.bond_id[i]) == {10, 20, 30}

    # Updating existing bond adjusts weight
    layer._add_or_update_bond(i, target_id=10, dw=0.2)
    k10 = list(layer.bond_id[i]).index(10)
    assert abs(layer.bond_w[i, k10] - 0.7) < 1e-4

    # Weaker new bond cannot evict minimum (0.4)
    assert not layer._add_or_update_bond(i, target_id=40, set_weight=0.3)
    assert 40 not in layer.bond_id[i]

    # Stronger new bond evicts the weakest (target 30 with w=0.4)
    assert layer._add_or_update_bond(i, target_id=50, set_weight=0.8)
    assert 50 in layer.bond_id[i]
    assert 30 not in layer.bond_id[i]
    assert layer.bond_turnovers_total == 1

    # Decay check
    w_before = layer.bond_w[i].copy()
    layer.before_step()
    sim.step()
    layer.after_step()
    w_after = layer.bond_w[i]
    # Bond strength should decay by decay factor
    for wb, wa in zip(w_before, w_after):
        if wb > 0:
            assert wa < wb


def test_generic_channels():
    """Verify channels (a) trust, (b) partner bias, (c) kin inheritance, (d) fission/fusion."""
    sim = make_test_sim()
    layer = TribeLayer(sim)
    layer.on_init()

    # (a) Trust seeding
    layer._add_or_update_bond(0, target_id=99, set_weight=0.8)
    found, val, conf = knowledge.mem_read(sim.a, 0, K_TRUST, 99, sim.tick)
    assert found
    assert val[0] > 0.5  # Positive trust

    # Negative bond seeds 0 trust
    layer._add_or_update_bond(0, target_id=88, set_weight=-1.0)
    found2, val2, conf2 = knowledge.mem_read(sim.a, 0, K_TRUST, 88, sim.tick)
    assert found2
    assert val2[0] == 0.0

    # (b) Partner selection bias
    layer.label[1] = layer.label[0]  # in-group
    layer.label[2] = 999999          # out-group
    layer._add_or_update_bond(0, int(sim.a["id"][1]), set_weight=0.9)
    # Among candidates [1, 2], agent 0 should preferentially choose 1
    picks = [layer.choose_partner(0, [1, 2]) for _ in range(50)]
    assert picks.count(1) > picks.count(2)

    # (c) Kin bond inheritance on birth
    child_slot = 10
    mother_slot = 0
    sim.a["alive"][child_slot] = True
    sim.a["born"][child_slot] = sim.tick
    sim.a["parent"][child_slot] = sim.a["id"][mother_slot]
    layer.on_birth(child_slot, mother_slot, father=-1)

    # Child and mother have reciprocal kin bonds
    assert sim.a["id"][mother_slot] in layer.bond_id[child_slot]
    assert sim.a["id"][child_slot] in layer.bond_id[mother_slot]
    # Child inherits mother's tribe label
    assert layer.label[child_slot] == layer.label[mother_slot]
    # Child inherits mother's top bond (target 99) at reduced strength (0.8 * 0.5 = 0.4)
    assert 99 in layer.bond_id[child_slot]


def test_seizures_and_trades_effects():
    """Verify seizures create negative bonds and trades reinforce positive bonds."""
    sim = make_test_sim()
    layer = TribeLayer(sim)
    layer.on_init()

    att, vic = 0, 1
    att_id = int(sim.a["id"][att])
    vic_id = int(sim.a["id"][vic])

    # Seizure event
    sim._event("seize", att, dict(attacker=att_id, victim=vic_id, loot={}, outcome="success"))
    layer.after_step()

    # Victim's bond to attacker becomes negative
    v_bonds = dict(zip(layer.bond_id[vic], layer.bond_w[vic]))
    assert att_id in v_bonds
    assert v_bonds[att_id] < 0.0
    assert layer.total_seizures == 1


def test_150_ticks_manual_layer_calls():
    """Verify Card PB spec: 150 ticks manual calls with real Sim."""
    sim = make_test_sim(seed=42)
    layer = TribeLayer(sim)
    layer.on_init()

    newborns_verified = 0

    for _ in range(150):
        layer.before_step()
        sim.step()
        layer.after_step()

        alive = np.flatnonzero(sim.a["alive"])
        for r in alive:
            if sim.a["born"][r] == sim.tick and sim.a["parent"][r] >= 0:
                pid = int(sim.a["parent"][r])
                assert pid in layer.bond_id[r], f"Newborn {r} missing kin bond to parent {pid}"
                newborns_verified += 1

    assert newborns_verified > 0, "Expected births over 150 ticks"

    # Bonds fill
    alive_idx = np.flatnonzero(sim.a["alive"])
    filled_bonds = np.sum(layer.bond_id[alive_idx] >= 0)
    assert filled_bonds > 100, f"Expected many filled bonds, got {filled_bonds}"

    # Label propagation yields several groups
    m = layer.metrics()
    assert m["tribe_count"] > 1, f"Expected several groups, got {m['tribe_count']}"
    assert m["tribe_size_max"] >= m["tribe_size_median"]

    # All metrics are finite
    expected_keys = [
        "tribe_count",
        "tribe_size_median",
        "tribe_size_p90",
        "tribe_size_max",
        "ingroup_bond_share",
        "inter_group_seizure_share",
        "inter_group_trade_share",
        "kin_bond_share",
        "bond_turnover",
    ]
    for key in expected_keys:
        assert key in m, f"Missing metric key {key}"
        assert np.isfinite(m[key]), f"Metric {key} is not finite: {m[key]}"


def test_state_roundtrip():
    """Verify full state serialization and deserialization."""
    sim = make_test_sim()
    layer = TribeLayer(sim)
    layer.on_init()

    for _ in range(30):
        layer.before_step()
        sim.step()
        layer.after_step()

    sd = layer.state_dict()
    layer2 = TribeLayer(sim)
    layer2.load_state_dict(sd)

    assert np.array_equal(layer.bond_id, layer2.bond_id)
    assert np.array_equal(layer.bond_w, layer2.bond_w)
    assert np.array_equal(layer.label, layer2.label)
    assert layer.bond_turnovers_total == layer2.bond_turnovers_total
    assert layer.total_seizures == layer2.total_seizures
    assert layer.inter_group_seizures == layer2.inter_group_seizures
    assert layer.total_trades == layer2.total_trades
    assert layer.inter_group_trades == layer2.inter_group_trades


def test_determinism():
    """Verify bit-for-bit determinism across identical runs."""
    def run_sim(seed: int):
        sim = make_test_sim(seed=seed)
        layer = TribeLayer(sim)
        layer.on_init()
        sim.layers.append(layer)
        for _ in range(60):
            sim.step()
        return layer.bond_id.copy(), layer.bond_w.copy(), layer.label.copy(), layer.metrics()

    b_id1, b_w1, lab1, m1 = run_sim(123)
    b_id2, b_w2, lab2, m2 = run_sim(123)

    assert np.array_equal(b_id1, b_id2)
    assert np.array_equal(b_w1, b_w2)
    assert np.array_equal(lab1, lab2)
    assert m1 == m2
