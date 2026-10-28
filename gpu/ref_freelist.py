import numpy as np

def allocate_slots(alive, n_requests):
    free_slots = np.where(~alive)[0]
    n_granted = min(n_requests, len(free_slots))
    slots = free_slots[:n_granted]
    return slots.astype(np.int64), n_granted

def compact(alive):
    live_indices = np.where(alive)[0]
    n_alive = len(live_indices)
    return live_indices.astype(np.int64), n_alive
