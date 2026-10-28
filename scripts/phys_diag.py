"""Reproducible physics/baseline diagnostics; JSON lines at t0 and every 250 ticks.

Run from the project root: python scripts/phys_diag.py --ticks 1500 --seed 1.
Use --baseline for the unchanged simulation energy-flow comparison.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from thermobox.contracts import WorldConfig
from thermobox.sim import Sim


def stats(values):
    a = np.asarray(values, dtype=np.float64)
    if not a.size:
        return {}
    return dict(zip(("min", "p10", "median", "p90", "max"),
                    map(float, np.percentile(a, [0, 10, 50, 90, 100]))), mean=float(a.mean()), std=float(a.std()))


def snapshot(sim):
    rows = np.flatnonzero(sim.a["alive"])
    result = dict(tick=sim.tick, alive=len(rows), births=sim.births, deaths=sim.deaths,
                  energy=stats(sim.a["energy"][rows]), ledger=sim.ledger(),
                  food_exergy=sim._chemical_energy(),
                  food_consumed_units=sum(getattr(sim, "_consumed_by_good", {}).values()))
    layer = next((l for l in sim.layers if l.name == "physics"), None)
    if layer is not None:
        field = layer.thermal_field
        cells = sim.a["y"][rows].astype(int) * sim.cfg.width + sim.a["x"][rows]
        result.update(T=stats(field.T), T_ambient=stats(field.T.ravel()[cells]),
                      T_body=stats(layer.T_body[rows]),
                      T_opt=stats(layer.physio["T_opt"][rows]),
                      T_width=stats(layer.physio["T_width"][rows]),
                      thermal_distance=stats((layer.T_body[rows] - layer.physio["T_opt"][rows])
                                             / layer.physio["T_width"][rows]),
                      fuel=stats(layer.fuel[rows]), body_mass=stats(layer.body_el[rows].sum(axis=1)),
                      damage=stats(layer.damage[rows]), integrity=stats(layer.integrity[rows]),
                      causes=dict(Counter(layer.deaths_causes_total)),
                      other_deaths=sim.deaths - len(layer.deaths_causes_total),
                      toxic_dose=stats(getattr(layer, '_last_toxic_load', [])),
                      heat_budget={k.removeprefix("_cumulative_"): v for k, v in vars(layer).items()
                                   if k.startswith("_cumulative_")},
                      dissipated_heat=getattr(layer, 'heat_flows', {}),
                      heat_cells=float(np.sum(field.T * field.heat_capacity)),
                      heat_capacity=stats(field.heat_capacity), physics_metrics=layer.metrics())
    return result


def run_diagnostics(ticks=1500, n_agents=1000, seed=1, interval=250, baseline=False):
    sim = Sim(WorldConfig(seed=seed, n_agents=n_agents,
                          max_agents=max(2000, 2 * n_agents), physics=not baseline))
    print(json.dumps(snapshot(sim)), flush=True)
    for _ in range(ticks):
        sim.step()
        if sim.tick % interval == 0 or sim.tick == ticks:
            print(json.dumps(snapshot(sim)), flush=True)
    return sim


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ticks", type=int, default=1500)
    parser.add_argument("--agents", type=int, default=1000)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--every", "--interval", type=int, default=250)
    parser.add_argument("--baseline", action="store_true")
    parser.add_argument("--out", type=Path, help="Run headless.main with diagnostic observations and its normal CSV/report outputs")
    args = parser.parse_args()
    if args.ticks < 0 or args.agents < 0 or args.every < 1:
        parser.error('ticks/agents must be nonnegative and interval positive')
    if args.out is None:
        run_diagnostics(args.ticks, args.agents, args.seed, args.every, args.baseline)
    else:
        import headless

        class DiagnosticSim(Sim):
            """Read-only observations around the unchanged headless execution."""
            def __init__(self, cfg):
                super().__init__(cfg)
                print(json.dumps(snapshot(self)), flush=True)

            def step(self):
                super().step()
                if self.tick % args.every == 0 or self.tick == args.ticks:
                    print(json.dumps(snapshot(self)), flush=True)

        headless.Sim = DiagnosticSim
        headless.main(['--ticks', str(args.ticks), '--agents', str(args.agents),
                       '--seed', str(args.seed), '--flags', '' if args.baseline else 'physics',
                       '--out', str(args.out), '--progress-every', str(args.every)])


if __name__ == "__main__":
    main()
