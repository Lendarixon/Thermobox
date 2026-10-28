import sys, time, numpy as np
import taichi as ti
dev = int(sys.argv[1]) if len(sys.argv) > 1 else -1
ti.init(arch=ti.vulkan, log_level=ti.INFO, **({"device_memory_GB": 1.0}))
n = 1_000_000
a = ti.field(ti.f32, n); b = ti.field(ti.f32, n)
@ti.kernel
def k():
    for i in a: b[i] = a[i] * 2.0 + 1.0
a.from_numpy(np.arange(n, dtype=np.float32)); k(); ti.sync()
t = time.time()
for _ in range(20): k()
ti.sync(); print("ms/iter", (time.time() - t) / 20 * 1000, "ok", float(b.to_numpy()[10]))
