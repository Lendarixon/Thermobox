import numpy as np

def counting_sort_by_key(keys, n_bins):
    """
    Sort indices by their corresponding key values using counting sort.
    
    Parameters:
    keys (np.ndarray): int array of shape (N,) with values in [0, n_bins)
                    keys equal to -1 mean 'skip' (not sorted)
    n_bins (int): number of bins for sorting
    
    Returns:
    start (np.ndarray): shape (n_bins+1,) with start[b] = index in order where bin b begins
    order (np.ndarray): int array of kept item indices sorted by key, stable (ties keep ascending index)
    """
    # Create a mask for valid keys (not -1)
    valid_mask = keys != -1
    
    # Get the valid keys and indices
    valid_keys = keys[valid_mask]
    valid_indices = np.arange(len(keys))[valid_mask]
    
    # Count the number of valid keys in each bin
    count = np.bincount(valid_keys, minlength=n_bins + 1)
    
    # Compute cumulative sum to get the start positions for each bin
    start = np.cumsum(count)
    
    # The start of the last bin is the total number of kept items
    start = np.concatenate(([0], start[:-1]))
    
    # Create the order array using stable sort
    # We want to sort indices by key, and for ties, keep ascending order
    # Use np.argsort with stable sorting to get the order
    # The valid indices are sorted by their keys (stable)
    order = np.argsort(valid_keys, kind='stable')
    order = valid_indices[order]
    
    # We need to align the order to the original array indices
    # The above order gives us the indices of valid items sorted by key
    
    # But we need to ensure we have the correct start positions
    # The start array should indicate where each bin starts in the final order
    # We already computed start as the cumulative count
    
    # Final output: start and order
    # start has shape (n_bins+1), order has shape (N_kept,)
    return start, order
