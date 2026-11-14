"""Tests for thermobox.materials physical material properties."""
from __future__ import annotations

import math

import pytest

from thermobox.chem import Chem
from thermobox.materials import element_structural_weight, material_properties


def _real_chem():
    c = Chem(seed=1, n_elements=9, elements="real")
    idx = {s: i for i, s in enumerate(c.element_symbols)}
    return c, idx


def test_molar_mass_and_caching():
    chem, idx = _real_chem()
    h2o = chem.intern((idx["O"], idx["H"], idx["H"]), ((0, 1, 1), (0, 2, 1)))
    p1 = material_properties(chem, h2o)
    p2 = chem.materials(h2o)
    assert p1["molar_mass_g_per_mol"] == pytest.approx(18.015, abs=0.05)
    assert p1["mass_kg_per_mol"] == pytest.approx(p1["molar_mass_g_per_mol"] * 1e-3, rel=1e-9)
    assert p1 == p2
    # Cached object identity in material_properties
    assert material_properties(chem, h2o) is p1


def test_water_sanity_bounds():
    chem, idx = _real_chem()
    h2o = chem.intern((idx["O"], idx["H"], idx["H"]), ((0, 1, 1), (0, 2, 1)))
    p = material_properties(chem, h2o)
    # Within +-30% of water density ~1000 kg/m^3 and boiling ~373 K
    assert 700.0 <= p["density_kg_m3"] <= 1300.0
    assert 261.0 <= p["boil_K"] <= 485.0
    assert 0.0 < p["melt_K"] < p["boil_K"]
    assert p["heat_capacity_J_kg_K"] > 3000.0
    assert p["thermal_conductivity_W_m_K"] > 0.0
    assert p["youngs_modulus_Pa"] > 0.0


def test_network_solid_stiffer_and_higher_melting_than_molecule():
    chem, idx = _real_chem()
    ch4 = chem.intern(
        (idx["C"], idx["H"], idx["H"], idx["H"], idx["H"]),
        ((0, 1, 1), (0, 2, 1), (0, 3, 1), (0, 4, 1)),
    )
    sio2 = chem.intern((idx["Si"], idx["O"], idx["O"]), ((0, 1, 1), (0, 2, 1)))
    p_ch4 = material_properties(chem, ch4)
    p_sio2 = material_properties(chem, sio2)
    assert p_sio2["youngs_modulus_Pa"] > p_ch4["youngs_modulus_Pa"] * 100.0
    assert p_sio2["melt_K"] > p_ch4["melt_K"] * 10.0
    assert p_sio2["boil_K"] > p_ch4["boil_K"] * 10.0


def test_alien_chemistry_supported():
    chem = Chem(seed=42, n_elements=8, elements="random")
    cid = chem.intern((0, 3, 5), ((0, 1, 1), (1, 2, 2)))
    p = chem.materials(cid)
    for key in (
        "molar_mass_g_per_mol",
        "density_kg_m3",
        "youngs_modulus_Pa",
        "melt_K",
        "boil_K",
        "heat_capacity_J_mol_K",
        "heat_capacity_J_kg_K",
        "thermal_conductivity_W_m_K",
        "band_gap_eV",
    ):
        assert math.isfinite(p[key]) and p[key] > 0.0
    assert p["melt_K"] < p["boil_K"]
    assert element_structural_weight(chem, 0) >= 0.0
