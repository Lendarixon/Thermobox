"""Formation-mode energy helpers: signed formation energy H as the single state function.

Legacy mode keeps the exergy (max(0,-H)) convention. Formation mode uses
signed H everywhere; this module provides the shared arithmetic so every
transformation pays/returns energy through one path.
"""
from __future__ import annotations


def required_work(dH: float, barrier: float) -> float:
    """Nonnegative work required per full extent (conservative for both signs)."""
    try:
        return max(float(dH), float(barrier), 0.0)
    except Exception:
        return 0.0


def signed_store_H(chem, pairs) -> float:
    """Sum of quantity * formation_energy over (cid, qty) pairs."""
    total = 0.0
    for cid, qty in pairs:
        try:
            total += float(chem.formation_energy(int(cid))) * float(qty)
        except Exception:
            continue
    return float(total)


def chem_H_total(chem, stores) -> float:
    """stores: iterable of (cids_array, qty_array) pairs. Signed H total."""
    import numpy as np
    total = 0.0
    try:
        masses_H = None
        H = np.array([float(chem.formation_energy(c)) for c in range(chem.n_compounds)],
                     dtype=np.float64)
    except Exception:
        return signed_store_H(chem, [])
    for cids, qty in stores:
        try:
            c = np.asarray(cids)
            q = np.asarray(qty, dtype=np.float64)
            valid = (c >= 0)
            if not np.any(valid):
                continue
            total += float((H[np.maximum(c[valid], 0)] * q[valid]).sum(dtype=np.float64))
        except Exception:
            continue
    return float(total)
