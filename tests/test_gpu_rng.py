import numpy as np
import taichi as ti
from gpu import layout, rng


def test_rng_matches_reference_and_is_uniform():
    layout.init("cpu")
    n = 20000
    out = ti.field(ti.f32, shape=(n,))

    @ti.kernel
    def k(seed: ti.i32, tick: ti.i32):
        for i in range(n):
            out[i] = rng.uniform(seed, tick, i, 3)

    k(12345, 7)
    got = out.to_numpy()
    ref = rng.ref_uniform(12345, 7, np.arange(n), 3)
    assert np.allclose(got, ref)
    assert 0.48 < got.mean() < 0.52 and got.min() >= 0 and got.max() < 1
    hist = np.histogram(got, bins=10, range=(0, 1))[0]
    assert hist.min() > 1700 and hist.max() < 2300
    k(12345, 8)
    assert not np.allclose(out.to_numpy(), got)
