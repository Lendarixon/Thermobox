"""Unseen-seed reporting and endpoint chemistry diagnostics (ASCII only)."""
from collections import Counter
import argparse
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import numpy as np
from thermobox.contracts import WorldConfig
from thermobox.sim import Sim


def chemistry_diagnostics(sim):
    observed = sorted(sim.metrics._created)
    sizes = Counter(len(sim.chem.graph(c)[0]) for c in observed)
    largest = sorted(observed, key=lambda c: (-len(sim.chem.graph(c)[0]), c))[:12]
    goods = []
    joins = Counter()
    examples = []
    for cid in largest:
        atoms, bonds = sim.chem.graph(cid)
        used = Counter()
        for i, j, order in bonds:
            used[i] += order
            used[j] += order
        goods.append(dict(cid=cid, atoms=atoms, bonds=bonds,
                          assembly=sim.chem.assembly_index(cid),
                          exergy=sim.chem.exergy_value(cid),
                          exergy_per_atom=sim.chem.exergy_value(cid) / len(atoms),
                          free_sites=sum(used[i] < sim.chem.elem_valence[e] for i, e in enumerate(atoms)),
                          multiple_bonds=sum(order > 1 for _, _, order in bonds)))
        # Synthetic contact feasibility only: NOT endogenous availability/profit.
        # Independent RNG, after endpoint metrics; no effect on measured path.
        rng = np.random.default_rng(4700 + cid)
        seen = set()
        for _ in range(12):
            for reaction in sim.chem.candidate_reactions([cid] + list(range(sim.cfg.n_elements)), rng):
                if cid not in reaction.consumes:
                    continue
                if max(len(sim.chem.graph(c)[0]) for c in reaction.produces) <= len(atoms):
                    continue
                key = (tuple(sorted(reaction.consumes.items())), tuple(sorted(reaction.produces.items())))
                if key in seen:
                    continue
                seen.add(key)
                delta = sim._chemical_energy_local(reaction.produces) - sim._chemical_energy_local(reaction.consumes)
                required = max(reaction.barrier, reaction.dG, delta, 0)
                joins['larger_candidates'] += 1
                joins['within_4_sunlight_full_unit'] += int(required <= 4)
                joins['within_55_agent_energy_full_unit'] += int(required <= 55)
                if len(examples) < 8:
                    examples.append(dict(consumes=reaction.consumes, produces=reaction.produces,
                                         dG=reaction.dG, barrier=reaction.barrier,
                                         exergy_delta=delta, required_energy=required))
    return dict(max_atoms_setting=sim.chem.max_atoms, observed_size_histogram=dict(sizes),
                observed_classes=len(observed), largest_observed=goods,
                sampled_growth_feasibility=dict(joins), growth_examples=examples)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seeds', type=int, nargs='+', default=[7, 8])
    args = parser.parse_args()
    for seed in args.seeds:
        out = ROOT / 'reports' / ('polish_seed%d' % seed)
        out.mkdir(parents=True, exist_ok=True)
        sim = Sim(WorldConfig(seed=seed, n_agents=1000, max_agents=2000))
        start = time.perf_counter()
        minimum = 1000
        for _ in range(5000):
            sim.step()
            minimum = min(minimum, int(sim.a['alive'].sum()))
            if sim.tick % 500 == 0:
                print('seed=%d tick=%d alive=%d tps=%.3f' %
                      (seed, sim.tick, sim.a['alive'].sum(), sim.tick / (time.perf_counter() - start)), flush=True)
        elapsed = time.perf_counter() - start
        if sim.metrics.history[-1]['tick'] != sim.tick:
            sim._snapshot()
        sim.metrics.to_csv(out / 'metrics.csv')
        sim.metrics.report_md(out / 'report.md')
        summary = dict(seed=seed, ticks=sim.tick, initial=1000, minimum=minimum,
                       alive=int(sim.a['alive'].sum()), ticks_per_second=sim.tick / elapsed,
                       elapsed_seconds=elapsed, births=sim.births, deaths=sim.deaths,
                       trades=sim.trades_total, violent_deaths=sim.violent_deaths,
                       violent_deaths_share=sim.violent_deaths / max(1, sim.deaths),
                       chemistry_plateau=not any(t > 3750 for t in sim.metrics._created.values()),
                       conservation=sim.ledger(), latest=sim.metrics.history[-1])
        (out / 'summary.json').write_text(json.dumps(summary, indent=2), encoding='ascii')
        with (out / 'report.md').open('a', encoding='ascii') as stream:
            stream.write('\n## Run and conservation\n\n```json\n' + json.dumps(summary, indent=2) + '\n```\n')
        sim.save(out / 'endpoint.npz')
        # Diagnostic interning happens only after reports: never count candidates as material.
        (out / 'chemistry_diagnostics.json').write_text(json.dumps(
            chemistry_diagnostics(sim), indent=2,
            default=lambda value: value.item() if isinstance(value, np.generic) else str(value)), encoding='ascii')
        print('seed=%d COMPLETE alive=%d violence=%.6f cv=%.6f leader=%s' %
              (seed, summary['alive'], summary['violent_deaths_share'], summary['latest']['price_cv_cells'],
               summary['latest']['most_traded_good']), flush=True)


if __name__ == '__main__':
    main()
