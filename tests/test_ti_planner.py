"""Taichi batch planner (gpu/k_body_planner.py) == numba body_fast.planner on every padded problem.

Run on ti.cpu (f64); the same kernel is later run on Vulkan through scripts/gpu_run.py.
"""
import numpy as np
import pytest

ti = pytest.importorskip("taichi")

from thermobox.body_fast import planner
from tests.test_body_fast import case


def _batch(rng, B, KMAX=6, GMAX=5, EMAX=9):
    E = int(rng.integers(1, EMAX + 1))  # one element count per batch (shared mass vector m)
    S = np.zeros((B, GMAX)); IN = np.zeros((B, KMAX, GMAX)); AT = np.zeros((B, KMAX, E))
    N = np.zeros((B, KMAX)); W = np.zeros((B, KMAX)); NEED = np.zeros((B, E)); P = np.zeros((B, E))
    EN = np.zeros(B); G = np.zeros(B); KC = np.zeros(B, dtype=np.int32); GC = np.zeros(B, dtype=np.int32)
    m = rng.uniform(1, 30, E); syn = float(rng.uniform(0, 0.5))
    expected = np.zeros(B)
    for b in range(B):
        K, Gn = int(rng.integers(0, KMAX + 1)), int(rng.integers(1, GMAX + 1))
        if K == 0:
            KC[b], GC[b] = 0, Gn
            continue
        s, inputs, atoms, n, w, need, p, _m, e, _syn, g = case(rng, K, Gn, E)
        e_cap = np.inf
        S[b, :Gn] = s; IN[b, :K, :Gn] = inputs; AT[b, :K] = atoms; N[b, :K] = n; W[b, :K] = w
        NEED[b] = need; P[b] = p; EN[b] = e; G[b] = g; KC[b] = K; GC[b] = Gn
        expected[b] = planner(s, inputs, atoms, n, w, need, p, m, e, syn, g, e_cap)
    return (S, IN, AT, N, W, NEED, P, m, EN, syn, G, KC, GC), expected


@pytest.fixture(scope="module")
def kmod():
    from gpu import layout
    layout.init("cpu", default_fp=ti.f64)
    from gpu import k_body_planner
    return k_body_planner


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_batch_equals_numba(kmod, seed):
    rng = np.random.default_rng(seed)
    args, expected = _batch(rng, 400)
    for e_cap in (np.inf, 30.0):
        if np.isfinite(e_cap):
            S, IN, AT, N, W, NEED, P, m, EN, syn, G, KC, GC = args
            expected = np.array([0.0 if KC[b] == 0 else planner(
                S[b, :GC[b]], IN[b, :KC[b], :GC[b]], AT[b, :KC[b]], N[b, :KC[b]], W[b, :KC[b]],
                NEED[b], P[b], m, EN[b], syn, G[b], e_cap) for b in range(len(KC))])
        got = kmod.planner_batch(*args, e_cap=e_cap)
        assert got.shape == expected.shape
        np.testing.assert_allclose(got, expected, rtol=1e-9, atol=1e-12)


def test_inputs_not_modified(kmod):
    rng = np.random.default_rng(9)
    args, _ = _batch(rng, 50)
    before = [a.copy() if hasattr(a, "copy") else a for a in args]
    kmod.planner_batch(*args)
    for a, b in zip(args, before):
        if hasattr(a, "shape"):
            assert (a == b).all()
