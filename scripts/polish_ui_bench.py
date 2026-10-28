"""Measure SDL dummy rendering plus adaptive Sim work, without FPS pacing."""
import json
import argparse
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ['SDL_VIDEODRIVER'] = 'dummy'
os.environ['SDL_AUDIODRIVER'] = 'dummy'
os.environ['PYGAME_HIDE_SUPPORT_PROMPT'] = '1'
import numpy as np
import pygame
from thermobox.contracts import WorldConfig
from thermobox.sim import Sim
from ui.game import Game
from ui.window import Window


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--checkpoints', nargs='+', type=Path)
args = parser.parse_args()
results = []
for case in args.checkpoints or (300, 1000, 1500, 3000, 5000, 20000):
    sim = (Sim.load(case) if isinstance(case, Path) else
           Sim(WorldConfig(seed=1, n_agents=case, max_agents=max(20000, case + 1))))
    agents = int(sim.a['alive'].sum())
    start_tick = sim.tick
    game = Game(sim)
    game.speed = 5
    window = Window(game)
    durations = []
    ticks_per_frame = []
    try:
        # First 8 frames load JIT/cache; then measure stressed speed 5.
        for frame in range(128):
            start = time.perf_counter()
            pygame.event.pump()
            ticks = game.update(1 / 30, force=True)
            window.draw()
            elapsed = time.perf_counter() - start
            if frame >= 8:
                durations.append(elapsed)
                ticks_per_frame.append(ticks)
        row = dict(agents=agents, start_tick=start_tick, frames=len(durations),
                   unpaced_fps=len(durations) / sum(durations),
                   frame_ms_p50=float(np.percentile(durations, 50) * 1000),
                   frame_ms_p95=float(np.percentile(durations, 95) * 1000),
                   frame_ms_max=max(durations) * 1000,
                   frame_fraction_below_100ms=float(np.mean(np.array(durations) <= .1)),
                   ticks_per_frame_mean=float(np.mean(ticks_per_frame)),
                   ticks=game.sim.tick, alive=int(game.sim.a['alive'].sum()))
        results.append(row)
        filename = 'polish_ui_mature_speed.json' if args.checkpoints else 'polish_ui_speed.json'
        (ROOT / 'reports' / filename).write_text(json.dumps(results, indent=2), encoding='ascii')
        print(json.dumps(row), flush=True)
    finally:
        pygame.quit()
