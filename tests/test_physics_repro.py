"""Tests for physiology parameter mapping and matter-based reproduction (Card C).

Tests verify exact element mass and energy conservation across reproduction and death,
endowment bounds, physiology parameter bounds and convex trade-off monotonicity,
and can_reproduce threshold.
Uses local stubs for elements and body per CONTRACT; independent of sibling modules.
"""
from __future__ import annotations

import numpy as np
import pytest

from thermobox.contracts import N_GENES
from thermobox.physics.physiology import physiology, basal_cost_factor, PHYSIOLOGY_RANGES
from thermobox.physics.repro import can_reproduce, reproduce_matter, death_decay


class DummyElements:
    """Local stub for ElementTable conforming to CONTRACT."""
    def __init__(self, n: int = 10, seed: int = 42):
        rng = np.random.default_rng(seed)
        self.mass = rng.uniform(1.0, 10.0, size=n).astype(np.float32)
        self.radius = rng.uniform(0.5, 2.0, size=n).astype(np.float32)
        self.eneg = rng.uniform(1.0, 4.0, size=n).astype(np.float32)
        self.cp = rng.uniform(0.5, 3.0, size=n).astype(np.float32)
        self.bond_scale = rng.uniform(1.0, 5.0, size=n).astype(np.float32)
        self.valence = rng.integers(1, 5, size=n, dtype=np.int32)


def make_dummy_body_dict(n_rows: int = 4, n_elements: int = 10) -> dict[str, np.ndarray]:
    """Helper creating a dict-backed Body per CONTRACT."""
    return {
        "body_el": np.zeros((n_rows, n_elements), dtype=np.float32),
        "integrity": np.ones(n_rows, dtype=np.float32),
        "fuel": np.zeros(n_rows, dtype=np.float32),
        "T_body": np.ones(n_rows, dtype=np.float32),
        "damage": np.zeros(n_rows, dtype=np.float32),
        "alive": np.ones(n_rows, dtype=bool),
    }


class DummyBodyObject:
    """Helper creating an object-backed Body per CONTRACT."""
    def __init__(self, n_rows: int = 4, n_elements: int = 10):
        self.body_el = np.zeros((n_rows, n_elements), dtype=np.float32)
        self.integrity = np.ones(n_rows, dtype=np.float32)
        self.fuel = np.zeros(n_rows, dtype=np.float32)
        self.T_body = np.ones(n_rows, dtype=np.float32)
        self.damage = np.zeros(n_rows, dtype=np.float32)
        self.alive = np.ones(n_rows, dtype=bool)


# ---------------- Reproduction Mass & Energy Tests ----------------

def test_element_mass_conserved_exactly_across_reproduction():
    """Child takes endowment_fraction * parent structural el; mass is strictly conserved."""
    E = 10
    body = make_dummy_body_dict(n_rows=2, n_elements=E)
    rng = np.random.default_rng(123)

    # Set initial parent body elements
    parent_initial_el = rng.uniform(2.0, 8.0, size=E).astype(np.float32)
    body["body_el"][0] = parent_initial_el.copy()
    body["fuel"][0] = 50.0

    endowment_fraction = 0.35
    heat = reproduce_matter(body, 0, 1, endowment_fraction=endowment_fraction, rng=rng)

    parent_after_el = body["body_el"][0]
    child_after_el = body["body_el"][1]

    # Exact element-by-element conservation
    combined = parent_after_el + child_after_el
    np.testing.assert_allclose(combined, parent_initial_el, rtol=1e-6, atol=1e-6)

    # Total mass conservation
    total_mass_before = float(np.sum(parent_initial_el))
    total_mass_after = float(np.sum(parent_after_el) + np.sum(child_after_el))
    assert total_mass_before == pytest.approx(total_mass_after, rel=1e-6)

    # Child received exact endowment fraction of elements
    expected_child_el = (parent_initial_el * endowment_fraction).astype(np.float32)
    np.testing.assert_allclose(child_after_el, expected_child_el, rtol=1e-6, atol=1e-6)
    assert heat >= 0.0


def test_element_mass_conserved_exactly_across_death():
    """death_decay returns all body element masses as waste and zeroes the body row."""
    E = 8
    el = DummyElements(n=E, seed=7)
    body = make_dummy_body_dict(n_rows=2, n_elements=E)
    rng = np.random.default_rng(999)

    initial_el = rng.uniform(1.0, 5.0, size=E).astype(np.float32)
    body["body_el"][0] = initial_el.copy()
    body["fuel"][0] = 25.0
    body["integrity"][0] = 0.8
    body["damage"][0] = 1.2

    waste_el, heat = death_decay(body, 0, el)

    # Waste matches exact element masses before death
    np.testing.assert_allclose(waste_el, initial_el, rtol=1e-6, atol=1e-6)
    assert float(np.sum(waste_el)) == pytest.approx(float(np.sum(initial_el)), rel=1e-6)

    # Heat matches remaining chemical fuel
    assert heat == pytest.approx(25.0, rel=1e-6)

    # Row is completely zeroed
    assert np.all(body["body_el"][0] == 0.0)
    assert body["fuel"][0] == 0.0
    assert body["integrity"][0] == 0.0
    assert body["damage"][0] == 0.0
    assert body["alive"][0] == False


def test_child_gets_less_or_equal_parent_endowment():
    """Child fuel <= parent's endowment fraction of fuel; energy strictly conserved."""
    body = make_dummy_body_dict(n_rows=2, n_elements=6)
    body["body_el"][0] = np.ones(6, dtype=np.float32) * 5.0
    initial_fuel = 40.0
    body["fuel"][0] = initial_fuel
    endowment_fraction = 0.40

    gross_fuel_endowment = endowment_fraction * initial_fuel  # 16.0
    heat = reproduce_matter(body, 0, 1, endowment_fraction=endowment_fraction)

    child_fuel = float(body["fuel"][1])
    parent_fuel_after = float(body["fuel"][0])

    # Child gets <= parent's endowment
    assert child_fuel <= gross_fuel_endowment + 1e-6
    assert child_fuel > 0.0

    # Strict energy accounting: parent_fuel_lost == child_fuel + heat
    parent_fuel_lost = initial_fuel - parent_fuel_after
    assert parent_fuel_lost == pytest.approx(child_fuel + heat, rel=1e-6)
    assert parent_fuel_lost == pytest.approx(gross_fuel_endowment, rel=1e-6)
    assert heat > 0.0


def test_parent_integrity_reduced_by_cost():
    """Reproduction reduces parent integrity as a physical wear cost."""
    body = make_dummy_body_dict(n_rows=2, n_elements=6)
    body["body_el"][0] = np.ones(6, dtype=np.float32) * 10.0
    body["fuel"][0] = 50.0
    body["integrity"][0] = 1.0

    reproduce_matter(body, 0, 1, endowment_fraction=0.3)

    assert body["integrity"][0] < 1.0
    assert body["integrity"][0] > 0.0
    # Newborn child starts with full integrity and zero damage
    assert body["integrity"][1] == 1.0
    assert body["damage"][1] == 0.0


# ---------------- Physiology & Trade-Off Tests ----------------

def test_physiology_bounds():
    """All parameter values output by physiology lie strictly within documented ranges."""
    rng = np.random.default_rng(42)

    # Test extreme and random genomes
    g_zeros = np.zeros((1, N_GENES), dtype=np.uint8)
    g_max = np.full((1, N_GENES), 255, dtype=np.uint8)
    g_rand = rng.integers(0, 256, size=(100, N_GENES), dtype=np.uint8)
    genomes = np.vstack([g_zeros, g_max, g_rand])

    phys = physiology(genomes)

    for param, (lo, hi) in PHYSIOLOGY_RANGES.items():
        assert param in phys, f"Missing parameter {param}"
        arr = phys[param]
        assert arr.dtype == np.float32
        assert len(arr) == len(genomes)
        assert np.all(arr >= lo - 1e-6), f"{param} value below lo={lo}: min={arr.min()}"
        assert np.all(arr <= hi + 1e-6), f"{param} value above hi={hi}: max={arr.max()}"


def test_physiology_1d_genome():
    """physiology accepts 1D genome [16] and returns dict of float32 arrays."""
    g_1d = np.full(N_GENES, 128, dtype=np.uint8)
    phys = physiology(g_1d)
    for param, (lo, hi) in PHYSIOLOGY_RANGES.items():
        assert param in phys
        arr = phys[param]
        assert arr.dtype == np.float32
        assert arr.ndim == 1
        assert lo <= float(arr[0]) <= hi


def test_trade_off_monotonicity_and_convexity():
    """basal_cost_factor is strictly monotonic and convex for every improvement."""
    improvements = [
        "enzyme_eff",
        "repair_eff",
        "assim_eff",
        "fuel_capacity_per_mass",
        "fecundity",
        "T_width",
        "surface_k",
    ]

    # Baseline: all parameters at their minimum values
    base_phys = {k: np.array([lo], dtype=np.float32) for k, (lo, hi) in PHYSIOLOGY_RANGES.items()}
    base_cost = float(basal_cost_factor(base_phys)[0])
    assert base_cost == pytest.approx(1.0, rel=1e-5)

    n_points = 25
    for trait in improvements:
        lo, hi = PHYSIOLOGY_RANGES[trait]
        grid = np.linspace(lo, hi, n_points, dtype=np.float32)
        costs = []
        for val in grid:
            p = {k: v.copy() for k, v in base_phys.items()}
            p[trait] = np.array([val], dtype=np.float32)
            c = float(basal_cost_factor(p)[0])
            costs.append(c)
        costs = np.array(costs)

        # Monotonicity: strictly increasing
        diffs = np.diff(costs)
        assert np.all(diffs > 0), f"basal_cost_factor not strictly increasing for {trait}"

        # Convexity: second differences >= 0 (up to float precision)
        diffs2 = np.diff(diffs)
        assert np.all(diffs2 >= -1e-6), f"basal_cost_factor not convex for {trait}: min diff2={diffs2.min()}"


# ---------------- can_reproduce Threshold Tests ----------------

def test_can_reproduce_threshold():
    """can_reproduce triggers at min_mass_factor * base_mass."""
    el = DummyElements(n=5, seed=12)
    base_mass = float(np.sum(el.mass))
    min_mass_factor = 2.0
    thresh = min_mass_factor * base_mass

    body = make_dummy_body_dict(n_rows=3, n_elements=5)
    body["fuel"][:] = 20.0
    body["integrity"][:] = 1.0

    # Row 0: just below threshold mass
    mass_below = (thresh - 0.1) / 5.0
    body["body_el"][0] = np.full(5, mass_below, dtype=np.float32)

    # Row 1: exactly threshold mass
    mass_exact = thresh / 5.0
    body["body_el"][1] = np.full(5, mass_exact, dtype=np.float32)

    # Row 2: well above threshold mass
    mass_above = (thresh + 10.0) / 5.0
    body["body_el"][2] = np.full(5, mass_above, dtype=np.float32)

    # Scalar checks
    assert not can_reproduce(body, 0, el, min_mass_factor=min_mass_factor)
    assert can_reproduce(body, 1, el, min_mass_factor=min_mass_factor)
    assert can_reproduce(body, 2, el, min_mass_factor=min_mass_factor)

    # Vectorized check
    batch_res = can_reproduce(body, np.array([0, 1, 2]), el, min_mass_factor=min_mass_factor)
    np.testing.assert_array_equal(batch_res, [False, True, True])


def test_can_reproduce_integrity_and_fuel_guards():
    """Low integrity or zero fuel prevents reproduction even if mass exceeds threshold."""
    el = DummyElements(n=4, seed=5)
    base_mass = float(np.sum(el.mass))
    min_mass_factor = 1.5
    thresh = min_mass_factor * base_mass

    body = make_dummy_body_dict(n_rows=3, n_elements=4)
    # Give all rows plenty of mass
    body["body_el"][:] = (thresh + 5.0) / 4.0

    # Row 0: healthy with fuel
    body["integrity"][0] = 0.9
    body["fuel"][0] = 10.0

    # Row 1: damaged / starving integrity (< 0.2)
    body["integrity"][1] = 0.15
    body["fuel"][1] = 10.0

    # Row 2: zero fuel
    body["integrity"][2] = 0.9
    body["fuel"][2] = 0.0

    assert can_reproduce(body, 0, el, min_mass_factor=min_mass_factor)
    assert not can_reproduce(body, 1, el, min_mass_factor=min_mass_factor)
    assert not can_reproduce(body, 2, el, min_mass_factor=min_mass_factor)


# ---------------- API and Object Compatibility Tests ----------------

def test_reproduce_matter_with_object_body():
    """reproduce_matter operates correctly on object/dataclass body representations."""
    body = DummyBodyObject(n_rows=2, n_elements=4)
    body.body_el[0] = np.array([2.0, 4.0, 6.0, 8.0], dtype=np.float32)
    body.fuel[0] = 30.0
    body.integrity[0] = 1.0

    heat = reproduce_matter(body, 0, 1, endowment_fraction=0.5)

    assert heat > 0.0
    np.testing.assert_allclose(body.body_el[0], [1.0, 2.0, 3.0, 4.0])
    np.testing.assert_allclose(body.body_el[1], [1.0, 2.0, 3.0, 4.0])
    assert body.integrity[0] < 1.0
    assert body.integrity[1] == 1.0


def test_reproduce_matter_tuple_and_keyword_calling():
    """reproduce_matter supports ((body, parent), child, ...) and keyword conventions."""
    body = make_dummy_body_dict(n_rows=3, n_elements=4)
    body["body_el"][0] = np.ones(4, dtype=np.float32) * 4.0
    body["fuel"][0] = 20.0

    # Call with tuple (body, parent_row)
    heat = reproduce_matter((body, 0), 1, 0.25)
    assert heat >= 0.0
    assert float(np.sum(body["body_el"][1])) == pytest.approx(4.0, rel=1e-5)

    # Call with keyword argument body_parent_row
    heat2 = reproduce_matter(body_parent_row=(body, 1), child_row=2, endowment_fraction=0.5)
    assert heat2 >= 0.0
    assert float(np.sum(body["body_el"][2])) == pytest.approx(2.0, rel=1e-5)
