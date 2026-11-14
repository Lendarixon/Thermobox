"""Reproducible CPU-only body benchmark; ticks 1..50 include cold JIT."""
import argparse
import json
import time
import play


def run(size, agents, ticks, batch=None):
    args = ['--size', size, '--seed', '1']
    if agents is not None:
        args += ['--agents', str(agents)]
    sim = play.build_game(play.build_parser().parse_args(args)).sim
    if batch is not None:
        sim.body_batch = batch
    elapsed = []
    for _ in range(ticks):
        start = time.perf_counter()
        sim.step()
        elapsed.append(time.perf_counter() - start)
    return dict(size=size, agents=agents, ticks=ticks, seconds=sum(elapsed),
                tps=ticks / sum(elapsed), tick_seconds=elapsed)


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--batch', choices=['on', 'off'])
    p.add_argument('--ticks', type=int, default=50)
    a = p.parse_args()
    batch = None if a.batch is None else a.batch == 'on'
    for size, agents in [('large', 10000), ('small', None)]:
        print(json.dumps(run(size, agents, a.ticks, batch)), flush=True)
