"""Taichi planner on Vulkan vs numba on CPU: same numbers and speed. Vulkan only through scripts/gpu_run.py."""
import os, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / 'tests')]
import numpy as np, taichi as ti
from gpu import layout
arch = 'vulkan' if os.environ.get('THERMOBOX_GPU') else 'cpu'
layout.init(arch, default_fp=ti.f64)
from gpu.k_body_planner import planner_batch
from thermobox.body_fast import planner
from test_ti_planner import _batch
for B in (1000, 10000, 100000):
    rng = np.random.default_rng(1)
    args, _ = _batch(rng, B)
    S, IN, AT, N, W, NEED, P, m, EN, syn, G, KC, GC = args
    t = time.time()
    ref = np.array([0.0 if KC[b] == 0 else planner(S[b, :GC[b]], IN[b, :KC[b], :GC[b]], AT[b, :KC[b]], N[b, :KC[b]],
                                                  W[b, :KC[b]], NEED[b], P[b], m, EN[b], syn, G[b]) for b in range(B)])
    tc = time.time() - t
    planner_batch(*args)  # compile
    t = time.time()
    got = planner_batch(*args)
    tg = time.time() - t
    print(arch, 'B', B, 'cpu_numba_serial_s %.4f ti_s %.4f maxrel %.2e' % (
        tc, tg, np.max(np.abs(got - ref) / np.maximum(np.abs(ref), 1e-9))), flush=True)
    rel = np.abs(got - ref) / np.maximum(np.abs(ref), 1e-9)
    bad = np.flatnonzero(rel > 1e-9)
    print('  bad', len(bad), 'of', B, [(int(b), float(ref[b]), float(got[b]), int(KC[b])) for b in bad[:5]], flush=True)
