"""Damage accumulation, ageing, and health mechanics.

Implements physics-first wear and ageing without conventional Weibull constants.
Damage accumulates from:
1. Thermal stress: quadratic in distance of T_body from T_opt in units of T_width.
2. Toxic load: direct damage from chemical toxins.
3. Baseline metabolic wear: side-reactions proportional to metabolic rate.

Active repair consumes energy and reduces damage with diminishing efficiency
as damage increases (irreversible senescence). Structural integrity and functional
health derive smoothly from accumulated damage and structural matter.
Death hazard rises steeply with damage, naturally emerging as finite lifespan.
"""
from __future__ import annotations

from typing import NamedTuple
import numpy as np

# Rate and scaling constants in reduced units
K_THERMAL: float = 0.05      # Thermal stress damage rate coefficient
K_TOXIC: float = 0.10        # Toxin damage rate coefficient
K_BASELINE: float = 0.005    # Baseline metabolic side-reaction rate coefficient
K_REPAIR: float = 0.004      # Maximum repair capacity per unit energy
D_IRREVERSIBLE: float = 5.0  # Damage scale where repair efficiency diminishes
D_INTEGRITY: float = 2.5     # Damage scale where integrity falls to 0.5
D_DEATH: float = 3.0         # Characteristic damage scale for death hazard
HAZARD_SCALE: float = 0.05   # Baseline hazard scale coefficient


class DamageResult(NamedTuple):
    """Result of damage accumulation step."""
    damage: np.ndarray | float
    repair_cost: np.ndarray | float
    heat: np.ndarray | float


def _align_arg(val, idx, n_rows: int, n_total: int, default: float = 0.0) -> np.ndarray:
    """Align input argument (scalar, full array, or sliced array) to n_rows."""
    if val is None:
        return np.full(n_rows, default, dtype=np.float32)
    arr = np.asarray(val, dtype=np.float32)
    if arr.ndim == 0:
        return np.full(n_rows, float(arr), dtype=np.float32)
    if arr.shape[0] == n_total and idx is not None:
        return arr[idx]
    if arr.shape[0] == n_rows:
        return arr
    return np.broadcast_to(arr, (n_rows,)).astype(np.float32)


def accumulate(
    damage: float | np.ndarray,
    rows: int | list[int] | np.ndarray | slice | None,
    dt: float,
    T_body: float | np.ndarray,
    T_opt: float | np.ndarray,
    T_width: float | np.ndarray,
    toxic_load: float | np.ndarray,
    metabolic_rate: float | np.ndarray,
    repair_eff: float | np.ndarray,
    available_energy: float | np.ndarray | None = None,
) -> DamageResult:
    """Accumulate damage from thermal stress, toxins, and metabolic wear, then apply repair.

    Parameters:
        damage: Current accumulated damage array (N,) or scalar float >= 0.
        rows: Agent indices being updated, or None for all rows.
        dt: Time step duration.
        T_body: Body temperature(s).
        T_opt: Optimal physiological temperature(s).
        T_width: Thermal niche width(s).
        toxic_load: Toxic load exposure(s).
        metabolic_rate: Metabolic energy consumption rate(s).
        repair_eff: Active repair efficiency fraction in [0, 1].
        available_energy: Optional energy budget for repair (defaults to metabolic_rate * dt).

    Returns:
        DamageResult(damage, repair_cost, heat) where:
            damage: Updated damage array (modified in-place if ndarray).
            repair_cost: Energy consumed by repair for the updated rows.
            heat: Heat dissipated by repair work into the cell.
    """
    is_scalar = np.isscalar(damage) or (isinstance(damage, np.ndarray) and damage.ndim == 0)

    if is_scalar:
        d_arr = np.array([float(damage)], dtype=np.float32)
        idx = slice(None)
        n_rows = 1
        n_total = 1
    else:
        d_arr = damage
        n_total = len(d_arr)
        if rows is None:
            idx = slice(None)
            n_rows = n_total
        elif isinstance(rows, (int, np.integer)):
            idx = np.array([rows], dtype=np.intp)
            n_rows = 1
        elif isinstance(rows, slice):
            idx = rows
            # Determine length of slice
            n_rows = len(d_arr[idx])
        else:
            arr_idx = np.asarray(rows)
            if arr_idx.dtype == np.bool_:
                idx = np.flatnonzero(arr_idx)
            else:
                idx = arr_idx.astype(np.intp)
            n_rows = len(idx)

    if n_rows == 0:
        empty = np.zeros(0, dtype=np.float32)
        return DamageResult(d_arr, empty, empty)

    if float(dt) <= 0.0:
        zeros = np.zeros(n_rows, dtype=np.float32)
        unchanged = float(d_arr[0]) if is_scalar else d_arr
        return DamageResult(unchanged, zeros[0].item() if is_scalar else zeros,
                            zeros[0].item() if is_scalar else zeros.copy())

    # Extract current damage for selected rows
    cur_d = np.maximum(0.0, d_arr[idx].astype(np.float32))

    # Align arguments
    t_b = _align_arg(T_body, idx, n_rows, n_total, default=1.0)
    t_o = _align_arg(T_opt, idx, n_rows, n_total, default=1.0)
    t_w = np.maximum(1e-4, _align_arg(T_width, idx, n_rows, n_total, default=1.0))
    tox = np.maximum(0.0, _align_arg(toxic_load, idx, n_rows, n_total, default=0.0))
    meta = np.maximum(0.0, _align_arg(metabolic_rate, idx, n_rows, n_total, default=1.0))
    eff = np.clip(_align_arg(repair_eff, idx, n_rows, n_total, default=0.0), 0.0, 1.0)

    dt_f = max(0.0, float(dt))

    # Influx: thermal stress (distance of T_body from T_opt in units of T_width, quadratic)
    thermal_dist = (t_b - t_o) / t_w
    thermal_stress = thermal_dist ** 2
    d_thermal = K_THERMAL * thermal_stress * dt_f

    # Influx: toxic load
    d_toxic = K_TOXIC * tox * dt_f

    # Influx: small baseline proportional to metabolic_rate (side-reactions)
    d_baseline = K_BASELINE * meta * dt_f

    # Gross damage before repair
    d_gross = cur_d + d_thermal + d_toxic + d_baseline

    # Available energy for repair
    if available_energy is None:
        avail_e = meta * dt_f
    else:
        avail_e = np.maximum(0.0, _align_arg(available_energy, idx, n_rows, n_total, default=0.0))

    # Repair: fraction repair_eff * (available energy)
    repair_budget = eff * avail_e

    # Diminishing efficiency when damage is high (irreversibility)
    diminishing = 1.0 / (1.0 + (d_gross / D_IRREVERSIBLE) ** 2)

    # Nominal damage reduction capacity
    nominal_repair = repair_budget * K_REPAIR * diminishing

    # Actual repair capped by gross damage (cannot repair non-existent damage)
    actual_repair = np.minimum(nominal_repair, d_gross)

    # Net damage after repair
    d_new = np.maximum(0.0, d_gross - actual_repair).astype(np.float32)

    # Energy cost of repair: proportional to actual repair effort performed
    # If nominal_repair > 0, cost scales with the fraction of potential repair achieved
    valid_repair = nominal_repair > 1e-12
    repair_cost = np.zeros(n_rows, dtype=np.float32)
    repair_cost[valid_repair] = (repair_budget[valid_repair] * (actual_repair[valid_repair] / nominal_repair[valid_repair])).astype(np.float32)

    # Heat dissipated from repair work (energy conservation)
    heat = repair_cost.copy()

    # Update damage array in-place if ndarray
    if isinstance(damage, np.ndarray) and not is_scalar:
        damage[idx] = d_new
        return DamageResult(damage, repair_cost, heat)
    elif is_scalar:
        return DamageResult(float(d_new[0]), float(repair_cost[0]), float(heat[0]))
    else:
        d_arr[idx] = d_new
        return DamageResult(d_arr, repair_cost, heat)


def integrity_from_damage(damage: float | np.ndarray) -> float | np.ndarray:
    """Smooth mapping from damage >= 0 to structural integrity in (0, 1].

    Integrity is 1.0 at zero damage and smoothly decreases as damage accumulates,
    approaching 0 asymptotically.
    """
    is_scalar = np.isscalar(damage) or (isinstance(damage, np.ndarray) and damage.ndim == 0)
    d = np.maximum(0.0, np.asarray(damage, dtype=np.float32))

    # Smooth rational response with zero derivative at d=0
    integ = 1.0 / (1.0 + (d / D_INTEGRITY) ** 2)
    integ = np.clip(integ, 0.0, 1.0).astype(np.float32)

    return float(integ) if is_scalar else integ


def death_probability(damage: float | np.ndarray, dt: float = 1.0) -> float | np.ndarray:
    """Per-step death probability derived from damage-dependent hazard rate.

    Hazard rises steeply (cubic) with damage. Over time dt,
    P(death) = 1 - exp(-hazard * dt) in [0, 1].
    """
    is_scalar = np.isscalar(damage) or (isinstance(damage, np.ndarray) and damage.ndim == 0)
    d = np.maximum(0.0, np.asarray(damage, dtype=np.float32))
    dt_val = max(0.0, float(dt))

    # Hazard rate rises steeply with accumulated damage
    hazard = HAZARD_SCALE * ((d / D_DEATH) ** 3)

    # P(death) = 1 - exp(-hazard * dt)
    h_dt = np.clip(hazard * dt_val, 0.0, 60.0)
    prob = -np.expm1(-h_dt)
    prob = np.clip(prob, 0.0, 1.0).astype(np.float32)

    return float(prob) if is_scalar else prob


def health(damage: float | np.ndarray, integrity: float | np.ndarray) -> float | np.ndarray:
    """Composite health in [0, 1] from accumulated damage and structural integrity.

    Integrity represents structural intactness (e.g. from starvation/catabolism),
    while damage represents molecular wear, toxins, and thermal distress.
    Both must be favorable for high health.
    """
    is_scalar = (np.isscalar(damage) or (isinstance(damage, np.ndarray) and damage.ndim == 0)) and \
                (np.isscalar(integrity) or (isinstance(integrity, np.ndarray) and integrity.ndim == 0))
    d = np.maximum(0.0, np.asarray(damage, dtype=np.float32))
    integ = np.clip(np.asarray(integrity, dtype=np.float32), 0.0, 1.0)

    # Damage degrades functional health smoothly
    d_factor = integrity_from_damage(d)
    h = integ * d_factor
    h = np.clip(h, 0.0, 1.0).astype(np.float32)

    return float(h) if is_scalar else h


def draw_deaths(
    death_prob: float | np.ndarray,
    rng: np.random.Generator | None = None,
) -> bool | np.ndarray:
    """Stochastically evaluate death draws given death probabilities.

    Uses the provided numpy Generator for strict determinism.
    """
    if rng is None:
        raise ValueError("draw_deaths requires an explicit seeded Generator")
    is_scalar = np.isscalar(death_prob) or (isinstance(death_prob, np.ndarray) and death_prob.ndim == 0)
    p = np.clip(np.asarray(death_prob, dtype=np.float32), 0.0, 1.0)
    u = rng.random(size=p.shape, dtype=np.float32)
    died = u < p

    return bool(died) if is_scalar else died
