"""Paired B1 measurements; every outcome, including rejected genesis, is JSON.

Sizes match the game generator. Cohorts are bounded experimental initial
conditions; they do not claim to represent its full-capture capacity.
Ablations alter the same initialized world; they never grant free body atoms.
"""
import argparse
import json
import time
import sys
from pathlib import Path

import numpy as np

from thermobox.contracts import WorldConfig
from thermobox.sim import Sim
from thermobox.decide_energy import body_snapshot


SIZES = {'small': (32, 32, 24, 200), 'medium': (48, 48, 300, 2000), 'large': (64, 64, 2000, 20000)}


def stats(values):
    a = np.asarray(values, dtype=np.float64)
    return dict(n=int(a.size), min=float(a.min()) if a.size else None,
                median=float(np.median(a)) if a.size else None,
                p95=float(np.percentile(a, 95)) if a.size else None,
                positive_fraction=float((a > 0).mean()) if a.size else None)


def ablate(s, name):
    """Experimental fixtures, not extra production config flags."""
    if name == 'uniform':
        # Post-reservation uniform stocks plus identical body cohort, genomic
        # draws, cap totals, sunlight and observation duration. Boundary influx
        # is replayed from the paired heterogeneous reference below because the
        # inherited regrowth law is nonlinear in local stocks.
        for key in ('stock', 'cap'):
            a = getattr(s.eco, key)
            total = a.sum(axis=0, dtype=np.float64)
            uniform = np.broadcast_to(total / len(a), a.shape).copy()
            # Float64 stock preserves exactly the initial per-element totals;
            # ecology's inherited kernels still store float32 transfers.
            setattr(s.eco, key, uniform)
    elif name == 'single':
        # Equal birth mass. Atom redistribution comes from finite local stocks;
        # return the former body first, reserve the alternative together, then
        # commit. Never transmute P/S atoms into carbon silently.
        e = list(s.chem.element_symbols).index('C')
        a = s.a; alive = np.flatnonzero(a['alive'])
        stock = s.eco.stock.astype(np.float64)
        cells = a['y'][alive].astype(int) * s.cfg.width + a['x'][alive]
        np.add.at(stock, cells, a['body'][alive, :s.cfg.n_elements])
        single_birth = np.zeros_like(a['body_birth'][alive])
        single_birth[:, e] = (a['body_birth'][alive] @ s.body_mass) / s.body_mass[e]
        for cell, b in zip(cells, single_birth):
            if np.any(stock[cell] < b[:s.cfg.n_elements]):
                raise ValueError('single ablation genesis shortage cell=%d element=C' % cell)
            stock[cell] -= b[:s.cfg.n_elements]
        s.eco.stock = stock
        a['body_birth'][alive], a['body'][alive] = single_birth, single_birth
        # Interpolated inherited targets retain precisely each reference mass.
        masses = s.body_profiles @ s.body_mass
        s.body_profiles[:] = 0
        s.body_profiles[:, e] = masses / s.body_mass[e]
        s._body_refresh(alive)
    # All fixtures preserve element totals, weighted birth masses and energy.


def budget(s):
    live = np.flatnonzero(s.a['alive'])
    demand = s._body_work_batch(live)
    ref = s.a['body_birth'][live]
    fractions = s.body_k_turn * demand / (s.body_k_maint * (ref @ s.body_mass))
    flux = (ref * fractions[:, None]).sum(axis=0)
    stock = s.eco.stock.astype(np.float64); cap = s.eco.cap
    ratio = np.clip(np.divide(stock, cap, out=np.zeros_like(stock), where=cap > 0), 0, 1)
    growth = (s.eco.regrowth_rate*stock*(1-ratio)*np.min(ratio[:, s.eco.limiting_elements],axis=2)
              + s.eco.seed_rate*cap*(1-ratio)).sum(axis=0)
    cycle = []
    for cid in s.food_cids:
        choices = s._body_routes(cid)
        cycle.append(dict(cid=int(cid), best_net_per_molecule=max((r['net']/r['n'] for r in choices), default=None),
                          co_stock_required=True))
    return dict(symbols=list(s.chem.element_symbols), free_stock=stock.sum(axis=0).tolist(),
                initial_body=ref.sum(axis=0)[:s.cfg.n_elements].tolist(),
                replacement_atoms_per_tick=flux[:s.cfg.n_elements].tolist(),
                boundary_atoms_per_tick=growth.tolist(), demanded_work_per_tick=float(demand.sum()),
                incoming_solar_per_tick=float(s.eco.sunlight * np.sum(getattr(s.eco, 'solar_factor', np.ones(s.eco.n_cells)))),
                units=(dict(id='surface_SI_v1', parcel_moles=s.eco.parcel_moles,
                            cell_edge_m=s.eco.cell_edge_m, tick_seconds=s.eco.tick_seconds)
                       if getattr(s.eco, 'physical_units', False) else None), homodimer_contact_cycle=cycle)


def rejected_budget(s):
    """Requested, unreserved initial bodies; no failed world is counted alive."""
    if not hasattr(s,'body_profiles'):
        return None
    live=np.flatnonzero(s.a['alive'])
    rng=np.random.default_rng(np.random.SeedSequence([s.cfg.seed,0x43484E4F]))
    z=rng.integers(256,size=len(live),dtype=np.uint8).astype(np.float64)/255
    birth=(1-z[:,None])*s.body_profiles[0]+z[:,None]*s.body_profiles[1]
    demand=s._body_work_batch(live)
    fractions=s.body_k_turn*demand/(s.body_k_maint*(birth@s.body_mass))
    required=np.zeros_like(s.eco.stock,dtype=np.float64)
    cells=s.a['y'][live].astype(int)*s.cfg.width+s.a['x'][live]
    np.add.at(required,cells,birth[:,:s.cfg.n_elements])
    shortage=np.maximum(0,required-s.eco.stock)
    return dict(symbols=list(s.chem.element_symbols),
                free_stock=s.eco.stock.sum(axis=0,dtype=np.float64).tolist(),
                requested_initial_body=birth.sum(axis=0)[:s.cfg.n_elements].tolist(),
                replacement_atoms_per_tick=(birth*fractions[:,None]).sum(axis=0)[:s.cfg.n_elements].tolist(),
                deficient_spawn_cells=int((shortage>0).any(axis=1).sum()),
                shortage_atoms=shortage.sum(axis=0).tolist(),demanded_work_per_tick=float(demand.sum()),
                incoming_solar_per_tick=float(s.eco.sunlight*s.eco.n_cells))


def run(seed, ticks, size, ablation):
    w, h, n, max_agents = SIZES[size]
    config = dict(seed=seed,width=w,height=h,n_agents=n,max_agents=max_agents,
                  decider='energy',chem_elements='real',chem_canonical='fast',n_elements=9,
                  geography=True,body_model='chnops_v1',thermodynamics='formation',
                  established_population=True)
    result = dict(seed=seed,ticks_requested=ticks,size=size,ablation=ablation,config=config,
                  population_source='bounded experimental initial cohort, not full physical capacity')
    s=Sim.__new__(Sim)
    try:
        Sim.__init__(s,WorldConfig(**config),thermodynamics='formation')
        # A closed finite SI inventory has identically zero mineral influx.
        # Replaying an entire second population cannot improve that control.
        reference = (Sim(WorldConfig(**config),thermodynamics='formation')
                     if ablation=='uniform' and not getattr(s.eco,'physical_units',False) else None)
        before = s._element_total()
        ablate(s,ablation)
        np.testing.assert_allclose(s._element_total(),before,rtol=1e-12,atol=1e-9)
    except (ValueError, AssertionError) as error:
        result.update(status='initialization_rejected',reason=str(error),ticks=0,
                      requested_initial_budget=rejected_budget(s),
                      alive_over_time=[],births=0,deaths_by_cause={},committed_trades=0,
                      trades_per_1000_ticks=None,trades_per_surviving_agent_tick=None,
                      partner_surplus=[stats([]),stats([])],limiting_elements={},ticks_per_second=None,
                      ledger_mass_error_relative=None,ledger_energy_error=None)
        return result
    result['initial_budget'] = budget(s)
    if reference is not None:
        result['initial_budget']['paired_boundary_atoms_per_tick'] = budget(reference)['boundary_atoms_per_tick']
        s.eco.regrowth_rate=s.eco.seed_rate=0.
    alive_over_time = [int(s.a['alive'].sum())]
    causes = {}; limiting = np.zeros(s.cfg.n_elements,dtype=np.int64)
    intake = dict(energy_events=0, nutrient_events=0, net_energy=0.0)
    max_mass_error=max_energy_error=max_element_error=0.
    start=time.perf_counter(); reference_seconds=0.
    for _ in range(ticks):
        if reference is not None:
            ref_start=time.perf_counter(); old=reference.body_boundary.copy()
            reference.step()
            boundary=reference.body_boundary-old
            s.eco.stock += boundary[None,:] / s.eco.n_cells
            s.body_boundary += boundary
            s.eco.influx_total += float(boundary @ s.chem.elem_mass)
            reference_seconds += time.perf_counter()-ref_start
        s.step()
        if s.tick % 100 == 0:
            print('seed=%d ablation=%s tick=%d alive=%d trades=%d' %
                  (seed, ablation, s.tick, int(s.a['alive'].sum()), s.trades_total),
                  file=sys.stderr, flush=True)
        alive_over_time.append(int(s.a['alive'].sum()))
        live=np.flatnonzero(s.a['alive'])
        limiting += np.bincount(s.body_limiting[live],minlength=s.cfg.n_elements)
        for event in s.events:
            if event['tick']==s.tick and event['type']=='death':
                cause=event['cause']; causes[cause]=causes.get(cause,0)+1
            if event['tick']==s.tick and event['type']=='body_intake':
                intake[event['detail']['route'] + '_events'] += 1
                intake['net_energy'] += event['detail']['net_energy']
        if s.tick % s.metric_every == 0 or s.tick == ticks:
            ledger=s.ledger()
            max_mass_error=max(max_mass_error,abs(ledger['mass_drift']))
            max_energy_error=max(max_energy_error,abs(ledger['energy_balance_err']))
            max_element_error=max(max_element_error,max(abs(x) for x in ledger['element_relative_error']))
    elapsed=time.perf_counter()-start-reference_seconds
    price_rows=[]
    for i in np.flatnonzero(s.a['alive']):
        snap=body_snapshot(s,int(i)); price_rows.append(snap.prices[:s.cfg.n_elements])
    price_dispersion=np.std(price_rows,axis=0).tolist() if price_rows else []
    result.update(status='completed',ticks=ticks,alive_over_time=alive_over_time,
                  alive_end=alive_over_time[-1],births=int(s.births),deaths=int(s.deaths),deaths_by_cause=causes,
                  committed_trades=int(s.trades_total),trades_per_1000_ticks=1000*s.trades_total/max(1,ticks),
                  surviving_agent_ticks=int(s.body_agent_ticks),
                  trades_per_surviving_agent_tick=s.trades_total/max(1,s.body_agent_ticks),
                  eligible_encounters=int(s.body_encounters),trades_per_eligible_encounter=s.trades_total/max(1,s.body_encounters),
                  partner_surplus=[stats([r['surplus'][side] for r in s.body_trade_log]) for side in (0,1)],
                  limiting_elements={symbol:int(limiting[e]) for e,symbol in enumerate(s.chem.element_symbols)},
                  private_price_std=price_dispersion,ticks_per_second=ticks/max(elapsed,1e-12),seconds=elapsed,
                  paired_reference_seconds=reference_seconds,
                  decision_seconds=stats(s.body_decision_times),
                  ledger_mass_error_relative=max_mass_error,ledger_element_error_relative=max_element_error,
                  ledger_energy_error=max_energy_error,ledger_final=s.ledger(),
                  replacement_atoms=s.body_replacement[:s.cfg.n_elements].tolist(),
                  rejected_reasons=s.body_rejections,trade_events=s.body_trade_log,
                  action_counts=s.action_counts.tolist(),
                  intake=intake,
                  body_deficit_reducing_trades=sum(all(x>0 for x in r['incoming_deficit_atoms']) for r in s.body_trade_log))
    return result


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--seeds',default='1,2,3')
    parser.add_argument('--ticks',type=int,default=1000)
    parser.add_argument('--size',choices=SIZES,default='medium')
    parser.add_argument('--ablation',choices=['none','uniform','single'],default='none')
    parser.add_argument('--out', type=Path, help='optional UTF-8 JSONL output, one completed seed per line')
    args=parser.parse_args()
    if args.ticks<=0: parser.error('--ticks must be positive')
    failed=False
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text('',encoding='utf-8')
    for seed in (int(s) for s in args.seeds.split(',')):
        result=run(seed,args.ticks,args.size,args.ablation)
        print(json.dumps(result,ensure_ascii=False),flush=True)
        if args.out:
            with args.out.open('a',encoding='utf-8') as stream:
                stream.write(json.dumps(result,ensure_ascii=False)+'\n')
        failed = failed or result['status']!='completed'
    raise SystemExit(int(failed))


if __name__=='__main__':
    main()
