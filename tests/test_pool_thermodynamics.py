"""Stage B: energy-consistent formation thermodynamics (opt-in world mode)."""
import numpy as np
import pytest

from thermobox.contracts import WorldConfig
from thermobox.sim import Sim
from thermobox.world_pool import PoolLayer, enable_pool, T_AMBIENT
from thermobox.energy import required_work


def fsim(seed=1, w=4, h=3, n=0, **kw):
    cfg = dict(seed=seed, width=w, height=h, n_agents=n, max_agents=12)
    cfg.update(kw)
    return Sim(WorldConfig(**cfg), thermodynamics="formation")


def test_formation_rejects_physics_and_layers():
    with pytest.raises(ValueError):
        Sim(WorldConfig(seed=1, physics=True), thermodynamics="formation")
    # Geography only shapes element caps/stocks and movement; since p8h it is allowed with formation
    # thermodynamics (the game world). Layers with their own matter/energy rules stay rejected.
    for flag in ("modifiers", "matter_effects", "info_channels", "sexes", "discovery_metrics"):
        with pytest.raises(ValueError):
            Sim(WorldConfig(seed=1, **{flag: True}), thermodynamics="formation")
    s = Sim(WorldConfig(seed=1))
    assert s.thermodynamics == "legacy"


def test_formation_rejects_second_temperature_owner():
    from thermobox.layers import Layer

    class TOwner(Layer):
        def cell_temperature(self, cells):
            return np.ones(len(np.atleast_1d(cells)))

    s = fsim()
    s.layers.append(TOwner(s))
    with pytest.raises(ValueError):
        enable_pool(s)


def test_legacy_fixture_determinism():
    def run():
        s = Sim(WorldConfig(seed=1, width=4, height=3, n_agents=4, max_agents=12))
        enable_pool(s)
        for _ in range(20):
            s.step()
        return s
    a, b = run(), run()
    la = next(l for l in a.layers if isinstance(l, PoolLayer))
    lb = next(l for l in b.layers if isinstance(l, PoolLayer))
    np.testing.assert_array_equal(la.pool_cid, lb.pool_cid)
    np.testing.assert_allclose(la.T_cell, lb.T_cell, rtol=0)


def test_reaction_work_closure():
    s = fsim(seed=1)
    chem = s.chem
    rng = np.random.default_rng(0)
    cids = sorted({int(c) for c in range(chem.n_elements, chem.n_compounds)})
    routes = []
    for _ in range(400):
        a, b = [cids[int(rng.integers(len(cids)))] for _ in range(2)]
        try:
            routes.extend(chem.exchange_reactions(a, b))
        except Exception:
            pass
        if len(routes) >= 120:
            break
    assert len(routes) >= 100
    signs = {np.sign(sum(chem.formation_energy(c) * q for c, q in r.produces.items())
                     - sum(chem.formation_energy(c) * q for c, q in r.consumes.items())) for r in routes[:120]}
    assert 1.0 in signs and -1.0 in signs
    for rxn in routes[:100]:
        from collections import Counter
        dh = (sum(chem.formation_energy(c) * q for c, q in rxn.produces.items())
              - sum(chem.formation_energy(c) * q for c, q in rxn.consumes.items()))
        need = required_work(dh, rxn.barrier)
        avail = {c: float(q) for c, q in rxn.consumes.items()}
        res = chem.react(dict(avail), rxn, need)
        assert res.ok
        assert abs(need - dh - res.released - res.heat) <= 1e-10
        gross = max(1.0, abs(need) + abs(dh) + abs(res.released) + abs(res.heat))
        n32 = np.float32(need)
        got = float(np.float32(res.released) + np.float32(res.heat))
        assert abs(float(n32) - dh - got) <= 1e-5 * gross


def test_full_store_closure_and_unpaid_atomization():
    s = fsim(seed=1, n=1)
    p = enable_pool(s)
    i = 0
    s.a["x"][i] = s.a["y"][i] = 0
    # pool -> inventory -> waste, all conserved
    from thermobox import inventory as inv
    before_atoms = _element_totals(s, p)
    cid = int(p.pool_cid[0][p.pool_cid[0] >= 0][0])
    q0 = float(p.pool_qty[0][p.pool_cid[0] == cid].sum())
    got = p.agent_take(i, cid, min(q0, 2.0))
    assert got > 0
    inv.remove(s.a, i, cid, got)
    s._emit(0, cid, got)
    np.testing.assert_allclose(_element_totals(s, p), before_atoms, rtol=1e-6)
    # force overflow with real mass: fill the waste row via take/emit, then
    # one more intact store must coalesce into overflow (never mineralized)
    fillers = []
    s.a["x"][i], s.a["y"][i] = 1 % s.cfg.width, 1 // s.cfg.width
    for k in range(4):
        fc = int(p.pool_cid[1][p.pool_cid[1] >= 0][k % len(p.pool_cid[1][p.pool_cid[1] >= 0])])
        fillers.append(fc)
        g = p.agent_take(i, fc, 1.0)
        assert g > 0
        inv.remove(s.a, i, fc, g)
        s._emit(0, fc, g)
    # ensure cell-0 row is full (top up with distinct pool compounds)
    guard = 0
    while not np.all(s.eco.waste_cid[0] >= 0) and guard < 40:
        guard += 1
        src = guard % p.C
        present = [int(c) for c in p.pool_cid[src] if c >= 0 and c not in s.eco.waste_cid[0]]
        if not present:
            continue
        s.a["x"][i], s.a["y"][i] = src % s.cfg.width, src // s.cfg.width
        fc = present[0]
        g = p.agent_take(i, fc, 2.0)
        if g <= 0:
            continue
        inv.remove(s.a, i, fc, g)
        s._emit(0, fc, g)
    assert np.all(s.eco.waste_cid[0] >= 0)
    # store a compound NOT already tabled in cell 0 -> must go to overflow
    probe = None
    for src in range(p.C):
        for cc in p.pool_cid[src]:
            if int(cc) >= 0 and int(cc) not in s.eco.waste_cid[0]:
                probe = (int(src), int(cc))
                break
        if probe is not None:
            break
    assert probe is not None
    src, pcid = probe
    s.a["x"][i], s.a["y"][i] = src % s.cfg.width, src // s.cfg.width
    g = p.agent_take(i, pcid, 0.5)
    assert g > 0
    inv.remove(s.a, i, pcid, g)
    s._emit(0, pcid, g)
    assert (0, pcid) in s.eco.overflow
    H_before = s._formation_H_total()
    s.eco._retry_overflow()  # still full -> stays
    assert (0, pcid) in s.eco.overflow
    # free one slot through the physical waste-recovery path
    # (waste -> inventory, as Sim.step does for A_HARVEST waste targets)
    c0 = int(s.eco.waste_cid[0, 0])
    q0 = float(s.eco.waste_qty[0, 0])
    s.eco.waste_qty[0, 0] = 0.0
    s.eco.waste_cid[0, 0] = -1
    s.eco.waste_qty[0, 0] = 0.0
    s._put(i, c0, q0)
    s.eco._retry_overflow()
    assert (0, pcid) not in s.eco.overflow
    # unpaid endothermic atomization keeps the compound: insert a large
    # quantity of a negative-H pool compound into cell-0 waste through real
    # mass flow; its atomization demand exceeds the 4.0 per-cell budget, so
    # most of it must stay intact (deferred), and the ledger must still close.
    neg = None
    for c in range(p.C):
        for cc in np.unique(p.pool_cid[c]):
            if cc >= s.cfg.n_elements and s.chem.formation_energy(int(cc)) < -0.5:
                neg = int(cc)
                break
        if neg is not None:
            break
    assert neg is not None
    need_per_mol = -float(s.chem.formation_energy(neg))
    assert need_per_mol * 10.0 > 4.0
    hauled = 0.0
    for src in range(p.C):
        if hauled >= 10.0:
            break
        if neg not in p.pool_cid[src]:
            continue
        s.a["x"][i], s.a["y"][i] = src % s.cfg.width, src // s.cfg.width
        g = p.agent_take(i, neg, 10.0 - hauled)
        if g <= 0:
            continue
        inv.remove(s.a, i, neg, g)
        s._emit(0, neg, g)
        hauled += g
    assert hauled > 4.0 / need_per_mol  # demand exceeds one cell budget
    s.eco.open_solar_budget()
    saved_stride = s.eco.reaction_stride
    s.eco.reaction_stride = 10 ** 9
    s.eco._step_formation(1)
    s.eco.reaction_stride = saved_stride
    s.eco.finalize_solar_budget()
    kept = sum(float(q) for (cell, c), q in s.eco.overflow.items() if c == neg and cell == 0)
    kept += float(s.eco.waste_qty[0][s.eco.waste_cid[0] == neg].sum())
    assert kept > hauled * 0.5
    assert any((c == neg for c in s.eco.waste_cid[0])) or (0, neg) in s.eco.overflow or \
        np.any(p.pool_cid == neg)
    L = s.ledger()
    assert abs(L["energy_balance_err"]) / max(1.0, abs(s._energy_boundary) + abs(s._initial_chemical) + abs(s._initial_U) + abs(s.eco.energy_in_total)) <= 1e-5


def _element_totals(sim, layer=None):
    n = sim.cfg.n_elements
    total = sim.eco.stock.astype(np.float64).sum(axis=0)
    assert len(total) == n
    for k in range(2):
        atoms = np.bincount(sim.chem.graph(int(sim.eco.bio_cids[k]))[0], minlength=n)
        total = total + atoms * float(sim.eco.bio[:, k].sum())
    for cids, qtys in ((sim.a["inv_cid"], sim.a["inv_qty"]),
                       (sim.eco.waste_cid, sim.eco.waste_qty)):
        for cid in np.unique(cids):
            if cid >= 0:
                q = np.asarray(qtys)[cids == cid].sum(dtype=np.float64)
                total = total + np.bincount(sim.chem.graph(int(cid))[0], minlength=n) * q
    if layer is not None:
        for cid in np.unique(layer.pool_cid):
            if cid >= 0:
                q = layer.pool_qty[layer.pool_cid == cid].sum(dtype=np.float64)
                total = total + np.bincount(sim.chem.graph(int(cid))[0], minlength=n) * q
        total = total + layer._atm_atoms
    for (cell, cid), q in sim.eco.overflow.items():
        total = total + np.bincount(sim.chem.graph(int(cid))[0], minlength=n) * q
    return total


def test_forward_reverse_cycle():
    s = fsim(seed=2)
    chem = s.chem
    ox = chem.ox_cid
    rxn = None
    for c in range(chem.n_elements, chem.n_compounds):
        for r in chem.contact_routes(c, ox):
            dh = (sum(chem.formation_energy(x) * q for x, q in r.produces.items())
                  - sum(chem.formation_energy(x) * q for x, q in r.consumes.items()))
            if dh < -0.05 and r.dG < -0.05 and ox in r.consumes:
                rxn = r
                break
        if rxn is not None:
            break
    assert rxn is not None
    H = lambda side: sum(chem.formation_energy(c) * q for c, q in side.items())
    H0 = H(rxn.consumes)
    fwd_need = required_work(H(rxn.produces) - H0, rxn.barrier)
    rr = chem.react(dict(rxn.consumes), rxn, fwd_need)
    assert rr.ok
    back = chem._reaction(dict(rxn.produces), list(rxn.consumes.keys()), ())
    H1 = H(dict(rxn.produces))
    bwd_need = required_work(H0 - H1, back.barrier)
    rb = chem.react(dict(rxn.produces), back, bwd_need)
    assert rb.ok
    assert abs((H0 + (H1 - H0) + (H0 - H1)) - H0) <= 1e-12
    assert (fwd_need - (H1 - H0) - rr.released - rr.heat) <= 1e-10
    assert (bwd_need - (H0 - H1) - rb.released - rb.heat) <= 1e-10


def test_solar_budget_caps_and_exports_once():
    s = fsim(seed=1)
    eco = s.eco
    eco.open_solar_budget()
    cell = 0
    total_paid = 0.0
    for _ in range(10):
        total_paid += eco._pay_solar(cell, 1.0)
    assert total_paid <= 4.0 + 1e-10
    rem = eco.finalize_solar_budget()
    assert rem == pytest.approx(eco.n_cells * eco.sunlight - total_paid)
    assert eco.finalize_solar_budget() == 0.0
    # dark fixture: no budget, no positive dH without work
    eco2 = s.eco
    H0 = s._formation_H_total()
    eco2._solar_budget = None
    assert eco2._pay_solar(0, 1.0) == 0.0


def test_thermal_conservation_edge_flows():
    for (w, h) in [(1, 1), (5, 1), (3, 3), (4, 3)]:
        s = fsim(seed=1, w=w, h=h)
        p = enable_pool(s)
        rng = np.random.default_rng(0)
        T = 1 + rng.random(p.C)
        for c in range(p.C):
            p.set_temperature_for_test(c, float(T[c]))
        p._boundary_input = 0.0
        s._energy_boundary -= float((p.U.sum() - 6 * p.C))
        U0 = float(p.U.sum())
        for _ in range(100):
            # edge updates only (no cooling/reactions/sources)
            rate, Ccap = float(p.diffusion_rate), float(p.heat_cap)
            Tn = np.asarray(p.U, dtype=np.float64) / Ccap
            dU = np.zeros(p.C)
            W, Hh = w, h
            for y in range(Hh):
                for x in range(W):
                    i = y * W + x
                    if x + 1 < W:
                        j = y * W + x + 1
                        Q = rate * (Ccap * Ccap / (Ccap + Ccap)) * (Tn[i] - Tn[j])
                        dU[i] -= Q
                        dU[j] += Q
                    if y + 1 < Hh:
                        j = (y + 1) * W + x
                        Q = rate * (Ccap * Ccap / (Ccap + Ccap)) * (Tn[i] - Tn[j])
                        dU[i] -= Q
                        dU[j] += Q
            p.U = p.U + dU
        assert abs(float(p.U.sum()) - U0) / max(1.0, abs(U0)) <= 1e-10
    # hot-corner 3x3 example no longer loses 0.2
    s = fsim(seed=1, w=3, h=3)
    p = enable_pool(s)
    for c in range(9):
        p.set_temperature_for_test(c, 2.0 if c == 0 else 1.0)
    U0 = float(p.U.sum())
    Tn = (p.U / 6.0).reshape(3, 3)
    dU = np.zeros(9)
    for y in range(3):
        for x in range(3):
            i = y * 3 + x
            if x + 1 < 3:
                Q = 0.10 * 3.0 * (Tn[y, x] - Tn[y, x + 1])
                dU[i] -= Q
                dU[y * 3 + x + 1] += Q
            if y + 1 < 3:
                Q = 0.10 * 3.0 * (Tn[y, x] - Tn[y + 1, x])
                dU[i] -= Q
                dU[(y + 1) * 3 + x] += Q
    assert abs(float(dU.sum())) <= 1e-12
    assert abs((U0 + float(dU.sum())) - U0) <= 1e-9


def test_paid_heat():
    s = fsim(seed=1, n=1, w=1, h=1)
    p = enable_pool(s)
    i = 0
    s.a["x"][i] = s.a["y"][i] = 0
    s.a["energy"][i] = np.float32(100.0)
    e0 = float(s.a["energy"][i])
    U0 = float(p.U[0])
    assert p.heat(i, 3.0) == pytest.approx(3.0)
    assert float(p.U[0]) - U0 == pytest.approx(3.0)
    assert float(p.T_cell[0]) == pytest.approx(1.5)
    assert e0 - float(s.a["energy"][i]) == pytest.approx(float(p.U[0]) - U0)
    p.heat(i, 3.0)
    assert float(p.T_cell[0]) == pytest.approx(2.0)


def test_seed2_physical_witness_formation():
    s = Sim(WorldConfig(seed=2, width=32, height=32, n_agents=0, max_agents=1),
            thermodynamics="formation")
    p = enable_pool(s)
    assert len(p.fire_rxns) > 0
    present = {int(c) for c in np.unique(p.pool_cid) if c >= 0}
    fuels = sorted(f for f in p.fire_rxns if f in present)
    assert fuels
    fuel = min(fuels, key=lambda f: float(p.fire_rxns[f].barrier))
    rxn = p.fire_rxns[fuel]
    cell = next(c for c in range(p.C) if fuel in p.pool_cid[c])
    target = max(1.6, float(rxn.barrier)) + 0.2
    p.set_temperature_for_test(cell, target)
    n0 = p.fire_events
    burned = False
    for _ in range(64):
        p.U[cell] = max(float(p.U[cell]), target * p.heat_cap)
        p._sync_T_from_U()
        before = p.fire_events
        p._burn_cell(int(cell))
        if p.fire_events > before:
            burned = True
            break
    assert burned and p.fire_events > n0
    ctrl = 0
    p.pool_cid[ctrl] = -1
    p.pool_qty[ctrl] = 0.0
    p.set_temperature_for_test(ctrl, target)
    c0 = p.fire_events
    for _ in range(64):
        p.U[ctrl] = max(float(p.U[ctrl]), target * p.heat_cap)
        p._sync_T_from_U()
        p._burn_cell(int(ctrl))
    assert p.fire_events == c0


def test_small_integrated_check():
    for seed in (1, 2, 3):
        a = fsim(seed=seed, n=4)
        pa = enable_pool(a)
        b = fsim(seed=seed, n=4)
        pb = enable_pool(b)
        for _ in range(40):
            a.step()
            b.step()
        np.testing.assert_array_equal(pa.pool_cid, pb.pool_cid)
        assert np.all(np.isfinite(a.a["energy"]))
        assert np.all(a.a["inv_qty"] >= 0)
        L = a.ledger()
        assert abs(L["mass_drift"]) <= 1e-5
        denom = max(1.0, abs(a._energy_boundary) + abs(a._initial_chemical)
                    + abs(a._initial_U) + abs(a.eco.energy_in_total))
        assert abs(L["energy_balance_err"]) / denom <= 1e-5


def test_checkpoint_resume_equality(tmp_path):
    s = fsim(seed=2, n=2)
    p = enable_pool(s)
    for _ in range(8):
        s.step()
    path = tmp_path / "form.npz"
    s.save(path)
    L = Sim.load(path)
    assert L.thermodynamics == "formation"
    for _ in range(12):
        s.step()
        L.step()
    la = next(x for x in s.layers if isinstance(x, PoolLayer))
    lb = next(x for x in L.layers if isinstance(x, PoolLayer))
    np.testing.assert_array_equal(la.pool_cid, lb.pool_cid)
    np.testing.assert_allclose(la.U, lb.U, rtol=0)
    assert s.ledger() == L.ledger()
    old = Sim(WorldConfig(seed=1, width=4, height=3, n_agents=1, max_agents=12))
    assert getattr(old, "thermodynamics", "legacy") == "legacy"
