"""Matter-based reproduction and death decay with strict mass/energy conservation.

Reproduction transfers matter and chemical fuel from parent to child. Parent
integrity is reduced by birth cost, and metabolic dissipation is returned as heat.
No automatic knowledge inheritance via proximity.
Death decay returns all body elements as waste matter and releases residual fuel as heat.
"""
from __future__ import annotations

import numpy as np


def _get(body, key: str):
    """Retrieve field from dict or object representation."""
    if isinstance(body, dict):
        return body[key]
    return getattr(body, key)


def _has(body, key: str) -> bool:
    """Check if field exists in dict or object representation."""
    if isinstance(body, dict):
        return key in body
    return hasattr(body, key)


def can_reproduce(body, rows, el, min_mass_factor: float = 0.85):
    """Check if agent(s) at rows have enough mass, integrity and fuel to reproduce.

    Parameters
    ----------
    body : dict or object
        Body state containing body_el[N, E], integrity[N], fuel[N].
    rows : int, list, slice, or np.ndarray
        Indices of agents to check.
    el : object or dict, optional
        Element table or object with mass[E] array. If provided, reference base mass
        is sum(el.mass).
    min_mass_factor : float
        Threshold factor. Required body mass is min_mass_factor * base_mass.

    Returns
    -------
    bool or np.ndarray of bool
    """
    if el is not None:
        el_mass = el["mass"] if isinstance(el, dict) and "mass" in el else getattr(el, "mass", None)
        if el_mass is not None:
            base_mass = float(np.sum(el_mass))
        elif isinstance(el, np.ndarray):
            base_mass = float(np.sum(el))
        else:
            base_mass = 1.0
    else:
        base_mass = 1.0

    if base_mass <= 0:
        base_mass = 1.0

    thresh = float(min_mass_factor) * base_mass

    body_el = _get(body, "body_el")
    integrity = _get(body, "integrity")
    fuel = _get(body, "fuel")

    is_scalar = isinstance(rows, (int, np.integer))
    if is_scalar:
        mass = float(np.sum(body_el[rows]))
        integ = float(integrity[rows])
        f = float(fuel[rows])
        return bool(mass >= thresh and integ >= 0.2 and f > 0.0)
    else:
        masses = np.sum(body_el[rows], axis=-1)
        integs = integrity[rows]
        fuels = fuel[rows]
        return (masses >= thresh) & (integs >= 0.2) & (fuels > 0.0)


def reproduce_matter(
    body=None,
    parent_row=None,
    child_row=None,
    endowment_fraction: float = 0.3,
    rng: np.random.Generator | None = None,
    **kwargs
) -> float:
    """Transfer structural matter and fuel from parent to child.

    Strict conservation:
    - child body_el = endowment_fraction * parent's structural el; parent loses this exact matter.
    - fuel is split; birth cost is dissipated and returned as heat.
    - child receives <= parent's endowment.
    - parent integrity is reduced by birth cost.
    - returns heat (>= 0) released to the environment cell.

    Parameters
    ----------
    body : dict or object
        Body state containing body_el[N, E], integrity[N], fuel[N], etc.
        Also accepts (body, parent_row) tuple as first argument.
    parent_row : int
        Index of parent agent.
    child_row : int
        Index of child agent slot.
    endowment_fraction : float
        Fraction of parent's matter and fuel given to child (typically 0.2..0.5).
    rng : np.random.Generator, optional
        Seeded numpy generator.

    Returns
    -------
    float
        Heat energy released by the birth process.
    """
    # Accommodate various call conventions:
    # 1. reproduce_matter(body, parent_row, child_row, endowment_fraction, rng)
    # 2. reproduce_matter((body, parent_row), child_row, endowment_fraction, rng)
    # 3. reproduce_matter(body_parent_row=(body, parent_row), child_row=...)
    if "body_parent_row" in kwargs:
        bpr = kwargs.pop("body_parent_row")
        if isinstance(bpr, tuple) and len(bpr) == 2:
            body, parent_row = bpr
        else:
            body = bpr

    if isinstance(body, tuple) and len(body) == 2:
        real_body, real_parent = body
        if isinstance(endowment_fraction, np.random.Generator) and rng is None:
            rng = endowment_fraction
            endowment_fraction = 0.3
        if isinstance(child_row, (int, float, np.floating)) and not isinstance(child_row, (bool,)):
            endowment_fraction = float(child_row)
        child_row = parent_row
        parent_row = real_parent
        body = real_body

    if body is None or parent_row is None or child_row is None:
        raise ValueError("reproduce_matter requires body, parent_row, and child_row")

    p_idx = int(parent_row)
    c_idx = int(child_row)
    frac = float(endowment_fraction)
    if not np.isfinite(frac) or frac < 0.0 or frac > 1.0:
        raise ValueError(f"endowment_fraction must be in [0, 1], got {frac}")

    body_el = _get(body, "body_el")
    integrity = _get(body, "integrity")
    fuel = _get(body, "fuel")

    # 1. Structural matter transfer (exact element-by-element conservation)
    if not (0 <= p_idx < len(body_el) and 0 <= c_idx < len(body_el)):
        raise ValueError("parent and child rows must be within body capacity")
    if p_idx == c_idx:
        raise ValueError("parent and child must use different rows")
    if np.any(body_el[c_idx] != 0.0) or fuel[c_idx] != 0.0:
        raise ValueError("child row must contain no matter or fuel")
    p_el = body_el[p_idx].copy()
    child_el = (p_el * frac).astype(np.float32)
    body_el[p_idx] = (p_el - child_el).astype(np.float32)
    body_el[c_idx] = child_el
    if _has(body, "mass0"):
        _get(body, "mass0")[c_idx] = np.sum(child_el)

    # 2. Fuel split with birth cost dissipation (exact energy conservation)
    p_fuel = float(fuel[p_idx])
    gross_fuel_endow = frac * max(0.0, p_fuel)

    dissipation_rate = 0.05
    heat = float(dissipation_rate * gross_fuel_endow)
    child_fuel = float(gross_fuel_endow - heat)

    fuel[p_idx] = float(max(0.0, p_fuel - gross_fuel_endow))
    fuel[c_idx] = child_fuel

    # 3. Parent integrity reduced by birth cost
    integrity_cost = float(0.1 * frac)
    integrity[p_idx] = float(max(0.0, float(integrity[p_idx]) - integrity_cost))

    # Child is born intact with full integrity
    integrity[c_idx] = 1.0
    if _has(body, "damage"):
        _get(body, "damage")[c_idx] = 0.0

    if _has(body, "T_body"):
        _get(body, "T_body")[c_idx] = _get(body, "T_body")[p_idx]

    if _has(body, "alive"):
        _get(body, "alive")[c_idx] = True

    return heat


def death_decay(body, row, el=None) -> tuple[np.ndarray, float]:
    """Decay a dead agent's body into waste element masses and released heat.

    Parameters
    ----------
    body : dict or object
        Body state containing body_el[N, E], integrity[N], fuel[N], etc.
    row : int or np.integer
        Index of the deceased agent.
    el : object, optional
        Element table (unused directly, preserved for interface consistency).

    Returns
    -------
    waste_el : np.ndarray
        float32[E] array containing all body element masses returned to the cell.
    heat : float
        Heat energy released by the remaining chemical fuel.
    """
    r = int(row)
    body_el = _get(body, "body_el")
    fuel = _get(body, "fuel")

    waste_el = np.array(body_el[r], copy=True, dtype=np.float32)
    heat = float(max(0.0, fuel[r]))

    # Zero the entire row
    body_el[r] = 0.0
    fuel[r] = 0.0
    if _has(body, "integrity"):
        _get(body, "integrity")[r] = 0.0
    if _has(body, "damage"):
        _get(body, "damage")[r] = 0.0
    if _has(body, "T_body"):
        _get(body, "T_body")[r] = 0.0
    if _has(body, "alive"):
        _get(body, "alive")[r] = False
    if _has(body, "mass0"):
        _get(body, "mass0")[r] = 0.0

    return waste_el, heat
