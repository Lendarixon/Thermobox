
import numpy as np
from gpu.oc_free_list_alloc import allocate_slots, compact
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
