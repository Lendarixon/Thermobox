"""Physical closure, local agency and delayed experiential soil learning."""
import numpy as np
import pytest

from thermobox.contracts import (WorldConfig, K_PLACE, K_CLASS, A_STORE,
                                P_STABILITY, A_MOVE)
from thermobox.sim import Sim
from thermobox import inventory as inv, knowledge
from thermobox.world_soil import SoilLayer, enable_soil


def small(**kwargs):
    config = dict(n_agents=4, max_agents=12, width=4, height=3, seed=1)
    config.update(kwargs)
    return Sim(WorldConfig(**config))


def element_totals(sim):
    total = sim.eco.stock.astype(np.float64).sum(axis=0)
    for cids, qtys in ((sim.a['inv_cid'], sim.a['inv_qty']),
                        (sim.eco.waste_cid, sim.eco.waste_qty),
                        (sim.eco.bio_cids, sim.eco.bio.sum(axis=0))):
        for cid in np.unique(cids):
            if cid >= 0:
                q = np.asarray(qtys)[cids == cid].sum(dtype=np.float64)
                total += np.bincount(sim.chem.graph(int(cid))[0],
                                     minlength=sim.chem.n_elements) * q
    for layer in sim.layers:
        if hasattr(layer, 'cm_cid'):
            for cid in np.unique(layer.cm_cid):
                if cid >= 0:
                    total += np.bincount(sim.chem.graph(int(cid))[0],
                        minlength=sim.chem.n_elements) * layer.cm_qty[layer.cm_cid == cid].sum()
    return total


def give_from_stock(sim, i, cid, qty):
    cell = sim._cell(i)
    counts = np.bincount(sim.chem.graph(cid)[0], minlength=sim.chem.n_elements)
    sim.eco.stock[cell] -= counts * qty
    inv.add(sim.a, i, cid, qty)


def test_default_off_and_idempotent_opt_in():
    sim = small()
    assert not any(isinstance(l, SoilLayer) for l in sim.layers)
    assert not hasattr(sim.eco, '_soil_harvests')
    layer = enable_soil(sim)
    assert enable_soil(sim) is layer
    assert layer.mass_total() == 0
    np.testing.assert_allclose(layer.reservoir,
        sim.eco.stock.astype(np.float64) * sim.chem.elem_mass)


def test_application_is_local_paid_inventory_transfer_and_conserves_each_element():
    sim = small()
    layer = enable_soil(sim)
    cid = sim.food_cid
    give_from_stock(sim, 0, cid, .7)
    before, energy = element_totals(sim), float(sim.a['energy'][0])
    cell = sim._cell(0)
    qty = layer.apply(0, cid, .7)
    assert qty == pytest.approx(.7)
    assert float(sim.a['energy'][0]) == pytest.approx(energy-1, abs=1e-5)
    assert inv.total_qty(sim.a, 0, cid) == 0
    assert sim.eco.waste_qty[cell].sum() == pytest.approx(qty)
    np.testing.assert_allclose(element_totals(sim), before, rtol=1e-7)
    assert layer.apply(0, cid, 1) == 0
    assert layer.applied[cell] == pytest.approx(qty * sim.chem.mass(cid))


def test_weathering_releases_actual_compound_elements_and_retains_overcap():
    sim = small(n_agents=0)
    layer = enable_soil(sim)
    cid = sim.chem.intern((0, 1), ((0, 1, 1),))
    sim.eco.stock[:] = sim.eco.cap * 3
    sim.eco.emit(0, cid, 3)
    before = element_totals(sim)
    original = sim.eco.stock.copy()
    sim.eco.regrowth_rate = sim.eco.seed_rate = 0
    sim.eco._biology = lambda: None
    sim.eco._react_waste = lambda *args: None
    sim.eco.diffusion_rate = 0
    sim.eco.step(1)
    assert sim.eco.stock[0, 0] > original[0, 0]
    assert sim.eco.stock[0, 1] > original[0, 1]
    np.testing.assert_allclose(element_totals(sim), before, rtol=1e-7)
    assert np.all(sim.eco.stock >= original)


def test_stability_and_temperature_govern_the_shared_law():
    sim = small(n_agents=0)
    eco = sim.eco
    cid = sim.food_cid
    assert eco.weathering_retention(cid, .5) > eco.weathering_retention(cid, 2.)
    assert eco.weathering_retention(cid, 0.) == 1.
    props = sim.chem.properties(cid).copy()
    sim.chem.properties = lambda c: props
    props[P_STABILITY] = .1
    fast = eco.weathering_retention(cid)
    props[P_STABILITY] = 2.
    assert eco.weathering_retention(cid) > fast


def test_durable_matter_weathering_enters_same_reservoir_without_double_count():
    sim = small(n_agents=0, matter_effects=True)
    layer = enable_soil(sim)
    matter = next(l for l in sim.layers if l.name == 'matter')
    matter.deposit(0, sim.food_cid, 4)
    before = element_totals(sim)
    stock = sim.eco.stock.copy()
    layer.before_step()
    assert matter.cm_qty.sum() < 4
    assert sim.eco.stock.sum() > stock.sum()
    np.testing.assert_allclose(element_totals(sim), before, rtol=2e-7)
    assert layer.mass_total() == 0


def test_liebig_release_changes_existing_regrowth_without_capacity_bonus():
    low = small(n_agents=0)
    high = small(n_agents=0)
    food = low.eco.food_element
    limiting = int(low.eco.limiting_elements[food, 0])
    for sim in (low, high):
        sim.eco.stock[:, food] = .1 * sim.eco.cap[:, food]
        sim.eco.stock[:, limiting] = 0
        sim.eco.seed_rate = 0
    high.eco.stock[:, limiting] = high.eco.cap[:, limiting]
    before_low = low.eco.stock[:, food].copy()
    low.eco._regrow()
    high.eco._regrow()
    np.testing.assert_array_equal(low.eco.stock[:, food], before_low)
    assert np.all(high.eco.stock[:, food] > before_low)
    np.testing.assert_array_equal(high.eco.cap, low.eco.cap)


def test_experience_raises_and_failed_returns_reduce_preference():
    sim = small()
    soil = enable_soil(sim, learning_delay=1)
    cid, cell = 0, sim._cell(0)
    give_from_stock(sim, 0, cid, 2)
    soil.harvest_memory[int(sim.a['id'][0]), cell] = (.1, 0)
    soil.apply(0, cid, 1)
    sim.tick = 10
    soil.observe_harvest(0, cell, 0, 8., 8.)
    positive = soil._benefit(0, cid)
    assert positive > 0
    found, value, confidence = knowledge.mem_read(sim.a, 0, K_PLACE, cell, sim.tick)
    assert found and value[1] > .1 and confidence > 0
    soil.apply(0, cid, 1)
    sim.tick += 10
    soil.observe_harvest(0, cell, 0, 0., 8.)
    assert soil._benefit(0, cid) < positive
    assert soil.learning_updates == 2


def test_no_truth_in_application_preferences():
    sim = small()
    soil = enable_soil(sim)
    cid = sim.food_cid
    gain = soil.expected_gain(0, cid, 2.)
    sim.chem.properties = lambda *args: (_ for _ in ()).throw(AssertionError('oracle'))
    sim.eco.stock[:] *= .01
    sim.eco.bio[:] *= 100
    assert soil.expected_gain(0, cid, 2.) == gain


def test_timeout_decays_support_and_reused_row_cannot_receive_old_credit():
    sim = small()
    soil = enable_soil(sim, learning_delay=1, credit_horizon=3)
    cid, cell = 0, sim._cell(0)
    give_from_stock(sim, 0, cid, 2)
    knowledge.mem_write(sim.a, 0, K_CLASS, -1-cid, (A_STORE, 8, 0), 1, 0)
    prior = soil._benefit(0, cid)
    soil.apply(0, cid, 1)
    sim.tick = 4
    soil.after_step()
    assert soil._benefit(0, cid) < prior
    assert soil.expired == 1
    soil.apply(0, cid, 1)
    sim.a['id'][0] = 9000
    sim.tick = 8
    soil.after_step()
    assert not soil.pending
    assert soil.learning_updates == 1


def test_harvest_observer_and_full_run_mass_closure():
    sim = small(n_agents=12, max_agents=24)
    soil = enable_soil(sim, exploration=.3)
    for _ in range(80):
        sim.step()
    assert len(soil.harvest_log) > 0
    assert abs(sim.ledger()['mass_drift']) < 1e-5
    assert sim.eco.influx_total >= 0


def test_checkpoint_roundtrip_continues_exactly(tmp_path):
    sim = small()
    soil = enable_soil(sim, exploration=.2)
    for _ in range(8):
        sim.step()
    path = tmp_path / 'soil.npz'
    sim.save(path)
    loaded = Sim.load(path)
    restored = next(l for l in loaded.layers if isinstance(l, SoilLayer))
    assert restored.metrics() == soil.metrics()
    for _ in range(12):
        sim.step()
        loaded.step()
    for key in sim.a:
        np.testing.assert_array_equal(sim.a[key], loaded.a[key])
    assert sim.ledger() == loaded.ledger()


def test_invalid_parameters_and_no_energy_no_application():
    sim = small()
    with pytest.raises(ValueError):
        SoilLayer(sim, exploration=2)
    soil = enable_soil(sim)
    give_from_stock(sim, 0, 0, 1)
    sim.a['energy'][0] = 0
    assert soil.apply(0, 0, 1) == 0
    with pytest.raises(ValueError):
        soil.apply(0, 0, np.nan)
