"""Tests for thermobox/planet.py and thermobox/world_planet.py."""
from __future__ import annotations

import sys
import time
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

from thermobox.contracts import WorldConfig
from thermobox.layers import Layer
from thermobox.sim import Sim
from thermobox.planet import (
    generate_earth_like,
    neighbors,
    founder_cells as planet_founder_cells,
    BIOME_OCEAN,
    BIOME_ICE,
    BIOME_DESERT,
    BIOME_MOUNTAIN,
    BIOME_GRASSLAND,
    BIOME_FOREST,
    BIOME_TUNDRA,
    BIOME_TAIGA,
    BIOME_TROPICS,
)
from thermobox.world_planet import PlanetLayer, make_layer, founder_cells


def test_generation_time_360x180():
    """Verify generate_earth_like completes well under 20s at 360x180 resolution."""
    t0 = time.time()
    t = generate_earth_like(width=360, height=180, n_elements=10, rng=42)
    duration = time.time() - t0
    assert duration < 20.0, f"Generation took {duration:.2f}s, expected < 20s"

    expected_keys = [
        "elevation",
        "water",
        "river",
        "coast",
        "temperature",
        "moisture",
        "biome",
        "roughness",
        "mineral",
        "area",
        "capacity",
        "solar",
    ]
    for key in expected_keys:
        assert key in t, f"Missing key {key} in returned planet dict"
        if key == "mineral":
            assert t[key].shape == (180, 360, 10)
        else:
            assert t[key].shape == (180, 360)


def test_land_fraction_range():
    """Verify planetary land fraction is strictly between 0.2 and 0.4 (~29% land)."""
    for seed in [1, 2, 42, 100, 2026]:
        t = generate_earth_like(width=180, height=90, n_elements=10, rng=seed)
        water = t["water"]
        land_frac = float(np.mean(~water))
        assert 0.20 <= land_frac <= 0.40, (
            f"Seed {seed} produced land fraction {land_frac:.3f}, expected between 0.2 and 0.4"
        )


def test_polar_caps_low_capacity():
    """Verify polar caps (|lat| > 70 deg) have low carrying capacity compared to temperate/tropical land."""
    t = generate_earth_like(width=360, height=180, n_elements=10, rng=42)
    capacity = t["capacity"]
    water = t["water"]
    h, w = capacity.shape

    lat_deg = np.linspace(90.0, -90.0, h, dtype=np.float32)
    polar_rows = np.abs(lat_deg) > 70.0
    temperate_rows = (np.abs(lat_deg) >= 15.0) & (np.abs(lat_deg) <= 55.0)

    polar_capacity = capacity[polar_rows, :]
    temperate_land_capacity = capacity[temperate_rows, :][~water[temperate_rows, :]]

    # Mean capacity in polar caps must be very low (< 0.1)
    assert np.mean(polar_capacity) < 0.10, f"Polar mean capacity too high: {np.mean(polar_capacity)}"
    # Maximum capacity in polar caps should be low (< 0.2)
    assert np.max(polar_capacity) < 0.20, f"Polar max capacity too high: {np.max(polar_capacity)}"

    # Temperate land should have significantly higher capacity than polar caps
    assert np.mean(temperate_land_capacity) > 5.0 * np.mean(polar_capacity)


def test_rivers_end_at_water():
    """Steepest-descent river flow paths on land terminate at water (ocean or lake)."""
    for seed in [1, 5, 42, 123]:
        t = generate_earth_like(width=180, height=90, n_elements=10, rng=seed)
        h, w = t["elevation"].shape
        elev = t["elevation"]
        water = t["water"]
        river = t["river"]

        # Sample land cells with established river flow
        river_cells = np.argwhere((river > 0.05) & ~water)
        assert len(river_cells) > 0, f"No river cells found for seed {seed}"

        for y, x in river_cells:
            cy, cx = int(y), int(x)
            steps = 0
            visited = set()

            while not water[cy, cx]:
                visited.add((cy, cx))
                steps += 1
                assert steps < h * w, "Flow loop detected without reaching water"

                curr_e = elev[cy, cx]
                best_drop = 0.0
                best_nbr = None

                for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                    ny, nx = cy + dy, cx + dx
                    if 0 <= ny < h and 0 <= nx < w:
                        drop = curr_e - elev[ny, nx]
                        if drop > best_drop:
                            best_drop = drop
                            best_nbr = (ny, nx)

                assert best_nbr is not None, f"Land river cell ({cy}, {cx}) has no downhill neighbor"
                assert best_nbr not in visited, "Flow path looped"
                cy, cx = best_nbr

            assert water[cy, cx], f"River starting at ({y}, {x}) did not terminate at water"


def test_determinism():
    """Identical seeds produce bitwise identical planetary terrain maps."""
    t1 = generate_earth_like(width=180, height=90, n_elements=10, rng=42)
    t2 = generate_earth_like(width=180, height=90, n_elements=10, rng=42)

    for k in t1:
        assert np.array_equal(t1[k], t2[k]), f"Mismatch in key {k} for identical seeds"


def test_sim_run_30_ticks_mass_drift():
    """Layer on a small Sim (width=180, height=90, 300 agents) runs 30 ticks, mass drift < 1e-3."""
    cfg = WorldConfig(
        width=180,
        height=90,
        n_agents=300,
        max_agents=1000,
        geography=True,
    )
    sim = Sim(cfg)
    layer = make_layer(sim)
    assert isinstance(layer, PlanetLayer), f"Expected PlanetLayer, got {type(layer)}"
    assert isinstance(layer, Layer)

    sim.layers = [layer]
    layer.on_init()

    # Initial ledger mass drift must be < 1e-3
    l0 = sim.ledger()
    assert abs(l0["mass_drift"]) < 1e-3, f"Initial mass drift {l0['mass_drift']} exceeds 1e-3"

    for _ in range(30):
        sim.step()

    l30 = sim.ledger()
    assert abs(l30["mass_drift"]) < 1e-3, f"After 30 ticks, mass drift {l30['mass_drift']} exceeds 1e-3"
    assert l30["mass_total"] > 0.0


def test_area_normalization_and_solar():
    """Verify area weights ~ cos(lat) normalisation (mean=1.0) and solar latitude profile."""
    t = generate_earth_like(width=360, height=180, rng=1)
    area = t["area"]
    solar = t["solar"]
    h, w = area.shape

    # Documented normalisation: mean(area) == 1.0
    assert np.isclose(float(np.mean(area)), 1.0, atol=1e-5)
    assert np.all(area > 0.0)

    # Equatorial area > polar area
    assert np.mean(area[h // 2, :]) > np.mean(area[0, :])
    assert np.mean(area[h // 2, :]) > np.mean(area[h - 1, :])

    # Solar insolation: maximum at equator, 0 at poles
    assert np.isclose(float(solar[h // 2, 0]), 1.0, atol=0.05)
    assert np.isclose(float(solar[0, 0]), 0.0, atol=0.05)
    assert np.isclose(float(solar[h - 1, 0]), 0.0, atol=0.05)


def test_neighbors_helper_date_line_wrap():
    """Verify neighbors helper wraps across date line in longitude and bounds latitude at poles."""
    w, h = 360, 180

    # Date line wrap at x=0
    nbrs_wrap = neighbors(0, 90, width=w, height=h, wrap_x=True)
    assert (w - 1, 90) in nbrs_wrap
    assert (1, 90) in nbrs_wrap

    # Date line no wrap at x=0
    nbrs_nowrap = neighbors(0, 90, width=w, height=h, wrap_x=False)
    assert (w - 1, 90) not in nbrs_nowrap
    assert (1, 90) in nbrs_nowrap

    # North pole (y=0): latitude cannot go above 0
    nbrs_north = neighbors(10, 0, width=w, height=h, wrap_x=True)
    assert all(0 <= ny < h for nx, ny in nbrs_north)
    assert all(ny >= 0 for nx, ny in nbrs_north)

    # South pole (y=h-1): latitude cannot exceed h-1
    nbrs_south = neighbors(10, h - 1, width=w, height=h, wrap_x=True)
    assert all(0 <= ny < h for nx, ny in nbrs_south)


def test_founder_cells_placement():
    """Verify founder_cells returns valid coordinates on land with capacity > 0."""
    t = generate_earth_like(width=180, height=90, rng=42)
    bands = planet_founder_cells(t["capacity"], n_bands=25, water=t["water"], rng=123)

    assert bands.shape == (25, 2)
    assert bands.dtype == np.int32

    water = t["water"]
    capacity = t["capacity"]
    for x, y in bands:
        assert not water[y, x], f"Founder placed on water cell ({x}, {y})"
        assert capacity[y, x] > 0.0, f"Founder placed on zero capacity cell ({x}, {y})"


def test_metrics_and_state_dict():
    """Verify metrics and state_dict roundtrip."""
    cfg = WorldConfig(width=180, height=90, n_agents=100, geography=True)
    sim = Sim(cfg)
    layer = PlanetLayer(sim)
    layer.on_init()

    m = layer.metrics()
    assert "planet_land_fraction" in m
    assert "planet_capacity_total" in m
    assert 0.20 <= m["planet_land_fraction"] <= 0.40
    assert m["planet_capacity_total"] > 0.0

    state = layer.state_dict()
    assert "terrain" in state

    layer2 = PlanetLayer(sim)
    layer2.load_state_dict(state)
    assert np.array_equal(layer.terrain["elevation"], layer2.terrain["elevation"])
    assert np.array_equal(layer.terrain["capacity"], layer2.terrain["capacity"])


def test_ocean_cells_impassable():
    """Verify ocean cells are impassable in passable() and move_cost_multiplier()."""
    cfg = WorldConfig(width=180, height=90, n_agents=100, geography=True)
    sim = Sim(cfg)
    layer = PlanetLayer(sim)
    layer.on_init()

    water = layer.terrain["water"]
    ocean_y, ocean_x = np.nonzero(water)
    assert len(ocean_y) > 0

    # Sample ocean cells
    sample_ox = ocean_x[:10]
    sample_oy = ocean_y[:10]
    passable_res = layer.passable(sample_ox, sample_oy)
    assert not np.any(passable_res), "Ocean cells must not be passable"

    land_y, land_x = np.nonzero(~water)
    assert len(land_y) > 0
    sample_lx = land_x[:10]
    sample_ly = land_y[:10]
    land_passable = layer.passable(sample_lx, sample_ly)
    assert np.all(land_passable), "Land cells must be passable"

    # Move cost to ocean must be inf
    costs = layer.move_cost_multiplier(
        np.arange(len(sample_ox)),
        sample_lx,
        sample_ly,
        sample_ox,
        sample_oy,
        load=np.zeros(len(sample_ox)),
    )
    assert np.all(np.isinf(costs)), "Move cost to ocean cell must be infinite"


def test_make_layer_factory():
    """Verify make_layer selects PlanetLayer on large maps and GeographyLayer on small maps."""
    cfg_large = WorldConfig(width=180, height=90, geography=True)
    sim_large = Sim(cfg_large)
    layer_large = make_layer(sim_large)
    assert isinstance(layer_large, PlanetLayer)

    cfg_small = WorldConfig(width=48, height=48, geography=True)
    sim_small = Sim(cfg_small)
    layer_small = make_layer(sim_small)
    from thermobox.world_geo import GeographyLayer
    assert isinstance(layer_small, GeographyLayer)

    cfg_none = WorldConfig(width=180, height=90, geography=False)
    sim_none = Sim(cfg_none)
    layer_none = make_layer(sim_none)
    assert layer_none is None
