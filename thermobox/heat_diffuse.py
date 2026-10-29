"""2D heat diffusion on a grid with 4-neighbour edges.

Energy formulation: E = C * T. Per-edge flux F_ij = k_edge * (T_i - T_j) * dt
is subtracted from cell i and added to cell j, so sum(C * T) is conserved
exactly (up to floating-point rounding). Then T_new = E_new / C.

Stability bound (explicit scheme): dt * k_edge * 4 / min(C) <= 1.
"""

from __future__ import annotations

import numpy as np
import numpy.typing as npt


def stability_limit(C: npt.NDArray[np.float64], k_edge: float) -> float:
    """Return the largest stable dt: min(C) / (4 * k_edge)."""
    C = np.asarray(C, dtype=np.float64)
    k = float(k_edge)
    if k <= 0.0:
        return float("inf")
    return float(np.min(C) / (4.0 * k))


def step(
    T: npt.NDArray[np.float64],
    C: npt.NDArray[np.float64],
    k_edge: float,
    dt: float,
) -> npt.NDArray[np.float64]:
    """Advance temperatures one explicit diffusion step.

    Args:
        T: (H, W) temperature grid.
        C: (H, W) positive heat capacities, same shape as T.
        k_edge: scalar edge conductivity (>= 0).
        dt: time step (> 0); must satisfy dt * k_edge * 4 / min(C) <= 1.

    Returns:
        New (H, W) temperature grid (fresh array).

    Raises:
        ValueError: on shape mismatch, non-positive C, negative k_edge,
            non-positive dt, or dt above the stability bound.
    """
    T = np.asarray(T, dtype=np.float64)
    C = np.asarray(C, dtype=np.float64)
    k = float(k_edge)
    dt = float(dt)
    if T.ndim != 2 or C.ndim != 2 or T.shape != C.shape:
        raise ValueError("T and C must be 2D arrays of the same shape")
    if not np.all(np.isfinite(T)) or not np.all(np.isfinite(C)):
        raise ValueError("T and C must be finite")
    if np.min(C) <= 0.0:
        raise ValueError("C must be strictly positive")
    if k < 0.0:
        raise ValueError("k_edge must be non-negative")
    if not np.isfinite(dt) or dt <= 0.0:
        raise ValueError("dt must be positive")
    if k > 0.0 and dt * k * 4.0 / float(np.min(C)) > 1.0:
        raise ValueError(
            "dt above stability bound: dt * k_edge * 4 / min(C) <= 1 required"
        )
    E = C * T
    dE = np.zeros_like(E)
    # Horizontal edges: (i, j) <-> (i, j+1).
    Fh = k * (T[:, :-1] - T[:, 1:]) * dt
    dE[:, :-1] -= Fh
    dE[:, 1:] += Fh
    # Vertical edges: (i, j) <-> (i+1, j).
    Fv = k * (T[:-1, :] - T[1:, :]) * dt
    dE[:-1, :] -= Fv
    dE[1:, :] += Fv
    return (E + dE) / C
