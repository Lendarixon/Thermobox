import numpy as np

from thermobox.chem import Chem


def _grow(chem, rounds=30, seed=0):
    rng = np.random.default_rng(seed)
    pool = list(range(chem.n_compounds))
    for _ in range(rounds):
        picks = [int(c) for c in rng.choice(pool, size=min(4, len(pool)), replace=False)]
        for r in chem.candidate_reactions(picks, rng, exchange=True)[:12]:
            pool.extend(int(c) for c in r.produces)
        pool = sorted(set(pool))
    return pool


def test_fast_mode_partitions_like_legacy():
    legacy = Chem(3, 10, max_atoms=None)
    pool = _grow(legacy)
    fast = Chem(3, 10, max_atoms=None, canonical="fast")
    rng = np.random.default_rng(1)
    seen = {}
    for cid in pool:
        atoms, bonds = legacy.graph(cid)
        n = len(atoms)
        for _ in range(2):
            p = rng.permutation(n)
            inv = np.argsort(p)
            a2 = tuple(int(atoms[int(inv[k])]) for k in range(n))
            b2 = tuple((int(p[i]), int(p[j]), int(o)) for i, j, o in bonds)
            f = fast.intern(a2, b2)
            assert seen.setdefault(cid, f) == f, "isomorphic inputs got different cids"
    assert len(set(seen.values())) == len(seen), "non-isomorphic compounds merged"
    for cid, f in seen.items():
        assert abs(fast.formation_energy(f) - legacy.formation_energy(cid)) < 1e-12


def test_bad_mode_rejected():
    try:
        Chem(1, 10, canonical="nope")
    except ValueError:
        return
    raise AssertionError("expected ValueError")
