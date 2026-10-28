
import numpy as np
from gpu.oc_counting_sort_by_key import counting_sort_by_key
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
