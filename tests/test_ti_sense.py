"""Taichi sense kernel (gpu/k_body_sense.py) == numba body_batch.sense_partners_kernel."""
import numpy as np
import pytest

ti = pytest.importorskip("taichi")

import play
from thermobox import body_batch


def capture_args(agents=400, ticks=40, seed=1):
    box = {}
    real = body_batch.sense_partners_kernel, body_batch.sense_partners_serial

    def spy(*args):
        box["args"] = args
        return real[1](*args)

    body_batch.sense_partners_kernel = body_batch.sense_partners_serial = spy
    try:
        p = play.build_parser()
        sim = play.build_game(p.parse_args(["--size", "small", "--agents", str(agents), "--seed", str(seed)]), p).sim
        for _ in range(ticks):
            sim.step()
    finally:
        body_batch.sense_partners_kernel, body_batch.sense_partners_serial = real
    return box["args"]


@pytest.fixture(scope="module")
def kmod():
    from gpu import layout
    layout.init("cpu", default_fp=ti.f64)
    from gpu import k_body_sense
    return k_body_sense


@pytest.mark.parametrize("seed", [1, 2])
def test_equals_numba(kmod, seed):
    args = capture_args(seed=seed)
    assert len(args[0]) > 20
    expected = body_batch.sense_partners_serial(*args)
    assert expected[0][-1] > 0  # seed really has sensed partners
    got = kmod.sense_batch(*args)
    assert len(got) == len(expected)
    for g, e in zip(got, expected):
        assert g.shape == e.shape
        if e.dtype.kind == "f":
            np.testing.assert_allclose(g, e, rtol=1e-12, atol=1e-14)
        else:
            assert (g == e).all()
        assert g.dtype == e.dtype


def test_inputs_not_modified(kmod):
    args = capture_args(agents=100, ticks=10)
    before = [a.copy() if hasattr(a, "copy") else a for a in args]
    kmod.sense_batch(*args)
    for a, b in zip(args, before):
        if hasattr(a, "shape"):
            assert (a == b).all()
