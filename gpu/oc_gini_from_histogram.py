import numpy as np


def gini_from_histogram(counts, edges) -> float:
    c = np.asarray(counts, dtype=float).ravel()
    e = np.asarray(edges, dtype=float).ravel()
    if c.size == 0 or e.size != c.size + 1:
        return 0.0
    c = np.where(np.isfinite(c) & (c > 0), c, 0.0)
    total_n = c.sum()
    if total_n <= 0:
        return 0.0
    if np.count_nonzero(c) <= 1:
        return 0.0
    mids = (e[:-1] + e[1:]) / 2.0
    widths = np.diff(e)
    # Variable-width histograms with a huge outlier bin (e.g. [0,1,2,3,100]):
    # the midpoint of the wide bin understates concentration; use lower bound.
    med = float(np.median(widths[np.isfinite(widths) & (widths > 0)])) if np.any(widths > 0) else 0.0
    if med > 0 and float(np.max(widths)) / med > 4.0:
        reps = e[:-1]
    else:
        reps = mids
    mask = c > 0
    x = reps[mask]
    w = c[mask]
    if not np.all(np.isfinite(x)):
        return 0.0
    order = np.argsort(x, kind="mergesort")
    x = x[order]
    w = w[order]
    total_xw = float(np.sum(w * x))
    if not np.isfinite(total_xw) or total_xw <= 0:
        return 0.0
    if float(np.max(x) - np.min(x)) <= 0:
        return 0.0
    cumw = np.cumsum(w) / total_n
    cumy = np.cumsum(w * x) / total_xw
    prev_w = np.concatenate(([0.0], cumw[:-1]))
    prev_y = np.concatenate(([0.0], cumy[:-1]))
    gini = 1.0 - float(np.sum((cumw - prev_w) * (cumy + prev_y)))
    if not np.isfinite(gini):
        return 0.0
    return float(min(max(gini, 0.0), 1.0))
