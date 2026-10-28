"""Independent, closed-reservoir accounting; no residual defined as work."""
import numpy as np
import pytest

from thermobox.physics.body import init_body, new_body, ingest, metabolize
from thermobox.physics.elements import generate_elements
from thermobox.physics.repro import reproduce_matter, death_decay
from thermobox.physics.thermo import ThermalField, body_heat_exchange
from thermobox.physics.metrics import energy_budget


def test_body_cell_waste_closure_1000_steps():
    el = generate_elements(8, 17)
    body = init_body(2, 8)
    new_body(body, 0, el, 100.0, np.ones(8), fuel0=20.0, T_body=1.0)
    cell = np.full(8, 1000.0, dtype=np.float64)
    waste = np.zeros(8, dtype=np.float64)
    field = ThermalField(1, 1, sigma=0.0, k_cond=0.0)
    field.heat_capacity[:] = float(np.dot(cell, el.cp))
    cell_fuel, waste_fuel, work = 1000.0, 0.0, 0.0
    initial_mass = body.body_el.sum(axis=0, dtype=np.float64) + cell + waste

    def sensible():
        return float(np.sum(body.body_el.astype(np.float64) * el.cp * body.T_body[:, None]))

    def stored():
        return (float(body.fuel.sum(dtype=np.float64)) + cell_fuel + waste_fuel
                + float(np.sum(field.T * field.heat_capacity)) + sensible())

    initial_energy = stored()
    for tick in range(1000):
        if tick % 3 == 0:
            food = np.full(8, 0.02, dtype=np.float32)
            incoming_heat = float(np.dot(food, el.cp)) * float(body.T_body[0])
            cell -= food
            cell_fuel -= 0.3
            rejected = ingest(body, 0, food, 0.3, 0.8, capacity=110.0)
            waste += rejected
            waste_fuel += rejected.fuel
            rejected_heat = float(np.dot(rejected, el.cp)) * float(body.T_body[0])
            field.add_heat(0, -incoming_heat + rejected_heat + rejected.heat)
        rows = [0, 1] if tick >= 500 else [0]
        result = metabolize(body, rows, T_env=field.T_at(0), dt=0.02,
                            el=el, k0=0.002, heat_exchange_k=0.1,
                            dissipation_fraction=0.3)
        assert not np.any(result.starved_mask)
        assert np.sum(result.catabolic_energy) == 0.0
        waste += result.waste_el.sum(axis=0)
        work += float(np.sum(result.useful_work))
        field.add_heat(0, float(np.sum(result.heat + result.exchange_heat + result.waste_heat)))
        if tick == 499:
            field.add_heat(0, reproduce_matter(body, 0, 1, 0.25))
        cap = float(np.dot(cell + waste, el.cp))
        field.step(0.02, 0.0, matter_heat_capacity=cap)
        current_mass = body.body_el.sum(axis=0, dtype=np.float64) + cell + waste
        np.testing.assert_allclose(current_mass, initial_mass, rtol=1e-6, atol=1e-5)
        assert stored() + work == pytest.approx(initial_energy, rel=0.0, abs=0.02)

    # Death has no implicit sink for either chemical or sensible heat.
    for row in (0, 1):
        body_heat = float(np.dot(body.body_el[row], el.cp)) * float(body.T_body[row])
        dead_matter, dead_fuel = death_decay(body, row, el)
        waste += dead_matter
        field.add_heat(0, dead_fuel + body_heat)
    np.testing.assert_allclose(cell + waste, initial_mass, rtol=1e-6, atol=1e-5)
    assert stored() + work == pytest.approx(initial_energy, rel=0.0, abs=0.02)


@pytest.mark.parametrize("fuel", [0.0, 0.01, 100.0])
def test_catabolism_and_work_have_independent_energy_ledger(fuel):
    el = generate_elements(8, 3)
    body = init_body(1, 8)
    new_body(body, 0, el, 10.0, np.ones(8), fuel0=fuel)
    before = float(body.fuel[0])
    result = metabolize(body, 0, el=el, k0=0.4, heat_exchange_k=0.0)
    assert before + result.catabolic_energy == pytest.approx(
        float(body.fuel[0]) + result.heat + result.useful_work, rel=2e-5, abs=2e-6)
    assert result.heat >= 0.0


def test_full_body_rejects_food_energy_as_waste():
    body = init_body(1, 8)
    body.body_el[0] = 1.0
    waste = ingest(body, 0, np.ones(8), 10.0, 0.9, capacity=8.0)
    assert body.fuel[0] == 0.0
    assert waste.heat == 0.0
    assert waste.fuel == 10.0
    np.testing.assert_array_equal(waste, np.ones(8))


@pytest.mark.parametrize("child", [0, 1])
def test_reproduction_cannot_overwrite_matter(child):
    body = init_body(2, 8)
    body.body_el[:] = 1.0
    body.fuel[:] = 10.0
    before = {key: value.copy() for key, value in body.items() if isinstance(value, np.ndarray)}
    with pytest.raises(ValueError):
        reproduce_matter(body, 0, child, 0.3)
    for key, value in before.items():
        np.testing.assert_array_equal(body[key], value)


@pytest.mark.parametrize("sigma", [0.0, 1.0])
def test_large_step_heterogeneous_conduction_cannot_create_heat(sigma):
    field = ThermalField(3, 3, sigma=sigma, k_cond=1000.0)
    field.T[:] = 0.0
    field.T[1, 1] = 100.0
    field.heat_capacity[:] = 1000.0
    field.heat_capacity[1, 1] = 0.01
    before = float(np.sum(field.T * field.heat_capacity))
    budget = field.step(100.0, 0.0)
    after = float(np.sum(field.T * field.heat_capacity))
    assert np.all(field.T >= 0.0)
    assert after - before == pytest.approx(budget["heat_in"] - budget["heat_out"], abs=1e-10)


def test_capacity_change_is_not_an_energy_source():
    field = ThermalField(1, 1, sigma=0.0, k_cond=0.0)
    field.T[:] = 2.0
    budget = field.step(1.0, 0.0, matter_heat_capacity=10.0)
    assert field.T_at(0) == pytest.approx(0.2)
    assert float(np.sum(field.T * field.heat_capacity)) == pytest.approx(2.0)
    assert budget["heat_in"] == budget["heat_out"] == 0.0


def test_energy_budget_includes_initial_stock_and_exported_work():
    # Initial 100, solar 20, radiation 5, work 10 -> final 105.
    result = energy_budget(40.0, 65.0, 20.0, 5.0, 0.0,
                           initial_energy=100.0, work_out=10.0)
    assert result.residual == 0.0
    # Burning fuel internally is a transfer; adding it again creates a deficit.
    assert energy_budget(40.0, 65.0, 20.0, 5.0, 10.0,
                         initial_energy=100.0, work_out=10.0).residual == -10.0


def test_finite_cell_cannot_supply_unlimited_heat_to_body():
    tb, te, cb, ce = 0.1, 10.0, 100.0, 0.01
    new_tb, q = body_heat_exchange(tb, te, cb, 100.0, 10.0, env_heat_capacity=ce)
    new_te = te + q / ce
    assert tb <= new_tb <= new_te + 1e-5 <= te + 1e-5
    assert cb * new_tb + ce * new_te == pytest.approx(cb * tb + ce * te, abs=1e-10)
