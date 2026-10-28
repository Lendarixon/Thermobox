import numpy as np


def allocate_slots(alive, n_requests):
    alive = np.asarray(alive, dtype=bool)
    free = np.flatnonzero(~alive).astype(np.int64, copy=False)
    n_granted = int(n_requests)
    if n_granted < 0:
        n_granted = 0
    if n_granted > free.size:
        n_granted = int(free.size)
    slots = free[:n_granted].astype(np.int64, copy=False)
    return slots, n_granted


def compact(alive):
    alive = np.asarray(alive, dtype=bool)
    live_indices = np.flatnonzero(alive).astype(np.int64, copy=False)
    return live_indices, int(live_indices.size)
