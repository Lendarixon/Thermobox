"""Task set for scripts/qwen_bestof.py: small pure numpy helpers needed as references/tools for the GPU and physics work.
Each task: name, prompt, target path, test (pytest source importing `from cand import ...`)."""
N = 3

TASKS = [
    {
        "name": "counting_sort_by_key",
        "target": "gpu/ref_sort.py",
        "prompt": "Write a python module (numpy only) with function counting_sort_by_key(keys, n_bins) -> (start, order). keys is an int array of shape (N,) with values in [0, n_bins), keys equal to -1 mean 'skip' (not sorted). start has shape (n_bins+1,) with start[b] = index in order where bin b begins (start[n_bins] = number of kept items); order is an int array of the kept item indices sorted by key, STABLE (ties keep ascending index). No python loops over N (use np.bincount, np.cumsum, np.argsort with kind='stable'). Print only the module in one ```python block.",
        "test": """
import numpy as np
from cand import counting_sort_by_key
def test_basic():
    keys = np.array([2, 0, 2, 1, -1, 0, 2])
    start, order = counting_sort_by_key(keys, 3)
    assert list(start) == [0, 2, 3, 6]
    assert list(order) == [1, 5, 3, 0, 2, 6]
def test_random_matches_reference():
    rng = np.random.default_rng(1)
    keys = rng.integers(-1, 17, 5000)
    start, order = counting_sort_by_key(keys, 17)
    kept = np.nonzero(keys >= 0)[0]
    ref = kept[np.argsort(keys[kept], kind='stable')]
    assert (order == ref).all() and start[-1] == len(kept) and start[0] == 0
def test_empty():
    start, order = counting_sort_by_key(np.array([], dtype=int), 4)
    assert list(start) == [0, 0, 0, 0, 0] and len(order) == 0
""",
    },
    {
        "name": "gini_from_histogram",
        "target": "gpu/ref_gini.py",
        "prompt": "Write a python module (numpy only) with function gini_from_histogram(counts, edges) -> float. counts is an array of bin counts (length B), edges the bin edges (length B+1); each bin is represented by its midpoint value weighted by counts. Return the Gini coefficient from the Lorenz curve of the weighted midpoints (0 for an empty histogram, for total zero value, or when all mass is in one bin; approaches 1 when one tiny group owns nearly all value). Print only the module in one ```python block.",
        "test": """
import numpy as np
from cand import gini_from_histogram
def test_equal_values():
    counts = np.array([0, 0, 10, 0]); edges = np.array([0., 1, 2, 3, 4])
    assert abs(gini_from_histogram(counts, edges)) < 1e-9
def test_empty():
    assert gini_from_histogram(np.zeros(4), np.arange(5.0)) == 0.0
def test_one_owner():
    counts = np.array([99, 0, 0, 1]); edges = np.array([0., 1, 2, 3, 100.])
    assert gini_from_histogram(counts, edges) > 0.9
def test_matches_exact_gini_roughly():
    rng = np.random.default_rng(3)
    v = rng.exponential(10, 20000)
    counts, edges = np.histogram(v, bins=200)
    s = np.sort(v); n = len(s)
    exact = (2 * np.sum((np.arange(1, n + 1)) * s) / (n * s.sum())) - (n + 1) / n
    assert abs(gini_from_histogram(counts, edges) - exact) < 0.02
""",
    },
    {
        "name": "online_stats",
        "target": "gpu/ref_stats.py",
        "prompt": "Write a python module (numpy only) with class OnlineStats: __init__(self) with n=0, mean=0.0, m2=0.0; update_batch(self, x) merging a numpy array batch into the running statistics using the parallel Welford/Chan formula (empty batch is a no-op); property var (population variance, 0.0 if n<2... use m2/n for n>=1, 0.0 for n==0) and std; merge(self, other) combining two OnlineStats; as_dict() returning n, mean, var, std. Print only the module in one ```python block.",
        "test": """
import numpy as np
from cand import OnlineStats
def test_matches_numpy():
    rng = np.random.default_rng(0)
    xs = [rng.normal(5, 3, k) for k in (10, 1, 500, 0, 77)]
    s = OnlineStats()
    for x in xs: s.update_batch(x)
    allx = np.concatenate(xs)
    assert s.n == len(allx) and abs(s.mean - allx.mean()) < 1e-9 and abs(s.var - allx.var()) < 1e-9
    assert abs(s.std - allx.std()) < 1e-9
def test_merge():
    rng = np.random.default_rng(1)
    a, b = rng.normal(0, 1, 100), rng.normal(10, 2, 300)
    s1, s2 = OnlineStats(), OnlineStats()
    s1.update_batch(a); s2.update_batch(b); s1.merge(s2)
    allx = np.concatenate([a, b])
    assert abs(s1.mean - allx.mean()) < 1e-9 and abs(s1.var - allx.var()) < 1e-9
    d = s1.as_dict(); assert set(d) >= {'n', 'mean', 'var', 'std'}
def test_empty():
    s = OnlineStats(); s.update_batch(np.array([]))
    assert s.n == 0 and s.var == 0.0
""",
    },
    {
        "name": "free_list_alloc",
        "target": "gpu/ref_freelist.py",
        "prompt": "Write a python module (numpy only) with function allocate_slots(alive, n_requests) -> (slots, n_granted). alive is a boolean array of length N (True = slot occupied). Return the indices of the first n_granted free (False) slots in ascending order, where n_granted = min(n_requests, number of free slots); slots has length n_granted (dtype int64). Also function compact(alive) -> (live_indices, n_alive) returning ascending indices of alive slots and their count. No python loops over N. Print only the module in one ```python block.",
        "test": """
import numpy as np
from cand import allocate_slots, compact
def test_alloc():
    alive = np.array([True, False, True, False, False, True])
    s, n = allocate_slots(alive, 2)
    assert list(s) == [1, 3] and n == 2
    s, n = allocate_slots(alive, 10)
    assert list(s) == [1, 3, 4] and n == 3
    s, n = allocate_slots(np.ones(4, bool), 3)
    assert len(s) == 0 and n == 0
def test_compact():
    alive = np.array([False, True, True, False, True])
    idx, n = compact(alive)
    assert list(idx) == [1, 2, 4] and n == 3
    idx, n = compact(np.zeros(3, bool)); assert n == 0 and len(idx) == 0
def test_zero_requests():
    s, n = allocate_slots(np.zeros(5, bool), 0); assert n == 0 and len(s) == 0
""",
    },
]
