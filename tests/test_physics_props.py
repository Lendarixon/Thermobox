"""Acceptance tests for derived physical compound properties (Card P2).

Tests: determinism, bounds 0..1, density/hardness monotone behaviours
(heavier atoms same radius -> higher density; stronger bonds -> higher hardness),
stability falls with T, threshold switches at higher T for stronger bonds,
toxicity differs between two body compositions for the same substance and is
zero for substance equal to body structure, no use of random numbers.
"""
from __future__ import annotations

import numpy as np


def test_batch_toxicity_matches_scalar_including_native_and_empty_bodies():
    from thermobox.physics.props import toxicity_against, toxicity_against_batch
    from thermobox.physics.elements import generate_elements
    el = generate_elements(8, 7)
    rng = np.random.default_rng(2)
    comp = rng.random((20, 8))
    comp[0] = 0
    comp[1] = 0
    comp[1, 2] = 1
    for atoms, bonds in (((2,), ()), ((1, 4, 1), ((0, 1, 1), (1, 2, 1)))):
        expected = [toxicity_against(c, atoms, bonds, el) for c in comp]
        np.testing.assert_allclose(toxicity_against_batch(comp, atoms, bonds, el), expected, atol=1e-12)
import pytest

from thermobox.contracts import (
    PROP_DIM,
    P_ENERGY_YIELD,
    P_TOXICITY,
    P_NUTRITION,
    P_DENSITY,
    P_HARDNESS,
    P_STABILITY,
    P_THRESHOLD,
    P_RETENTION,
    P_POWER,
    P_DEFENSE,
)
from thermobox.physics.props import (
    bond_energy,
    volume,
    density,
    hardness,
    stability,
    polarity,
    reactivity,
    derive_properties,
    toxicity_against,
)


class StubElementTable:
    """Local stub representing ElementTable so tests do not depend on P1 timing."""

    def __init__(
        self,
        n: int = 8,
        mass_scale: float = 1.0,
        bond_multiplier: float = 1.0,
        radius_scale: float = 1.0,
    ):
        base_mass = np.array([1.0, 4.0, 7.0, 9.0, 12.0, 14.0, 16.0, 19.0][:n], dtype=np.float32)
        base_radius = np.array([0.5, 0.8, 1.2, 1.1, 1.0, 0.9, 0.8, 0.7][:n], dtype=np.float32)
        base_eneg = np.array([1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 3.8, 4.0][:n], dtype=np.float32)
        base_valence = np.array([1, 2, 3, 4, 3, 2, 1, 1][:n], dtype=np.int8)
        base_cp = np.array([1.0, 0.8, 0.6, 0.5, 0.4, 0.35, 0.3, 0.25][:n], dtype=np.float32)
        base_bond_scale = np.array([1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5][:n], dtype=np.float32)

        self.mass = base_mass * float(mass_scale)
        self.radius = base_radius * float(radius_scale)
        self.eneg = base_eneg
        self.valence = base_valence
        self.cp = base_cp
        self.bond_scale = base_bond_scale * float(bond_multiplier)


@pytest.fixture
def elements():
    return StubElementTable()


def test_determinism(elements):
    """Calling property functions multiple times yields identical results."""
    atoms = (0, 1, 2)
    bonds = ((0, 1, 1), (1, 2, 2))
    body = {0: 0.5, 1: 0.5}

    be1 = bond_energy(elements, atoms, bonds)
    be2 = bond_energy(elements, atoms, bonds)
    assert be1 == be2

    v1 = volume(elements, atoms)
    v2 = volume(elements, atoms)
    assert v1 == v2

    d1 = density(elements, atoms)
    d2 = density(elements, atoms)
    assert d1 == d2

    h1 = hardness(elements, atoms, bonds)
    h2 = hardness(elements, atoms, bonds)
    assert h1 == h2

    s1 = stability(elements, atoms, bonds, T=1.5)
    s2 = stability(elements, atoms, bonds, T=1.5)
    assert s1 == s2

    p1 = polarity(elements, atoms, bonds)
    p2 = polarity(elements, atoms, bonds)
    assert p1 == p2

    r1 = reactivity(elements, atoms, bonds, T=1.5)
    r2 = reactivity(elements, atoms, bonds, T=1.5)
    assert r1 == r2

    tox1 = toxicity_against(body, atoms, bonds, elements, T=1.5)
    tox2 = toxicity_against(body, atoms, bonds, elements, T=1.5)
    assert tox1 == tox2

    props1 = derive_properties(elements, atoms, bonds, T=1.5, energy_yield=0.8, body_composition=body)
    props2 = derive_properties(elements, atoms, bonds, T=1.5, energy_yield=0.8, body_composition=body)
    np.testing.assert_array_equal(props1, props2)


def test_bounds_0_1(elements):
    """Properties expected in 0..1 must be strictly within [0.0, 1.0]."""
    test_cases = [
        ((0,), ()),                                         # single element
        ((1, 2), ((0, 1, 1),)),                             # dimer single bond
        ((0, 1, 2), ((0, 1, 2), (1, 2, 1))),                # trimer double+single
        ((3, 4, 5, 6), ((0, 1, 1), (1, 2, 1), (2, 3, 3))),  # tetramer
    ]
    temps = [0.01, 0.5, 1.0, 2.0, 10.0, 100.0]
    body = {0: 0.4, 1: 0.6}

    for atoms, bonds in test_cases:
        for T in temps:
            h = hardness(elements, atoms, bonds)
            assert 0.0 <= h <= 1.0

            s = stability(elements, atoms, bonds, T=T)
            assert 0.0 <= s <= 1.0

            r = reactivity(elements, atoms, bonds, T=T)
            assert 0.0 <= r <= 1.0

            tox = toxicity_against(body, atoms, bonds, elements, T=T)
            assert 0.0 <= tox <= 1.0

            # Test derive_properties with and without body composition
            for ey in [0.0, 0.5, 1.0]:
                props = derive_properties(
                    elements, atoms, bonds, T=T, energy_yield=ey, body_composition=body
                )
                assert props.shape == (PROP_DIM,)
                assert props.dtype == np.float32

                # Verify all properties where baseline code expects 0..1
                assert 0.0 <= props[P_TOXICITY] <= 1.0
                assert 0.0 <= props[P_NUTRITION] <= 1.0
                assert 0.0 <= props[P_DENSITY] <= 1.0
                assert 0.0 <= props[P_HARDNESS] <= 1.0
                assert 0.0 <= props[P_STABILITY] <= 1.0
                assert 0.0 <= props[P_THRESHOLD] <= 1.0
                assert 0.0 <= props[P_RETENTION] <= 1.0
                assert 0.0 <= props[P_POWER] <= 1.0
                assert 0.0 <= props[P_DEFENSE] <= 1.0


def test_density_monotone_heavier_atoms():
    """Heavier atoms with the same radius must produce higher density."""
    el_light = StubElementTable(mass_scale=1.0)
    el_heavy = StubElementTable(mass_scale=3.0)

    # Identical radii
    np.testing.assert_array_equal(el_light.radius, el_heavy.radius)

    for atoms, bonds in [
        ((0,), ()),
        ((1, 2), ((0, 1, 1),)),
        ((0, 1, 2), ((0, 1, 1), (1, 2, 2))),
    ]:
        d_light = density(el_light, atoms)
        d_heavy = density(el_heavy, atoms)
        assert d_heavy > d_light

        p_light = derive_properties(el_light, atoms, bonds)
        p_heavy = derive_properties(el_heavy, atoms, bonds)
        assert p_heavy[P_DENSITY] > p_light[P_DENSITY]


def test_hardness_monotone_stronger_bonds():
    """Stronger bonds with identical mass and radius must produce higher hardness."""
    el_weak = StubElementTable(bond_multiplier=1.0)
    el_strong = StubElementTable(bond_multiplier=4.0)

    # Identical mass and radii
    np.testing.assert_array_equal(el_weak.mass, el_strong.mass)
    np.testing.assert_array_equal(el_weak.radius, el_strong.radius)

    atoms = (1, 2)
    bonds = ((0, 1, 1),)

    h_weak = hardness(el_weak, atoms, bonds)
    h_strong = hardness(el_strong, atoms, bonds)
    assert h_strong > h_weak

    p_weak = derive_properties(el_weak, atoms, bonds)
    p_strong = derive_properties(el_strong, atoms, bonds)
    assert p_strong[P_HARDNESS] > p_weak[P_HARDNESS]


def test_stability_falls_with_T(elements):
    """Stability must fall monotonically as temperature T increases."""
    atoms = (0, 1, 2)
    bonds = ((0, 1, 1), (1, 2, 1))

    t_values = [0.1, 0.5, 1.0, 2.0, 5.0, 10.0]
    stabs = [stability(elements, atoms, bonds, T=t) for t in t_values]

    for i in range(len(stabs) - 1):
        assert stabs[i] > stabs[i + 1], f"Expected stability({t_values[i]}) > stability({t_values[i+1]})"

    # Also verify through derive_properties P_STABILITY
    props_t = [derive_properties(elements, atoms, bonds, T=t)[P_STABILITY] for t in t_values]
    for i in range(len(props_t) - 1):
        assert props_t[i] > props_t[i + 1]


def test_threshold_switches_at_higher_T_for_stronger_bonds():
    """Threshold switch (phase transition) must switch at higher T for stronger bonds."""
    el_weak = StubElementTable(bond_multiplier=1.0)
    el_strong = StubElementTable(bond_multiplier=5.0)

    atoms = (1, 2)
    bonds = ((0, 1, 1),)

    be_weak = bond_energy(el_weak, atoms, bonds) / len(atoms)
    be_strong = bond_energy(el_strong, atoms, bonds) / len(atoms)
    assert be_strong > be_weak

    # At intermediate temperature between the two melting thresholds:
    # Weak bonds should already be melted (threshold > 0.5), while strong bonds remain intact (< 0.5)
    t_mid = 0.5 * (be_weak + be_strong)
    p_weak = derive_properties(el_weak, atoms, bonds, T=t_mid)
    p_strong = derive_properties(el_strong, atoms, bonds, T=t_mid)

    assert p_weak[P_THRESHOLD] > 0.5
    assert p_strong[P_THRESHOLD] < 0.5
    assert p_weak[P_THRESHOLD] > p_strong[P_THRESHOLD]


def test_toxicity_differs_and_zero_for_native_body(elements):
    """Toxicity differs across body compositions and is strictly zero for native structure."""
    # 1. Native structure check: substance equal to body structure must have toxicity 0.0
    # Single element body
    body_0 = {0: 1.0}
    tox_native_0 = toxicity_against(body_0, (0,), (), elements)
    assert tox_native_0 == 0.0

    # Multi-element body
    body_binary = {0: elements.mass[0] / (elements.mass[0] + elements.mass[1]),
                   1: elements.mass[1] / (elements.mass[0] + elements.mass[1])}
    tox_native_binary = toxicity_against(body_binary, (0, 1), ((0, 1, 1),), elements)
    assert tox_native_binary == 0.0

    # 2. Toxicity differs between two body compositions for the same substance
    body_a = {0: 1.0}
    body_b = {4: 1.0}  # distinct element with different mass and electronegativity

    foreign_substance_atoms = (4,)
    foreign_substance_bonds = ()

    tox_to_a = toxicity_against(body_a, foreign_substance_atoms, foreign_substance_bonds, elements)
    tox_to_b = toxicity_against(body_b, foreign_substance_atoms, foreign_substance_bonds, elements)

    # Element 4 is native to body_b (so toxicity 0.0), but foreign and reactive to body_a (> 0.0)
    assert tox_to_b == 0.0
    assert tox_to_a > 0.0
    assert tox_to_a != tox_to_b


def test_no_random_numbers(elements):
    """Calculations must be completely deterministic and use no random state."""
    atoms = (1, 2, 3)
    bonds = ((0, 1, 1), (1, 2, 2))
    body = {0: 0.3, 1: 0.7}

    results = [
        derive_properties(elements, atoms, bonds, T=1.0, energy_yield=0.5, body_composition=body)
        for _ in range(50)
    ]
    for r in results[1:]:
        np.testing.assert_array_equal(results[0], r)


def test_polarity_and_reactivity(elements):
    """Polarity reflects electronegativity difference; reactivity reflects unsaturation."""
    # Homonuclear bond has zero polarity
    homo_atoms = (0, 0)
    homo_bonds = ((0, 1, 1),)
    assert polarity(elements, homo_atoms, homo_bonds) == 0.0

    # Heteronuclear bond has non-zero polarity
    hetero_atoms = (0, 7)  # eneg difference: 4.0 - 1.0 = 3.0
    hetero_bonds = ((0, 1, 1),)
    assert polarity(elements, hetero_atoms, hetero_bonds) == pytest.approx(3.0)

    # Free atom with all valence unsaturated has high reactivity
    val4_atom = (3,)  # valence = 4, unbonded
    r_unsat = reactivity(elements, val4_atom, (), T=1.0)

    # Fully saturated molecule has lower reactivity
    sat_atoms = (0, 0)  # valence 1 each, single bond exhausts valence
    r_sat = reactivity(elements, sat_atoms, ((0, 1, 1),), T=1.0)
    assert r_unsat > r_sat
