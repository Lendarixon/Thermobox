import numpy as np

def pair_within_groups(group_ids, seed):
    rng = np.random.default_rng(seed)
    n = len(group_ids)
    partner = np.full(n, -1, dtype=int)
    
    # Group inactive agents (group_id == -1) and skip them
    groups = {}
    for i, group_id in enumerate(group_ids):
        if group_id == -1:
            continue
        if group_id not in groups:
            groups[group_id] = []
        groups[group_id].append(i)
    
    for group_id in groups:
        group_members = groups[group_id]
        if len(group_members) == 0:
            continue
        # Shuffle the group members
        shuffled_indices = rng.permutation(group_members)
        # Pair consecutive members
        for i in range(0, len(shuffled_indices), 2):
            if i + 1 < len(shuffled_indices):
                idx1 = shuffled_indices[i]
                idx2 = shuffled_indices[i + 1]
                partner[idx1] = idx2
                partner[idx2] = idx1
    
    return partner
