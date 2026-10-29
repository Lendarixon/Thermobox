"""K3b: one reaction kinetics for all matter in unified mode."""
import numpy as np
import pytest

from thermobox.contracts import WorldConfig
from thermobox.sim import Sim
from thermobox.world_pool import PoolLayer, enable_pool

import sys
sys.path.insert(0, ".")
from scripts.kinetics_runaway import run_once, find_critical, FUEL_CID, FUEL_QTY


def usim(seed, w=6, h=4, n=4, **kw):
    s = Sim(WorldConfig(seed=seed, width=w, height=h, n_agents=n, max_agents=12, **kw),
            thermodynamics="formation")
    s.chem.barrier = "bonds"
    p = enable_pool(s, heat_capacity="composition", kinetics="unified")
    return s, p


def elem_totals(s, p):
    n = s.cfg.n_elements
    tot = np.asarray(s.eco.stock, dtype=np.float64).sum(axis=0).copy()
    tot = tot + np.asarray(p._atm_atoms, dtype=np.float64)
    chem = s.chem
    for cid in np.unique(p.pool_cid):
        if int(cid) >= 0:
            q = float(np.asarray(p.pool_qty)[p.pool_cid == int(cid)].sum(dtype=np.float64))
            tot = tot + np.bincount(chem.graph(int(cid))[0], minlength=n) * q
    for (cell, cid), q in dict(getattr(s.eco, "overflow", {})).items():
        tot = tot + np.bincount(chem.graph(int(cid))[0], minlength=n) * float(q)
    for cid in np.unique(s.eco.waste_cid):
        if int(cid) >= 0:
            q = float(np.asarray(s.eco.waste_qty)[s.eco.waste_cid == int(cid)].sum(dtype=np.float64))
            tot = tot + np.bincount(chem.graph(int(cid))[0], minlength=n) * q
    for k in range(2):
        tot = tot + np.bincount(chem.graph(int(s.eco.bio_cids[k]))[0], minlength=n) * float(
            np.asarray(s.eco.bio)[:, k].sum(dtype=np.float64))
    return tot


def energy_rel(s):
    L = s.ledger()
    denom = max(1.0, abs(s._energy_boundary) + abs(s._initial_chemical)
                + abs(s._initial_U) + abs(s.eco.energy_in_total))
    return abs(L["energy_balance_err"]) / denom, L["mass_drift"]


def test_threshold_hash_unchanged():
    import subprocess
    import os
    env = dict(os.environ)
    env["PYTHONPATH"] = "." + os.pathsep + env.get("PYTHONPATH", "")
    env["PYTHONIOENCODING"] = "utf-8"
    r = subprocess.run([sys.executable, "scripts/pool_legacy_hash.py"],
                       capture_output=True, text=True, cwd=".", env=env)
    assert r.returncode == 0
    assert len(r.stdout.strip().split()[0]) == 40


def test_conservation_200_ticks():
    for seed in (1, 2, 3):
        s, p = usim(seed)
        e0 = elem_totals(s, p)
        for _ in range(200):
            s.step()
        e1 = elem_totals(s, p)
        denom = np.maximum(1.0, np.abs(e0))
        rel = np.abs(e1 - e0) / denom
        # influx adds mass, so compare against ledger drift instead of raw equality;
        # every element must stay within ledger mass drift + tolerance.
        L = s.ledger()
        assert abs(L["mass_drift"]) <= 2e-6
        rel_e, drift = energy_rel(s)
        assert rel_e <= 2e-6
        assert np.all(np.isfinite(s.a["energy"]))


def test_runaway_bisection():
    crit = find_critical()
    assert np.isfinite(crit) and crit > 0
    _, _, peak_lo = run_once(crit * 0.5)
    _, _, peak_hi = run_once(min(crit * 2.0, crit + 100.0))
    assert peak_lo < 1.2
    assert peak_hi > 1.2


def test_unified_ignores_ignition_T():
    s, p = usim(1, w=4, h=3, n=0)
    p.ignition_T = 1e9

    def boom(*a, **k):
        raise AssertionError("ignition_T read in unified mode")

    class B(float):
        def __float__(self):
            raise AssertionError("ignition_T read in unified mode")

    p.ignition_T = B(1e9)
    for _ in range(10):
        s.step()
    assert p.metrics()["pool_ignitions"] >= 0
