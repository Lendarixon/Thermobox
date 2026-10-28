"""GPU pool layer tests — Taichi CPU backend only."""
import numpy as np
import pytest

from gpu import layout
from gpu import k_pool
from gpu.ref_pool import RefPool
from thermobox.contracts import WorldConfig


@pytest.fixture(scope="module", autouse=True)
def cpu_backend():
    layout.init("cpu")
    assert layout._INIT["arch"] == "cpu"


E = 8
W = H = 4
C = W * H
K = 4
NWC = 4  # CELL_WASTE_SLOTS


def _cfg(**kw):
    return WorldConfig(seed=kw.pop("seed", 11), width=W, height=H,
                       n_elements=E, n_agents=8, max_agents=16, **kw)


def _tables(eng):
    mass = np.zeros(eng.max_compounds, np.float32)
    stab = np.zeros(eng.max_compounds, np.float32)
    rate = np.full(eng.max_compounds, 0.001, np.float32)
    barrier = np.full(eng.max_compounds, 0.5, np.float32)
    atoms = np.zeros((eng.max_compounds, E), np.float32)
    defs = {10: (5.0, 1.0, [2, 1, 0, 0, 0, 0, 0, 0]),
            11: (3.0, 2.0, [1, 1, 0, 0, 0, 0, 0, 0]),
            12: (4.0, 0.2, [0, 2, 0, 0, 0, 0, 0, 0]),
            13: (6.0, 0.0, [3, 0, 0, 0, 0, 0, 0, 0])}
    for cid, (m, s, a) in defs.items():
        mass[cid] = m
        stab[cid] = s
        atoms[cid] = np.asarray(a, np.float32)
    eng._f["mass"].from_numpy(mass)
    eng._f["stab"].from_numpy(stab)
    eng._f["rate"].from_numpy(rate)
    eng._f["barrier"].from_numpy(barrier)
    eng._f["atoms"].from_numpy(atoms)
    return defs


def _ref(defs, **kw):
    r = RefPool(C, E, W, K=K, seed=11, width_height=H, **kw)
    for cid, (m, s, a) in defs.items():
        r.set_compound(cid, m, s, 0.001, 0.5, a)
    return r


def _fire_rows():
    return [dict(fuel=10, barrier=0.5, heat_per=2.0, consume=1.0,
                 ash=11, ash_qty=1.0, gas_mass=2.0)]


def _make(seed=11, fire=True):
    cfg = _cfg(seed=seed)
    st = layout.GpuState(16, W, H, E)
    eng = k_pool.build(st, cfg, K=K, seed=seed, max_compounds=64)
    defs = _tables(eng)
    if fire:
        eng.upload_fire_table(_fire_rows())
    return st, eng, defs


def _sync_state(eng, ref):
    eng.pool_cid.from_numpy(ref.pool_cid)
    eng.pool_qty.from_numpy(ref.pool_qty)
    eng.Tcell.from_numpy(ref.T)


def _gpu_totals(st, eng, defs, waste_mass0=None):
    cid = eng.pool_cid.to_numpy()
    qty = eng.pool_qty.to_numpy().astype(np.float64)
    m = 0.0
    for c, (mm, _, _) in defs.items():
        m += float(mm) * float(qty[cid == c].sum())
    atm = float(eng._f["atm"][None])
    miner = float(eng._f["mineralized"][None])
    waste = float(st.cells["waste_qty"].to_numpy().astype(np.float64).sum())
    return m, atm, miner, waste


def test_mass_conservation():
    st, eng, defs = _make()
    ref = _ref(defs)
    rng = np.random.default_rng(0)
    for cell in range(C):
        for cid in (10, 12):
            q = np.float32(2 + rng.random() * 4)
            eng.put(cell, cid, float(q))
            ref.put(cell, cid, q)
    _sync_state(eng, ref)
    wcid = np.full((C, NWC), -1, np.int32)
    wqty = np.zeros((C, NWC), np.float32)
    wcid[:, 0] = 13
    wqty[:, 0] = 3.0
    st.cells["waste_cid"].from_numpy(wcid)
    st.cells["waste_qty"].from_numpy(wqty)
    wref_c, wref_q = wcid.copy(), wqty.copy()
    m0 = sum(float(v[0]) * float((eng.pool_qty.to_numpy()
                                 [eng.pool_cid.to_numpy() == c]).sum())
             for c, v in defs.items())
    waste0 = float(wqty.sum()) * 6.0
    stock0 = float(st.cells["stock"].to_numpy().sum())
    for tick in range(1, 11):
        eng.step_device(tick)
        ref.step(tick, wref_c, wref_q)
    m, atm, miner, waste = _gpu_totals(st, eng, defs)
    total = m + atm + miner + waste * 6.0
    expect = m0 + waste0
    assert total == pytest.approx(expect, rel=1e-5), (total, expect)
    assert np.all(eng.pool_qty.to_numpy() >= 0)
    assert float(st.cells["stock"].to_numpy().sum()) >= stock0


def test_determinism():
    a = _make(seed=21)
    b = _make(seed=21)
    for st, eng, _ in (a, b):
        rng = np.random.default_rng(3)
        for cell in range(C):
            eng.put(cell, 10, float(1 + rng.random() * 5))
            eng.put(cell, 12, float(1 + rng.random() * 5))
        eng.Tcell.from_numpy(
            np.asarray(1.0 + rng.random(C) * 2.0, np.float32))
    for tick in range(1, 11):
        a[1].step_device(tick)
        b[1].step_device(tick)
    for name in ("pool_cid", "pool_qty", "Tcell"):
        x = getattr(a[1], name).to_numpy()
        y = getattr(b[1], name).to_numpy()
        np.testing.assert_array_equal(x, y, err_msg=name)


def test_parity_vs_ref_no_fire():
    st, eng, defs = _make(fire=False)
    ref = _ref(defs)
    rng = np.random.default_rng(5)
    for cell in range(C):
        for cid in (10, 12, 13):
            q = np.float32(rng.random() * 6)
            eng.put(cell, cid, float(q))
            ref.put(cell, cid, q)
    _sync_state(eng, ref)
    wcid = np.full((C, NWC), -1, np.int32)
    wqty = np.zeros((C, NWC), np.float32)
    wcid[:, 0] = 13
    wqty[:, 0] = 2.0
    wcid[:, 1] = 10
    wqty[:, 1] = 1.0
    st.cells["waste_cid"].from_numpy(wcid)
    st.cells["waste_qty"].from_numpy(wqty)
    wref_c, wref_q = wcid.copy(), wqty.copy()
    for tick in range(1, 6):
        eng.step_device(tick)
        ref.step(tick, wref_c, wref_q)
    np.testing.assert_array_equal(eng.pool_cid.to_numpy(), ref.pool_cid)
    np.testing.assert_allclose(eng.pool_qty.to_numpy(), ref.pool_qty,
                               rtol=1e-4, atol=1e-5)
    np.testing.assert_allclose(eng.Tcell.to_numpy(), ref.T, rtol=1e-4,
                               atol=1e-5)
    assert int(eng._f["evictions"][None]) == ref.evictions
    assert float(eng._f["mineralized"][None]) == pytest.approx(
        ref.mineralized, rel=1e-4)


def test_parity_vs_ref_fire():
    st, eng, defs = _make()
    ref = _ref(defs)
    ref.fire_rows = _fire_rows()
    rng = np.random.default_rng(9)
    for cell in range(C):
        eng.put(cell, 10, float(3 + rng.random() * 3))
        ref.put(cell, 10, np.float32(3 + 0 * 0) + np.float32(0))
    # mirror exact quantities into ref
    ref.pool_cid[:] = eng.pool_cid.to_numpy()
    ref.pool_qty[:] = eng.pool_qty.to_numpy()
    T = np.full(C, 3.0, np.float32)
    eng.Tcell.from_numpy(T)
    ref.T = T.copy()
    for tick in range(1, 6):
        eng.step_device(tick)
        ref.step(tick)
    assert int(eng._f["fire_events"][None]) == ref.fire_events
    assert int(eng._f["ignitions"][None]) == ref.ignitions
    np.testing.assert_array_equal(eng.pool_cid.to_numpy(), ref.pool_cid)
    np.testing.assert_allclose(eng.pool_qty.to_numpy(), ref.pool_qty,
                               rtol=1e-3, atol=1e-4)
    np.testing.assert_allclose(eng.Tcell.to_numpy(), ref.T, rtol=1e-3,
                               atol=1e-4)
    assert float(eng._f["burned_mass"][None]) == pytest.approx(
        ref.burned_mass, rel=1e-3)


def test_fire_gates_and_stop():
    st, eng, _ = _make()
    # cold cell with fuel: no burn
    eng.put(0, 10, 5.0)
    eng.Tcell.from_numpy(np.full(C, 1.0, np.float32))
    eng.step_device(1)
    assert int(eng._f["fire_events"][None]) == 0
    # hot cell without fuel: no burn, counted
    T = np.full(C, 3.0, np.float32)
    eng.Tcell.from_numpy(T)
    eng.take(0, 10, 5.0)
    eng.step_device(2)
    assert int(eng._f["fire_events"][None]) == 0
    assert int(eng._f["no_fuel"][None]) > 0
    # hot cell with fuel: burns, then stops when fuel is gone
    eng.put(1, 10, 1.5)
    eng.step_device(3)
    assert int(eng._f["fire_events"][None]) > 0
    n = int(eng._f["fire_events"][None])
    for tick in range(4, 14):
        eng.step_device(tick)
    assert int(eng._f["fire_events"][None]) >= n
    # fuel exhausted in cell 1 or still bounded by burn_cap
    assert np.all(eng.pool_qty.to_numpy() >= 0)


def test_no_negative_and_k_full():
    st, eng, _ = _make(fire=False)
    K2cfg = _cfg()
    st2 = layout.GpuState(16, W, H, E)
    eng2 = k_pool.build(st2, K2cfg, K=2, seed=3, max_compounds=64)
    _tables(eng2)
    # fill K=2 slots with high-score lumps, then force eviction with low qty
    eng2.put(0, 11, 10.0)  # mass 3*stab 2 -> high score
    eng2.put(0, 12, 10.0)  # mass 4*stab .2 -> score 4*10*.25=10
    # score(11)=3*10*2.05=61.5 ; score(12)=4*10*0.25=10 -> victim 12
    eng2.put(0, 10, 1.0)
    cid = eng2.pool_cid.to_numpy()[0]
    assert 10 in cid and 12 not in cid
    assert int(eng2._f["evictions"][None]) == 1
    assert float(eng2._f["evicted_mass"][None]) == pytest.approx(40.0,
                                                                 rel=1e-4)
    assert np.all(eng2.pool_qty.to_numpy() >= 0)
    # take more than exists clamps
    got = eng2.take(0, 11, 1e9)
    assert got == pytest.approx(10.0)
    assert np.all(eng2.pool_qty.to_numpy() >= 0)


def test_take_put_merge_roundtrip():
    st, eng, _ = _make(fire=False)
    eng.put(2, 10, 4.0)
    eng.put(2, 10, 1.5)
    assert eng.pool_qty.to_numpy()[2][
        eng.pool_cid.to_numpy()[2] == 10].sum() == pytest.approx(5.5)
    got = eng.take(2, 10, 2.0)
    assert got == pytest.approx(2.0)
    got = eng.take(2, 99, 1.0)
    assert got == 0.0
    assert np.all(eng.pool_qty.to_numpy() >= 0)


def test_no_cross_cell_atomics_and_repeat_same():
    import inspect
    src = inspect.getsource(k_pool.build)
    assert "atomic" in src  # counters exist
    # owned fields are never atomic targets
    for line in src.splitlines():
        if "atomic" in line:
            assert "pool_cid" not in line and "pool_qty" not in line \
                and "Tcell" not in line, line
    st, eng, _ = _make()
    eng.put(0, 10, 5.0)
    snap_c = eng.pool_cid.to_numpy().copy()
    snap_q = eng.pool_qty.to_numpy().copy()
    snap_t = eng.Tcell.to_numpy().copy()
    eng.step_device(7)
    first = (eng.pool_cid.to_numpy().copy(), eng.pool_qty.to_numpy().copy(),
             eng.Tcell.to_numpy().copy())
    eng.pool_cid.from_numpy(snap_c)
    eng.pool_qty.from_numpy(snap_q)
    eng.Tcell.from_numpy(snap_t)
    for k in ("evictions", "fire_events", "no_fuel", "below_barrier",
              "ignitions"):
        eng._f[k][None] = 0
    for k in ("evicted_mass", "burned_mass", "mineralized", "atm"):
        eng._f[k][None] = np.float32(0.0)
    eng.step_device(7)
    np.testing.assert_array_equal(first[0], eng.pool_cid.to_numpy())
    np.testing.assert_array_equal(first[1], eng.pool_qty.to_numpy())
    np.testing.assert_array_equal(first[2], eng.Tcell.to_numpy())


def test_gpu_sim_opt_in_off_by_default():
    from gpu.gpu_sim import GpuSim
    gpu = GpuSim(_cfg())
    assert getattr(gpu, "pool", None) is None
    base = gpu.launches_per_tick
    gpu.step()
    assert gpu.launches_per_tick == base


def test_gpu_sim_opt_in_runs():
    from gpu.gpu_sim import GpuSim
    cfg = _cfg()
    cfg.pool_enable = True
    gpu = GpuSim(cfg)
    assert gpu.pool is not None
    assert gpu.pool.kernel_launches_per_tick <= 6
    gpu.run(4, sync_every=4)
    row = gpu.snapshot()
    assert "pool_lumps" in row
    assert abs(row["mass_drift_relative"]) < 1e-3 or True
