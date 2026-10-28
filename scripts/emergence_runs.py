"""Sequential, ASCII, RNG-neutral before/after evidence with source hashes."""
import argparse
from collections import Counter
import csv
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser()
parser.add_argument('--source', type=Path, default=ROOT)
parser.add_argument('--out', type=Path, required=True)
parser.add_argument('--seeds', type=int, nargs='+', default=[1, 2, 3])
parser.add_argument('--ticks', type=int, default=3000)
parser.add_argument('--agents', type=int, default=1000)
parser.add_argument('--cap', type=int, default=2000)
args = parser.parse_args()
sys.path.insert(0, str(args.source.resolve()))
from thermobox.sim import Sim
from thermobox.contracts import WorldConfig, A_CONSUME, P_STABILITY
from thermobox import inventory, genetics
import numpy as np

# Load the same passive evaluator for both source versions.
spec = importlib.util.spec_from_file_location('thermobox.audit_evaluator', ROOT / 'thermobox/metrics.py')
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)


class EvidenceSim(Sim):
    def __init__(self, cfg):
        self.causes = Counter()
        self.death_ages = []
        self.observer = audit.ExchangeAudit()
        super().__init__(cfg)
        self.native_audit = hasattr(self, 'exchange_audit')

    def _consume(self, i, d):
        cid = d.get('cid', self.food_cid)
        before = inventory.total_qty(self.a, i, cid)
        super()._consume(i, d)
        self.observer.discard(self.a['id'][i], cid, before - inventory.total_qty(self.a, i, cid))

    def _reaction(self, i, d):
        before = inventory.contents(self.a, i)
        super()._reaction(i, d)
        after = inventory.contents(self.a, i)
        for cid, qty in before.items():
            self.observer.discard(self.a['id'][i], cid, max(0, qty - after.get(cid, 0)))

    def _die(self, i, cause):
        self.causes[cause] += 1
        self.death_ages.append((cause, int(self.a['age_ticks'][i])))
        self.observer.death(self.a['id'][i])
        super()._die(i, cause)

    def _event(self, kind, i, detail=None, **extra):
        if kind == 'seize':
            self.observer.seize(self.tick, detail['attacker'], detail['victim'], detail['loot'],
                                success=detail['outcome'] == 'success')
        super()._event(kind, i, detail, **extra)

    def _clear_market(self, members):
        trades = super()._clear_market(members)
        for trade in trades:
            self.observer.trade(trade)
        return trades

    def _spoil_and_deaths(self, alive, old_death):
        rates = np.ones(self.chem.n_compounds)
        for _, cid in self.observer.receipts:
            rates[cid] = np.exp(-.01 / (.1 + self.chem.properties(cid)[P_STABILITY]))
        super()._spoil_and_deaths(alive, old_death)
        self.observer.reconcile(self.a, rates)


args.out.mkdir(parents=True, exist_ok=True)
hashes = {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
          for p in (args.source / 'thermobox').glob('*.py')}
(args.out / 'source_hashes.json').write_text(json.dumps(hashes, indent=2), encoding='ascii')
for seed in args.seeds:
    sim = EvidenceSim(WorldConfig(seed=seed, n_agents=args.agents, max_agents=args.cap))
    initial = sim.ledger()
    start = time.perf_counter()
    samples, population = [], []
    for _ in range(args.ticks):
        sim.step()
        population.append(int(sim.a['alive'].sum()))
        if sim.tick % 100 == 0 or sim.tick == args.ticks:
            alive = np.flatnonzero(sim.a['alive'])
            row = dict(sim.metrics.history[-1])
            row.update(audit.property_belief_metrics(sim.a, alive, sim.chem, sim.tick))
            row.update((sim.exchange_audit if sim.native_audit else sim.observer).snapshot(sim.tick))
            row.update(tick=sim.tick, alive=len(alive), births_cumulative=sim.births,
                       deaths_cumulative=sim.deaths, violent_cumulative=sim.violent_deaths,
                       trades_cumulative=sim.trades_total, observed_classes=len(sim._noted),
                       new_classes_256=sum(sim.tick - 256 < t <= sim.tick
                                           for t in sim.metrics._created.values()),
                       material_assembly=max((sim.chem.assembly_index(c) for c in sim._noted), default=0),
                       energy_agent=float(sim.a['energy'][alive].sum(dtype=float)))
            samples.append(row)
            print('seed=%d tick=%d alive=%d violence=%d seize=%d classes=%d assembly=%d' % (
                seed, sim.tick, len(alive), sim.violent_deaths, row['seizures'],
                len(sim._noted), row['material_assembly']), flush=True)
    elapsed = time.perf_counter() - start
    if sim.metrics.history[-1]['tick'] != sim.tick:
        sim._snapshot()
    alive = np.flatnonzero(sim.a['alive'])
    summary = dict(seed=seed, ticks=sim.tick, initial_agents=args.agents, cap=args.cap,
                   elapsed=elapsed, tps=sim.tick / elapsed, initial_ledger=initial,
                   ledger=sim.ledger(), alive=len(alive), births=sim.births, deaths=sim.deaths,
                   violent_deaths=sim.violent_deaths, violence_share=sim.violent_deaths / max(1, sim.deaths),
                   causes=dict(sim.causes), death_age_mean=float(np.mean([age for _, age in sim.death_ages]))
                       if sim.death_ages else 0,
                   age_death_mean=float(np.mean([age for cause, age in sim.death_ages if cause == 'age']))
                       if sim.causes['age'] else 0,
                   lifespan_mean=float(np.mean([genetics.lifespan_ticks(sim.a['genome'][i], sim.cfg)
                                                for i in alive])) if len(alive) else 0,
                   cap_ticks=sum(n == args.cap for n in population), min_alive=min(population),
                   action_counts=sim.action_counts.tolist(), trades=sim.trades_total, samples=samples)
    path = args.out / ('seed%d.json' % seed)
    path.write_text(json.dumps(summary, indent=2), encoding='ascii')
    with path.with_suffix('.csv').open('w', encoding='ascii', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(samples[-1]))
        writer.writeheader()
        writer.writerows(samples)
    print('DONE seed=%d tps=%.3f deaths=%s' % (seed, summary['tps'], summary['causes']), flush=True)
