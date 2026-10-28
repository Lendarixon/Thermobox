"""Chemistry acceptance tests; no dependencies on parallel worker modules."""
from collections import Counter

import numpy as np
import pytest

from thermobox.chem import Chem
from thermobox.contracts import (
    MAX_ATOMS, PROP_DIM, P_ENERGY_YIELD, P_HARDNESS, P_DENSITY,
    P_POWER, P_DEFENSE, P_THRESHOLD, P_RETENTION, P_TOXICITY, Reaction,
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


def permuted(atoms, bonds, order):
    inverse = {old: new for new, old in enumerate(order)}
    return (tuple(atoms[i] for i in order),
            tuple((inverse[j], inverse[i], o) for i, j, o in reversed(bonds)))


def test_elements_and_determinism():
    a, b = Chem(123, 10), Chem(123, 10)
    assert a.n_compounds == a.n_elements == 10
    for name in ("elem_mass", "elem_valence", "elem_eneg", "elem_rarity"):
        np.testing.assert_array_equal(getattr(a, name), getattr(b, name))
    for name in a.prop_params:
        np.testing.assert_array_equal(a.prop_params[name], b.prop_params[name])
    assert a.elem_mass.dtype == np.float32
    assert a.elem_valence.dtype == np.int8
    assert np.all((a.elem_mass >= 1) & (a.elem_mass <= 30))
    assert np.all((a.elem_valence >= 1) & (a.elem_valence <= 4))
    assert np.all((a.elem_rarity > 0) & (a.elem_rarity <= 1))
    assert not np.array_equal(a.elem_mass, Chem(124, 10).elem_mass)
    for e in range(10):
        assert a.intern((e,), ()) == e
        assert a.graph(e) == ((e,), ())
        assert a.mass(e) == a.elem_mass[e]
        assert a.formation_energy(e) == a.exergy_value(e) == 0
    for n in (7, 17, 8.5):
        with pytest.raises(ValueError):
            Chem(1, n)
    assert Chem(1, 8).n_elements == 8
    assert Chem(1, 16).n_elements == 16


def test_canonicalization_permutations_and_wl_collision():
    chem = Chem(9, 16)
    e = flexible_element(chem, 3)
    # Triangular prism and K3,3 are connected, cubic, and WL-indistinguishable.
    prism = ((0, 1, 1), (1, 2, 1), (2, 0, 1), (3, 4, 1),
             (4, 5, 1), (5, 3, 1), (0, 3, 1), (1, 4, 1), (2, 5, 1))
    bipartite = tuple((i, j, 1) for i in range(3) for j in range(3, 6))
    p = chem.intern((e,) * 6, prism)
    b = chem.intern((e,) * 6, bipartite)
    assert p != b
    rng = np.random.default_rng(778)
    graphs = [chem.graph(p), chem.graph(b)]
    ring = chem.intern((e,) * MAX_ATOMS,
                       tuple((i, (i + 1) % MAX_ATOMS, 1) for i in range(MAX_ATOMS)))
    graphs.append(chem.graph(ring))
    other = (e + 1) % chem.n_elements
    mixed = chem.intern((e, other, e), ((0, 1, 1), (0, 2, 1)))
    graphs.append(chem.graph(mixed))
    before = chem.n_compounds
    for atoms, bonds in graphs:
        expected = chem.intern(atoms, bonds)
        for _ in range(30):
            assert chem.intern(*permuted(atoms, bonds, rng.permutation(len(atoms)))) == expected
    assert chem.n_compounds == before
    double = chem.intern((e, e), ((0, 1, 2),))
    assert double != chain(chem, e, 2)


@pytest.mark.parametrize("atoms,bonds", [
    ((), ()), ((0,) * (MAX_ATOMS + 1), ()), ((-1,), ()), ((100,), ()),
    ((0.5,), ()), ((0, 0), ()), ((0, 0), ((0, 0, 1),)),
    ((0, 0), ((0, 2, 1),)), ((0, 0), ((0, 1, 0),)),
    ((0, 0), ((0, 1, 4),)), ((0, 0), ((0, 1, 1.5),)),
    ((0, 0), ((0, 1, 1), (1, 0, 1))),
])
def test_invalid_graphs(atoms, bonds):
    chem = Chem(11, 8)
    with pytest.raises(ValueError):
        chem.intern(atoms, bonds)
    assert chem.n_compounds == chem.n_elements


def test_valence_and_invalid_ids():
    chem = Chem(11, 8)
    e = int(np.argmin(chem.elem_valence))
    n = int(chem.elem_valence[e]) + 2
    with pytest.raises(ValueError):
        chem.intern((e,) * n, tuple((0, i, 1) for i in range(1, n)))
    for method in (chem.graph, chem.mass, chem.features, chem.properties,
                   chem.formation_energy, chem.assembly_index):
        for bad in (-1, chem.n_compounds, 0.5):
            with pytest.raises(ValueError):
                method(bad)


def test_fixed_energy_formula_and_derived_properties():
    chem = Chem(12, 10)
    e = flexible_element(chem)
    cid = chain(chem, e, 5)
    atoms, bonds = chem.graph(cid)
    expected = sum(o * (0.08 * np.sqrt(float(chem.elem_mass[atoms[i]]) *
                                    float(chem.elem_mass[atoms[j]])) - 1.6
                        - 0.6 * (float(chem.elem_eneg[atoms[i]]) -
                                 float(chem.elem_eneg[atoms[j]]))**2)
                   for i, j, o in bonds) - 0.18 * len(atoms) * np.log(len(atoms))
    assert chem.formation_energy(cid) == pytest.approx(expected)
    p = chem.properties(cid)
    assert p.dtype == np.float32 and p.shape == (PROP_DIM,)
    assert p[P_ENERGY_YIELD] == pytest.approx(max(0, -expected))
    assert chem.exergy_value(cid) == pytest.approx(p[P_ENERGY_YIELD])
    assert p[P_POWER] == pytest.approx(p[P_HARDNESS] * (0.25 + 0.5 * p[P_DENSITY])
                                      + 0.25 * p[0] / (1 + p[0]))
    assert p[P_DEFENSE] == pytest.approx(p[P_HARDNESS] * (0.4 + 0.6 * p[P_DENSITY]))
    features = chem.features(cid)
    assert features.dtype == np.float32 and features.shape == (8,)
    features[:] = 100
    assert np.all(chem.features(cid) <= 1)


def test_property_smoothness_and_hysteresis():
    chem = Chem(7, 12)
    e = flexible_element(chem)
    a, b = chain(chem, e, 5), chain(chem, e, 6)
    assert np.linalg.norm(chem.features(a) - chem.features(b)) < 0.12
    pa, pb = chem.properties(a), chem.properties(b)
    assert np.max(np.abs(pa[1:] - pb[1:])) < 0.08
    threshold, retention = float(pa[P_THRESHOLD]), float(pa[P_RETENTION])
    assert 0 < threshold < 1 and 0 < retention < 1
    assert chem.threshold_gate(a, threshold) == pytest.approx(0.5)
    assert chem.threshold_gate(a, 0) < chem.threshold_gate(a, 1)
    lo, hi = chem.retained_state(a, 0, threshold), chem.retained_state(a, 1, threshold)
    assert hi - lo == pytest.approx(retention)
    state = 1.0
    for _ in range(100):
        state = chem.retained_state(a, state, 0)
    assert state == pytest.approx(chem.threshold_gate(a, 0), abs=1e-6)
    np.testing.assert_allclose(chem.threshold_gate(a, np.array([0, threshold, 1]))[1], 0.5)


def test_fit_learns_without_changing_energy_and_is_deterministic():
    a, b, teacher = Chem(14, 10), Chem(14, 10), Chem(14, 10)
    e = flexible_element(a)
    cids = list(range(10))
    for n in (2, 3, 4, 5):
        cids.append(chain(a, e, n))
        assert chain(b, e, n) == cids[-1]
        assert chain(teacher, e, n) == cids[-1]
    teacher.prop_params["b2"][P_TOXICITY] += 2
    teacher.prop_params["b2"][P_THRESHOLD] -= 1.5
    teacher.prop_params["b2"][P_HARDNESS] += 1
    targets = np.stack([teacher.properties(c) for c in cids])
    before = np.mean((np.stack([a.properties(c) for c in cids]) - targets)**2)
    energies = [a.formation_energy(c) for c in cids]
    a.fit(cids, targets, lr=1.0, steps=800)
    b.fit(cids, targets, lr=1.0, steps=800)
    after = np.mean((np.stack([a.properties(c) for c in cids]) - targets)**2)
    assert after < before * 0.1
    assert energies == [a.formation_energy(c) for c in cids]
    for c in cids:
        np.testing.assert_array_equal(a.properties(c), b.properties(c))
    with pytest.raises(ValueError):
        a.fit([], [], 0.1, 1)


def test_reaction_gates_catalyst_and_forcing():
    chem = Chem(3, 10)
    e = flexible_element(chem)
    dimer = chain(chem, e, 2)
    dg = chem.formation_energy(dimer)
    if dg < 0:
        exo = Reaction({e: 2}, {dimer: 1}, dg, 2.0, (e,))
    else:
        exo = Reaction({dimer: 1}, {e: 2}, -dg, 2.0, (e,))
    assert not chem.react(exo.consumes, exo, 1.0, None).ok
    assert not chem.react(exo.consumes, exo, 1.0, (e + 1) % 10).ok
    result = chem.react(exo.consumes, exo, 1.0, e)
    assert result.ok and result.heat > 0
    assert result.released + result.heat == pytest.approx(1 - exo.dG)
    assert not chem.react({}, exo, 10, e).ok
    assert not chem.react(exo.consumes, exo, -1, e).ok
    assert not chem.react(exo.consumes, exo, np.nan, e).ok
    endo = Reaction(exo.produces, exo.consumes, -exo.dG, 100.0)
    assert not chem.react(endo.consumes, endo, endo.dG * 0.99, None).ok
    result = chem.react(endo.consumes, endo, endo.dG, None)
    assert result.ok and result.released == result.heat == 0
    neutral = Reaction({e: 1}, {e: 1}, 0, 100)
    assert chem.react(neutral.consumes, neutral, 0, None).ok
    bad = Reaction({e: 1}, {dimer: 1}, dg, 0)
    assert not chem.react(bad.consumes, bad, 100, None).ok
    forged = Reaction(exo.consumes, exo.produces, exo.dG - 10, 0)
    assert not chem.react(forged.consumes, forged, 100, None).ok
    bad_count = Reaction({e: 0.5}, {e: 0.5}, 0, 0)
    assert not chem.react({e: 1}, bad_count, 10, None).ok


def test_2000_random_reactions_conserve_atoms_mass_and_energy():
    chem = Chem(52, 12)
    rng = np.random.default_rng(993)
    e = flexible_element(chem, 3)
    pool = list(range(chem.n_elements)) + [chain(chem, e, 5)]
    completed, exo_count, endo_count = 0, 0, 0
    while completed < 2000:
        reactions = chem.candidate_reactions(pool, rng)
        assert reactions
        for rxn in reactions:
            available = dict(rxn.consumes)
            original = available.copy()
            energy_in = max(rxn.barrier, rxn.dG, 0) + float(rng.uniform(0, 5))
            catalyst = rxn.catalysts[0] if completed % 2 == 0 else None
            result = chem.react(available, rxn, energy_in, catalyst)
            assert result.ok
            assert available == original
            assert result.consumed == rxn.consumes and result.produced == rxn.produces
            assert atom_counts(chem, result.consumed) == atom_counts(chem, result.produced)
            assert sum(chem.mass(c) * q for c, q in result.consumed.items()) == sum(
                chem.mass(c) * q for c, q in result.produced.items())
            assert rxn.dG == pytest.approx(energy(chem, result.produced) - energy(chem, result.consumed))
            assert result.released >= 0 and result.heat >= 0
            assert result.released + result.heat == pytest.approx(
                energy_in + energy(chem, result.consumed) - energy(chem, result.produced), abs=1e-10)
            if rxn.dG < 0:
                exo_count += 1
                assert result.heat > 0
            else:
                endo_count += 1
            completed += 1
            if completed == 2000:
                break
        new = list(reactions[int(rng.integers(len(reactions)))].produces)
        pool = list(range(chem.n_elements)) + (pool[chem.n_elements:] + new)[-6:]
    assert exo_count > 100 and endo_count > 100


def test_candidate_rewrites_exploration_and_rng_determinism():
    a, b = Chem(33, 10), Chem(33, 10)
    e = flexible_element(a, 3)
    compound = chain(a, e, 4)
    assert chain(b, e, 4) == compound
    ring = a.intern((e,) * 4, ((0, 1, 1), (1, 2, 1), (2, 3, 1), (3, 0, 1)))
    assert b.intern(*a.graph(ring)) == ring
    ra, rb = np.random.default_rng(99), np.random.default_rng(99)
    cids = [e, compound, ring]
    seen_combine = seen_split = seen_order = False
    for _ in range(20):
        first, second = a.candidate_reactions(cids, ra), b.candidate_reactions(cids, rb)
        assert first == second
        assert a.n_compounds == b.n_compounds
        for r in first:
            seen_combine |= sum(r.consumes.values()) == 2
            seen_split |= sum(r.produces.values()) == 2
            if sum(r.consumes.values()) == sum(r.produces.values()) == 1:
                x, y = next(iter(r.consumes)), next(iter(r.produces))
                seen_order |= (len(a.graph(x)[0]) == len(a.graph(y)[0]) and
                               len(a.graph(x)[1]) == len(a.graph(y)[1]))
        assert a.explore_random(cids, ra) == b.explore_random(cids, rb)
    assert seen_combine and seen_split and seen_order
    assert a.candidate_reactions([], ra) == []
    assert a.explore_random([], ra) is None


def test_assembly_reuses_subgraphs_without_interning_fragments():
    chem = Chem(7, 12)
    e = flexible_element(chem)
    dimer, tetramer, octamer = [chain(chem, e, n) for n in (2, 4, 8)]
    before = chem.n_compounds
    assert chem.assembly_index(e) == 0
    assert chem.assembly_index(dimer) == 1
    assert chem.assembly_index(tetramer) == 2
    assert chem.assembly_index(octamer) == 3
    assert chem.assembly_index(octamer) == 3
    assert chem.n_compounds == before
