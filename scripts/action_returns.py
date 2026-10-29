"""Measure real energy return per action (read-only ActionLogLayer).

Usage: venv python, PYTHONPATH=repo root:
    python scripts/action_returns.py --seed S --ticks T
Writes reports/action_returns/seed<S>.json (+ seed<S>.md) and prints a table.
"""
import argparse
import json
from pathlib import Path

from thermobox.contracts import WorldConfig
from thermobox.sim import Sim
from thermobox.world_actlog import ActionLogLayer


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--ticks", type=int, default=500)
    args = ap.parse_args()
    sim = Sim(WorldConfig(seed=args.seed, width=24, height=24,
                          n_agents=300, max_agents=900))
    layer = ActionLogLayer(sim)
    sim.layers.append(layer)  # attach only; sim.py untouched
    for _ in range(args.ticks):
        sim.step()
    data = layer.to_dict()
    data.update({"seed": args.seed, "ticks": args.ticks})
    outdir = Path("reports/action_returns")
    outdir.mkdir(parents=True, exist_ok=True)
    (outdir / f"seed{args.seed}.json").write_text(
        json.dumps(data, indent=1), encoding="utf-8")
    table = f"# action returns seed={args.seed} ticks={args.ticks}\n\n"
    table += layer.markdown_table()
    (outdir / f"seed{args.seed}.md").write_text(table, encoding="utf-8")
    print(table, end="")


if __name__ == "__main__":
    main()
