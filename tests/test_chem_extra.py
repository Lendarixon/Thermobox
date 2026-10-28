"""Extra seeded property and edge-case tests for thermobox.chem."""
from __future__ import annotations

import sys
import types


from collections import Counter
import numpy as np
import pytest

from thermobox.chem import Chem
from thermobox.contracts import (
    MAX_ATOMS, MAX_ELEMENTS, MIN_ELEMENTS, PROP_DIM,
    P_ENERGY_YIELD, P_HARDNESS, P_DENSITY, P_POWER, P_DEFENSE,
    P_THRESHOLD, P_RETENTION, P_TOXICITY, Reaction,
)


def flexible_element(chem: Chem, valence: int = 2) -> int:
    idx = np.flatnonzero(chem.elem_valence >= valence)
    if len(idx) == 0:
        raise ValueError(f"No element with valence >= {valence}")
    return int(idx[0])


def chain(chem: Chem, element: int, n: int, order: int = 1) -> int:
    return chem.intern((element,) * n, tuple((i, i + 1, order) for i in range(n - 1)))


def test_canonicalization_permuted_trees_and_heterocycles():
    rng = np.random.default_rng(42)
    chem = Chem(101, 12)
    e1 = flexible_element(chem, valence=3)
    e2 = (e1 + 1) % chem.n_elements

    # Branched star: center e1 connected to 3 arms of e2
    star_atoms = (e1, e2, e2, e2)
    star_bonds = ((0, 1, 1), (0, 2, 1), (0, 3, 1))
    expected_star = chem.intern(star_atoms, star_bonds)

    for _ in range(25):
        p = rng.permutation(len(star_atoms))
        inv_p = {p[i]: i for i in range(len(star_atoms))}
        perm_atoms = tuple(star_atoms[p[i]] for i in range(len(star_atoms)))
        perm_bonds = tuple(
            (min(inv_p[u], inv_p[v]), max(inv_p[u], inv_p[v]), order)
            for u, v, order in star_bonds
        )
        assert chem.intern(perm_atoms, perm_bonds) == expected_star

    # Heterocycle (5-ring with alternating elements)
    if chem.elem_valence[e2] >= 2:
        ring_atoms = (e1, e2, e1, e2, e2)
        ring_bonds = ((0, 1, 1), (1, 2, 1), (2, 3, 1), (3, 4, 1), (0, 4, 1))
        expected_ring = chem.intern(ring_atoms, ring_bonds)

        for _ in range(25):
            p = rng.permutation(len(ring_atoms))
            inv_p = {p[i]: i for i in range(len(ring_atoms))}
            perm_atoms = tuple(ring_atoms[p[i]] for i in range(len(ring_atoms)))
            perm_bonds = tuple(
                (min(inv_p[u], inv_p[v]), max(inv_p[u], inv_p[v]), order)
                for u, v, order in ring_bonds
            )
            assert chem.intern(perm_atoms, perm_bonds) == expected_ring


def test_canonicalization_multibond_isomers():
    rng = np.random.default_rng(123)
    chem = Chem(303, 10)
    e = flexible_element(chem, valence=4)

    # 4-ring with one double bond and three single bonds
    atoms = (e, e, e, e)
    bonds = ((0, 1, 2), (1, 2, 1), (2, 3, 1), (0, 3, 1))
    cid_orig = chem.intern(atoms, bonds)

    for _ in range(20):
        p = rng.permutation(4)
        inv_p = {p[i]: i for i in range(4)}
        p_atoms = tuple(atoms[p[i]] for i in range(4))
        p_bonds = tuple(
            (min(inv_p[u], inv_p[v]), max(inv_p[u], inv_p[v]), order)
            for u, v, order in bonds
        )
        assert chem.intern(p_atoms, p_bonds) == cid_orig

    # Triple bond vs double bond vs single bond
    cid_triple = chem.intern((e, e), ((0, 1, 3),))
    cid_double = chem.intern((e, e), ((0, 1, 2),))
    cid_single = chem.intern((e, e), ((0, 1, 1),))
    assert len({cid_triple, cid_double, cid_single}) == 3


def test_valence_limits_rejected():
    rng = np.random.default_rng(456)
    chem = Chem(202, 12)

    for e in range(chem.n_elements):
        v = int(chem.elem_valence[e])
        # Exceeding valence with (v + 1) single bonds
        atoms_exceed = (e,) + tuple(int(rng.integers(chem.n_elements)) for _ in range(v + 1))
        bonds_exceed = tuple((0, i + 1, 1) for i in range(v + 1))
        with pytest.raises(ValueError, match="valence exceeded"):
            chem.intern(atoms_exceed, bonds_exceed)

        # Exceeding valence with double/triple bonds when valence is low
        if v == 1:
            with pytest.raises(ValueError, match="valence exceeded"):
                chem.intern((e, e), ((0, 1, 2),))
            with pytest.raises(ValueError, match="valence exceeded"):
                chem.intern((e, e), ((0, 1, 3),))
        elif v == 2:
            with pytest.raises(ValueError, match="valence exceeded"):
                chem.intern((e, e), ((0, 1, 3),))
            with pytest.raises(ValueError, match="valence exceeded"):
                chem.intern((e, e, e), ((0, 1, 2), (0, 2, 1)))


def test_valence_limits_exact_saturation_accepted():
    chem = Chem(205, 10)
    for e in range(chem.n_elements):
        v = int(chem.elem_valence[e])
        if v == 1:
            cid = chem.intern((e, e), ((0, 1, 1),))
            assert chem.graph(cid)[0] == (e, e)
        elif v >= 2:
            atoms = (e,) * (v + 1)
            bonds = tuple((0, i, 1) for i in range(1, v + 1))
            cid = chem.intern(atoms, bonds)
            assert len(chem.graph(cid)[0]) == v + 1


def test_mass_conservation_in_react():
    rng = np.random.default_rng(777)
    chem = Chem(701, 10)
    e = flexible_element(chem, valence=3)
    pool = list(range(chem.n_elements)) + [chain(chem, e, 3), chain(chem, e, 4)]

    for _ in range(50):
        reactions = chem.candidate_reactions(pool, rng)
        for rxn in reactions:
            energy_in = max(rxn.barrier, rxn.dG, 0.0) + float(rng.uniform(0.1, 5.0))
            res = chem.react(dict(rxn.consumes), rxn, energy_in)
            if res.ok:
                mass_consumed = sum(chem.mass(c) * q for c, q in res.consumed.items())
                mass_produced = sum(chem.mass(c) * q for c, q in res.produced.items())
                assert np.isclose(mass_consumed, mass_produced, rtol=1e-6, atol=1e-6)


def test_atom_count_conservation_in_react():
    rng = np.random.default_rng(888)
    chem = Chem(702, 10)
    e = flexible_element(chem, valence=3)
    pool = list(range(chem.n_elements)) + [chain(chem, e, 4)]

    for _ in range(50):
        reactions = chem.candidate_reactions(pool, rng)
        for rxn in reactions:
            energy_in = max(rxn.barrier, rxn.dG, 0.0) + float(rng.uniform(0.1, 5.0))
            res = chem.react(dict(rxn.consumes), rxn, energy_in)
            if res.ok:
                consumed_counts = Counter()
                for c, q in res.consumed.items():
                    for atom in chem.graph(c)[0]:
                        consumed_counts[atom] += q
                produced_counts = Counter()
                for c, q in res.produced.items():
                    for atom in chem.graph(c)[0]:
                        produced_counts[atom] += q
                assert consumed_counts == produced_counts


def test_energy_accounting_conservation_law():
    rng = np.random.default_rng(999)
    chem = Chem(801, 10)
    e = flexible_element(chem, valence=3)
    pool = list(range(chem.n_elements)) + [chain(chem, e, 3)]

    tested_count = 0
    for _ in range(100):
        reactions = chem.candidate_reactions(pool, rng)
        for rxn in reactions:
            energy_in = max(rxn.barrier, rxn.dG, 0.0) + float(rng.uniform(0.0, 10.0))
            res = chem.react(dict(rxn.consumes), rxn, energy_in)
            if res.ok:
                e_consumed = sum(chem.formation_energy(c) * q for c, q in res.consumed.items())
                e_produced = sum(chem.formation_energy(c) * q for c, q in res.produced.items())
                # Energy conservation: energy_in + e_consumed == released + heat + e_produced
                lhs = energy_in + e_consumed
                rhs = res.released + res.heat + e_produced
                assert np.isclose(lhs, rhs, rtol=1e-6, atol=1e-6)
                assert res.released >= 0.0
                assert res.heat >= 0.0
                tested_count += 1
        if tested_count >= 50:
            break
    assert tested_count >= 50


def test_energy_accounting_insufficient_energy_and_catalysts():
    chem = Chem(802, 10)
    e = flexible_element(chem, valence=2)
    dimer = chain(chem, e, 2)
    dg = chem.formation_energy(dimer)

    if dg < 0:
        exo = Reaction({e: 2}, {dimer: 1}, dg, barrier=4.0, catalysts=(e,))
    else:
        exo = Reaction({dimer: 1}, {e: 2}, -dg, barrier=4.0, catalysts=(e,))

    # Without catalyst, barrier is 4.0
    assert not chem.react(exo.consumes, exo, 3.5, catalyst=None).ok
    # With catalyst, barrier is halved to 2.0
    res_cat = chem.react(exo.consumes, exo, 2.5, catalyst=e)
    assert res_cat.ok
    assert res_cat.heat > 0.0

    # Negative energy input or NaN must fail
    assert not chem.react(exo.consumes, exo, -0.1).ok
    assert not chem.react(exo.consumes, exo, float("nan")).ok


def test_determinism_per_seed():
    rng_a = np.random.default_rng(555)
    rng_b = np.random.default_rng(555)
    chem1 = Chem(seed=1337, n_elements=10)
    chem2 = Chem(seed=1337, n_elements=10)
    chem_diff = Chem(seed=1338, n_elements=10)

    # Identical seed -> identical elemental properties
    for attr in ("elem_mass", "elem_valence", "elem_eneg", "elem_rarity"):
        np.testing.assert_array_equal(getattr(chem1, attr), getattr(chem2, attr))
    # Different seed -> distinct parameters
    assert not np.array_equal(chem1.elem_mass, chem_diff.elem_mass)

    # Identical neural parameters
    for k in chem1.prop_params:
        np.testing.assert_array_equal(chem1.prop_params[k], chem2.prop_params[k])

    # Interning compounds produces identical cids and graphs
    e = flexible_element(chem1, valence=2)
    cid1 = chain(chem1, e, 4)
    cid2 = chain(chem2, e, 4)
    assert cid1 == cid2
    assert chem1.graph(cid1) == chem2.graph(cid2)

    # Deterministic reactions with identical RNG streams
    cids = list(range(chem1.n_compounds))
    rxns1 = chem1.candidate_reactions(cids, rng_a)
    rxns2 = chem2.candidate_reactions(cids, rng_b)
    assert rxns1 == rxns2


@pytest.mark.xfail(reason='assembly index allows subgraph reuse (doubling) so it is not monotone in size by design; Assembly Theory', strict=False)
def test_assembly_index_monotonic_with_size():
    chem = Chem(901, 10)
    e = flexible_element(chem, valence=2)

    # Test monotonic property: size n vs size n+1
    chain_indices = [chem.assembly_index(chain(chem, e, n)) for n in range(1, 13)]
    for i in range(len(chain_indices) - 1):
        assert chain_indices[i] <= chain_indices[i + 1], (
            f"assembly_index not monotonic: chain size {i + 1} has index {chain_indices[i]}, "
            f"while chain size {i + 2} has index {chain_indices[i + 1]}"
        )


def test_properties_smooth_small_vs_large_graph_edits():
    chem = Chem(404, 10)
    e = flexible_element(chem, valence=2)

    c2 = chain(chem, e, 2)
    c5 = chain(chem, e, 5)
    c6 = chain(chem, e, 6)
    c10 = chain(chem, e, 10)

    p2 = chem.properties(c2)
    p5 = chem.properties(c5)
    p6 = chem.properties(c6)
    p10 = chem.properties(c10)

    # Small edit (5-chain -> 6-chain, diff = 1 atom)
    # Large edit (2-chain -> 10-chain, diff = 8 atoms)
    diff_small_raw = np.linalg.norm(p6[1:] - p5[1:])
    diff_large_raw = np.linalg.norm(p10[1:] - p2[1:])
    assert diff_small_raw < diff_large_raw

    # Feature vector distances
    feat_small = np.linalg.norm(chem.features(c6) - chem.features(c5))
    feat_large = np.linalg.norm(chem.features(c10) - chem.features(c2))
    assert feat_small < feat_large


def test_threshold_gate_behavior_and_sharpness():
    chem = Chem(505, 10)
    e = flexible_element(chem, valence=2)
    cid = chain(chem, e, 3)

    props = chem.properties(cid)
    thresh = float(props[P_THRESHOLD])
    hard = float(props[P_HARDNESS])

    # Exactly 0.5 at threshold
    assert chem.threshold_gate(cid, thresh) == pytest.approx(0.5)

    # Monotonicity
    xs = np.linspace(-2.0, 2.0, 50)
    ys = [chem.threshold_gate(cid, x) for x in xs]
    for i in range(len(ys) - 1):
        assert ys[i] <= ys[i + 1]

    # Bounds in (0, 1)
    assert 0.0 < min(ys) and max(ys) < 1.0

    # Vectorized evaluation consistency
    arr_out = chem.threshold_gate(cid, xs)
    np.testing.assert_allclose(arr_out, ys)


def test_retained_state_behavior_and_convergence():
    chem = Chem(606, 10)
    e = flexible_element(chem, valence=2)
    cid = chain(chem, e, 3)

    props = chem.properties(cid)
    retention = float(props[P_RETENTION])
    thresh = float(props[P_THRESHOLD])

    # Step response difference equals retention
    diff = chem.retained_state(cid, 1.0, thresh) - chem.retained_state(cid, 0.0, thresh)
    assert diff == pytest.approx(retention)

    # Fixed point: when prev == threshold_gate(cid, x)
    gate_val = chem.threshold_gate(cid, thresh)
    assert chem.retained_state(cid, gate_val, thresh) == pytest.approx(gate_val)

    # Dynamic convergence to gate target under constant input
    state = 0.0
    target = chem.threshold_gate(cid, 1.0)
    for _ in range(150):
        state = chem.retained_state(cid, state, 1.0)
    assert state == pytest.approx(target, abs=1e-5)


def test_chem_contract_boundary_conditions():
    # Valid bounds for n_elements are MIN_ELEMENTS..MAX_ELEMENTS
    for bad_n in (MIN_ELEMENTS - 1, MAX_ELEMENTS + 1, -1, 10.5):
        with pytest.raises(ValueError):
            Chem(seed=1, n_elements=bad_n)

    chem = Chem(seed=1, n_elements=8)
    # Invalid compound IDs raise ValueError across all inspection methods
    for bad_cid in (-1, chem.n_compounds, chem.n_compounds + 10, 2.5):
        with pytest.raises(ValueError, match="unknown compound id"):
            chem.graph(bad_cid)
        with pytest.raises(ValueError, match="unknown compound id"):
            chem.mass(bad_cid)
        with pytest.raises(ValueError, match="unknown compound id"):
            chem.properties(bad_cid)
        with pytest.raises(ValueError, match="unknown compound id"):
            chem.features(bad_cid)
        with pytest.raises(ValueError, match="unknown compound id"):
            chem.assembly_index(bad_cid)
