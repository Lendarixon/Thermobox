"""Acceptance tests for Chem physics mode (Card H)."""
from collections import Counter

import numpy as np
import pytest

from thermobox.chem import Chem
from thermobox.contracts import (
    WorldConfig,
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
    Reaction,
)


def flexible_element(chem, valence=2):
    return int(np.flatnonzero(chem.elem_valence >= valence)[0])


def chain(chem, element, n, order=1):
    return chem.intern((element,) * n, tuple((i, i + 1, order) for i in range(n - 1)))


def atom_counts(chem, side):
    result = Counter()
    for cid, qty in side.items():
        for element in chem.graph(cid)[0]:
            result[element] += qty
    return result


def energy(chem, side):
    return sum(chem.formation_energy(c) * q for c, q in side.items())


def test_world_config_physics_flag():
    cfg_default = WorldConfig()
    assert cfg_default.physics is False
    cfg_physics = WorldConfig(physics=True)
    assert cfg_physics.physics is True


def test_default_mode_unchanged_matches_mlp():
    """Default mode (physics=False) is byte-identical and matches MLP forward for >= 20 compounds."""
    chem_implicit = Chem(42, 10)
    chem_explicit = Chem(42, 10, physics=False)
    assert chem_implicit.physics is False
    assert chem_explicit.physics is False
    assert chem_implicit.elements is None

    # Generate at least 20 compounds
    cids = list(range(10))
    rng = np.random.default_rng(123)
    e = flexible_element(chem_implicit, 2)
    for length in range(2, 8):
        cids.append(chain(chem_implicit, e, length))
        chain(chem_explicit, e, length)

    while len(cids) < 25:
        a = int(rng.integers(10))
        b = int(rng.integers(10))
        try:
            cid1 = chem_implicit.intern((a, b), ((0, 1, 1),))
            cid2 = chem_explicit.intern((a, b), ((0, 1, 1),))
            assert cid1 == cid2
            if cid1 not in cids:
                cids.append(cid1)
        except ValueError:
            pass

    test_cids = cids[:20]
    assert len(test_cids) == 20

    for cid in test_cids:
        p_impl = chem_implicit.properties(cid)
        p_expl = chem_explicit.properties(cid)
        np.testing.assert_array_equal(p_impl, p_expl)

        # Check against MLP forward directly
        feat = chem_implicit.features(cid)[None, :]
        mlp_props = chem_implicit._forward(feat, [cid])[2][0]
        np.testing.assert_array_equal(p_impl, mlp_props)


def test_physics_mode_deterministic():
    """Physics mode is completely deterministic given same seed."""
    c1 = Chem(105, 12, physics=True)
    c2 = Chem(105, 12, physics=True)
    assert c1.physics is True and c2.physics is True
    assert c1.elements is not None and c2.elements is not None

    for attr in ("elem_mass", "elem_valence", "elem_eneg", "elem_rarity"):
        np.testing.assert_array_equal(getattr(c1, attr), getattr(c2, attr))

    for p in ("mass", "radius", "eneg", "valence", "cp", "bond_scale"):
        np.testing.assert_array_equal(getattr(c1.elements, p), getattr(c2.elements, p))

    # Add compounds deterministically
    rng1 = np.random.default_rng(777)
    rng2 = np.random.default_rng(777)

    for _ in range(15):
        a = int(rng1.integers(12))
        b = int(rng1.integers(12))
        a2 = int(rng2.integers(12))
        b2 = int(rng2.integers(12))
        try:
            id1 = c1.intern((a, b), ((0, 1, 1),))
            id2 = c2.intern((a2, b2), ((0, 1, 1),))
            assert id1 == id2
            assert c1.formation_energy(id1) == c2.formation_energy(id2)
            np.testing.assert_array_equal(c1.properties(id1), c2.properties(id2))
        except ValueError:
            pass

    rxns1 = c1.candidate_reactions(list(range(c1.n_compounds)), rng1)
    rxns2 = c2.candidate_reactions(list(range(c2.n_compounds)), rng2)
    assert len(rxns1) == len(rxns2)
    for r1, r2 in zip(rxns1, rxns2):
        assert r1.consumes == r2.consumes
        assert r1.produces == r2.produces
        assert r1.dG == pytest.approx(r2.dG)
        assert r1.barrier == pytest.approx(r2.barrier)

    # Different seed produces different elements
    c_diff = Chem(106, 12, physics=True)
    assert not np.array_equal(c1.elem_mass, c_diff.elem_mass)


def test_toxicity_default_zero_without_body():
    """Toxicity defaults to 0 without an organism body composition."""
    chem = Chem(314, 10, physics=True)
    rng = np.random.default_rng(42)

    # Single elements
    for e in range(chem.n_elements):
        p = chem.properties(e)
        assert p[P_TOXICITY] == 0.0
        assert p[P_NUTRITION] == pytest.approx(p[P_ENERGY_YIELD])

    # Intern diverse compounds
    flex = flexible_element(chem, 2)
    for n in range(2, 6):
        cid = chain(chem, flex, n)
        p = chem.properties(cid)
        assert p[P_TOXICITY] == 0.0
        assert p[P_NUTRITION] == pytest.approx(p[P_ENERGY_YIELD])

    for _ in range(20):
        a = int(rng.integers(10))
        b = int(rng.integers(10))
        try:
            cid = chem.intern((a, b), ((0, 1, 1),))
            p = chem.properties(cid)
            assert p[P_TOXICITY] == 0.0
            assert p[P_NUTRITION] == pytest.approx(p[P_ENERGY_YIELD])
        except ValueError:
            pass


def test_500_random_reactions_conserve_atoms_mass_and_energy_in_physics():
    """Conservation tests: 500 random reactions conserve atoms, mass and energy exactly."""
    chem = Chem(52, 12, physics=True)
    rng = np.random.default_rng(993)
    e = flexible_element(chem, 3)
    pool = list(range(chem.n_elements)) + [chain(chem, e, 5)]
    completed, exo_count, endo_count = 0, 0, 0

    while completed < 500:
        reactions = chem.candidate_reactions(pool, rng)
        assert reactions
        for rxn in reactions:
            available = dict(rxn.consumes)
            original = available.copy()
            delta_e = energy(chem, rxn.produces) - energy(chem, rxn.consumes)
            energy_in = max(rxn.barrier, rxn.dG, delta_e, 0) + float(rng.uniform(0.1, 5.0))
            catalyst = rxn.catalysts[0] if completed % 2 == 0 else None
            result = chem.react(available, rxn, energy_in, catalyst)
            assert result.ok
            assert available == original
            assert result.consumed == rxn.consumes and result.produced == rxn.produces
            assert atom_counts(chem, result.consumed) == atom_counts(chem, result.produced)
            assert sum(chem.mass(c) * q for c, q in result.consumed.items()) == pytest.approx(
                sum(chem.mass(c) * q for c, q in result.produced.items())
            )
            assert result.released >= 0 and result.heat >= 0

            # Strict energy conservation: released + heat == energy_in + E(consumed) - E(produced)
            e_cons = energy(chem, result.consumed)
            e_prod = energy(chem, result.produced)
            assert result.released + result.heat == pytest.approx(energy_in + e_cons - e_prod, abs=1e-10)

            if rxn.dG < 0:
                exo_count += 1
            else:
                endo_count += 1
            completed += 1
            if completed == 500:
                break
        new = list(reactions[int(rng.integers(len(reactions)))].produces)
        pool = list(range(chem.n_elements)) + (pool[chem.n_elements:] + new)[-6:]

    assert completed == 500
    assert exo_count > 0 and endo_count > 0


def test_dg_sign_depends_on_temperature_for_entropy_increasing_reaction():
    """Dissociation (A-B -> A + B, dS > 0, dH > 0) has dG > 0 at low T and dG < 0 at high T."""
    chem = Chem(210, 10, physics=True)
    e = flexible_element(chem, 2)
    cid = chain(chem, e, 2)
    atoms, bonds = chem.graph(cid)

    # Split reaction: cid -> e + e (1 particle -> 2 particles)
    dh = (2 * chem.formation_energy(e)) - chem.formation_energy(cid)
    assert dh > 0  # Endothermic bond breaking

    # Low temperature (entropy term small, dG dominated by dH > 0)
    chem.temperature = 0.02
    rxn_cold = chem._reaction({cid: 1}, [e, e], catalysts=())
    assert rxn_cold.dG > 0

    # High temperature (T*dS > dH, dG becomes negative)
    chem.temperature = 15.0
    rxn_hot = chem._reaction({cid: 1}, [e, e], catalysts=())
    assert rxn_hot.dG < 0

    # Check the actual zero of dH - T*dS, rather than computing an unused value.
    from thermobox.physics.thermo import entropy_change
    t_flip = dh / entropy_change(1, 2, len(atoms))
    assert chem._reaction({cid: 1}, [e, e], (), T=t_flip).dG == pytest.approx(0.0, abs=1e-10)
    assert rxn_cold.dG > rxn_hot.dG


def test_density_and_hardness_trends_in_physics_mode():
    """Physical trends: higher bond order -> higher hardness; heavier elements -> higher density."""
    chem = Chem(404, 12, physics=True)
    flex = int(np.flatnonzero(chem.elem_valence >= 3)[0])

    # 1. Hardness increases with bond order (order 1 < order 2 < order 3)
    b1 = chem.intern((flex, flex), ((0, 1, 1),))
    b2 = chem.intern((flex, flex), ((0, 1, 2),))
    b3 = chem.intern((flex, flex), ((0, 1, 3),))

    p1, p2, p3 = chem.properties(b1), chem.properties(b2), chem.properties(b3)
    assert p1[P_HARDNESS] < p2[P_HARDNESS] < p3[P_HARDNESS]
    assert 0.0 <= p1[P_HARDNESS] <= 1.0
    assert 0.0 <= p3[P_HARDNESS] <= 1.0

    # 2. Heavier elements and dimers have higher density
    e_light = 0
    e_heavy = chem.n_elements - 1
    assert chem.elements.mass[e_heavy] > chem.elements.mass[e_light]

    p_light = chem.properties(e_light)
    p_heavy = chem.properties(e_heavy)
    assert p_heavy[P_DENSITY] > p_light[P_DENSITY]

    d_light = chem.intern((e_light, e_light), ((0, 1, 1),))
    d_heavy = chem.intern((e_heavy, e_heavy), ((0, 1, 1),))
    assert chem.properties(d_heavy)[P_DENSITY] > chem.properties(d_light)[P_DENSITY]


def test_temperature_settable_and_property_caching():
    """Exact-temperature cache must not depend on which nearby temperature came first."""
    chem = Chem(55, 10, physics=True)
    assert chem.temperature == 1.0

    cid = chem.intern((0, 1), ((0, 1, 1),))

    chem.temperature = 1.0001
    p1 = chem.properties(cid)
    chem.temperature = 1.0004
    p2 = chem.properties(cid)
    assert (cid, 1.0001) in chem._phys_prop_cache
    assert (cid, 1.0004) in chem._phys_prop_cache
    assert len(chem._phys_prop_cache) == 2
    assert p2[P_STABILITY] < p1[P_STABILITY]

    # Change temperature significantly
    chem.temperature = 3.0
    p3 = chem.properties(cid)
    assert (cid, 3.0) in chem._phys_prop_cache
    assert len(chem._phys_prop_cache) == 3

    # Higher temperature reduces stability and increases melting threshold
    assert p3[P_STABILITY] < p1[P_STABILITY]
    assert p3[P_THRESHOLD] > p1[P_THRESHOLD]


def test_rate_factor_arrhenius():
    """Arrhenius rate factor available through rate_factor(rxn, T)."""
    chem = Chem(70, 10, physics=True)
    cid = chem.intern((0, 1), ((0, 1, 1),))
    rxn = chem._reaction({cid: 1}, [0, 1], catalysts=())

    rf_default = chem.rate_factor(rxn)
    rf_cold = chem.rate_factor(rxn, T=0.5)
    rf_hot = chem.rate_factor(rxn, T=5.0)

    assert rf_cold < rf_default < rf_hot

    # Higher barrier gives lower rate factor at same T
    rxn_high_barrier = Reaction(rxn.consumes, rxn.produces, rxn.dG, rxn.barrier + 5.0)
    assert chem.rate_factor(rxn_high_barrier, T=1.0) < chem.rate_factor(rxn, T=1.0)


def test_react_with_optional_temperature():
    """react accepts optional T and validates thermodynamic consistency."""
    chem = Chem(90, 10, physics=True)
    cid = chem.intern((0, 1), ((0, 1, 1),))
    rxn = chem._reaction({cid: 1}, [0, 1], catalysts=())
    delta_e = energy(chem, rxn.produces) - energy(chem, rxn.consumes)
    energy_in = max(rxn.barrier, rxn.dG, delta_e, 0) + 2.0

    res = chem.react({cid: 1}, rxn, energy_in, T=2.0)
    assert res.ok
    assert res.released + res.heat == pytest.approx(
        energy_in + chem.formation_energy(cid) - (chem.formation_energy(0) + chem.formation_energy(1)),
        abs=1e-10,
    )

    # Non-positive temperature fails
    assert not chem.react({cid: 1}, rxn, energy_in, T=0.0).ok
    assert not chem.react({cid: 1}, rxn, energy_in, T=-1.0).ok
