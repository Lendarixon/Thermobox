"""Passive chemistry-flow evidence; does not draw RNG or change decisions."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
p = argparse.ArgumentParser()
p.add_argument('--source', type=Path, default=ROOT)
p.add_argument('--out', type=Path, required=True)
p.add_argument('--seeds', type=int, nargs='+', default=[1, 2, 3])
p.add_argument('--ticks', type=int, default=5000)
p.add_argument('--agents', type=int, default=1000)
args = p.parse_args()
sys.path.insert(0, str(args.source.resolve()))
import numpy as np
from thermobox.sim import Sim
from thermobox.contracts import WorldConfig, K_RECIPE
from thermobox import inventory as inv


class FlowSim(Sim):
    def __init__(self, cfg):
        self.flows = {k: Counter() for k in ('reaction_attempts', 'reaction_success',
            'produced', 'reaction_inputs', 'consumed', 'emitted', 'spoil_live', 'recovered', 'catalyzed',
            'traded', 'trade_events', 'food_events', 'input_units', 'output_units')}
        self.causes = Counter()
        super().__init__(cfg)

    def _event(self, kind, i, detail=None, **extra):
        if kind == 'recover':
            self.flows['recovered'][detail['cid']] += detail['qty']
        if kind in ('react', 'explore'):
            r = self.reactions[detail['reaction']]
            self.flows['reaction_success'][kind] += 1
            if detail.get('catalyst') is not None:
                self.flows['catalyzed'][detail['catalyst']] += 1
            for c in r.produces:
                self.flows['produced'][c] += 1
                if 'extent' in detail:
                    self.flows['output_units'][c] += detail['extent']*r.produces[c]
            for c in r.consumes:
                self.flows['reaction_inputs'][c] += 1
                if 'extent' in detail:
                    self.flows['input_units'][c] += detail['extent']*r.consumes[c]
        super()._event(kind, i, detail, **extra)

    def _reaction(self, i, action):
        self.flows['reaction_attempts'][str(action['act'])] += 1
        super()._reaction(i, action)

    def _consume(self, i, d):
        c = d.get('cid', self.food_cid)
        q = min(inv.total_qty(self.a, i, c), float(d.get('qty', 8)))
        if q > 0:
            self.flows['consumed'][int(c)] += q
            self.flows['food_events'][int(c)] += 1
        super()._consume(i, d)

    def _emit(self, cell, cid, qty):
        self.flows['emitted'][int(cid)] += qty
        return super()._emit(cell, cid, qty)

    def _die(self, i, cause):
        self.causes[cause] += 1
        super()._die(i, cause)

    def _clear_market(self, members):
        trades = super()._clear_market(members)
        for trade in trades:
            for c,q in ((trade.a_cid,trade.a_qty),(trade.b_cid,trade.b_qty)):
                self.flows['traded'][int(c)] += q
                self.flows['trade_events'][int(c)] += 1
        return trades

    def _spoil_and_deaths(self, alive, old_death):
        cids = self.a['inv_cid'][alive].copy()
        quantities = self.a['inv_qty'][alive].copy()
        super()._spoil_and_deaths(alive, old_death)
        live = self.a['alive'][alive]
        mask = live[:,None] & (cids>=self.cfg.n_elements)
        after = np.where(self.a['inv_cid'][alive]==cids,self.a['inv_qty'][alive],0)
        losses = np.bincount(cids[mask],weights=(quantities-after)[mask],minlength=self.chem.n_compounds)
        for c in np.flatnonzero(losses):
            self.flows['spoil_live'][int(c)] += float(losses[c])

    def holdings(self):
        alive = np.flatnonzero(self.a['alive'])
        cids, quantities = self.a['inv_cid'][alive], self.a['inv_qty'][alive]
        counts = np.array([len(self.chem.graph(c)[0]) for c in range(self.chem.n_compounds)])
        sizes = counts[np.maximum(0, cids)]
        totals = Counter()
        for c in np.unique(cids):
            if c >= 0:
                totals[int(c)] = float(quantities[cids == c].sum(dtype=np.float64))
        return dict(agents_ge3=int(((sizes >= 3) & (quantities >= .05)).any(axis=1).sum()),
                    agents_ge7=int(((sizes >= 7) & (quantities >= .05)).any(axis=1).sum()),
                    quantities=dict(totals), recipe_holders=int((self.a['m_kind'][alive] == K_RECIPE).any(axis=1).sum()))


args.out.mkdir(parents=True, exist_ok=True)
hashes = {f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in (args.source / 'thermobox').glob('*.py')}
(args.out / 'source_hashes.json').write_text(json.dumps(hashes, indent=2), encoding='ascii')
for seed in args.seeds:
    sim = FlowSim(WorldConfig(seed=seed, n_agents=args.agents, max_agents=max(2000, 2*args.agents)))
    samples = []
    start = time.perf_counter()
    minimum = args.agents
    for _ in range(args.ticks):
        sim.step()
        alive = int(sim.a['alive'].sum())
        minimum = min(minimum, alive)
        if sim.tick % 250 == 0 or sim.tick == args.ticks:
            samples.append(dict(tick=sim.tick, alive=alive, assembly_max=max(sim.chem.assembly_index(c) for c in sim._noted),
                n_compounds=len(sim._noted), interned=sim.chem.n_compounds, holdings=sim.holdings(),
                reactions=sum(sim.flows['reaction_success'].values()), attempts=sum(sim.flows['reaction_attempts'].values())))
            graphs = {str(c): dict(atoms=len(sim.chem.graph(c)[0]), assembly=sim.chem.assembly_index(c),
                exergy=sim.chem.exergy_value(c),atom_elements=sim.chem.graph(c)[0],bonds=sim.chem.graph(c)[1])
                for c in sim._noted | set(sim.flows['consumed'])}
            data = dict(seed=seed, ticks=sim.tick, alive=alive, minimum=minimum, deaths=sim.deaths,
                violence=sim.violent_deaths / max(1, sim.deaths), ledger=sim.ledger(),
                tps=sim.tick/(time.perf_counter()-start), samples=samples, graphs=graphs,
                work_by_good=getattr(sim,'_work_by_good',{}),
                causes=dict(sim.causes), food_cid=sim.food_cid,
                flows={k: dict(v) for k,v in sim.flows.items()})
            (args.out / ('seed%d.json' % seed)).write_text(json.dumps(data, indent=2), encoding='ascii')
            print('seed=%d tick=%d alive=%d asm=%d classes=%d reactions=%d attempts=%d ge3=%d tps=%.2f' % (
                seed, sim.tick, alive, samples[-1]['assembly_max'], len(sim._noted), samples[-1]['reactions'],
                samples[-1]['attempts'], samples[-1]['holdings']['agents_ge3'], data['tps']), flush=True)
    sim.save(args.out/('seed%d_endpoint.npz'%seed))
    sim.metrics.to_csv(args.out/('seed%d_metrics.csv'%seed))
