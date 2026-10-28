"""Inventory helpers on agent arrays (contract-owned, tiny). Items are compound ids; qty float."""
import numpy as np
from .contracts import INV_SLOTS


def total_qty(a, i, cid):
    m = a["inv_cid"][i] == cid
    return float(a["inv_qty"][i][m].sum())


def add(a, i, cid, qty, age=0.0):
    """Add qty of cid to agent i. Returns qty actually stored (0 if no free slot)."""
    if qty <= 0:
        return 0.0
    row = a["inv_cid"][i]
    hit = np.nonzero(row == cid)[0]
    if hit.size:
        s = hit[0]
        q0 = a["inv_qty"][i, s]
        a["inv_age"][i, s] = (a["inv_age"][i, s] * q0 + age * qty) / (q0 + qty)
        a["inv_qty"][i, s] = q0 + qty
        return float(qty)
    free = np.nonzero(row < 0)[0]
    if not free.size:
        return 0.0
    s = free[0]
    a["inv_cid"][i, s] = cid
    a["inv_qty"][i, s] = qty
    a["inv_age"][i, s] = age
    return float(qty)


def remove(a, i, cid, qty):
    """Remove up to qty of cid; returns qty removed."""
    hit = np.nonzero(a["inv_cid"][i] == cid)[0]
    if not hit.size:
        return 0.0
    s = hit[0]
    q = min(qty, float(a["inv_qty"][i, s]))
    a["inv_qty"][i, s] -= q
    if a["inv_qty"][i, s] <= 1e-9:
        a["inv_cid"][i, s] = -1
        a["inv_qty"][i, s] = 0.0
        a["inv_age"][i, s] = 0.0
    return q


def contents(a, i):
    m = a["inv_cid"][i] >= 0
    return {int(c): float(q) for c, q in zip(a["inv_cid"][i][m], a["inv_qty"][i][m])}
