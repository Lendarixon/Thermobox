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


def test_exothermic_equals_w(data):
    _, bonds, rxns = data
    exo = []
    for rxn in rxns:
        dh = (sum(bonds.formation_energy(c) * q for c, q in rxn.produces.items())
              - sum(bonds.formation_energy(c) * q for c, q in rxn.consumes.items()))
        if dh < 0:
            exo.append((rxn, dh))
    assert len(exo) >= 10
    for rxn, dh in exo:
        fwd = bonds._reaction(dict(rxn.consumes), expand(rxn.produces), ())
        w = w_copy(bonds, dict(rxn.consumes), dict(rxn.produces))
        assert abs(fwd.barrier - w) < 1e-12
    # independence from |dH|: largest group sharing one w has varying |dH| but one Ea
    from collections import defaultdict as _dd
    groups = _dd(list)
    for rxn, dh in exo:
        w = w_copy(bonds, dict(rxn.consumes), dict(rxn.produces))
        groups[round(w, 9)].append((rxn, dh))
    biggest = max(groups.values(), key=len)
    assert len(biggest) >= 3
    assert max(dh for _, dh in biggest) - min(dh for _, dh in biggest) > 1e-6
    eas = [bonds._reaction(dict(r.consumes), expand(r.produces), ()).barrier for r, _ in biggest]
    assert max(eas) - min(eas) < 1e-12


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
    rxn = bonds._reaction({t: 1}, [d, d], ())
    w = w_copy(bonds, {t: 1}, {d: 2})
    assert w == 0.0
    dh = 2 * bonds.formation_energy(d) - bonds.formation_energy(t)
    assert abs(rxn.barrier - max(0.0, dh)) < 1e-12
    c = d
    rxn2 = bonds._reaction({c: 1}, [c], ())
    assert abs(rxn2.barrier - 0.0) < 1e-12
