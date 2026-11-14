"""Taichi market kernel (gpu/k_body_market.py) == numba body_batch.market_kernel."""
import numpy as np
import pytest

ti = pytest.importorskip("taichi")

import play
from thermobox import body_batch


def capture_args(agents=400, ticks=40, seed=1):
    box = {}
    real = body_batch.market_kernel, body_batch.market_serial

    def spy(*args):
        box["args"] = args
        return real[1](*args)

    body_batch.market_kernel = body_batch.market_serial = spy
    try:
        p = play.build_parser()
        sim = play.build_game(p.parse_args(["--size", "small", "--agents", str(agents), "--seed", str(seed)]), p).sim
        for _ in range(ticks):
            sim.step()
    finally:
        body_batch.market_kernel, body_batch.market_serial = real
    return box["args"]


@pytest.fixture(scope="module")
def kmod():
    from gpu import layout
    layout.init("cpu", default_fp=ti.f64)
    from gpu import k_body_market
    return k_body_market


@pytest.mark.parametrize("seed", [1, 2])
def test_equals_numba(kmod, seed):
    args = capture_args(seed=seed)
    assert len(args[0]) > 0
    expected = body_batch.market_serial(*args)
    assert len(expected) > 0  # seed really has exchange jobs (trades)
    got = kmod.market_batch(*args)
    assert got.shape == expected.shape
    assert got.dtype == expected.dtype
    # planner g**delay became a running product; observed diff is 0.0.
    np.testing.assert_allclose(got, expected, rtol=1e-9, atol=1e-12)


def test_inputs_not_modified(kmod):
    args = capture_args()
    before = [a.copy() if hasattr(a, "copy") else a for a in args]
    kmod.market_batch(*args)
    for a, b in zip(args, before):
        if hasattr(a, "shape"):
            assert (a == b).all()
