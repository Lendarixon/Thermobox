"""K3a: every pool lump carries its own heat (kinetics='unified')."""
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


def usim(seed=1, w=4, h=3, n=0, **kw):
    s = fsim(seed=seed, w=w, h=h, n=n, **kw)
    p = enable_pool(s, heat_capacity="composition", kinetics="unified")
    return s, p


def energy_rel_err(s):
    L = s.ledger()
    denom = max(1.0, abs(s._energy_boundary) + abs(s._initial_chemical)
                + abs(s._initial_U) + abs(s.eco.energy_in_total))
    return abs(L["energy_balance_err"]) / denom, L["mass_drift"]


def first_lump(p, cell):
    cands = [(int(c), float((p.pool_qty[cell][p.pool_cid[cell] == c]).sum()))
             for c in np.unique(p.pool_cid[cell]) if int(c) >= 0]
    assert cands
    return cands[0]


def test_threshold_default_and_unified_validation():
    s = fsim()
    p = enable_pool(s, heat_capacity="composition")
    assert p.kinetics_mode == "threshold"
    assert not p._unified_active()
    assert p.U_lump is None
    for _ in range(5):
        s.step()
    assert p.U_lump is None  # threshold never allocates lump heat
    with pytest.raises(ValueError):
        enable_pool(fsim(), kinetics="unified")  # needs composition
    s_leg = Sim(WorldConfig(seed=1, width=4, height=3, n_agents=0,
                            max_agents=12))
    with pytest.raises(ValueError):
        enable_pool(s_leg, heat_capacity="composition",
                    kinetics="unified")  # needs formation
    with pytest.raises(ValueError):
        PoolLayer(s, kinetics="bogus")


def test_unified_seeds_at_ambient():
    s, p = usim()
    live = (p.pool_cid >= 0) & (p.pool_qty > 0)
    assert np.any(live)
    T = p.lump_T()
    np.testing.assert_allclose(T[live], T_AMBIENT, rtol=1e-6)
    np.testing.assert_allclose(p.T_cell, T_AMBIENT, rtol=1e-6)


def test_unified_60tick_ledger_closes():
    for seed in (1, 2):
        s, p = usim(seed=seed, n=4)
        for _ in range(60):
            s.step()
        rel, drift = energy_rel_err(s)
        assert abs(drift) <= 1e-5
        assert rel <= 1e-5  # tolerance of tests/test_pool_thermodynamics.py
        assert np.all(np.isfinite(s.a["energy"]))


def test_lump_relaxes_with_C_weighted_law():
    s, p = usim(w=1, h=1)
    cell = 0
    cid, _ = first_lump(p, cell)
    p.pool_cid[cell, :] = -1
    p.pool_qty[cell, :] = 0.0
    p.U_lump[:, :] = 0.0
    nat = float(np.sum(p._counts(cid)))
    p.pool_cid[cell, 0] = cid
    p.pool_qty[cell, 0] = np.float32(4.0)
    Cl = 3.0 * float(K_B) * nat * 4.0
    p._refresh_C()
    Cc = float(p._C[cell])
    U0 = float(p.U[cell])
    # hot lump at 2x cell temperature
    p.U_lump[cell, 0] = Cl * 2.0 * float(p.T_cell[cell])
    Tl0 = 2.0 * float(p.T_cell[cell])
    Tc0 = float(p.T_cell[cell])
    p._lump_exchange()
    rate = float(p.diffusion_rate)
    Q = rate * (Cl * Cc / (Cl + Cc)) * (Tl0 - Tc0)
    assert float(p.U_lump[cell, 0]) == pytest.approx(Cl * Tl0 - Q)
    assert float(p.U[cell]) == pytest.approx(U0 + Q)
    # cell warms by exactly the heat lost; lump cools toward the cell
    assert float(p.T_cell[cell]) == pytest.approx((U0 + Q) / Cc)
    assert Q > 0
    assert (Cl * Tl0 - Q) / Cl < Tl0
    assert abs((float(p.U_lump[cell, 0]) + float(p.U[cell]))
               - (Cl * Tl0 + U0)) <= 1e-9


def test_heat_into_small_lump():
    s, p = usim(n=1, w=2, h=2)
    i = 0
    s.a["energy"][i] = np.float32(100.0)
    cell = int(s.a["y"][i]) * 2 + int(s.a["x"][i])
    # isolate the cell to a single small lump
    p.pool_cid[cell, :] = -1
    p.pool_qty[cell, :] = 0.0
    p.U_lump[cell, :] = 0.0
    src = next(c for c in range(p.C) if np.any(p.pool_cid[c] >= 0))
    cid = int(p.pool_cid[src][p.pool_cid[src] >= 0][0])
    p._refresh_C()
    p.put(cell, cid, 1.0)
    nat = float(np.sum(p._counts(cid)))
    Cl = 3.0 * float(K_B) * nat * 1.0
    T0 = float(p.U_lump[cell][p.pool_cid[cell] == cid].sum()) / Cl
    Ucell0 = float(p.U[cell])
    paid = p.heat(i, 3.0, cid=cid)
    assert paid == pytest.approx(3.0)
    T1 = float(p.U_lump[cell][p.pool_cid[cell] == cid].sum()) / Cl
    assert T1 - T0 == pytest.approx(paid / Cl)
    assert float(p.U[cell]) == pytest.approx(Ucell0)  # cell untouched


def test_take_split_merge_conserve_heat():
    s, p = usim()
    cell = 0
    cid, have = first_lump(p, cell)
    assert have > 0.4
    p._refresh_C()
    s_idx = int(np.flatnonzero(p.pool_cid[cell] == cid)[0])
    T0 = float(p.U_lump[cell, s_idx]) / (
        3.0 * float(K_B) * float(np.sum(p._counts(cid)))
        * float(p.pool_qty[cell, s_idx]))
    Ucell0 = float(p.U[cell])
    bath0 = float(p._bath_exchange)
    Slump0 = float(p.U_lump[cell, s_idx])
    qty = float(p.pool_qty[cell, s_idx]) / 2.0
    # split: remaining lump keeps the parent temperature
    got = p.take(cell, cid, qty)
    assert got == pytest.approx(qty)
    f = got / (got + float(p.pool_qty[cell][p.pool_cid[cell] == cid].sum()))
    Q = f * Slump0
    assert float(p._bath_exchange) - bath0 == pytest.approx(Q)
    assert float(p.U[cell]) == pytest.approx(Ucell0)
    T1 = float(p.U_lump[cell, s_idx]) / (
        3.0 * float(K_B) * float(np.sum(p._counts(cid)))
        * float(p.pool_qty[cell, s_idx]))
    assert T1 == pytest.approx(T0)
    # merge back: heats add, total (cell + lump) conserved vs pre-take bath
    Stot_before_put = float(p.U.sum()) + float(p.U_lump.sum())
    p.put(cell, cid, got)
    s2 = int(np.flatnonzero(p.pool_cid[cell] == cid)[0])
    assert float(p.U_lump[cell, s2]) == pytest.approx(
        (Slump0 - Q) + Q, rel=1e-5)
    assert float(p.U.sum()) + float(p.U_lump.sum()) == pytest.approx(
        Stot_before_put, rel=1e-9)


def test_eviction_and_decay_move_heat_to_cell_or_neighbour():
    s, p = usim()
    cell = 0
    # decay path: weathering-style removal returns heat to the cell
    cid, have = first_lump(p, cell)
    p._refresh_C()
    Stot0 = float(p.U.sum()) + float(p.U_lump.sum())
    s_idx = int(np.flatnonzero(p.pool_cid[cell] == cid)[0])
    Slump0 = float(p.U_lump[cell, s_idx])
    Ucell0 = float(p.U[cell])
    cur = float(p.pool_qty[cell, s_idx])
    got, Q = p._unified_consume(cell, cid, cur / 4.0)
    assert got > 0
    p.U[cell] = float(p.U[cell]) + Q  # decay keeps matter in the cell
    assert float(p.U[cell]) - Ucell0 == pytest.approx(Q)
    assert Slump0 - float(p.U_lump[cell, s_idx]) == pytest.approx(Q)
    assert float(p.U.sum()) + float(p.U_lump.sum()) == pytest.approx(
        Stot0, rel=1e-9)
    # eviction path: fill the table, force an eviction, total conserved
    ncol = p.K
    for k in range(ncol):
        c2 = s.chem.intern((k % s.cfg.n_elements,
                            (k + 1) % s.cfg.n_elements), ((0, 1, 1),))
        p.pool_cid[cell, k] = c2
        p.pool_qty[cell, k] = np.float32(2.0)
    p.U_lump[cell, :] = 0.0
    p._ensure_U_lump()
    Cl = p._lump_C()
    p.U_lump[cell, :] = Cl[cell, :] * T_AMBIENT
    Stot1 = float(p.U.sum()) + float(p.U_lump.sum())
    bath1 = float(p._bath_exchange)
    p.put(cell, s.food_cid, 1.0)
    assert (p.evictions >= 1) or ((cell, int(s.food_cid)) in s.eco.overflow)
    assert float(p.U.sum()) + float(p.U_lump.sum()) == pytest.approx(
        Stot1, rel=1e-6)
    assert float(p._bath_exchange) == pytest.approx(bath1)


def test_checkpoint_roundtrip_keeps_lump_heat(tmp_path):
    s, p = usim(seed=2, n=2)
    for _ in range(8):
        s.step()
    path = tmp_path / "lump.npz"
    s.save(path)
    L = Sim.load(path)
    lp = next(x for x in L.layers if isinstance(x, PoolLayer))
    assert lp._unified_active()
    np.testing.assert_array_equal(lp.U_lump, p.U_lump)
    np.testing.assert_array_equal(lp.pool_cid, p.pool_cid)
    for _ in range(12):
        s.step()
        L.step()
    np.testing.assert_array_equal(lp.pool_cid, p.pool_cid)
    np.testing.assert_allclose(lp.U_lump, p.U_lump, rtol=0)
    np.testing.assert_allclose(lp.U, p.U, rtol=0)
    assert s.ledger() == L.ledger()
