"""Tests for thermobox/modifiers.py.

Verifies:
- neutral context gives multiplier 1
- monotonic effects of drivers (hunger, health, toxin)
- clipping of multiplier product to [0.1, 10.0]
- wear accumulates under hunger and recovers
- lifespan multiplier bounds [0.4, 1.3]
- vectorization shapes for N agents
"""
import numpy as np
import pytest

from thermobox.modifiers import (
    ModifierStack,
    WearAccumulator,
    default_stack,
    make_neutral_context,
)


def test_neutral_context_gives_multiplier_1():
    """Verify that a neutral context evaluates to multiplier 1.0 for all default traits."""
    stack = default_stack()
    traits = ["strength", "speed", "assim", "learn", "percept", "fecund", "metab", "risk"]

    ctx = make_neutral_context(n=5)
    base = np.array([10.0, 20.0, 30.0, 40.0, 50.0], dtype=np.float32)

    for trait in traits:
        effective = stack.effective(base, trait, ctx)
        np.testing.assert_allclose(
            effective,
            base,
            rtol=1e-5,
            err_msg=f"Trait '{trait}' did not evaluate to base with neutral context",
        )
        mult = stack.multiplier(trait, ctx)
        np.testing.assert_allclose(
            mult,
            np.ones(5, dtype=np.float32),
            rtol=1e-5,
            err_msg=f"Trait '{trait}' multiplier was not 1.0 with neutral context",
        )


def test_monotonic_effects():
    """Verify monotonic effects of hunger, health, and toxin on relevant traits."""
    stack = default_stack()
    n = 10
    base = 100.0

    # 1. Hunger monotonicity (hunger varies 0.0 -> 1.0)
    hunger_levels = np.linspace(0.0, 1.0, n, dtype=np.float32)
    ctx_hunger = make_neutral_context(n=n)
    ctx_hunger["hunger"] = hunger_levels

    # Hunger lowers strength, speed, learn, fecund, metab
    for trait in ["strength", "speed", "learn", "fecund", "metab"]:
        values = stack.effective(base, trait, ctx_hunger)
        diffs = np.diff(values)
        assert np.all(diffs < 0), f"Expected {trait} to strictly decrease with hunger"

    # Hunger raises risk
    risk_values = stack.effective(base, "risk", ctx_hunger)
    risk_diffs = np.diff(risk_values)
    assert np.all(risk_diffs > 0), "Expected risk to strictly increase with hunger"

    # 2. Health monotonicity (health varies 0.0 -> 1.0)
    health_levels = np.linspace(0.0, 1.0, n, dtype=np.float32)
    ctx_health = make_neutral_context(n=n)
    ctx_health["health"] = health_levels

    # Health scales strength, speed, assim, percept, fecund, metab
    for trait in ["strength", "speed", "assim", "percept", "fecund", "metab"]:
        values = stack.effective(base, trait, ctx_health)
        diffs = np.diff(values)
        assert np.all(diffs > 0), f"Expected {trait} to strictly increase with health"

    # 3. Toxin exposure monotonicity (toxin varies 0.0 -> 5.0)
    toxin_levels = np.linspace(0.0, 5.0, n, dtype=np.float32)
    ctx_toxin = make_neutral_context(n=n)
    ctx_toxin["toxin_exposure"] = toxin_levels

    # Toxin lowers assim, learn, percept, fecund
    for trait in ["assim", "learn", "percept", "fecund"]:
        values = stack.effective(base, trait, ctx_toxin)
        diffs = np.diff(values)
        assert np.all(diffs < 0), f"Expected {trait} to strictly decrease with toxin"


def test_clipping():
    """Verify that effective multipliers are clipped to [0.1, 10.0]."""
    stack = ModifierStack()

    # Extreme low modifier: 0.001
    stack.add("low_trait", lambda ctx: np.full(3, 0.001, dtype=np.float32))
    base = np.array([100.0, 200.0, 300.0], dtype=np.float32)
    res_low = stack.effective(base, "low_trait", {})
    # Multiplier clipped to 0.1, so base * 0.1
    expected_low = base * 0.1
    np.testing.assert_allclose(res_low, expected_low, rtol=1e-5)

    # Extreme high modifier: 50.0
    stack.add("high_trait", lambda ctx: np.full(3, 50.0, dtype=np.float32))
    res_high = stack.effective(base, "high_trait", {})
    # Multiplier clipped to 10.0, so base * 10.0
    expected_high = base * 10.0
    np.testing.assert_allclose(res_high, expected_high, rtol=1e-5)

    # Product of multiple modest multipliers exceeding 10.0
    stack.add("compound_high", lambda ctx: np.full(3, 4.0, dtype=np.float32))
    stack.add("compound_high", lambda ctx: np.full(3, 4.0, dtype=np.float32))  # 4 * 4 = 16 -> clipped to 10.0
    res_compound = stack.effective(base, "compound_high", {})
    np.testing.assert_allclose(res_compound, base * 10.0, rtol=1e-5)

    # Product of multiple modest multipliers falling below 0.1
    stack.add("compound_low", lambda ctx: np.full(3, 0.2, dtype=np.float32))
    stack.add("compound_low", lambda ctx: np.full(3, 0.2, dtype=np.float32))  # 0.2 * 0.2 = 0.04 -> clipped to 0.1
    res_comp_low = stack.effective(base, "compound_low", {})
    np.testing.assert_allclose(res_comp_low, base * 0.1, rtol=1e-5)


def test_wear_accumulates_under_hunger_and_recovers():
    """Verify wear accumulator increases wear under hunger and decreases wear under recovery."""
    n = 5
    acc = WearAccumulator(n=n, recovery_rate=0.2)
    assert np.all(acc.wear == 0.0)

    # Hunger causes wear to accumulate
    acc.update(hunger=np.ones(n, dtype=np.float32), toxin=0.0, stress=0.0, dt=1.0)
    assert np.all(acc.wear > 0.0), "Wear should accumulate under hunger"
    wear_after_hunger = acc.wear.copy()

    # Further hunger accumulates more wear
    acc.update(hunger=np.ones(n, dtype=np.float32), toxin=0.0, stress=0.0, dt=1.0)
    assert np.all(acc.wear > wear_after_hunger), "Wear should increase further with additional hunger"

    # Good conditions (hunger=0, toxin=0, stress=0) cause recovery
    peak_wear = acc.wear.copy()
    acc.update(hunger=np.zeros(n, dtype=np.float32), toxin=0.0, stress=0.0, dt=1.0)
    assert np.all(acc.wear < peak_wear), "Wear should decrease (recover) under good conditions"

    # Also check toxin and stress accumulate wear
    wear_prev = acc.wear.copy()
    acc.update(hunger=0.0, toxin=np.ones(n, dtype=np.float32), stress=0.0, dt=1.0)
    assert np.all(acc.wear > wear_prev), "Wear should accumulate under toxin"

    wear_prev = acc.wear.copy()
    acc.update(hunger=0.0, toxin=0.0, stress=np.ones(n, dtype=np.float32), dt=1.0)
    assert np.all(acc.wear > wear_prev), "Wear should accumulate under stress"


def test_lifespan_multiplier_bounds():
    """Verify lifespan_multiplier bounds [0.4, 1.3] and recovery to max bonus."""
    n = 4
    acc = WearAccumulator(n=n, k=1.0, recovery_rate=0.2)

    # Neutral wear = 0.0 gives lifespan multiplier 1.0
    mult_initial = acc.lifespan_multiplier()
    np.testing.assert_allclose(mult_initial, np.ones(n), rtol=1e-5)

    # Severe stress / wear accumulation over prolonged period
    for _ in range(50):
        acc.update(hunger=1.0, toxin=1.0, stress=1.0, dt=1.0)

    mult_bad = acc.lifespan_multiplier()
    assert np.all(mult_bad >= 0.4), "Lifespan multiplier must not fall below 0.4"
    np.testing.assert_allclose(mult_bad, np.full(n, 0.4, dtype=np.float32), atol=1e-4)

    # Reset resets wear to 0
    acc.reset()
    assert np.all(acc.wear == 0.0)
    np.testing.assert_allclose(acc.lifespan_multiplier(), np.ones(n), rtol=1e-5)

    # Prolonged good conditions allow wear to recover to maximum lifespan bonus (up to 1.3)
    for _ in range(50):
        acc.update(hunger=0.0, toxin=0.0, stress=0.0, dt=1.0)

    mult_good = acc.lifespan_multiplier()
    assert np.all(mult_good <= 1.3), "Lifespan multiplier must not exceed 1.3"
    np.testing.assert_allclose(mult_good, np.full(n, 1.3, dtype=np.float32), atol=1e-4)


def test_vectorization_shapes():
    """Verify that calculations correctly handle arbitrary N-agent array shapes."""
    n = 250
    stack = default_stack()

    rng = np.random.default_rng(42)
    ctx = {
        "health": rng.uniform(0.1, 1.0, size=n).astype(np.float32),
        "energy": rng.uniform(0.1, 1.0, size=n).astype(np.float32),
        "hunger": rng.uniform(0.0, 1.0, size=n).astype(np.float32),
        "toxin_exposure": rng.uniform(0.0, 2.0, size=n).astype(np.float32),
        "age_frac": rng.uniform(0.0, 1.0, size=n).astype(np.float32),
        "skill": rng.uniform(0.0, 1.0, size=n).astype(np.float32),
        "matter_effect": rng.uniform(-1.0, 1.0, size=n).astype(np.float32),
    }

    base_array = rng.uniform(10.0, 100.0, size=n).astype(np.float32)

    # Vectorized effective calculation
    eff_speed = stack.effective(base_array, "speed", ctx)
    assert eff_speed.shape == (n,)
    assert eff_speed.dtype == np.float32

    # Scalar base broadcasting to shape (n,)
    eff_scalar = stack.effective(50.0, "strength", ctx)
    assert eff_scalar.shape == (n,)

    # Wear accumulator vectorization
    acc = WearAccumulator(n=n)
    acc.update(
        hunger=ctx["hunger"],
        toxin=ctx["toxin_exposure"],
        stress=ctx["matter_effect"],
        dt=1.0,
    )
    assert acc.wear.shape == (n,)

    life_mult = acc.lifespan_multiplier()
    assert life_mult.shape == (n,)
    assert np.all((life_mult >= 0.4) & (life_mult <= 1.3))

    # Partial reset via index array and boolean mask
    acc.reset([0, 5, 10])
    assert acc.wear[0] == 0.0
    assert acc.wear[5] == 0.0
    assert acc.wear[10] == 0.0

    mask = np.zeros(n, dtype=bool)
    mask[20:30] = True
    acc.reset(mask)
    assert np.all(acc.wear[20:30] == 0.0)


def test_modifier_stack_api_flexibility():
    """Verify various ways of adding modifiers to ModifierStack."""
    ctx = {"val": np.array([2.0, 3.0], dtype=np.float32)}

    # 1. add("trait", fn)
    s1 = ModifierStack()
    s1.add("custom", lambda c: c["val"])
    res1 = s1.effective(10.0, "custom", ctx)
    np.testing.assert_allclose(res1, [20.0, 30.0])

    # 2. add("trait", "name", fn)
    s2 = ModifierStack()
    s2.add("custom", "scale_mod", lambda c: c["val"])
    res2 = s2.effective(10.0, "custom", ctx)
    np.testing.assert_allclose(res2, [20.0, 30.0])

    # 3. add("name", fn, trait="custom")
    s3 = ModifierStack()
    s3.add("scale_mod", lambda c: c["val"], trait="custom")
    res3 = s3.effective(10.0, "custom", ctx)
    np.testing.assert_allclose(res3, [20.0, 30.0])

    # 4. Unregistered trait returns base
    res_unreg = s3.effective(np.array([5.0, 15.0], dtype=np.float32), "unregistered", ctx)
    np.testing.assert_allclose(res_unreg, [5.0, 15.0])

