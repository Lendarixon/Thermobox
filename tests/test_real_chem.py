"""R1: opt-in real chemistry mode."""
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from thermobox.chem import Chem

ROOT = Path(__file__).resolve().parents[1]


def old_formation(chem, atoms, bonds):
    if len(atoms) == 1:
        return 0.0
    e = 0.0
    for i, j, order in bonds:
        a, b = atoms[i], atoms[j]
        d = float(chem.elem_eneg[a]) - float(chem.elem_eneg[b])
        e += order * (0.08 * np.sqrt(float(chem.elem_mass[a]) * float(chem.elem_mass[b])) - 1.6 - 0.6 * d ** 2)
    return float(e - 0.18 * len(atoms) * np.log(len(atoms)))


def test_default_chem_unchanged():
    chem = Chem(7, 10)
    rng = np.random.default_rng(1234)
    made = 0
    trials = 0
    while made < 50 and trials < 5000:
        trials += 1
        n = int(rng.integers(2, 6))
        atoms = tuple(int(x) for x in rng.integers(0, 10, n))
        nb = int(rng.integers(1, n))
        bonds = []
        used = {}
        for _ in range(nb):
            i, j = int(rng.integers(0, n)), int(rng.integers(0, n))
            if i == j or (i, j) in used or (j, i) in used:
                continue
            used[(i, j)] = True
            bonds.append((min(i, j), max(i, j), int(rng.integers(1, 4))))
        try:
            cid = chem.intern(atoms, tuple(bonds))
        except ValueError:
            continue
        ga, gb = chem.graph(cid)
        assert abs(chem.formation_energy(cid) - old_formation(chem, ga, gb)) < 1e-9
        made += 1
    assert made == 50


def test_real_water_energy():
    chem = Chem(1, 9, elements="real")
    ih = chem.element_symbols.index("H")
    io = chem.element_symbols.index("O")
    cid = chem.intern((ih, io, ih), ((0, 1, 1), (1, 2, 1)))
    assert chem.formation_energy(cid) == pytest.approx(-(2 * 463) / 2.479, rel=1e-6)


def test_real_rejects_absent_pair():
    chem = Chem(1, 9, elements="real")
    n = chem.element_symbols.index("N")
    si = chem.element_symbols.index("Si")
    with pytest.raises(ValueError):
        chem.intern((n, si), ((0, 1, 1),))
    with pytest.raises(ValueError):
        chem._validate((n, si), ((0, 1, 1),))


def test_real_requires_shape():
    with pytest.raises(ValueError):
        Chem(1, 10, elements="real")
    with pytest.raises(ValueError):
        Chem(1, 9, elements="real", physics=True)
    with pytest.raises(ValueError):
        Chem(1, 10, elements="bogus")


def test_real_permutation():
    a = Chem(1, 9, elements="real")
    b = Chem(2, 9, elements="real")
    assert sorted(a.element_symbols) == sorted(b.element_symbols)
    assert a.element_symbols != b.element_symbols
    assert list(map(float, a.elem_mass)) != list(map(float, b.elem_mass))


def test_real_bonds_detailed_balance():
    chem = Chem(1, 9, elements="real", barrier="bonds")
    ih = chem.element_symbols.index("H")
    io = chem.element_symbols.index("O")
    c1 = chem.intern((ih, ih), ((0, 1, 1),))
    c2 = chem.intern((ih, io), ((0, 1, 1),))
    fwd = chem._reaction({c1: 1}, [c2], ())
    rev = chem._reaction({c2: 1}, [c1], ())
    assert fwd.barrier - rev.barrier == pytest.approx(fwd.dG, abs=1e-9)
    # exchange-level balance on a symmetric pair
    r1 = chem.exchange_reactions(c1, c2)
    for rxn in r1[:4]:
        back = chem._reaction(dict(rxn.produces), list(rxn.consumes.keys()), ())
        assert rxn.barrier - back.barrier == pytest.approx(rxn.dG, abs=1e-9)


def test_accept_hash_matches():
    # R1 must not change default (random-elements) behaviour: compare with the committed reference.
    env = dict(__import__("os").environ)
    env["PYTHONPATH"] = str(ROOT)
    p = subprocess.run([sys.executable, "scripts/accept.py", "--level", "hash", "--tag", "test_real_chem"],
                       cwd=str(ROOT), capture_output=True, text=True, env=env)
    (ROOT / "reports" / "accept" / "test_real_chem.json").unlink(missing_ok=True)
    assert p.returncode == 0 and "hash: match" in p.stdout, p.stdout[-2000:] + p.stderr[-2000:]
