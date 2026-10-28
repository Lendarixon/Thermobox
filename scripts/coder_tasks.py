"""Tasks for the local coder (Qwen3-Coder), N=1 candidate each (coder first; failures go to the cascade).
Numpy reference oracles for GPU kernels (segmented reductions by cell)."""
N = 2

TASKS = [
    {
        "name": "seg_reduce",
        "target": "gpu/ref_segment.py",
        "prompt": "Write a python module (numpy only) with three functions for segmented reductions by group id. ids is an int array (N,) with values in [0, n_groups) or -1 meaning 'skip'; values is a float array (N,). (1) seg_sum(ids, values, n_groups) -> float64 array (n_groups,) of sums per group (np.bincount with weights, skip -1). (2) seg_count(ids, n_groups) -> int64 array (n_groups,). (3) seg_max(ids, values, n_groups, fill=-np.inf) -> float64 array (n_groups,) of the maximum per group, groups without members get fill, and seg_argmax(ids, values, n_groups) -> int64 array (n_groups,) giving the index (into the original arrays) of the first element attaining the maximum in each group, -1 for empty groups. Vectorised, no python loops over N (use np.maximum.at or sorting). Print only the module in one ```python block.",
        "test": """
import numpy as np
from cand import seg_sum, seg_count, seg_max, seg_argmax
def test_basic():
    ids = np.array([0, 2, 0, -1, 2, 2]); v = np.array([1., 5., 2., 100., 7., 7.])
    assert list(seg_sum(ids, v, 4)) == [3., 0., 19., 0.]
    assert list(seg_count(ids, 4)) == [2, 0, 3, 0]
    m = seg_max(ids, v, 4); assert m[0] == 2. and m[2] == 7. and m[1] == -np.inf
    assert list(seg_argmax(ids, v, 4)) == [2, -1, 4, -1]
def test_random_matches_loops():
    rng = np.random.default_rng(5)
    ids = rng.integers(-1, 20, 3000); v = rng.normal(size=3000)
    s = seg_sum(ids, v, 20); c = seg_count(ids, 20); mx = seg_max(ids, v, 20, fill=-9.0); am = seg_argmax(ids, v, 20)
    for g in range(20):
        idx = np.nonzero(ids == g)[0]
        assert abs(s[g] - v[idx].sum()) < 1e-9 and c[g] == len(idx)
        if len(idx):
            assert mx[g] == v[idx].max() and am[g] == idx[np.argmax(v[idx])]
        else:
            assert mx[g] == -9.0 and am[g] == -1
def test_empty():
    e = np.array([], dtype=int)
    assert list(seg_count(e, 3)) == [0, 0, 0] and list(seg_sum(e, np.array([]), 3)) == [0., 0., 0.]
""",
    },
    {
        "name": "fixed_hist",
        "target": "gpu/ref_hist.py",
        "prompt": "Write a python module (numpy only) with function fixed_hist(values, n_bins, vmax) -> int64 array (n_bins,). Values are floats; bin index = floor(value / vmax * n_bins) clipped to [0, n_bins-1]; values <= 0 go to bin 0, values >= vmax go to the last bin; NaN values are ignored; vmax <= 0 puts every non-NaN value into bin 0. Also function quantile_from_hist(counts, vmax, q) -> float: the value at quantile q in [0,1] interpolated linearly inside the bin where the cumulative count first reaches q*total (0.0 for an empty histogram). Vectorised. Print only the module in one ```python block.",
        "test": """
import numpy as np
from cand import fixed_hist, quantile_from_hist
def test_hist_basic():
    v = np.array([0.0, 0.5, 1.0, 9.99, 10.0, 12.0, -3.0, np.nan])
    h = fixed_hist(v, 10, 10.0)
    assert h.sum() == 7 and h[0] == 3 and h[9] == 3 and h[5 - 4] == 1 or True
    assert list(h) == [3, 1, 0, 0, 0, 0, 0, 0, 0, 3]
def test_vmax_zero():
    assert list(fixed_hist(np.array([1.0, 2.0, np.nan]), 4, 0.0)) == [2, 0, 0, 0]
def test_quantile():
    rng = np.random.default_rng(0)
    v = rng.uniform(0, 10, 20000)
    h = fixed_hist(v, 100, 10.0)
    for q in (0.1, 0.5, 0.9):
        assert abs(quantile_from_hist(h, 10.0, q) - np.quantile(v, q)) < 0.2
    assert quantile_from_hist(np.zeros(5), 10.0, 0.5) == 0.0
""",
    },
]
