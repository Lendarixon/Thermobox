"""Tests for decision-side thermal physics (Card G).

Tests: comfort peaks at T_opt, gradient moves toward comfort,
noise reduces choice quality, insulation lowers expected stress, determinism.
"""
from __future__ import annotations

import numpy as np
import pytest

from thermobox.contracts import PROP_DIM, P_DENSITY, P_HARDNESS
from thermobox.physics.thermal_decide import (
    CHOICE_STAY,
    expected_stress_cost,
    move_utility_gradient,
    perceive_temperature,
    shelter_value,
    thermal_comfort,
)


class LocalThermalFieldStub:
    """Local stub for ThermalField without depending on sibling modules."""

    def __init__(self, t_array: np.ndarray):
        self.T = np.asarray(t_array, dtype=np.float32)

    def T_at(self, cell: int) -> float:
        return float(self.T.ravel()[cell])


class LocalElementTableStub:
    """Local stub for ElementTable properties."""

    def __init__(self, density: float = 0.8, hardness: float = 0.2, cp: float = 1.2):
        self.density = density
        self.hardness = hardness
        self.cp = cp


def test_thermal_comfort_peaks_at_t_opt():
    """Thermal comfort must peak uniquely at T_opt with value 1.0."""
    t_opts = [0.6, 1.0, 1.5, 2.0]
    t_widths = [0.1, 0.3, 0.5]

    for t_opt in t_opts:
        for t_width in t_widths:
            # Value at peak must be exactly 1.0
            peak_val = thermal_comfort(t_opt, t_opt, t_width)
            assert np.isclose(peak_val, 1.0), f"Peak at {t_opt} was {peak_val}"

            # Any deviation from t_opt strictly decreases comfort
            for delta in [0.05, 0.1, 0.2, 0.5]:
                c_above = thermal_comfort(t_opt + delta, t_opt, t_width)
                c_below = thermal_comfort(t_opt - delta, t_opt, t_width)

                assert 0.0 <= c_above < 1.0
                assert 0.0 <= c_below < 1.0
                # Symmetric Gaussian around t_opt
                assert np.isclose(c_above, c_below, atol=1e-5)

            # Monotonic decrease as distance grows
            dists = [0.05, 0.1, 0.2, 0.4]
            vals = [thermal_comfort(t_opt + d, t_opt, t_width) for d in dists]
            for i in range(len(vals) - 1):
                assert vals[i] > vals[i + 1]

    # Vectorized / array broadcasting test
    t_arr = np.linspace(0.5, 1.5, 11, dtype=np.float32)
    c_arr = thermal_comfort(t_arr, 1.0, 0.2)
    assert c_arr.shape == (11,)
    assert np.all(c_arr >= 0.0) and np.all(c_arr <= 1.0)
    assert c_arr[5] == np.max(c_arr)  # Middle is 1.0


def test_move_utility_gradient_moves_toward_comfort():
    """Agents prefer cells nearer their T_opt (gradient moves toward comfort)."""
    t_opt = 1.2
    t_width = 0.3
    risk = 0.5

    # Current cell is cold (T=0.8). Neighbors:
    # 0: 0.7 (colder, worse)
    # 1: 1.2 (exactly T_opt, best!)
    # 2: 0.9 (warmer, better than here)
    # 3: 0.8 (same as here)
    t_here = 0.8
    t_neighbors = [0.7, 1.2, 0.9, 0.8]

    u = move_utility_gradient(t_here, t_neighbors, t_opt, t_width, risk)
    assert u.shape == (5,)

    # Neighbor 1 has highest utility
    assert np.argmax(u) == 1
    # Moving to neighbor 1 is strictly better than staying
    assert u[1] > u[CHOICE_STAY]
    # Staying is better than moving to a colder cell (0.7)
    assert u[CHOICE_STAY] > u[0]
    # Staying is better than moving to an identical cell (0.8) due to move cost
    assert u[CHOICE_STAY] > u[3]

    # When already at optimal temperature, stay must be preferred
    t_here_opt = 1.2
    t_neighbors_subopt = [1.1, 1.3, 1.0, 1.4]
    u_at_opt = move_utility_gradient(t_here_opt, t_neighbors_subopt, t_opt, t_width, risk)
    assert np.argmax(u_at_opt) == CHOICE_STAY
    assert u_at_opt[CHOICE_STAY] > np.max(u_at_opt[:4])


def test_move_utility_gradient_batch():
    """Batch calculation of move utility gradients for N agents."""
    n = 10
    t_here = np.full(n, 1.0, dtype=np.float32)
    t_neighbors = np.tile([0.8, 1.2, 1.0, 0.9], (n, 1)).astype(np.float32)
    t_opt = np.full(n, 1.2, dtype=np.float32)
    t_width = np.full(n, 0.3, dtype=np.float32)
    risk = np.linspace(0.1, 0.9, n, dtype=np.float32)

    u_batch = move_utility_gradient(t_here, t_neighbors, t_opt, t_width, risk)
    assert u_batch.shape == (n, 5)

    # For all agents, neighbor 1 (T=1.2) is optimal
    best_choices = np.argmax(u_batch, axis=1)
    assert np.all(best_choices == 1)

    # Higher risk tolerance decreases movement penalty, raising move utility
    assert u_batch[-1, 1] > u_batch[0, 1]


def test_noise_reduces_choice_quality():
    """Sensory noise degrades temperature perception and choice quality."""
    t_opt = 1.2
    t_width = 0.3
    risk = 0.5

    # True field where neighbor 1 is optimal (T=1.2), others are worse
    t_here = 0.9
    true_neighbors = np.array([0.8, 1.2, 0.9, 0.7], dtype=np.float32)

    n_trials = 200

    # 1. High perception fidelity (percept = 1.0 -> zero noise)
    rng_clean = np.random.default_rng(12345)
    perfect_choices = []
    for _ in range(n_trials):
        p_here = perceive_temperature(t_here, percept=1.0, rng=rng_clean)
        p_neigh = np.array([
            perceive_temperature(true_neighbors[i], percept=1.0, rng=rng_clean)
            for i in range(4)
        ])
        u = move_utility_gradient(p_here, p_neigh, t_opt, t_width, risk)
        perfect_choices.append(np.argmax(u))

    perfect_accuracy = np.mean(np.array(perfect_choices) == 1)
    # Zero noise must pick the optimal move 100% of the time
    assert perfect_accuracy == 1.0

    # 2. Low perception fidelity (percept = 0.0 -> high noise)
    rng_noisy = np.random.default_rng(12345)
    noisy_choices = []
    noisy_comforts = []
    for _ in range(n_trials):
        p_here = perceive_temperature(t_here, percept=0.0, rng=rng_noisy, base_noise=0.4)
        p_neigh = np.array([
            perceive_temperature(true_neighbors[i], percept=0.0, rng=rng_noisy, base_noise=0.4)
            for i in range(4)
        ])
        u = move_utility_gradient(p_here, p_neigh, t_opt, t_width, risk)
        choice = np.argmax(u)
        noisy_choices.append(choice)

        chosen_t = t_here if choice == CHOICE_STAY else true_neighbors[choice]
        noisy_comforts.append(thermal_comfort(chosen_t, t_opt, t_width))

    noisy_accuracy = np.mean(np.array(noisy_choices) == 1)
    # Noise significantly degrades choice quality
    assert noisy_accuracy < 0.85, f"Noisy accuracy too high: {noisy_accuracy}"
    assert np.mean(noisy_comforts) < 1.0


def test_insulation_lowers_expected_stress():
    """Carried matter insulation lowers expected thermal stress cost."""
    t_env = 2.0
    t_opt = 1.0
    t_width = 0.4
    dt = 1.0

    stress_uninsulated = expected_stress_cost(t_env, t_opt, t_width, dt)
    assert stress_uninsulated > 0.0

    # 1. Insulation factor float
    stress_insulated_factor = expected_stress_cost(
        t_env, t_opt, t_width, dt, insulation=0.5
    )
    assert stress_insulated_factor < stress_uninsulated
    assert np.isclose(stress_insulated_factor, stress_uninsulated * 0.5)

    # 2. Insulation properties dict
    props_good = {"density": 0.9, "hardness": 0.1, "cp": 1.5}  # Low conductivity proxy, high density
    stress_good = expected_stress_cost(t_env, t_opt, t_width, dt, insulation=props_good)
    assert stress_good < stress_uninsulated

    props_poor = {"density": 0.2, "hardness": 0.8, "cp": 0.5}  # High conductivity proxy, low density
    stress_poor = expected_stress_cost(t_env, t_opt, t_width, dt, insulation=props_poor)
    assert stress_good < stress_poor < stress_uninsulated

    # 3. Insulation properties ndarray (PROP_DIM)
    props_arr = np.zeros(PROP_DIM, dtype=np.float32)
    props_arr[P_DENSITY] = 0.8
    props_arr[P_HARDNESS] = 0.2
    stress_arr = expected_stress_cost(t_env, t_opt, t_width, dt, insulation=props_arr)
    assert stress_arr < stress_uninsulated


def test_shelter_value_properties():
    """Shelter value responds physically to density, conductivity, cp, and delta T."""
    t_env = 1.8
    t_opt = 1.0

    # At optimal temperature, shelter value is 0
    assert shelter_value({"density": 0.8, "hardness": 0.2}, t_opt, t_opt) == 0.0

    # Away from optimal, shelter value is positive
    val_base = shelter_value({"density": 0.5, "hardness": 0.5, "cp": 1.0}, t_env, t_opt)
    assert val_base > 0.0

    # Higher density increases shelter value
    val_high_density = shelter_value({"density": 0.9, "hardness": 0.5, "cp": 1.0}, t_env, t_opt)
    assert val_high_density > val_base

    # Lower conductivity proxy (lower hardness) increases shelter value
    val_low_cond = shelter_value({"density": 0.5, "hardness": 0.1, "cp": 1.0}, t_env, t_opt)
    assert val_low_cond > val_base

    # Higher cp increases shelter value
    val_high_cp = shelter_value({"density": 0.5, "hardness": 0.5, "cp": 2.5}, t_env, t_opt)
    assert val_high_cp > val_base

    # Test with stub object
    stub = LocalElementTableStub(density=0.8, hardness=0.2, cp=1.2)
    val_stub = shelter_value(stub, t_env, t_opt)
    assert val_stub > 0.0


def test_perceive_temperature_modes():
    """perceive_temperature supports field arrays, objects, and scalar cells."""
    # 1D array field
    field = np.array([0.5, 1.0, 1.5, 2.0], dtype=np.float32)
    p_exact = perceive_temperature(field, cells=2, percept=1.0)
    assert np.isclose(p_exact, 1.5)

    p_batch = perceive_temperature(field, cells=[0, 1, 2, 3], percept=1.0)
    assert np.allclose(p_batch, field)

    # Stub field object with .T and .T_at
    stub_field = LocalThermalFieldStub(np.array([[0.5, 1.0], [1.5, 2.0]]))
    p_stub = perceive_temperature(stub_field, cells=3, percept=1.0)
    assert np.isclose(p_stub, 2.0)

    # Gene byte input (255 = full perception, 0 = minimum)
    p_gene = perceive_temperature(field, cells=1, percept=255, percept_scale="gene")
    assert np.isclose(p_gene, 1.0)


def test_determinism():
    """All calculations must be strictly deterministic given identical seed/inputs."""
    seed = 429496729

    field = np.array([0.8, 1.1, 1.4, 1.7], dtype=np.float32)
    rng1 = np.random.default_rng(seed)
    rng2 = np.random.default_rng(seed)

    perc1 = perceive_temperature(field, cells=[0, 1, 2, 3], percept=0.3, rng=rng1)
    perc2 = perceive_temperature(field, cells=[0, 1, 2, 3], percept=0.3, rng=rng2)
    assert np.all(perc1 == perc2)

    # Pure decision functions are bitwise identical
    u1 = move_utility_gradient(1.0, [0.8, 1.2, 0.9, 1.1], 1.1, 0.3, risk=0.4)
    u2 = move_utility_gradient(1.0, [0.8, 1.2, 0.9, 1.1], 1.1, 0.3, risk=0.4)
    assert np.array_equal(u1, u2)

    c1 = thermal_comfort(1.15, 1.2, 0.25)
    c2 = thermal_comfort(1.15, 1.2, 0.25)
    assert c1 == c2

    s1 = shelter_value({"density": 0.7, "hardness": 0.3}, 1.5, 1.0)
    s2 = shelter_value({"density": 0.7, "hardness": 0.3}, 1.5, 1.0)
    assert s1 == s2
