"""ASCII command-line runner. No display, network, or optional JIT required."""
import argparse
import json
from pathlib import Path
import time

from thermobox.contracts import WorldConfig
from thermobox.sim import Sim


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ticks", type=int, default=2000)
    parser.add_argument("--agents", type=int, default=None,
                        help="agent count (default 1000, or carrying capacity with --world)")
    parser.add_argument("--world", default=None, choices=("small", "medium", "large"),
                        help="build the world with the generator instead of the fixed config")
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--out", type=Path, default=Path("reports/run_1"))
    parser.add_argument("--progress-every", type=int, default=100)
    parser.add_argument("--flags", default="", help="comma list of WorldConfig layer flags: geography,modifiers,matter_effects,info_channels,sexes,discovery_metrics,pool,soil,planet,tribes or all")
    args = parser.parse_args(argv)
    if args.ticks < 0 or (args.agents is not None and args.agents < 0) or args.progress_every < 1:
        parser.error("ticks/agents must be nonnegative; progress-every must be positive")
    if args.world is not None:
        from thermobox.worldgen import generate_world
        cfg = generate_world(args.seed, args.world)
        if args.agents is not None:
            cfg.n_agents = args.agents
            cfg.max_agents = max(4 * int(cfg.n_agents), int(cfg.n_agents) + 1)
    else:
        n_agents = 1000 if args.agents is None else args.agents
        cfg = WorldConfig(seed=args.seed, n_agents=n_agents, max_agents=max(2000, n_agents * 2))
    names = ["geography", "modifiers", "matter_effects", "info_channels", "sexes", "discovery_metrics", "physics", "pool", "soil", "planet", "tribes"]
    all_names = ["geography", "modifiers", "matter_effects", "info_channels", "sexes", "discovery_metrics", "physics"]
    for flag in (all_names if args.flags == "all" else [f for f in args.flags.split(",") if f]):
        if flag not in names:
            parser.error("unknown flag " + flag)
        setattr(cfg, flag, True)
    sim = Sim(cfg)
    started = time.perf_counter()
    for _ in range(args.ticks):
        sim.step()
        if sim.tick % args.progress_every == 0 or sim.tick == args.ticks:
            elapsed = time.perf_counter() - started
            row = sim.metrics.history[-1]
            print("tick=%d alive=%d tps=%.3f births=%d deaths=%d compounds=%d gini=%.3f" % (
                sim.tick, sim.a["alive"].sum(), sim.tick / max(elapsed, 1e-12),
                sim.births, sim.deaths, sim.chem.n_compounds, row["gini_energy"]), flush=True)
    elapsed = time.perf_counter() - started
    if sim.metrics.history[-1]["tick"] != sim.tick:
        sim._snapshot()
    args.out.mkdir(parents=True, exist_ok=True)
    sim.metrics.to_csv(args.out / "metrics.csv")
    sim.metrics.report_md(args.out / "report.md")
    ledger = sim.ledger()
    plateau = not any(t > 0.75 * args.ticks for t in sim.metrics._created.values())
    summary = dict(ticks=sim.tick, ticks_per_second=sim.tick / max(elapsed, 1e-12),
                   elapsed_seconds=elapsed, alive=int(sim.a["alive"].sum()), births=sim.births,
                   deaths=sim.deaths, trades=sim.trades_total, conservation=ledger,
                   violent_deaths=sim.violent_deaths,
                   violent_deaths_share=sim.violent_deaths / max(1, sim.deaths),
                   chemistry_plateau=plateau, decisions_per_second=sim.decisions_total / max(sim.decision_seconds, 1e-12))
    with (args.out / "report.md").open("a", encoding="ascii") as stream:
        stream.write("\n## Run and conservation\n\n```json\n" + json.dumps(summary, indent=2) + "\n```\n")
        stream.write("\nmetrics.csv contains the time series, including new_classes_window and assembly_max.\n")
        stream.write("Decision timing includes candidate generation and action dictionaries; observation and resolution are included in ticks/s.\n")
        stream.write("Budget regulation limits future births; it does not remove living agents.\n")
    print(json.dumps(summary, sort_keys=True), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
