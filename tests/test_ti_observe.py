"""Taichi observe kernel (gpu/k_body_observe.py) == numba body_batch.observe_kernel."""
import numpy as np
import pytest

ti = pytest.importorskip("taichi")

import play
from thermobox import body_batch
from thermobox import body_observe

NAMES = "mk ms mv mc mt src hops bc br ba bn bw bf bt".split()


def capture_args(agents=400, ticks=40, seed=1):
    box = {}
    real = (body_observe.observe_kernel, body_observe.observe_serial)

    def spy(*args):
        box["args"] = args
        return real[1](*args)

    body_observe.observe_kernel = body_observe.observe_serial = spy
    try:
        p = play.build_parser()
        sim = play.build_game(p.parse_args(["--size", "small", "--agents", str(agents), "--seed", str(seed)]), p).sim
        for _ in range(ticks):
            sim.step()
    finally:
        body_observe.observe_kernel, body_observe.observe_serial = real
    return box["args"]


@pytest.fixture(scope="module")
def kmod():
    from gpu import layout
    layout.init("cpu", default_fp=ti.f64)
    from gpu import k_body_observe
    return k_body_observe


@pytest.mark.parametrize("seed", [1, 2])
def test_equals_numba(kmod, seed):
    args = capture_args(seed=seed)
    assert len(args[0]) > 20
    expected = body_observe.observe_serial(*args)
    got = kmod.observe_batch(*args)
    assert len(got) == len(expected)
    for name, g, e in zip(NAMES, got, expected):
        assert g.shape == e.shape, name
        assert g.dtype == e.dtype, name
        if e.dtype.kind == "f":
            np.testing.assert_allclose(g, e, rtol=1e-12, atol=1e-14, err_msg=name)
        else:
            assert (g == e).all(), name


def test_inputs_not_modified(kmod):
    args = capture_args()
    before = [a.copy() if hasattr(a, "copy") else a for a in args]
    kmod.observe_batch(*args)
    for a, b in zip(args, before):
        if hasattr(a, "shape"):
            assert (a == b).all()
