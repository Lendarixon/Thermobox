"""H1: cell heat capacity from composition (formation mode)."""
import numpy as np
import pytest

from thermobox.contracts import WorldConfig
from thermobox.sim import Sim
from thermobox.world_pool import PoolLayer, enable_pool, T_AMBIENT
from thermobox.physics.thermo import K_B


def fsim(seed=1, w=4, h=3, n=0, **kw):
    cfg = dict(seed=seed, width=w, height=h, n_agents=n, max_agents=12)
    cfg.update(kw)
    return Sim(WorldConfig(**cfg), thermodynamics="formation")


def lsim(seed=1, w=4, h=3, n=0, **kw):
    cfg = dict(seed=seed, width=w, height=h, n_agents=n, max_agents=12)
    cfg.update(kw)
    return Sim(WorldConfig(**cfg))


def test_constant_default_bitidentical():
    for mk in (fsim, lsim):
        a = mk(seed=1, n=2)
        pa = enable_pool(a)
        assert pa.heat_capacity_mode == "constant"
        b = mk(seed=1, n=2)
        pb = enable_pool(b, heat_capacity="constant")
        assert pb.heat_capacity_mode == "constant"
        for _ in range(20):
            a.step()
            b.step()
        np.testing.assert_array_equal(pa.pool_cid, pb.pool_cid)
        np.testing.assert_array_equal(pa.pool_qty, pb.pool_qty)
        np.testing.assert_allclose(pa.T_cell, pb.T_cell, rtol=0)
        np.testing.assert_allclose(pa.U, pb.U, rtol=0)
        assert pa.metrics() == pb.metrics()
        assert a.ledger() == b.ledger()
    with pytest.raises(ValueError):
        s = fsim()
        PoolLayer(s, heat_capacity="bogus")


def _eco_atoms(s, p, cell):
    eco = s.eco
    n = float(np.asarray(eco.stock, dtype=np.float64)[cell].sum())
    bio = np.asarray(eco.bio, dtype=np.float64)
    for k in range(2):
        n += float(bio[cell, k]) * float(np.sum(p._counts(int(eco.bio_cids[k]))))
    wc = np.asarray(eco.waste_cid)
    wq = np.asarray(eco.waste_qty, dtype=np.float64)
    for cid in np.unique(wc[cell]):
        if int(cid) >= 0:
            n += float(wq[cell][wc[cell] == cid].sum()) * float(np.sum(p._counts(int(cid))))
    for (c, cid), qty in dict(getattr(eco, "overflow", {})).items():
        if int(c) == int(cell):
            n += float(qty) * float(np.sum(p._counts(int(cid))))
    return n


def test_composition_C_equals_3kB_N():
    s = fsim(seed=1)
    p = enable_pool(s, heat_capacity="composition")
    assert p._composition_active()
    cell = 0
    # hand-built cell: single known lump
    p.pool_cid[cell, :] = -1
    p.pool_qty[cell, :] = 0.0
    cid = None
    try:
        if int(s.food_cid) >= 0 and np.any(p.pool_cid == int(s.food_cid)):
            cid = int(s.food_cid)
    except Exception:
        cid = None
    if cid is None or cid not in p.pool_cid:
        present = sorted({int(c) for c in np.unique(p.pool_cid) if c >= 0})
        assert present
        cid = present[0]
    p.pool_cid[cell, 0] = cid
    p.pool_qty[cell, 0] = np.float32(5.0)
    p._refresh_C()
    nat = float(np.sum(p._counts(cid)))
    expected_N = 5.0 * nat + _eco_atoms(s, p, cell) + float(p._atm_atoms.sum()) / p.C
    assert p._C[cell] == pytest.approx(3.0 * float(K_B) * expected_N)
    assert np.all(np.asarray(p._C) > 0)
    # temperature identity T = U / C
    np.testing.assert_allclose(p.T_cell, np.asarray(p.U) / np.asarray(p._C), rtol=1e-12)


def test_composition_40tick_ledger_closes():
    for seed in (1, 3):
        s = fsim(seed=seed, n=4)
        enable_pool(s, heat_capacity="composition")
        for _ in range(40):
            s.step()
        L = s.ledger()
        assert abs(L["mass_drift"]) <= 1e-5
        denom = max(1.0, abs(s._energy_boundary) + abs(s._initial_chemical)
                    + abs(s._initial_U) + abs(s.eco.energy_in_total))
        assert abs(L["energy_balance_err"]) / denom <= 1e-5
        assert np.all(np.isfinite(s.a["energy"]))


def test_composition_take_keeps_T():
    s = fsim(seed=1)
    p = enable_pool(s, heat_capacity="composition")
    cell = 0
    cands = [(int(c), float((p.pool_qty[cell][p.pool_cid[cell] == c]).sum()))
             for c in np.unique(p.pool_cid[cell]) if int(c) >= 0]
    assert cands
    cid, have = cands[0]
    assert have > 0.2
    p._refresh_C()
    T0 = float(p.T_cell[cell])
    C0 = float(p._C[cell])
    U0 = float(p.U[cell])
    bath0 = float(p._bath_exchange)
    qty = have / 2.0
    got = p.take(cell, cid, qty)
    assert got == pytest.approx(qty)
    moved = float(got) * float(np.sum(p._counts(cid)))
    Q = 3.0 * float(K_B) * moved * T0
    assert float(p._C[cell]) == pytest.approx(C0 - 3.0 * float(K_B) * moved)
    assert float(p.U[cell]) == pytest.approx(U0 - Q)
    assert float(p._bath_exchange) - bath0 == pytest.approx(Q)
    assert float(p.T_cell[cell]) == pytest.approx(T0)
