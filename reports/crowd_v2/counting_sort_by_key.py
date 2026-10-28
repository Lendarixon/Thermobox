import numpy as np

def counting_sort_by_key(keys: np.ndarray, n_bins: int) -> tuple:
    """
    Counts and sorts keys by value in [0, n_bins).
    keys: int array of shape (N,) with values in [0, n_bins). -1 means 'skip'.
    Returns:
        start: int array of shape (n_bins+1,) where start[b] is the start index in order for bin b.
        order: int array of kept item indices sorted by key (stable).
    """
    n = len(keys)
    
    # Create a list to store indices for each bin
    # Initialize with -1 (None)
    bin_indices = [[] for _ in range(n_bins)]
    
    # Fill the bins
    for i, key in enumerate(keys):
        if key != -1:
            bin_indices[key].append(i)
    
    # Calculate start indices
    # start[b] = number of kept items in bins 0 to b-1
    # start[0] = 0
    # start[b] = sum(len(bin_indices[k]) for k in range(b))
    
    start = np.zeros(n_bins + 1, dtype=np.int32)
    for b in range(n_bins):
        start[b + 1] = start[b] + len(bin_indices[b])
    
    # Create the sorted order array
    # We need to construct an array where the i-th element is the index of the i-th kept item
    # This is equivalent to concatenating the bin_indices lists in order
    
    order = []
    for b in range(n_bins):
        order.extend(bin_indices[b])
    
    # Convert to numpy array
    order = np.array(order, dtype=np.int32)
    
    return start, order
