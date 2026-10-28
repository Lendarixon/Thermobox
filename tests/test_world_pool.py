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
