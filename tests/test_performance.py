"""Behavioral regressions for the accelerated integration paths."""
import copy

import numpy as np
import pytest

from thermobox.contracts import WorldConfig, K_EPISODE, K_CLASS, G_SOCIAL
from thermobox.sim import Sim
from thermobox import violence, knowledge


def small(**kwargs):
    values = dict(n_agents=32, max_agents=64, width=6, height=6)
    values.update(kwargs)
    return Sim(WorldConfig(**values))


def test_batched_perception_retains_scalar_observations_and_rng():
    scalar = small()
    batched = copy.deepcopy(scalar, {id(scalar.market.know): scalar.market.know})
    indices = np.arange(31, -1, -1, dtype=np.int64)
    for tick in (1, 7, 42):
        scalar.tick = batched.tick = tick
        for i in indices:
            scalar._observe(int(i))
        batched._observe_batch(indices)
        for key in scalar.a:
            np.testing.assert_array_equal(scalar.a[key], batched.a[key])
        assert scalar.rng.bit_generator.state == batched.rng.bit_generator.state


def test_spoilage_and_death_drop_interleaving_matches_scalar_reference():
    scalar = small()
    rng = np.random.default_rng(27)
    scalar.a['inv_cid'][:32] = rng.integers(-1, scalar.chem.n_compounds, (32, 8))
    scalar.a['inv_qty'][:32] = rng.uniform(0, 4, (32, 8))
    scalar.a['inv_age'][:32] = rng.uniform(0, 10, (32, 8))
    scalar.a['energy'][[2, 16]] = 0
    scalar.a['health'][7] = 0
    old = np.zeros(32, dtype=bool)
    old[18] = True
    batched = copy.deepcopy(scalar, {id(scalar.market.know): scalar.market.know})
    alive = np.arange(32, dtype=np.int64)
    for pos, i in enumerate(alive):
        for cid, qty in violence.spoil(scalar.a, int(i), 1, scalar._properties).items():
            scalar._emit(scalar._cell(i), cid, qty)
        if scalar.a['energy'][i] <= 0:
            scalar._die(i, 'starve')
        elif scalar.a['health'][i] <= 0:
            scalar._die(i, 'toxin')
        elif old[pos]:
            scalar._die(i, 'age')
    batched._spoil_and_deaths(alive, old)
    for key in scalar.a:
        np.testing.assert_array_equal(scalar.a[key], batched.a[key])
    for key in ('stock', 'waste_cid', 'waste_qty'):
        np.testing.assert_array_equal(getattr(scalar.eco, key), getattr(batched.eco, key))
    assert scalar.events == batched.events
    assert scalar.energy_heat == pytest.approx(batched.energy_heat, abs=1e-10)


def test_diffusion_matches_ordered_dictionary_reference_with_evictions():
    sim = small(n_agents=0)
    reference = copy.deepcopy(sim.eco)
    rng = np.random.default_rng(83)
    reference.waste_cid[:] = rng.integers(0, sim.chem.n_compounds, reference.waste_cid.shape)
    reference.waste_qty[:] = rng.uniform(0, 10, reference.waste_qty.shape)
    sim.eco.waste_cid[:] = reference.waste_cid
    sim.eco.waste_qty[:] = reference.waste_qty
    incoming = [{} for _ in range(reference.n_cells)]
    for cell, neighbors in enumerate(reference.neighbors):
        for cid, qty in zip(reference.waste_cid[cell], reference.waste_qty[cell]):
            cid, qty = int(cid), float(qty)
            # Independent scalar mobility law; exact-array assertion unchanged.
            rate = reference.diffusion_rate / np.sqrt(len(reference.chem.graph(cid)[0])) if neighbors else 0.0
            incoming[cell][cid] = incoming[cell].get(cid, 0.0) + qty * (1 - rate)
            for other in neighbors:
                incoming[other][cid] = incoming[other].get(cid, 0.0) + qty * rate / len(neighbors)
    reference.waste_cid.fill(-1)
    reference.waste_qty.fill(0)
    for cell, contents in enumerate(incoming):
        for cid, qty in sorted(contents.items()):
            reference._store(cell, cid, qty)
    sim.eco._diffuse()
    for key in ('stock', 'waste_cid', 'waste_qty'):
        np.testing.assert_array_equal(getattr(reference, key), getattr(sim.eco, key))


def test_budget_can_recover_from_one_and_ignores_small_timing_noise():
    sim = small()
    sim.active_limit = 1
    sim.last_tps = 10
    assert sim.regulate(5) == 2
    assert sim.regulate(5) == 3
    sim.last_tps = 5.01
    assert sim.regulate(5) == 3
    assert sim.a['alive'].sum() == 32


def test_throttled_decision_cohorts_eventually_service_every_agent(monkeypatch):
    sim = small(max_agents=32)
    sim.active_limit = 1
    sim.a['energy'][:] = 1000
    seen = set()
    monkeypatch.setattr(sim, '_observe_batch', lambda indices: seen.update(indices.tolist()))
    monkeypatch.setattr(sim, '_choose', lambda indices: {})
    for _ in range(40):
        sim.step()
    assert seen == set(range(32))
    assert sim.a['alive'].sum() == 32


def test_auto_budget_uses_measured_fifty_tick_window_without_deleting_lives(monkeypatch):
    sim = small()
    sim.active_limit = 12
    sim.cfg.auto_budget = True
    sim.cfg.target_tps = 1e12
    sim.a['energy'][:32] = 1000
    monkeypatch.setattr(sim, '_choose', lambda indices: {})
    for _ in range(50):
        sim.step()
    assert sim.last_tps > 0
    assert sim.active_limit == 10
    assert sim.a['alive'].sum() == 32


def test_exact_input_chemistry_cache_still_validates_types_and_valence():
    sim = small()
    chem = sim.chem
    e = int(np.flatnonzero(chem.elem_valence >= 2)[0])
    cid = chem.intern((e, e), ((0, 1, 2),))
    assert chem.intern((e, e), ((0, 1, 2),)) == cid
    with pytest.raises(ValueError):
        chem.intern((float(e), e), ((0, 1, 2),))
    chem.elem_valence[e] = 1
    with pytest.raises(ValueError):
        chem.intern((e, e), ((0, 1, 2),))


def test_repository_episode_can_trigger_compression_on_the_same_turn():
    sim = small(n_agents=1, max_agents=1, width=1, height=1)
    sim.tick = 1  # agent id 1 is scheduled to compress
    sim.rng = np.random.default_rng(3)  # first draw < .15
    sim.a['genome'][0, G_SOCIAL] = 255
    for _ in range(3):
        knowledge.mem_write(sim.a, 0, K_EPISODE, 7, (1, 2, 3), 1, 0)
    sim.repos[0].publish(K_EPISODE, 7, (1, 2, 3), 1, 0, 1)
    sim._knowledge(np.array([0], dtype=np.int64), {0: [0]})
    assert np.any(sim.a['m_kind'][0] == K_CLASS)
