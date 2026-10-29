"""MatterPool layer: parcels of real compounds, split/merge, fire."""
import numpy as np
import pytest

from thermobox.contracts import WorldConfig
from thermobox.sim import Sim
from thermobox import inventory as inv
from thermobox.world_pool import PoolLayer, enable_pool, T_AMBIENT


def small(**kwargs):
    config = dict(n_agents=4, max_agents=12, width=4, height=3, seed=1)
    config.update(kwargs)
    return Sim(WorldConfig(**config))


def element_totals(sim, layer=None):
    total = sim.eco.stock.astype(np.float64).sum(axis=0)
    bio_counts = np.zeros(sim.chem.n_elements)
    for k in range(2):
        atoms = np.bincount(sim.chem.graph(int(sim.eco.bio_cids[k]))[0],
                            minlength=sim.chem.n_elements)
        bio_counts += atoms * float(sim.eco.bio[:, k].sum())
    total += bio_counts
    for cids, qtys in ((sim.a["inv_cid"], sim.a["inv_qty"]),
                       (sim.eco.waste_cid, sim.eco.waste_qty)):
        for cid in np.unique(cids):
            if cid >= 0:
                q = np.asarray(qtys)[cids == cid].sum(dtype=np.float64)
                total += np.bincount(sim.chem.graph(int(cid))[0],
                                     minlength=sim.chem.n_elements) * q
    if layer is not None:
        for cid in np.unique(layer.pool_cid):
            if cid >= 0:
                q = layer.pool_qty[layer.pool_cid == cid].sum(dtype=np.float64)
                total += np.bincount(sim.chem.graph(int(cid))[0],
                                     minlength=sim.chem.n_elements) * q
        total += layer._atm_atoms
    return total


def fuel_cell(layer, fuel):
    for c in range(layer.C):
        if fuel in layer.pool_cid[c]:
            return c
    return None


def test_default_off_and_idempotent_opt_in():
    sim = small()
    assert not any(isinstance(l, PoolLayer) for l in sim.layers)
    layer = enable_pool(sim)
    assert enable_pool(sim) is layer
    assert sim.ledger()["mass_drift"] == pytest.approx(0.0, abs=1e-9)


def test_planet_is_compounds_not_free_atoms():
    sim = small()
    layer = enable_pool(sim)
    seeded = np.unique(layer.pool_cid[layer.pool_cid >= 0])
    assert len(seeded) > 0
    assert np.all(seeded >= sim.cfg.n_elements)
    assert layer.ox_cid >= sim.cfg.n_elements


def test_take_put_merge_conserve_mass():
    sim = small(n_agents=1)
    layer = enable_pool(sim)
    before = element_totals(sim, layer)
    cell = 0
    cid = int(layer.pool_cid[cell][layer.pool_cid[cell] >= 0][0])
    have = float(layer.pool_qty[cell][layer.pool_cid[cell] == cid].sum())
    # take never more than exists
    got = layer.take(cell, cid, have + 100.0)
    assert got == pytest.approx(have)
    assert layer.take(cell, cid, 1.0) == 0.0
    held = np.bincount(sim.chem.graph(cid)[0],
                       minlength=sim.chem.n_elements) * got
    np.testing.assert_allclose(element_totals(sim, layer), before - held,
                               rtol=1e-6)
    # put merges into the same slot (lazy coalescing)
    layer.put(cell, cid, got)
    assert np.sum(layer.pool_cid[cell] == cid) == 1
    np.testing.assert_allclose(element_totals(sim, layer), before, rtol=1e-6)
    # fill the table then force an eviction: still conserved
    ncol = layer.K
    filler = []
    for k in range(ncol):
        c2 = sim.chem.intern((k % sim.cfg.n_elements,
                              (k + 1) % sim.cfg.n_elements), ((0, 1, 1),))
        filler.append(c2)
        layer.pool_cid[cell, k] = c2
        layer.pool_qty[cell, k] = np.float32(2.0)
    before2 = element_totals(sim, layer)
    layer.put(cell, sim.food_cid, 1.0)
    assert layer.merged_mass > 0
    # put() merges mass from the caller's hands (cf. agent_put from
    # inventory): the added food atoms are part of the expectation.
    expect = before2 + np.bincount(
        sim.chem.graph(sim.food_cid)[0],
        minlength=sim.chem.n_elements) * 1.0
    np.testing.assert_allclose(element_totals(sim, layer), expect, rtol=1e-6)


def test_determinism_equal_seeds():
    a = small()
    la = enable_pool(a)
    b = small()
    lb = enable_pool(b)
    for _ in range(20):
        a.step()
        b.step()
    np.testing.assert_array_equal(la.pool_cid, lb.pool_cid)
    np.testing.assert_array_equal(la.pool_qty, lb.pool_qty)
    np.testing.assert_allclose(la.T_cell, lb.T_cell, rtol=0)
    assert la.metrics() == lb.metrics()


def test_fire_needs_heat_and_fuel():
    sim = small(n_agents=0)
    layer = enable_pool(sim)
    assert len(layer.fire_rxns) > 0
    fuel = next(iter(layer.fire_rxns))
    cell = fuel_cell(layer, fuel)
    assert cell is not None
    # cold cell with fuel: no fire
    for _ in range(10):
        sim.step()
    assert layer.fire_events == 0
    # hot cell without fuel: no fire
    empty = None
    for c in range(layer.C):
        if not np.any(layer.pool_cid[c] >= 0):
            empty = c
            break
    if empty is None:
        empty = 0
        layer.pool_cid[empty] = -1
        layer.pool_qty[empty] = 0.0
    layer.T_cell[empty] = 4.0
    for _ in range(10):
        sim.step()
    assert layer.fire_events == 0
    # hot cell with fuel: burns (isolated burn calls: live ticks would add
    # regrowth influx, which is real mass inflow, not a pool error)
    layer.T_cell[cell] = 4.0
    before = element_totals(sim, layer)
    burned = False
    for _ in range(20):
        layer.T_cell[cell] = max(float(layer.T_cell[cell]), 4.0)
        n0 = layer.fire_events
        layer._burn_cell(cell)
        if layer.fire_events > n0:
            burned = True
            break
    assert burned
    assert layer.burned_mass > 0
    np.testing.assert_allclose(element_totals(sim, layer), before, rtol=1e-6)


def test_fire_ends():
    sim = small(n_agents=0)
    layer = enable_pool(sim)
    fuel = next(iter(layer.fire_rxns))
    cell = fuel_cell(layer, fuel)
    layer.T_cell[cell] = 4.0
    for _ in range(300):
        sim.step()
    events = layer.fire_events
    assert events > 0
    for _ in range(60):
        sim.step()
    assert layer.fire_events == events  # fuel, oxidiser or T ran out
    assert float(layer.T_cell[cell]) < layer.ignition_T


def test_forced_heat_ignites_and_teaches():
    sim = small()
    layer = enable_pool(sim)
    fuel = next(iter(layer.fire_rxns))
    cell = fuel_cell(layer, fuel)
    i = 0
    sim.a["x"][i], sim.a["y"][i] = cell % 4, cell // 4
    sim.a["energy"][i] = 500.0
    e0 = float(sim.a["energy"][i])
    for _ in range(40):
        layer.heat(i, 3.0)
        sim.step()
        if layer.fire_events:
            break
    assert layer.fire_events > 0  # fire is possible via heat + fuel
    assert float(sim.a["energy"][i]) < e0  # heating was paid for
    for _ in range(200):
        sim.step()
    assert layer.learning_updates > 0  # surprise from experienced outcome


def test_hot_cells_hurt_agents():
    sim = small(n_agents=1)
    layer = enable_pool(sim)
    i = 0
    cell = sim._cell(i)
    layer.T_cell[cell] = 5.0
    h0 = float(sim.a["health"][i])
    sim.step()
    assert float(sim.a["health"][i]) < h0


def test_normal_run_counts_ignitions_and_closes():
    sim = small(n_agents=12, max_agents=24)
    layer = enable_pool(sim, exploration=0.3)
    for _ in range(80):
        sim.step()
    m = layer.metrics()
    assert isinstance(m["pool_ignitions"], int)
    assert abs(sim.ledger()["mass_drift"]) < 1e-4
    assert m["pool_lumps_per_cell"] > 0


def test_checkpoint_roundtrip(tmp_path):
    sim = small()
    enable_pool(sim)
    for _ in range(8):
        sim.step()
    path = tmp_path / "pool.npz"
    sim.save(path)
    loaded = Sim.load(path)
    la = next(l for l in sim.layers if isinstance(l, PoolLayer))
    lb = next(l for l in loaded.layers if isinstance(l, PoolLayer))
    assert lb.metrics() == la.metrics()
    for _ in range(12):
        sim.step()
        loaded.step()
    np.testing.assert_array_equal(la.pool_cid, lb.pool_cid)
    np.testing.assert_allclose(la.T_cell, lb.T_cell, rtol=0)
    assert sim.ledger() == loaded.ledger()


def test_lump_stability_and_invalid_params():
    sim = small()
    layer = enable_pool(sim)
    assert layer.lump_stability(sim.food_cid) >= 0
    assert layer.lump_stability(-5) == 0.0
    with pytest.raises(ValueError):
        PoolLayer(sim, K=1)
    with pytest.raises(ValueError):
        PoolLayer(sim, exploration=2.0)


def test_eviction_picks_lowest_mass_x_stability():
    sim = small(n_agents=1)
    layer = enable_pool(sim)
    cell = 0
    filler = []
    for k in range(layer.K):
        c2 = sim.chem.intern((k % sim.cfg.n_elements,
                              (k + 1) % sim.cfg.n_elements), ((0, 1, 1),))
        filler.append(c2)
        layer.pool_cid[cell, k] = c2
        layer.pool_qty[cell, k] = np.float32(2.0)
    expect_victim = min(filler,
                        key=lambda c: layer._evict_score(c, 2.0))
    before = element_totals(sim, layer)
    layer.put(cell, sim.food_cid, 1.0)
    # eviction report: what was evicted
    assert layer.evictions == 1
    assert layer.last_evicted_cid == int(expect_victim)
    assert layer.last_evicted_qty == pytest.approx(2.0)
    assert layer.evicted_mass > 0
    assert layer.merged_mass > 0
    expect = before + np.bincount(
        sim.chem.graph(sim.food_cid)[0],
        minlength=sim.cfg.n_elements) * 1.0
    np.testing.assert_allclose(element_totals(sim, layer), expect, rtol=1e-6)


def test_fire_diagnosis_counters():
    sim = small(n_agents=1)
    layer = enable_pool(sim)
    assert len(layer.fire_rxns) > 0
    # hot cell with nothing in it: no-fuel cause
    cell = 0
    layer.pool_cid[cell] = -1
    layer.pool_qty[cell] = 0.0
    layer.T_cell[cell] = 4.0
    layer._burn_cell(cell)
    assert layer.fire_events == 0
    assert layer.fire_no_fuel == 1
    # hot cell with fuel but below every barrier: below-barrier cause
    fuel = next(iter(layer.fire_rxns))
    fcell = fuel_cell(layer, fuel)
    assert fcell is not None
    layer.T_cell[fcell] = 1.2  # below ignition_T floor
    n0 = layer.fire_below_barrier
    layer._burn_cell(fcell)
    assert layer.fire_events == 0
    assert layer.fire_below_barrier == n0 + 1
    # heat paid in a fuel-free cell is diagnosed at heat time
    sim.a["energy"][0] = 500.0
    sim.a["x"][0], sim.a["y"][0] = cell % 4, cell // 4
    h0 = layer.heats_no_fuel
    assert layer.heat(0, 1.0) > 0
    assert layer.heats_no_fuel == h0 + 1
    m = layer.metrics()
    for k in ("pool_fire_no_fuel", "pool_fire_no_oxidiser",
              "pool_fire_below_barrier", "pool_heats_no_fuel",
              "pool_evictions", "pool_evicted_mass",
              "pool_last_evicted_cid", "pool_n_fuels"):
        assert k in m


def test_learning_only_witnessed_not_expiry():
    sim = small(n_agents=1)
    layer = enable_pool(sim)
    # no fuel anywhere: nothing can burn, heats can only expire
    layer.pool_cid[:] = -1
    layer.pool_qty[:] = 0.0
    layer.credit_horizon = 5
    sim.a["energy"][0] = 500.0
    assert layer.heat(0, 1.0) > 0
    for _ in range(12):
        sim.step()
    assert layer.expired > 0
    assert layer.learning_updates == 0  # expiry must not teach


def test_pool_K_independent_of_config():
    # `pool` is an on/off layer flag since A1 (docs/PLAN_WORKERS.md); K stays a layer argument.
    assert "K" not in WorldConfig.__dataclass_fields__ \
        and "pool_K" not in WorldConfig.__dataclass_fields__
    results = {}
    for K in (8, 16):
        sim = small(n_agents=2)
        layer = enable_pool(sim, K=K)
        assert layer.K == K
        assert layer.pool_cid.shape == (layer.C, K)
        before = element_totals(sim, layer)
        for _ in range(30):
            sim.step()
        # ledger drift small and lumps/cell within the table size
        assert abs(sim.ledger()["mass_drift"]) < 1e-4
        m = layer.metrics()
        assert m["pool_lumps_per_cell"] <= K + 1e-9
        results[K] = (m["pool_lumps_per_cell"], layer.evictions)
    assert results[8][0] > 0 and results[16][0] > 0


def test_exchange_fire_witness_seed2():
    """Seed-2 fire physics via the generic exchange operator.

    Heat a fuel-containing cell with recorded external heat to
    max(1.6, barrier)+0.2, run isolated burn attempts with the real
    Arrhenius draw (>=1 burn within 64 attempts); a fuel-free control cell
    at the same temperature has zero events over the same attempts.
    """
    sim = Sim(WorldConfig(seed=2, width=32, height=32, n_agents=0,
                          max_agents=1))
    layer = enable_pool(sim, exchange_fire=True)
    assert len(layer.fire_rxns) > 0
    present = {int(c) for c in np.unique(layer.pool_cid) if c >= 0}
    fuels = sorted(f for f in layer.fire_rxns if f in present)
    assert fuels
    fuel = min(fuels, key=lambda f: float(layer.fire_rxns[f].barrier))
    rxn = layer.fire_rxns[fuel]
    cell = fuel_cell(layer, fuel)
    assert cell is not None
    target = max(1.6, float(rxn.barrier)) + 0.2
    external_heat = (target - float(layer.T_cell[cell])) * layer.heat_cap
    assert external_heat > 0
    layer.heat_sink(np.array([cell]), np.array([external_heat]))
    assert float(layer.T_cell[cell]) == pytest.approx(target)
    n0 = layer.fire_events
    burned = False
    for _ in range(64):
        layer.T_cell[cell] = max(float(layer.T_cell[cell]), target)
        before = layer.fire_events
        layer._burn_cell(int(cell))
        if layer.fire_events > before:
            burned = True
            break
    assert burned  # >=1 burn event within 64 attempts
    assert layer.fire_events > n0
    # fuel-free control at the same temperature: zero events
    ctrl = None
    for c in range(layer.C):
        if not np.any(layer.pool_cid[c] >= 0):
            ctrl = c
            break
    if ctrl is None:
        ctrl = 0
        layer.pool_cid[ctrl] = -1
        layer.pool_qty[ctrl] = 0.0
    layer.T_cell[ctrl] = target
    c0 = layer.fire_events
    for _ in range(64):
        layer.T_cell[ctrl] = max(float(layer.T_cell[ctrl]), target)
        layer._burn_cell(int(ctrl))
    assert layer.fire_events == c0


def _formation_sim(**kwargs):
    from thermobox.sim import Sim as _Sim
    config = dict(n_agents=0, max_agents=12, width=4, height=3, seed=1)
    config.update(kwargs)
    return _Sim(WorldConfig(**config), thermodynamics="formation")


def test_formation_U_primary_and_boundary_work():
    sim = _formation_sim()
    layer = enable_pool(sim)
    assert np.allclose(layer.U, 6.0 * layer.T_cell)
    dU = layer.set_temperature_for_test(0, 1.5)
    assert dU == pytest.approx(3.0)
    assert float(layer.U[0]) == pytest.approx(9.0)
    assert float(layer.T_cell[0]) == pytest.approx(1.5)
    assert sim._energy_boundary > float(sim.a["energy"].sum())


def test_formation_fire_returns_net_dH_to_U():
    sim = _formation_sim(seed=2, width=32, height=32)
    layer = enable_pool(sim)
    present = {int(c) for c in np.unique(layer.pool_cid) if c >= 0}
    fuels = sorted(f for f in layer.fire_rxns if f in present)
    assert fuels
    fuel = min(fuels, key=lambda f: float(layer.fire_rxns[f].barrier))
    rxn = layer.fire_rxns[fuel]
    cell = next(c for c in range(layer.C) if fuel in layer.pool_cid[c])
    target = max(1.6, float(rxn.barrier)) + 0.2
    layer.set_temperature_for_test(cell, target)
    U0 = float(layer.U[cell])
    H0 = layer.pool_H_total() + float(layer._atm_H)
    n0 = layer.fire_events
    for _ in range(64):
        layer.U[cell] = max(float(layer.U[cell]), target * layer.heat_cap)
        layer._sync_T_from_U()
        before = layer.fire_events
        layer._burn_cell(int(cell))
        if layer.fire_events > before:
            break
    assert layer.fire_events > n0
    dh = (sum(sim.chem.formation_energy(c) * q for c, q in rxn.produces.items())
          - sum(sim.chem.formation_energy(c) * q for c, q in rxn.consumes.items()))
    assert dh < 0
    assert float(layer.U[cell]) - U0 > 0  # retained, not dropped
