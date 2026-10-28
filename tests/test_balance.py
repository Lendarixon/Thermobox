"""Regressions for productive ecology and the paid chemistry adapter."""
import numpy as np
import pytest

from thermobox.contracts import WorldConfig, A_CONSUME, K_PROP, P_ENERGY_YIELD, CELL_WASTE_SLOTS
from thermobox.sim import Sim
from thermobox import inventory, knowledge
from thermobox.metrics import Metrics
from thermobox.sim import _SimMetrics


def test_bare_patch_recolonizes_from_real_nutrients():
    sim = Sim(WorldConfig(n_agents=0, max_agents=1, width=1, height=1))
    sim.eco.bio.fill(0)
    before = sim.eco.total_mass()
    nutrient = float(sim.eco.stock[0, sim.eco.food_element])
    sim.eco._biology()
    assert sim.eco.bio[0, 0] > 0
    assert sim.eco.stock[0, sim.eco.food_element] < nutrient
    assert sim.eco.total_mass() == pytest.approx(before, rel=2e-7)


def test_photosynthesis_and_ambient_synthesis_share_exergy_budget():
    sim = Sim(WorldConfig(n_agents=0, max_agents=1, width=1, height=1))
    sim.eco.reaction_stride = 1
    # Real stock transfers fund a polluted, reactive cell; no synthetic mass.
    for elem in range(sim.cfg.n_elements):
        sim._emit(0, elem, sim.eco.harvest(0, elem, 4))
    for tick in range(80):
        before = sim._chemical_energy_local_ecology()
        sim.eco.step(tick)
        captured = sim._chemical_energy_local_ecology() - before
        assert captured <= sim.eco.sunlight + 1e-4
        assert np.all(sim.eco.stock >= 0)
    assert abs(sim.ledger()['mass_drift']) < 1e-3


def test_well_fed_agents_can_stop_eating_and_do_other_work():
    cfg = WorldConfig(n_agents=200, max_agents=200, width=4, height=4)
    hungry, fed = Sim(cfg), Sim(cfg)
    for sim, energy in ((hungry, 20), (fed, 110)):
        sim.a['energy'][:] = energy
        for i in range(cfg.n_agents):
            inventory.add(sim.a, i, sim.food_cid, 5)
            knowledge.mem_write(sim.a, i, K_PROP, sim.food_cid,
                (P_ENERGY_YIELD, sim.chem.exergy_value(sim.food_cid), 0), 1, 0)
    hungry_actions = hungry._choose(np.arange(cfg.n_agents))
    fed_actions = fed._choose(np.arange(cfg.n_agents))
    count = lambda actions: sum(d['act'] == A_CONSUME for d in actions.values())
    assert count(hungry_actions) > 180
    assert count(fed_actions) < 20


def test_batched_novelty_matches_reference_including_stale_and_dead_agents():
    cfg = WorldConfig(n_agents=80, max_agents=100, width=4, height=4)
    sim = Sim(cfg)
    reference, batched = Metrics(cfg), _SimMetrics(cfg)
    for cid in range(12):
        reference.note_new_class(cid, cid * 2)
        batched.note_new_class(cid, cid * 2)
    rng = np.random.default_rng(93)
    for tick in (0, 10, 30, 50):
        sim.a['alive'][:] = rng.random(100) > .25
        sim.a['inv_cid'][:] = rng.integers(-1, 14, (100, 8))
        sim.a['inv_qty'][:] = rng.integers(0, 3, (100, 8))
        sim.a['m_kind'][:] = rng.integers(0, 9, (100, 32))
        sim.a['m_subj'][:] = rng.integers(0, 14, (100, 32))
        sim.a['m_conf'][:] = rng.integers(0, 2, (100, 32))
        sim.a['m_stamp'][:] = rng.integers(0, 60, (100, 32))
        alive = np.flatnonzero(sim.a['alive'])
        assert reference._novelty(tick, sim.a, alive) == batched._novelty(tick, sim.a, alive)
        assert reference._adoptions == batched._adoptions
        assert reference._spread == batched._spread


def test_scalar_waste_storage_matches_reference_slot_evictions():
    import copy
    sim = Sim(WorldConfig(n_agents=0, max_agents=1, width=2, height=2))
    reference = copy.deepcopy(sim.eco)

    def original_store(cell, cid, qty):
        row = reference.waste_cid[cell]
        hit = np.flatnonzero(row == cid)
        if hit.size:
            slot = int(hit[0])
        else:
            free = np.flatnonzero((row < 0) | (reference.waste_qty[cell] == 0))
            if free.size:
                slot = int(free[0])
            else:
                slot = min(range(CELL_WASTE_SLOTS), key=lambda s: (
                    int(row[s] >= sim.cfg.n_elements), float(reference.waste_qty[cell, s]), s))
                reference._mineralize(cell, int(row[slot]), float(reference.waste_qty[cell, slot]))
            reference.waste_qty[cell, slot] = 0
            row[slot] = cid
        reference.waste_qty[cell, slot] += qty

    rng = np.random.default_rng(17)
    for _ in range(500):
        cell = int(rng.integers(4))
        cid = int(rng.integers(sim.chem.n_compounds))
        qty = float(rng.random() * 5)
        original_store(cell, cid, qty)
        sim.eco._store(cell, cid, qty)
    np.testing.assert_array_equal(sim.eco.waste_cid, reference.waste_cid)
    np.testing.assert_array_equal(sim.eco.waste_qty, reference.waste_qty)
    np.testing.assert_array_equal(sim.eco.stock, reference.stock)
