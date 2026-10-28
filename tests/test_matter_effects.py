"""Tests for thermobox/matter_effects.py."""
from __future__ import annotations

import numpy as np
import pytest

from thermobox.contracts import (
    PROP_DIM,
    PROP_NAMES,
    P_ENERGY_YIELD,
    P_TOXICITY,
    P_DENSITY,
    P_HARDNESS,
    P_STABILITY,
    P_THRESHOLD,
    P_POWER,
    P_DEFENSE,
)
from thermobox.matter_effects import (
    effect,
    move_cost,
    spoilage_rate_multiplier,
    harvest_multiplier,
    SUPPORTED_ACTIONS,
    MIN_MULTIPLIER,
    MAX_MULTIPLIER,
)

PROP_NAME_TO_IDX = {name: idx for idx, name in enumerate(PROP_NAMES)}


def _make_props(**kwargs) -> np.ndarray:
    """Helper to create a single compound property vector of shape (1, PROP_DIM)."""
    p = np.zeros((1, PROP_DIM), dtype=np.float32)
    for k, v in kwargs.items():
        idx = PROP_NAME_TO_IDX[k] if isinstance(k, str) else int(k)
        p[0, idx] = float(v)
    return p


# ---------------- 1. K=0 and empty cases return 1.0 ----------------


def test_k_zero_returns_one():
    """Verify that K=0 empty matter arrays and 0 amounts return neutral multiplier 1.0."""
    empty_props = np.zeros((0, PROP_DIM), dtype=np.float32)
    empty_amounts = np.zeros(0, dtype=np.float32)

    for action in SUPPORTED_ACTIONS:
        res = effect(empty_props, empty_amounts, action)
        assert isinstance(res, dict)
        assert res["multiplier"] == pytest.approx(1.0)
        assert res[action] == pytest.approx(1.0)

    # Calling with None
    for action in SUPPORTED_ACTIONS:
        res_none = effect(None, None, action)
        assert res_none["multiplier"] == pytest.approx(1.0)

    # Calling with zero amounts
    dummy_props = np.ones((3, PROP_DIM), dtype=np.float32)
    zero_amounts = np.zeros(3, dtype=np.float32)
    for action in SUPPORTED_ACTIONS:
        res_zero = effect(dummy_props, zero_amounts, action)
        assert res_zero["multiplier"] == pytest.approx(1.0)

    # Helper functions return 1.0 with K=0
    assert move_cost(1.0, empty_props, empty_amounts, empty_props, empty_amounts, load_mass=0.0) == pytest.approx(1.0)
    assert spoilage_rate_multiplier(empty_props, empty_amounts) == pytest.approx(1.0)
    assert harvest_multiplier(empty_props, empty_amounts) == pytest.approx(1.0)


# ---------------- 2. Boundedness strictly in [0.2, 5.0] ----------------


def test_boundedness():
    """Verify all outputs are strictly bounded in [0.2, 5.0] even under extreme values."""
    # Extreme positive properties and massive amount
    huge_props = np.full((1, PROP_DIM), 1000.0, dtype=np.float32)
    huge_amount = np.array([1e8], dtype=np.float32)

    # Extreme negative properties
    neg_props = np.full((1, PROP_DIM), -1000.0, dtype=np.float32)

    for p in (huge_props, neg_props):
        for action in SUPPORTED_ACTIONS:
            res = effect(p, huge_amount, action)
            for k, val in res.items():
                assert MIN_MULTIPLIER <= val <= MAX_MULTIPLIER, f"{action} key {k}={val} out of bounds"

    # Extreme helpers
    cost_huge = move_cost(1.0, huge_props, huge_amount, huge_props, huge_amount, load_mass=1e6)
    assert MIN_MULTIPLIER <= cost_huge <= MAX_MULTIPLIER

    cost_neg = move_cost(1.0, neg_props, huge_amount, neg_props, huge_amount, load_mass=0.0)
    assert MIN_MULTIPLIER <= cost_neg <= MAX_MULTIPLIER

    spoil_huge = spoilage_rate_multiplier(huge_props, huge_amount)
    assert MIN_MULTIPLIER <= spoil_huge <= MAX_MULTIPLIER

    harvest_huge = harvest_multiplier(huge_props, huge_amount)
    assert MIN_MULTIPLIER <= harvest_huge <= MAX_MULTIPLIER


# ---------------- 3. Road-like: Hard dense matter lowers movement cost ----------------


def test_road_like_lowers_movement_cost():
    """Hard dense matter in a cell lowers movement cost (road-like)."""
    empty_p = np.zeros((0, PROP_DIM), dtype=np.float32)
    empty_a = np.zeros(0, dtype=np.float32)

    road_props = _make_props(hardness=0.8, density=0.8)
    road_amt = np.array([10.0], dtype=np.float32)

    eff_empty = effect(empty_p, empty_a, "move")["multiplier"]
    eff_road = effect(road_props, road_amt, "move")["multiplier"]

    # Road lowers movement cost multiplier below 1.0
    assert eff_road < eff_empty
    assert eff_road < 1.0

    # In move_cost function
    cost_empty = move_cost(1.0, empty_p, empty_a, empty_p, empty_a, load_mass=0.0)
    cost_road = move_cost(1.0, road_props, road_amt, empty_p, empty_a, load_mass=0.0)
    assert cost_road < cost_empty


def test_road_like_monotonicity():
    """Monotonicity: higher hardness and higher density strictly lower movement cost."""
    amt = np.array([5.0], dtype=np.float32)

    # Increasing hardness
    cost_h1 = effect(_make_props(hardness=0.2, density=0.5), amt, "move")["move_cost"]
    cost_h2 = effect(_make_props(hardness=0.5, density=0.5), amt, "move")["move_cost"]
    cost_h3 = effect(_make_props(hardness=0.9, density=0.5), amt, "move")["move_cost"]
    assert cost_h1 > cost_h2 > cost_h3

    # Increasing density
    cost_d1 = effect(_make_props(hardness=0.5, density=0.2), amt, "move")["move_cost"]
    cost_d2 = effect(_make_props(hardness=0.5, density=0.5), amt, "move")["move_cost"]
    cost_d3 = effect(_make_props(hardness=0.5, density=0.9), amt, "move")["move_cost"]
    assert cost_d1 > cost_d2 > cost_d3


# ---------------- 4. Vehicle/fuel-like: Power x energy_yield lowers carry cost ----------------


def test_vehicle_fuel_lowers_carry_cost():
    """High power x energy_yield carried lowers carry cost per mass (vehicle/fuel-like)."""
    amt = np.array([10.0], dtype=np.float32)
    empty_p = np.zeros((0, PROP_DIM), dtype=np.float32)
    empty_a = np.zeros(0, dtype=np.float32)

    vehicle_props = _make_props(power=0.8, energy_yield=0.8)
    carry_eff = effect(vehicle_props, amt, "carry")["carry_cost"]

    # Lowers carry cost per mass below 1.0
    assert carry_eff < 1.0

    # In move_cost with cargo load: vehicle significantly reduces moving cost
    cost_no_vehicle = move_cost(1.0, empty_p, empty_a, empty_p, empty_a, load_mass=10.0)
    cost_with_vehicle = move_cost(1.0, empty_p, empty_a, vehicle_props, amt, load_mass=10.0)
    assert cost_with_vehicle < cost_no_vehicle


def test_vehicle_fuel_synergy_and_monotonicity():
    """Synergy of power x energy_yield and monotonicity with each trait."""
    amt = np.array([5.0], dtype=np.float32)

    # Power without energy (engine without fuel) vs energy without power (fuel without engine)
    eff_power_only = effect(_make_props(power=0.8, energy_yield=0.0), amt, "carry")["carry_cost"]
    eff_energy_only = effect(_make_props(power=0.0, energy_yield=0.8), amt, "carry")["carry_cost"]
    eff_both = effect(_make_props(power=0.8, energy_yield=0.8), amt, "carry")["carry_cost"]

    # Both together must give a strictly greater cost reduction than either alone
    assert eff_both < eff_power_only
    assert eff_both < eff_energy_only

    # Monotonicity with power
    p1 = effect(_make_props(power=0.2, energy_yield=0.5), amt, "carry")["carry_cost"]
    p2 = effect(_make_props(power=0.5, energy_yield=0.5), amt, "carry")["carry_cost"]
    p3 = effect(_make_props(power=0.8, energy_yield=0.5), amt, "carry")["carry_cost"]
    assert p1 > p2 > p3

    # Monotonicity with energy_yield
    e1 = effect(_make_props(power=0.5, energy_yield=0.2), amt, "carry")["carry_cost"]
    e2 = effect(_make_props(power=0.5, energy_yield=0.5), amt, "carry")["carry_cost"]
    e3 = effect(_make_props(power=0.5, energy_yield=0.8), amt, "carry")["carry_cost"]
    assert e1 > e2 > e3


# ---------------- 5. Container-like: Stable low-toxicity lowers spoilage rate ----------------


def test_container_lowers_spoilage_rate():
    """Stable low-toxicity matter lowers spoilage rate in storage (container-like)."""
    amt = np.array([8.0], dtype=np.float32)

    good_container = _make_props(stability=0.9, toxicity=0.0)
    toxic_matter = _make_props(stability=0.1, toxicity=0.9)

    eff_good = spoilage_rate_multiplier(good_container, amt)
    eff_toxic = spoilage_rate_multiplier(toxic_matter, amt)

    # Stable container preserves food (multiplier < 1.0)
    assert eff_good < 1.0
    # Toxic container spoils food faster (multiplier > 1.0)
    assert eff_toxic > 1.0
    assert eff_good < eff_toxic


def test_container_monotonicity():
    """Higher stability lowers spoilage; higher toxicity increases spoilage."""
    amt = np.array([5.0], dtype=np.float32)

    # Monotonicity with stability (toxicity held at 0)
    s1 = spoilage_rate_multiplier(_make_props(stability=0.2, toxicity=0.0), amt)
    s2 = spoilage_rate_multiplier(_make_props(stability=0.5, toxicity=0.0), amt)
    s3 = spoilage_rate_multiplier(_make_props(stability=0.8, toxicity=0.0), amt)
    assert s1 > s2 > s3

    # Monotonicity with toxicity (stability held at 0.5)
    t1 = spoilage_rate_multiplier(_make_props(stability=0.5, toxicity=0.1), amt)
    t2 = spoilage_rate_multiplier(_make_props(stability=0.5, toxicity=0.4), amt)
    t3 = spoilage_rate_multiplier(_make_props(stability=0.5, toxicity=0.8), amt)
    assert t1 < t2 < t3


# ---------------- 6. Tool-like: Hardness x power raises harvest yield ----------------


def test_tool_raises_harvest_yield():
    """Hardness x power raises harvest yield (tool-like)."""
    amt = np.array([5.0], dtype=np.float32)
    tool_props = _make_props(hardness=0.8, power=0.8)

    h_eff = harvest_multiplier(tool_props, amt)
    assert h_eff > 1.0


def test_tool_synergy_and_monotonicity():
    """Synergy of hardness x power and monotonicity with each trait."""
    amt = np.array([4.0], dtype=np.float32)

    h_only = harvest_multiplier(_make_props(hardness=0.8, power=0.0), amt)
    p_only = harvest_multiplier(_make_props(hardness=0.0, power=0.8), amt)
    both = harvest_multiplier(_make_props(hardness=0.8, power=0.8), amt)

    # Hardness x power synergy yields more than either alone
    assert both > h_only
    assert both > p_only

    # Monotonicity in hardness
    y_h1 = harvest_multiplier(_make_props(hardness=0.2, power=0.5), amt)
    y_h2 = harvest_multiplier(_make_props(hardness=0.5, power=0.5), amt)
    y_h3 = harvest_multiplier(_make_props(hardness=0.8, power=0.5), amt)
    assert y_h1 < y_h2 < y_h3

    # Monotonicity in power
    y_p1 = harvest_multiplier(_make_props(hardness=0.5, power=0.2), amt)
    y_p2 = harvest_multiplier(_make_props(hardness=0.5, power=0.5), amt)
    y_p3 = harvest_multiplier(_make_props(hardness=0.5, power=0.8), amt)
    assert y_p1 < y_p2 < y_p3


# ---------------- 7. Defense: Defense raises defender strength ----------------


def test_defense_raises_defender_strength():
    """Defense raises defender strength monotonically."""
    amt = np.array([6.0], dtype=np.float32)

    d1 = effect(_make_props(defense=0.2), amt, "defend")["defender_strength"]
    d2 = effect(_make_props(defense=0.5), amt, "defend")["defender_strength"]
    d3 = effect(_make_props(defense=0.9), amt, "defend")["defender_strength"]

    assert 1.0 < d1 < d2 < d3
    assert d3 <= MAX_MULTIPLIER


# ---------------- 8. React action and error handling ----------------


def test_react_action():
    """Catalysts and reactive matter increase reaction rate."""
    amt = np.array([5.0], dtype=np.float32)
    cat_props = _make_props(power=0.7, threshold=0.6, retention=0.5)

    res = effect(cat_props, amt, "react")
    assert res["reaction_rate"] > 1.0
    assert res["barrier"] < 1.0


def test_unknown_action_raises_error():
    """Passing an unsupported action raises ValueError."""
    dummy_props = np.zeros((1, PROP_DIM), dtype=np.float32)
    dummy_amt = np.array([1.0], dtype=np.float32)

    with pytest.raises(ValueError, match="Unknown action"):
        effect(dummy_props, dummy_amt, "dance")


# ---------------- 9. Flexible function call signatures ----------------


def test_flexible_signatures():
    """Verify spoilage_rate_multiplier and harvest_multiplier handle varied call signatures."""
    p = _make_props(stability=0.8, toxicity=0.1)
    a = np.array([5.0], dtype=np.float32)

    # 2 positional: (props, amounts)
    r1 = spoilage_rate_multiplier(p, a)
    # 3 positional: (base_rate, props, amounts)
    r2 = spoilage_rate_multiplier(2.0, p, a)
    assert r2 == pytest.approx(2.0 * r1)

    # Keyword arguments
    r3 = spoilage_rate_multiplier(container_props=p, container_amounts=a, base_rate=2.0)
    assert r3 == pytest.approx(r2)

    # harvest_multiplier flexible signatures
    tp = _make_props(hardness=0.7, power=0.7)
    y1 = harvest_multiplier(tp, a)
    y2 = harvest_multiplier(3.0, tp, a)
    assert y2 == pytest.approx(3.0 * y1)

    y3 = harvest_multiplier(tool_props=tp, tool_amounts=a, base_yield=3.0)
    assert y3 == pytest.approx(y2)


# ---------------- 10. Multi-compound mixtures and purity ----------------


def test_mixture_weighted_properties():
    """Verify that multiple compounds are weighted proportionally by their amounts."""
    # Compound 1: hard but soft on density
    # Compound 2: dense but soft on hardness
    c1 = _make_props(hardness=0.9, density=0.1)
    c2 = _make_props(hardness=0.1, density=0.9)
    props = np.vstack([c1, c2])

    amounts = np.array([10.0, 10.0], dtype=np.float32)
    # The weighted mixture has mean hardness=0.5, density=0.5, total amount=20
    res_mix = effect(props, amounts, "move")["multiplier"]

    # Equivalent single compound with mean properties
    c_mean = _make_props(hardness=0.5, density=0.5)
    res_eq = effect(c_mean, np.array([20.0], dtype=np.float32), "move")["multiplier"]

    assert res_mix == pytest.approx(res_eq, rel=1e-5)


def test_purity_and_no_mutation():
    """Verify functions are pure and do not mutate input arrays."""
    p = np.array([[0.5] * PROP_DIM], dtype=np.float32)
    p_orig = p.copy()
    a = np.array([10.0], dtype=np.float32)
    a_orig = a.copy()

    r1 = effect(p, a, "harvest")
    r2 = effect(p, a, "harvest")
    assert r1 == r2

    np.testing.assert_array_equal(p, p_orig)
    np.testing.assert_array_equal(a, a_orig)


def test_action_all_or_none():
    """Verify calling effect with action=None or 'all' returns all actions."""
    p = _make_props(hardness=0.5, defense=0.5)
    a = np.array([5.0], dtype=np.float32)

    all_res = effect(p, a, None)
    assert isinstance(all_res, dict)
    for act in SUPPORTED_ACTIONS:
        assert act in all_res
        assert all_res[act] == pytest.approx(effect(p, a, act)["multiplier"])


def test_1d_props_array_input():
    """Verify passing a 1D array of shape (PROP_DIM,) is supported."""
    p1d = np.zeros(PROP_DIM, dtype=np.float32)
    p1d[P_DEFENSE] = 0.8
    amt = 5.0

    res = effect(p1d, amt, "defend")
    assert res["multiplier"] > 1.0

