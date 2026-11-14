"""CPU-only reproducible cell gates, full-state fingerprint and timing driver."""
import argparse
import cProfile
import hashlib
import json
import os
from pathlib import Path
import pstats
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
OUT = ROOT / 'reports' / 'cell_parallel'


def environment():
    OUT.mkdir(parents=True, exist_ok=True)
    tmp = OUT / 'tmp'
    tmp.mkdir(exist_ok=True)
    os.environ.update(TMP=str(tmp), TEMP=str(tmp), PYTHONDONTWRITEBYTECODE='1',
                      PYTHONIOENCODING='utf-8', NUMBA_CACHE_DIR=str(OUT/'numba_cache'),
                      TI_OFFLINE_CACHE_FILE_PATH=str(OUT/'taichi_cache'))
    os.environ['PYTHONPATH'] = str(ROOT)+os.pathsep+os.environ.get('PYTHONPATH', '')


def build(agents):
    import play
    return play.build_game(play.build_parser().parse_args(
        ['--size', 'large', '--agents', str(agents), '--seed', '1'])).sim


def fingerprint(args):
    import numpy as np
    import numba
    sim = build(args.agents)
    sim.cell_parallel = True
    initial = int(sim.a['alive'].sum())
    for _ in range(args.ticks):
        sim.step()
    h = hashlib.sha256()
    for prefix, obj in [('agent', sim.a), ('eco', vars(sim.eco))]:
        for key in sorted(obj):
            value = obj[key]
            if isinstance(value, np.ndarray):
                h.update((prefix+'.'+key+str(value.dtype)+str(value.shape)).encode())
                h.update(value.tobytes())
    h.update(repr(sorted(sim.eco.overflow.items())).encode())
    h.update(json.dumps(dict(rng=sim.rng.bit_generator.state, body_rng=sim.body_rng.bit_generator.state,
                             births=sim.births, deaths=sim.deaths, trades=sim.trades_total,
                             heat=sim.energy_heat, events=sim.events, log=sim.body_trade_log,
                             rejections=sim.body_rejections), sort_keys=True, default=int).encode())
    ledger = sim.ledger()
    ledger = {key: ledger[key] for key in ('mass_drift', 'element_relative_error', 'energy_balance_err', 'energy_in', 'energy_heat')}
    print(json.dumps(dict(hash=h.hexdigest(), initial_agents=initial, ticks=sim.tick, ledger=ledger,
                          alive=int(sim.a['alive'].sum()), trades=sim.trades_total,
                          threads=numba.get_num_threads()), default=lambda v: v.tolist()), flush=True)


def bench(args):
    import numba
    sim = build(args.agents)
    sim.cell_parallel = args.mode == 'on'
    elapsed = []
    for tick in range(1, args.ticks+1):
        start = time.perf_counter()
        sim.step()
        elapsed.append(time.perf_counter()-start)
        if tick % 50 == 0:
            print(json.dumps(dict(progress_tick=tick, seconds=sum(elapsed), tick_seconds=elapsed[-1])), flush=True)
    result = dict(mode=args.mode, agents=args.agents, ticks=args.ticks, threads=numba.get_num_threads(),
                  seconds=sum(elapsed), tick_seconds=elapsed, trades=sim.trades_total,
                  alive=int(sim.a['alive'].sum()), warmup='first-step JIT/cache load included')
    if args.profile:
        pr = cProfile.Profile()
        pr.enable()
        for _ in range(5):
            sim.step()
        pr.disable()
        path = OUT / f'profile_{args.mode}_{numba.get_num_threads()}'
        pr.dump_stats(str(path)+'.pstats')
        with Path(str(path)+'.txt').open('w', encoding='utf-8') as stream:
            pstats.Stats(pr, stream=stream).strip_dirs().sort_stats('cumtime').print_stats(45)
        result['profile_ticks'] = [args.ticks+1, args.ticks+5]
    print(json.dumps(result), flush=True)


def gates(args):
    codes = {}
    def run(name, cmd, mode='off', threads=16):
        env = dict(os.environ, NUMBA_NUM_THREADS=str(threads), THERMOBOX_CELL_PARALLEL='1' if mode == 'on' else '0')
        print('START', name, flush=True)
        start = time.perf_counter()
        with (OUT/(name+'.log')).open('w', encoding='utf-8') as f:
            code = subprocess.call([sys.executable, '-B']+cmd, cwd=ROOT, env=env, stdout=f, stderr=subprocess.STDOUT)
        codes[name] = dict(exit_code=code, seconds=time.perf_counter()-start, command=cmd, mode=mode, threads=threads)
        (OUT/'exit_codes.json').write_text(json.dumps(codes, indent=2), encoding='utf-8')
        print('DONE', name, code, flush=True)
    run('world_off', ['scripts/world_hash.py'])
    run('world_1500_off', ['scripts/world_hash.py', '--seeds', '1', '--ticks', '1500'])
    run('energy_off', ['scripts/energy_hash.py'])
    run('formation_off', ['scripts/energy_hash.py', '--thermo', 'formation'])
    run('fast_off', ['scripts/accept.py', '--level', 'fast', '--tag', 'cell_parallel_off'])
    run('body_batch_off', ['-m', 'pytest', 'tests/test_body_batch.py', '-q', '--basetemp='+str(OUT/'pytest_body')])
    run('cell_tests', ['-m', 'pytest', 'tests/test_cell_parallel.py', '-q', '--basetemp='+str(OUT/'pytest_cell')], 'on')
    run('play_on', ['scripts/play_accept.py', '--seeds', '1,2,3', '--ticks', '1000', '--jobs', '3', '--no-ui', '--tag', 'cell_parallel_on'], 'on')
    if args.benchmarks:
        for mode in ('off', 'on'):
            run('bench_'+mode+'_500_16', ['scripts/cell_parallel_check.py', 'bench', '--mode', mode,
                                        '--ticks', '500', '--profile'], mode)
        for threads in (1, 4, 8, 16):
            run('scale_on_100_'+str(threads), ['scripts/cell_parallel_check.py', 'bench', '--mode', 'on',
                                              '--ticks', '100'], 'on', threads)


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('action', choices=['fingerprint', 'bench', 'gates'])
    p.add_argument('--agents', type=int, default=10000)
    p.add_argument('--ticks', type=int, default=100)
    p.add_argument('--mode', choices=['on', 'off'], default='on')
    p.add_argument('--profile', action='store_true')
    p.add_argument('--benchmarks', action='store_true')
    args = p.parse_args()
    environment()
    globals()[args.action](args)
