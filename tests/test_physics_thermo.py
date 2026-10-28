"""Tests for thermobox/physics: elements and thermodynamics (Card P1).

Verifies:
- Periodic trends hold (monotonic and trend properties across seeds and n in {8, 16, 32})
- as_chem_arrays dtypes and ranges
- Configurational entropy sign and ln-based scaling
- Gibbs free energy sign flips with temperature for dS > 0
- Arrhenius reaction rates: monotone in T, decreasing in Ea
- Q10 > 1 for Ea > 0
- Equilibrium constant K monotone in dG
- Conduction strictly conserves total heat on an isolated field (no flux, no radiation)
- Steady state under constant solar and radiation approaches equilibrium (T converges)
- Body heat exchange relaxes to T_env and conserves heat (body + env)
- Determinism
"""
from __future__ import annotations

import numpy as np
import pytest

from thermobox.physics.elements import ElementTable, generate_elements
from thermobox.physics.thermo import (
    K_B,
    SIGMA,
    ThermalField,
    arrhenius,
    body_heat_exchange,
    entropy_change,
    equilibrium_constant,
    gibbs,
    q10,
)


# ---------------------------------------------------------------------------
# 1. Periodic trends and ElementTable tests
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("n", [8, 16, 32])
@pytest.mark.parametrize("seed", [0, 1, 42, 100, 2026])
def test_periodic_trends(n: int, seed: int):
    table = generate_elements(n, seed=seed)
    assert len(table) == n
    assert table.mass.dtype == np.float32
    assert table.radius.dtype == np.float32
    assert table.eneg.dtype == np.float32
    assert table.valence.dtype == np.int8
    assert table.cp.dtype == np.float32
    assert table.bond_scale.dtype == np.float32

    # Mass grows monotonically with element index
    assert np.all(np.diff(table.mass) > 0), "Mass must grow monotonically"

    # Specific heat falls with mass
    assert np.all(np.diff(table.cp) < 0), "Specific heat cp must fall with mass"

    # Valence is within 1..4
    assert np.all((table.valence >= 1) & (table.valence <= 4))

    # Within each complete period of 4 elements:
    n_periods = (n + 3) // 4
    for p in range(n_periods):
        idx = np.where(table.period == p)[0]
        if len(idx) == 4:
            # Valence rises 1..4 then repeats in subsequent periods
            assert np.array_equal(table.valence[idx], [1, 2, 3, 4])
            # Electronegativity rises across the period
            assert np.all(np.diff(table.eneg[idx]) > 0)
            # Radius shrinks across the period
            assert np.all(np.diff(table.radius[idx]) < 0)
            # Bond scale grows across the period
            assert np.all(np.diff(table.bond_scale[idx]) > 0)

    # Down each family (across periods):
    for f in range(4):
        idx = np.where(table.family == f)[0]
        if len(idx) > 1:
            # Electronegativity falls down period
            assert np.all(np.diff(table.eneg[idx]) < 0)
            # Radius grows down period
            assert np.all(np.diff(table.radius[idx]) > 0)
            # Bond scale falls down period
            assert np.all(np.diff(table.bond_scale[idx]) < 0)

    # Bond scale grows with electronegativity and falls with radius
    for i in range(n):
        for j in range(n):
            if table.eneg[i] > table.eneg[j] and table.radius[i] < table.radius[j]:
                assert table.bond_scale[i] > table.bond_scale[j]


def test_element_invalid_n():
    with pytest.raises(ValueError):
        generate_elements(7)
    with pytest.raises(ValueError):
        generate_elements(33)


def test_as_chem_arrays():
    for n in (8, 10, 16, 32):
        table = generate_elements(n, seed=42)
        mass, valence, eneg, rarity = table.as_chem_arrays()

        assert mass.dtype == np.float32
        assert valence.dtype == np.int8
        assert eneg.dtype == np.float32
        assert rarity.dtype == np.float32

        assert mass.shape == (n,)
        assert valence.shape == (n,)
        assert eneg.shape == (n,)
        assert rarity.shape == (n,)

        assert np.all((valence >= 1) & (valence <= 4))
        # Rarity decreasing with mass, strictly in 0.05..1.0
        assert np.all(rarity >= 0.05) and np.all(rarity <= 1.0)
        assert np.all(np.diff(rarity) < 0), "Rarity must decrease with mass"


# ---------------------------------------------------------------------------
# 2. Thermodynamics pure functions tests
# ---------------------------------------------------------------------------


def test_entropy_sign():
    # More particles after -> dS > 0
    dS_pos = entropy_change(1, 2, 2)
    assert dS_pos > 0.0

    # Fewer particles after -> dS < 0
    dS_neg = entropy_change(2, 1, 2)
    assert dS_neg < 0.0

    # Equal particles -> dS == 0
    dS_zero = entropy_change(2, 2, 4)
    assert dS_zero == 0.0

    # Vectorised
    nb = np.array([1, 2, 3])
    na = np.array([2, 1, 3])
    natoms = np.array([2, 2, 6])
    dS_vec = entropy_change(nb, na, natoms)
    assert dS_vec.shape == (3,)
    assert dS_vec[0] > 0.0
    assert dS_vec[1] < 0.0
    assert dS_vec[2] == 0.0

    # ln-based scaling with atom count
    dS_small = entropy_change(1, 2, 2)
    dS_large = entropy_change(1, 2, 20)
    assert dS_large > dS_small


def test_gibbs_sign_flips():
    # dG = dH - T * dS
    # For dH > 0 and dS > 0, dG is positive at low T and flips to negative at high T
    dH = 100.0
    dS = 2.0
    T_inversion = dH / dS  # 50.0

    dG_low = gibbs(dH, dS, T=30.0)
    dG_inv = gibbs(dH, dS, T=T_inversion)
    dG_high = gibbs(dH, dS, T=70.0)

    assert dG_low > 0.0
    assert np.isclose(dG_inv, 0.0)
    assert dG_high < 0.0

    # Vectorised
    T_arr = np.array([30.0, 50.0, 70.0])
    dG_vec = gibbs(dH, dS, T_arr)
    assert dG_vec[0] > 0.0
    assert np.isclose(dG_vec[1], 0.0)
    assert dG_vec[2] < 0.0


def test_arrhenius_monotonicity():
    # Monotone increasing in T for fixed Ea > 0
    Ea = 15.0
    T_vals = np.array([5.0, 10.0, 20.0, 50.0])
    rates_T = arrhenius(Ea, T_vals)
    assert np.all(np.diff(rates_T) > 0), "Rate must increase monotonically with T"

    # Monotone decreasing in Ea for fixed T > 0
    T = 10.0
    Ea_vals = np.array([2.0, 5.0, 10.0, 25.0])
    rates_Ea = arrhenius(Ea_vals, T)
    assert np.all(np.diff(rates_Ea) < 0), "Rate must decrease monotonically with Ea"

    # Extreme low / non-positive T
    assert arrhenius(Ea, 0.0) == 0.0
    assert arrhenius(Ea, -5.0) == 0.0


def test_q10_greater_than_one():
    # q10 is ratio of rates at T + 10 vs T; must be > 1 for Ea > 0
    for Ea in [0.5, 2.0, 10.0, 50.0]:
        for T in [2.0, 10.0, 50.0, 100.0]:
            val = q10(Ea, T)
            assert val > 1.0, f"Q10 must be > 1 for Ea={Ea}, T={T}"

    # For Ea == 0, Q10 == 1.0
    assert np.isclose(q10(0.0, 25.0), 1.0)

    # Vectorised
    Ea_arr = np.array([1.0, 5.0, 10.0])
    T_arr = np.array([10.0, 20.0, 30.0])
    q_vec = q10(Ea_arr, T_arr)
    assert np.all(q_vec > 1.0)


def test_equilibrium_constant_monotonicity():
    # K = exp(-dG / (K_B * T))
    # Higher dG -> lower K
    T = 10.0
    dG_vals = np.array([-20.0, -5.0, 0.0, 10.0, 30.0])
    K_vals = equilibrium_constant(dG_vals, T)
    assert np.all(np.diff(K_vals) < 0), "K must decrease monotonically with dG"


# ---------------------------------------------------------------------------
# 3. ThermalField tests
# ---------------------------------------------------------------------------


def test_conduction_conserves_total_heat_isolated():
    # On an isolated field (solar_flux = 0, sigma = 0), conduction to 4-neighbours
    # must conserve total thermal energy sum(T * C) exactly.
    w, h = 6, 5
    rng = np.random.default_rng(123)
    tf = ThermalField(width=w, height=h, rng=rng, sigma=0.0, k_cond=0.15)

    # Set non-uniform temperature and non-uniform heat capacities
    tf.T = rng.uniform(10.0, 50.0, (h, w)).astype(np.float32)
    # 2D heat capacity
    tf.heat_capacity = rng.uniform(1.0, 4.0, (h, w)).astype(np.float32)

    total_heat_initial = float(np.sum(tf.T.astype(np.float64) * tf.heat_capacity.astype(np.float64)))

    for step_idx in range(40):
        res = tf.step(dt=0.2, solar_flux=0.0)
        assert res["heat_in"] == 0.0
        assert res["heat_out"] == 0.0

        current_heat = float(np.sum(tf.T.astype(np.float64) * tf.heat_capacity.astype(np.float64)))
        assert np.isclose(
            total_heat_initial, current_heat, rtol=1e-5
        ), f"Step {step_idx}: total heat changed from {total_heat_initial} to {current_heat}"

    # Verify conduction smoothed the temperature distribution
    assert tf.T.max() - tf.T.min() < 30.0


def test_steady_state_convergence():
    # Under constant solar flux and radiative loss, temperature approaches equilibrium
    w, h = 4, 4
    tf = ThermalField(width=w, height=h, sigma=1.0, k_cond=0.05)
    tf.T = np.full((h, w), 0.1, dtype=np.float32)
    tf.heat_capacity = np.ones((h, w), dtype=np.float32)

    solar_flux = 10.0
    dt = 0.05

    for _ in range(500):
        tf.step(dt=dt, solar_flux=solar_flux)

    # After convergence, step-to-step temperature change should be tiny
    T_before = tf.T.copy()
    res = tf.step(dt=dt, solar_flux=solar_flux)
    T_after = tf.T.copy()

    assert np.allclose(T_before, T_after, atol=1e-3), "Temperature should converge at steady state"
    # Heat in should balance heat out at equilibrium
    assert np.isclose(res["heat_in"], res["heat_out"], rtol=1e-2)


def test_reaction_heat_and_accounting():
    # Reaction heat via add_heat updates T_at and is tracked in energy accounting
    w, h = 4, 4
    tf = ThermalField(width=w, height=h, sigma=0.0, k_cond=0.0)
    tf.T = np.full((h, w), 10.0, dtype=np.float32)
    tf.heat_capacity = np.full((h, w), 2.0, dtype=np.float32)

    total_heat_start = float(np.sum(tf.T * tf.heat_capacity))

    # Add heat to cell (1, 2)
    cell = (1, 2)
    q_add = 8.0
    tf.add_heat(cell, q_add)

    # Immediate reflection in T_at: delta_T = 8.0 / 2.0 = 4.0 -> T becomes 14.0
    assert np.isclose(tf.T_at(cell), 14.0)

    # Step records the reaction heat
    res = tf.step(dt=0.1, solar_flux=0.0)
    assert np.isclose(res["heat_in"], q_add)
    assert res["heat_out"] == 0.0

    total_heat_end = float(np.sum(tf.T * tf.heat_capacity))
    assert np.isclose(total_heat_end - total_heat_start, res["heat_in"] - res["heat_out"])


def test_set_heat_capacity_matter():
    # Test setting heat capacity from mass_per_element [C, E] and cp [E]
    w, h, n_elem = 3, 2, 4
    tf = ThermalField(width=w, height=h)

    # Using 2D (C, E)
    mass_2d = np.full((w * h, n_elem), 2.0, dtype=np.float32)
    cp = np.array([1.0, 2.0, 3.0, 4.0], dtype=np.float32)
    # expected cap per cell: 2 * (1 + 2 + 3 + 4) = 20.0
    cap = tf.set_heat_capacity(mass_2d, cp)
    assert cap.shape == (h, w)
    assert np.allclose(cap, 20.0)

    # Using 3D (H, W, E)
    mass_3d = np.full((h, w, n_elem), 1.5, dtype=np.float32)
    cap3 = tf.set_heat_capacity(mass_3d, cp)
    assert cap3.shape == (h, w)
    assert np.allclose(cap3, 15.0)


# ---------------------------------------------------------------------------
# 4. Body heat exchange tests
# ---------------------------------------------------------------------------


def test_body_heat_exchange_relaxation_and_conservation():
    # Body hotter than environment
    T_body_init = 40.0
    T_env = 20.0
    mass = 8.0
    k = 0.15
    dt = 1.0

    new_T_b, heat_flow = body_heat_exchange(T_body_init, T_env, mass, dt, k)

    # Body cools down
    assert new_T_b < T_body_init
    assert new_T_b > T_env
    # Heat flow from body to environment is positive
    assert heat_flow > 0.0

    # Heat conservation: heat lost by body == heat flow transferred
    delta_Q_body = mass * (T_body_init - new_T_b)
    assert np.isclose(delta_Q_body, heat_flow)

    # Multi-step relaxation towards T_env
    curr_T = T_body_init
    for _ in range(300):
        curr_T, _ = body_heat_exchange(curr_T, T_env, mass, dt=0.5, k=k)
    assert np.isclose(curr_T, T_env, atol=1e-4), "Body should relax to T_env"

    # Body colder than environment
    T_cold = 10.0
    new_T_cold, heat_flow_cold = body_heat_exchange(T_cold, T_env, mass, dt, k)
    assert new_T_cold > T_cold
    assert heat_flow_cold < 0.0
    assert np.isclose(mass * (T_cold - new_T_cold), heat_flow_cold)


def test_body_heat_exchange_allometry():
    # Square-cube law: larger mass has smaller surface-to-mass ratio, so cools slower
    T_body = 40.0
    T_env = 20.0
    k = 0.2
    dt = 1.0

    m_small = 1.0
    m_large = 10.0

    new_T_small, _ = body_heat_exchange(T_body, T_env, m_small, dt, k)
    new_T_large, _ = body_heat_exchange(T_body, T_env, m_large, dt, k)

    # Small body cools faster (lower remaining temperature)
    assert new_T_small < new_T_large


def test_body_heat_exchange_vectorised():
    Tb = np.array([30.0, 40.0, 15.0], dtype=np.float32)
    Te = np.array([20.0, 20.0, 20.0], dtype=np.float32)
    mass = np.array([2.0, 5.0, 10.0], dtype=np.float32)

    new_Tb, q_flow = body_heat_exchange(Tb, Te, mass, dt=1.0, k=0.1)
    assert new_Tb.shape == (3,)
    assert q_flow.shape == (3,)
    assert np.allclose(mass * (Tb - new_Tb), q_flow)


# ---------------------------------------------------------------------------
# 5. Determinism tests
# ---------------------------------------------------------------------------


def test_determinism():
    # Element generation is identical for the same seed
    tab1 = generate_elements(16, seed=999)
    tab2 = generate_elements(16, seed=999)
    assert np.array_equal(tab1.mass, tab2.mass)
    assert np.array_equal(tab1.radius, tab2.radius)
    assert np.array_equal(tab1.eneg, tab2.eneg)
    assert np.array_equal(tab1.valence, tab2.valence)
    assert np.array_equal(tab1.cp, tab2.cp)
    assert np.array_equal(tab1.bond_scale, tab2.bond_scale)
    assert np.array_equal(tab1.rarity, tab2.rarity)

    # Different seeds differ
    tab3 = generate_elements(16, seed=123)
    assert not np.array_equal(tab1.mass, tab3.mass)
