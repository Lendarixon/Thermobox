"""Taichi candidate kernel (gpu/k_body_candidate.py) == numba body_batch.candidate_kernel."""
import numpy as np
import pytest

ti = pytest.importorskip("taichi")

import play
from thermobox import body_batch


def capture_args(agents=400, ticks=40, seed=1):
    box = {}
    real = body_batch.candidate_kernel, body_batch.candidate_serial

    def spy(*args):
        box["args"] = args
        return real[1](*args)

    body_batch.candidate_kernel = body_batch.candidate_serial = spy
    try:
        p = play.build_parser()
        sim = play.build_game(p.parse_args(["--size", "small", "--agents", str(agents), "--seed", str(seed)]), p).sim
        for _ in range(ticks):
            sim.step()
    finally:
        body_batch.candidate_kernel, body_batch.candidate_serial = real
    return box["args"]


@pytest.fixture(scope="module")
def kmod():
    from gpu import layout
    layout.init("cpu", default_fp=ti.f64)
    from gpu import k_body_candidate
    return k_body_candidate


@pytest.mark.parametrize("seed", [1, 2])
def test_equals_numba(kmod, seed):
    args = capture_args(seed=seed)
    assert len(args[0]) > 20
    expected = body_batch.candidate_serial(*args)
    got = kmod.candidate_batch(*args)
    assert len(got) == len(expected)
    names = "means sigmas ai aq nc has_trade".split()
    for name, g, e in zip(names, got, expected):
        assert g.shape == e.shape, name
        assert g.dtype == e.dtype, name
        if e.dtype.kind == "f":
            if name == "means":
                # gamma**k / g**delay became running products in the planner
                # and move-discount paths; observed diff is ~6e-14.
                np.testing.assert_allclose(g, e, rtol=1e-9, atol=1e-12, err_msg=name)
            else:
                np.testing.assert_allclose(g, e, rtol=1e-12, atol=1e-14, err_msg=name)
        else:
            assert (g == e).all(), name


def test_inputs_not_modified(kmod):
    args = capture_args(agents=100, ticks=10)
    before = [a.copy() if hasattr(a, "copy") else a for a in args]
    kmod.candidate_batch(*args)
    for a, b in zip(args, before):
        if hasattr(a, "shape"):
            assert (a == b).all()
