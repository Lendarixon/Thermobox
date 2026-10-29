import sys, time
sys.path.insert(0, r"C:\Users\ninja\Desktop\Thermobox")
import numpy as np
from thermobox.chem import Chem
from cand import canonical_key


def _compounds():
    chem = Chem(3, 10, max_atoms=None)
    rng = np.random.default_rng(0)
    pool = list(range(chem.n_compounds))
    for _ in range(40):
        picks = [int(c) for c in rng.choice(pool, size=min(4, len(pool)), replace=False)]
        for r in chem.candidate_reactions(picks, rng, exchange=True)[:12]:
            pool.extend(int(c) for c in r.produces)
        pool = sorted(set(pool))
    return chem, pool


def _big_graphs(n_graphs=40, seed=5):
    """Random connected graphs, 30-64 atoms, 4 element labels, bond orders 1-2, few cycles."""
    rng = np.random.default_rng(seed)
    out = []
    for _ in range(n_graphs):
        n = int(rng.integers(30, 65))
        atoms = tuple(int(x) for x in rng.integers(0, 4, size=n))
        bonds = {}
        for v in range(1, n):
            u = int(rng.integers(0, v))
            bonds[(u, v)] = int(rng.integers(1, 3))
        for _ in range(n // 8):
            u, v = sorted(int(x) for x in rng.choice(n, size=2, replace=False))
            bonds.setdefault((u, v), 1)
        out.append((atoms, tuple((u, v, o) for (u, v), o in bonds.items())))
    return out


def test_big_graphs_invariant_and_distinct():
    rng = np.random.default_rng(3)
    keys = set()
    for atoms, bonds in _big_graphs():
        k = canonical_key(atoms, bonds)
        for _ in range(3):
            a2, b2 = _permute(atoms, bonds, rng)
            assert canonical_key(a2, b2) == k
        keys.add(k)
    assert len(keys) == 40


def _permute(atoms, bonds, rng):
    n = len(atoms)
    p = rng.permutation(n)            # new index of old atom i is p[i]
    inv = np.argsort(p)
    atoms2 = tuple(int(atoms[int(inv[k])]) for k in range(n))
    bonds2 = []
    for i, j, o in bonds:
        a, b = int(p[i]), int(p[j])
        if rng.random() < 0.5:
            a, b = b, a
        bonds2.append((a, b, int(o)))
    rng.shuffle(bonds2)
    return atoms2, tuple(bonds2)


def test_invariant_and_complete():
    chem, pool = _compounds()
    assert len(pool) > 60
    rng = np.random.default_rng(1)
    keys = {}
    for cid in pool:
        atoms, bonds = chem.graph(cid)
        k = canonical_key(tuple(atoms), tuple(tuple(b) for b in bonds))
        hash(k)
        for _ in range(4):
            a2, b2 = _permute(atoms, bonds, rng)
            assert canonical_key(a2, b2) == k, f"not invariant for cid {cid}"
        assert k not in keys, f"cids {keys.get(k)} and {cid} (non-isomorphic) collide"
        keys[k] = cid


def test_bond_order_and_labels_matter():
    a = canonical_key((0, 1), ((0, 1, 1),))
    assert a != canonical_key((0, 1), ((0, 1, 2),))
    assert a != canonical_key((0, 2), ((0, 1, 1),))
    assert canonical_key((0,), ()) != canonical_key((1,), ())


def test_symmetric_large_graph_fast():
    # 48-atom ring of alternating elements plus spokes: highly symmetric, worst case for naive search
    n = 24
    atoms = tuple([0, 1] * n)
    bonds = tuple((i, (i + 1) % (2 * n), 1) for i in range(2 * n))
    t0 = time.time()
    k = canonical_key(atoms, bonds)
    rng = np.random.default_rng(2)
    a2, b2 = _permute(atoms, bonds, rng)
    assert canonical_key(a2, b2) == k
    assert time.time() - t0 < 2.0


def test_faster_than_reference():
    chem, pool = _compounds()
    graphs = [chem.graph(c) for c in pool]
    graphs = [(tuple(a), tuple(tuple(b) for b in bs)) for a, bs in graphs] + _big_graphs()
    t0 = time.perf_counter()
    for _ in range(3):
        for a, bs in graphs:
            n = len(a); adj = np.zeros((n, n), dtype=np.int8)
            for i, j, o in bs:
                adj[i, j] = adj[j, i] = o
            Chem._canonical(a, adj)
    ref = time.perf_counter() - t0
    t0 = time.perf_counter()
    for _ in range(3):
        for a, bs in graphs:
            canonical_key(a, bs)
    cand = time.perf_counter() - t0
    print("ref", ref, "cand", cand)
    assert cand * 3 <= ref, f"not 3x faster: ref {ref:.3f}s cand {cand:.3f}s"
