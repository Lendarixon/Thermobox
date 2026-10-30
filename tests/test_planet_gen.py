"""Physically consistent planet generator: zones, solvent, life basis, labels."""
import numpy as np

from thermobox import planet_gen
from thermobox.terrain import generate_planet, ZONE_NAMES


def _terrain(seed, h=24, w=32):
    return generate_planet(w, h, 9, rng=seed + 1000)


def test_determinism():
    a = planet_gen.generate(7, 32, 24, *_terrain_arrays(7))
    b = planet_gen.generate(7, 32, 24, *_terrain_arrays(7))
    for k in ("T_K", "T_sim", "insol", "liquid", "zone", "label"):
        assert np.array_equal(a[k], b[k]), k
    assert a["params"] == b["params"]
    c = planet_gen.generate(8, 32, 24, *_terrain_arrays(8))
    assert not np.array_equal(a["T_K"], c["T_K"])


def _terrain_arrays(seed, h=24, w=32):
    t = _terrain(seed, h, w)
    return (t["elevation"], t["water"], t["river"], t["coast"])


def test_temperature_decreases_with_latitude_and_elevation():
    h, w = 32, 16
    elev = np.full((h, w), 0.5, dtype=np.float64)
    water = np.zeros((h, w), dtype=bool)
    river = np.zeros((h, w), dtype=np.float64)
    info = planet_gen.generate(3, w, h, elev, water, river)
    row_mean = info["T_K"].mean(axis=1)
    # Equatorial rows warmer than polar rows (both hemispheres).
    assert row_mean[h // 2] > row_mean[0] + 5.0
    assert row_mean[h // 2] > row_mean[-1] + 5.0
    assert row_mean[0] < row_mean[h // 4] < row_mean[h // 2]
    # Higher elevation is cooler at fixed latitude.
    hi = planet_gen.generate(3, w, h, np.full((h, w), 0.9), water, river)
    lo = planet_gen.generate(3, w, h, np.full((h, w), 0.4), water, river)
    assert float(np.mean(lo["T_K"] - hi["T_K"])) > 10.0
    # Simulation units: T_sim = T_K / 298.15.
    assert np.allclose(info["T_sim"], info["T_K"] / 298.15)


def test_solvent_liquid_range_respected_and_formable():
    syms = set(planet_gen.real_symbols())
    for seed in (1, 2, 3, 4, 5):
        t = _terrain(seed)
        info = t["planet"]
        solv = info["solvent"]["solvent"]
        assert set(solv["elements"]) <= syms
        mp, bp = solv["mp_K"], solv["bp_K"]
        liq = info["liquid"]
        T = info["T_K"]
        # Liquid availability only where the solvent is liquid.
        assert np.all(liq[(T < mp) | (T > bp)] == 0.0)
        assert float(np.mean((T >= mp) & (T <= bp))) > 0.3
        # The choice is the formable candidate with the largest liquid area.
        best = max(
            (c for c in info["solvent"]["candidates"] if c["formable"]),
            key=lambda c: c["liquid_area"],
        )
        assert best["name"] == solv["name"]


def test_life_basis_is_carbon_for_real_table():
    life = planet_gen.choose_life_basis(287.0)
    assert life["element"] == "C"
    assert life["scores"]["C"] == max(life["scores"].values())
    assert "valence 4" in life["reasons"]["C"]
    # Non-network elements are excluded.
    assert life["scores"]["H"] == 0.0
    assert life["scores"]["O"] == 0.0


def test_label_is_nearest_reference():
    t = _terrain(11)
    info = t["planet"]
    zone = info["zone"].astype(np.float64)
    water = t["water"]
    lab = info["label"]
    ref = planet_gen.ZONE_REF
    wts = planet_gen.ZONE_WEIGHTS
    rng = np.random.default_rng(0)
    ys = rng.integers(0, zone.shape[0], 40)
    xs = rng.integers(0, zone.shape[1], 40)
    for y, x in zip(ys, xs):
        d = np.sum(((zone[y, x] - ref) ** 2) * wts, axis=-1)
        if water[y, x]:
            expect = 0 if d[0] <= d[1] else 1  # ocean vs ice phase label
        else:
            expect = int(np.argmin(d))
        assert int(lab[y, x]) == expect, (y, x)
    assert set(ZONE_NAMES) == set(info["label_names"])
    assert len(ZONE_NAMES) == 11


def test_no_biome_lookup_table_in_world_geo():
    from pathlib import Path
    geo_src = (Path(__file__).resolve().parent.parent
               / "thermobox" / "world_geo.py").read_text(encoding="utf-8")
    terr_src = (Path(__file__).resolve().parent.parent
                / "thermobox" / "terrain.py").read_text(encoding="utf-8")
    assert "biome_hab_map" not in geo_src
    assert "biome_cost_map" not in terr_src
    assert "biome_hab_map" not in terr_src
    # Habitability and roughness are continuous, not class-stepped.
    t = _terrain(13)
    assert len(np.unique(t["roughness"])) > 50
    prod = (t["insol"].astype(np.float64) * t["liquid"].astype(np.float64))
    assert len(np.unique(prod)) > 100


def test_worldgen_planet_info():
    from thermobox import worldgen
    cfg = worldgen.generate_world(1, "small")
    info = cfg.planet_info
    assert info["solvent"] == "H2O"
    assert info["life_element"] == "C"
    assert 240.0 < info["mean_T_K"] < 330.0
    assert info["summary"].startswith("Planet: ")
    assert abs(sum(info["zone_shares"].values()) - 1.0) < 1e-6
    assert set(info["zone_shares"]) == set(ZONE_NAMES)


def test_mass_bookkeeping_with_geography():
    from thermobox.contracts import WorldConfig
    from thermobox.sim import Sim
    from thermobox.world_geo import GeographyLayer
    cfg = WorldConfig(seed=5, width=16, height=16, n_agents=20, max_agents=64)
    sim = Sim(cfg)
    GeographyLayer(sim).on_init()
    assert abs(sim.ledger()["mass_drift"]) < 1e-3
    for _ in range(10):
        sim.step()
    assert abs(sim.ledger()["mass_drift"]) < 1e-3
    assert sim.ledger()["mass_total"] > 0.0


def test_save_load_roundtrip_keeps_planet():
    from thermobox.contracts import WorldConfig
    from thermobox.sim import Sim
    from thermobox.world_geo import GeographyLayer
    cfg = WorldConfig(seed=9, width=16, height=16, n_agents=0, max_agents=8)
    sim = Sim(cfg)
    layer = GeographyLayer(sim)
    layer.on_init()
    state = layer.state_dict()
    sim2 = Sim(cfg)
    layer2 = GeographyLayer(sim2)
    layer2.load_state_dict(state)
    for k in ("elevation", "water", "temperature", "liquid", "biome"):
        assert np.array_equal(layer.terrain[k], layer2.terrain[k]), k
    assert layer2.terrain["planet"]["summary"] == layer.terrain["planet"]["summary"]
    assert np.array_equal(layer2.terrain["planet"]["T_K"], layer.terrain["planet"]["T_K"])
