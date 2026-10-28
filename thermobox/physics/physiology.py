"""Physiology parameter mappings from genome bytes and convex metabolic trade-offs.

Maps uint8[N, 16] genomes to physical parameters with documented ranges.
Each physiological improvement convexly raises basal metabolic decay (maintenance cost).
"""
from __future__ import annotations

import numpy as np

from thermobox.contracts import (
    N_GENES,
    G_ASSIM,
    G_PERCEPT,
    G_FECUND,
    G_METAB,
    G_SPEED,
    G_TOXRES,
    G_CARRY,
    G_LONGEV,
)

# Documented physiological parameter ranges (lo, hi):
# - enzyme_eff: [0.5, 2.0] - catalytic efficiency of metabolic enzymes
# - T_opt: [0.8, 1.2] - optimal temperature, about the ambient reduced scale T=1
# - T_width: [0.2, 0.6] - Gaussian performance width, NOT a lethal threshold
# - repair_eff: [0.1, 0.9] - efficiency of structural/damage repair mechanisms
# - assim_eff: [0.3, 0.95] - assimilation efficiency of ingested matter/fuel
# - surface_k: [0.5, 2.0] - surface heat exchange coefficient with environment
# - fuel_capacity_per_mass: [0.5, 3.0] - max fuel energy store per unit structural mass
# - fecundity: [0.5, 2.0] - reproductive investment / rate factor
PHYSIOLOGY_RANGES: dict[str, tuple[float, float]] = {
    "enzyme_eff": (0.5, 2.0),
    "T_opt": (0.8, 1.2),
    "T_width": (0.2, 0.6),
    "repair_eff": (0.1, 0.9),
    "assim_eff": (0.3, 0.95),
    "surface_k": (0.5, 2.0),
    "fuel_capacity_per_mass": (0.5, 3.0),
    "fecundity": (0.5, 2.0),
}

# Trade-off weights for convex basal decay scaling of improvements
_IMPROVEMENT_WEIGHTS: dict[str, float] = {
    "enzyme_eff": 0.35,
    "repair_eff": 0.30,
    "assim_eff": 0.25,
    "fuel_capacity_per_mass": 0.20,
    "fecundity": 0.25,
    "T_width": 0.20,
    "surface_k": 0.15,
}


def physiology(genome: np.ndarray) -> dict[str, np.ndarray]:
    """Map uint8 genome bytes [N, 16] to physical parameters with documented ranges.

    Parameters
    ----------
    genome : np.ndarray
        Array of shape [N, 16] (or [16,]) with uint8 gene values (0..255).

    Returns
    -------
    dict[str, np.ndarray]
        Dictionary mapping parameter names to float32 arrays of shape [N]:
        - enzyme_eff: from G_ASSIM / G_METAB mix in [0.5, 2.0].
        - T_opt: from G_TOXRES / G_LONGEV mix in [0.8, 1.2].
        - T_width: from G_TOXRES / G_LONGEV mix in [0.2, 0.6].
        - repair_eff: from G_LONGEV in [0.1, 0.9].
        - assim_eff: from G_ASSIM in [0.3, 0.95].
        - surface_k: from G_SPEED / G_PERCEPT mix in [0.5, 2.0].
        - fuel_capacity_per_mass: from G_CARRY in [0.5, 3.0].
        - fecundity: from G_FECUND in [0.5, 2.0].
    """
    g = np.asarray(genome, dtype=np.uint8)
    was_1d = (g.ndim == 1)
    if was_1d:
        g = g.reshape(1, -1)
    if g.ndim != 2 or g.shape[1] != N_GENES:
        raise ValueError(f"genome must have shape [N, {N_GENES}], got {g.shape}")

    # Normalize gene bytes to [0.0, 1.0] float32
    u_assim = g[:, G_ASSIM].astype(np.float32) / 255.0
    u_percept = g[:, G_PERCEPT].astype(np.float32) / 255.0
    u_fecund = g[:, G_FECUND].astype(np.float32) / 255.0
    u_metab = g[:, G_METAB].astype(np.float32) / 255.0
    u_speed = g[:, G_SPEED].astype(np.float32) / 255.0
    u_toxres = g[:, G_TOXRES].astype(np.float32) / 255.0
    u_carry = g[:, G_CARRY].astype(np.float32) / 255.0
    u_longev = g[:, G_LONGEV].astype(np.float32) / 255.0

    # 1. enzyme_eff from G_ASSIM / G_METAB mix in [0.5, 2.0]
    mix_enz = 0.5 * u_assim + 0.5 * u_metab
    enzyme_eff = 0.5 + 1.5 * mix_enz

    # 2. T_opt and T_width: spare combination of G_TOXRES and G_LONGEV
    # T_opt in [0.8, 1.2], centered at 1.0 in reduced thermal units
    mix_opt = 0.5 * u_toxres + 0.5 * (1.0 - u_longev)
    T_opt = 0.8 + 0.4 * mix_opt

    # T_width in [0.2, 0.6], thermal niche tolerance width
    mix_width = 0.5 * u_toxres + 0.5 * u_longev
    T_width = 0.2 + 0.4 * mix_width

    # 3. repair_eff from G_LONGEV in [0.1, 0.9]
    repair_eff = 0.1 + 0.8 * u_longev

    # 4. assim_eff from G_ASSIM in [0.3, 0.95]
    assim_eff = 0.3 + 0.65 * u_assim

    # 5. surface_k from G_SPEED / G_PERCEPT mix in [0.5, 2.0]
    mix_surf = 0.6 * u_speed + 0.4 * u_percept
    surface_k = 0.5 + 1.5 * mix_surf

    # 6. fuel_capacity_per_mass from G_CARRY in [0.5, 3.0]
    fuel_capacity_per_mass = 0.5 + 2.5 * u_carry

    # 7. fecundity from G_FECUND in [0.5, 2.0]
    fecundity = 0.5 + 1.5 * u_fecund

    res = {
        "enzyme_eff": np.asarray(enzyme_eff, dtype=np.float32),
        "T_opt": np.asarray(T_opt, dtype=np.float32),
        "T_width": np.asarray(T_width, dtype=np.float32),
        "repair_eff": np.asarray(repair_eff, dtype=np.float32),
        "assim_eff": np.asarray(assim_eff, dtype=np.float32),
        "surface_k": np.asarray(surface_k, dtype=np.float32),
        "fuel_capacity_per_mass": np.asarray(fuel_capacity_per_mass, dtype=np.float32),
        "fecundity": np.asarray(fecundity, dtype=np.float32),
    }
    return res


def basal_cost_factor(physio: dict[str, np.ndarray | float]) -> np.ndarray:
    """Compute convex basal decay multiplier from physiological parameters.

    Every physiological improvement increases the maintenance cost (structural
    entropy / basal decay rate) convexly:
        cost = 1.0 + sum(weight_i * (0.5 * u_i + 0.5 * u_i^2))
    where u_i is normalized improvement in [0, 1].

    Parameters
    ----------
    physio : dict
        Dictionary of physiological parameters.

    Returns
    -------
    np.ndarray
        float32 array (or scalar) >= 1.0 representing the basal decay multiplier.
    """
    cost = 1.0
    for key, weight in _IMPROVEMENT_WEIGHTS.items():
        if key not in physio:
            continue
        lo, hi = PHYSIOLOGY_RANGES[key]
        val = np.asarray(physio[key], dtype=np.float32)
        u = np.clip((val - lo) / (hi - lo), 0.0, None)
        cost = cost + weight * (0.5 * u + 0.5 * (u ** 2))

    return np.asarray(cost, dtype=np.float32)
