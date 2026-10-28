import numpy as np


def counting_sort_by_key(keys, n_bins):
    keys = np.asarray(keys)
    if keys.size == 0:
        start = np.zeros(n_bins + 1, dtype=np.int64)
        order = np.zeros(0, dtype=np.int64)
        return start, order
    kept = np.nonzero(keys >= 0)[0]
    kept_keys = keys[kept]
    counts = np.bincount(kept_keys, minlength=n_bins)
    # trim/pad to exactly n_bins (bincount may exceed if n_bins smaller, but spec guarantees range)
    if len(counts) > n_bins:
        counts = counts[:n_bins]
    start = np.empty(n_bins + 1, dtype=np.int64)
    start[0] = 0
    start[1:] = np.cumsum(counts)
    order = kept[np.argsort(kept_keys, kind="stable")]
    return start, order
