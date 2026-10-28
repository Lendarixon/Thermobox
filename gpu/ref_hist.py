import numpy as np

def fixed_hist(values, n_bins, vmax):
    values = np.asarray(values)
    counts = np.zeros(n_bins, dtype=np.int64)
    mask = np.isfinite(values)
    if not np.any(mask):
        return counts
    valid_values = values[mask]
    if vmax <= 0:
        counts[0] += len(valid_values)
        return counts
    bins = np.clip(np.floor(valid_values / vmax * n_bins).astype(np.int64), 0, n_bins-1)
    np.add.at(counts, bins, 1)
    return counts

def quantile_from_hist(counts, vmax, q):
    total = np.sum(counts)
    if total == 0:
        return 0.0
    cumulative = np.cumsum(counts)
    target = q * total
    idx = np.searchsorted(cumulative, target, side='left')
    if idx >= len(counts):
        return vmax
    if idx == 0:
        return 0.0
    prev_count = cumulative[idx-1]
    bin_width = vmax / len(counts)
    return (idx + (target - prev_count) / counts[idx]) * bin_width
