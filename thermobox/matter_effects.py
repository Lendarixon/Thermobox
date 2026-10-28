"""Thermobox matter effects: Generic law mapping matter properties to action multipliers.

Pure numpy implementation. No building types, no per-structure code.
ONE generic smooth saturating law governs all matter interactions:
    multiplier = exp(log(5.0) * tanh(score))
where:
    score = (mean_props @ w_linear + mean_props @ W_bilinear @ mean_props) * log1p(total_amount)

Multipliers are strictly bounded in [0.2, 5.0] (for base=1.0).
For K=0 or amount=0, score=0 and multiplier=1.0.
"""
from __future__ import annotations

import numpy as np
from thermobox.contracts import (
    PROP_DIM,
    P_ENERGY_YIELD,
    P_TOXICITY,
    P_NUTRITION,
    P_DENSITY,
    P_HARDNESS,
    P_STABILITY,
    P_THRESHOLD,
    P_RETENTION,
    P_POWER,
    P_DEFENSE,
)

# Supported action kinds
SUPPORTED_ACTIONS = ("move", "carry", "harvest", "store", "react", "defend")

# Bounds
MIN_MULTIPLIER = 0.2
MAX_MULTIPLIER = 5.0
_LOG_SCALE = float(np.log(MAX_MULTIPLIER))  # log(5.0) ≈ 1.6094379

# Linear weight vectors: shape (PROP_DIM,) for each action
ACTION_WEIGHTS: dict[str, np.ndarray] = {
    action: np.zeros(PROP_DIM, dtype=np.float32) for action in SUPPORTED_ACTIONS
}

# Bilinear interaction matrices: shape (PROP_DIM, PROP_DIM) for each action
ACTION_BILINEAR: dict[str, np.ndarray] = {
    action: np.zeros((PROP_DIM, PROP_DIM), dtype=np.float32) for action in SUPPORTED_ACTIONS
}

# 1. 'move': hard dense matter present in cell lowers movement cost (road-like)
# Toxicity increases movement cost (mud/hazard).
ACTION_WEIGHTS["move"][P_HARDNESS] = -0.5
ACTION_WEIGHTS["move"][P_DENSITY] = -0.5
ACTION_WEIGHTS["move"][P_TOXICITY] = 0.5
ACTION_BILINEAR["move"][P_HARDNESS, P_DENSITY] = -1.0

# 2. 'carry': high power x energy_yield carried lowers carry cost per mass (vehicle/fuel-like)
ACTION_WEIGHTS["carry"][P_POWER] = -0.3
ACTION_WEIGHTS["carry"][P_ENERGY_YIELD] = -0.3
ACTION_BILINEAR["carry"][P_POWER, P_ENERGY_YIELD] = -1.4

# 3. 'store': stable low-toxicity matter lowers spoilage rate in storage (container-like)
# Toxicity increases spoilage rate (contamination).
ACTION_WEIGHTS["store"][P_STABILITY] = -1.0
ACTION_WEIGHTS["store"][P_RETENTION] = -0.4
ACTION_WEIGHTS["store"][P_TOXICITY] = 1.2

# 4. 'harvest': hardness x power raises harvest yield (tool-like)
ACTION_WEIGHTS["harvest"][P_HARDNESS] = 0.3
ACTION_WEIGHTS["harvest"][P_POWER] = 0.3
ACTION_BILINEAR["harvest"][P_HARDNESS, P_POWER] = 1.4

# 5. 'defend': defense raises defender strength
ACTION_WEIGHTS["defend"][P_DEFENSE] = 1.4
ACTION_WEIGHTS["defend"][P_HARDNESS] = 0.3
ACTION_WEIGHTS["defend"][P_STABILITY] = 0.3

# 6. 'react': catalytic matter (power, threshold, retention) improves reaction efficiency
ACTION_WEIGHTS["react"][P_POWER] = 0.7
ACTION_WEIGHTS["react"][P_THRESHOLD] = 0.5
ACTION_WEIGHTS["react"][P_RETENTION] = 0.4
ACTION_WEIGHTS["react"][P_STABILITY] = 0.2
ACTION_BILINEAR["react"][P_POWER, P_THRESHOLD] = 0.6


def smooth_saturate(score: float | np.ndarray) -> float | np.ndarray:
    """Smooth saturating mapping from real score to multiplier in [0.2, 5.0].

    Properties:
    - score == 0.0 -> 1.0
    - score -> +inf -> 5.0
    - score -> -inf -> 0.2
    - strictly monotonic
    - infinitely differentiable (smooth)
    """
    return np.exp(_LOG_SCALE * np.tanh(score))


def _compute_score(
    props_matrix: np.ndarray | None,
    amounts: np.ndarray | None,
    action: str,
) -> float:
    """Compute the scalar score for a given action from matter properties and amounts."""
    if props_matrix is None or amounts is None:
        return 0.0

    p_arr = np.asarray(props_matrix, dtype=np.float32)
    a_arr = np.asarray(amounts, dtype=np.float32)

    if p_arr.ndim == 1:
        if p_arr.size == PROP_DIM:
            p_arr = p_arr.reshape(1, PROP_DIM)
        elif p_arr.size == 0:
            return 0.0
        else:
            return 0.0

    if a_arr.ndim == 0:
        a_arr = a_arr.reshape(1)

    if p_arr.shape[0] == 0 or a_arr.shape[0] == 0:
        return 0.0

    # Ensure amount counts match props
    k = min(p_arr.shape[0], a_arr.shape[0])
    p_arr = p_arr[:k]
    a_arr = np.maximum(a_arr[:k], 0.0)

    total_amount = float(np.sum(a_arr))
    if total_amount <= 0.0:
        return 0.0

    mean_props = np.sum(p_arr * a_arr[:, None], axis=0) / total_amount

    w = ACTION_WEIGHTS[action]
    W = ACTION_BILINEAR[action]

    # Score calculation: linear + bilinear interactions
    raw_score = float(mean_props @ w + mean_props @ W @ mean_props)
    amount_scale = float(np.log1p(total_amount))

    return raw_score * amount_scale


def effect(
    props_matrix: np.ndarray | None,
    amounts: np.ndarray | None,
    action: str | None = None,
) -> dict[str, float]:
    """Calculate matter effect multipliers for an action or all actions.

    Parameters
    ----------
    props_matrix : np.ndarray, shape (K, PROP_DIM)
        Property vectors of compounds present.
    amounts : np.ndarray, shape (K,)
        Quantities of each compound present.
    action : str, one of {'move','carry','harvest','store','react','defend'}
        Action whose effect multipliers are computed.

    Returns
    -------
    dict[str, float]
        Dictionary of multipliers (including 'multiplier', action name, and relevant semantic keys).
    """
    if action is None or action == "all":
        result = {}
        for act in SUPPORTED_ACTIONS:
            result[act] = effect(props_matrix, amounts, act)["multiplier"]
        return result

    act = action.lower().strip()
    if act not in SUPPORTED_ACTIONS:
        raise ValueError(
            f"Unknown action: '{action}'. Must be one of {SUPPORTED_ACTIONS}"
        )

    score = _compute_score(props_matrix, amounts, act)
    mult = float(np.clip(smooth_saturate(score), MIN_MULTIPLIER, MAX_MULTIPLIER))

    # Construct comprehensive multiplier dictionary
    d = {
        "multiplier": mult,
        act: mult,
    }

    if act == "move":
        d["move_cost"] = mult
        d["cost"] = mult
        d["speed"] = float(np.clip(1.0 / mult, MIN_MULTIPLIER, MAX_MULTIPLIER))
    elif act == "carry":
        d["carry_cost"] = mult
        d["cost"] = mult
        d["capacity"] = float(np.clip(1.0 / mult, MIN_MULTIPLIER, MAX_MULTIPLIER))
    elif act == "harvest":
        d["harvest_yield"] = mult
        d["yield"] = mult
    elif act == "store":
        d["spoilage_rate"] = mult
        d["spoilage"] = mult
        d["preservation"] = float(np.clip(1.0 / mult, MIN_MULTIPLIER, MAX_MULTIPLIER))
    elif act == "defend":
        d["defender_strength"] = mult
        d["strength"] = mult
        d["defense"] = mult
    elif act == "react":
        d["reaction_rate"] = mult
        d["rate"] = mult
        d["efficiency"] = mult
        d["barrier"] = float(np.clip(1.0 / mult, MIN_MULTIPLIER, MAX_MULTIPLIER))

    return d


def move_cost(
    base_cost: float,
    cell_props: np.ndarray | None,
    cell_amounts: np.ndarray | None,
    carried_props: np.ndarray | None,
    carried_amounts: np.ndarray | None,
    load_mass: float = 0.0,
) -> float:
    """Calculate movement cost considering cell matter (road), carried matter (vehicle), and load.

    Parameters
    ----------
    base_cost : float
        Base movement cost (neutral).
    cell_props : np.ndarray, shape (K, PROP_DIM)
        Properties of matter in the cell.
    cell_amounts : np.ndarray, shape (K,)
        Amounts of matter in the cell.
    carried_props : np.ndarray, shape (K, PROP_DIM)
        Properties of carried matter.
    carried_amounts : np.ndarray, shape (K,)
        Amounts of carried matter.
    load_mass : float
        Mass of load being carried.

    Returns
    -------
    float
        Movement cost, strictly bounded in [0.2 * base_cost, 5.0 * base_cost] (or [0.2, 5.0] if base_cost=1.0).
    """
    if base_cost <= 0.0:
        return 0.0

    # Road-like effect of matter present in cell
    cell_mult = effect(cell_props, cell_amounts, "move")["multiplier"]

    # Vehicle/fuel-like effect of carried matter on carry cost per mass
    carry_mult = effect(carried_props, carried_amounts, "carry")["multiplier"]

    # Load factor: cargo mass adds to movement cost scaled by carry multiplier
    m = max(float(load_mass), 0.0)
    # Even without load, vehicle provides mobility advantage; with load, vehicle mitigates load penalty
    vehicle_mobility = float(carry_mult**0.5)
    load_penalty = float(0.25 * np.log1p(m) * carry_mult)

    total_mult = cell_mult * vehicle_mobility * (1.0 + load_penalty)

    final_cost = float(base_cost * total_mult)
    return float(np.clip(final_cost, MIN_MULTIPLIER * base_cost, MAX_MULTIPLIER * base_cost))


def spoilage_rate_multiplier(*args, **kwargs) -> float:
    """Calculate spoilage rate multiplier in storage.

    Stable low-toxicity matter lowers spoilage rate (container-like).
    Accepts (props, amounts) or (base_rate, props, amounts) or keyword arguments.

    Returns
    -------
    float
        Spoilage rate multiplier in [0.2, 5.0] (for base_rate=1.0).
    """
    base_rate = 1.0
    props = None
    amounts = None

    if len(args) == 3:
        base_rate = float(args[0])
        props = args[1]
        amounts = args[2]
    elif len(args) == 2:
        if isinstance(args[0], (int, float, np.floating, np.integer)):
            base_rate = float(args[0])
            props = args[1]
        else:
            props = args[0]
            amounts = args[1]
    elif len(args) == 1:
        props = args[0]

    # Keyword overrides
    if "base_rate" in kwargs:
        base_rate = float(kwargs["base_rate"])
    if "props" in kwargs:
        props = kwargs["props"]
    elif "container_props" in kwargs:
        props = kwargs["container_props"]
    elif "props_matrix" in kwargs:
        props = kwargs["props_matrix"]

    if "amounts" in kwargs:
        amounts = kwargs["amounts"]
    elif "container_amounts" in kwargs:
        amounts = kwargs["container_amounts"]

    mult = effect(props, amounts, "store")["multiplier"]
    final_rate = float(base_rate * mult)
    return float(np.clip(final_rate, MIN_MULTIPLIER * base_rate, MAX_MULTIPLIER * base_rate))


def harvest_multiplier(*args, **kwargs) -> float:
    """Calculate harvest yield multiplier.

    Hardness x power raises harvest yield (tool-like).
    Accepts (props, amounts) or (base_yield, props, amounts) or keyword arguments.

    Returns
    -------
    float
        Harvest yield multiplier in [0.2, 5.0] (for base_yield=1.0).
    """
    base_yield = 1.0
    props = None
    amounts = None

    if len(args) == 3:
        base_yield = float(args[0])
        props = args[1]
        amounts = args[2]
    elif len(args) == 2:
        if isinstance(args[0], (int, float, np.floating, np.integer)):
            base_yield = float(args[0])
            props = args[1]
        else:
            props = args[0]
            amounts = args[1]
    elif len(args) == 1:
        props = args[0]

    # Keyword overrides
    if "base_yield" in kwargs:
        base_yield = float(kwargs["base_yield"])
    if "props" in kwargs:
        props = kwargs["props"]
    elif "tool_props" in kwargs:
        props = kwargs["tool_props"]
    elif "props_matrix" in kwargs:
        props = kwargs["props_matrix"]

    if "amounts" in kwargs:
        amounts = kwargs["amounts"]
    elif "tool_amounts" in kwargs:
        amounts = kwargs["tool_amounts"]

    mult = effect(props, amounts, "harvest")["multiplier"]
    final_yield = float(base_yield * mult)
    return float(np.clip(final_yield, MIN_MULTIPLIER * base_yield, MAX_MULTIPLIER * base_yield))
