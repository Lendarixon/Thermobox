"""K2: reaction barrier from bonds (detailed balance), opt-in Chem option."""
from collections import Counter

import numpy as np
import pytest

from thermobox.chem import Chem

SEED = 0
N_EL = 10
N_RXN = 200


def legacy_barrier_copy(chem, consumes, produces):
    dh = (sum(chem.formation_energy(c) * q for c, q in produces.items())
          - sum(chem.formation_energy(c) * q for c, q in consumes.items()))
    n = sum(len(chem.graph(c)[0]) * q for c, q in consumes.items())
    return float(0.1 + 0.15 * np.sqrt(n) + 0.25 * abs(float(dh)))


def per_bond_e_copy(chem, typ):
    a, b, order = int(typ[0]), int(typ[1]), int(typ[2])
    ma = float(chem.elem_mass[a])
    mb = float(chem.elem_mass[b])
    delta = float(chem.elem_eneg[a]) - float(chem.elem_eneg[b])
    return float(float(order) * (1.6 + 0.6 * delta * delta - 0.08 * np.sqrt(ma * mb)))


def multiset_of(chem, cid):
    atoms, bonds = chem.graph(cid)
    ms = Counter()
    for i, j, order in bonds:
        a, b = int(atoms[i]), int(atoms[j])
        ms[(min(a, b), max(a, b), int(order))] += 1
    return ms


def w_copy(chem, consumes, produces):
    r = Counter()
    for cid, q in consumes.items():
        for t, c in multiset_of(chem, cid).items():
            r[t] += c * int(q)
    p = Counter()
    for cid, q in produces.items():
        for t, c in multiset_of(chem, cid).items():
            p[t] += c * int(q)
    changed = set((r - p).keys()) | set((p - r).keys())
    if not changed:
        return 0.0
    return float(min(per_bond_e_copy(chem, t) for t in changed))


def expand(side):
    out = []
    for cid, q in sorted(side.items()):
        out.extend([int(cid)] * int(q))
    return out


def good_elements(chem, margin=0.05):
    """Greedy subset of elements with pairwise per-bond e above margin."""
    order = sorted(range(chem.n_elements), key=lambda e: float(chem.elem_mass[e]))
    keep = []
    for e in order:
        ok = True
        for f in keep + [e]:
            a, b = min(e, f), max(e, f)
            if per_bond_e_copy(chem, (a, b, 1)) <= margin:
                ok = False
                break
        if ok:
            keep.append(e)
    return sorted(keep)


def build_pool(chem, elems):
    pool = []
    for e in elems:
        if int(chem.elem_valence[e]) >= 1:
            pool.append(chem.intern((e, e), ((0, 1, 1),)))
    for i, a in enumerate(elems):
        for b in elems[i + 1:]:
            if int(chem.elem_valence[a]) >= 1 and int(chem.elem_valence[b]) >= 1:
                try:
                    pool.append(chem.intern((a, b), ((0, 1, 1),)))
                except ValueError:
                    pass
    return sorted(set(pool))


def collect_200(chem, rng):
    assert len(getattr(chem, "_bond_multisets", [])) == chem.n_compounds
    elems = good_elements(chem)
    assert len(elems) >= 3
    pool = build_pool(chem, elems)
    assert len(pool) >= 6
    seen = {}
    rng2 = np.random.default_rng(7)
    guard = 0
    while len(seen) < N_RXN and guard < 400:
        guard += 1
        k = min(len(pool), 6)
        idx = rng2.choice(len(pool), size=k, replace=False)
        cids = [pool[int(i)] for i in idx]
        for rxn in chem.candidate_reactions(cids, rng2, exchange=True):
            key = (tuple(sorted(rxn.consumes.items())), tuple(sorted(rxn.produces.items())))
            seen.setdefault(key, rxn)
        a = pool[int(rng2.integers(len(pool)))]
        b = pool[int(rng2.integers(len(pool)))]
        try:
            for rxn in chem.exchange_reactions(a, b):
                key = (tuple(sorted(rxn.consumes.items())), tuple(sorted(rxn.produces.items())))
                seen.setdefault(key, rxn)
        except Exception:
            pass
        pool = sorted(set(pool) | set(range(chem.n_compounds)) - set(range(chem.n_elements)))
        pool = [c for c in pool if all(e in elems for e in chem.graph(c)[0])]
        if len(pool) < 6:
            pool = build_pool(chem, elems)
    assert len(seen) >= N_RXN, "only %d reactions" % len(seen)
    rxns = list(seen.values())[:N_RXN]
    # all bonds use good elements only (positive per-bond e)
    for rxn in rxns:
        for cid in list(rxn.consumes) + list(rxn.produces):
            assert all(e in elems for e in chem.graph(cid)[0])
    return rxns


def mirror_to_bonds(legacy):
    bonds = Chem(SEED, N_EL, barrier="bonds")
    assert bonds.barrier == "bonds"
    for idx, (atoms, bds) in enumerate(legacy._graphs):
        cid = bonds.intern(atoms, bds)
        assert cid == idx
    assert bonds.n_compounds == legacy.n_compounds
    for c in range(legacy.n_compounds):
        assert bonds.formation_energy(c) == legacy.formation_energy(c)
    return bonds


@pytest.fixture(scope="module")
def data():
    legacy = Chem(SEED, N_EL)
    assert legacy.barrier == "legacy"
    rng = np.random.default_rng(7)
    rxns = collect_200(legacy, rng)
    bonds = mirror_to_bonds(legacy)
    return legacy, bonds, rxns


def test_default_matches_legacy_formula(data):
    legacy, _, rxns = data
    for rxn in rxns:
        assert rxn.barrier == legacy_barrier_copy(legacy, rxn.consumes, rxn.produces)


def test_detailed_balance_and_nonnegativity(data):
    # Generic _reaction path: callable in both directions for every
    # stoichiometry (pure joins/splits get w=0, same-count reactions the
    # type-difference rule with the equal-multiset fallback).
    _, bonds, rxns = data
    assert len(bonds._bond_multisets) == bonds.n_compounds
    for rxn in rxns:
        fwd = bonds._reaction(dict(rxn.consumes), expand(rxn.produces), ())
        rev = bonds._reaction(dict(rxn.produces), expand(rxn.consumes), ())
        dh = (sum(bonds.formation_energy(c) * q for c, q in rxn.produces.items())
              - sum(bonds.formation_energy(c) * q for c, q in rxn.consumes.items()))
        assert fwd.barrier >= 0.0
        assert rev.barrier >= 0.0
        assert abs((fwd.barrier - rev.barrier) - dh) < 1e-12


def _exchange_w_from_types(chem, four):
    return float(max(0.0, min(per_bond_e_copy(chem, t) for t in four)))


def _iter_exchange_entries(chem, a, b):
    from thermobox.chem_contact import iter_exchange_products
    aa, ab = chem.graph(a)
    ba, bb = chem.graph(b)
    return list(iter_exchange_products(aa, ab, ba, bb, chem.elem_valence,
                                       chem.max_atoms, with_bonds=True))


def test_exchange_detailed_balance(data):
    # Exchange barriers from exchange_reactions in both directions share
    # E_TS = max(H_R, H_P) + w (reverse exchange cuts/forms the same
    # 4 bonds, so w is identical). Where the reverse is enumerable as an
    # exchange (two product molecules), compare with the reverse reaction;
    # otherwise verify the documented E_TS formula against the iterator.
    _, bonds, rxns = data
    checked_fwd, checked_doc = 0, 0
    for rxn in rxns:
        if len(rxn.consumes) + sum(rxn.consumes.values()) < 2:
            continue
        cl = sorted(rxn.consumes.items())
        if sum(q for _, q in cl) != 2:
            continue
        a, b = expand(rxn.consumes)[0], expand(rxn.consumes)[1]
        fwd_list = [r for r in bonds.exchange_reactions(a, b)
                    if (tuple(sorted(r.consumes.items())), tuple(sorted(r.produces.items())))
                        == (tuple(sorted(rxn.consumes.items())), tuple(sorted(rxn.produces.items())))]
        if not fwd_list:
            continue
        fwd = fwd_list[0]
        hr = sum(bonds.formation_energy(c) * q for c, q in fwd.consumes.items())
        hp = sum(bonds.formation_energy(c) * q for c, q in fwd.produces.items())
        dh = hp - hr
        prods = expand(fwd.produces)
        if len(prods) == 2:
            rev_list = [r for r in bonds.exchange_reactions(prods[0], prods[1])
                        if (tuple(sorted(r.consumes.items())), tuple(sorted(r.produces.items())))
                        == (tuple(sorted(fwd.produces.items())), tuple(sorted(fwd.consumes.items())))]
            if rev_list:
                rev = rev_list[0]
                assert abs((fwd.barrier - rev.barrier) - dh) < 1e-9
                ets_f = hr + fwd.barrier
                ets_r = hp + rev.barrier
                assert abs(ets_f - ets_r) < 1e-9
                checked_fwd += 1
                continue
        # reverse not enumerable as a 2-reactant exchange: documented formula
        entries = _iter_exchange_entries(bonds, a, b)
        ws = []
        for group, four in entries:
            from collections import Counter as _C
            pc = dict(_C(bonds.intern(pa, pb) for pa, pb in group))
            if tuple(sorted(pc.items())) == tuple(sorted(fwd.produces.items())):
                ws.append(_exchange_w_from_types(bonds, four))
        assert ws, "no iterator entry reproduces %r" % (fwd.produces,)
        assert abs(fwd.barrier - (max(hr, hp) + min(ws) - hr)) < 1e-9
        checked_doc += 1
    assert checked_fwd >= 10, "only %d two-way checks" % checked_fwd


def test_exchange_w_is_min_of_four(data):
    # Hand-built single/single exchange: w == min e over the 4 cut/formed bonds.
    _, bonds, _ = data
    elems = good_elements(bonds)
    assert len(elems) >= 4
    a, b, c, d = elems[:4]
    A = bonds.intern((a, b), ((0, 1, 1),))
    B = bonds.intern((c, d), ((0, 1, 1),))
    entries = _iter_exchange_entries(bonds, A, B)
    assert entries
    group, four = entries[0]
    assert len(four) == 4
    w = _exchange_w_from_types(bonds, four)
    assert abs(w - max(0.0, min(per_bond_e_copy(bonds, t) for t in four))) < 1e-12
    from collections import Counter as _C
    p_cids = [bonds.intern(pa, pb) for pa, pb in group]
    rxn = [r for r in bonds.exchange_reactions(A, B)
           if tuple(sorted(r.produces.items())) == tuple(sorted(dict(_C(p_cids)).items()))]
    assert rxn
    hr = bonds.formation_energy(A) + bonds.formation_energy(B)
    hp = sum(bonds.formation_energy(qc) * qq for qc, qq in rxn[0].produces.items())
    # the kept reaction for this stoichiometry uses the minimum w over all
    # bond pairs producing it
    ws = []
    for g2, f2 in entries:
        pc2 = dict(_C(bonds.intern(pa, pb) for pa, pb in g2))
        if tuple(sorted(pc2.items())) == tuple(sorted(rxn[0].produces.items())):
            ws.append(_exchange_w_from_types(bonds, f2))
    assert abs(rxn[0].barrier - (max(hr, hp) + min(ws) - hr)) < 1e-9


def test_duplicate_stoichiometry_keeps_minimum(data):
    # Same stoichiometry from several bond pairs -> lowest barrier wins.
    _, bonds, _ = data
    flex = [e for e in range(bonds.n_elements) if int(bonds.elem_valence[e]) >= 2]
    assert flex
    g = next(e for e in flex if per_bond_e_copy(bonds, (e, e, 1)) > 0.05)
    t = bonds.intern((g, g, g), ((0, 1, 1), (1, 2, 1)))
    elems = [e for e in range(bonds.n_elements) if int(bonds.elem_valence[e]) >= 2][:4]
    cand = [t]
    for a in elems:
        for b in elems:
            try:
                cand.append(bonds.intern((a, b), ((0, 1, 1),)))
            except ValueError:
                pass
    for a in elems:
        for b in elems:
            for c in elems:
                try:
                    cand.append(bonds.intern((a, b, c), ((0, 1, 1), (1, 2, 1))))
                except ValueError:
                    pass
    for a in elems:
        for b in elems:
            try:
                cand.append(bonds.intern((a, b, a, b), ((0, 1, 1), (1, 2, 2), (2, 3, 1))))
            except ValueError:
                pass
    cand = sorted(set(cand))
    from collections import Counter as _C
    found = None
    for a in cand:
        for b in cand:
            entries = _iter_exchange_entries(bonds, a, b)
            by_key = {}
            ck0 = tuple(sorted(dict(_C((a, b))).items()))
            for group, four in entries:
                try:
                    p_cids = [bonds.intern(pa, pb) for pa, pb in group]
                except ValueError:
                    continue
                ck = tuple(sorted(dict(_C(p_cids)).items()))
                if ck == ck0:
                    continue  # no-ops are rejected by exchange_reactions
                by_key.setdefault(ck, []).append(_exchange_w_from_types(bonds, four))
            for ck, ws in by_key.items():
                if len(ws) >= 2 and max(ws) - min(ws) > 1e-9:
                    found = (a, b, ck, min(ws))
                    break
            if found:
                break
        if found:
            break
    assert found is not None, "no duplicated stoichiometry with differing w"
    a, b, ck, wmin = found
    kept = [r for r in bonds.exchange_reactions(a, b)
            if tuple(sorted(r.produces.items())) == ck]
    assert len(kept) == 1
    hr = sum(bonds.formation_energy(c) * q for c, q in kept[0].consumes.items())
    hp = sum(bonds.formation_energy(c) * q for c, q in kept[0].produces.items())
    assert abs(kept[0].barrier - (max(hr, hp) + wmin - hr)) < 1e-9


def test_association_barrier(data):
    # Pure association/dissociation: w = 0, barrier = max(0, dH).
    _, bonds, _ = data
    elems = good_elements(bonds)
    assert len(elems) >= 2
    x, y = elems[:2]
    A, B = int(x), int(y)  # single-atom compounds 0..n_elements-1
    P = bonds.intern((x, y), ((0, 1, 1),))
    fwd = bonds._reaction({A: 1, B: 1}, [P], ())
    dh = bonds.formation_energy(P) - bonds.formation_energy(A) - bonds.formation_energy(B)
    assert abs(fwd.barrier - max(0.0, dh)) < 1e-12
    rev = bonds._reaction({P: 1}, [A, B], ())
    assert abs(rev.barrier - max(0.0, -dh)) < 1e-12
    # atom decomposition likewise
    dec = bonds._reaction({P: 1}, [x, y], ())
    dh2 = bonds.formation_energy(x) + bonds.formation_energy(y) - bonds.formation_energy(P)
    assert abs(dec.barrier - max(0.0, dh2)) < 1e-12


def test_identical_multisets(data):
    _, bonds, _ = data
    assert len(bonds._bond_multisets) == bonds.n_compounds
    flex = [e for e in range(bonds.n_elements) if int(bonds.elem_valence[e]) >= 2]
    assert flex
    g = None
    for e in flex:
        if per_bond_e_copy(bonds, (e, e, 1)) > 0.05:
            g = e
            break
    assert g is not None
    d = bonds.intern((g, g), ((0, 1, 1),))
    t = bonds.intern((g, g, g), ((0, 1, 1), (1, 2, 1)))
    # pure dissociation (molecule count changes): w = 0
    rxn = bonds._reaction({t: 1}, [d, d], ())
    dh = 2 * bonds.formation_energy(d) - bonds.formation_energy(t)
    assert abs(rxn.barrier - max(0.0, dh)) < 1e-12
    # equal multisets, same molecule count (K2b fallback): some bond must
    # break, w = max(0, min e over the reactants' bonds)
    c = d
    rxn2 = bonds._reaction({c: 1}, [c], ())
    w_fb = max(0.0, per_bond_e_copy(bonds, (g, g, 1)))
    assert abs(rxn2.barrier - w_fb) < 1e-12
    # legacy mode is unchanged (K2 type-difference, 0.0 when equal)
    legacy = Chem(SEED, N_EL)
    assert legacy.barrier == "legacy"
    lc = legacy.intern((g, g), ((0, 1, 1),))
    assert abs(w_copy(legacy, {lc: 1}, {lc: 1}) - 0.0) < 1e-12
