"""Tests for thermobox/terrain.py.

Verifies:
- Determinism per rng (seeds and Generator instances)
- Array shapes and data types
- Land fraction strictly between 0.3 and 0.7
- Hydrology: steepest-descent rivers end at water or lake, rivers reaching sea
- Continents: several landmasses and mountain ranges
- Mineral properties: non-negative, rare elements rarer, ore bands
- All values finite (no NaN, no Inf in planet generation)
- Movement base cost: roughness scaling, shallow water traversal, deep water impassable (inf)
- Clean imports: no thermobox modules imported except contracts
"""
import sys
import numpy as np
import pytest

from thermobox.terrain import (
    generate_planet,
    movement_base_cost,
    BIOME_OCEAN,
    BIOME_DESERT,
    BIOME_GRASSLAND,
    BIOME_FOREST,
    BIOME_TUNDRA,
    BIOME_MOUNTAIN,
    BIOME_WETLAND,
    BIOME_NAMES,
)


def _count_landmasses(land_mask: np.ndarray) -> int:
    """Count 4-connected components of land."""
    h, w = land_mask.shape
    visited = np.zeros((h, w), dtype=bool)
    count = 0
    for y in range(h):
        for x in range(w):
            if land_mask[y, x] and not visited[y, x]:
                count += 1
                q = [(y, x)]
                visited[y, x] = True
                while q:
                    cy, cx = q.pop()
                    for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                        ny, nx = cy + dy, cx + dx
                        if 0 <= ny < h and 0 <= nx < w and land_mask[ny, nx] and not visited[ny, nx]:
                            visited[ny, nx] = True
                            q.append((ny, nx))
    return count


def test_determinism():
    """Identical seeds or Generator states produce bitwise identical terrain."""
    t1 = generate_planet(48, 48, 10, rng=42)
    t2 = generate_planet(48, 48, 10, rng=42)

    for k in t1:
        assert np.array_equal(t1[k], t2[k]), f"Mismatch in key {k} with same integer seed"

    gen1 = np.random.default_rng(999)
    gen2 = np.random.default_rng(999)
    tg1 = generate_planet(32, 32, 8, rng=gen1)
    tg2 = generate_planet(32, 32, 8, rng=gen2)

    for k in tg1:
        assert np.array_equal(tg1[k], tg2[k]), f"Mismatch in key {k} with same Generator seed"

    # Different seeds produce different elevations
    tdiff = generate_planet(48, 48, 10, rng=43)
    assert not np.array_equal(t1["elevation"], tdiff["elevation"])


def test_shapes_and_types():
    """Verify all output array shapes, dtypes, and value intervals."""
    h, w, n_elem = 48, 48, 10
    t = generate_planet(w, h, n_elem, rng=1)

    expected_keys = {
        "elevation",
        "water",
        "river",
        "coast",
        "temperature",
        "moisture",
        "biome",
        "roughness",
        "mineral",
    }
    assert expected_keys.issubset(t.keys())

    # 2D field shapes and dtypes
    assert t["elevation"].shape == (h, w)
    assert t["elevation"].dtype == np.float32
    assert 0.0 <= t["elevation"].min() and t["elevation"].max() <= 1.0

    assert t["water"].shape == (h, w)
    assert t["water"].dtype == bool

    assert t["river"].shape == (h, w)
    assert t["river"].dtype == np.float32
    assert 0.0 <= t["river"].min() and t["river"].max() <= 1.0

    assert t["coast"].shape == (h, w)
    assert t["coast"].dtype == bool

    assert t["temperature"].shape == (h, w)
    assert t["temperature"].dtype == np.float32
    assert 0.0 <= t["temperature"].min() and t["temperature"].max() <= 1.0

    assert t["moisture"].shape == (h, w)
    assert t["moisture"].dtype == np.float32
    assert 0.0 <= t["moisture"].min() and t["moisture"].max() <= 1.0

    assert t["biome"].shape == (h, w)
    assert t["biome"].dtype == np.int8
    assert 0 <= t["biome"].min() and t["biome"].max() <= 6

    assert t["roughness"].shape == (h, w)
    assert t["roughness"].dtype == np.float32
    assert t["roughness"].min() > 0.0

    assert t["mineral"].shape == (h, w, n_elem)
    assert t["mineral"].dtype == np.float32


@pytest.mark.parametrize("seed", [1, 2, 7, 42, 100, 256, 999])
def test_land_fraction(seed):
    """Land fraction must be strictly between 0.3 and 0.7."""
    t = generate_planet(48, 48, 10, rng=seed)
    land = ~t["water"]
    land_frac = float(np.mean(land))
    assert 0.3 <= land_frac <= 0.7, f"Seed {seed} produced land fraction {land_frac:.4f}"


def test_rivers_end_at_water_or_lake():
    """Steepest-descent river flow paths on land terminate at water (ocean or lake)."""
    for seed in [1, 5, 42, 123]:
        t = generate_planet(48, 48, 10, rng=seed)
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

                assert best_nbr is not None, f"Land river cell ({cy}, {cx}) has no downhill neighbor and is not water"
                assert best_nbr not in visited, "Flow path looped"
                cy, cx = best_nbr

            assert water[cy, cx], f"River starting at ({y}, {x}) did not terminate at water"


def test_continents_and_mountain_ranges():
    """Verify continents (several landmasses), mountain ranges, and rivers reaching sea."""
    for seed in [1, 2, 42]:
        t = generate_planet(48, 48, 10, rng=seed)
        land = ~t["water"]

        # Several landmasses
        num_landmasses = _count_landmasses(land)
        assert num_landmasses >= 2, f"Seed {seed} produced {num_landmasses} landmasses (expected >= 2)"

        # Mountain ranges exist
        assert np.any(t["biome"] == BIOME_MOUNTAIN), f"Seed {seed} lacks mountain biome"
        assert t["elevation"].max() >= 0.75, f"Seed {seed} lacks mountain elevations"

        # Rivers reach the sea (high flow reaches coastal cell)
        river_reaches_coast = np.any((t["river"] > 0.05) & t["coast"])
        assert river_reaches_coast, f"Seed {seed} lacks rivers reaching the sea"


def test_mineral_properties():
    """Verify minerals are non-negative, rare elements are rarer, and ore bands exist."""
    n_elem = 10
    t = generate_planet(48, 48, n_elem, rng=1)
    mineral = t["mineral"]

    # Non-negative
    assert np.all(mineral >= 0.0), "Negative mineral richness encountered"

    # Rare elements are rarer: monotonic decrease in mean abundance
    means = [float(np.mean(mineral[:, :, e])) for e in range(n_elem)]
    for e in range(n_elem - 1):
        assert means[e] > means[e + 1], (
            f"Element {e} (mean={means[e]:.4f}) is not more abundant than element {e + 1} (mean={means[e + 1]:.4f})"
        )

    # Ore bands: enriched in proximity to mountains and rivers
    elev = t["elevation"]
    river = t["river"]
    high_geo = (elev > 0.6) | (river > 0.3)
    low_geo = (elev <= 0.4) & (river <= 0.05)

    total_mineral = np.sum(mineral, axis=-1)
    if np.any(high_geo) and np.any(low_geo):
        assert np.mean(total_mineral[high_geo]) > np.mean(total_mineral[low_geo])


def test_all_values_finite():
    """All generated array values must be finite (no NaN, no Inf)."""
    for seed in [1, 42, 99]:
        t = generate_planet(48, 48, 10, rng=seed)
        for k, arr in t.items():
            if arr.dtype.kind == "f":
                assert np.all(np.isfinite(arr)), f"Non-finite values found in {k} for seed {seed}"


def test_movement_base_cost():
    """Test movement cost: land, roughness, shallow water, and impassable deep water."""
    t = generate_planet(48, 48, 10, rng=1)
    water = t["water"]
    h, w = water.shape

    # Find a deep water cell (water cell surrounded entirely by water)
    deep_water_pos = None
    for y in range(1, h - 1):
        for x in range(1, w - 1):
            if (
                water[y, x]
                and water[y - 1, x]
                and water[y + 1, x]
                and water[y, x - 1]
                and water[y, x + 1]
            ):
                deep_water_pos = (x, y)
                break
        if deep_water_pos:
            break
    assert deep_water_pos is not None, "Failed to find deep water cell for testing"

    # Find land cells
    land_coords = np.argwhere(~water)
    y0, x0 = int(land_coords[0][0]), int(land_coords[0][1])
    y1, x1 = int(land_coords[1][0]), int(land_coords[1][1])

    # Out of bounds returns inf
    assert movement_base_cost(t, x0, y0, -1, 0) == float("inf")
    assert movement_base_cost(t, -1, 0, x0, y0) == float("inf")
    assert movement_base_cost(t, x0, y0, w + 5, h + 5) == float("inf")

    # Deep water destination returns inf
    dw_x, dw_y = deep_water_pos
    cost_to_deep = movement_base_cost(t, x0, y0, dw_x, dw_y)
    assert cost_to_deep == float("inf")

    # Deep water origin returns inf
    cost_from_deep = movement_base_cost(t, dw_x, dw_y, x0, y0)
    assert cost_from_deep == float("inf")

    # Moving to same cell returns 0.0
    assert movement_base_cost(t, x0, y0, x0, y0) == 0.0

    # Land to land returns positive finite float
    cost_land = movement_base_cost(t, x0, y0, x1, y1)
    assert np.isfinite(cost_land) and cost_land > 0.0

    # Roughness impact: movement in mountain/rough area costs more than flat grassland
    mountains = np.argwhere(t["biome"] == BIOME_MOUNTAIN)
    grasslands = np.argwhere(t["biome"] == BIOME_GRASSLAND)

    if len(mountains) >= 2 and len(grasslands) >= 2:
        m_cost = movement_base_cost(t, int(mountains[0][1]), int(mountains[0][0]), int(mountains[1][1]), int(mountains[1][0]))
        g_cost = movement_base_cost(t, int(grasslands[0][1]), int(grasslands[0][0]), int(grasslands[1][1]), int(grasslands[1][0]))
        # Normalized by distance
        m_dist = np.hypot(mountains[0][1] - mountains[1][1], mountains[0][0] - mountains[1][0])
        g_dist = np.hypot(grasslands[0][1] - grasslands[1][1], grasslands[0][0] - grasslands[1][0])
        if m_dist > 0 and g_dist > 0:
            assert (m_cost / m_dist) > (g_cost / g_dist)


def test_rivers_connected_downstream_no_dead_ends():
    """Every land river cell flows downstream into another river cell, a lake, or the sea."""
    for seed in [1, 3, 42]:
        t = generate_planet(48, 48, rng=seed)
        h, w = t["elevation"].shape
        elev = t["elevation"]
        water = t["water"]
        river = t["river"]
        land = ~water

        river_mask = (river > 0.05) & land
        river_cells = np.argwhere(river_mask)
        assert len(river_cells) > 0, f"Seed {seed} has no river cells"

        for y, x in river_cells:
            cy, cx = int(y), int(x)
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

            assert best_nbr is not None, f"River cell ({cy}, {cx}) has no downhill neighbor"
            ry, rx = best_nbr
            assert water[ry, rx] or river_mask[ry, rx], (
                f"River cell ({cy}, {cx}) flows into land cell ({ry}, {rx}) which is not a river cell"
            )


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_river_fraction_of_land(seed):
    """River cells must comprise roughly 2-6 percent of land area across seeds."""
    t = generate_planet(48, 48, rng=seed)
    land = ~t["water"]
    river_cells = (t["river"] > 0.05) & land
    frac = float(np.sum(river_cells) / np.sum(land))
    assert 0.02 <= frac <= 0.06, f"Seed {seed} river fraction {frac:.4f} outside [0.02, 0.06]"


def test_river_determinism():
    """River generation is deterministic given same rng seed."""
    t1 = generate_planet(48, 48, rng=42)
    t2 = generate_planet(48, 48, rng=42)
    assert np.array_equal(t1["river"], t2["river"]), "River layer not deterministic for same seed"

    t3 = generate_planet(48, 48, rng=43)
    assert not np.array_equal(t1["river"], t3["river"]), "River layer identical for different seeds"
