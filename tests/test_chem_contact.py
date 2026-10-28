"""General bond-exchange operator: balance, validity, determinism, cache."""
from collections import Counter

import numpy as np
import pytest

from thermobox.chem import Chem


def flexible(chem, v=2):
    idx = np.flatnonzero(chem.elem_valence >= v)
    assert len(idx)
    return int(idx[0])


def elem_counts(chem, side):
    out = Counter()
    for cid, q in side.items():
        for e in chem.graph(cid)[0]:
            out[e] += q
    return out


def check_valence(chem, cid):
    atoms, bonds = chem.graph(cid)
    used = [0] * len(atoms)
    for i, j, o in bonds:
        used[i] += o
        used[j] += o
    for k, e in enumerate(atoms):
        assert used[k] <= int(chem.elem_valence[e])
    # connectivity: intern guarantees single component; verify via BFS
    adj = [[] for _ in range(len(atoms))]
    for i, j, _o in bonds:
        adj[i].append(j)
        adj[j].append(i)
    seen = {0}
    stack = [0]
    while stack:
        v = stack.pop()
        for w in adj[v]:
            if w not in seen:
                seen.add(w)
                stack.append(w)
    assert len(seen) == len(atoms)


def all_homodimers(chem):
    out = []
    for e in range(chem.n_elements):
        if int(chem.elem_valence[e]) >= 1:
            out.append(chem.intern((e, e), ((0, 1, 1),)))
    return out


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_exchange_balanced_valence_nonnoop_e10(seed):
    chem = Chem(seed, 10)
    dimers = all_homodimers(chem)
    assert len(dimers) == 10
    n_rxns = 0
    for a in dimers:
        for b in dimers:
            rxns = chem.exchange_reactions(a, b)
            for r in rxns:
                assert elem_counts(chem, r.consumes) == elem_counts(chem, r.produces)
                assert tuple(sorted(r.consumes.items())) != tuple(sorted(r.produces.items()))
                for c in list(r.consumes) + list(r.produces):
                    check_valence(chem, c)
                assert np.isfinite(r.dG) and np.isfinite(r.barrier)
                n_rxns += 1
    assert n_rxns > 0


@pytest.mark.parametrize("n_elements", [8, 16])
def test_exchange_across_element_tables(n_elements):
    chem = Chem(5, n_elements)
    dimers = all_homodimers(chem)
    # no element is special-cased: every homodimer pair yields the symmetric
    # cross product 2x(A--B) as one of the routes (valence 1 allows it)
    for a in dimers[:4]:
        for b in dimers[:4]:
            rxns = chem.exchange_reactions(a, b)
            atoms_a = chem.graph(a)[0]
            atoms_b = chem.graph(b)[0]
            if len(set(atoms_a)) == 1 and len(set(atoms_b)) == 1 and atoms_a[0] != atoms_b[0]:
                ea, eb = atoms_a[0], atoms_b[0]
                cross = chem.intern((ea, eb), ((0, 1, 1),))
                assert any(r.produces == {cross: 2} for r in rxns)
            for r in rxns:
                assert elem_counts(chem, r.consumes) == elem_counts(chem, r.produces)


def test_exchange_indexing_independence():
    chem = Chem(9, 10)
    e = flexible(chem, 2)
    o = (e + 1) % chem.n_elements
    atoms = (e, o, e)
    bonds = ((0, 1, 1), (1, 2, 1))
    c1 = chem.intern(atoms, bonds)
    # permuted input order interns to the same cid
    c2 = chem.intern((o, e, e), ((0, 1, 1), (0, 2, 1)))
    assert c1 == c2
    d = chem.intern((o, o), ((0, 1, 1),))
    r1 = chem.exchange_reactions(c1, d)
    r2 = chem.exchange_reactions(c2, d)
    assert r1 == r2
    # symmetric under argument swap (as stoichiometric sets)
    r3 = chem.exchange_reactions(d, c1)
    k1 = sorted((tuple(sorted(r.consumes.items())), tuple(sorted(r.produces.items()))) for r in r1)
    k3 = sorted((tuple(sorted(r.consumes.items())), tuple(sorted(r.produces.items()))) for r in r3)
    assert k1 == k3


def test_exchange_identical_reactants_and_rings():
    chem = Chem(4, 10)
    e = flexible(chem, 2)
    o = (e + 1) % chem.n_elements
    d = chem.intern((e, o), ((0, 1, 1),))
    rxns = chem.exchange_reactions(d, d)
    assert rxns
    for r in rxns:
        assert r.consumes == {d: 2}
        assert sum(len(chem.graph(c)[0]) * q for c, q in r.produces.items()) == 4
        assert elem_counts(chem, r.consumes) == elem_counts(chem, r.produces)
        for c in r.produces:
            check_valence(chem, c)
    # ring component: 4-ring + dimer exchanges split/rewire validly
    ring = chem.intern((e,) * 4, ((0, 1, 1), (1, 2, 1), (2, 3, 1), (3, 0, 1)))
    rxns2 = chem.exchange_reactions(ring, d)
    assert rxns2
    for r in rxns2:
        assert elem_counts(chem, r.consumes) == elem_counts(chem, r.produces)
        assert tuple(sorted(r.consumes.items())) != tuple(sorted(r.produces.items()))
        for c in list(r.consumes) + list(r.produces):
            check_valence(chem, c)


def test_exchange_deterministic_and_sorted():
    chem = Chem(12, 10)
    e = flexible(chem, 2)
    a = chem.intern((e, e), ((0, 1, 1),))
    b = chem.intern(((e + 1) % chem.n_elements,) * 2, ((0, 1, 1),))
    r1 = chem.exchange_reactions(a, b)
    r2 = chem.exchange_reactions(a, b)
    assert r1 == r2
    keys = [(tuple(sorted(r.consumes.items())), tuple(sorted(r.produces.items()))) for r in r1]
    assert keys == sorted(keys)
    assert len(set(keys)) == len(keys)


def test_exchange_cache_bounded():
    chem = Chem(11, 16)
    dimers = []
    for e1 in range(chem.n_elements):
        for e2 in range(chem.n_elements):
            try:
                dimers.append(chem.intern((e1, e2), ((0, 1, 1),)))
            except ValueError:
                continue
    assert len(dimers) > 64
    seen = set()
    pairs = []
    for i, a in enumerate(dimers):
        for b in dimers[i:]:
            key = (min(a, b), max(a, b))
            if key in seen:
                continue
            seen.add(key)
            pairs.append((a, b))
            if len(pairs) >= 4500:
                break
        if len(pairs) >= 4500:
            break
    for a, b in pairs:
        chem.exchange_reactions(a, b)
    assert len(getattr(chem, "_exchange_cache")) <= 4096
    # rebuildable after clear
    a0, b0 = pairs[0]
    r0 = chem.exchange_reactions(a0, b0)
    chem._exchange_cache.clear()
    assert chem.exchange_reactions(a0, b0) == r0
