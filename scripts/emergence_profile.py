"""Warm native 20k-agent profile; preserve earlier performance artifacts."""
import cProfile
import io
from pathlib import Path
import pstats
import sys
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from thermobox.sim import Sim
from thermobox.contracts import WorldConfig

warm = Sim(WorldConfig(n_agents=20000, max_agents=40000))
for _ in range(4):
    warm.step()
sim = Sim(WorldConfig(n_agents=20000, max_agents=40000))
profile = cProfile.Profile()
profile.enable()
for _ in range(32):
    sim.step()
profile.disable()
stream = io.StringIO()
pstats.Stats(profile, stream=stream).strip_dirs().sort_stats('cumulative').print_stats(65)
(ROOT / 'reports/emergence_profile.txt').write_text(stream.getvalue(), encoding='ascii')
