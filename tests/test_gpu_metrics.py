import numpy as np
import pytest
from gpu import layout, metrics_k
from thermobox.contracts import alloc_agents, WorldConfig


def test_gini_from_histogram_properties():
    # Empty or single bin -> 0.0
    assert metrics_k.gini_from_histogram([], []) == 0.0
    assert metrics_k.gini_from_histogram([10], [0.0, 5.0]) == 0.0
    assert metrics_k.gini_from_histogram([0, 0, 0], [0.0, 1.0, 2.0, 3.0]) == 0.0

    # All counts in one bin -> 0.0
    assert metrics_k.gini_from_histogram([0, 50, 0], [0.0, 1.0, 2.0, 3.0]) == 0.0

    # Zero total value -> 0.0
    assert metrics_k.gini_from_histogram([10, 20], [0.0, 0.0, 0.0]) == 0.0

    # One-owner: 99 agents with 0 wealth, 1 agent with 100 wealth -> Gini = 0.99 (~1)
    counts = np.array([99, 1])
    edges = np.array([0.0, 0.0, 100.0])
    g = metrics_k.gini_from_histogram(counts, edges)
    assert g == pytest.approx(0.99, abs=1e-4)


def test_metrics_vs_numpy_random_population():
    layout.init("cpu")
    N = 300
    st = layout.GpuState(N, 8, 8, 10)
    a = alloc_agents(N)

    rng = np.random.default_rng(123)
    alive_mask = rng.integers(0, 2, N).astype(np.int32)
    energies = rng.uniform(1.0, 150.0, N).astype(np.float32)
    ages = rng.integers(1, 100, N).astype(np.int32)

    # Some dead agents have positive energy and age (must NOT be counted)
    a["alive"][:] = alive_mask
    a["energy"][:] = energies
    a["age_ticks"][:] = ages

    st.upload_agents(a)
    st.counters[0] = int(alive_mask.sum())
    st.counters[1] = 7  # births
    st.counters[2] = 3  # deaths

    m_obj = metrics_k.build(st)
    snap = m_obj.snapshot()

    alive_idx = (alive_mask != 0)
    ref_n_alive = int(alive_idx.sum())
    ref_energy_sum = float(energies[alive_idx].sum())
    ref_energy_mean = float(energies[alive_idx].mean())
    ref_mean_age = float(ages[alive_idx].mean())
    ref_energy_max = float(energies[alive_idx].max())
    ref_hist, ref_edges = np.histogram(energies[alive_idx], bins=64, range=(0.0, ref_energy_max))

    assert snap["n_alive"] == ref_n_alive
    assert snap["energy_sum"] == pytest.approx(ref_energy_sum, rel=1e-4)
    assert snap["energy_mean_alive"] == pytest.approx(ref_energy_mean, rel=1e-4)
    assert snap["mean_age_alive"] == pytest.approx(ref_mean_age, rel=1e-4)
    assert snap["energy_max"] == pytest.approx(ref_energy_max, rel=1e-4)
    assert np.array_equal(snap["hist"], ref_hist)
    assert np.allclose(snap["edges"], ref_edges)
    assert np.array_equal(snap["counters"], st.counters.to_numpy())
    assert snap["counters"][1] == 7
    assert snap["counters"][2] == 3


def test_metrics_empty_world():
    layout.init("cpu")
    N = 100
    st = layout.GpuState(N, 8, 8, 10)
    a = alloc_agents(N)
    a["alive"][:] = False
    a["energy"][:] = 10.0  # dead agents with energy
    a["age_ticks"][:] = 5
    st.upload_agents(a)

    m_obj = metrics_k.build(st)
    snap = m_obj.snapshot()

    assert snap["n_alive"] == 0
    assert snap["energy_sum"] == 0.0
    assert snap["energy_mean_alive"] == 0.0
    assert snap["mean_age_alive"] == 0.0
    assert snap["energy_max"] == 0.0
    assert (snap["hist"] == 0).all()
    assert snap["gini_energy"] == 0.0


def test_metrics_all_equal_energies():
    layout.init("cpu")
    N = 80
    st = layout.GpuState(N, 8, 8, 10)
    a = alloc_agents(N)
    a["alive"][:50] = True
    a["alive"][50:] = False
    a["energy"][:50] = 30.0
    a["energy"][50:] = 999.0  # dead agent with large energy, must be ignored
    a["age_ticks"][:50] = 12
    st.upload_agents(a)

    m_obj = metrics_k.build(st)
    snap = m_obj.snapshot()

    assert snap["n_alive"] == 50
    assert snap["energy_sum"] == pytest.approx(50 * 30.0, rel=1e-4)
    assert snap["energy_mean_alive"] == pytest.approx(30.0, rel=1e-4)
    assert snap["mean_age_alive"] == pytest.approx(12.0, rel=1e-4)
    assert snap["energy_max"] == pytest.approx(30.0, rel=1e-4)
    assert snap["hist"][63] == 50
    assert snap["hist"][:63].sum() == 0
    assert snap["gini_energy"] == 0.0


def test_metrics_alive_mask_index_zero():
    # Verify alive is tested as alive != 0, not i > 0 (slot 0 alive)
    layout.init("cpu")
    N = 10
    st = layout.GpuState(N, 8, 8, 10)
    a = alloc_agents(N)
    a["alive"][:] = False
    a["alive"][0] = True
    a["energy"][0] = 15.0
    a["age_ticks"][0] = 4
    st.upload_agents(a)

    m_obj = metrics_k.build(st)
    snap = m_obj.snapshot()

    assert snap["n_alive"] == 1
    assert snap["energy_sum"] == pytest.approx(15.0, rel=1e-4)
    assert snap["energy_mean_alive"] == pytest.approx(15.0, rel=1e-4)
    assert snap["mean_age_alive"] == pytest.approx(4.0, rel=1e-4)
    assert snap["energy_max"] == pytest.approx(15.0, rel=1e-4)
