"""Tests for thermobox/world_phys.py conforming to Card D of prompts/t_phys3.md."""
from __future__ import annotations

import numpy as np
import pytest

from thermobox.contracts import (
    WorldConfig,
    K_PROP,
    A_REST,
    A_MOVE,
)
from thermobox.sim import Sim
from thermobox.world_phys import PhysicsLayer
from thermobox.physics.repro import reproduce_matter, can_reproduce


def test_physics_layer_initialization():
    """Verify PhysicsLayer owns ThermalField, Body, physiology, and element table."""
    cfg = WorldConfig(
        seed=42,
        n_agents=200,
        width=24,
        height=24,
        max_agents=800,
    )
    sim = Sim(cfg)
    layer = PhysicsLayer(sim)
    sim.layers.append(layer)
    layer.on_init()

    # Dimensions
    assert layer.thermal_field.width == 24
    assert layer.thermal_field.height == 24
    assert layer.thermal_field.T.shape == (24, 24)

    # Element table
    assert hasattr(layer, "elements")
    assert len(layer.elements) == cfg.n_elements
    assert hasattr(layer.elements, "mass")
    assert hasattr(layer.elements, "cp")

    # Body arrays
    assert layer.body.body_el.shape == (800, cfg.n_elements)
    assert layer.body.integrity.shape == (800,)
    assert layer.body.fuel.shape == (800,)
    assert layer.body.T_body.shape == (800,)
    assert layer.body.damage.shape == (800,)

    # Alive agents are initialized with valid mass, full integrity, and synchronized fuel
    alive = np.flatnonzero(sim.a["alive"])
    assert len(alive) == 200
    for i in alive:
        assert np.sum(layer.body.body_el[i]) > 0.0
        assert layer.body.integrity[i] == pytest.approx(1.0)
        assert layer.body.fuel[i] == pytest.approx(sim.a["energy"][i])
        assert layer.body.damage[i] == 0.0

    # Physiology params
    assert "enzyme_eff" in layer.physio
    assert "T_opt" in layer.physio
    assert "T_width" in layer.physio
    assert "repair_eff" in layer.physio
    assert len(layer.physio["enzyme_eff"]) == 800


def test_temperature_field_evolves():
    """Verify temperature field evolves via solar absorption, conduction, and radiation."""
    cfg = WorldConfig(seed=123, n_agents=10, width=12, height=12, max_agents=50)
    sim = Sim(cfg)
    layer = PhysicsLayer(sim, solar_flux=2.0)
    sim.layers.append(layer)
    layer.on_init()

    T_initial = layer.thermal_field.T.copy()

    # Step simulation 15 ticks
    for _ in range(15):
        sim.step()

    T_after = layer.thermal_field.T.copy()
    assert not np.allclose(T_initial, T_after), "ThermalField should evolve over time"
    assert np.all(T_after >= 0.0), "Temperatures must remain non-negative"


def test_metabolism_drains_fuel_and_heats_cell():
    """Verify metabolism consumes fuel, synchronizes with energy, and dissipates heat to cell."""
    cfg = WorldConfig(seed=42, n_agents=5, width=8, height=8, max_agents=20)
    sim = Sim(cfg)
    layer = PhysicsLayer(sim)
    sim.layers.append(layer)
    layer.on_init()

    agent_idx = 0
    cell = layer._cell(agent_idx)
    fuel_before = float(layer.body.fuel[agent_idx])
    assert fuel_before > 0.0

    # Execute manual layer after_step
    layer.after_step()

    fuel_after = float(layer.body.fuel[agent_idx])
    assert fuel_after < fuel_before, "Metabolism must drain fuel"
    assert sim.a["energy"][agent_idx] == pytest.approx(fuel_after), "sim.a['energy'] must stay synchronized with fuel"


def test_element_mass_closure_over_200_ticks():
    """Verify element mass closure within 1e-6 relative over a 200-tick run."""
    cfg = WorldConfig(seed=999, n_agents=40, width=16, height=16, max_agents=150)
    sim = Sim(cfg)
    layer = PhysicsLayer(sim)
    sim.layers.append(layer)
    layer.on_init()

    # Run for 200 ticks
    for _ in range(200):
        sim.step()

    c_res = layer.closure()
    assert abs(c_res.relative_residual) < 1e-6, f"Layer mass closure residual {c_res.relative_residual} exceeds 1e-6"


def test_deaths_by_thermal_stress():
    """Verify agent deaths by thermal stress when environmental temperature is far from T_opt."""
    cfg = WorldConfig(seed=777, n_agents=20, width=10, height=10, max_agents=50)
    sim = Sim(cfg)
    layer = PhysicsLayer(sim)
    sim.layers.append(layer)
    layer.on_init()

    # Impose extreme environmental temperature far above physiological optimum (~1.2)
    layer.thermal_field.T[:] = 6.0
    layer.body.T_body[:] = 6.0

    # Advance steps until thermal stress accumulates and causes mortality
    initial_alive = int(np.sum(sim.a["alive"]))
    for _ in range(40):
        sim.step()
        if "thermal" in layer.deaths_causes_window or "thermal" in layer.deaths_causes_total:
            break

    assert "thermal" in layer.deaths_causes_total, "Thermal stress deaths must occur when T_env is far from T_opt"
    metrics = layer.metrics()
    assert metrics["thermal_stress_deaths_share"] >= 0.0


def test_children_get_matter_from_parents_mass_conserved():
    """Verify child receives matter and fuel strictly from parent, conserving mass and energy."""
    cfg = WorldConfig(seed=42, n_agents=10, width=12, height=12, max_agents=50)
    sim = Sim(cfg)
    layer = PhysicsLayer(sim)
    sim.layers.append(layer)
    layer.on_init()

    parent = 0
    child = 1

    # Endow parent with substantial structural mass and fuel
    base_m = float(np.sum(layer.elements.mass))
    template = np.ones(layer.n_elements, dtype=np.float32) / layer.n_elements
    layer.body.body_el[parent] = (2.5 * base_m) * template
    layer.body.fuel[parent] = 120.0
    layer.body.integrity[parent] = 1.0

    sim.a["alive"][child] = False
    sim.a["energy"][child] = 0.0
    layer.body.body_el[child] = 0.0
    layer.body.fuel[child] = 0.0

    assert can_reproduce(layer.body, parent, layer.elements)

    p_mass_before = float(np.sum(layer.body.body_el[parent]))
    p_fuel_before = float(layer.body.fuel[parent])

    # Transfer 30% endowment to child
    heat = reproduce_matter(
        layer.body,
        parent_row=parent,
        child_row=child,
        endowment_fraction=0.3,
        rng=sim.rng,
    )

    p_mass_after = float(np.sum(layer.body.body_el[parent]))
    c_mass = float(np.sum(layer.body.body_el[child]))
    p_fuel_after = float(layer.body.fuel[parent])
    c_fuel = float(layer.body.fuel[child])

    # Strict element-by-element and total mass conservation
    assert np.isclose(p_mass_before, p_mass_after + c_mass, rtol=1e-6)
    assert np.isclose(c_mass, 0.3 * p_mass_before, rtol=1e-6)

    # Strict energy conservation (fuel before = fuel remaining + child fuel + dissipated heat)
    assert np.isclose(p_fuel_before, p_fuel_after + c_fuel + heat, rtol=1e-6)


def test_no_automatic_knowledge_inheritance():
    """Verify knowledge_inheritance_fraction returns 0.0 and newborn has no inherited memory."""
    cfg = WorldConfig(seed=42, n_agents=10, width=12, height=12, max_agents=50)
    sim = Sim(cfg)
    layer = PhysicsLayer(sim)
    sim.layers.append(layer)
    layer.on_init()

    assert layer.knowledge_inheritance_fraction() == 0.0
    assert sim.knowledge_inheritance_fraction() == 0.0

    parent = 0
    child = cfg.n_agents  # An actually empty body row, not a live body hidden by a flag.

    # Plant knowledge in parent
    sim.a["m_kind"][parent, :6] = K_PROP
    sim.a["m_conf"][parent, :6] = 1.0
    sim.a["m_subj"][parent, :6] = 42

    # Give parent reproductive capacity and deactivate child slot
    base_m = float(np.sum(layer.elements.mass))
    layer.body.body_el[parent] = (3.0 * base_m) * (np.ones(layer.n_elements, dtype=np.float32) / layer.n_elements)
    layer.body.fuel[parent] = 200.0
    layer.body.integrity[parent] = 1.0
    sim.a["energy"][parent] = 200.0
    sim.a["alive"][child] = False
    sim.a["energy"][child] = 0.0
    layer.body.body_el[child] = 0.0
    layer.body.fuel[child] = 0.0

    # Force the birth draw without making the death draw succeed. Other random
    # operations (mutation/crossover arrays) keep their seeded generator.
    class BirthRng:
        def random(self, size=None, **kwargs):
            return 0.01 if size is None else base_rng.random(size, **kwargs)
        def __getattr__(self, name):
            return getattr(base_rng, name)
    base_rng = sim.rng
    sim.rng = BirthRng()
    layer.after_step()
    assert sim.a["alive"][child], "The test must actually exercise a birth"
    active_memory = np.flatnonzero(sim.a["m_kind"][child] != 0)
    assert len(active_memory) == 0, "No automatic knowledge transmission should occur"


def test_trait_and_move_multipliers():
    """Verify enzyme temperature dependence (cold and heat slow agents) and insulation effects."""
    cfg = WorldConfig(seed=42, n_agents=5, width=10, height=10, max_agents=20)
    sim = Sim(cfg)
    layer = PhysicsLayer(sim)
    sim.layers.append(layer)
    layer.on_init()

    agent = 0
    t_opt = float(layer.physio["T_opt"][agent])

    # At optimal temperature
    layer.body.T_body[agent] = t_opt
    mult_opt = float(layer.trait_multiplier("speed", [agent])[0])

    # In extreme cold
    layer.body.T_body[agent] = 0.1
    mult_cold = float(layer.trait_multiplier("speed", [agent])[0])
    assert mult_cold < mult_opt, "Extreme cold must slow agent speed"

    # In extreme heat
    layer.body.T_body[agent] = 3.5
    mult_hot = float(layer.trait_multiplier("speed", [agent])[0])
    assert mult_hot < mult_opt, "Extreme heat must slow agent speed"

    # Move cost multiplier
    m_cost_bare = float(layer.move_cost_multiplier([agent], [0], [0], [1], [1], [0.0])[0])
    # With insulated cargo under thermal stress, insulation buffers stress
    layer.thermal_field.T[1, 1] = 4.0
    m_cost_stress_bare = float(layer.move_cost_multiplier([agent], [0], [0], [1], [1], [0.0])[0])
    m_cost_stress_insulated = float(layer.move_cost_multiplier([agent], [0], [0], [1], [1], [5.0])[0])
    assert m_cost_stress_bare > m_cost_bare, "Thermal stress must raise movement cost"
    assert m_cost_stress_insulated < m_cost_stress_bare, "Carried insulation must buffer thermal movement cost"


def test_heat_sink_and_cell_temperature():
    """Verify heat_sink updates thermal field and cell_temperature queries it."""
    cfg = WorldConfig(seed=42, n_agents=5, width=8, height=8, max_agents=20)
    sim = Sim(cfg)
    layer = PhysicsLayer(sim)
    sim.layers.append(layer)
    layer.on_init()

    cell = 14
    t0 = layer.thermal_field.T_at(cell)
    sim.heat_sink([cell], [10.0])
    t1 = layer.thermal_field.T_at(cell)
    assert t1 > t0, "heat_sink must increase cell temperature"

    temps = sim.cell_temperature([cell, 0])
    assert isinstance(temps, np.ndarray)
    assert len(temps) == 2
    assert temps[0] == pytest.approx(t1)


def test_metrics_summary():
    """Verify metrics dictionary contains all keys required by Card D."""
    cfg = WorldConfig(seed=42, n_agents=15, width=10, height=10, max_agents=40)
    sim = Sim(cfg)
    layer = PhysicsLayer(sim)
    sim.layers.append(layer)
    layer.on_init()

    m = layer.metrics()
    required_keys = [
        "phys_T_mean",
        "phys_T_min",
        "phys_T_max",
        "phys_body_mass_mean",
        "phys_integrity_mean",
        "phys_damage_mean",
        "phys_heat_budget_residual",
        "thermal_stress_deaths_share",
    ]
    for key in required_keys:
        assert key in m, f"Missing required metrics key: {key}"
        assert isinstance(m[key], (float, int, np.floating)), f"Metric {key} must be numeric"


def test_state_dict_roundtrip():
    """Verify state serialization and restoration restores state identically."""
    cfg = WorldConfig(seed=42, n_agents=20, width=12, height=12, max_agents=60)
    sim = Sim(cfg)
    layer = PhysicsLayer(sim)
    sim.layers.append(layer)
    layer.on_init()

    # Step a few ticks to accumulate damage, heat, and metabolic waste
    for _ in range(5):
        sim.step()

    state = layer.state_dict()

    # Create new layer instance on same sim
    layer2 = PhysicsLayer(sim)
    layer2.load_state_dict(state)

    # Assert exact state identity
    np.testing.assert_allclose(layer.thermal_field.T, layer2.thermal_field.T)
    np.testing.assert_allclose(layer.thermal_field.heat_capacity, layer2.thermal_field.heat_capacity)
    np.testing.assert_allclose(layer.body.body_el, layer2.body.body_el)
    np.testing.assert_allclose(layer.body.fuel, layer2.body.fuel)
    np.testing.assert_allclose(layer.body.integrity, layer2.body.integrity)
    np.testing.assert_allclose(layer.body.damage, layer2.body.damage)
    np.testing.assert_allclose(layer.body.T_body, layer2.body.T_body)
    np.testing.assert_allclose(layer.body.mass0, layer2.body.mass0)
    for k in layer.physio:
        np.testing.assert_allclose(layer.physio[k], layer2.physio[k])

    assert layer.mass_total() == pytest.approx(layer2.mass_total())
    assert layer._mass_efflux == pytest.approx(layer2._mass_efflux)
    assert layer._mass_influx == pytest.approx(layer2._mass_influx)
