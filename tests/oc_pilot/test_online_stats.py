
import numpy as np
from gpu.oc_online_stats import OnlineStats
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
