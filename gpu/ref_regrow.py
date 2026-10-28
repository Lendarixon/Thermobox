import numpy as np

def liebig_regrow(stock, cap, limiting, rate, seed_rate):
    stock = np.asarray(stock, dtype=np.float32)
    cap = np.asarray(cap, dtype=np.float32)
    
    # Handle case where cap <= 0 by setting ratio to 0
    ratio = np.clip(stock / cap, 0, 1)
    ratio[np.where(cap <= 0)] = 0
    
    # Extract limiting columns and compute minimum ratio per cell
    limit = np.min(ratio[:, np.array(limiting)], axis=1)
    
    # Compute growth
    growth = rate * stock * (1 - ratio) * limit[:, None]
    growth += seed_rate * cap * (1 - ratio)
    growth[np.where(cap == 0)] = 0  # Ensure growth is 0 when cap == 0
    
    new_stock = stock + growth
    
    return new_stock.astype(np.float32)
