"""Fingerprint of the DEFAULT game world (play.build_game) after N ticks: speed-up gate (must stay bit-identical).
Run: venv\Scripts\python.exe -B scripts/world_hash.py [--seeds 1,2] [--ticks 60] [-- play args]"""
import argparse, hashlib, json, sys, time
import numpy as np
import play
from thermobox.contracts import AGENT_FIELDS


def fingerprint(seed, ticks, extra):
    g = play.build_game(play.build_parser().parse_args(['--seed', str(seed)] + extra))
    s = g.sim
    t0 = time.time()
    for _ in range(ticks):
        s.step()
    dt = time.time() - t0
    h = hashlib.sha1()
    for name in sorted(s.a):
        h.update(np.asarray(s.a[name]).astype(np.float64).tobytes())
    h.update(np.asarray(s.eco.stock).astype(np.float64).tobytes())
    h.update(np.asarray(s.eco.bio).astype(np.float64).tobytes())
    h.update(np.array([s.births, s.deaths, s.trades_total], dtype=np.float64).tobytes())
    return dict(seed=seed, hash=h.hexdigest()[:16], alive=int(s.a['alive'].sum()), trades=int(s.trades_total),
                tps=round(ticks / dt, 2))


if __name__ == '__main__':
    argv = sys.argv[1:]; extra = []
    if '--' in argv:
        k = argv.index('--'); argv, extra = argv[:k], argv[k + 1:]
    ap = argparse.ArgumentParser(); ap.add_argument('--seeds', default='1,2'); ap.add_argument('--ticks', type=int, default=60)
    a = ap.parse_args(argv)
    print(json.dumps([fingerprint(int(s), a.ticks, extra) for s in a.seeds.split(',')]))
