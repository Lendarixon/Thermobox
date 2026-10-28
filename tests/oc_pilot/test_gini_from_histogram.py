
import numpy as np
from gpu.oc_gini_from_histogram import gini_from_histogram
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
