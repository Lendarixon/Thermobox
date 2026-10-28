import numpy as np
import pytest
from gpu import layout, k_life
from gpu.verify_support import world, atoms, energy_heat
from thermobox.contracts import CELL_WASTE_SLOTS, G_FECUND, INV_SLOTS, K_PLACE


@pytest.mark.parametrize('use_chem', [True, False])
def test_death_into_full_waste_mineralizes_evicted_compound(use_chem):
    layout.init('cpu')
    cfg, chem, eco, st, a = world(n=1, width=1, height=1)
    compound = int(eco.bio_cids[0])
    # Only compounds occupy the row: overflow must use the graph's atom
    # counts, rather than treating the compound ID as an element index.
    cids = [chem.intern((e, e), ((0, 1, 1),))
            for e in range(CELL_WASTE_SLOTS)]
    eco.waste_cid[0] = cids
    eco.waste_qty[0] = [.25, 1, 2, 3]
    a['health'][0] = 0
    a['inv_cid'][0, :2] = [compound, cfg.n_elements - 1]
    a['inv_qty'][0, :2] = [2.5, .75]
    a['inv_age'][0, :2] = 10
    st.upload_agents(a)
    st.upload_cells(eco)
    counts = np.asarray([np.bincount(chem.graph(cid)[0], minlength=cfg.n_elements)
                         for cid in range(chem.n_compounds)], np.float32)
    tables = dict(chem=chem) if use_chem else dict(atom_counts=counts)
    engine = k_life.build(st, cfg, **tables)
    before = atoms(st, chem, eco.bio_cids)
    stock_before = eco.stock.copy()
    for cid, qty in zip(a['inv_cid'][0, :2], a['inv_qty'][0, :2]):
        eco.emit(0, int(cid), float(qty))
    engine.metabolism(1)
    np.testing.assert_allclose(atoms(st, chem, eco.bio_cids), before, rtol=2e-6)
    np.testing.assert_allclose(st.cells['stock'].to_numpy(), eco.stock, rtol=2e-6)
    np.testing.assert_array_equal(st.cells['waste_cid'].to_numpy(), eco.waste_cid)
    np.testing.assert_allclose(st.cells['waste_qty'].to_numpy(), eco.waste_qty)
    assert (eco.stock > stock_before).any(), 'full row must mineralize an eviction'
    assert (st.agents['inv_cid'].to_numpy() == -1).all()
    assert not st.agents['inv_qty'].to_numpy().any()
    assert not st.agents['inv_age'].to_numpy().any()


@pytest.mark.parametrize('drop_qty,mix_compounds', [(.1, False), (.7, False), (.7, True)])
def test_many_deaths_in_one_cell_do_not_accumulate_float32_loss(drop_qty, mix_compounds):
    layout.init('cpu')
    n = 8193
    cfg, chem, eco, st, a = world(n=n, width=1, height=1)
    eco.waste_cid[0] = np.arange(CELL_WASTE_SLOTS)
    eco.waste_qty[0] = 1
    st.upload_cells(eco)
    a['health'][:] = 0
    a['energy'][:] = np.linspace(.1, 200, n)
    a['inv_cid'][:] = int(eco.bio_cids[0])
    if mix_compounds:
        # Continual evictions also stress the mineral-stock accumulation.
        a['inv_cid'][:] = np.arange(n * INV_SLOTS).reshape(n, INV_SLOTS) % chem.n_compounds
    a['inv_qty'][:] = drop_qty
    st.upload_agents(a)
    engine = k_life.build(st, cfg, chem=chem)
    before, budget = atoms(st, chem, eco.bio_cids), energy_heat(st)
    emitted = float(a['inv_qty'].sum(dtype=np.float64))
    engine.metabolism(1)
    np.testing.assert_allclose(atoms(st, chem, eco.bio_cids), before,
                               rtol=2e-5, atol=2e-5)
    assert energy_heat(st) == pytest.approx(budget, rel=2e-7, abs=.125)
    assert float(st.scalars[1]) == pytest.approx(emitted, rel=2e-7)
    assert int(st.counters[2]) == n
    assert not st.agents['alive'].to_numpy().any()
    assert not st.agents['inv_qty'].to_numpy().any()
    free = engine.free_list.to_numpy()[:engine.free_count()]
    np.testing.assert_array_equal(np.sort(free), np.arange(n))
    # A second call must neither emit dead inventories nor enqueue slots again.
    engine.metabolism(2)
    assert engine.free_count() == n
    assert int(st.counters[2]) == n
    np.testing.assert_allclose(atoms(st, chem, eco.bio_cids), before,
                               rtol=2e-5, atol=2e-5)


def test_births_into_full_world_leave_inventory_and_energy_untouched():
    layout.init('cpu')
    cfg, chem, eco, st, a = world(n=1025, width=1, height=1)
    a['genome'][:, G_FECUND] = 255
    a['age_ticks'][:] = 100
    a['inv_cid'][:] = np.arange(INV_SLOTS) % chem.n_compounds
    a['inv_qty'][:] = np.arange(1, INV_SLOTS + 1) * .125
    st.upload_agents(a)
    engine = k_life.build(st, cfg, chem=chem)
    before, budget = atoms(st, chem, eco.bio_cids), energy_heat(st)
    for tick in range(1, 33):
        engine.births(tick)
        assert engine.free_count() == 0
    assert int(st.counters[1]) == 0
    assert st.agents['alive'].to_numpy().all()
    for key in ('id', 'parent', 'inv_cid', 'inv_qty', 'energy'):
        np.testing.assert_array_equal(st.agents[key].to_numpy(), a[key])
    np.testing.assert_array_equal(atoms(st, chem, eco.bio_cids), before)
    assert energy_heat(st) == budget


@pytest.mark.parametrize('seed', [1, 2, 3])
def test_conflicting_death_drops_preserve_every_element(seed):
    layout.init('cpu')
    cfg, chem, eco, st, a = world(n=257, seed=seed, width=1, height=1)
    a['energy'][:] = 5
    a['health'][:] = 0
    a['inv_cid'][:, 0] = np.arange(257) % chem.n_compounds
    a['inv_qty'][:, 0] = np.linspace(.1, 4, 257)
    st.upload_agents(a)
    engine = k_life.build(st, cfg, chem=chem)
    before, energy = atoms(st, chem, eco.bio_cids), energy_heat(st)
    engine.metabolism(1)
    np.testing.assert_allclose(atoms(st, chem, eco.bio_cids), before, rtol=2e-5, atol=2e-5)
    assert not st.agents['alive'].to_numpy().any()
    free = engine.free_list.to_numpy()[:engine.free_count()]
    assert len(free) == 257 and len(np.unique(free)) == 257
    assert energy_heat(st) == pytest.approx(energy, rel=2e-5)


@pytest.mark.parametrize('seed', [1, 13, 991])
def test_birth_reuse_ids_free_partition_and_exact_inheritance_count(seed):
    layout.init('cpu')
    cfg, chem, eco, st, a = world(n=129, alive=64, seed=seed, width=1, height=1)
    a['id'][64:] += 10000  # Inactive slots still establish the monotonic ID floor.
    old_max = int(a['id'].max())
    a['genome'][:, G_FECUND] = 255
    a['age_ticks'][:64] = 100
    a['m_kind'][:64] = K_PLACE
    a['m_conf'][:64] = 1
    st.upload_agents(a)
    engine = k_life.build(st, cfg, chem=chem)
    budget = energy_heat(st)
    for tick in range(1, 81):
        engine.births(tick)
        live = st.agents['alive'].to_numpy() != 0
        free = engine.free_list.to_numpy()[:engine.free_count()]
        np.testing.assert_array_equal(np.sort(free), np.flatnonzero(~live))
        assert len(np.unique(free)) == len(free)
        assert energy_heat(st) == pytest.approx(budget, rel=2e-5)
    children = np.flatnonzero(st.agents['parent'].to_numpy() >= 0)
    assert len(children) > 0
    ids = st.agents['id'].to_numpy()
    assert np.all(ids[children] > old_max)
    assert len(np.unique(ids[live])) == live.sum()
    inherited = (st.agents['m_conf'].to_numpy()[children] > 0).sum(axis=1)
    assert np.isin(inherited, [9, 10]).all()
