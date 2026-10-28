import numpy as np

def allocate_slots(alive: np.ndarray, n_requests: int) -> tuple[np.ndarray, int]:
    free_indices = np.where(~alive)[0]
    n_free = len(free_indices)
    n_granted = min(n_requests, n_free)
    slots = free_indices[:n_granted]
    return slots, n_granted

def compact(alive: np.ndarray) -> tuple[np.ndarray, int]:
    live_indices = np.where(alive)[0]
    return live_indices, len(live_indices)
