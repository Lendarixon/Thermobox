import numpy as np

def diffuse4(field, rate):
    field = np.array(field, dtype=np.float64)
    H, W = field.shape
    
    # Create shifts for neighbors (up, down, left, right)
    up = np.roll(field, 1, axis=0)
    down = np.roll(field, -1, axis=0)
    left = np.roll(field, 1, axis=1)
    right = np.roll(field, -1, axis=1)
    
    # Create masks for valid neighbors (avoid edge cases)
    mask_up = np.ones((H, W), dtype=bool)
    mask_up[:1, :] = False
    mask_down = np.ones((H, W), dtype=bool)
    mask_down[-1:, :] = False
    mask_left = np.ones((H, W), dtype=bool)
    mask_left[:, :1] = False
    mask_right = np.ones((H, W), dtype=bool)
    mask_right[:, -1:] = False
    
    # Compute contributions from neighbors
    contribution_up = np.where(mask_up, rate * up / 4, 0)
    contribution_down = np.where(mask_down, rate * down / 4, 0)
    contribution_left = np.where(mask_left, rate * left / 4, 0)
    contribution_right = np.where(mask_right, rate * right / 4, 0)
    
    # Sum neighbor contributions
    neighbor_contributions = contribution_up + contribution_down + contribution_left + contribution_right
    
    # Compute the amount of field value lost to neighbors
    neighbors_count = (np.where(mask_up, 1, 0) + 
                      np.where(mask_down, 1, 0) + 
                      np.where(mask_left, 1, 0) + 
                      np.where(mask_right, 1, 0))
    
    # Update field: subtract loss and add neighbor contributions
    new_field = field - rate * field * (neighbors_count / 4) + neighbor_contributions
    
    # Ensure output dtype matches input
    if field.dtype == np.float32:
        return new_field.astype(np.float32)
    else:
        return new_field.astype(np.float64)
