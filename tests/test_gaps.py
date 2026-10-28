"""Spec-gap acceptance: behavior, privacy, physical ledgers and search scale."""
import copy

import numpy as np
import pytest

from thermobox.contracts import *
from thermobox.chem import Chem
from thermobox.objects import Obj
from thermobox.sim import Sim
from thermobox import genetics, inventory, knowledge, violence


class Quiet:
    """Keep sampling local cues, but remove utility tie-breaking noise."""
    def __init__(self, seed=1):
        self.rng = np.random.default_rng(seed)

    def __getattr__(self, name):
        return getattr(self.rng, name)

    def gumbel(self, size=None):
        return np.zeros(size) if size is not None else 0.0


def small(n=1):
    return Sim(WorldConfig(n_agents=n, max_agents=max(2, n), width=2, height=2))


def stable_chem():
    chem = Chem(1, 8)
    e = int(np.flatnonzero(chem.elem_valence >= 2)[0])
    dimer = chem.intern((e, e), ((0, 1, 1),))
    # A high stability setting tests promotion independently of random truth.
    chem.prop_params['b2'][P_STABILITY] = 10
    return chem, e, dimer


def use(chem, cid, n):
    # An existing object can be used as a reusable input without creating mass.
    reaction = Reaction({cid: 1}, {cid: 1}, 0, 0)
    for _ in range(n):
        assert chem.react({cid: 1}, reaction, 0).ok


def test_vigilance_is_derived_bounded_and_responds_to_perception_and_risk():
    rows = np.full((3, N_GENES), 128, dtype=np.uint8)
    rows[0, [G_PERCEPT, G_RISK]] = [0, 255]
    rows[2, [G_PERCEPT, G_RISK]] = [255, 0]
    np.testing.assert_allclose(genetics.vigilance(rows), [0, .5, 1])
    assert genetics.vigilance(rows[2]) == 1


def test_vigilance_changes_decisions_from_a_local_attack_cue():
    actions = []
    for percept in (0, 255):
        sim = small(2)
        sim.a['x'][:] = sim.a['y'][:] = 0
        sim.a['energy'][:] = 100
        sim.a['genome'][:] = 0
        sim.a['genome'][:, G_TIMEPREF] = 255
        sim.a['genome'][:, G_RISK] = 128
        sim.a['genome'][0, G_PERCEPT] = percept
        sim.a['last_action'][1] = A_SEIZE
        sim.rng = Quiet()
        actions.append(sim._choose(np.array([0]))[0]['act'])
    assert actions[0] != A_STORE
    assert actions[1] == A_STORE


def test_watchful_victims_detect_more_attacks_and_win_more_contests():
    chem = Chem(2, 8)
    detected, won = [], []
    for percept in (0, 255):
        a = alloc_agents(2)
        a['genome'][:] = 128
        a['genome'][1, G_RISK] = 128
        a['genome'][1, G_PERCEPT] = percept
        a['id'][:] = [1, 2]
        rng = np.random.default_rng(81)
        detections = wins = 0
        for tick in range(500):
            a['alive'][:] = True
            a['health'][:] = 1
            a['energy'][:] = 100
            result = violence.seize(a, 0, 1, tick, rng, chem, knowledge, WorldConfig())
            detections += result['detected']
            wins += result['outcome'] == 'success'
        detected.append(detections)
        won.append(wins)
    assert detected[1] > detected[0] + 100
    assert won[1] < won[0]


def test_investment_is_belief_valued_and_sensitive_to_uncertainty(monkeypatch):
    sim = small()
    sim.a['energy'][0] = 100
    sim.a['genome'][0] = 0
    sim.a['genome'][0, G_LEARN] = 255
    sim.a['genome'][0, G_TIMEPREF] = 255
    sim.a['l2_b'][0, P_ENERGY_YIELD] = 4
    inventory.add(sim.a, 0, sim.food_cid, 3)
    sim.rng = Quiet()
    monkeypatch.setattr(sim.chem, 'properties', lambda *a: pytest.fail('planner read truth'))
    assert sim._choose(np.array([0]))[0]['act'] == A_INVEST
    knowledge.mem_write(sim.a, 0, K_PROP, sim.food_cid, (P_ENERGY_YIELD, 4, 0), 1, 0)
    assert sim._choose(np.array([0]))[0]['act'] != A_INVEST
    sim.a['energy'][0] = 20
    assert sim._choose(np.array([0]))[0]['act'] != A_INVEST


def test_paid_investment_preserves_matter_and_energy_and_persists(tmp_path):
    sim = small()
    q = sim.eco.harvest_bio(sim._cell(0), 0, 1)
    sim._put(0, sim.food_cid, q)
    before = sim.ledger()
    energy = float(sim.a['energy'][0])
    heat = sim.energy_heat
    quantities = sim.a['inv_qty'].copy()
    weights = sim.a['l2_w'].copy()
    sim._invest(0, dict(cid=sim.food_cid))
    assert sim.a['energy'][0] == pytest.approx(energy - 2)
    assert sim.energy_heat - heat == pytest.approx(2)
    np.testing.assert_array_equal(quantities, sim.a['inv_qty'])
    assert not np.array_equal(weights, sim.a['l2_w'])
    assert sim.ledger()['energy_balance_err'] == pytest.approx(before['energy_balance_err'], abs=1e-5)
    assert sim.ledger()['mass_drift'] == before['mass_drift']
    path = tmp_path / 'study.npz'
    sim.save(path)
    restored = Sim.load(path)
    np.testing.assert_array_equal(sim.a['l2_w'], restored.a['l2_w'])
    assert restored.events[-1]['type'] == 'invest'


@pytest.mark.parametrize('cid,energy', [(-1, 100), (999999, 100), (0, 100), (None, 100)])
def test_investment_invalid_or_unheld_goods_do_not_charge(cid, energy):
    sim = small()
    sim.a['energy'][0] = energy
    before = copy.deepcopy(sim.a)
    heat = sim.energy_heat
    sim._invest(0, dict(cid=cid))
    assert sim.energy_heat == heat
    for k in sim.a:
        np.testing.assert_array_equal(sim.a[k], before[k])


def test_invest_action_dispatches_through_normal_step(monkeypatch):
    sim = small()
    sim._put(0, sim.food_cid, sim.eco.harvest_bio(sim._cell(0), 0, 1))
    monkeypatch.setattr(sim, '_choose', lambda idx: {
        int(i): dict(act=A_INVEST, cid=sim.food_cid) for i in idx})
    for _ in range(sim.decide_period):
        sim.step()
    assert any(e['type'] == 'invest' for e in sim.events)


def test_hunger_sharpens_food_precision_and_coarsens_unrelated_facts():
    def att(energy, prop, health=1):
        return knowledge.need_attention(.5, energy, health, K_PROP, prop, 1)
    assert att(10, P_ENERGY_YIELD) > att(100, P_ENERGY_YIELD)
    assert att(10, P_NUTRITION) > att(100, P_NUTRITION)
    assert att(10, P_HARDNESS) < att(100, P_HARDNESS)
    assert att(100, P_TOXICITY, .2) > att(100, P_TOXICITY, 1)
    # Needs are relative to metabolic scale.
    assert knowledge.need_attention(.5, 20, 1., K_PROP, P_ENERGY_YIELD, 2) == att(10, P_ENERGY_YIELD)


def test_current_need_changes_actual_property_memory_precision():
    hungry, fed = small(), small()
    for sim, energy in ((hungry, 10), (fed, 100)):
        sim.a['energy'][0] = energy
        sim.rng = np.random.default_rng(91)
        sim._learn_prop(0, sim.food_cid)
    def stored(sim):
        matches = ((sim.a['m_kind'][0] == K_PROP)
                   & (sim.a['m_val'][0, :, 0] == P_ENERGY_YIELD))
        slot = np.flatnonzero(matches)[0]
        return sim.a['m_val'][0, slot, 1], sim.a['m_conf'][0, slot]
    hv, hc = stored(hungry)
    fv, fc = stored(fed)
    truth = hungry.chem.exergy_value(hungry.food_cid)
    assert hc > fc
    assert abs(hv - truth) < abs(fv - truth)


def test_batched_study_matches_scalar_learning_and_rng_exactly():
    scalar = small(20)
    rng = np.random.default_rng(201)
    scalar.a['energy'][:20] = rng.uniform(5, 100, 20)
    scalar.a['health'][:20] = rng.uniform(.2, 1, 20)
    batched = copy.deepcopy(scalar, {id(scalar.market.know): scalar.market.know})
    pairs = [(int(i), scalar.food_cid if i % 2 else 0) for i in rng.permutation(20)]
    pairs += pairs[:5]  # repeated agents keep their ordered SGD updates
    for i, cid in pairs:
        scalar._learn_prop(i, cid)
    batched._learn_props(pairs)
    for key in scalar.a:
        np.testing.assert_array_equal(scalar.a[key], batched.a[key])
    assert scalar.rng.bit_generator.state == batched.rng.bit_generator.state


def test_batched_observations_match_scalar_dispatch_through_normal_steps(monkeypatch):
    import types
    scalar = small(30)
    batched = copy.deepcopy(scalar, {id(scalar.market.know): scalar.market.know})
    def scalar_batch(self, pairs):
        for i, cid in pairs:
            self._learn_prop(i, cid)
    # Exercise the normal simulation with the reference sensor dispatcher.
    monkeypatch.setattr(scalar, '_learn_props', types.MethodType(scalar_batch, scalar))
    for _ in range(64):
        scalar.step()
        batched.step()
        for key in scalar.a:
            np.testing.assert_array_equal(scalar.a[key], batched.a[key])
        for key in ('stock', 'bio', 'waste_cid', 'waste_qty'):
            np.testing.assert_array_equal(getattr(scalar.eco, key), getattr(batched.eco, key))
        assert scalar.events == batched.events
        assert scalar.rng.bit_generator.state == batched.rng.bit_generator.state


def test_social_group_offsets_preserve_caller_cell_order_and_filter_deaths(monkeypatch):
    sim = small(4)
    sim.a['alive'][1] = False
    def check(indices, start, offsets, members, *args):
        np.testing.assert_array_equal(members, [3, 0, 2])
        np.testing.assert_array_equal(offsets, [0, 1, 1, 3, 3])
        return len(indices), -1, False, False, -1, 0
    monkeypatch.setattr('thermobox.sim._knowledge_chunk', check)
    sim._knowledge(np.array([0, 2, 3]), {2: [0, 1, 2], 0: [3]})


def test_repository_expiry_reuse_keeps_boundary_and_horizon_changes():
    repo = knowledge.Repo(8, .1)
    repo.horizon = 10
    repo.publish(K_PLACE, 0, (-1, 2, 0), 1, 0, 1)
    assert repo.query(K_PLACE, 0, 10)[0]
    # Multiple publications at the same tick do not support the older entry.
    repo.publish(K_PLACE, 1, (-1, 3, 0), 1, 10, 1)
    repo.publish(K_PLACE, 2, (-1, 4, 0), 1, 10, 1)
    assert not repo.query(K_PLACE, 0, 11)[0]
    assert repo.query(K_PLACE, 1, 11)[0]
    repo.horizon = 0
    assert not repo.query(K_PLACE, 1, 11)[0]
    repo.publish(K_PLACE, 1, (-1, 5, 0), 1, 11, 1)
    assert repo.query(K_PLACE, 1, 11)[0]


def test_publication_selection_matches_reference_for_empty_tied_and_nan_slots():
    a = alloc_agents(1)
    assert knowledge.publication_slot(a['m_kind'], a['m_conf'], 0) == -1
    a['m_kind'][0, [2, 4, 8]] = K_PLACE
    for values in ([.2, .8, .3], [.8, .8, .3], [.8, np.nan, .9]):
        a['m_conf'][0, [2, 4, 8]] = values
        occupied = np.flatnonzero(a['m_kind'][0] != K_EMPTY)
        expected = occupied[np.argmax(a['m_conf'][0, occupied])]
        assert knowledge.publication_slot(a['m_kind'], a['m_conf'], 0) == expected


def test_cached_stoichiometry_remains_validated_and_cannot_be_mutated():
    chem, e, cid = stable_chem()
    original = chem._counts({cid: 2})
    original[:] = -99
    assert chem._counts({cid: 2})[e] == 4
    for side in ({cid: 2.0}, {float(cid): 2}, {cid: -2}, {999999: 2}):
        with pytest.raises(ValueError):
            chem._counts(side)


def test_scalar_thermodynamic_check_retains_original_numpy_tolerance():
    chem, e, cid = stable_chem()
    raw = chem._reaction({e: 2}, [cid], ())
    tolerance = 1e-12 + 1e-12 * abs(raw.dG)
    for multiplier in (-2, -1.001, -.999, 0, .999, 1.001, 2):
        claimed = raw.dG + multiplier * tolerance
        rxn = Reaction(raw.consumes, raw.produces, claimed, raw.barrier)
        expected = bool(np.isclose(raw.dG, claimed, rtol=1e-12, atol=1e-12))
        assert chem.react(raw.consumes, rxn, 100).ok == expected


@pytest.mark.parametrize('offerers,acceptors', [([], [0]), ([0], [0])])
def test_empty_market_fast_paths_leave_rng_and_inventory_unchanged(offerers, acceptors):
    sim = small()
    rng_state = copy.deepcopy(sim.rng.bit_generator.state)
    before = copy.deepcopy(sim.a)
    assert sim.market.clear_cell(sim.a, offerers, acceptors, 0, sim.rng, sim.chem, knowledge) == []
    assert sim.rng.bit_generator.state == rng_state
    for key in before:
        np.testing.assert_array_equal(sim.a[key], before[key])


@pytest.mark.parametrize('left,right', [({}, {}), ({0: 2}, {}), ({0: 2}, {0: 3})])
def test_impossible_barter_preserves_reference_quote_rng_draws(left, right):
    sim = small(2)
    for i, cargo in enumerate((left, right)):
        for c, q in cargo.items():
            inventory.add(sim.a, i, c, q)
    expected = np.random.default_rng(92)
    actual = np.random.default_rng(92)
    for _ in range(4 * len(set(left) | set(right))):
        expected.uniform(-.02, .02)
    expected.permutation(0)
    before = copy.deepcopy(sim.a)
    assert sim.market._pair(sim.a, 0, 1, 0, actual, sim.chem, knowledge) is None
    assert actual.bit_generator.state == expected.bit_generator.state
    for key in before:
        np.testing.assert_array_equal(sim.a[key], before[key])


def test_existing_toxicity_increases_agent_metabolism_and_harms_health(monkeypatch):
    clean, polluted = small(), small()
    for sim in (clean, polluted):
        sim.a['energy'][0] = 50
        sim.a['genome'][0, G_TOXRES] = 0
        monkeypatch.setattr(sim.eco, 'step', lambda tick: None)
        monkeypatch.setattr(sim, '_choose', lambda idx: {})
    cid = polluted.food_cid
    polluted._emit(polluted._cell(0), cid, polluted.eco.harvest_bio(polluted._cell(0), 0, 1))
    exposure = polluted.chem.properties(cid)[P_TOXICITY]
    clean.step()
    polluted.step()
    assert clean.a['energy'][0] - polluted.a['energy'][0] == pytest.approx(.1 * exposure, abs=5e-6)
    assert clean.a['health'][0] - polluted.a['health'][0] == pytest.approx(.0005 * exposure, abs=1e-7)


def test_existing_toxic_waste_lowers_plant_growth_without_losing_mass():
    clean, polluted = small(0), small(0)
    for sim in (clean, polluted):
        sim.eco.bio[:, 0] = 5
        sim.eco.bio[:, 1] = 0
        sim.eco.stock[:, sim.eco.food_element] = 10000
    # Isolate sunlight-limited growth from harvesting and waste reactions.
    polluted.eco._store(0, polluted.food_cid, 1000)
    before = [s.eco.total_mass() for s in (clean, polluted)]
    clean.eco._biology()
    polluted.eco._biology()
    assert polluted.eco.bio[0, 0] < clean.eco.bio[0, 0]
    for sim, mass in zip((clean, polluted), before):
        assert sim.eco.total_mass() == pytest.approx(mass, rel=2e-7)


def test_folding_requires_successful_repeated_use_and_stability():
    chem, e, cid = stable_chem()
    for _ in range(10):
        chem.candidate_reactions([cid], np.random.default_rng(8))
    assert cid not in chem._folded
    bad = Reaction({cid: 1}, {e: 1}, 0, 0)
    for _ in range(chem.FOLD_USES):
        assert not chem.react({cid: 1}, bad, 100).ok
    assert cid not in chem._folded
    use(chem, cid, chem.FOLD_USES - 1)
    assert cid not in chem._folded
    use(chem, cid, 1)
    assert chem.object(cid).token == 'primitive:%d' % cid
    chem2, _, cid2 = stable_chem()
    chem2.prop_params['b2'][P_STABILITY] = -10
    use(chem2, cid2, chem2.FOLD_USES + 1)
    assert cid2 not in chem2._folded


def test_compounds_reactions_and_folded_units_share_obj_interface():
    chem, e, cid = stable_chem()
    reaction = chem._reaction({e: 2}, [cid], ())
    compound, rewrite = chem.object(cid), chem.object(reaction)
    use(chem, cid, chem.FOLD_USES)
    primitive = chem.object(cid)
    for obj in (compound, rewrite, primitive):
        assert isinstance(obj, Obj)
        assert len(obj.properties) == PROP_DIM
        assert 0 <= obj.reliability <= 1
        assert obj.energy_cost >= 0
    assert compound.inputs == ((e, 2),) and compound.outputs == ((cid, 1),)
    assert rewrite.inputs == ((e, 2),) and rewrite.outputs == ((cid, 1),)
    assert primitive.inputs == primitive.outputs == ((cid, 1),)


def test_folded_search_reuses_blocks_and_preserves_physical_constraints():
    chem, e, cid = stable_chem()
    graph, mass, energy = chem.graph(cid), chem.mass(cid), chem.formation_energy(cid)
    use(chem, cid, chem.FOLD_USES)
    compact = chem.candidate_reactions([chem.object(cid)], np.random.default_rng(3))
    work = chem.last_search.copy()
    chem.candidate_reactions([cid], np.random.default_rng(3), expand_folded=True)
    assert work['primitive_blocks'] == 1
    assert work['pool_size'] < chem.last_search['pool_size']
    assert work['internal_bonds'] == 0 < chem.last_search['internal_bonds']
    assert compact  # whole-block joining remains possible
    for reaction in compact:
        required = max(reaction.barrier, reaction.dG, 0) + 1
        result = chem.react(reaction.consumes, reaction, required)
        assert result.ok
        assert chem._counts(result.consumed).tolist() == chem._counts(result.produced).tolist()
        assert result.released + result.heat == pytest.approx(required - reaction.dG)
        assert all(len(chem.graph(c)[0]) <= MAX_ATOMS for c in result.produced)
    assert (chem.graph(cid), chem.mass(cid), chem.formation_energy(cid)) == (graph, mass, energy)


def test_folded_assembly_is_separate_from_reported_atom_scale_and_survives_pickle(tmp_path):
    sim = small()
    chem, e, cid = stable_chem()
    tetramer = chem.intern((e,) * 4, ((0, 1, 1), (1, 2, 1), (2, 3, 1)))
    raw = chem.assembly_index(tetramer)
    use(chem, cid, chem.FOLD_USES)
    assert chem.assembly_index(cid, folded=True) == 0
    assert chem.assembly_index(tetramer, folded=True) == raw - 1
    assert chem.assembly_index(tetramer) == raw
    import pickle
    restored = pickle.loads(pickle.dumps(chem))
    assert restored.object(cid) == chem.object(cid)
    assert restored.assembly_index(tetramer, folded=True) == raw - 1


def test_regulator_changes_agent_budget_while_preserving_static_cells():
    sim = small(2)
    shapes = {k: getattr(sim.eco, k).shape for k in ('stock', 'cap', 'bio', 'waste_cid', 'waste_qty')}
    stock = sim.eco.stock.copy()
    sim.last_tps = .1
    assert sim.regulate(5) < sim.cfg.max_agents
    assert sim.eco.n_cells == sim.cfg.width * sim.cfg.height
    assert sim.a['alive'].sum() == 2
    for k, shape in shapes.items():
        assert getattr(sim.eco, k).shape == shape
    np.testing.assert_array_equal(stock, sim.eco.stock)
