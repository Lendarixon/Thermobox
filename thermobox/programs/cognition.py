"""Cognitive limits, physiological modulation of interpreter, and heritable reflexes.

Implements Card V6 of the program-agent architecture:
- Physical state and genes modulate program interpreter capacity:
  budget, max_len, sensor_noise, corruption_p, brain_cost.
- Metabolic cost (brain_cost) is convex in budget and scales with max_len.
- Heritable reflexes (ReflexTable) encoded in genome bytes.
- Reflex priority triggers on physical state (pain, hunger, thermal, threat).
- Override costs for learned programs to suppress instincts.
"""
from __future__ import annotations

import numpy as np

try:
    from .vm import OPS, OP_NAMES
except ImportError:
    OPS = {
        "NOP": 0,
        "JMP": 1,
        "JZ": 2,
        "JNZ": 3,
        "LOOP": 4,
        "HALT": 5,
        "SET": 6,
        "ADD": 7,
        "SUB": 8,
        "MUL": 9,
        "CMP_LT": 10,
        "CMP_GT": 11,
        "MOV": 12,
        "SENSE_SELF": 13,
        "SENSE_CELL": 14,
        "SENSE_NEIGH": 15,
        "SENSE_AGENT": 16,
        "SENSE_HELD": 17,
        "MOVE": 18,
        "MOVE_GRAD": 19,
        "TAKE": 20,
        "PUT": 21,
        "EAT": 22,
        "COMBINE": 23,
        "HEAT": 24,
        "GIVE": 25,
        "SEIZE": 26,
        "EMIT": 27,
        "IMITATE": 28,
        "REST": 29,
    }
    OP_NAMES = {v: k for k, v in OPS.items()}

from thermobox.contracts import (
    N_GENES,
    G_MEMCAP,
    G_LEARN,
    G_RISK,
    G_AGGR,
    G_METAB,
    G_TOXRES,
    G_LONGEV,
)

# Reflex constants
REFLEX_PAIN = 0
REFLEX_HUNGER = 1
REFLEX_THERMAL = 2
REFLEX_THREAT = 3
N_REFLEXES = 4
MAX_REFLEX_LEN = 6
REFLEX_GENOME_BYTES = N_REFLEXES * MAX_REFLEX_LEN * 4  # 96 bytes

REFLEX_NAMES: dict[int, str] = {
    REFLEX_PAIN: "pain",
    REFLEX_HUNGER: "hunger",
    REFLEX_THERMAL: "thermal",
    REFLEX_THREAT: "threat",
}

DEFAULT_BASE_THRESHOLDS = np.array([0.5, 0.5, 0.5, 0.5], dtype=np.float32)


def compute_brain_cost(
    budget: np.ndarray | int,
    max_len: np.ndarray | int,
    c0: float = 0.05,
) -> np.ndarray:
    """Compute convex metabolic cost of cognitive capability.

    energy per tick = c0 * budget * (1 + max_len/32), convex in budget.
    We implement convex scaling as:
        cost = c0 * (budget + (budget^2) / 16.0) * (1 + max_len / 32)
    ensuring strictly positive and convex metabolic expenditure.
    """
    b = np.asarray(budget, dtype=np.float32)
    m = np.asarray(max_len, dtype=np.float32)
    convex_b = b + (b ** 2) / 16.0
    cost = float(c0) * convex_b * (1.0 + m / 32.0)
    return np.asarray(cost, dtype=np.float32)


def cognitive_limits(
    energy: float | np.ndarray,
    health: float | np.ndarray,
    T_body: float | np.ndarray,
    T_opt: float | np.ndarray,
    toxin_load: float | np.ndarray,
    damage: float | np.ndarray,
    genes_uint8: np.ndarray,
    c0: float = 0.05,
) -> dict[str, np.ndarray]:
    """Calculate physiological limits on the program interpreter for N agents.

    Parameters
    ----------
    energy : float or array of shape [N]
        Current fuel / energy reserves.
    health : float or array of shape [N]
        Integrity / health level (0..1).
    T_body : float or array of shape [N]
        Body temperature.
    T_opt : float or array of shape [N]
        Optimal operating temperature.
    toxin_load : float or array of shape [N]
        Accumulated toxic chemical load (>= 0).
    damage : float or array of shape [N]
        Accumulated physical structural wear/damage (>= 0).
    genes_uint8 : np.ndarray
        Genome bytes array of shape [N, 16] (or [16,] for single agent).
    c0 : float, optional
        Metabolic brain cost base coefficient (default 0.05).

    Returns
    -------
    dict[str, np.ndarray]
        - budget: instructions per decision, int 1..16.
        - max_len: usable program length 4..32 from memory gene and health.
        - sensor_noise: sigma added to sensed values, rises with toxin/damage/exhaustion.
        - corruption_p: probability an instruction is replaced by random valid one.
        - brain_cost: energy per tick, convex in budget and positive.
    """
    g = np.asarray(genes_uint8, dtype=np.uint8)
    was_1d = (g.ndim == 1)
    if was_1d:
        g = g.reshape(1, -1)
    if g.ndim != 2 or g.shape[1] != N_GENES:
        raise ValueError(f"genes_uint8 must have shape [N, {N_GENES}], got {g.shape}")
    n = g.shape[0]

    def _align(val, default: float = 0.0) -> np.ndarray:
        if val is None:
            return np.full(n, default, dtype=np.float32)
        arr = np.asarray(val, dtype=np.float32)
        if arr.ndim == 0:
            return np.full(n, float(arr), dtype=np.float32)
        if arr.shape[0] != n:
            return np.broadcast_to(arr, (n,)).astype(np.float32)
        return arr

    e_arr = _align(energy, 20.0)
    h_arr = np.clip(_align(health, 1.0), 0.0, 1.0)
    tb_arr = _align(T_body, 1.0)
    to_arr = _align(T_opt, 1.0)
    tox_arr = np.maximum(0.0, _align(toxin_load, 0.0))
    dmg_arr = np.maximum(0.0, _align(damage, 0.0))

    g_memcap = g[:, G_MEMCAP].astype(np.float32) / 255.0
    g_learn = g[:, G_LEARN].astype(np.float32) / 255.0
    g_toxres = g[:, G_TOXRES].astype(np.float32) / 255.0

    # 1. Hunger factor: fuel low relative to nominal reserve (20.0)
    hunger = np.clip(1.0 - e_arr / 20.0, 0.0, 1.0)

    # 2. Thermal stress (fever and cold deviation from optimum)
    thermal_dev = np.abs(tb_arr - to_arr)
    thermal_stress = np.clip(thermal_dev / 0.5, 0.0, 1.0)
    fever = np.maximum(0.0, tb_arr - to_arr)

    # 3. Toxin stress (mitigated by toxin resistance gene)
    toxin_factor = np.clip(tox_arr / (2.0 + 3.0 * g_toxres), 0.0, 1.0)

    # 4. Damage factor
    damage_factor = np.clip(dmg_arr / 5.0, 0.0, 1.0)

    # Budget: int 1..16
    # Falls with hunger, fever/cold, toxin, damage; rises with learn/memory genes
    base_budget = 4.0 + 12.0 * (0.6 * g_learn + 0.4 * g_memcap)
    impairment = 1.0 - (
        0.35 * hunger
        + 0.25 * thermal_stress
        + 0.25 * toxin_factor
        + 0.25 * damage_factor
        + 0.30 * (1.0 - h_arr)
    )
    impairment = np.clip(impairment, 0.0625, 1.0)
    budget = np.clip(np.round(base_budget * impairment), 1, 16).astype(np.int32)

    # Max length: usable program length 4..32 from memory gene and health
    raw_len = 4.0 + 28.0 * g_memcap * (0.2 + 0.8 * h_arr)
    max_len = np.clip(np.round(raw_len), 4, 32).astype(np.int32)

    # Sensor noise: sigma added to sensed values, rises with toxin/damage/exhaustion
    # Exhaustion = hunger
    sensor_noise = (
        0.01 + 0.05 * hunger + 0.08 * tox_arr + 0.06 * dmg_arr
    ).astype(np.float32)

    # Corruption probability: rises with toxin/damage/fever
    p_linear = 0.03 * fever + 0.04 * tox_arr + 0.03 * dmg_arr
    corruption_p = np.clip(1.0 - np.exp(-p_linear), 0.0, 1.0).astype(np.float32)

    # Brain cost: c0 * budget * (1 + max_len/32), convex in budget
    brain_cost = compute_brain_cost(budget, max_len, c0=c0)

    return {
        "budget": budget,
        "max_len": max_len,
        "sensor_noise": sensor_noise,
        "corruption_p": corruption_p,
        "brain_cost": brain_cost,
    }


def reflex_priority(
    state: dict | np.ndarray,
    genes_uint8: np.ndarray | None = None,
    thresholds: np.ndarray | None = None,
) -> np.ndarray | int:
    """Evaluate physical state triggers and determine the active reflex index.

    Triggers:
        0: Pain (damage rate)
        1: Hunger (fuel low)
        2: Thermal stress (cold/heat stress)
        3: Threat (nearby stronger agent)

    Parameters
    ----------
    state : dict or np.ndarray
        Either:
        - dict with keys ('pain', 'damage_rate', 'hunger', 'fuel', 'energy',
          'thermal', 'thermal_stress', 'T_body', 'T_opt', 'threat', 'nearby_stronger')
        - np.ndarray of shape [4] or [N, 4] with trigger intensities.
    genes_uint8 : np.ndarray, optional
        Genome bytes array [N, 16] or [16,] determining individual trigger thresholds.
    thresholds : np.ndarray, optional
        Custom trigger thresholds [4] or [N, 4].

    Returns
    -------
    np.ndarray or int
        Active reflex index (0..3) if trigger exceeds threshold, or -1 if no reflex
        is active (learned program runs).
    """
    is_dict = isinstance(state, dict)
    single_agent = False

    if is_dict:
        pain_val = state.get("pain", state.get("damage_rate", state.get("damage", 0.0)))
        if "hunger" in state:
            hunger_val = state["hunger"]
        elif "fuel" in state:
            fuel = np.asarray(state["fuel"], dtype=np.float32)
            hunger_val = np.maximum(0.0, 5.0 - fuel) / 5.0
        elif "energy" in state:
            energy = np.asarray(state["energy"], dtype=np.float32)
            hunger_val = np.maximum(0.0, 5.0 - energy) / 5.0
        else:
            hunger_val = 0.0

        if "thermal" in state:
            thermal_val = state["thermal"]
        elif "thermal_stress" in state:
            thermal_val = state["thermal_stress"]
        elif "cold_heat_stress" in state:
            thermal_val = state["cold_heat_stress"]
        elif "T_body" in state and "T_opt" in state:
            thermal_val = np.abs(np.asarray(state["T_body"], dtype=np.float32) - np.asarray(state["T_opt"], dtype=np.float32))
        else:
            thermal_val = 0.0

        threat_val = state.get("threat", state.get("nearby_stronger", 0.0))

        # Check dimensions
        for v in (pain_val, hunger_val, thermal_val, threat_val):
            arr = np.asarray(v)
            if arr.ndim > 0 and arr.shape[0] > 1:
                n = arr.shape[0]
                break
        else:
            if genes_uint8 is not None and np.asarray(genes_uint8).ndim == 2:
                n = np.asarray(genes_uint8).shape[0]
            else:
                n = 1
                single_agent = True

        def _to_arr(x):
            arr = np.asarray(x, dtype=np.float32)
            if arr.ndim == 0:
                return np.full(n, float(arr), dtype=np.float32)
            if arr.shape[0] != n:
                return np.broadcast_to(arr, (n,)).astype(np.float32)
            return arr

        triggers = np.zeros((n, 4), dtype=np.float32)
        triggers[:, 0] = _to_arr(pain_val)
        triggers[:, 1] = _to_arr(hunger_val)
        triggers[:, 2] = _to_arr(thermal_val)
        triggers[:, 3] = _to_arr(threat_val)

    else:
        st = np.asarray(state, dtype=np.float32)
        if st.ndim == 1:
            if st.shape[0] != 4:
                raise ValueError(f"1D state array must have length 4, got {st.shape[0]}")
            triggers = st.reshape(1, 4)
            n = 1
            single_agent = True
        elif st.ndim == 2:
            if st.shape[1] != 4:
                raise ValueError(f"2D state array must have shape [N, 4], got {st.shape}")
            triggers = st
            n = st.shape[0]
        else:
            raise ValueError(f"State array must be 1D or 2D, got shape {st.shape}")

    # Compute gene-dependent thresholds
    if thresholds is not None:
        th = np.asarray(thresholds, dtype=np.float32)
        if th.ndim == 1:
            th = np.broadcast_to(th, (n, 4))
    else:
        th = np.broadcast_to(DEFAULT_BASE_THRESHOLDS, (n, 4)).copy()
        if genes_uint8 is not None:
            g = np.asarray(genes_uint8, dtype=np.uint8)
            if g.ndim == 1:
                g = g.reshape(1, -1)
            if g.shape[0] == n and g.shape[1] >= N_GENES:
                g_risk = g[:, G_RISK].astype(np.float32) / 255.0
                g_aggr = g[:, G_AGGR].astype(np.float32) / 255.0
                g_metab = g[:, G_METAB].astype(np.float32) / 255.0
                g_toxres = g[:, G_TOXRES].astype(np.float32) / 255.0

                th[:, 0] = DEFAULT_BASE_THRESHOLDS[0] * (0.5 + g_risk)
                th[:, 1] = DEFAULT_BASE_THRESHOLDS[1] * (1.5 - 0.5 * g_metab)
                th[:, 2] = DEFAULT_BASE_THRESHOLDS[2] * (0.5 + g_toxres)
                th[:, 3] = DEFAULT_BASE_THRESHOLDS[3] * (0.5 + 0.8 * g_aggr)

    excess = triggers - th
    active_mask = (excess > 0.0)

    # Relative excess selects the highest urgency reflex among those exceeding threshold
    rel_excess = np.where(active_mask, excess / np.maximum(1e-4, th), -1e9)
    best_reflex = np.argmax(rel_excess, axis=1).astype(np.int32)
    has_active = np.any(active_mask, axis=1)
    result = np.where(has_active, best_reflex, -1).astype(np.int32)

    if single_agent:
        return int(result[0])
    return result


def override_cost(
    active_reflex: int | np.ndarray | dict,
    state: dict | np.ndarray | None = None,
    genes_uint8: np.ndarray | None = None,
    base_cost: float = 1.0,
) -> np.ndarray | float:
    """Compute extra energy cost for overriding an instinctual reflex.

    When an active reflex is overridden by a learned program, cortical control
    demands metabolic energy (> 0).

    Parameters
    ----------
    active_reflex : int, array, or dict
        Active reflex index (0..3, or -1 if none). If a state dict is passed,
        reflex_priority is evaluated first.
    state : dict or np.ndarray, optional
        Physical state (adds urgency scaling to override cost if provided).
    genes_uint8 : np.ndarray, optional
        Genome bytes array.
    base_cost : float, optional
        Baseline override energy cost (default 1.0).

    Returns
    -------
    float or np.ndarray
        Energy cost to override reflex (> 0 when active, 0.0 when no reflex active).
    """
    if isinstance(active_reflex, dict):
        active = reflex_priority(active_reflex, genes_uint8)
    else:
        active = active_reflex

    if isinstance(active, (int, np.integer)):
        if active < 0:
            return 0.0
        cost = float(base_cost)
        if state is not None and isinstance(state, dict):
            # Scale cost with urgency if state is known
            name = REFLEX_NAMES.get(int(active), "")
            val = float(state.get(name, 0.0))
            cost += 0.5 * max(0.0, val)
        return float(cost)

    arr = np.asarray(active, dtype=np.int32)
    costs = np.where(arr >= 0, float(base_cost), 0.0).astype(np.float32)
    return costs


def mutate_reflex(
    genome_bytes: np.ndarray | bytes | list,
    rng: np.random.Generator | int | None = None,
    mutation_rate: float = 0.05,
) -> np.ndarray:
    """Mutate the reflex genome bytes region with per-byte mutation rate.

    Parameters
    ----------
    genome_bytes : array-like or bytes
        Reflex genome bytes (shape [96] or [N, 96]).
    rng : np.random.Generator or int, optional
        RNG for reproducible mutations.
    mutation_rate : float, optional
        Probability of each byte being mutated (default 0.05).

    Returns
    -------
    np.ndarray
        Mutated copy of genome bytes (uint8).
    """
    if isinstance(rng, (int, np.integer)):
        generator = np.random.default_rng(rng)
    elif rng is None:
        generator = np.random.default_rng()
    else:
        generator = rng

    arr = np.array(genome_bytes, dtype=np.uint8, copy=True)
    mask = generator.random(arr.shape) < mutation_rate
    random_bytes = generator.integers(0, 256, size=arr.shape, dtype=np.uint8)
    arr[mask] = random_bytes[mask]
    return arr


def corrupt_program(
    programs: np.ndarray,
    corruption_p: float | np.ndarray,
    rng: np.random.Generator | int | None = None,
) -> np.ndarray:
    """Replace program instructions with random valid instructions based on corruption_p.

    Deterministic with a seeded RNG.

    Parameters
    ----------
    programs : np.ndarray
        Program array of shape [L, 4] or [N, L, 4], dtype int16.
    corruption_p : float or np.ndarray
        Probability of instruction corruption (scalar or [N]).
    rng : np.random.Generator or int, optional
        Seeded RNG for determinism.

    Returns
    -------
    np.ndarray
        Corrupted copy of programs [..., L, 4] with dtype int16.
    """
    if isinstance(rng, (int, np.integer)):
        generator = np.random.default_rng(rng)
    elif rng is None:
        generator = np.random.default_rng()
    else:
        generator = rng

    progs = np.array(programs, dtype=np.int16, copy=True)
    n_ops = len(OPS)

    if progs.ndim == 2:
        L = progs.shape[0]
        p = float(corruption_p)
        mask = generator.random(L) < p
        if np.any(mask):
            k = int(np.sum(mask))
            progs[mask, 0] = generator.integers(0, n_ops, size=k, dtype=np.int16)
            progs[mask, 1] = generator.integers(0, 8, size=k, dtype=np.int16)
            progs[mask, 2] = generator.integers(0, 16, size=k, dtype=np.int16)
            progs[mask, 3] = generator.integers(0, 16, size=k, dtype=np.int16)
        return progs

    elif progs.ndim == 3:
        N, L = progs.shape[0], progs.shape[1]
        p_arr = np.asarray(corruption_p, dtype=np.float32)
        if p_arr.ndim == 0:
            p_mat = np.full((N, 1), float(p_arr), dtype=np.float32)
        elif p_arr.ndim == 1:
            p_mat = p_arr[:, None]
        else:
            p_mat = p_arr
        p_mat = np.broadcast_to(p_mat, (N, 1))
        mask = generator.random((N, L)) < p_mat
        if np.any(mask):
            k = int(np.sum(mask))
            rand_ops = generator.integers(0, n_ops, size=k, dtype=np.int16)
            rand_a = generator.integers(0, 8, size=k, dtype=np.int16)
            rand_b = generator.integers(0, 16, size=k, dtype=np.int16)
            rand_c = generator.integers(0, 16, size=k, dtype=np.int16)
            progs[mask, 0] = rand_ops
            progs[mask, 1] = rand_a
            progs[mask, 2] = rand_b
            progs[mask, 3] = rand_c
        return progs

    else:
        raise ValueError(f"programs must have shape [L, 4] or [N, L, 4], got {progs.shape}")


def apply_sensor_noise(
    sensed_values: np.ndarray,
    sigma: float | np.ndarray,
    rng: np.random.Generator | int | None = None,
) -> np.ndarray:
    """Add Gaussian sensor noise N(0, sigma^2) to sensed values.

    Deterministic with a seeded RNG.
    """
    if isinstance(rng, (int, np.integer)):
        generator = np.random.default_rng(rng)
    elif rng is None:
        generator = np.random.default_rng()
    else:
        generator = rng

    s = np.asarray(sensed_values, dtype=np.float32)
    sig = np.asarray(sigma, dtype=np.float32)
    noise = generator.normal(0.0, 1.0, size=s.shape).astype(np.float32) * sig
    return s + noise


class ReflexTable:
    """Small heritable programs (ROM, up to 4 programs of length <= 6).

    Stored in the genome bytes region reserved by the caller (96 bytes).

    Reflex indices:
        0: REFLEX_PAIN (triggered by damage rate)
        1: REFLEX_HUNGER (triggered by fuel low)
        2: REFLEX_THERMAL (triggered by cold/heat stress)
        3: REFLEX_THREAT (triggered by nearby stronger agent)
    """

    def __init__(self, programs: np.ndarray):
        arr = np.asarray(programs, dtype=np.int16)
        if arr.ndim == 3:
            if arr.shape != (N_REFLEXES, MAX_REFLEX_LEN, 4):
                raise ValueError(
                    f"Single-agent reflex programs must have shape ({N_REFLEXES}, {MAX_REFLEX_LEN}, 4), got {arr.shape}"
                )
            self.programs = arr
            self.is_batch = False
            self.n_agents = 1
        elif arr.ndim == 4:
            if arr.shape[1:] != (N_REFLEXES, MAX_REFLEX_LEN, 4):
                raise ValueError(
                    f"Batch reflex programs must have shape (N, {N_REFLEXES}, {MAX_REFLEX_LEN}, 4), got {arr.shape}"
                )
            self.programs = arr
            self.is_batch = True
            self.n_agents = arr.shape[0]
        else:
            raise ValueError(
                f"programs must have shape (4, 6, 4) or (N, 4, 6, 4), got {arr.shape}"
            )

    def __len__(self) -> int:
        return self.n_agents if self.is_batch else N_REFLEXES

    def __getitem__(self, idx):
        return self.programs[idx]

    def get_program(self, reflex_idx: int, agent_idx: int = 0) -> np.ndarray:
        """Return the [6, 4] instruction array for a given reflex index."""
        if self.is_batch:
            return self.programs[agent_idx, reflex_idx]
        return self.programs[reflex_idx]

    def to_genome(self) -> np.ndarray:
        """Convert reflex programs back to uint8 genome bytes [96] or [N, 96]."""
        raw = np.clip(self.programs, 0, 255).astype(np.uint8)
        if self.is_batch:
            return raw.reshape(self.n_agents, REFLEX_GENOME_BYTES)
        return raw.reshape(REFLEX_GENOME_BYTES)

    def mutate(
        self,
        rng: np.random.Generator | int | None = None,
        mutation_rate: float = 0.05,
    ) -> ReflexTable:
        """Return a mutated copy of this ReflexTable."""
        genome = self.to_genome()
        mutated_genome = mutate_reflex(genome, rng=rng, mutation_rate=mutation_rate)
        return reflex_from_genome(mutated_genome)

    def reflex_priority(
        self,
        state: dict | np.ndarray,
        genes_uint8: np.ndarray | None = None,
    ) -> np.ndarray | int:
        """Evaluate triggers on state and return active reflex index."""
        return reflex_priority(state, genes_uint8)

    def override_cost(
        self,
        active_reflex: int | np.ndarray | dict,
        state: dict | np.ndarray | None = None,
        genes_uint8: np.ndarray | None = None,
    ) -> np.ndarray | float:
        """Calculate override cost."""
        return override_cost(active_reflex, state, genes_uint8)

    @classmethod
    def default(cls, n_agents: int | None = None) -> ReflexTable:
        """Create default instinctual reflexes for N agents (or single agent if None)."""
        if n_agents is None:
            progs = np.zeros((N_REFLEXES, MAX_REFLEX_LEN, 4), dtype=np.int16)
            progs[REFLEX_PAIN, 0] = [OPS.get("REST", 29), 0, 0, 0]
            progs[REFLEX_HUNGER, 0] = [OPS.get("EAT", 22), 0, 0, 0]
            progs[REFLEX_THERMAL, 0] = [OPS.get("MOVE", 18), 0, 0, 0]
            progs[REFLEX_THREAT, 0] = [OPS.get("MOVE", 18), 0, 0, 0]
            return cls(progs)

        progs = np.zeros((n_agents, N_REFLEXES, MAX_REFLEX_LEN, 4), dtype=np.int16)
        # Pain: REST
        progs[:, REFLEX_PAIN, 0] = [OPS.get("REST", 29), 0, 0, 0]
        # Hunger: EAT
        progs[:, REFLEX_HUNGER, 0] = [OPS.get("EAT", 22), 0, 0, 0]
        # Thermal: MOVE
        progs[:, REFLEX_THERMAL, 0] = [OPS.get("MOVE", 18), 0, 0, 0]
        # Threat: MOVE
        progs[:, REFLEX_THREAT, 0] = [OPS.get("MOVE", 18), 0, 0, 0]
        return cls(progs)


def reflex_from_genome(genome_bytes: np.ndarray | bytes | list) -> ReflexTable:
    """Decode reflex genome bytes into a ReflexTable.

    Parameters
    ----------
    genome_bytes : array-like or bytes
        Genome bytes reserved for reflexes (length 96 for 1 agent, or [N, 96]).

    Returns
    -------
    ReflexTable
        ReflexTable instance wrapping instruction programs [4, 6, 4] or [N, 4, 6, 4].
    """
    if isinstance(genome_bytes, ReflexTable):
        return genome_bytes

    arr = np.asarray(genome_bytes, dtype=np.uint8)
    was_1d = (arr.ndim == 1)
    if was_1d:
        arr = arr.reshape(1, -1)

    n = arr.shape[0]
    total_bytes = arr.shape[1]

    if total_bytes < REFLEX_GENOME_BYTES:
        padded = np.zeros((n, REFLEX_GENOME_BYTES), dtype=np.uint8)
        padded[:, :total_bytes] = arr
        arr = padded
    elif total_bytes > REFLEX_GENOME_BYTES:
        arr = arr[:, :REFLEX_GENOME_BYTES]

    raw = arr.reshape(n, N_REFLEXES, MAX_REFLEX_LEN, 4)
    progs = np.zeros((n, N_REFLEXES, MAX_REFLEX_LEN, 4), dtype=np.int16)

    n_ops = len(OPS)
    progs[..., 0] = raw[..., 0] % n_ops
    progs[..., 1] = raw[..., 1] % 8
    progs[..., 2] = raw[..., 2].astype(np.int16)
    progs[..., 3] = raw[..., 3].astype(np.int16)

    if was_1d:
        return ReflexTable(progs[0])
    return ReflexTable(progs)
