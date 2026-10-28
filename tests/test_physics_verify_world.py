"""Independent global ledgers for manually attached Card D layer."""
import numpy as np
import pytest

from thermobox.contracts import WorldConfig
from thermobox.sim import Sim
from thermobox.world_phys import PhysicsLayer


def world():
    sim = Sim(WorldConfig(seed=1, width=8, height=8, n_agents=4, max_agents=8))
    layer = PhysicsLayer(sim)
    sim.layers.append(layer)
    layer.on_init()
    return sim, layer


def test_death_returns_mass_not_atom_counts_and_does_not_double_charge_fuel():
    sim, layer = world()
    before = sim._mass_total()
    heat_before = sim.energy_heat
    fuel = float(sim.a["energy"][0])
    sim.kill(0, "verify")
    assert sim._mass_total() == pytest.approx(before, rel=1e-7)
    assert sim.energy_heat - heat_before == pytest.approx(fuel, abs=1e-5)
    assert np.all(layer.body.body_el[0] == 0.0)


def test_manual_layer_global_mass_closure_200_ticks():
    sim, layer = world()
    before, influx_before = sim._mass_total(), sim.eco.influx_total
    for _ in range(200):
        sim.step()
        expected = before + sim.eco.influx_total - influx_before
        assert sim._mass_total() == pytest.approx(expected, rel=1e-6)


def test_checkpoint_preserves_accounting_boundary_and_pending_heat():
    sim, layer = world()
    layer.heat_sink([0], [3.0])
    layer.previous_energy[0] += 0.25
    layer.solar_flux = 2.0
    restored = PhysicsLayer(sim)
    restored.load_state_dict(layer.state_dict())
    assert restored.metrics() == layer.metrics()
    assert restored.thermal_field._pending_reaction_heat == 3.0
    assert restored.solar_flux == 2.0
    np.testing.assert_array_equal(restored.previous_energy, layer.previous_energy)


def test_metrics_reads_do_not_consume_death_history():
    _, layer = world()
    layer.deaths_causes_total[:] = ["thermal", "age"]
    assert layer.metrics() == layer.metrics()
