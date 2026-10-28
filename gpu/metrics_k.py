"""GPU metrics reduction kernels and host Lorenz Gini (Card G6).

Reductions are proper @ti.kernel functions closed over st.agents['alive'/'energy'/'age_ticks'].
Computes alive count, energy sum, mean energy, mean age, 64-bin energy histogram over [0, energy_max],
and Gini coefficient from the histogram midpoints.
"""
import numpy as np
import taichi as ti


def gini_from_histogram(counts, edges) -> float:
    """Lorenz on bin midpoints weighted by counts; 0 for empty or one bin; ~1 for one-owner."""
    counts = np.asarray(counts, dtype=np.float64)
    edges = np.asarray(edges, dtype=np.float64)
    if counts.size <= 1 or np.count_nonzero(counts) <= 1:
        return 0.0
    total_w = float(np.sum(counts))
    if total_w <= 0.0:
        return 0.0
    midpoints = 0.5 * (edges[:-1] + edges[1:])
    total_v = float(np.sum(counts * midpoints))
    if total_v <= 0.0:
        return 0.0
    order = np.argsort(midpoints)
    m = midpoints[order]
    w = counts[order]
    p = np.concatenate(([0.0], np.cumsum(w) / total_w))
    L = np.concatenate(([0.0], np.cumsum(w * m) / total_v))
    area = float(np.sum(0.5 * (L[:-1] + L[1:]) * (p[1:] - p[:-1])))
    gini = 1.0 - 2.0 * area
    return float(np.clip(gini, 0.0, 1.0))


class MetricsObj:
    """Metrics runner holding reduction kernels and snapshot method."""

    def __init__(self, st, k_reset, k_reduce, k_hist, n_alive_f, energy_sum_f, age_sum_f, energy_max_f, hist_f):
        self.st = st
        self.k_reset = k_reset
        self.k_reduce = k_reduce
        self.k_hist = k_hist
        self.n_alive_f = n_alive_f
        self.energy_sum_f = energy_sum_f
        self.age_sum_f = age_sum_f
        self.energy_max_f = energy_max_f
        self.hist_f = hist_f

    def snapshot(self, tick=None, **kw) -> dict:
        self.k_reset()
        self.k_reduce()
        ti.sync()

        n_alive = int(self.n_alive_f[None])
        energy_sum = float(self.energy_sum_f[None])
        age_sum = float(self.age_sum_f[None])
        energy_max = float(self.energy_max_f[None])

        if n_alive > 0:
            self.k_hist()
            ti.sync()

        hist = self.hist_f.to_numpy()
        edges = np.linspace(0.0, energy_max, 65, dtype=np.float32)

        energy_mean_alive = float(energy_sum / n_alive) if n_alive > 0 else 0.0
        mean_age_alive = float(age_sum / n_alive) if n_alive > 0 else 0.0
        gini = gini_from_histogram(hist, edges)

        counters_arr = self.st.counters.to_numpy().copy()

        out = {
            "n_alive": n_alive,
            "energy_sum": energy_sum,
            "energy_mean_alive": energy_mean_alive,
            "mean_age_alive": mean_age_alive,
            "energy_max": energy_max,
            "hist": hist,
            "edges": edges,
            "energy_hist": hist,
            "energy_hist_edges": edges,
            "hist_counts": hist,
            "hist_edges": edges,
            "gini_energy": gini,
            "counters": counters_arr,
        }
        if tick is not None:
            out["tick"] = tick
        elif hasattr(self.st, "tick"):
            out["tick"] = int(self.st.tick[None])
        return out


def build(st, cfg=None, **tables) -> MetricsObj:
    """Build GPU metrics reduction object with snapshot() -> dict."""
    alive_f = st.agents["alive"]
    energy_f = st.agents["energy"]
    age_f = st.agents["age_ticks"]
    n_cap = st.n_cap

    n_alive_f = ti.field(ti.i32, shape=())
    energy_sum_f = ti.field(ti.f32, shape=())
    age_sum_f = ti.field(ti.f32, shape=())
    energy_max_f = ti.field(ti.f32, shape=())
    hist_f = ti.field(ti.i32, shape=(64,))

    @ti.kernel
    def k_reset():
        n_alive_f[None] = 0
        energy_sum_f[None] = 0.0
        age_sum_f[None] = 0.0
        energy_max_f[None] = 0.0
        for i in range(64):
            hist_f[i] = 0

    @ti.kernel
    def k_reduce():
        for i in range(n_cap):
            if alive_f[i] != 0:
                ti.atomic_add(n_alive_f[None], 1)
                ti.atomic_add(energy_sum_f[None], energy_f[i])
                ti.atomic_add(age_sum_f[None], ti.cast(age_f[i], ti.f32))
                ti.atomic_max(energy_max_f[None], energy_f[i])

    @ti.kernel
    def k_hist():
        e_max = energy_max_f[None]
        for i in range(n_cap):
            if alive_f[i] != 0:
                val = energy_f[i]
                if e_max > 0.0:
                    u = val / e_max
                    b = ti.cast(ti.floor(u * 64.0), ti.i32)
                    if b < 0:
                        b = 0
                    if b > 63:
                        b = 63
                    ti.atomic_add(hist_f[b], 1)
                else:
                    ti.atomic_add(hist_f[0], 1)

    return MetricsObj(st, k_reset, k_reduce, k_hist, n_alive_f, energy_sum_f, age_sum_f, energy_max_f, hist_f)
