"""Adversarial sweeps, indexing and deterministic-input contracts."""
import inspect
import numpy as np
import pytest

from thermobox.physics import body, damage, props, thermo, thermal_decide
from thermobox.physics.elements import generate_elements
from thermobox.contracts import P_THRESHOLD


def test_temperature_sweeps():
    el = generate_elements(8, 11)
    temperatures = np.geomspace(0.2, 20.0, 100)
    rates = thermo.arrhenius(1.0, temperatures)
    assert np.all(np.diff(rates) > 0)
    assert np.all(np.diff(thermo.gibbs(2.0, 1.0, temperatures)) < 0)
    stabilities = [props.stability(el, (1, 2), ((0, 1, 1),), T=t) for t in temperatures]
    assert np.all(np.diff(stabilities) < 0)
    phase = [props.derive_properties(el, (1, 2), ((0, 1, 1),), T=t)[P_THRESHOLD] for t in temperatures]
    # Saturation can round adjacent phase values equal in float32.
    assert np.all(np.diff(phase) >= 0)
    bodies = body.init_body(len(temperatures), 8)
    body.new_body(bodies, np.arange(len(temperatures)), el, 10.0,
                  np.ones(8), fuel0=10.0, T_body=temperatures)
    result = body.metabolize(bodies, el=el, dt=0.1, heat_exchange_k=0.0)
    assert np.all(np.diff(result.heat) > 0)


def test_arrhenius_prefactors_broadcast():
    np.testing.assert_allclose(thermo.arrhenius(1.0, 2.0, A=np.array([1.0, 2.0])),
                               np.exp(-0.5) * np.array([1.0, 2.0]), rtol=1e-6)
    assert thermo.entropy_change(1, 2, 1) == pytest.approx(np.log(2.0))


def test_damage_full_permutation_uses_agent_rows():
    d = np.zeros(3, dtype=np.float32)
    damage.accumulate(d, [2, 0, 1], 1.0, T_body=1.0, T_opt=1.0,
                      T_width=1.0, toxic_load=np.array([1.0, 2.0, 4.0]),
                      metabolic_rate=0.0, repair_eff=0.0)
    np.testing.assert_allclose(d, damage.K_TOXIC * np.array([1.0, 2.0, 4.0]))


def test_zero_time_cannot_buy_repair():
    d = np.array([2.0], dtype=np.float32)
    result = damage.accumulate(d, None, 0.0, 1.0, 1.0, 0.2, 0.0, 1.0,
                               1.0, available_energy=100.0)
    assert d[0] == 2.0
    assert np.all(result.repair_cost == 0.0)
    assert np.all(result.heat == 0.0)


def test_ageing_has_no_age_or_calendar_input():
    assert "age" not in inspect.signature(damage.accumulate).parameters
    assert "age" not in inspect.signature(damage.death_probability).parameters
    d = np.zeros(2, dtype=np.float32)
    for _ in range(1000):
        result = damage.accumulate(d, None, 1.0, [1.0, 2.0], 1.0, 0.3,
                                   0.0, 1.0, 0.9, available_energy=1.0)
        assert np.all(result.repair_cost <= 1.0)
    assert d[1] > d[0] > 0.0
    assert damage.death_probability(d[1]) > damage.death_probability(d[0]) > 0.0


def test_stochastic_functions_require_rng_when_needed():
    with pytest.raises(ValueError, match="Generator"):
        damage.draw_deaths(0.5)
    with pytest.raises(ValueError, match="seed"):
        thermal_decide.perceive_temperature(1.0, percept=0.2)
    first = damage.draw_deaths(np.full(100, 0.5), np.random.default_rng(17))
    second = damage.draw_deaths(np.full(100, 0.5), np.random.default_rng(17))
    np.testing.assert_array_equal(first, second)


def test_array_field_is_not_transposed_and_batch_units_are_explicit():
    grid = np.arange(6, dtype=np.float32).reshape(2, 3)
    actual = thermal_decide.perceive_temperature(grid, cells=np.arange(6), percept=1.0)
    np.testing.assert_array_equal(actual, grid.ravel())
    normalize = thermal_decide._normalize_percept
    assert normalize(4, "gene") == normalize([4, 255], "gene")[0]
    assert normalize(4, "trait") == normalize([4, 5], "trait")[0]
    with pytest.raises(ValueError):
        normalize(255)


def test_body_boolean_mask_updates_only_selected_rows():
    el = generate_elements(8, 1)
    b = body.init_body(3, 8)
    mask = np.array([True, False, True])
    body.new_body(b, mask, el, 10.0, np.ones(8), fuel0=10.0)
    assert b.body_el[1].sum() == 0.0
    result = body.metabolize(b, mask, el=el, heat_exchange_k=0.0)
    assert result.heat.shape == (2,)
    assert b.fuel[1] == 0.0
    assert b.fuel[0] == b.fuel[2] < 10.0


def test_repair_improvement_really_increases_metabolic_maintenance():
    el = generate_elements(8, 3)
    b = body.init_body(2, 8)
    body.new_body(b, [0, 1], el, 10.0, np.ones(8), fuel0=10.0)
    result = body.metabolize(b, el=el, heat_exchange_k=0.0,
                             phys={"enzyme_eff": np.ones(2), "repair_eff": np.array([0.1, 0.9])})
    assert result.heat[1] > result.heat[0]


def test_toxicity_and_derived_properties_never_request_randomness(monkeypatch):
    el = generate_elements(8, 3)
    def forbidden(*args, **kwargs):
        raise AssertionError("physical truth requested randomness")
    monkeypatch.setattr(np.random, "default_rng", forbidden)
    for composition in ({0: 1.0}, {7: 1.0}):
        props.derive_properties(el, (1, 2), ((0, 1, 1),), body_composition=composition)


def test_toxicity_has_mass_units_and_changes_for_two_foreign_bodies():
    el = generate_elements(8, 5)
    # Equal atom counts do not imply equal mass fractions.
    atoms, bonds = (0, 7), ((0, 1, 1),)
    mass_fractions = {0: float(el.mass[0]), 7: float(el.mass[7])}
    assert props.toxicity_against(mass_fractions, atoms, bonds, el) == 0.0
    assert props.toxicity_against({0: 0.5, 7: 0.5}, atoms, bonds, el) > 0.0
    scores = [props.toxicity_against({e: 1.0}, (3,), (), el) for e in (0, 4)]
    assert scores[0] != scores[1]
