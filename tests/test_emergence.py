"""Independent evidence for honest beliefs, physical flows and passive audits."""
import copy
import numpy as np
import pytest

from thermobox.contracts import *
from thermobox.sim import Sim
from thermobox.chem import Chem
from thermobox import inventory, knowledge, genetics
from thermobox.metrics import property_belief_metrics, ExchangeAudit


def small(**kwargs):
    cfg = dict(n_agents=2, max_agents=4, width=2, height=2)
    cfg.update(kwargs)
    return Sim(WorldConfig(**cfg))


def test_audit_scores_held_and_remembered_l2_even_when_kprop_is_perfect():
    sim = small()
    inventory.add(sim.a, 0, sim.food_cid, 1)
    truth = sim.chem.properties(sim.food_cid)
    knowledge.mem_write(sim.a, 0, K_PROP, sim.food_cid, (0, truth[0], 0), 1, 0)
    sim.a['l2_w'].fill(0)
    sim.a['l2_b'].fill(0)
    before = copy.deepcopy(sim.a)
    rng = copy.deepcopy(sim.rng.bit_generator.state)
    row = property_belief_metrics(sim.a, [0], sim.chem, 0)
    assert row['belief_samples'] == PROP_DIM  # Not just the perfect one.
    assert row['belief_kprop_accuracy'] == 1
    assert row['belief_accuracy'] < .8
    assert row['belief_random_error'] > .2
    assert row['belief_accuracy_confidence'] > row['belief_accuracy']
    # No unheld global compound catalogue expansion changes the corpus.
    sim.chem.intern((1, 2), ((0, 1, 1),))
    assert property_belief_metrics(sim.a, [0], sim.chem, 0) == row
    assert sim.rng.bit_generator.state == rng
    for key in sim.a:
        np.testing.assert_array_equal(before[key], sim.a[key])


def test_confidence_decays_to_the_imperfect_l2_prediction():
    sim = small()
    inventory.add(sim.a, 0, sim.food_cid, 1)
    knowledge.mem_write(sim.a, 0, K_PROP, sim.food_cid,
                        (0, sim.chem.exergy_value(sim.food_cid), 0), 1, 0)
    fresh = property_belief_metrics(sim.a, [0], sim.chem, 0)
    old = property_belief_metrics(sim.a, [0], sim.chem, 10000)
    assert fresh['belief_accuracy'] > old['belief_accuracy']
    assert property_belief_metrics(sim.a, [], sim.chem, 0)['belief_samples'] == 0


def test_observation_is_noisy_and_updates_only_two_heads():
    sim = small()
    before = sim.a['l2_b'][0].copy()
    sim._learn_prop(0, sim.food_cid)
    changed = sim.a['l2_b'][0] != before
    assert changed.sum() == 2
    slots = np.flatnonzero(sim.a['m_kind'][0] == K_PROP)
    assert len(slots) == 2
    for slot in slots:
        prop = int(sim.a['m_val'][0, slot, 0])
        assert sim.a['m_val'][0, slot, 1] != sim.chem.properties(sim.food_cid)[prop]
        assert 0 < sim.a['m_conf'][0, slot] < 1


def test_false_hearsay_and_future_or_invalid_property_records():
    sim = small()
    knowledge.mem_write(sim.a, 0, K_PROP, sim.food_cid,
                        (0, sim.chem.exergy_value(sim.food_cid), 0), 1, 0)
    knowledge.exchange(sim.a, 0, 1, 1, sim.rng, trust_ij=1, lie_prob_i=1)
    row = property_belief_metrics(sim.a, [1], sim.chem, 1)
    assert row['belief_kprop_samples'] > 0
    assert row['belief_kprop_accuracy'] < 1
    knowledge.mem_write(sim.a, 1, K_PROP, 999999, (0, 1, 0), 1, 1)
    knowledge.mem_write(sim.a, 1, K_PROP, 0, (0, 1, 0), 1, 999)
    assert property_belief_metrics(sim.a, [1], sim.chem, 1)['belief_samples'] == row['belief_samples']


def test_traded_receipts_used_before_resale_do_not_count_as_money():
    audit = ExchangeAudit()
    audit.trade((1, 0, 10, 20, 0, 4, 1, 2))  # 20 receives four units of 0.
    audit.discard(20, 0, 3)  # Consumed or reacted, so only one remains eligible.
    audit.trade((2, 0, 20, 30, 0, 4, 2, 1))
    row = audit.snapshot(2)
    assert row['marketable_good_cid'] == 0
    assert row['retraded_volume'] == 1
    assert row['marketable_good_retrade_rate'] == .125  # 8 received, 1 retraded.
    audit.discard(30, 0, 4)
    audit.trade((3, 0, 30, 40, 0, 4, 3, 1))
    assert audit.snapshot(3)['retraded_volume'] == 1
    assert audit.snapshot(258)['retraded_volume'] == 0


def test_same_tick_churn_and_post_seizure_pair_proxy_are_explicit():
    audit = ExchangeAudit()
    audit.seize(1, 10, 20, {})
    audit.seize(2, 10, 20, {})
    audit.trade((3, 0, 20, 10, 0, 2, 1, 2))
    audit.trade((3, 0, 10, 20, 0, 2, 1, 2))
    row = audit.snapshot(3)
    assert row['retraded_volume'] == 0
    assert row['repeat_seize_pairs'] == 1
    assert row['transfer_without_force'] == 2  # two barter legs in victim->attacker direction
    assert row['repeat_transfer_pairs'] == 1
    assert audit.snapshot(300)['transfer_without_force'] == 2  # cumulative


def test_sim_class_window_is_material_first_discovery_in_256_ticks():
    sim = small(n_agents=0)
    cid = sim.chem.intern((1, 2), ((0, 1, 1),))
    assert cid not in sim._noted
    sim.tick = 10
    sim._note(cid)
    sim.tick = 260
    row = sim._snapshot()
    assert row['n_compounds'] == len(sim._noted)
    assert row['interned_compounds'] >= row['n_compounds']
    assert row['new_classes_window'] == 1
    sim.tick = 266
    sim._note(cid)  # re-observation is not novelty
    assert sim._snapshot()['new_classes_window'] == 0


def test_larger_chemistry_joins_real_material_beyond_old_limit():
    chem = Chem(2, 10, max_atoms=None)
    elem = int(np.flatnonzero(chem.elem_valence >= 2)[0])
    cid = chem.intern((elem,) * 12, tuple((i, i + 1, 1) for i in range(11)))
    candidates = chem.candidate_reactions([cid], np.random.default_rng(2))
    joins = [r for r in candidates if any(len(chem.graph(c)[0]) > 12 for c in r.produces)]
    assert joins
    r = joins[0]
    result = chem.react({cid: 2}, r, max(r.barrier, r.dG, 0) + 100)
    assert result.ok
    assert sum(chem.mass(c) * q for c, q in result.consumed.items()) == pytest.approx(
        sum(chem.mass(c) * q for c, q in result.produced.items()))
    assert max(len(chem.graph(c)[0]) for c in r.produces) == 24
    larger = chem.intern((elem,) * 65, tuple((i, i + 1, 1) for i in range(64)))
    assert len(chem.graph(larger)[0]) == 65


def test_hydrolysis_recycles_elements_and_dissipates_exergy():
    sim = small(n_agents=0)
    sim.eco.regrowth_rate = sim.eco.seed_rate = 0
    # Move actual atoms into a food compound, then anchor this physical state.
    cid = sim.food_cid
    elem = sim.chem.graph(cid)[0][0]
    sim.eco.stock[0, elem] -= 4
    sim._emit(0, cid, 2)
    sim.eco.bio.fill(0)
    sim.eco._biology = lambda: None
    sim.eco._react_waste = lambda cells: None
    before_mass = sim.eco.total_mass()
    before_energy = sim._chemical_energy_local_ecology()
    before_atoms = float(sim.eco.stock[:, elem].sum())
    sim.eco.step(1)
    assert sim.eco.total_mass() == pytest.approx(before_mass, rel=2e-7)
    assert sim._chemical_energy_local_ecology() < before_energy
    assert sim.eco.stock[:, elem].sum() > before_atoms


def test_population_cap_is_not_used_by_food_flux_or_fertility_preferences():
    low, high = small(max_agents=10), small(max_agents=100)
    for sim in (low, high):
        for _ in range(140):
            sim.step()
    for key in ('alive', 'energy', 'age_ticks', 'genome'):
        np.testing.assert_array_equal(low.a[key][:2], high.a[key][:2])
    assert low.births == high.births
    np.testing.assert_array_equal(low.eco.bio, high.eco.bio)


def test_batch_senescence_formula_matches_genetics_reference():
    sim = small()
    for age in (100, 800, 1200, 2000):
        genome = sim.a['genome'][0]
        lifespan = sim.cfg.ticks_per_day * 50 * (.6 + genome[G_LONGEV] / 255)
        hazard = -np.expm1(-(((age + 1) / lifespan)**6 - (age / lifespan)**6))
        assert hazard == pytest.approx(genetics.age_hazard(genome, age, sim.cfg), abs=1e-12)


def test_decision_has_no_property_oracle_and_low_aggression_can_consider_force():
    rich, empty = small(n_agents=100, max_agents=100), small(n_agents=100, max_agents=100)
    for sim in (rich, empty):
        sim.a['x'].fill(0)
        sim.a['y'].fill(0)
        sim.a['energy'].fill(60)
        sim.a['genome'][:, G_AGGR] = 0
        sim.a['l2_b'][:, P_ENERGY_YIELD] = 8
        sim.chem.properties = lambda cid: (_ for _ in ()).throw(AssertionError('truth read in decider'))
    for i in range(1, 100, 2):
        inventory.add(rich.a, i, rich.food_cid, 8)
    ids = np.arange(0, 100, 2)
    count = lambda actions: sum(d['act'] == A_SEIZE for d in actions.values())
    assert count(rich._choose(ids)) > count(empty._choose(ids)) + 5


def test_exchange_audit_survives_save_and_old_checkpoint_migration(tmp_path):
    sim = small()
    sim.exchange_audit.trade((1, 0, 1, 2, 0, 4, 1, 2))
    sim.save(tmp_path / 'current.npz')
    assert Sim.load(tmp_path / 'current.npz').exchange_audit.receipts == sim.exchange_audit.receipts
    del sim.exchange_audit
    sim.save(tmp_path / 'old.npz')
    old = Sim.load(tmp_path / 'old.npz')
    assert old.exchange_audit.receipts == {}
    old.step()
