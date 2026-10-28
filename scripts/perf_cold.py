"""Measure cold JIT time using Numba's non-overlapping compile event timer."""
import json
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ['NUMBA_CACHE_DIR'] = str(ROOT / '.numba_cache')
os.environ['NUMBA_NUM_THREADS'] = '6'
os.environ['OPENBLAS_NUM_THREADS'] = '1'
os.environ['OMP_NUM_THREADS'] = '6'

from numba.core import event
from thermobox.contracts import WorldConfig
from thermobox.sim import Sim


def main():
    cached_files = list((ROOT / '.numba_cache').rglob('*.nbc'))
    timer = event.TimingListener()
    started = time.perf_counter()
    sim = Sim(WorldConfig(n_agents=20000, max_agents=40000))
    durations = []
    with event.install_listener('numba:compile', timer):
        for _ in range(64):
            tick_started = time.perf_counter()
            sim.step()
            durations.append(time.perf_counter() - tick_started)
    result = dict(cache_files_at_start=len(cached_files), ticks=64,
                  first_tick_seconds=durations[0], max_tick_seconds=max(durations),
                  jit_compile_seconds=timer.duration if timer.done else 0.0,
                  total_seconds=time.perf_counter() - started,
                  threads=os.environ['NUMBA_NUM_THREADS'])
    assert not cached_files, 'cold measurement requires an empty project cache'
    assert result['jit_compile_seconds'] < 30, result
    (ROOT / 'reports/perf_cold.json').write_text(json.dumps(result, indent=2) + '\n', encoding='ascii')
    print(json.dumps(result), flush=True)


if __name__ == '__main__':
    main()
