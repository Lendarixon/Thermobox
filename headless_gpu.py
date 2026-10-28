"""ASCII headless integrated simulator. CPU by default; locked runner for GPU."""
import argparse
import json
from pathlib import Path
import time

from gpu.gpu_sim import GpuSim
from gpu import layout
from thermobox.contracts import WorldConfig


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--agents', type=int, default=1000)
    parser.add_argument('--ticks', type=int, default=2000)
    parser.add_argument('--seed', type=int, default=1)
    parser.add_argument('--out', type=Path, default=Path('reports/gpu_run_1'))
    parser.add_argument('--sync-every', type=int, default=24)
    args = parser.parse_args(argv)
    if args.agents < 0 or args.ticks < 0 or args.sync_every < 1:
        parser.error('agents/ticks must be nonnegative; sync-every must be positive')
    cfg = WorldConfig(seed=args.seed, n_agents=args.agents, max_agents=max(1, args.agents * 2))
    sim = GpuSim(cfg, cfg.max_agents)
    started = time.perf_counter()
    sim.run(args.ticks, sync_every=args.sync_every)
    elapsed = time.perf_counter() - started
    args.out.mkdir(parents=True, exist_ok=True)
    sim.metrics.to_csv(args.out / 'metrics.csv')
    sim.metrics.report_md(args.out / 'report.md')
    summary = dict(ticks=sim.tick, ticks_per_second=args.ticks / max(elapsed, 1e-12),
                   elapsed_seconds=elapsed, alive=sim.metrics.history[-1]['n_alive'],
                   births=sim.births, deaths=sim.deaths, violent_deaths=sim.violent_deaths,
                   trades=sim.trades_total, conservation=sim._last_ledger,
                   sync_every=args.sync_every, backend=layout._INIT['arch'],
                   kernel_calls_per_tick=sim.launches_per_tick,
                   chemistry_applied=sim.bridge.applied, chemistry_stale=sim.bridge.stale)
    with (args.out / 'report.md').open('a', encoding='ascii') as stream:
        stream.write('\n## Run and conservation\n\n```json\n' + json.dumps(summary, indent=2) + '\n```\n')
        stream.write('\nChemistry is deferred to synchronization boundaries; queue overflow is counted.\n')
    print(json.dumps(summary, sort_keys=True), flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
