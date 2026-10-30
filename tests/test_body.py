"""Binding BODY_DESIGN A--K fixtures and conservation/observation boundaries."""
import copy
from pathlib import Path
import tempfile

import numpy as np
import pytest

from thermobox import body
from thermobox.contracts import WorldConfig, alloc_agents, AGENT_FIELDS, BODY_FIELDS, K_PLACE
from thermobox.sim import Sim
from thermobox.decide_energy import body_snapshot, choose_body


PROFILES = np.array([[1., 2., 0., .1], [1., 3., 0., .2]])
B = PROFILES[0]
M = np.array([12., 1., 16., 31.])


@pytest.fixture
def tmp_path():
    # Keep checkpoint artifacts inside this isolated checkout even when the
    # lead invokes plain pytest without a custom system temporary directory.
    with tempfile.TemporaryDirectory(prefix='.body_test_',dir='reports') as folder:
        yield Path(folder)


@pytest.mark.parametrize('gene', [0, 255, 128])
def test_birth_interpolation(gene):
    expected = (1-gene/255)*PROFILES[0] + (gene/255)*PROFILES[1]
    np.testing.assert_array_equal(body.birth_composition(gene, PROFILES), expected)
    assert expected[2] == 0


@pytest.mark.parametrize('gene,profiles', [(-1, PROFILES), (256, PROFILES), (.5, PROFILES),
                                          (0, PROFILES[0]), (0, np.zeros((2, 3)))])
def test_birth_rejects(gene, profiles):
    with pytest.raises(ValueError):
        body.birth_composition(gene, profiles)


@pytest.mark.parametrize('factor,phi', [(1, 1), (.5, .5), (3, 1), (0, 0)])
def test_status(factor, phi):
    stock = factor*B; stock[2] = 10
    deficit, fraction, limiting = body.body_status(stock, B)
    assert fraction == phi and limiting == 0
    np.testing.assert_array_equal(deficit, np.maximum(2*B-stock, 0))


def test_turnover_zero():
    remaining, emitted = body.turnover(B, B, M, 0, .025, .1)
    np.testing.assert_array_equal(remaining, B)
    assert not emitted.any() and not np.shares_memory(remaining, B)


def test_turnover_hand_calculation():
    remaining, emitted = body.turnover(B, B, M, .1*(B@M)*.5, .025, .1)
    np.testing.assert_allclose(emitted, B*.0125)
    np.testing.assert_allclose(remaining+emitted, B)


def test_turnover_exhaustion():
    remaining, emitted = body.turnover(.001*B, B, M, .1*(B@M)*.5, .025, .1)
    assert not remaining.any()
    np.testing.assert_array_equal(emitted, .001*B)


@pytest.mark.parametrize('demand,km', [(1000, .1), (1, 0)])
def test_turnover_rejects_scale(demand, km):
    with pytest.raises(ValueError):
        body.turnover(B, B, M, demand, .025, km)


def test_split_equal():
    p, c, pe, ce = body.split_body(2*B, B, B, 10, (2, 3), M)
    np.testing.assert_array_equal(p, B); np.testing.assert_array_equal(c, B)
    assert pe == ce == 5 and not np.shares_memory(p, c)


def test_split_missing_p():
    stock = 2*B; stock[-1] = 0
    assert body.split_body(stock, B, B, 10, (1, 1), M) is None


def test_split_mutant_inherits_actual_atoms():
    p, c, _, _ = body.split_body(2*B, B, PROFILES[1], 10, (1, 1), M)
    np.testing.assert_array_equal(p+c, 2*B)
    assert c[1] != PROFILES[1, 1]


def test_split_work_refusal_unchanged():
    stock = 2*B; saved = stock.copy()
    assert body.split_body(stock, B, B, 1, (1, 1), M) is None
    np.testing.assert_array_equal(stock, saved)


@pytest.mark.parametrize('available,retained', [(B, B), (3*B, B),
    (np.array([0., 0., 7., 0.]), np.zeros(4))])
def test_retention(available, retained):
    r, surplus, work = body.retain_atoms(B, 2*B, available, M, .4)
    np.testing.assert_array_equal(r, retained)
    np.testing.assert_allclose(r+surplus, available)
    assert work == pytest.approx(.4*(r@M))


@pytest.mark.parametrize('args,expected', [((2, 7, 5, -10, 0), (5, 5)),
    ((10, 0, 0, 10, 0), (-10, 0)), ((2, 7, 5, -10, 3), (2, 8))])
def test_reaction_balance(args, expected):
    delta, heat = body.reaction_account(*args)
    assert (delta, heat) == expected
    assert delta+args[3]+heat == pytest.approx(0)


@pytest.mark.parametrize('args', [(1, 1, 1, 0, 0), (1, 1, -1, 0, 0)])
def test_bad_reaction(args):
    with pytest.raises(ValueError):
        body.reaction_account(*args)


@pytest.mark.parametrize('stock,energy,work,expected', [([5, 2], 100, 1, 2),
    ([5, 2], 1, 2, .5), ([5, 2], 0, 0, 2), ([5, 0], 10, 1, 0)])
def test_extent(stock, energy, work, expected):
    assert body.extent_limit(stock, [1, 1], 5, energy, work) == expected


def test_prices_cheapest_zero_unknown_empty():
    p, known = body.replacement_prices([4, 0, 6], [[1, 0, 0], [0, 2, 0], [3, 0, 0]])
    np.testing.assert_array_equal(p, [2, 0, 0]); np.testing.assert_array_equal(known, [True, True, False])
    p, known = body.replacement_prices([], np.zeros((0, 3)))
    assert not p.any() and not known.any()


@pytest.mark.parametrize('net,delivered,need,gamma,delay,expected', [
    (-1, [1, 0], [1, 0], 1, 0, 3), (0, [2, 0], [1, 0], 1, 0, 4),
    (0, [1, 0], [1, 0], .5, 2, 1), (3, [1, 0], [0, 0], 1, 0, 3)])
def test_outcomes(net, delivered, need, gamma, delay, expected):
    assert body.outcome_value(net, delivered, need, [4, 3], gamma, delay) == expected


def value(stock, consumes, delivered, net, need, prices, upfront=None, energy=100, gamma=1):
    return body.processing_value(stock, consumes, delivered, net,
        np.zeros(len(net)) if upfront is None else upfront, need, prices, energy,
        np.ones(len(need)), 0, gamma)


def test_portfolio_empty():
    assert value([1], np.zeros((0,1)), np.zeros((0,2)), [], [1,1], [4,3]) == 0


def test_portfolio_caps_p():
    assert value([10], [[1]], [[1,0]], [0], [1,1], [4,3]) == 4


def test_portfolio_shared_oxidant():
    assert value([1,1,1], [[1,0,1],[0,1,1]], [[0],[0]], [5,5], [0], [0]) == 5


def test_portfolio_stable_tie_and_immutable():
    stock = np.array([1.,1.,1.]); saved = stock.copy()
    assert value(stock, [[1,0,1],[0,1,1]], [[0],[0]], [5,5], [0], [0], gamma=.5) == 2.5
    np.testing.assert_array_equal(stock, saved)


def test_portfolio_upfront_and_assembly():
    assert body.processing_value([2], [[1]], [[1]], [0], [1], [2], [10], 3, [1], 2, 1) == 8


def test_exchange_ps_fixture():
    a_before = value([0,2], [[1,0],[0,1]], [[1,0],[0,1]], [0,0], [1,0], [4,0])
    a_after = value([1,1], [[1,0],[0,1]], [[1,0],[0,1]], [0,0], [1,0], [4,0])
    b_before = value([2,0], [[1,0],[0,1]], [[1,0],[0,1]], [0,0], [0,1], [0,3])
    b_after = value([1,1], [[1,0],[0,1]], [[1,0],[0,1]], [0,0], [0,1], [0,3])
    assert body.exchange_surplus(a_before,a_after) == 4
    assert body.exchange_surplus(b_before,b_after) == 3
    assert value([2,0], [[1,0]], [[1,0]], [0], [1,0], [4,0]) == 4


def test_exchange_signed_and_reversible():
    assert body.exchange_surplus(3,3) == 0
    assert body.exchange_surplus(3,4,2) == -1
    assert body.exchange_surplus(3,4,2)+body.exchange_surplus(4,3,3) == -5


@pytest.mark.parametrize('bad', [np.nan, np.inf, -1.])
def test_validation(bad):
    with pytest.raises(ValueError): body.body_status([bad], [1])
    with pytest.raises(ValueError): body.extent_limit([1],[1],1,1,bad)
    with pytest.raises(ValueError): body.replacement_prices([bad], [[1]])
    with pytest.raises(ValueError): body.processing_value([bad], [[1]], [[1]], [0],[0],[1],[1],1,[1],0,1)


def make_sim(seed=1, n=8):
    return Sim(WorldConfig(seed=seed, width=12, height=12, n_agents=n, max_agents=40,
        decider='energy',chem_elements='real',chem_canonical='fast',n_elements=9,
        body_model='chnops_v1'), thermodynamics='formation')


def test_off_alloc_and_scope():
    assert set(alloc_agents(2)) == set(AGENT_FIELDS)
    assert set(alloc_agents(2,body_model='chnops_v1')) == set(AGENT_FIELDS)|set(BODY_FIELDS)
    assert 'body_model' not in WorldConfig().__getstate__()
    with pytest.raises(ValueError): Sim(WorldConfig(body_model='chnops_v1'))
    with pytest.raises(ValueError): Sim(WorldConfig(body_model='invalid'))
    with pytest.raises(ValueError): body.body_status([1], [0])
    with pytest.raises(ValueError): body.retain_atoms([1], [2,3], [1], [1], 1)


def test_genesis_and_turnover_conservation():
    s=make_sim(); before=s._element_total()
    body_before=s.a['body'].copy(); heat=s.energy_heat
    alive=np.flatnonzero(s.a['alive'])
    s._body_upkeep(alive, np.ones(len(alive)))
    np.testing.assert_allclose(s._element_total(),before,rtol=1e-7)
    assert s.a['body'].sum() < body_before.sum() and s.energy_heat == heat


def test_element_intake_assembly_and_death_once():
    from thermobox import inventory as inv
    s=make_sim(n=1); e=s.chem.element_symbols.index('P'); cell=s._cell(0)
    q=float(s.a['body_birth'][0,e])
    s.eco.stock[cell,e]-=q; inv.add(s.a,0,e,q)
    before=s._element_total(); energy=float(s.a['energy'][0]); H=s._formation_H_total(); heat=s.energy_heat
    assert s._consume(0,dict(cid=e,qty=q)) == e
    np.testing.assert_allclose(s._element_total(),before,rtol=1e-7)
    assert s.a['body'][0,e] == pytest.approx(2*q)
    assert float(s.a['energy'][0])-energy+s._formation_H_total()-H+s.energy_heat-heat == pytest.approx(0,abs=1e-10)
    assert not s.a['sat'].any()
    s.kill(0,'player'); after=s._element_total(); s.kill(0,'player')
    np.testing.assert_allclose(after,before,rtol=1e-7)
    np.testing.assert_array_equal(s._element_total(),after)
    assert s.deaths==1 and not s.a['body'].any() and not s.a['body_birth'].any()


def test_full_body_no_repeat_credit():
    assert body.outcome_value(0,[2],[0],[100],1,0)==0
    assert value([10],[[1]],[[1]],[0],[0],[100])==0


def test_failed_intake_and_birth_rng_unchanged():
    from thermobox import inventory as inv, genetics
    s=make_sim(n=1); inv.add(s.a,0,s.food_cid,1); s.a['energy'][0]=0
    saved={k:v.copy() for k,v in s.a.items()}; state=copy.deepcopy(s.rng.bit_generator.state)
    s._consume(0,dict(cid=s.food_cid,qty=1))
    for k in saved: np.testing.assert_array_equal(s.a[k],saved[k])
    assert s.rng.bit_generator.state == state
    assert not genetics.reproduce_body(s.a,0,None,1,s.rng,0,s.cfg,s.body_profiles,s.body_mass,lambda *args:1)
    assert s.rng.bit_generator.state==state


def test_fission_conserves_and_resets_recycled_slot():
    from thermobox import genetics
    s=make_sim(n=1); cell=s._cell(0); b=s.a['body_birth'][0].copy()
    s.eco.stock[cell]-=b[:9]; s.a['body'][0]=2*b; before=s._element_total(); energy=s.a['energy'].sum()
    s.a['body_m_cid'][1]=12; s.a['m_kind'][1]=8
    assert genetics.reproduce_body(s.a,0,None,1,s.rng,0,s.cfg,s.body_profiles,s.body_mass,lambda *args:1)
    np.testing.assert_allclose(s._element_total(),before,rtol=1e-7)
    np.testing.assert_array_equal(s.a['body'][0],s.a['body'][1])
    assert s.a['energy'].sum()==energy and not s.a['m_kind'][1].any()
    assert (s.a['body_m_cid'][1]==-1).all() and not s.a['sat'].any()


def test_deficiency_is_zero_stock_with_lowest_tie():
    s=make_sim(n=1); required=np.flatnonzero(s.a['body_birth'][0]>0)
    s.a['body'][0,required[:2]]=0
    s.a['energy'][0]=0
    s._body_refresh(np.array([0]))
    s._spoil_and_deaths(np.array([0]),np.array([True]))
    assert s.events[-1]['cause']=='deficiency:'+s.chem.element_symbols[required[0]]


def test_no_truth_in_choices_and_exchange(monkeypatch):
    from thermobox import inventory as inv
    s=make_sim(n=2); s._observe_body(0)
    inv.add(s.a,0,0,1)
    clone=copy.copy(s)
    clone.a=copy.deepcopy(s.a); clone.chem=copy.copy(s.chem); clone.eco=copy.copy(s.eco)
    clone.rng=copy.deepcopy(s.rng); clone.body_rejections={}; clone.body_decision_times=[]
    def poison(*args,**kwargs): raise AssertionError('truth leak')
    for name in ('properties','formation_energy','contact_routes','operational_yield','graph','mass'):
        monkeypatch.setattr(clone.chem,name,poison)
    clone.eco.stock=clone.eco.cap=None
    # Other organisms' needs cannot affect a private valuation or proposal.
    clone.a['body'][1]=np.nan; clone.a['body_birth'][1]=np.nan
    expected=body_snapshot(s,0); actual=body_snapshot(clone,0)
    np.testing.assert_array_equal(expected.prices,actual.prices)
    assert expected.exchange({0:1},0,.5,1,.5)==actual.exchange({0:1},0,.5,1,.5)
    assert choose_body(s,np.array([0]))==choose_body(clone,np.array([0]))


def test_deterministic_replay_and_checkpoint(tmp_path):
    s,t=make_sim(),make_sim()
    for _ in range(6): s.step(); t.step()
    for key in s.a: np.testing.assert_array_equal(s.a[key],t.a[key])
    assert s.events==t.events
    np.testing.assert_array_equal(body_snapshot(s,0).prices,body_snapshot(t,0).prices)
    path=tmp_path/'body.npz'; s.save(path); restored=Sim.load(path)
    assert restored.body_profile==s.body_profile
    for _ in range(2): s.step(); restored.step()
    for key in s.a: np.testing.assert_array_equal(s.a[key],restored.a[key])


def test_geography_body_ledger():
    s=Sim(WorldConfig(seed=1,width=12,height=12,n_agents=8,max_agents=100,decider='energy',
        chem_elements='real',chem_canonical='fast',n_elements=9,geography=True,body_model='chnops_v1'),
        thermodynamics='formation')
    for _ in range(24): s.step()
    ledger=s.ledger()
    assert abs(ledger['mass_drift']) < 1e-6
    assert max(abs(x) for x in ledger['element_relative_error']) < 1e-6
    # Since task U the engine unit is RT x parcel_moles (~3.3 MJ) and throughput is ~1e9 units per day:
    # relative 1e-7 of the energy that flowed is stricter than the old absolute 0.1 at ~1e4 throughput.
    assert abs(ledger['energy_balance_err']) <= 1e-7 * max(1.0, ledger['energy_in'] + ledger['energy_heat'])


# test_insufficient_genesis_rejected_without_cap_borrowing removed after task U: under the cited SI inventory
# that world holds ample S; shortage rejection is covered by test_si_insufficient_genesis_fixture_does_not_borrow_capacity.


def test_contact_intake_conserves_elements_energy_and_finite_co_stock():
    from thermobox import inventory as inv
    s=make_sim(n=1); cell=s._cell(0); s.a['energy'][0]=1000
    q=s.eco.harvest_bio(cell,0,.1); inv.add(s.a,0,s.food_cid,q)
    before=s._element_total(); h=s._formation_H_total(); energy=float(s.a['energy'][0]); heat=s.energy_heat
    assert s._consume(0,dict(cid=s.food_cid,qty=q))==s.food_cid
    np.testing.assert_allclose(s._element_total(),before,rtol=1e-7)
    delta=float(s.a['energy'][0])-energy+s._formation_H_total()-h+s.energy_heat-heat
    assert abs(delta)<1e-3
    assert s.body_recipes and not s.a['sat'].any()


def test_no_free_oxidant_and_failed_transaction_no_learning():
    from thermobox import inventory as inv
    s=make_sim(n=1); s.a['energy'][0]=1000; inv.add(s.a,0,s.food_cid,.1)
    route=next(r for r in s._body_routes(s.food_cid) if r['net']>0 and r['co'].any())
    s.body_recipes=[{k:route[k] for k in ('key','cid','n','co','atoms')}]
    s.eco.stock[s._cell(0)]=0
    saved={k:v.copy() for k,v in s.a.items()}; rng=copy.deepcopy(s.rng.bit_generator.state)
    heat=s.energy_heat; events=list(s.events)
    assert s._consume(0,dict(cid=s.food_cid,qty=.1,body_recipe=0)) is None
    for k in saved: np.testing.assert_array_equal(s.a[k],saved[k])
    assert s.energy_heat==heat and s.rng.bit_generator.state==rng and s.events==events


def test_output_failure_rolls_back_inventory_body_stock_and_audit(monkeypatch):
    from thermobox import inventory as inv
    s=make_sim(n=1); s.a['energy'][0]=1000; inv.add(s.a,0,s.food_cid,.1)
    route=next(r for r in s._body_routes(s.food_cid) if r['net']>0 and r['molecular'])
    s.body_recipes=[{k:route[k] for k in ('key','cid','n','co','atoms')}]
    saved={k:v.copy() for k,v in s.a.items()}; stock=s.eco.stock.copy(); heat=s.energy_heat
    def reject(*args): raise ValueError('output cannot commit')
    monkeypatch.setattr(s.eco,'_store',reject)
    assert s._consume(0,dict(cid=s.food_cid,qty=.1,body_recipe=0)) is None
    for k in saved: np.testing.assert_array_equal(s.a[k],saved[k])
    np.testing.assert_array_equal(s.eco.stock,stock)
    assert s.energy_heat==heat and not s.events


def test_nutrient_census_is_uncensored_when_full():
    from thermobox import inventory as inv
    s=make_sim(n=1); s.a['energy'][0]=1000; s.a['body'][0]=2*s.a['body_birth'][0]
    cell=s._cell(0); q=s.eco.harvest_bio(cell,0,.1); inv.add(s.a,0,s.food_cid,q)
    before=s.a['body'][0].copy(); energy=float(s.a['energy'][0])
    assert s._consume(0,dict(cid=s.food_cid,qty=q,route='nutrient'))==s.food_cid
    np.testing.assert_array_equal(s.a['body'][0],before)
    slot=int(np.flatnonzero(s.a['body_m_cid'][0]==s.food_cid)[0])
    # Uncensored census = every atom of one food molecule (the food is derived since P1, not a fixed dimer).
    assert s.a['body_m_atoms'][0,slot].sum()==len(s.chem.graph(s.food_cid)[0]) and s.a['body_m_net'][0,slot]<0
    assert s.a['energy'][0]<energy


def test_body_memory_transfer_aligned_and_decayed():
    from thermobox import knowledge
    s=make_sim(n=2); s._body_census(0,s.food_cid,net=-3,work=4)
    assert knowledge.exchange_body(s.a,0,1,10,.5)==1
    source=int(np.flatnonzero(s.a['body_m_cid'][0]==s.food_cid)[0])
    dest=int(np.flatnonzero(s.a['body_m_cid'][1]==s.food_cid)[0])
    for key in ('body_m_atoms','body_m_net','body_m_work','body_m_stamp'):
        np.testing.assert_array_equal(s.a[key][1,dest],s.a[key][0,source])
    assert s.a['body_m_conf'][1,dest]==pytest.approx(.45*s.a['body_m_conf'][0,source])


def test_market_ps_complementarity_and_second_unit_rejection():
    from thermobox import inventory as inv, knowledge
    from thermobox.contracts import A_OFFER
    s=make_sim(n=2); a=s.a; P=s.chem.element_symbols.index('P'); S=s.chem.element_symbols.index('S')
    a['x'][1],a['y'][1]=a['x'][0],a['y'][0]
    for i,required in ((0,P),(1,S)):
        old=a['body'][i].copy(); a['body'][i]=2*a['body_birth'][i]
        a['body'][i,required]=a['body_birth'][i,required]
        s.eco.stock[s._cell(i)] -= (a['body'][i]-old)[:9]
        for element in (P,S): s._body_census(i,element)
        need=float(a['body_birth'][i,required])
        knowledge.mem_write(a,i,K_PLACE,s._cell(i)*11+required+2,(required,need,0),1,0)
    p=float(a['body_birth'][0,P]); sulphur=float(a['body_birth'][1,S])
    inv.add(a,0,S,4*sulphur); inv.add(a,1,P,4*p)
    before=s._element_total()
    s._offers[0]=dict(act=A_OFFER,give_cid=S,give_qty=2*sulphur,want_cid=P,want_qty=2*p,target_id=int(a['id'][1]))
    trades=s._clear_market_energy([0,1])
    assert len(trades)==1 and all(x>0 for x in s.body_trade_log[0]['surplus'])
    np.testing.assert_allclose(s._element_total(),before,rtol=1e-8)
    s._offers[0].update(give_qty=sulphur,want_qty=p)
    assert not s._clear_market_energy([0,1])
    assert s.body_rejections.get('proposer_nonpositive',0)>0 or s.body_rejections.get('partner_nonpositive',0)>0


def test_step_fissions_full_parent_before_turnover_without_minting(monkeypatch):
    from thermobox import inventory as inv
    from thermobox.contracts import A_CONSUME
    s=make_sim(n=1); s.decide_period=1; P=s.chem.element_symbols.index('P'); a=s.a
    old=a['body'][0].copy(); a['body'][0]=2*a['body_birth'][0]
    q=float(a['body_birth'][0,P]); a['body'][0,P]-=q
    s.eco.stock[s._cell(0)]-=(a['body'][0]-old)[:9]
    s.eco.stock[s._cell(0),P]-=2*q; inv.add(a,0,P,2*q); a['energy'][0]=100
    before=s._element_total(); boundary=s.body_boundary.copy()
    monkeypatch.setattr('thermobox.decide_energy.choose',lambda sim,idx:{0:dict(act=A_CONSUME,cid=P,qty=2*q)})
    s.step()
    assert s.births==1 and a['alive'].sum()==2
    np.testing.assert_allclose(s._element_total(),before+s.body_boundary-boundary,rtol=1e-7)
    assert a['energy'].sum()<100 and (a['body'][:2].sum(axis=0)<2*a['body_birth'][0]).any()


def test_activation_is_per_event_not_whole_meal_or_free_fraction():
    from thermobox import inventory as inv
    s=make_sim(n=1); inv.add(s.a,0,s.food_cid,8)
    route=max((r for r in s._body_routes(s.food_cid) if r['net']>0 and r['work']>0),key=lambda r:r['net'])
    s.body_recipes=[{k:route[k] for k in ('key','cid','n','co','atoms')}]
    s.a['body'][0]=2*s.a['body_birth'][0]
    s.a['energy'][0]=route['work']/2
    before=s.a['inv_qty'][0].copy()
    assert s._consume(0,dict(cid=s.food_cid,qty=.01,body_recipe=0)) is None
    np.testing.assert_array_equal(s.a['inv_qty'][0],before)
    # Enough to activate one event, insufficient to prepay the whole meal.
    s.a['energy'][0]=route['work']*1.01
    prepaid=float(s.a['energy'][0])/route['work']
    assert s._consume(0,dict(cid=s.food_cid,qty=8,body_recipe=0))==s.food_cid
    used=8-float(inv.total_qty(s.a,0,s.food_cid))
    assert used/route['n']>prepaid


def test_si_birth_and_reservoir_use_same_moles():
    from thermobox.world_geo import load_world_scale, parcel_moles, physical_reservoir_moles
    s = Sim(WorldConfig(seed=1, width=12, height=12, n_agents=8, max_agents=40,
        decider='energy', chem_elements='real', chem_canonical='fast', n_elements=9,
        geography=True, body_model='chnops_v1'), thermodynamics='formation')
    scale = load_world_scale()
    symbols = list(s.chem.element_symbols)
    kilograms = s.a['body_birth'][0, :9] * s.body_mass[:9] * parcel_moles() / 1000
    for symbol, kg in scale['organism']['birth_element_kg'].items():
        assert kilograms[symbols.index(symbol)] == pytest.approx(kg, rel=1e-12)
    assert s.a['body_birth'][0, symbols.index('C')] == pytest.approx(1, rel=1e-14)
    geo = s.layers[0]
    assert abs(s.ledger()['energy_balance_err']) < 1e-10
    assert geo.planet['solvent']['solvent']['name'] == 'H2O'
    order = ['H', 'C', 'N', 'O', 'F', 'Si', 'P', 'S', 'Cl']
    moles = physical_reservoir_moles(geo.terrain, geo.planet).reshape(-1, 9)
    np.testing.assert_allclose(s.eco.cap * parcel_moles(), moles[:, [order.index(x) for x in symbols]], rtol=1e-14)
    reserved = np.zeros_like(s.eco.stock)
    live = np.flatnonzero(s.a['alive'])
    np.add.at(reserved, s.a['y'][live] * s.cfg.width + s.a['x'][live], s.a['body'][live, :9])
    np.testing.assert_allclose(s.eco.stock + reserved, s.eco.cap, rtol=1e-14)


def test_si_inventory_is_column_integral_and_has_no_hidden_access_fraction():
    from thermobox.world_geo import load_world_scale, load_surface_reservoirs, physical_reservoir_moles
    scale, data = load_world_scale(), load_surface_reservoirs()
    # A frozen ocean has no regolith or liquid. Its only atoms are the full air column.
    t = dict(water=np.ones((2, 2), bool), liquid=np.zeros((2, 2)), elevation=np.zeros((2, 2)))
    p = dict(params=dict(greenhouse_K=33, relief_m=1000), solvent=dict(solvent=dict(formula='H2O')))
    moles = physical_reservoir_moles(t, p)
    nitrogen = data['order'].index('N')
    expected = scale['cell_edge_m'] ** 2 * data['atmosphere']['air_mol_per_m2'] * 2 * data['atmosphere']['N2']
    np.testing.assert_allclose(moles[..., nitrogen], expected, rtol=1e-14)
    # Thawing 100 m adds exactly its solvent H/O and measured dissolved N, no land mean fit.
    t['liquid'][:] = 1
    wet = physical_reservoir_moles(t, p)
    kg = scale['cell_edge_m'] ** 2 * scale['ocean_mixed_depth_m'] * scale['water_density_kg_m3']
    assert (wet[0, 0, nitrogen] - moles[0, 0, nitrogen]) == pytest.approx(
        kg * data['seawater_dissolved_mol_per_kg_water']['N'])
    assert np.isfinite(wet).all()


def test_si_no_logistic_atoms_and_single_solar_budget():
    s = Sim(WorldConfig(seed=3, width=12, height=12, n_agents=0, max_agents=40,
        decider='energy', chem_elements='real', chem_canonical='fast', n_elements=9,
        geography=True, body_model='chnops_v1'), thermodynamics='formation')
    s.eco.stock *= .5
    depleted = s.eco.stock.copy()
    s.eco._regrow()
    np.testing.assert_array_equal(s.eco.stock, depleted)
    s._body_boundary_step()
    assert not s.body_boundary.any()
    before = s.eco.energy_in_total
    budget = s.eco.open_solar_budget()
    geo = s.layers[0]
    params = geo.planet['params']
    expected_kJ = (params['stellar_flux_W_m2'] * (1-params['albedo']) / 4 *
        s.eco.cell_edge_m ** 2 * s.eco.tick_seconds / 1000 * s.eco.solar_factor)
    np.testing.assert_allclose(budget * s.eco.parcel_moles * geo.planet['RT_ref_kJ_per_mol'], expected_kJ)
    assert s.eco.open_solar_budget() is budget
    assert s.eco.energy_in_total - before == pytest.approx(budget.sum())
    s.eco.finalize_solar_budget()
    assert s.eco.finalize_solar_budget() == 0


def test_si_activation_is_molecular_not_a_macroscopic_parcel():
    from thermobox import inventory as inv
    s = Sim(WorldConfig(seed=1, width=12, height=12, n_agents=1, max_agents=40,
        decider='energy', chem_elements='real', chem_canonical='fast', n_elements=9,
        geography=True, body_model='chnops_v1'), thermodynamics='formation')
    route = max((r for r in s._body_routes(s.food_cid) if r['net'] > 0 and r['work'] > 0), key=lambda r:r['net'])
    s.body_recipes = [{k:route[k] for k in ('key','cid','n','co','atoms')}]
    s.a['body'][0] = 2*s.a['body_birth'][0]
    s.a['energy'][0] = route['work']/2
    inv.add(s.a, 0, s.food_cid, 1)
    before = float(s.a['energy'][0])
    assert s.eco.reaction_event_parcels < 1e-26
    assert s._consume(0, dict(cid=s.food_cid, qty=1, body_recipe=0)) == s.food_cid
    assert float(s.a['energy'][0]) > before


def test_si_insufficient_genesis_fixture_does_not_borrow_capacity(monkeypatch):
    from thermobox.world_geo import GeographyLayer
    original = GeographyLayer.on_init
    def depleted(layer):
        original(layer)
        sulphur = list(layer.sim.chem.element_symbols).index('S')
        layer.sim.eco.stock[:, sulphur] = 0
    monkeypatch.setattr(GeographyLayer, 'on_init', depleted)
    with pytest.raises(ValueError, match='body genesis shortage cell=.*element=S'):
        Sim(WorldConfig(seed=1,width=12,height=12,n_agents=24,max_agents=100,decider='energy',
            chem_elements='real',chem_canonical='fast',n_elements=9,geography=True,body_model='chnops_v1'),
            thermodynamics='formation')


def test_si_fission_and_checkpoint_keep_absolute_units(tmp_path):
    from thermobox import genetics
    s = Sim(WorldConfig(seed=2,width=12,height=12,n_agents=1,max_agents=40,decider='energy',
        chem_elements='real',chem_canonical='fast',n_elements=9,geography=True,body_model='chnops_v1'),
        thermodynamics='formation')
    assert not s.eco.bio.any()  # no old-cap biomass outside the finite inventory
    b = s.a['body_birth'][0].copy()
    s.eco.stock[s._cell(0)] -= b[:9]
    s.a['body'][0] = 2*b
    before = s._element_total()
    energy = float(s.a['energy'].sum())
    assert genetics.reproduce_body(s.a,0,None,1,s.rng,0,s.cfg,s.body_profiles,s.body_mass,lambda *args:.1)
    np.testing.assert_allclose(s._element_total(), before, rtol=1e-14)
    assert float(s.a['energy'].sum()) == pytest.approx(energy)
    path = tmp_path/'si_body.npz'
    s.save(path)
    restored = Sim.load(path)
    assert restored.cfg.base_metab == s.cfg.base_metab
    assert restored.eco.reaction_event_parcels == s.eco.reaction_event_parcels
    assert restored.eco.diffusion_rate == s.eco.diffusion_rate
    for _ in range(3):
        s.step(); restored.step()
    for key in s.a:
        np.testing.assert_array_equal(s.a[key], restored.a[key])
    np.testing.assert_array_equal(s.eco.stock, restored.eco.stock)


def test_si_waste_preserves_small_transfers_and_reflecting_face_flux():
    s = Sim(WorldConfig(seed=1,width=12,height=12,n_agents=0,max_agents=8,decider='energy',
        chem_elements='real',chem_canonical='fast',n_elements=9,geography=True,body_model='chnops_v1'),
        thermodynamics='formation')
    delta = 2.0**-30  # deliberately below a float32 ULP at one parcel
    s.eco._store(0, 0, 1.0)
    s.eco._store(0, 0, delta)
    assert s.eco.waste_qty[0,0] == 1+delta
    s.eco.overflow[(0,0)] = delta
    s.eco._retry_overflow()
    assert s.eco.waste_qty[0,0] == 1+2*delta
    initial = float(s.eco.waste_qty.sum())
    s.eco._diffuse_formation()
    q = s.eco.waste_qty.sum(axis=1)
    face = s.eco.diffusion_rate / 4
    assert q[1] == pytest.approx(initial*face, rel=1e-14, abs=0)
    assert q[s.cfg.width] == pytest.approx(initial*face, rel=1e-14, abs=0)
    assert q[0] == pytest.approx(initial*(1-2*face), rel=1e-14)
    assert q.sum() == pytest.approx(initial, rel=1e-14)
