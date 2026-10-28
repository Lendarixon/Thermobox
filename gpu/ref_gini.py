import numpy as np

def gini_from_histogram(counts, edges):
    """
    Compute the Gini coefficient from a histogram using the weighted midpoints.
    
    Parameters:
    counts (np.ndarray): Array of bin counts, length B
    edges (np.ndarray): Array of bin edges, length B+1
    
    Returns:
    float: The Gini coefficient (0 to 1)
    """
    # Handle empty histogram or zero total mass
    total_mass = np.sum(counts)
    if total_mass == 0:
        return 0.0
    
    # Compute bin midpoints
    bin_centers = (edges[:-1] + edges[1:]) / 2.0
    
    # Compute weighted midpoints (counts * midpoint)
    weighted_midpoints = counts * bin_centers
    
    # Compute cumulative distribution of weighted midpoints
    cumulative_mass = np.cumsum(counts)
    cumulative_weighted = np.cumsum(weighted_midpoints)
    
    # Compute the Lorenz curve
    # The Lorenz curve is the cumulative proportion of weighted midpoints
    cumulative_fraction = cumulative_weighted / np.sum(weighted_midpoints)
    cumulative_mass_fraction = cumulative_mass / total_mass
    
    # Compute the Gini coefficient from the Lorenz curve
    # Gini = 1 - 2 * integral of Lorenz curve
    # We use discrete approximation with trapezoidal rule
    n = len(cumulative_mass_fraction)
    if n <= 1:
        return 0.0
    
    # Use trapezoidal rule to approximate the integral of the Lorenz curve
    # The integral is sum of (x_i - x_{i-1}) * (y_i + y_{i-1}) / 2
    dx = np.diff(cumulative_mass_fraction)
    dy = np.diff(cumulative_fraction)
    
    # Trapezoidal rule for integral of Lorenz curve
    integral = np.sum(dx * (cumulative_fraction[1:] + cumulative_fraction[:-1]) / 2.0)
    
    # Gini coefficient = 1 - 2 * integral
    gini = 1.0 - 2.0 * integral
    
    return gini
