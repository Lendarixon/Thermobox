"""Passive continuation evidence; no extra simulation RNG draws."""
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
p.add_argument('--seeds', type=int, nargs='+', default=[1, 2, 3, 4, 5])
p.add_argument('--ticks', type=int, default=5000)
p.add_argument('--agents', type=int, default=1000)
p.add_argument('--cap', type=int, default=2000)
args = p.parse_args()
sys.path.insert(0, str(args.source.resolve()))
from thermobox.sim import Sim
from thermobox.contracts import WorldConfig
import numpy as np


class EvidenceSim(Sim):
    def __init__(self, cfg):
        self.causes = Counter()
        self.generations = {}
        self.max_generation = 0
        self.max_atoms = 0
        super().__init__(cfg)
        self.generations.update((int(i), 0) for i in self.a['id'][self.a['alive']])

    def _event(self, kind, i, detail=None, **extra):
        if kind == 'birth':
            generation = self.generations.get(detail['parent'], 0) + 1
            self.generations[int(self.a['id'][i])] = generation
            self.max_generation = max(self.max_generation, generation)
        super()._event(kind, i, detail, **extra)

    def _die(self, i, cause):
        self.causes[cause] += 1
        super()._die(i, cause)


args.out.mkdir(parents=True, exist_ok=True)
hashes = {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
          for p in (args.source / 'thermobox').glob('*.py')}
(args.out / 'source_hashes.json').write_text(json.dumps(hashes, indent=2), encoding='ascii')
for seed in args.seeds:
    sim = EvidenceSim(WorldConfig(seed=seed, n_agents=args.agents, max_agents=args.cap))
    start = time.perf_counter()
    samples = []
    minimum, cap_ticks = args.agents, 0
    for _ in range(args.ticks):
        sim.step()
        count = int(sim.a['alive'].sum())
        minimum = min(minimum, count)
        cap_ticks += int(count == args.cap)
        if sim.tick % 250 == 0 or sim.tick == args.ticks:
            if sim.metrics.history[-1]['tick'] != sim.tick:
                # Snapshot changes interval counters only, never decisions or RNG.
                sim._snapshot()
            row = dict(sim.metrics.history[-1])
            alive = np.flatnonzero(sim.a['alive'])
            cells = sim.a['y'][alive].astype(int) * sim.cfg.width + sim.a['x'][alive]
            row.update(alive=count, births_cumulative=sim.births, deaths_cumulative=sim.deaths,
                       violent_cumulative=sim.violent_deaths, trades_cumulative=sim.trades_total,
                       max_generation=sim.max_generation, causes=dict(sim.causes),
                       mean_energy=float(sim.a['energy'][alive].mean()) if count else 0,
                       mean_bio=float(sim.eco.bio.sum(axis=1).mean()),
                       occupied_bio=float(sim.eco.bio[cells].sum(axis=1).mean()) if count else 0,
                       food_exergy=sim.chem.exergy_value(sim.food_cid),
                       max_atoms=max((len(sim.chem.graph(c)[0]) for c in sim._noted), default=0))
            samples.append(row)
            data = dict(seed=seed, ticks=sim.tick, initial=args.agents, cap=args.cap,
                        alive=count, minimum=minimum, cap_ticks=cap_ticks,
                        births=sim.births, deaths=sim.deaths, violent=sim.violent_deaths,
                        violence_share=sim.violent_deaths / max(1, sim.deaths),
                        max_generation=sim.max_generation, causes=dict(sim.causes),
                        tps=sim.tick / (time.perf_counter() - start), ledger=sim.ledger(),
                        samples=samples)
            (args.out / ('seed%d.json' % seed)).write_text(json.dumps(data, indent=2), encoding='ascii')
            print('seed=%d tick=%d alive=%d births=%d violence=%.3f assembly=%d gen=%d market=%d/%.3f tps=%.2f' % (
                seed, sim.tick, count, sim.births, data['violence_share'], row['assembly_max'],
                sim.max_generation, row['marketable_good_cid'], row['most_traded_share'], data['tps']), flush=True)
    sim.metrics.to_csv(args.out / ('seed%d_metrics.csv' % seed))
