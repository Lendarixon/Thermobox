import numpy as np

def seg_sum(ids, values, n_groups):
    valid = ids != -1
    ids_valid = ids[valid]
    values_valid = values[valid]
    sums = np.bincount(ids_valid, weights=values_valid, minlength=n_groups)
    return sums.astype(np.float64)

def seg_count(ids, n_groups):
    valid = ids != -1
    ids_valid = ids[valid]
    counts = np.bincount(ids_valid, minlength=n_groups)
    return counts.astype(np.int64)

def seg_max(ids, values, n_groups, fill=-np.inf):
    valid = ids != -1
    ids_valid = ids[valid]
    values_valid = values[valid]
    out = np.full(n_groups, fill, dtype=float)
    np.maximum.at(out, ids_valid, values_valid)
    return out

def seg_argmax(ids, values, n_groups):
    valid = ids != -1
    ids_valid = ids[valid]
    values_valid = values[valid]
    indices_valid = np.arange(len(ids))[valid]
    max_per_group = np.full(n_groups, -np.inf, dtype=float)
    np.maximum.at(max_per_group, ids_valid, values_valid)
    mask_max = (values_valid == max_per_group[ids_valid])
    candidate_indices = np.where(mask_max, indices_valid, np.inf)
    min_idx = np.full(n_groups, np.inf, dtype=float)
    np.minimum.at(min_idx, ids_valid[mask_max], candidate_indices[mask_max])
    argmax = np.where(min_idx == np.inf, -1, min_idx.astype(int))
    return argmax
