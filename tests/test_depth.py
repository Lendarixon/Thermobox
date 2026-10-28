"""Paid material pathways, personally learned options, and local rule regressions."""
import copy
import numpy as np
import pytest
from thermobox.contracts import *
from thermobox.sim import Sim
from thermobox import inventory as inv, knowledge
from thermobox.opportunities import recipe_options


def small():
    return Sim(WorldConfig(seed=2,n_agents=0,max_agents=8,width=8,height=8))


def atoms(sim):
    total = sim.eco.stock.sum(axis=0,dtype=np.float64)
    for c,q in zip(sim.eco.bio_cids,sim.eco.bio.sum(axis=0,dtype=np.float64)):
        for e in sim.chem.graph(int(c))[0]:
            total[e] += q
    for cids,qty in ((sim.a['inv_cid'],sim.a['inv_qty']),(sim.eco.waste_cid,sim.eco.waste_qty)):
        for c in np.unique(cids):
            if c >= 0:
                q = qty[cids==c].sum(dtype=np.float64)
                for e in sim.chem.graph(int(c))[0]:
                    total[e] += q
    return total


def learned(sim,i,rid,confidence=1.):
    r = sim.reactions[rid]
    knowledge.mem_write(sim.a,i,K_RECIPE,next(iter(r.produces)),(rid,-2.,.1),confidence,sim.tick)


def test_options_require_personal_memory_and_ignore_hidden_property_truth():
    sim = small()
    i = sim.add_player()
    e = int(np.flatnonzero(sim.chem.elem_valence>=2)[0])
    c = sim.chem.intern((e,)*3,((0,1,1),(1,2,1)))
    r = sim.chem._reaction({e:3},[c],())
    sim.reactions.append(r)
    assert recipe_options(sim.a,i,sim.chem,sim.reactions,0,{e:3}) == ({},{},[])
    learned(sim,i,0)
    state = copy.deepcopy(sim.a)
    sim.chem.properties = lambda c: (_ for _ in ()).throw(AssertionError('truth read'))
    options,reserves,feasible = recipe_options(sim.a,i,sim.chem,sim.reactions,0,{e:3})
    assert options[e] > 0 and reserves[e] == 3 and feasible[0][0] == 0
    for k in state:
        np.testing.assert_array_equal(state[k],sim.a[k])
    # Bad categorical hearsay cannot resolve arbitrary global recipes.
    sim.a['m_val'][i,sim.a['m_kind'][i]==K_RECIPE,0] = 999999
    assert recipe_options(sim.a,i,sim.chem,sim.reactions,0,{e:3}) == ({},{},[])


def test_learned_recipe_changes_subjective_market_input_value():
    sim = small()
    i = sim.add_player()
    e = int(np.flatnonzero(sim.chem.elem_valence>=2)[0])
    c = sim.chem.intern((e,)*3,((0,1,1),(1,2,1)))
    sim.reactions.append(sim.chem._reaction({e:3},[c],()))
    before = sim.market.utility(sim.a,i,e,0)
    learned(sim,i,0)
    assert sim.market.utility(sim.a,i,e,0) > before
    # Social transfer carries the same recipe id through bounded memory.
    sim.a['alive'][1],sim.a['id'][1] = True,2
    for _ in range(5):
        knowledge.exchange(sim.a,i,1,sim.tick,sim.rng,trust_ij=1.,lie_prob_i=0.)
    assert np.any(sim.a['m_kind'][1]==K_RECIPE)
    assert recipe_options(sim.a,1,sim.chem,sim.reactions,0,{e:3})[0][e] > 0


def test_replayed_recipe_needs_no_new_candidate_generation(monkeypatch):
    sim = small()
    i = sim.add_player()
    sim._put(i,sim.food_cid,sim.eco.harvest_bio(sim._cell(i),0,3))
    r = next(r for r in sim.chem.candidate_reactions([sim.food_cid],sim.rng)
             if len(r.consumes)==1 and all(c<sim.cfg.n_elements for c in r.produces))
    sim.reactions.append(r)
    learned(sim,i,0)
    monkeypatch.setattr(sim.chem,'candidate_reactions',lambda *args: (_ for _ in ()).throw(AssertionError('new candidates')))
    before = atoms(sim)
    sim._reaction(i,{'act':A_REACT,'reaction':0})
    assert any(e['type']=='react' for e in sim.events)
    np.testing.assert_allclose(atoms(sim),before,rtol=2e-7,atol=1e-6)


def test_catalysis_has_to_be_carried_and_is_recorded_only_after_success():
    costs = []
    for with_catalyst in (False,True):
        sim = small()
        i = sim.add_player()
        sim._put(i,sim.food_cid,sim.eco.harvest_bio(sim._cell(i),0,1))
        catalyst = next(c for c in range(sim.cfg.n_elements) if c not in sim.chem.graph(sim.food_cid)[0])
        if with_catalyst:
            sim._put(i,catalyst,sim.eco.harvest(sim._cell(i),catalyst,.2))
        raw = sim.chem._reaction({sim.food_cid:1},list(sim.chem.graph(sim.food_cid)[0]),(catalyst,))
        r = Reaction(raw.consumes,raw.produces,raw.dG,20.,raw.catalysts)
        sim.reactions.append(r)
        before_energy = float(sim.a['energy'][i])
        before_atoms = atoms(sim)
        ledger = sim.ledger()['energy_balance_err']
        sim._reaction(i,{'act':A_REACT,'reaction':0})
        costs.append(before_energy-float(sim.a['energy'][i]))
        event = next(e for e in sim.events if e['type']=='react')
        observed = sim.reactions[event['detail']['reaction']]
        assert observed.catalysts == ((catalyst,) if with_catalyst else ())
        np.testing.assert_allclose(atoms(sim),before_atoms,rtol=2e-7,atol=1e-6)
        assert sim.ledger()['energy_balance_err'] == pytest.approx(ledger,abs=2e-5)
    assert costs[1] == pytest.approx(costs[0]/2,abs=1e-5)


def test_chemical_fuel_pays_work_without_food_or_energy_creation():
    sim = small()
    i = sim.add_player()
    sim.a['energy'][i] = 46.
    e = next(e for e in range(sim.cfg.n_elements) if e not in sim.chem.graph(sim.food_cid)[0])
    c = sim.chem.intern((e,e),((0,1,1),))
    sim._put(i,e,sim.eco.harvest(sim._cell(i),e,2))
    sim._put(i,sim.food_cid,sim.eco.harvest_bio(sim._cell(i),0,8))
    raw = sim.chem._reaction({e:2},[c],())
    sim.reactions.append(Reaction(raw.consumes,raw.produces,raw.dG,8.,()))
    before = atoms(sim)
    ledger = sim.ledger()['energy_balance_err']
    sim._reaction(i,{'act':A_REACT,'reaction':0})
    assert sim._work_by_good[sim.food_cid] > 0
    assert not getattr(sim,'_consumed_by_good',{})
    assert float(sim.a['energy'][i]) >= 45.-1e-5
    assert inv.total_qty(sim.a,i,c) > 0
    np.testing.assert_allclose(atoms(sim),before,rtol=2e-7,atol=1e-6)
    assert sim.ledger()['energy_balance_err'] == pytest.approx(ledger,abs=2e-5)


def test_waste_recovery_is_a_transfer_and_observation_stays_local():
    sim = small()
    i = sim.add_player()
    cell = sim._cell(i)
    q = sim.eco.harvest_bio(cell,0,3)
    sim._emit(cell,sim.food_cid,q)
    sim._observe_batch(np.array([i]))
    sensed = copy.deepcopy(sim._seen_waste)
    # Remote modifications cannot change the captured current-cell sense.
    remote = (cell+sim.cfg.width*3) % sim.eco.n_cells
    recovered = sim.eco.harvest_bio(remote,0,10.)
    sim.eco._store(remote,sim.food_cid,recovered)
    for old,new in zip(sensed[i],sim._seen_waste[i]):
        np.testing.assert_array_equal(old,new)
    before = sim.ledger()['mass_drift']
    sim.set_player_action({'act':A_HARVEST,'target':('waste',sim.food_cid),'qty':1.})
    for _ in range(sim.decide_period):
        sim.step()
    assert inv.total_qty(sim.a,i,sim.food_cid) > 0
    assert abs(sim.ledger()['mass_drift']-before)<1e-6


def test_player_meal_rule_avoids_visible_crowding_and_can_use_second_pool(monkeypatch):
    sim = small()
    i = sim.add_player()
    view = dict(id=1,x=1,y=1,cells=[dict(x=1,y=1,bio=[8.,1.],agents=[{}, {}, {}]),
        dict(x=2,y=1,bio=[1.,9.],agents=[])])
    monkeypatch.setattr(sim,'player_view',lambda:view)
    action = {'act':A_HARVEST,'target':('bio',0),'seek_food':True}
    assert sim._resolve_player_rule(i,action) == {'act':A_MOVE,'dir':(1,0)}
    view['x'] = 2
    assert sim._resolve_player_rule(i,action)['target'] == ('bio',1)
    literal = {'act':A_HARVEST,'target':('bio',0)}
    assert sim._resolve_player_rule(i,literal) == literal
