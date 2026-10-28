"""Synchronized G4/G5 benchmark; CPU unless launched by scripts/gpu_run.py."""
import argparse
import os
from pathlib import Path
import statistics
import time

import numpy as np
import taichi as ti
from gpu import layout, k_know, k_social
from gpu.smoke_verify import _bins
from gpu.verify_support import world, atoms, energy_heat
from thermobox.contracts import A_OFFER, A_ACCEPT, A_SEIZE, K_PROP


def make_world(n, card):
    """Exactly the smoke's seed, dimensions, capacity and card-specific inputs."""
    cfg, chem, eco, st, a = world(n=n + 512, alive=n, width=64, height=64, seed=13)
    food = int(eco.bio_cids[0])
    a['inv_cid'][:n, 0] = food
    a['inv_qty'][:n, 0] = 3
    a['inv_cid'][:n, 1] = np.arange(n) % cfg.n_elements
    a['inv_qty'][:n, 1] = .25
    a['age_ticks'][:n] = 100
    slot = hash((food, K_PROP)) % 8 * 4
    a['m_kind'][:n, slot] = K_PROP
    a['m_subj'][:n, slot] = food
    a['m_val'][:n, slot] = [0, 8, 0]
    a['m_conf'][:n, slot] = 1
    if card in ('g5', 'combined'):
        a['last_action'][:n] = np.where(np.arange(n) % 7 == 0, A_SEIZE,
            np.where(np.arange(n) % 2 == 0, A_OFFER, A_ACCEPT))
    return cfg, chem, eco, st, a


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mode', choices=('reference', 'optimized', 'both'), default='both')
    parser.add_argument('--card', choices=('g4', 'g5', 'combined', 'all'), default='all')
    parser.add_argument('--ticks', type=int, default=20)
    parser.add_argument('--warmup', type=int, default=2)
    parser.add_argument('--breakdown', action='store_true', help='also time each public phase')
    args = parser.parse_args()
    n = int(os.environ.get('THERMOBOX_BENCH_N', '200000'))
    if n < 1 or args.ticks < 1 or args.warmup < 1:
        parser.error('N, ticks and warmup must be positive')
    backend = 'cpu'
    if os.environ.get('THERMOBOX_GPU') == '1':
        # Do not accept a bare environment override: require the runner parent
        # and its currently held lock, before any Taichi initialization.
        lock = Path(__file__).resolve().parents[1] / 'logs' / 'gpu.lock'
        parent = str(os.getppid())
        if (os.environ.get('THERMOBOX_LOCK_PID') != parent or not lock.exists()
                or lock.read_text().strip() != parent):
            raise RuntimeError('Vulkan benchmark requires scripts/gpu_run.py')
        backend = 'vulkan'
    layout.init(backend)
    modes = ('reference', 'optimized') if args.mode == 'both' else (args.mode,)
    cards = ('g4', 'g5', 'combined') if args.card == 'all' else (args.card,)
    print('backend=%s live=%d capacity=%d ticks=%d warmup=%d' %
          (backend, n, n + 512, args.ticks, args.warmup), flush=True)
    print('%-10s %-10s %-20s %10s %10s %10s' %
          ('card', 'mode', 'phase', 'mean_ms', 'median_ms', 'p95_ms'), flush=True)
    for card in cards:
        cfg, chem, eco, st, initial = make_world(n, card)

        def restore():
            st.upload_agents(initial)
            st.upload_cells(eco)
            st.scalars.fill(0)
            st.counters.fill(0)
            _bins(st, initial)
            ti.sync()

        for mode in modes:
            optimized = mode == 'optimized'
            know = k_know.build(st, cfg, optimized=optimized) if card != 'g5' else None
            social = k_social.build(st, cfg, chem=chem, optimized=optimized) if card != 'g4' else None

            def g4(t):
                know.observe_places(tick=t)
                know.exchange(tick=t)
                know.compress(tick=t)

            def total(t):
                if know is not None:
                    g4(t)
                if social is not None:
                    social.step(tick=t)

            phases = [('total', total)]
            if args.breakdown:
                if know is not None:
                    phases += [('observe', lambda t: know.observe_places(tick=t)),
                               ('exchange', lambda t: know.exchange(tick=t)),
                               ('compress', lambda t: know.compress(tick=t))]
                if social is not None:
                    phases += [('bin_cells', lambda t: social.bin_cells()),
                               ('market', lambda t: social.market(tick=t)),
                               ('seize_with_bins', lambda t: social.seize(tick=t)),
                               ('spoil_with_bins', lambda t: social.spoil())]
            for phase, advance in phases:
                restore()
                for tick in range(args.warmup):
                    advance(tick)
                ti.sync()
                restore()
                before = atoms(st, chem, eco.bio_cids)
                budget = energy_heat(st)
                elapsed = []
                for tick in range(1, args.ticks + 1):
                    ti.sync()
                    start = time.perf_counter()
                    advance(tick)
                    ti.sync()
                    elapsed.append(1000 * (time.perf_counter() - start))
                np.testing.assert_allclose(atoms(st, chem, eco.bio_cids), before,
                                           rtol=2e-5, atol=1e-3)
                np.testing.assert_allclose(energy_heat(st), budget, rtol=5e-4, atol=1e-3)
                print('%-10s %-10s %-20s %10.3f %10.3f %10.3f' %
                      (card, mode, phase, statistics.mean(elapsed),
                       statistics.median(elapsed), np.percentile(elapsed, 95)), flush=True)


if __name__ == '__main__':
    main()
