"""Playable-version acceptance (docs/PLAN_PLAYABLE_8H.md §1 item 3).

For each seed the game is built exactly as play.py builds it (play.build_game with play.py's own defaults plus any
extra play.py arguments), then driven through ui.game.Game.update like the window does, at top speed, with the
player's starter rules. Checks per seed:
  - no exception for --ticks ticks;
  - the player has a live agent (own or successor) at the end;
  - the population neither dies out nor hits max_agents;
  - F5/F9: at the mid point Game.save() then Game.load() restores the same tick and the same agent-state hash;
Global checks: SDL dummy window 300 frames and TUI 12 frames via `play.py --headless-test` subprocesses.
Writes reports/play_accept/<tag>.json; exit code 0 only if everything passed.
Run: venv\\Scripts\\python.exe -B scripts/play_accept.py [--seeds 1,2,3,4,5] [--ticks 2000] [--jobs 5] [--tag x] [-- play args]
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')
os.environ.setdefault('PYGAME_HIDE_SUPPORT_PROMPT', '1')


def state_hash(sim):
    import numpy as np
    from thermobox.contracts import AGENT_FIELDS
    h = hashlib.sha1()
    for name in sorted(AGENT_FIELDS):
        h.update(np.asarray(sim.a[name]).astype(np.float64).tobytes())
    h.update(np.asarray(sim.eco.stock).astype(np.float64).tobytes())
    return h.hexdigest()[:16]


def run_seed(seed, ticks, play_args, min_alive_frac=0.1):
    import play
    from ui.game import Game
    parser = play.build_parser()
    args = parser.parse_args(['--seed', str(seed)] + list(play_args))
    out = dict(seed=seed, ok=False, errors=[])
    t0 = time.time()
    try:
        game = play.build_game(args, parser)
        sim = game.sim
        out['n_agents_start'] = int(sim.a['alive'].sum())
        out['max_agents'] = int(sim.cfg.max_agents)
        game.paused = False
        game.speed = len(Game.ticks_by_speed)
        game.frame_budget = 5.0
        mid = ticks // 2
        saved_check = None
        min_alive = out['n_agents_start']
        with tempfile.TemporaryDirectory() as tmp:
            game.save_dir = Path(tmp)
            while game.sim.tick < ticks:
                game.update(1 / 30, force=True)
                alive = int(game.sim.a['alive'].sum())
                min_alive = min(min_alive, alive)
                if saved_check is None and game.sim.tick >= mid:
                    before = (game.sim.tick, state_hash(game.sim))
                    game.save()
                    game.load()
                    game.paused = False
                    game.speed = len(Game.ticks_by_speed)
                    after = (game.sim.tick, state_hash(game.sim))
                    saved_check = dict(tick=before[0], same_tick=before[0] == after[0],
                                       same_state=before[1] == after[1])
        sim = game.sim
        alive = int(sim.a['alive'].sum())
        player = getattr(sim, 'player', None)
        player_alive = player is not None and bool(sim.a['alive'][player])
        out.update(ticks=int(sim.tick), alive_end=alive, alive_min=min_alive, births=int(sim.births),
                   deaths=int(sim.deaths), trades=int(sim.trades_total), player_alive=player_alive,
                   generation=int(getattr(game, 'generation', 1)), save_load=saved_check,
                   tps=round(sim.tick / max(1e-9, time.time() - t0), 2))
        if alive <= 0:
            out['errors'].append('population died out')
        # Since p8h: the population (not just the player's lineage) must stay above a floor of the founders.
        if min_alive < max(1, int(min_alive_frac * out['n_agents_start'])):
            out['errors'].append('population fell to %d (< %.0f%% of %d founders)'
                                 % (min_alive, 100 * min_alive_frac, out['n_agents_start']))
        if alive >= sim.cfg.max_agents:
            out['errors'].append('population hit max_agents')
        if not player_alive:
            out['errors'].append('player has no live agent')
        if not saved_check or not (saved_check['same_tick'] and saved_check['same_state']):
            out['errors'].append('save/load mismatch: %s' % saved_check)
    except Exception as exc:  # report, never hide
        import traceback
        out['errors'].append('exception: %r' % exc)
        out['traceback'] = traceback.format_exc()[-3000:]
    out['wall_s'] = round(time.time() - t0, 1)
    out['ok'] = not out['errors']
    return out


def ui_smoke(play_args):
    res = {}
    env = dict(os.environ, PYTHONPATH=str(ROOT), PYTHONIOENCODING='utf-8')
    for name, extra, frames in (('sdl', [], 300), ('tui', ['--tui'], 12)):
        cmd = [sys.executable, '-B', str(ROOT / 'play.py'), '--headless-test', str(frames)] + extra + list(play_args)
        p = subprocess.run(cmd, cwd=str(ROOT), env=env, capture_output=True, text=True, encoding='utf-8',
                           errors='replace', timeout=1800)
        tail = ((p.stdout or '') + (p.stderr or '')).strip().splitlines()[-3:]
        res[name] = dict(ok=p.returncode == 0 and 'Headless UI: %d frames' % frames in (p.stdout or ''),
                         rc=p.returncode, tail=tail)
    return res


def main():
    argv = sys.argv[1:]
    play_args = []
    if '--' in argv:
        k = argv.index('--')
        argv, play_args = argv[:k], argv[k + 1:]
    ap = argparse.ArgumentParser()
    ap.add_argument('--seeds', default='1,2,3,4,5')
    ap.add_argument('--ticks', type=int, default=2000)
    ap.add_argument('--jobs', type=int, default=5)
    ap.add_argument('--tag', default='play_accept')
    ap.add_argument('--no-ui', action='store_true')
    ap.add_argument('--min-alive-frac', type=float, default=0.1,
                    help='fail if the population ever falls below this fraction of the founders')
    a = ap.parse_args(argv)
    seeds = [int(s) for s in a.seeds.split(',') if s]
    t0 = time.time()
    with cf.ProcessPoolExecutor(max_workers=max(1, a.jobs)) as ex:
        rows = list(ex.map(run_seed, seeds, [a.ticks] * len(seeds), [play_args] * len(seeds),
                           [a.min_alive_frac] * len(seeds)))
    ui = {} if a.no_ui else ui_smoke(play_args)
    ok = all(r['ok'] for r in rows) and all(v['ok'] for v in ui.values())
    report = dict(tag=a.tag, ok=ok, ticks=a.ticks, play_args=play_args, seeds=rows, ui=ui,
                  wall_s=round(time.time() - t0, 1))
    out_dir = ROOT / 'reports' / 'play_accept'
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / (a.tag + '.json')).write_text(json.dumps(report, indent=1), encoding='utf-8')
    for r in rows:
        print('seed %d ok=%s alive %s->%s (min %s) trades %s tps %s %s' % (
            r['seed'], r['ok'], r.get('n_agents_start'), r.get('alive_end'), r.get('alive_min'),
            r.get('trades'), r.get('tps'), '; '.join(r['errors'])))
    for k, v in ui.items():
        print('%s ok=%s %s' % (k, v['ok'], v['tail'][-1] if v['tail'] else ''))
    print('PLAY_ACCEPT', 'OK' if ok else 'FAIL', out_dir / (a.tag + '.json'))
    return 0 if ok else 1


if __name__ == '__main__':
    raise SystemExit(main())
