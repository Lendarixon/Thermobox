import copy
import numpy as np
import pytest

from thermobox.contracts import *
from thermobox.chem import Chem
from thermobox import inventory as inv, knowledge as know, violence as v


def population(n=2):
    a = alloc_agents(n)
    a["alive"][:] = True
    a["id"][:] = np.arange(n) + 100
    a["health"][:] = 1
    a["energy"][:] = 100
    a["genome"][:] = 128
    return a


def inventory_mass(a, chem):
    return sum(chem.mass(int(cid)) * float(qty)
               for cid, qty in zip(a["inv_cid"].flat, a["inv_qty"].flat) if cid >= 0)


def test_power_defense_strength_gear_and_home():
    chem, a = Chem(10, 8), population()
    bare = v.combat_power(a, 0, chem)
    a["genome"][0, G_STRENGTH] = 255
    assert v.combat_power(a, 0, chem) > bare
    inv.add(a, 0, 0, 1)
    p = chem.properties(0)
    assert v.combat_power(a, 0, chem) == pytest.approx(2 * (1 + p[P_POWER] + .25 * p[P_HARDNESS]))
    guard = v.defense(a, 0, chem)
    inv.add(a, 0, 0, 2)
    assert v.defense(a, 0, chem) == guard  # More copies are not extra armor.
    a["last_action"][0] = A_STORE
    assert v.defense(a, 0, chem) == pytest.approx(guard + 1.3 * .25)


def test_defender_advantage_statistical_and_cost_always_charged():
    chem, a, rng = Chem(3, 8), population(), np.random.default_rng(41)
    cfg = WorldConfig()
    wins = 0
    outcomes = set()
    # Fresh health/energy/life each contest makes trials independent.
    for tick in range(2500):
        a["alive"][:] = True
        a["health"][:] = 1
        a["energy"][:] = 100
        result = v.seize(a, 0, 1, tick, rng, chem, know, cfg)
        wins += result["outcome"] == "success"
        outcomes.add(result["outcome"])
        assert result["energy_cost"] > 0
        assert float(a["energy"][0]) + result["energy_cost"] == pytest.approx(100)
    assert outcomes == {"success", "repelled"}
    assert 0.34 < wins / 2500 < 0.49


def test_believed_loot_does_not_read_hidden_victim_cargo():
    chem, a = Chem(4, 8), population()
    value = v.perceived_loot_value(a, 0, 1, chem)
    inv.add(a, 1, 0, 100)
    assert v.perceived_loot_value(a, 0, 1, chem) == value
    know.mem_write(a, 0, K_PRICE, int(a["id"][1]), (12, 0, 0), 1, 0)
    assert v.perceived_loot_value(a, 0, 1, chem) == pytest.approx(12)
    before = copy.deepcopy(a)
    v.expected_gain(a, 0, 1, chem)
    for key in a:
        np.testing.assert_array_equal(a[key], before[key])


def test_combat_records_danger_and_reduces_trust():
    chem, a = Chem(7, 8), population()
    v.seize(a, 0, 1, 12, np.random.default_rng(1), chem, know, WorldConfig())
    found, value, confidence = know.mem_read(a, 1, K_DANGER, 100, 12)
    assert found and value[0] == 1 and confidence == 1
    assert a["attacked_by"][1] == 100
    found, value, _ = know.mem_read(a, 0, K_TRUST, 101, 12)
    assert found and value[0] < .5


def test_combat_mass_including_both_death_drops():
    chem = Chem(8, 8)
    saw_loot = False
    for seed in range(100):
        a = population()
        inv.add(a, 0, 0, 2, age=3)
        inv.add(a, 1, 1, 6, age=7)
        inv.add(a, 1, 2, 3, age=4)
        a["health"][:] = .0001  # Both die from bounded combat damage.
        before = inventory_mass(a, chem)
        result = v.seize(a, 0, 1, 0, np.random.default_rng(seed), chem, know, WorldConfig())
        after = inventory_mass(a, chem) + sum(chem.mass(c) * q for c, q in result["drop"].items())
        assert after == pytest.approx(before, rel=1e-6)
        assert result["att_dead"] and result["vic_dead"]
        assert not np.any(a["alive"])
        assert np.all(a["inv_cid"] == -1)
        saw_loot |= bool(result["loot"])
    assert saw_loot


@pytest.mark.parametrize("full_slots", [False, True])
def test_loot_respects_quantity_and_slot_capacity(full_slots):
    chem = Chem(15, 8)
    saw_success = False
    for seed in range(40):
        a = population()
        a["genome"][0, G_CARRY] = 0  # Capacity exactly four.
        if full_slots:
            for cid in range(8):
                inv.add(a, 0, cid, .1)
            # A new compound cannot fit despite spare carry capacity.
            item = chem.intern((0, 1), ((0, 1, 1),))
        else:
            inv.add(a, 0, 0, 3.9)
            item = 1
        inv.add(a, 1, item, 100)
        before = inventory_mass(a, chem)
        result = v.seize(a, 0, 1, 0, np.random.default_rng(seed), chem, know, WorldConfig())
        saw_success |= result["outcome"] == "success"
        assert float(a["inv_qty"][0].sum()) <= 4.000001
        if full_slots:
            assert result["loot"] == {}
        assert inventory_mass(a, chem) + sum(chem.mass(c) * q for c, q in result["drop"].items()) == pytest.approx(before)
    assert saw_success


def test_exhausted_and_invalid_attacks():
    chem, a = Chem(11, 8), population()
    a["energy"][0] = .1
    result = v.seize(a, 0, 1, 0, np.random.default_rng(0), chem, know, WorldConfig())
    assert result["outcome"] == "exhausted"
    assert result["energy_cost"] == pytest.approx(.1)
    assert a["energy"][0] == 0
    before = copy.deepcopy(a)
    result = v.seize(a, 0, 0, 0, np.random.default_rng(0), chem, know, WorldConfig())
    assert result["outcome"] == "invalid"
    for key in a:
        np.testing.assert_array_equal(a[key], before[key])


def test_spoil_mass_age_masks_and_complete_decay():
    chem, a = Chem(9, 8), population(3)
    for i in range(3):
        inv.add(a, i, i, i + 1, age=2)
    before = inventory_mass(a, chem)
    waste = v.spoil(a, np.array([True, False, True]), 5, chem)
    assert a["inv_qty"][1, 0] == 2
    assert a["inv_age"][0, 0] == 7
    assert inventory_mass(a, chem) + sum(chem.mass(c) * q for c, q in waste.items()) == pytest.approx(before, abs=1e-12)
    before = inventory_mass(a, chem)
    waste = v.spoil(a, [0, 0, 1, 2], 1e8, chem)
    assert sum(chem.mass(c) * q for c, q in waste.items()) == pytest.approx(before)
    assert np.all(a["inv_cid"] == -1)
    assert np.all(a["inv_qty"] == 0)


def test_spoil_stability_law_and_invalid_dt():
    chem, a = Chem(19, 8), population()
    inv.add(a, 0, 0, 10)
    inv.add(a, 1, 1, 10)
    v.spoil(a, [0, 1], 10, chem)
    for i in range(2):
        expected = 10 * np.exp(-.1 / (.1 + chem.properties(i)[P_STABILITY]))
        assert a["inv_qty"][i, 0] == pytest.approx(expected)
    before = copy.deepcopy(a)
    assert v.spoil(a, 0, 0, chem) == {}
    for dt in (-1, np.nan, np.inf):
        with pytest.raises(ValueError):
            v.spoil(a, 0, dt, chem)
    for key in a:
        np.testing.assert_array_equal(a[key], before[key])


def test_seeded_combat_determinism():
    chem, a = Chem(21, 8), population()
    inv.add(a, 1, 0, 3)
    b = copy.deepcopy(a)
    first = v.seize(a, 0, 1, 1, np.random.default_rng(22), chem, know, WorldConfig())
    np.random.seed(999)  # Global RNG state must not affect the result.
    second = v.seize(b, 0, 1, 1, np.random.default_rng(22), chem, know, WorldConfig())
    assert first == second
    for key in a:
        np.testing.assert_array_equal(a[key], b[key])
