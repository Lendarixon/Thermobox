"""Tests for constructivist physical mechanism model (thermobox/mechanisms.py)."""
from __future__ import annotations

import math

import numpy as np
import pytest

from thermobox.chem import Chem
from thermobox.contracts import (
    N_GENES,
    PROP_DIM,
    P_DENSITY,
    P_ENERGY_YIELD,
    P_HARDNESS,
    P_STABILITY,
    P_THRESHOLD,
    P_TOXICITY,
)
from thermobox.mechanisms import (
    body_shape,
    describe_entity,
    mineral_pieces,
    producer_individuals,
    producer_spectrum,
)


def _make_prop_vec(
    *,
    density: float = 0.45,
    hardness: float = 0.50,
    stability: float = 0.55,
    energy_yield: float = 0.40,
    threshold: float = 0.35,
    toxicity: float = 0.05,
) -> np.ndarray:
    v = np.full(PROP_DIM, 0.3, dtype=np.float32)
    v[P_DENSITY] = density
    v[P_HARDNESS] = hardness
    v[P_STABILITY] = stability
    v[P_ENERGY_YIELD] = energy_yield
    v[P_THRESHOLD] = threshold
    v[P_TOXICITY] = toxicity
    return v


def test_producer_mass_conservation():
    props = {10: _make_prop_vec(hardness=0.7, density=0.4), 11: _make_prop_vec(hardness=0.3, density=0.6)}
    tissue = {10: 0.7, 11: 0.3}
    for mass in (0.0, 0.05, 1.5, 42.75, 1234.56789):
        inds = producer_individuals(mass, tissue, props, light=1.0, gravity_m_s2=9.81, seed=7, cx=3, cy=5)
        if mass == 0.0:
            assert inds == []
            continue
        total = sum(r["mass_kg"] for r in inds)
        assert math.isclose(total, mass, rel_tol=1e-9, abs_tol=1e-12)
        for r in inds:
            assert r["mass_kg"] > 0.0
            assert r["height_m"] > 0.0
            assert r["stem_radius_m"] > 0.0
            assert r["crown_radius_m"] > 0.0
            assert all(0.0 <= c <= 1.0 for c in r["color_rgb"])
            assert all(0.0 <= p < 1.0 for p in r["pos_local"])


def test_mineral_mass_conservation():
    props = {
        3: _make_prop_vec(density=0.85, hardness=0.90, stability=0.80),
        8: _make_prop_vec(density=0.50, hardness=0.45, stability=0.60),
    }
    stock = {3: 150.25, 8: 23.75, 9: 0.0}
    pieces = mineral_pieces(stock, props, seed=11, cx=2, cy=4)
    assert len(pieces) >= 2
    total = sum(p["mass_kg"] for p in pieces)
    expected = 150.25 + 23.75
    assert math.isclose(total, expected, rel_tol=1e-9, abs_tol=1e-12)
    assert mineral_pieces({}, props, seed=11, cx=2, cy=4) == []


def test_determinism_and_order_independence():
    props = {1: _make_prop_vec(hardness=0.65, density=0.4)}
    a1 = producer_individuals(500.0, {1: 1.0}, props, light=0.9, gravity_m_s2=9.81, seed=99, cx=4, cy=7)
    # Call with completely different parameters in between
    _ = producer_individuals(12.0, {1: 1.0}, props, light=0.2, gravity_m_s2=25.0, seed=1234, cx=19, cy=2)
    _ = mineral_pieces({1: 99.0}, props, seed=555, cx=8, cy=8)
    a2 = producer_individuals(500.0, {1: 1.0}, props, light=0.9, gravity_m_s2=9.81, seed=99, cx=4, cy=7)
    assert a1 == a2

    m1 = mineral_pieces({1: 80.0}, props, seed=99, cx=4, cy=7)
    m2 = mineral_pieces({1: 80.0}, props, seed=99, cx=4, cy=7)
    assert m1 == m2


def test_gravity_and_strength_monotonicity():
    tissue = {0: 1.0}
    props_mid = {0: _make_prop_vec(hardness=0.55, stability=0.55, density=0.45)}
    low_g = producer_individuals(800.0, tissue, props_mid, light=1.0, gravity_m_s2=3.7, seed=1, cx=0, cy=0)
    earth_g = producer_individuals(800.0, tissue, props_mid, light=1.0, gravity_m_s2=9.81, seed=1, cx=0, cy=0)
    high_g = producer_individuals(800.0, tissue, props_mid, light=1.0, gravity_m_s2=24.8, seed=1, cx=0, cy=0)

    assert len(low_g) == len(earth_g) == len(high_g)
    for r_low, r_earth, r_high in zip(low_g, earth_g, high_g):
        assert r_low["height_limit_m"] > r_earth["height_limit_m"] > r_high["height_limit_m"]
        assert r_low["height_m"] > r_earth["height_m"] > r_high["height_m"]

    # Stronger tissue -> taller self-supporting height
    props_soft = {0: _make_prop_vec(hardness=0.20, stability=0.30, density=0.45)}
    props_stiff = {0: _make_prop_vec(hardness=0.90, stability=0.80, density=0.45)}
    soft = producer_individuals(800.0, tissue, props_soft, light=1.0, gravity_m_s2=9.81, seed=1, cx=0, cy=0)
    stiff = producer_individuals(800.0, tissue, props_stiff, light=1.0, gravity_m_s2=9.81, seed=1, cx=0, cy=0)
    for r_soft, r_stiff in zip(soft, stiff):
        assert r_stiff["height_limit_m"] > r_soft["height_limit_m"]
        assert r_stiff["height_m"] > r_soft["height_m"]


def test_alien_chemistry_without_c_h2o():
    # Random alien element set (no C/H2O) using Chem.properties directly
    chem = Chem(seed=42, n_elements=8, elements="random")
    c_a = chem.intern((0, 3, 5), ((0, 1, 1), (1, 2, 2)))
    c_b = chem.intern((2, 6, 7), ((0, 1, 1), (0, 2, 1)))

    inds = producer_individuals(
        350.0,
        {c_a: 0.6, c_b: 0.4},
        chem.properties,
        light=0.75,
        gravity_m_s2=14.2,
        seed=42,
        cx=1,
        cy=2,
    )
    assert len(inds) >= 1
    assert math.isclose(sum(r["mass_kg"] for r in inds), 350.0, rel_tol=1e-9)
    for r in inds:
        assert math.isfinite(r["height_m"]) and r["height_m"] > 0.0
        assert math.isfinite(r["stem_radius_m"]) and r["stem_radius_m"] > 0.0
        desc = describe_entity(r)
        assert desc["label_en"] == r["label"]
        assert isinstance(desc["label_ru"], str) and len(desc["label_ru"]) > 0
        assert len(desc["why"]) >= 2

    pieces = mineral_pieces({c_a: 45.0, c_b: 120.0}, chem.properties, seed=42, cx=1, cy=2)
    assert math.isclose(sum(p["mass_kg"] for p in pieces), 165.0, rel_tol=1e-9)
    for p in pieces:
        assert math.isfinite(p["size_m"]) and p["size_m"] > 0.0
        desc = describe_entity(p)
        assert desc["label_en"] == p["label"]
        assert len(desc["why"]) >= 2

    # Alien body without C/H2O symbols (numeric element vector)
    alien_body = body_shape([4.0, 12.0, 2.5, 18.0, 9.0, 25.0, 6.0, 14.0])
    assert alien_body["mass_kg"] == pytest.approx(90.5)
    assert alien_body["height_m"] > 0.0
    assert alien_body["n_supports"] in (2, 4, 6)
    desc_b = describe_entity(alien_body)
    assert len(desc_b["why"]) >= 2


def test_body_shape_scaling_and_genome():
    light_stiff = body_shape({"C": 18.0, "N": 4.0, "P": 1.0, "H": 5.0, "O": 12.0})
    heavy_soft = body_shape({"C": 18.0, "N": 4.0, "P": 1.0, "H": 20.0, "O": 280.0})
    assert heavy_soft["mass_kg"] > light_stiff["mass_kg"]
    assert heavy_soft["n_supports"] >= light_stiff["n_supports"]
    assert light_stiff["structural_fraction"] > heavy_soft["structural_fraction"]

    genome = [128] * N_GENES
    shaped = body_shape({"C": 15.0, "H": 7.0, "O": 40.0, "N": 3.0}, genome=genome)
    assert shaped["height_m"] > 0.0 and shaped["width_m"] > 0.0
    desc = describe_entity(shaped)
    assert "mass=" in desc["why"][0]


def test_wbe_spectrum_and_ground_cover_conservation():
    props = {10: _make_prop_vec(hardness=0.6, density=0.45)}
    tissue = {10: 1.0}
    area_m2 = 125.0 * 125.0
    for total_mass in (0.0, 1e-10, 0.5, 50.0, 1800.0):
        records, gc = producer_spectrum(
            total_mass,
            tissue,
            props,
            light=1.0,
            gravity_m_s2=9.81,
            seed=1,
            cx=2,
            cy=3,
            max_records=300,
            area_m2=area_m2,
        )
        assert len(records) <= 300
        if total_mass <= 1e-12:
            assert records == []
            assert gc is None
            continue

        rec_mass = sum(r["mass_kg"] for r in records)
        gc_mass = (gc["mass_kg_m2"] * area_m2) if gc is not None else 0.0
        assert math.isclose(rec_mass + gc_mass, total_mass, rel_tol=1e-9, abs_tol=1e-12)

        if gc is not None:
            expected_keys = {
                "count_per_m2",
                "mass_kg_m2",
                "height_mean_m",
                "height_max_m",
                "stem_radius_m",
                "crown_radius_m",
                "color_rgb",
                "seed",
            }
            assert set(gc.keys()) == expected_keys
            assert gc["count_per_m2"] > 0.0
            assert gc["mass_kg_m2"] > 0.0
            assert 0.0 < gc["height_mean_m"] <= gc["height_max_m"]
            assert gc["stem_radius_m"] > 0.0
            assert gc["crown_radius_m"] >= gc["stem_radius_m"]
            assert len(gc["color_rgb"]) == 3
            assert all(0.0 <= c <= 1.0 for c in gc["color_rgb"])
            assert isinstance(gc["seed"], int)

    # Verify WBE quantile slope m_k / m_0 = (k + 1)^(-8/3)
    records, gc = producer_spectrum(
        1800.0, tissue, props, light=1.0, gravity_m_s2=9.81, seed=1, cx=2, cy=3,
        max_records=300, area_m2=area_m2,
    )
    assert gc is not None
    assert len(records) == 300
    m0 = records[0]["mass_kg"]
    for k in (1, 4, 19, 99, 299):
        ratio = records[k]["mass_kg"] / m0
        expected_ratio = (k + 1.0) ** (-8.0 / 3.0)
        assert math.isclose(ratio, expected_ratio, rel_tol=1e-6)


def test_mechanisms_patch_ground_cover_and_biomass_conservation():
    from thermobox.godot_bridge import WorldSession
    from thermobox.world_geo import parcel_moles

    sess = WorldSession.create(seed=1, size="small", with_player=False, flags="matter_effects,modifiers")
    sess.step(12)
    w = int(sess.sim.cfg.width)
    bio_cells = np.asarray(sess.sim.eco.bio, dtype=np.float64).sum(axis=1)
    best_cell = int(np.argmax(bio_cells))
    cy, cx = divmod(best_cell, w)

    pm = float(getattr(sess.sim.eco, "parcel_moles", 0.0) or parcel_moles())
    expected_kg = sum(
        float(sess.sim.eco.bio[best_cell, slot]) * float(sess.sim.chem.mass(int(cid))) * (pm / 1000.0)
        for slot, cid in enumerate(sess.sim.eco.bio_cids)
        if float(sess.sim.eco.bio[best_cell, slot]) > 0.0
    )
    assert expected_kg > 0.0

    tile_m = 125.0
    n_tiles = 8  # 8 * 125 = 1000 m
    total_mass = 0.0
    saw_gc = False
    for ix in range(n_tiles):
        for iz in range(n_tiles):
            patch = sess.mechanisms_patch(cx * 1000.0 + ix * tile_m, cy * 1000.0 + iz * tile_m, tile_m)
            assert len(patch["producers"]) <= 300
            total_mass += sum(float(r["mass_kg"]) for r in patch["producers"])
            if "ground_cover" in patch:
                saw_gc = True
                gc = patch["ground_cover"]
                assert gc["count_per_m2"] > 0.0
                assert gc["mass_kg_m2"] > 0.0
                total_mass += float(gc["mass_kg_m2"]) * (tile_m * tile_m)

    assert saw_gc
    assert math.isclose(total_mass, expected_kg, rel_tol=1e-9)
