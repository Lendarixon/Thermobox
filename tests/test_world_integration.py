"""Established-cohort history is evidence; it cannot grant matter or energy."""
import copy

import numpy as np

from thermobox.contracts import K_RECIPE, WorldConfig
from thermobox.sim import Sim


def config(**overrides):
    args = dict(seed=1, width=12, height=12, n_agents=8, max_agents=100,
                n_elements=9, geography=True, body_model='chnops_v1',
                thermodynamics='formation', chem_elements='real',
                chem_canonical='fast', decider='energy', established_population=True)
    return WorldConfig(**(args | overrides))


def test_genesis_history_changes_only_observations():
    s, blank = Sim(config()), Sim(config(established_population=False))
    for name in ('body', 'body_birth', 'energy', 'inv_cid', 'inv_qty', 'genome', 'x', 'y'):
        np.testing.assert_array_equal(s.a[name], blank.a[name])
    np.testing.assert_array_equal(s._element_total(), blank._element_total())
    np.testing.assert_array_equal(s.eco.stock, blank.eco.stock)
    assert s.rng.bit_generator.state == blank.rng.bit_generator.state
    assert not s.events and not getattr(s, '_consumed_by_good', {})
    for i in range(s.cfg.n_agents):
        slot = np.flatnonzero(s.a['body_m_cid'][i] == s.food_cid)[0]
        np.testing.assert_array_equal(s.a['body_m_atoms'][i, slot], s._body_atoms(s.food_cid))
        observed = np.flatnonzero(s.a['m_kind'][i] == K_RECIPE)
        assert len(observed) == 1
        memory = int(observed[0])
        rid = int(s.a['m_val'][i, memory, 0])
        route = next(r for r in s._body_routes(s.food_cid) if r['key'] == s.body_recipes[rid]['key'])
        inherited = s.a['m_val'][i, memory].copy()
        confidence = s.a['m_conf'][i, memory]
        # Same sensor, attention, signed net/work and deterministic observation
        # noise as real resolution, only inheritance attenuates confidence.
        s._record_body_intake(i, s.food_cid, route, float(s.a['energy'][i]))
        np.testing.assert_array_equal(inherited, s.a['m_val'][i, memory])
        assert np.isclose(confidence, .6*s.a['m_conf'][i, memory])


def test_history_survives_f5_f9_and_no_truth_valuation(tmp_path, monkeypatch):
    from ui.game import Game
    from thermobox.decide_energy import body_snapshot, choose_body
    game = Game(Sim(config()), save_dir=tmp_path)
    for _ in range(8):
        game.sim.step()
    before = copy.deepcopy(game.sim.a)
    recipes = copy.deepcopy(game.sim.body_recipes)
    game.save()
    game.load()
    for key, values in before.items():
        np.testing.assert_array_equal(game.sim.a[key], values)
    assert game.sim.cfg.thermodynamics == game.sim.thermodynamics == 'formation'
    for actual, saved in zip(game.sim.body_recipes, recipes):
        assert actual['key'] == saved['key']
        for key in ('atoms', 'co'):
            np.testing.assert_array_equal(actual[key], saved[key])
    s = game.sim
    i = int(np.flatnonzero(s.a['alive'])[0])
    s._observe_body(i)
    clone = copy.copy(s)
    clone.a, clone.chem, clone.eco = copy.deepcopy(s.a), copy.copy(s.chem), copy.copy(s.eco)
    clone.rng = copy.deepcopy(s.rng)
    clone.body_rejections, clone.body_decision_times = {}, []
    def poison(*args, **kwargs):
        raise AssertionError('truth leaked into private valuation')
    for name in ('properties', 'formation_energy', 'contact_routes', 'graph', 'mass'):
        monkeypatch.setattr(clone.chem, name, poison)
    clone.eco.stock = clone.eco.cap = None
    others = np.flatnonzero(clone.a['alive'] & (np.arange(len(clone.a['alive'])) != i))
    clone.a['body'][others] = clone.a['body_birth'][others] = np.nan
    np.testing.assert_array_equal(body_snapshot(s, i).prices, body_snapshot(clone, i).prices)
    assert choose_body(s, np.array([i])) == choose_body(clone, np.array([i]))


def test_si_food_affordability_uses_one_molecule():
    from thermobox import producers
    s = Sim(config(n_agents=0, max_agents=1))
    winner, edible, _ = producers.search_food(s.chem, s.cfg.base_metab,
                                             event_parcels=s.eco.reaction_event_parcels)
    assert winner['cid'] == s.food_cid
    assert all(r['work']*s.eco.reaction_event_parcels <= 55*s.cfg.base_metab for r in edible)
    assert winner['work'] > 55*s.cfg.base_metab  # macroscopic-parcel gate would reject it


def test_intake_route_survives_place_eviction_without_free_atom_credit():
    from thermobox.decide_energy import body_snapshot
    from thermobox import genetics, knowledge
    s = Sim(config(n_agents=1))
    slot = int(np.flatnonzero(s.a['body_m_cid'][0] == s.food_cid)[0])
    rid = int(s.a['body_m_recipe'][0,slot])
    assert rid >= 0 and s.a['body_m_conf'][0,slot] > 0
    before = body_snapshot(s, 0)
    s.a['m_kind'][0] = 0  # general place/episode cache may evict all recipes
    after = body_snapshot(s, 0)
    route = next(r for r in after.routes if r['cid'] == s.food_cid)
    assert route['key'] == (2,rid) and route['net'] > 0
    assert not route['atoms'].any() and route['co'].sum() > 0
    assert len([r for r in before.routes if r['key'] == (2,rid)]) == 1
    # Tag and measurements travel together through existing body inheritance
    # and telling. Full selection here isolates the already existing adapter.
    monkey_genes = copy.deepcopy(s.a)
    s.eco.stock[s._cell(0)] -= s.a['body_birth'][0,:9]
    s.a['body'][0] = 2*s.a['body_birth'][0]
    old_fraction = genetics.KNOWLEDGE_FRACTION
    try:
        genetics.KNOWLEDGE_FRACTION = 1.
        assert genetics.reproduce_body(s.a,0,None,1,s.rng,0,s.cfg,s.body_profiles,s.body_mass,lambda *args:1.)
    finally:
        genetics.KNOWLEDGE_FRACTION = old_fraction
    assert s.a['body_m_recipe'][1,slot] == rid
    assert np.isclose(s.a['body_m_conf'][1,slot], .6*monkey_genes['body_m_conf'][0,slot])
    assert any(r['key']==(2,rid) for r in body_snapshot(s,1).routes)
    knowledge.exchange_body(s.a,0,2,0,1.)
    dest = int(np.flatnonzero(s.a['body_m_cid'][2] == s.food_cid)[0])
    assert s.a['body_m_recipe'][2,dest] == rid
