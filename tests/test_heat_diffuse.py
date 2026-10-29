"""Tests for thermobox/heat_diffuse.py."""

import numpy as np

from thermobox.heat_diffuse import step


def test_conservation_random_C():
    rng = np.random.Generator(np.random.PCG64(0))
    T = rng.uniform(250.0, 350.0, size=(8, 9))
    C = rng.uniform(0.5, 5.0, size=(8, 9))
    k, dt = 0.1, float(np.min(C) / (4.0 * 0.1) * 0.5)
    e0 = float(np.sum(C * T))
    for _ in range(1000):
        T = step(T, C, k, dt)
    e1 = float(np.sum(C * T))
    assert abs(e1 - e0) / abs(e0) < 1e-9


def test_converges_to_weighted_mean():
    rng = np.random.Generator(np.random.PCG64(1))
    T = rng.uniform(0.0, 100.0, size=(6, 7))
    C = rng.uniform(0.5, 3.0, size=(6, 7))
    mean = float(np.sum(C * T) / np.sum(C))
    k, dt = 0.2, float(np.min(C) / (4.0 * 0.2) * 0.9)
    for _ in range(20000):
        T = step(T, C, k, dt)
    assert float(np.max(np.abs(T - mean))) < 0.05 * max(1.0, abs(mean))


def test_constant_C_matches_explicit_diffusion():
    rng = np.random.Generator(np.random.PCG64(2))
    T = rng.uniform(-10.0, 10.0, size=(5, 6))
    C = np.full_like(T, 2.0)
    k, dt = 0.3, 0.5
    got = step(T, C, k, dt)
    lap = (
        np.roll(T, 1, axis=0)
        + np.roll(T, -1, axis=0)
        + np.roll(T, 1, axis=1)
        + np.roll(T, -1, axis=1)
        - 4.0 * T
    )
    # No-flux (Neumann) boundaries: roll wraps, so remove wrap contributions.
    lap[0, :] += T[0, :] - T[-1, :]
    lap[-1, :] += T[-1, :] - T[0, :]
    lap[:, 0] += T[:, 0] - T[:, -1]
    lap[:, -1] += T[:, -1] - T[:, 0]
    expected = T + dt * k / 2.0 * lap
    np.testing.assert_allclose(got, expected, rtol=1e-12, atol=1e-12)


def test_hot_cell_large_C_cools_slower():
    def run(c_hot: float) -> float:
        T = np.zeros((7, 7))
        T[3, 3] = 100.0
        C = np.ones_like(T)
        C[3, 3] = c_hot
        k, dt = 0.1, 0.5
        for _ in range(50):
            T = step(T, C, k, dt)
        return float(T[3, 3])

    assert run(10.0) > run(0.5)


def test_unstable_dt_raises():
    T = np.ones((3, 3))
    C = np.ones((3, 3))
    try:
        step(T, C, 1.0, 0.26)
    except ValueError:
        return
    raise AssertionError("expected ValueError for unstable dt")
