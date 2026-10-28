"""ASCII balance diagnostics; run with the same defaults as headless.py.

Subclass instrumentation does not change decisions, RNG draws or ledgers.
Energy units are exergy; environment_heat includes unused sunlight. Residual
heat contains metabolism, combat and overflow; birth heat is separate.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys
import time

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from thermobox.contracts import WorldConfig, G_CARRY
from thermobox.sim import Sim
from thermobox import inventory, genetics


class DiagnosticSim(Sim):
    def __init__(self, cfg):
        self.flow = Counter()
        self.causes = Counter()
        self.generations = {}
        self.max_generation = 0
        super().__init__(cfg)
        original = self.eco.step

        def ecology_step(tick):
            before = self._chemical_energy_local_ecology()
            original(tick)
            captured = self._chemical_energy_local_ecology() - before
            self.flow['environment_capture_net'] += captured
            self.flow['environment_heat'] += self.eco.n_cells * self.eco.sunlight - captured
        self.eco.step = ecology_step

    def _consume(self, i, action):
        before = float(self.a['energy'][i])
        cargo = float(self.a['inv_qty'][i].sum(dtype=np.float64))
        heat = self.energy_heat
        super()._consume(i, action)
        self.flow['food_assimilated'] += float(self.a['energy'][i]) - before
        self.flow['food_units_consumed'] += cargo - float(self.a['inv_qty'][i].sum(dtype=np.float64))
        self.flow['assimilation_heat'] += self.energy_heat - heat

    def _pay(self, i, cost):
        paid = super()._pay(i, cost)
        if not getattr(self, '_inside_reaction', False):
            self.flow['explicit_payments_heat'] += paid
        return paid

    def _reaction(self, i, action):
        before = float(self.a['energy'][i])
        heat = self.energy_heat
        self._inside_reaction = True
        try:
            super()._reaction(i, action)
        finally:
            self._inside_reaction = False
        self.flow['reaction_store_debit'] += before - float(self.a['energy'][i])
        self.flow['reaction_heat'] += self.energy_heat - heat

    def _die(self, i, cause):
        self.causes[cause] += 1
        self.flow['death_store_heat'] += float(self.a['energy'][i])
        super()._die(i, cause)

    def _event(self, kind, i, detail=None, **extra):
        if kind == 'seize':
            self.flow['combat_encounters'] += 1
        if kind == 'birth':
            generation = self.generations.get(detail['parent'], 0) + 1
            self.generations[int(self.a['id'][i])] = generation
            self.max_generation = max(self.max_generation, generation)
        super()._event(kind, i, detail, **extra)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ticks', type=int, default=3000)
    parser.add_argument('--agents', type=int, default=1000)
    parser.add_argument('--seed', type=int, default=1)
    parser.add_argument('--interval', type=int, default=1000)
    parser.add_argument('--width', type=int, default=48)
    parser.add_argument('--height', type=int, default=48)
    parser.add_argument('--max-agents', type=int)
    parser.add_argument('--out', type=Path, default=Path('reports/balance_diag.json'))
    args = parser.parse_args()
    if args.ticks < 1 or args.agents < 1 or args.interval < 1:
        parser.error('ticks, agents and interval must be positive')
    sim = DiagnosticSim(WorldConfig(seed=args.seed, n_agents=args.agents,
                                    width=args.width, height=args.height,
                                    max_agents=args.max_agents or max(2000, args.agents * 2)))
    started = time.perf_counter()
    windows, samples = [], []
    previous_flow, previous_causes = Counter(), Counter()
    previous_heat = 0.0
    previous_births = previous_trades = 0
    minimum = args.agents
    for _ in range(args.ticks):
        sim.step()
        alive = np.flatnonzero(sim.a['alive'])
        minimum = min(minimum, len(alive))
        if sim.tick % 100 == 0 or sim.tick == args.ticks:
            samples.append(dict(tick=sim.tick, alive=len(alive), births=sim.births,
                trades=sim.trades_total, discovered=len(sim._noted),
                chemistry_plateau=not any(t > sim.tick * .75 for t in sim.metrics._created.values())))
            print('progress tick=%d alive=%d births=%d trades=%d discovered=%d' % (
                sim.tick, len(alive), sim.births, sim.trades_total, len(sim._noted)), flush=True)
        if sim.tick % args.interval and sim.tick != args.ticks:
            continue
        flow = {k: v - previous_flow[k] for k, v in sim.flow.items()}
        flow['birth_heat'] = (sim.births - previous_births) * genetics.BIRTH_COST * sim.cfg.base_metab
        flow['total_heat'] = sim.energy_heat - previous_heat
        flow['metabolism_combat_overflow_heat'] = (flow['total_heat'] - flow.get('environment_heat', 0)
            - flow.get('assimilation_heat', 0) - flow.get('reaction_heat', 0)
            - flow.get('explicit_payments_heat', 0) - flow['birth_heat'])
        cells = sim.a['y'][alive].astype(int) * sim.cfg.width + sim.a['x'][alive]
        food = sim.eco.bio.sum(axis=1)
        capacities = [genetics.trait(sim.a['genome'][i], G_CARRY) for i in alive]
        recent = [t for t in sim.metrics._created.values() if t > sim.tick * 0.75]
        window = dict(tick=sim.tick, alive=len(alive), minimum_alive=minimum,
            births=sim.births, deaths=sim.deaths, trades=sim.trades_total,
            trades_window=sim.trades_total - previous_trades,
            causes={k: v - previous_causes[k] for k, v in sim.causes.items()},
            flow=flow, food_world=float(food.sum()),
            food_occupied_mean=float(food[cells].mean()) if len(cells) else 0,
            occupied_food_lt_one=float(np.mean(food[cells] < 1)) if len(cells) else 0,
            inventory_mean=float(sim.a['inv_qty'][alive].sum(axis=1).mean()) if len(alive) else 0,
            carry_mean=float(np.mean(capacities)) if capacities else 0,
            energy_quantiles=np.quantile(sim.a['energy'][alive], [0, .25, .5, .75, 1]).tolist() if len(alive) else [],
            pollution=sim.eco.pollution_index(), compounds=sim.chem.n_compounds,
            violent_deaths=sim.violent_deaths,
            discovered=len(sim._noted), chemistry_plateau=not bool(recent),
            max_generation=sim.max_generation, ledger=sim.ledger())
        windows.append(window)
        print(json.dumps(window, sort_keys=True), flush=True)
        previous_flow, previous_causes = sim.flow.copy(), sim.causes.copy()
        previous_heat, previous_births, previous_trades = sim.energy_heat, sim.births, sim.trades_total
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(dict(windows=windows, samples=samples,
            action_counts=sim.action_counts.tolist(), elapsed_seconds=time.perf_counter() - started),
            indent=2), encoding='ascii')
    if sim.metrics.history[-1]['tick'] != sim.tick:
        sim._snapshot()
    sim.metrics.to_csv(args.out.with_suffix('.csv'))
    sim.metrics.report_md(args.out.with_suffix('.md'))
    with args.out.with_suffix('.md').open('a', encoding='ascii') as stream:
        stream.write('\nDiagnostic windows (cumulative counts; window energy flows and deaths):\n\n```json\n')
        stream.write(json.dumps(windows, indent=2) + '\n```\n')


if __name__ == '__main__':
    main()
