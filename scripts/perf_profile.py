"""Write the original and accelerated 20k-agent cProfile listings together."""
import cProfile
import io
import os
from pathlib import Path
import pstats
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ['OPENBLAS_NUM_THREADS'] = '1'
os.environ['NUMBA_NUM_THREADS'] = '6'
os.environ['NUMBA_CACHE_DIR'] = str(ROOT / '.numba_cache')

from thermobox.contracts import WorldConfig
from thermobox.sim import Sim


def main():
    cfg = WorldConfig(n_agents=20000, max_agents=40000)
    # Warm only code, then profile a fresh identical physical initial state.
    warm = Sim(cfg)
    for _ in range(4):
        warm.step()
    sim = Sim(cfg)
    profile = cProfile.Profile()
    profile.enable()
    for _ in range(16):
        sim.step()
    profile.disable()
    profile.dump_stats(str(ROOT / 'reports/profile_after.pstats'))
    before = io.StringIO()
    after = io.StringIO()
    pstats.Stats(str(ROOT / 'reports/profile_before.pstats'), stream=before).strip_dirs().sort_stats('cumulative').print_stats(70)
    pstats.Stats(profile, stream=after).strip_dirs().sort_stats('cumulative').print_stats(70)
    (ROOT / 'reports/profile.txt').write_text(
        'BEFORE: 16 ticks, 20000 initial agents, cap 40000, seed 1\n'
        + before.getvalue() + '\nAFTER: identical state/ticks, warm JIT\n'
        + after.getvalue(), encoding='ascii')


if __name__ == '__main__':
    main()
