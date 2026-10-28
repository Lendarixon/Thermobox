"""Tests for GeographyLayer."""
from __future__ import annotations

import sys
from pathlib import Path
import numpy as np
import pytest

# Ensure local workspace is first in sys.path and thermobox.__path__
_ws = Path(__file__).resolve().parent.parent
if str(_ws) not in sys.path:
    sys.path.insert(0, str(_ws))

import thermobox
_local_tb = str(_ws / "thermobox")
if _local_tb not in thermobox.__path__:
    thermobox.__path__.insert(0, _local_tb)

# Also extend thermobox.__path__ with canonical Thermobox if present
_canon = Path("C:/Users/ninja/Desktop/Thermobox")
if _canon.exists():
    if str(_canon) not in sys.path:
        sys.path.append(str(_canon))
    _tb_dir = str(_canon / "thermobox")
    if _tb_dir not in thermobox.__path__:
        thermobox.__path__.append(_tb_dir)

from thermobox.contracts import WorldConfig
from thermobox.layers import Layer
from thermobox.sim import Sim
from thermobox.world_geo import GeographyLayer
from thermobox.terrain import BIOME_OCEAN


def test_cap_zero_on_ocean_and_no_agent_on_water():
    """Verify on_init sets ocean cap/stock to zero and moves agents to land."""
    cfg = WorldConfig(
        n_agents=150,
        width=24,
        height=24,
        max_agents=500,
        geography=False,
        modifiers=False,
        matter_effects=False,
        info_channels=False,
        sexes=False,
        discovery_metrics=False,
    )
    sim = Sim(cfg)
    layer = GeographyLayer(sim)
    assert isinstance(layer, Layer)
    layer.on_init()

    # Check terrain arrays exist
    assert "elevation" in layer.terrain
    assert "water" in layer.terrain
    assert "roughness" in layer.terrain

    water = layer.terrain["water"]
    ocean_flat = water.ravel()

    # Cap and stock must be zero on ocean cells
    assert np.all(sim.eco.cap[ocean_flat, :] == 0.0)
    assert np.all(sim.eco.stock[ocean_flat, :] == 0.0)

    # Invariants on land cells: 0 <= stock <= cap
    assert np.all(sim.eco.stock >= 0.0)
    assert np.all(sim.eco.stock <= sim.eco.cap + 1e-6)

    # No living agent should stand on water
    alive = sim.a["alive"]
    assert np.sum(alive) == 150
    ax = sim.a["x"][alive]
    ay = sim.a["y"][alive]
    assert not np.any(water[ay, ax])


def test_passable_and_cost_behavior():
    """Verify passable is false on deep water, and movement costs reflect terrain & load."""
    cfg = WorldConfig(
        n_agents=150,
        width=24,
        height=24,
        max_agents=500,
        geography=False,
    )
    sim = Sim(cfg)
    layer = GeographyLayer(sim)
    layer.on_init()

    water = layer.terrain["water"]
    deep_water = layer._deep_water

    # Deep water cells must not be passable
    if np.any(deep_water):
        dy, dx = np.nonzero(deep_water)
        deep_passable = layer.passable(dx, dy)
        assert not np.any(deep_passable)

        # Movement to deep water must cost inf
        inf_cost = layer.move_cost_multiplier([0], [dx[0]], [dy[0]], [dx[0]], [dy[0]], [0.0])
        # Same cell with inf check or 1-step move to deep water
        if dx[0] + 1 < cfg.width:
            cost_to_deep = layer.move_cost_multiplier([0], [dx[0] + 1], [dy[0]], [dx[0]], [dy[0]], [0.0])
            assert np.isinf(cost_to_deep[0])

    # Land cells must be passable
    land_y, land_x = np.nonzero(~water)
    assert len(land_y) > 0
    land_passable = layer.passable(land_x[:10], land_y[:10])
    assert np.all(land_passable)

    # Test load penalty: heavier load costs more on rough ground
    roughness = layer.terrain["roughness"]
    found_load = False
    moves_by_roughness = []
    for i in range(len(land_x)):
        x0, y0 = int(land_x[i]), int(land_y[i])
        for ddx, ddy in ((1, 0), (0, 1), (-1, 0), (0, -1)):
            x1, y1 = x0 + ddx, y0 + ddy
            if 0 <= x1 < cfg.width and 0 <= y1 < cfg.height and not water[y1, x1]:
                cost_no_load = layer.move_cost_multiplier([0], [x0], [y0], [x1], [y1], [0.0])[0]
                cost_heavy = layer.move_cost_multiplier([0], [x0], [y0], [x1], [y1], [15.0])[0]
                assert cost_heavy > cost_no_load
                found_load = True
                avg_r = 0.5 * (roughness[y0, x0] + roughness[y1, x1])
                moves_by_roughness.append((avg_r, (x0, y0, x1, y1), cost_no_load))
                break
        if found_load and len(moves_by_roughness) >= 20:
            break
    assert found_load

    # Verify that rougher terrain costs more for 1-step moves (without river/coast confounding)
    moves_by_roughness.sort(key=lambda item: item[0])
    lowest_r_move = moves_by_roughness[0]
    highest_r_move = moves_by_roughness[-1]
    if highest_r_move[0] > lowest_r_move[0] * 1.5:
        # Move on rough ground should cost more than move on smooth ground
        c_low = layer.move_cost_multiplier([0], [lowest_r_move[1][0]], [lowest_r_move[1][1]],
                                           [lowest_r_move[1][2]], [lowest_r_move[1][3]], [0.0])[0]
        c_high = layer.move_cost_multiplier([0], [highest_r_move[1][0]], [highest_r_move[1][1]],
                                            [highest_r_move[1][2]], [highest_r_move[1][3]], [0.0])[0]
        assert c_high > c_low


def test_determinism_same_seed():
    """Verify determinism: identical seeds yield identical terrain and sim state."""
    cfg1 = WorldConfig(seed=123, n_agents=150, width=24, height=24, max_agents=500, geography=False)
    sim1 = Sim(cfg1)
    layer1 = GeographyLayer(sim1)
    layer1.on_init()

    cfg2 = WorldConfig(seed=123, n_agents=150, width=24, height=24, max_agents=500, geography=False)
    sim2 = Sim(cfg2)
    layer2 = GeographyLayer(sim2)
    layer2.on_init()

    for k in layer1.terrain:
        assert np.array_equal(layer1.terrain[k], layer2.terrain[k])

    assert np.array_equal(sim1.eco.cap, sim2.eco.cap)
    assert np.array_equal(sim1.eco.stock, sim2.eco.stock)
    assert np.array_equal(sim1.a["x"], sim2.a["x"])
    assert np.array_equal(sim1.a["y"], sim2.a["y"])


def test_state_roundtrip_and_metrics():
    """Verify state_dict save/load roundtrip and metrics formatting."""
    cfg = WorldConfig(n_agents=150, width=24, height=24, max_agents=500, geography=False)
    sim = Sim(cfg)
    layer = GeographyLayer(sim)
    layer.on_init()

    metrics = layer.metrics()
    assert "geo_land_fraction" in metrics
    assert "geo_mean_roughness" in metrics
    assert 0.0 < metrics["geo_land_fraction"] < 1.0
    assert metrics["geo_mean_roughness"] > 0.0

    state = layer.state_dict()
    assert "terrain" in state

    # Fresh layer restoring from state
    sim2 = Sim(cfg)
    layer2 = GeographyLayer(sim2)
    layer2.load_state_dict(state)

    for k in layer.terrain:
        assert np.array_equal(layer.terrain[k], layer2.terrain[k])

    assert np.array_equal(layer._deep_water, layer2._deep_water)
    assert layer.metrics() == layer2.metrics()


def test_mass_drift_under_thirty_steps():
    """Verify Sim.ledger() mass drift remains < 1e-3 after 30 steps with layer hooks."""
    cfg = WorldConfig(
        n_agents=150,
        width=24,
        height=24,
        max_agents=500,
        geography=False,
    )
    sim = Sim(cfg)
    layer = GeographyLayer(sim)
    layer.on_init()

    # Initial ledger check right after on_init
    l0 = sim.ledger()
    assert abs(l0["mass_drift"]) < 1e-3

    # Run 30 steps manually calling layer hooks
    for _ in range(30):
        layer.before_step()
        sim.step()
        layer.after_step()

    l30 = sim.ledger()
    assert abs(l30["mass_drift"]) < 1e-3
    assert l30["mass_total"] > 0.0
