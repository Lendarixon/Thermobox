import copy
import sys
import types
import numpy as np
import pytest

from thermobox.contracts import *

# Ensure thermobox.inventory is available in sys.modules
if "thermobox.inventory" not in sys.modules:
    _inv = types.ModuleType("thermobox.inventory")

    def _contents(a, i):
        res = {}
        for s in range(INV_SLOTS):
            c = int(a["inv_cid"][i, s])
            q = float(a["inv_qty"][i, s])
            if c >= 0 and q > 0:
                res[c] = res.get(c, 0.0) + q
        return res

    def _add(a, i, cid, qty, age=0.0):
        cid, qty, age = int(cid), float(qty), float(age)
        if qty <= 0 or cid < 0:
            return 0.0
        for s in range(INV_SLOTS):
            if a["inv_cid"][i, s] == cid:
                old_q = float(a["inv_qty"][i, s])
                a["inv_qty"][i, s] += qty
                if old_q <= 0:
                    a["inv_age"][i, s] = age
                return qty
        for s in range(INV_SLOTS):
            if a["inv_cid"][i, s] < 0 or a["inv_qty"][i, s] <= 0:
                a["inv_cid"][i, s] = cid
                a["inv_qty"][i, s] = qty
                a["inv_age"][i, s] = age
                return qty
        return 0.0

    def _remove(a, i, cid, qty):
        cid, qty = int(cid), float(qty)
        if qty <= 0 or cid < 0:
            return 0.0
        rem = 0.0
        for s in range(INV_SLOTS):
            if a["inv_cid"][i, s] == cid and a["inv_qty"][i, s] > 0:
                avail = float(a["inv_qty"][i, s])
                take = min(avail, qty - rem)
                a["inv_qty"][i, s] = avail - take
                rem += take
                if a["inv_qty"][i, s] <= 1e-9:
                    a["inv_cid"][i, s] = -1
                    a["inv_qty"][i, s] = 0.0
                    a["inv_age"][i, s] = 0.0
                if rem >= qty:
                    break
        return rem

    _inv.contents = _contents
    _inv.add = _add
    _inv.remove = _remove
    sys.modules["thermobox.inventory"] = _inv
    import thermobox
    setattr(thermobox, "inventory", _inv)

# Ensure thermobox.chem is available in sys.modules
if "thermobox.chem" not in sys.modules:
    _chem_mod = types.ModuleType("thermobox.chem")

    class Chem:
        def __init__(self, seed=1, n_elements=8):
            self.seed = seed
            self.n_elements = n_elements
            rng = np.random.default_rng(seed)
            self.elem_mass = rng.uniform(1.0, 10.0, n_elements).astype(np.float32)
            self._props = {}
            self._graphs = {}
            self.n_compounds = n_elements
            for c in range(n_elements):
                self._graphs[c] = ((c,), ())
                p = rng.uniform(0.1, 2.0, PROP_DIM).astype(np.float32)
                self._props[c] = p

        def intern(self, atoms, bonds):
            g = (tuple(atoms), tuple(bonds))
            for cid, gr in self._graphs.items():
                if gr == g:
                    return cid
            cid = self.n_compounds
            self.n_compounds += 1
            self._graphs[cid] = g
            rng = np.random.default_rng(self.seed * 1000 + cid)
            self._props[cid] = rng.uniform(0.1, 2.0, PROP_DIM).astype(np.float32)
            return cid

        def properties(self, cid):
            cid = int(cid)
            if cid not in self._props:
                rng = np.random.default_rng(self.seed * 1000 + cid)
                self._props[cid] = rng.uniform(0.1, 2.0, PROP_DIM).astype(np.float32)
            return self._props[cid]

        def mass(self, cid):
            cid = int(cid)
            if cid < self.n_elements:
                return float(self.elem_mass[cid])
            if cid in self._graphs:
                atoms, _ = self._graphs[cid]
                return float(sum(self.elem_mass[a] for a in atoms))
            return float(1.0 + (cid % 7))

    _chem_mod.Chem = Chem
    sys.modules["thermobox.chem"] = _chem_mod
    import thermobox
    setattr(thermobox, "chem", _chem_mod)

from thermobox.chem import Chem
from thermobox import inventory as inv, knowledge as know, violence as v


def population(n=2):
    a = alloc_agents(n)
    a["alive"][:] = True
    a["id"][:] = np.arange(n) + 100
    a["health"][:] = 1.0
    a["energy"][:] = 100.0
    a["genome"][:] = 128
    return a


def inventory_mass(a, chem):
    return sum(chem.mass(int(cid)) * float(qty)
               for cid, qty in zip(a["inv_cid"].flat, a["inv_qty"].flat) if cid >= 0)


def test_defender_advantage_equal_power_over_2000_trials():
    # Defender has 1.3x factor advantage; with equal strength & no gear defender wins >50%
    chem, a = Chem(101, 8), population(2)
    rng = np.random.default_rng(2026)
    cfg = WorldConfig()
    trials = 2000
    defender_wins = 0

    for tick in range(trials):
        a["alive"][:] = True
        a["health"][:] = 1.0
        a["energy"][:] = 100.0
        res = v.seize(a, 0, 1, tick, rng, chem, know, cfg)
        if res["outcome"] == "repelled":
            defender_wins += 1

    win_rate = defender_wins / trials
    assert win_rate > 0.50, f"Defender win rate {win_rate} was not > 0.50"
    assert 0.51 < win_rate < 0.66


def test_attacker_always_pays_energy():
    chem, a = Chem(102, 8), population(2)
    cfg = WorldConfig(base_metab=1.2)
    nominal = v._cost(a, 0, chem, cfg.base_metab)

    # 1. Normal attack with sufficient energy
    a["energy"][0] = 50.0
    res = v.seize(a, 0, 1, 1, np.random.default_rng(10), chem, know, cfg)
    assert res["energy_cost"] == pytest.approx(nominal, rel=1e-4)
    assert float(a["energy"][0]) + res["energy_cost"] == pytest.approx(50.0)

    # 2. Attack with partial energy -> outcome "exhausted", pays all remaining
    partial = nominal * 0.4
    a["energy"][0] = partial
    res = v.seize(a, 0, 1, 2, np.random.default_rng(11), chem, know, cfg)
    assert res["outcome"] == "exhausted"
    assert res["energy_cost"] == pytest.approx(partial, rel=1e-4)
    assert float(a["energy"][0]) == 0.0

    # 3. Attack with 0 energy -> outcome "exhausted", pays 0
    a["energy"][0] = 0.0
    res = v.seize(a, 0, 1, 3, np.random.default_rng(12), chem, know, cfg)
    assert res["outcome"] == "exhausted"
    assert res["energy_cost"] == 0.0
    assert float(a["energy"][0]) == 0.0

    # 4. Attack when repelled -> attacker still charged full nominal cost
    for seed in range(50):
        a["energy"][0] = 50.0
        a["alive"][:] = True
        a["health"][:] = 1.0
        res = v.seize(a, 0, 1, 4, np.random.default_rng(seed), chem, know, cfg)
        if res["outcome"] == "repelled":
            assert res["energy_cost"] == pytest.approx(nominal, rel=1e-4)
            assert float(a["energy"][0]) + res["energy_cost"] == pytest.approx(50.0)
            break


def test_loot_capped_by_attacker_carry():
    chem = Chem(103, 8)
    cfg = WorldConfig()

    for seed in range(30):
        a = population(2)
        # Carry capacity: 4.0 + 16.0 * (genome / 255)
        # Set genome carry to 0 -> capacity is strictly 4.0
        a["genome"][0, G_CARRY] = 0
        carry_cap = v._carry(a, 0)
        assert carry_cap == pytest.approx(4.0)

        # Pre-fill attacker with 2.5 units of compound 0 -> room is 1.5
        inv.add(a, 0, 0, 2.5)
        # Victim has large stockpiles
        inv.add(a, 1, 0, 50.0)
        inv.add(a, 1, 1, 50.0)

        res = v.seize(a, 0, 1, 0, np.random.default_rng(seed), chem, know, cfg)
        if res["outcome"] == "success":
            total_looted = sum(res["loot"].values())
            assert total_looted <= 1.5 + 1e-6
            assert float(a["inv_qty"][0].sum()) <= carry_cap + 1e-6


def test_mass_conserved_including_drops_and_spoil_waste():
    chem = Chem(104, 8)
    cfg = WorldConfig()

    # Part A: Combat mass conservation across 60 seeded fights (including death drops)
    for seed in range(60):
        a = population(2)
        inv.add(a, 0, 0, 3.0, age=1)
        inv.add(a, 0, 1, 2.0, age=2)
        inv.add(a, 1, 2, 4.0, age=3)
        inv.add(a, 1, 3, 5.0, age=4)
        if seed % 2 == 0:
            a["health"][:] = 0.02  # Increase chance of fatalities

        mass_before = inventory_mass(a, chem)
        res = v.seize(a, 0, 1, seed, np.random.default_rng(seed), chem, know, cfg)
        drop_mass = sum(chem.mass(cid) * qty for cid, qty in res["drop"].items())
        mass_after = inventory_mass(a, chem) + drop_mass
        assert mass_after == pytest.approx(mass_before, rel=1e-6)

    # Part B: Spoil mass conservation with various dt and multi-agent masks
    a3 = population(3)
    inv.add(a3, 0, 0, 8.0, age=0)
    inv.add(a3, 1, 1, 12.0, age=2)
    inv.add(a3, 2, 2, 15.0, age=5)
    before_spoil = inventory_mass(a3, chem)

    waste = v.spoil(a3, np.array([True, True, False]), dt=15.0, chem=chem)
    waste_mass = sum(chem.mass(cid) * qty for cid, qty in waste.items())
    assert inventory_mass(a3, chem) + waste_mass == pytest.approx(before_spoil, abs=1e-10)


def test_victim_visibility_imperfect_noisy_around_truth():
    chem, a = Chem(105, 8), population(2)
    true_belief = 64.0
    know.mem_write(a, 0, K_PRICE, int(a["id"][1]), (true_belief, 0, 0), conf=1.0, tick=0)

    # Without RNG: exact deterministic valuation
    exact = v.perceived_loot_value(a, 0, 1, chem, rng=None, tick=0, know=know)
    assert exact == pytest.approx(true_belief)

    # With RNG: lognormal noise centered around truth (E[Lognormal(-0.5*s^2, s)] = 1)
    rng = np.random.default_rng(999)
    draws = [v.perceived_loot_value(a, 0, 1, chem, rng=rng, tick=0, know=know) for _ in range(2000)]

    sample_mean = float(np.mean(draws))
    sample_std = float(np.std(draws))
    assert 60.0 < sample_mean < 68.0, f"Expected noisy mean near {true_belief}, got {sample_mean}"
    assert sample_std > 5.0, "Noise should introduce dispersion"
    assert min(draws) < true_belief < max(draws)

    # Uninformed case (no K_PRICE belief -> defaults to prior 1.0, noisy around 1.0)
    a_uninformed = population(2)
    draws_uninformed = [v.perceived_loot_value(a_uninformed, 0, 1, chem, rng=rng, tick=0, know=know)
                        for _ in range(1500)]
    mean_uninf = float(np.mean(draws_uninformed))
    assert 0.90 < mean_uninf < 1.10


def test_attacked_by_and_k_danger_written_after_seize():
    chem, cfg = Chem(106, 8), WorldConfig()

    for seed in range(50):
        a = population(2)
        rng = np.random.default_rng(seed)
        res = v.seize(a, 0, 1, 42, rng, chem, know, cfg)
        if res["outcome"] in ("success", "repelled"):
            # Victim attacked_by must record attacker ID
            assert a["attacked_by"][1] == a["id"][0]
            # Victim K_DANGER belief must record attacker ID as danger
            found, val, conf = know.mem_read(a, 1, K_DANGER, int(a["id"][0]), tick=42)
            assert found is True
            assert val[0] == 1.0
            assert conf == 1.0
            break


def test_spoil_reduces_qty_more_for_low_stability_goods():
    chem, a = Chem(107, 8), population(2)
    # Ensure cid 0 has lower stability than cid 1
    p0 = chem.properties(0)
    p1 = chem.properties(1)
    # Assign properties with distinct stabilities
    p0[P_STABILITY] = 0.05
    p1[P_STABILITY] = 4.0

    inv.add(a, 0, 0, 20.0)
    inv.add(a, 0, 1, 20.0)

    waste = v.spoil(a, 0, dt=10.0, chem=chem)
    # Lower stability should decay faster and produce more waste
    assert waste[0] > waste[1]
    assert a["inv_qty"][0, 0] < a["inv_qty"][0, 1]


def test_invalid_combat_preconditions():
    chem, a = Chem(108, 8), population(2)
    cfg = WorldConfig()
    rng = np.random.default_rng(5)

    # 1. Attacker attacking self
    before = copy.deepcopy(a)
    res = v.seize(a, 0, 0, 0, rng, chem, know, cfg)
    assert res["outcome"] == "invalid"
    assert res["energy_cost"] == 0.0
    for k in a:
        np.testing.assert_array_equal(a[k], before[k])

    # 2. Dead attacker
    a["alive"][0] = False
    before = copy.deepcopy(a)
    res = v.seize(a, 0, 1, 0, rng, chem, know, cfg)
    assert res["outcome"] == "invalid"
    for k in a:
        np.testing.assert_array_equal(a[k], before[k])
    a["alive"][0] = True

    # 3. Dead victim
    a["alive"][1] = False
    before = copy.deepcopy(a)
    res = v.seize(a, 0, 1, 0, rng, chem, know, cfg)
    assert res["outcome"] == "invalid"
    for k in a:
        np.testing.assert_array_equal(a[k], before[k])
    a["alive"][1] = True

    # 4. Non-local agents (different cells)
    a["x"][0], a["y"][0] = 5, 5
    a["x"][1], a["y"][1] = 6, 5
    before = copy.deepcopy(a)
    res = v.seize(a, 0, 1, 0, rng, chem, know, cfg)
    assert res["outcome"] == "invalid"
    for k in a:
        np.testing.assert_array_equal(a[k], before[k])


def test_attacker_trust_reduction_towards_victim():
    chem, a = Chem(109, 8), population(2)
    cfg = WorldConfig()
    # Baseline: no trust record -> initial default 0.5, reduced by 0.25 to 0.25
    v.seize(a, 0, 1, 10, np.random.default_rng(1), chem, know, cfg)
    found, val, conf = know.mem_read(a, 0, K_TRUST, int(a["id"][1]), tick=10)
    assert found is True
    assert val[0] == pytest.approx(0.25)
    assert conf == 1.0

    # Second attack -> drops to max(0.0, 0.25 - 0.25) = 0.0
    v.seize(a, 0, 1, 11, np.random.default_rng(2), chem, know, cfg)
    found, val, _ = know.mem_read(a, 0, K_TRUST, int(a["id"][1]), tick=11)
    assert found is True
    assert val[0] == 0.0


def test_home_defense_bonus_and_best_gear_only():
    chem, a = Chem(110, 8), population(2)
    p0 = chem.properties(0)
    p1 = chem.properties(1)
    p0[P_POWER] = 1.0
    p0[P_HARDNESS] = 0.8
    p1[P_POWER] = 2.0
    p1[P_HARDNESS] = 0.4
    p0[P_DEFENSE] = 0.5
    p1[P_DEFENSE] = 1.2
    chem.properties = lambda cid, _p={0: p0, 1: p1}: _p[int(cid)]  # properties() returns fresh copies

    # Multiple weapons: power uses only the best weapon
    inv.add(a, 0, 0, 1.0)
    inv.add(a, 0, 1, 1.0)
    best_w = max(1.0 + 0.25 * 0.8, 2.0 + 0.25 * 0.4)
    expected_power = v._strength(a, 0) * (1.0 + best_w)
    assert v.combat_power(a, 0, chem) == pytest.approx(expected_power)

    # Multiple armors: defense uses only the best armor
    inv.add(a, 1, 0, 1.0)
    inv.add(a, 1, 1, 1.0)
    best_armor = max(0.5, 1.2)
    normal_guard = 1.3 * (v._strength(a, 1) + best_armor + 0.0)
    assert v.defense(a, 1, chem) == pytest.approx(normal_guard)

    # A_STORE grants 0.25 home bonus
    a["last_action"][1] = A_STORE
    home_guard = 1.3 * (v._strength(a, 1) + best_armor + 0.25)
    assert v.defense(a, 1, chem) == pytest.approx(home_guard)
    assert home_guard > normal_guard


def test_expected_gain_is_pure_and_bounded():
    chem, a = Chem(111, 8), population(2)
    know.mem_write(a, 0, K_PRICE, int(a["id"][1]), (20.0, 0, 0), conf=1.0, tick=5)

    # Expected gain with spare carry
    gain = v.expected_gain(a, 0, 1, chem, tick=5)
    assert np.isfinite(gain)

    # With full carry (room == 0): gain is strictly -cost
    a["genome"][0, G_CARRY] = 0  # Cap 4.0
    inv.add(a, 0, 0, 4.0)
    gain_full = v.expected_gain(a, 0, 1, chem, tick=5)
    cost = v._cost(a, 0, chem, base_metab=1.0)
    assert gain_full == pytest.approx(-cost)

    # Pure function: leaves state unchanged
    before = copy.deepcopy(a)
    v.expected_gain(a, 0, 1, chem, tick=5)
    for k in a:
        np.testing.assert_array_equal(a[k], before[k])


def test_fatalities_and_kills_counter():
    chem = Chem(112, 8)
    cfg = WorldConfig()

    victim_killed = False
    for seed in range(50):
        a = population(2)
        a["health"][1] = 0.001  # Victim will die from any combat damage
        inv.add(a, 1, 0, 5.0)
        res = v.seize(a, 0, 1, 0, np.random.default_rng(seed), chem, know, cfg)
        if res["vic_dead"]:
            assert a["alive"][1] is False or not a["alive"][1]
            assert a["health"][1] == 0.0
            assert a["kills"][0] == 1
            assert res["drop"].get(0, 0.0) > 0.0
            assert np.all(a["inv_cid"][1] == -1)
            victim_killed = True
            break
    assert victim_killed, "Expected at least one victim fatality in low-health trials"


def test_spoil_edge_cases_and_clean_zero_out():
    chem, a = Chem(113, 8), population(2)
    inv.add(a, 0, 0, 10.0, age=3.0)

    # 1. dt = 0 -> no waste, no state change
    before = copy.deepcopy(a)
    w0 = v.spoil(a, 0, dt=0.0, chem=chem)
    assert w0 == {}
    for k in a:
        np.testing.assert_array_equal(a[k], before[k])

    # 2. Invalid dt -> ValueError
    for bad_dt in (-0.1, -10.0, np.nan, np.inf):
        with pytest.raises(ValueError):
            v.spoil(a, 0, dt=bad_dt, chem=chem)

    # 3. Deduplicated indices do not spoil multiple times
    inv.add(a, 1, 1, 10.0, age=1.0)
    w_dedup = v.spoil(a, [0, 0, 0], dt=5.0, chem=chem)
    expected_rem = 10.0 * np.exp(-5.0 * 0.01 / (0.1 + max(0.0, float(chem.properties(0)[P_STABILITY]))))
    assert a["inv_qty"][0, 0] == pytest.approx(expected_rem)

    # 4. Large dt completely empties slots
    w_huge = v.spoil(a, 0, dt=1e9, chem=chem)
    assert a["inv_cid"][0, 0] == -1
    assert a["inv_qty"][0, 0] == 0.0
    assert a["inv_age"][0, 0] == 0.0
