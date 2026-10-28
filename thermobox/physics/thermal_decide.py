"""Decision-side thermal physics and belief-based thermoregulation.

Card G: Agents act on BELIEFS about temperature, perceived with sensory noise.
- perceive_temperature: adds sensory noise scaling inversely with percept trait.
- thermal_comfort: Gaussian comfort curve in [0, 1] peaking at T_opt.
- move_utility_gradient: evaluates utility for 4 moves + stay, biased toward T_opt
  and discounted by movement cost, risk tolerance, and belief noise.
- shelter_value: evaluates insulation value from density, hardness (conductivity proxy),
  and specific heat cp of carried matter.
- expected_stress_cost: quadratic thermal stress energy cost, reduced by insulation.
"""
from __future__ import annotations

from typing import Any
import numpy as np

from thermobox.contracts import (
    PROP_DIM,
    P_DENSITY,
    P_HARDNESS,
    G_PERCEPT,
    G_RISK,
)

K_B: float = 1.0  # Reduced Boltzmann constant
N_MOVES: int = 4
N_CHOICES: int = 5  # 4 directional moves + stay
CHOICE_STAY: int = 4


def _normalize_percept(percept: Any, scale: str = "normalized") -> np.ndarray | float:
    """Explicit units: normalized [0,1], trait [1,5], or gene [0,255].

    Inferring units from a batch maximum changes an agent's perception when
    unrelated agents are added. Callers must name non-normalized units.
    """
    p = np.asarray(percept, dtype=np.float32)
    if scale == "trait":
        p_norm = np.clip((p - 1.0) / 4.0, 0.0, 1.0)
    elif scale == "gene":
        p_norm = np.clip(p / 255.0, 0.0, 1.0)
    elif scale == "normalized":
        if np.any((p < 0) | (p > 1) | ~np.isfinite(p)):
            raise ValueError("normalized percept must be in [0,1]; specify percept_scale for genes/traits")
        p_norm = p
    else:
        raise ValueError("unknown percept scale")
    if np.ndim(p_norm) == 0:
        return float(p_norm)
    return p_norm


def _insulation_factor(props: Any) -> float | np.ndarray:
    """Compute effective insulation factor in [0, 1] from carried matter properties.

    Higher density x lower conductivity proxy (e.g. 1 - hardness) x higher cp
    yields higher insulation (lower heat loss).
    """
    if props is None:
        return 0.0

    if isinstance(props, (int, float, np.floating, np.integer)):
        return float(np.clip(props, 0.0, 1.0))

    density: Any = 0.5
    hardness: Any = 0.5
    cp: Any = 1.0

    if isinstance(props, dict):
        density = props.get("density", props.get("P_DENSITY", props.get(P_DENSITY, 0.5)))
        if "conductivity" in props:
            hardness = props["conductivity"]
        elif "conductivity_proxy" in props:
            hardness = props["conductivity_proxy"]
        else:
            hardness = props.get("hardness", props.get("P_HARDNESS", props.get(P_HARDNESS, 0.5)))
        cp = props.get("cp", props.get("specific_heat", 1.0))
    elif isinstance(props, np.ndarray):
        if props.ndim == 0:
            return float(np.clip(props, 0.0, 1.0))
        if props.ndim == 1:
            if len(props) >= 5:
                density = props[P_DENSITY]
                hardness = props[P_HARDNESS]
            elif len(props) >= 2:
                density = props[0]
                hardness = props[1]
            if len(props) > 10:
                cp = props[10]
        else:
            density = props[..., P_DENSITY]
            hardness = props[..., P_HARDNESS]
            cp = 1.0
    else:
        density = getattr(props, "density", 0.5)
        if hasattr(props, "conductivity"):
            hardness = getattr(props, "conductivity")
        elif hasattr(props, "conductivity_proxy"):
            hardness = getattr(props, "conductivity_proxy")
        else:
            hardness = getattr(props, "hardness", 0.5)
        cp = getattr(props, "cp", getattr(props, "specific_heat", 1.0))

    density_val = np.asarray(density, dtype=np.float32)
    hardness_val = np.asarray(hardness, dtype=np.float32)
    cp_val = np.asarray(cp, dtype=np.float32)

    cond = np.clip(hardness_val, 0.0, 1.0)
    low_cond_proxy = 1.0 - cond
    cp_factor = np.where(cp_val > 0.0, 2.0 * cp_val / (1.0 + cp_val), 0.0)

    ins = np.clip(
        np.clip(density_val, 0.0, 1.0) * low_cond_proxy * cp_factor,
        0.0,
        1.0,
    )
    if np.ndim(ins) == 0:
        return float(ins)
    return ins


def perceive_temperature(
    T_field: Any,
    cells: Any = None,
    percept: Any = 1.0,
    rng: Any = None,
    base_noise: float = 0.3,
    percept_scale: str = "normalized",
) -> float | np.ndarray:
    """Perceive temperature at specified cells with sensory belief noise.

    Parameters
    ----------
    T_field : array-like, scalar, or ThermalField object
        Temperature field. May have a `.T` attribute or `.T_at(cell)` method.
    cells : int, array-like of ints, or None
        Cell index or indices to sample. If None, samples entire field or scalar.
    percept : float, int, or array-like
        Perception fidelity in [0,1] by default. Specify percept_scale="gene"
        for bytes or "trait" for values in [1,5]. Higher fidelity reduces noise.
        percept=1.0 (or normalized max) gives zero noise (perfect perception).
    rng : np.random.Generator, int seed, or None
        Numpy random generator for deterministic noise drawing.
    base_noise : float
        Standard deviation of sensory noise at zero perception fidelity.

    Returns
    -------
    float or np.ndarray
        Perceived temperature values, clipped to >= 0.0.
    """
    if isinstance(rng, np.random.Generator):
        generator = rng
    elif rng is None:
        generator = None
    else:
        generator = np.random.default_rng(rng)

    # Extract underlying temperature array or values
    if not isinstance(T_field, np.ndarray) and hasattr(T_field, "T") and isinstance(T_field.T, np.ndarray):
        field_arr: np.ndarray | None = T_field.T
    elif hasattr(T_field, "T_at") and callable(T_field.T_at) and cells is not None:
        field_arr = None
    else:
        field_arr = np.asarray(T_field, dtype=np.float32)

    is_scalar = False
    if cells is None:
        if field_arr is not None:
            true_t = field_arr
            is_scalar = (field_arr.ndim == 0)
        else:
            true_t = np.array(0.0, dtype=np.float32)
            is_scalar = True
    else:
        if np.ndim(cells) == 0:
            is_scalar = True
        if field_arr is not None:
            if field_arr.ndim == 0:
                true_t = field_arr
            elif field_arr.ndim == 1:
                true_t = field_arr[cells]
            else:
                true_t = field_arr.ravel()[cells]
        else:
            c_list = np.atleast_1d(cells)
            true_t = np.array([T_field.T_at(int(c)) for c in c_list], dtype=np.float32)
            if is_scalar:
                true_t = true_t[0]

    true_t = np.asarray(true_t, dtype=np.float32)
    p_norm = _normalize_percept(percept, percept_scale)

    # Noise standard deviation scales with (1 - p_norm)
    noise_sd = np.asarray(base_noise * (1.0 - p_norm), dtype=np.float32)
    if np.any(noise_sd > 0.0) and generator is None:
        raise ValueError("noisy perception requires an explicit seed or Generator")

    shape = true_t.shape if true_t.ndim > 0 else (np.asarray(percept).shape if np.ndim(percept) > 0 else ())
    if shape == ():
        sd = float(noise_sd)
        noise = generator.normal(0.0, sd) if sd > 1e-7 else 0.0
        val = float(np.maximum(0.0, true_t + noise))
        return val if is_scalar else np.array(val, dtype=np.float32)

    sd = np.broadcast_to(noise_sd, shape)
    noise = (generator.normal(0.0, sd).astype(np.float32) if generator is not None
             else np.zeros(shape, dtype=np.float32))
    out = np.maximum(0.0, true_t + noise).astype(np.float32)
    return out


def thermal_comfort(
    T_body_or_env: Any,
    T_opt: Any,
    T_width: Any,
) -> float | np.ndarray:
    """Compute thermal comfort in [0, 1] peaking at T_opt.

    Parameters
    ----------
    T_body_or_env : float or array-like
        Body or environmental temperature.
    T_opt : float or array-like
        Optimal physiological temperature.
    T_width : float or array-like
        Thermal niche tolerance width (> 0).

    Returns
    -------
    float or np.ndarray
        Thermal comfort score in [0, 1]. Exactly 1.0 when T == T_opt.
    """
    t = np.asarray(T_body_or_env, dtype=np.float32)
    t_opt = np.asarray(T_opt, dtype=np.float32)
    t_width = np.maximum(np.asarray(T_width, dtype=np.float32), 1e-6)

    # Gaussian thermal performance curve
    z = (t - t_opt) / t_width
    comfort = np.exp(-0.5 * (z ** 2)).astype(np.float32)
    comfort = np.clip(comfort, 0.0, 1.0)

    if np.ndim(T_body_or_env) == 0 and np.ndim(T_opt) == 0 and np.ndim(T_width) == 0:
        return float(comfort)
    return comfort


def move_utility_gradient(
    T_here: Any,
    T_neighbors: Any,
    T_opt: Any,
    T_width: Any,
    risk: Any = 0.5,
    belief_noise: Any = 0.0,
    move_cost: float = 0.02,
) -> np.ndarray:
    """Return utilities for 4 directional moves + stay.

    Agents prefer cells nearer their T_opt, discounted by movement cost,
    risk tolerance, and belief noise.

    Parameters
    ----------
    T_here : float or array-like of shape (N,)
        Perceived temperature at the agent's current cell.
    T_neighbors : array-like of shape (4,) or (N, 4)
        Perceived temperatures at the 4 neighboring cells.
    T_opt : float or array-like of shape (N,)
        Optimal temperature.
    T_width : float or array-like of shape (N,)
        Thermal tolerance width.
    risk : float or array-like of shape (N,)
        Risk tolerance trait/gene in [0, 1]. Higher risk tolerates exploration.
    belief_noise : float or array-like of shape (N,)
        Estimated belief noise / temperature uncertainty.
    move_cost : float
        Base energetic/effort cost of moving.

    Returns
    -------
    np.ndarray
        Array of utilities of shape (5,) or (N, 5).
        Indices 0..3 are directional moves, index 4 is stay.
    """
    t_h = np.asarray(T_here, dtype=np.float32)
    t_n = np.asarray(T_neighbors, dtype=np.float32)
    t_o = np.asarray(T_opt, dtype=np.float32)
    t_w = np.maximum(np.asarray(T_width, dtype=np.float32), 1e-6)
    r = np.clip(np.asarray(risk, dtype=np.float32), 0.0, 1.0)
    b_noise = np.maximum(np.asarray(belief_noise, dtype=np.float32), 0.0)

    is_batch = (t_n.ndim == 2 and t_n.shape[-1] == 4)

    if is_batch:
        c_stay = np.broadcast_to(thermal_comfort(t_h, t_o, t_w), (len(t_n),))
        t_o_exp = t_o[..., None]
        t_w_exp = t_w[..., None]
        c_moves = thermal_comfort(t_n, t_o_exp, t_w_exp)  # (N, 4)

        penalty = (move_cost * (1.0 - 0.5 * r) + (1.0 - r) * b_noise)[..., None]
        u_moves = c_moves - penalty
        u_all = np.column_stack([u_moves, c_stay]).astype(np.float32)
        return u_all

    # Single agent (shape (4,))
    c_stay = float(thermal_comfort(t_h, t_o, t_w))
    c_moves = thermal_comfort(t_n, t_o, t_w)  # (4,)

    penalty = float(move_cost * (1.0 - 0.5 * r) + (1.0 - r) * b_noise)
    u_moves = (np.asarray(c_moves, dtype=np.float32) - penalty).astype(np.float32)
    u_all = np.append(u_moves, np.float32(c_stay)).astype(np.float32)
    return u_all


def shelter_value(
    insulation_matter_props: Any,
    T_env: Any,
    T_opt: Any,
    T_width: Any = None,
) -> float | np.ndarray:
    """Compute shelter/insulation value from carried matter properties.

    Uses hardness, density, and cp of carried matter as insulation:
    higher density x lower conductivity proxy (1 - hardness) = lower heat loss.

    Parameters
    ----------
    insulation_matter_props : dict, ndarray, object, or float
        Properties of carried matter.
    T_env : float or array-like
        Environmental temperature.
    T_opt : float or array-like
        Optimal temperature.
    T_width : float or array-like, optional
        Thermal tolerance width.

    Returns
    -------
    float or np.ndarray
        Shelter value (heat loss reduction) in non-optimal environments.
    """
    ins = _insulation_factor(insulation_matter_props)
    t_env = np.asarray(T_env, dtype=np.float32)
    t_opt = np.asarray(T_opt, dtype=np.float32)

    delta_t = np.abs(t_env - t_opt)
    if T_width is not None:
        w = np.maximum(np.asarray(T_width, dtype=np.float32), 1e-6)
        delta_t = delta_t / w

    val = ins * delta_t
    if np.ndim(val) == 0:
        return float(val)
    return val


def expected_stress_cost(
    T_env: Any,
    T_opt: Any,
    T_width: Any,
    dt: Any = 1.0,
    insulation: Any = None,
) -> float | np.ndarray:
    """Compute expected thermal stress energy cost over dt ticks.

    Stress scales quadratically with distance of T_env from T_opt in units of T_width.
    Carried insulation reduces effective thermal stress.

    Parameters
    ----------
    T_env : float or array-like
        Environmental temperature.
    T_opt : float or array-like
        Optimal physiological temperature.
    T_width : float or array-like
        Thermal tolerance width.
    dt : float or array-like
        Duration in ticks.
    insulation : dict, ndarray, object, or float, optional
        Carried insulation properties or insulation factor.

    Returns
    -------
    float or np.ndarray
        Expected energy cost of thermal regulation/stress.
    """
    t_env = np.asarray(T_env, dtype=np.float32)
    t_opt = np.asarray(T_opt, dtype=np.float32)
    t_width = np.maximum(np.asarray(T_width, dtype=np.float32), 1e-6)
    delta_t = (t_env - t_opt) / t_width
    dt_val = np.maximum(np.asarray(dt, dtype=np.float32), 0.0)

    base_stress = (delta_t ** 2) * dt_val

    if insulation is not None:
        ins_factor = _insulation_factor(insulation)
        ins_clipped = np.clip(np.asarray(ins_factor, dtype=np.float32), 0.0, 1.0)
        cost = base_stress * (1.0 - ins_clipped)
    else:
        cost = base_stress

    if np.ndim(cost) == 0:
        return float(cost)
    return cost
