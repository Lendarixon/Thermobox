"""CPU-default microbenchmark; GPU requires the lead's scripts/gpu_run.py.

THERMOBOX_BENCH_N, THERMOBOX_BENCH_TICKS, THERMOBOX_BENCH_WARMUP control
population and duration. Compilation is excluded, bridge/metrics are reported
separately. Set THERMOBOX_BENCH_PHASES=1 for phase-isolated diagnostic timings.
"""
import json
import os
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import taichi as ti
from gpu.gpu_sim import GpuSim
from gpu import layout
from thermobox.contracts import WorldConfig


def measure(fn, ticks):
    ti.sync()
    start = time.perf_counter()
    for _ in range(ticks):
        fn()
    ti.sync()
    return 1000 * (time.perf_counter() - start) / ticks


def main():
    n = int(os.environ.get('THERMOBOX_BENCH_N', '2000'))
    ticks = int(os.environ.get('THERMOBOX_BENCH_TICKS', '20'))
    warm = int(os.environ.get('THERMOBOX_BENCH_WARMUP', '3'))
    if n < 0 or ticks < 1 or warm < 1:
        raise ValueError('N >= 0, ticks and warmup >= 1 required')
    sim = GpuSim(WorldConfig(n_agents=n, max_agents=max(1, n)))
    for _ in range(warm):
        sim.step()
    # Compile the infrequent path before measurement too.
    sim.know.compress(tick=sim.tick)
    sim.snapshot()
    elapsed = measure(sim.step, ticks)
    start = time.perf_counter()
    row = sim.snapshot()
    sync_ms = 1000 * (time.perf_counter() - start)
    result = dict(backend=layout._INIT['arch'], n=n, ticks=ticks, ms_per_tick=elapsed,
                  sync_ms=sync_ms, alive=row['n_alive'],
                  amortized_ms_per_tick=elapsed + sync_ms / ticks,
                  chemistry_dropped=row['chemistry_dropped'],
                  kernel_calls_per_tick=sim.launches_per_tick,
                  kernel_calls_compression_tick=sim.launches_per_tick + 1,
                  kernel_calls_by_phase=sim.kernel_counts,
                  mass_drift_relative=row['mass_drift_relative'])
    if os.environ.get('THERMOBOX_BENCH_PHASES') == '1':
        # Real tick order, with explicit diagnostic synchronization at phase
        # boundaries. These timings include synchronization overhead and are
        # not the asynchronous production tick benchmark above.
        def ecology():
            sim._ecology_before(sim.tick)
            sim.ecology._step()
            sim._ecology_after()
        phases = dict(ecology=ecology,
                      decide=lambda: sim.decide.step_device(sim.tick),
                      property_observation=lambda: sim._learn_properties(sim.tick),
                      queue=lambda: sim.bridge.collect(sim.tick),
                      bins_after_move=sim._bin_agents,
                      social=lambda: sim.social.step_device(sim.tick, sim.cfg.seed),
                      life=lambda: sim.life.step_device(sim.tick, births_hook=sim._births_device),
                      bins_after_life=sim._bin_agents,
                      observation=lambda: sim.know.observe_places(sim.tick, sim.cfg.seed),
                      exchange=lambda: sim.know.exchange(sim.tick, sim.cfg.seed))
        totals = {name: 0.0 for name in phases}
        totals['compression'] = 0.0
        for _ in range(ticks):
            sim.tick += 1
            for name, fn in phases.items():
                start = time.perf_counter()
                fn()
                ti.sync()
                totals[name] += 1000 * (time.perf_counter() - start)
            if sim.tick % 32 == 0:
                start = time.perf_counter()
                sim.know.compress(tick=sim.tick)
                ti.sync()
                totals['compression'] += 1000 * (time.perf_counter() - start)
        result['phase_ms_synchronized_diagnostic'] = {name: value / ticks for name, value in totals.items()}
    print(json.dumps(result, indent=2), flush=True)
    return result


if __name__ == '__main__':
    main()
