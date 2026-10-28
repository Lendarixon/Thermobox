import numpy as np
import taichi as ti
from gpu import layout

def test_from_numpy_slice():
    layout.init("cpu")
    f = ti.field(ti.f32, shape=(10,))
    arr = np.zeros((10, 10), dtype=np.float32)
    arr[:, 1] = 3.5
    f.from_numpy(arr[:, 1])
    assert f[0] == 3.5
