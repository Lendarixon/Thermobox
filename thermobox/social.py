"""Thermobox social module: competence profiles, prestige, perception, and mate choice.

Pure-numpy implementation satisfying thermobox social dynamics:
- Context classes C=6: harvest, react, trade, seize, inform, move.
- Competence profile: exponential moving average of (realized - expected) squashed to 0..1 via sigmoid.
- Prestige: bounded [0, 1] monotone function of wealth rank, competence, trust, energy, and kin.
- Perception: noisy observation where noise shrinks with perception and grows with distance.
- Relatedness: genealogical kinship estimation up to depth D.
- Mate score & choice: multicriteria preference matching, kin avoidance penalty, courtship budget.
"""
from __future__ import annotations

import numpy as np
from typing import Any, Sequence

# ---------------- Context classes (C = 6) ----------------
(
    CTX_HARVEST,
    CTX_REACT,
    CTX_TRADE,
    CTX_SEIZE,
    CTX_INFORM,
    CTX_MOVE,
) = range(6)
N_CONTEXTS = 6
CONTEXT_NAMES = ["harvest", "react", "trade", "seize", "inform", "move"]

# Documented prestige weights (must sum to 1.0)
PRESTIGE_WEIGHTS = {
    "wealth_rank": 0.25,
    "comp_mean": 0.30,
    "trust_in": 0.20,
    "energy": 0.15,
    "kin": 0.10,
}

# Preference keys for mate evaluation
PREF_KEYS = ["health", "wealth", "competence", "prestige", "similarity", "novelty"]


# ---------------- Math Helpers ----------------
def sigmoid(x: np.ndarray | float) -> np.ndarray | float:
    """Numerically stable sigmoid function."""
    arr = np.asarray(x, dtype=np.float64)
    out = np.empty_like(arr)
    pos = arr >= 0
    neg = ~pos
    out[pos] = 1.0 / (1.0 + np.exp(-arr[pos]))
    exp_neg = np.exp(arr[neg])
    out[neg] = exp_neg / (1.0 + exp_neg)
    if np.isscalar(x):
        return float(out)
    return out.astype(np.float32)


def logit(p: np.ndarray | float, eps: float = 1e-7) -> np.ndarray | float:
    """Numerically clipped logit (inverse sigmoid) function."""
    arr = np.clip(np.asarray(p, dtype=np.float64), eps, 1.0 - eps)
    res = np.log(arr / (1.0 - arr))
    if np.isscalar(p):
        return float(res)
    return res


def softmax(x: np.ndarray, temperature: float = 1.0) -> np.ndarray:
    """Softmax with temperature and overflow prevention."""
    t = max(float(temperature), 1e-6)
    arr = np.asarray(x, dtype=np.float64) / t
    arr_max = np.max(arr)
    exp_arr = np.exp(arr - arr_max)
    total = np.sum(exp_arr)
    if total <= 0 or np.isnan(total):
        return np.full_like(arr, 1.0 / len(arr))
    return exp_arr / total


# ---------------- Competence Profile ----------------
def init_competence(n_agents: int, n_contexts: int = N_CONTEXTS) -> np.ndarray:
    """Initialize neutral competence profile array of shape [N, C] with 0.5."""
    return np.full((n_agents, n_contexts), 0.5, dtype=np.float32)


def update_competence(
    comp: np.ndarray,
    idx: int | slice | Sequence[int] | np.ndarray,
    ctx_class: int | Sequence[int] | np.ndarray,
    realized: float | Sequence[float] | np.ndarray,
    expected: float | Sequence[float] | np.ndarray,
    rate: float | Sequence[float] | np.ndarray = 0.1,
) -> np.ndarray:
    """Vectorized update of competence[N, C].

    Exponential moving average of prediction error (realized - expected),
    squashed to 0..1 via sigmoid.

    Args:
        comp: float array of shape [N, C], updated in-place and returned.
        idx: agent row index or indices.
        ctx_class: context class index (0..C-1) or indices matching idx.
        realized: observed outcome value(s).
        expected: prior expected outcome value(s).
        rate: exponential moving average rate (alpha) in (0, 1].

    Returns:
        Updated comp array.
    """
    comp_target = np.asarray(comp[idx, ctx_class], dtype=np.float64)
    # Neutral state (0.5 or freshly zero-allocated) has logit 0.0
    eps = 1e-7
    clamped = np.clip(comp_target, eps, 1.0 - eps)
    z = np.where(comp_target == 0.0, 0.0, np.log(clamped / (1.0 - clamped)))

    delta = np.asarray(realized, dtype=np.float64) - np.asarray(expected, dtype=np.float64)
    r = np.asarray(rate, dtype=np.float64)

    new_z = (1.0 - r) * z + r * delta
    new_comp = 1.0 / (1.0 + np.exp(-new_z))
    comp[idx, ctx_class] = new_comp.astype(comp.dtype)
    return comp


def competence_scalar(comp: np.ndarray) -> np.ndarray | float:
    """Summary mean competence across contexts.
    
    If comp is 2D [N, C], returns 1D array [N].
    If comp is 1D [C], returns a scalar float.
    """
    arr = np.asarray(comp)
    if arr.ndim >= 2:
        return arr.mean(axis=-1).astype(np.float32)
    return float(arr.mean())


def competence_vector(comp: np.ndarray, i: int | Sequence[int] | np.ndarray) -> np.ndarray:
    """Return competence vector(s) of shape [C] (or [K, C]) for agent(s) i."""
    return np.asarray(comp[i], dtype=np.float32)


# ---------------- Prestige ----------------
def prestige(
    energy: np.ndarray | float,
    trust_in: np.ndarray | float,
    comp_mean: np.ndarray | float = None,
    kin: np.ndarray | float = None,
    wealth_rank: np.ndarray | float = None,
    *args,
    **kwargs,
) -> np.ndarray:
    """Calculate prestige scores for agents.

    Signature: prestige(energy, trust_in, comp_mean, kin, wealth_rank) all arrays.
    Also accepts keyword/extra variants:
    (energy, trust_received, success_rate, kin_count, comp, ctx_idx).

    Prestige components (weights documented; sum = 1.0):
      - wealth_rank (weight 0.25): relative wealth rank in population [0..1]
      - comp_mean   (weight 0.30): mean competence / effectiveness [0..1]
      - trust_in    (weight 0.20): mean incoming trust from peers [0..1]
      - energy      (weight 0.15): free exergy reserves, squashed monotone [0..1)
      - kin         (weight 0.10): family network / kin count, squashed monotone [0..1)

    All components are monotone in their respective inputs, and the weighted
    sum is strictly bounded in [0, 1].
    """
    # Handle alternative 6-position call: (energy, trust_in, success_rate, kin_count, comp, ctx_idx)
    if len(args) >= 1:
        success_rate = comp_mean
        kin_count = kin
        comp_arr = wealth_rank
        ctx_idx = args[0]
        kin = kin_count
        if comp_arr is not None:
            comp_arr = np.asarray(comp_arr)
            if ctx_idx is not None and comp_arr.ndim == 2:
                comp_mean = comp_arr[:, ctx_idx]
            else:
                comp_mean = competence_scalar(comp_arr)
        else:
            comp_mean = success_rate
        wealth_rank = None

    e = np.maximum(np.asarray(energy, dtype=np.float32), 0.0)
    t = np.clip(np.asarray(trust_in, dtype=np.float32), 0.0, 1.0)

    if comp_mean is None:
        comp_mean = kwargs.get("comp", kwargs.get("success_rate", 0.5))
    c = np.asarray(comp_mean, dtype=np.float32)
    if c.ndim == 2:
        c = competence_scalar(c)
    c = np.clip(c, 0.0, 1.0)

    if kin is None:
        kin = kwargs.get("kin_count", 0.0)
    k = np.maximum(np.asarray(kin, dtype=np.float32), 0.0)

    # Monotone squashing for open-ended positive quantities
    e_norm = e / (e + 100.0)
    k_norm = k / (k + 5.0)

    if wealth_rank is None:
        wealth_rank = kwargs.get("wealth_rank", e_norm)
    w = np.clip(np.asarray(wealth_rank, dtype=np.float32), 0.0, 1.0)

    res = (
        PRESTIGE_WEIGHTS["wealth_rank"] * w
        + PRESTIGE_WEIGHTS["comp_mean"] * c
        + PRESTIGE_WEIGHTS["trust_in"] * t
        + PRESTIGE_WEIGHTS["energy"] * e_norm
        + PRESTIGE_WEIGHTS["kin"] * k_norm
    )
    res = np.clip(res, 0.0, 1.0)
    return res.astype(np.float32)


# ---------------- Trait Perception ----------------
def perceive(
    true_value: float | np.ndarray,
    vigilance_or_percept: float | np.ndarray,
    distance: float | np.ndarray,
    rng: np.random.Generator | np.random.RandomState | None = None,
    base_noise: float = 1.0,
) -> float | np.ndarray:
    """Generate a noisy observation of another agent's trait.

    Noise shrinks with perception/vigilance (0..1) and grows with distance (>= 0).
    sigma = base_noise * (1.0 - 0.8 * percept) * (1.0 + 0.5 * distance)
    """
    v = np.clip(np.asarray(vigilance_or_percept, dtype=np.float64), 0.0, 1.0)
    d = np.maximum(np.asarray(distance, dtype=np.float64), 0.0)
    sigma = base_noise * (1.0 - 0.8 * v) * (1.0 + 0.5 * d)

    tv = np.asarray(true_value, dtype=np.float64)
    if rng is None:
        rng = np.random.default_rng()

    if hasattr(rng, "normal"):
        noise = rng.normal(0.0, sigma, size=tv.shape if tv.ndim > 0 else None)
    else:
        noise = np.random.normal(0.0, sigma, size=tv.shape if tv.ndim > 0 else None)

    obs = tv + noise
    if np.isscalar(true_value):
        return float(obs)
    return obs.astype(np.float32)


# ---------------- Relatedness & Ancestry ----------------
def relatedness(
    parent_arrays: np.ndarray | dict[str, np.ndarray] | Sequence[Any],
    i: int,
    j: int,
    depth: int = 3,
) -> float:
    """Compute genetic relatedness coefficient between agents i and j.

    Looks up ancestors up to `depth` generations.
    Returns value in [0.0, 1.0] (0.0 = unrelated, 0.5 = parent/full-sibling, 1.0 = self).

    Args:
        parent_arrays: parent array(s). Can be:
            - Dict containing 'parent' (and optional 'id')
            - 1D ndarray of parent IDs (row index = agent ID, or id -> parent)
            - 2D ndarray of shape [N, 2] for two-parent sexual reproduction
        i: agent ID or index
        j: agent ID or index
        depth: maximum generation depth for ancestry lookup
    """
    if i == j:
        return 1.0

    # Build parent lookup dictionary: agent_id -> list of valid parent IDs
    parent_map: dict[int, list[int]] = {}
    if isinstance(parent_arrays, dict):
        p_data = parent_arrays.get("parent", parent_arrays.get("parents"))
        id_data = parent_arrays.get("id", None)
        p_arr = np.asarray(p_data)
        n = len(p_arr)
        id_arr = np.asarray(id_data) if id_data is not None else np.arange(n)
        for row in range(n):
            aid = int(id_arr[row])
            p_val = p_arr[row]
            if np.ndim(p_val) == 0:
                parent_map[aid] = [int(p_val)] if p_val >= 0 else []
            else:
                parent_map[aid] = [int(p) for p in p_val if p >= 0]
    else:
        p_arr = np.asarray(parent_arrays)
        n = len(p_arr)
        for row in range(n):
            p_val = p_arr[row]
            if np.ndim(p_val) == 0:
                parent_map[row] = [int(p_val)] if p_val >= 0 else []
            else:
                parent_map[row] = [int(p) for p in p_val if p >= 0]

    # Find all simple ancestor paths up to depth
    def get_all_paths(start_id: int) -> list[list[int]]:
        all_p = []
        queue = [[start_id]]
        while queue:
            path = queue.pop(0)
            all_p.append(path)
            curr = path[-1]
            if len(path) - 1 < depth:
                for p in parent_map.get(curr, []):
                    if p >= 0 and p not in path:
                        queue.append(path + [p])
        return all_p

    paths_i = get_all_paths(int(i))
    paths_j = get_all_paths(int(j))

    r_sum = 0.0
    for pi in paths_i:
        for pj in paths_j:
            # Check if paths terminate at the same common ancestor
            if pi[-1] == pj[-1]:
                # In Wright's path analysis, the genealogical path i -> A -> j
                # must not intersect at any intermediate ancestor
                if not (set(pi[:-1]) & set(pj[:-1])):
                    d_i = len(pi) - 1
                    d_j = len(pj) - 1
                    if d_i + d_j > 0:
                        r_sum += (0.5) ** (d_i + d_j)

    return float(np.clip(r_sum, 0.0, 1.0))


# ---------------- Mate Choice ----------------
def mate_score(
    chooser_pref: dict[str, float] | Sequence[float] | np.ndarray,
    observed_candidates: dict[str, Any] | np.ndarray,
    kinship: float | Sequence[float] | np.ndarray = None,
    expression_deviation_bonus: float | Sequence[float] | np.ndarray = 0.0,
) -> np.ndarray:
    """Evaluate attractiveness scores of candidates based on preferences.

    Args:
        chooser_pref: preference weights on:
            health, wealth, competence, prestige, similarity, novelty.
        observed_candidates: candidate features (dict of arrays or 2D array [M, 6]).
        kinship: optional relatedness estimates [0..1].
        expression_deviation_bonus: novelty bonus for expressive divergence.

    Returns:
        1D float array of evaluation scores.
    """
    # Parse preference weights
    if isinstance(chooser_pref, dict):
        w = {k: float(chooser_pref.get(k, 0.0)) for k in PREF_KEYS}
        w_kin = float(chooser_pref.get("kinship", 0.0))
    else:
        arr = np.asarray(chooser_pref, dtype=np.float32).ravel()
        w = {k: float(arr[idx]) if idx < len(arr) else 0.0 for idx, k in enumerate(PREF_KEYS)}
        w_kin = float(arr[6]) if len(arr) > 6 else 0.0

    # Parse candidate traits
    if isinstance(observed_candidates, dict):
        health = np.asarray(observed_candidates.get("health", 0.0), dtype=np.float32)
        wealth = np.asarray(
            observed_candidates.get("wealth", observed_candidates.get("energy", 0.0)),
            dtype=np.float32,
        )
        comp = np.asarray(
            observed_candidates.get("competence", observed_candidates.get("comp", 0.0)),
            dtype=np.float32,
        )
        prest = np.asarray(observed_candidates.get("prestige", 0.0), dtype=np.float32)
        sim = np.asarray(observed_candidates.get("similarity", 0.0), dtype=np.float32)
        nov = np.asarray(observed_candidates.get("novelty", 0.0), dtype=np.float32)
    else:
        c_mat = np.asarray(observed_candidates, dtype=np.float32)
        if c_mat.ndim == 1:
            c_mat = c_mat[None, :]
        health = c_mat[:, 0] if c_mat.shape[1] > 0 else 0.0
        wealth = c_mat[:, 1] if c_mat.shape[1] > 1 else 0.0
        comp = c_mat[:, 2] if c_mat.shape[1] > 2 else 0.0
        prest = c_mat[:, 3] if c_mat.shape[1] > 3 else 0.0
        sim = c_mat[:, 4] if c_mat.shape[1] > 4 else 0.0
        nov = c_mat[:, 5] if c_mat.shape[1] > 5 else 0.0

    bonus = np.asarray(expression_deviation_bonus, dtype=np.float32)

    scores = (
        w["health"] * health
        + w["wealth"] * wealth
        + w["competence"] * comp
        + w["prestige"] * prest
        + w["similarity"] * sim
        + w["novelty"] * (nov + bonus)
    )

    if kinship is not None and w_kin != 0.0:
        k_arr = np.asarray(kinship, dtype=np.float32)
        scores = scores + w_kin * k_arr

    return np.asarray(scores, dtype=np.float32)


def choose_mate(
    scores: Sequence[float] | np.ndarray,
    kinship: Sequence[float] | np.ndarray,
    courtship_cost_budget: float,
    rng: np.random.Generator | np.random.RandomState | None = None,
    k: float = 2.0,
    temperature: float = 1.0,
    courtship_cost: float = 1.0,
) -> int:
    """Select a mate index from candidates using softmax noise and kin penalty.

    Penalty term = k * kinship^2 (penalizes inbreeding without an absolute ban).

    Args:
        scores: array of candidate mate_scores.
        kinship: array of estimated relatedness to candidates in [0..1].
        courtship_cost_budget: agent's available energy/budget for courtship.
        rng: random number generator.
        k: kinship penalty coefficient.
        temperature: softmax exploration temperature.
        courtship_cost: minimum required budget to proceed with courtship.

    Returns:
        Index of chosen candidate in [0, len(scores)-1], or -1 if no candidate
        is affordable or chosen.
    """
    s_arr = np.asarray(scores, dtype=np.float64)
    if len(s_arr) == 0:
        return -1

    if courtship_cost_budget <= 0.0 or courtship_cost_budget < courtship_cost:
        return -1

    k_arr = np.asarray(kinship, dtype=np.float64)
    penalty = k * (k_arr ** 2)
    adj_scores = s_arr - penalty

    probs = softmax(adj_scores, temperature=temperature)

    if rng is None:
        rng = np.random.default_rng()

    if hasattr(rng, "choice"):
        choice = int(rng.choice(len(probs), p=probs))
    else:
        choice = int(np.random.choice(len(probs), p=probs))

    return choice
