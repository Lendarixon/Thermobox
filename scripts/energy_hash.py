"""Behaviour fingerprint of a configurable run (speed-up gate: output must be bit-identical).

sha1 over sorted float64 agent arrays (AGENT_FIELDS order) + sorted eco.stock + trade/birth/death
counters after N ticks. Default: energy decider, 3 seeds x 200 ticks, 24x24, 300 agents.
Run: venv\\Scripts\\python.exe -B scripts/energy_hash.py [--ticks 200] [--seeds 1,2,3] [--cfg k=v,...]
"""
import argparse
import hashlib
import json
import time

import numpy as np

from thermobox.contracts import WorldConfig, AGENT_FIELDS
from thermobox.sim import Sim


def run_hash(seed, ticks, extra, thermo="legacy"):
    cfg = WorldConfig(seed=seed, width=24, height=24, n_agents=300, max_agents=2000, decider="energy")
    for k, v in extra.items():
        setattr(cfg, k, v)
    s = Sim(cfg, thermodynamics=thermo)
    t0 = time.time()
    for _ in range(ticks):
        s.step()
    dt = time.time() - t0
    h = hashlib.sha1()
    for name in sorted(AGENT_FIELDS.keys()):
        h.update(np.sort(np.asarray(s.a[name]).ravel().astype(np.float64)).tobytes())
    h.update(np.sort(np.asarray(s.eco.stock).ravel().astype(np.float64)).tobytes())
    h.update(np.array([s.births, s.deaths, s.trades_total], dtype=np.float64).tobytes())
    return dict(seed=seed, hash=h.hexdigest()[:16], alive=int(s.a["alive"].sum()),
                trades=int(s.trades_total), tps=round(ticks / dt, 2))


def parse_cfg(text):
    out = {}
    for part in filter(None, (text or "").split(",")):
        k, v = part.split("=", 1)
        for conv in (int, float):
            try:
                v = conv(v)
                break
            except ValueError:
                pass
        if v in ("True", "False"):
            v = v == "True"
        out[k] = v
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--ticks", type=int, default=200)
    ap.add_argument("--seeds", default="1,2,3")
    ap.add_argument("--cfg", default="")
    ap.add_argument("--thermo", default="legacy", choices=["legacy", "formation"])
    args = ap.parse_args()
    extra = parse_cfg(args.cfg)
    rows = [run_hash(int(s), args.ticks, extra, args.thermo) for s in args.seeds.split(",")]
    print(json.dumps(rows))
