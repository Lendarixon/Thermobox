"""Supplementary unit and acceptance tests for genetics.py.

All tests are seeded, deterministic, and verify contract invariants:
- Convexity of gene costs (0.5 mix cost < mean of extreme costs)
- Non-viability of max-all genome vs mid genome under resource limits
- Crossover byte and bit preservation from parents
- Mutation rate statistical fidelity near p
- Exact energy conservation and dissipation during reproduction
- Knowledge inheritance fraction (~30%), confidence scaling (0.6x), and hop increment
- Lifespan scaling with the longevity trait
- Gene diversity zero for clones and positive with variance
- Spatial placement without world boundary wrapping
- Reproduction fecundity barrier threshold
- L2 linear model weight/bias inheritance
"""
import sys
from pathlib import Path
import numpy as np
import pytest

# Ensure thermobox package and dependencies can be imported cleanly
_workspace = Path(__file__).resolve().parent.parent
_desktop = Path(r"C:\Users\ninja\Desktop\Thermobox")
if str(_workspace) not in sys.path:
    sys.path.insert(0, str(_workspace))
if _desktop.exists() and str(_desktop) not in sys.path:
    sys.path.append(str(_desktop))

import thermobox
if _desktop.exists() and hasattr(thermobox, "__path__"):
    _dt_tb = str(_desktop / "thermobox")
    if _dt_tb not in list(thermobox.__path__):
        thermobox.__path__.append(_dt_tb)

# Prefer local workspace genetics module if available
if (_workspace / "thermobox" / "genetics.py").exists():
    import importlib.util
    _spec = importlib.util.spec_from_file_location(
        "thermobox.genetics", _workspace / "thermobox" / "genetics.py"
    )
    _mod = importlib.util.module_from_spec(_spec)
    sys.modules["thermobox.genetics"] = _mod
    _spec.loader.exec_module(_mod)
    thermobox.genetics = _mod

from thermobox.contracts import (
    N_GENES, MEM_SLOTS, K_EMPTY, K_PROP,
    G_ASSIM, G_METAB, G_FECUND, G_LONGEV,
    WorldConfig, alloc_agents
)
from thermobox import genetics as gen


def _make_agent_population(n=4):
    a = alloc_agents(n)
    a["alive"][:2] = True
    a["id"][:] = np.arange(10, 10 + 10 * n, 10)
    a["health"][:2] = 1.0
    a["energy"][:2] = [120.0, 80.0]
    a["genome"][0] = 85
    a["genome"][1] = 170
    a["l2_w"][0] = 4.0
    a["l2_w"][1] = 8.0
    a["l2_b"][0] = 2.0
    a["l2_b"][1] = 6.0
    return a


def test_gene_cost_convexity_mid_vs_extremes_seeded():
    """Convex gene cost: cost(0.5 mix) < mean of extremes."""
    rng = np.random.default_rng(101)
    g_zero = np.zeros(N_GENES, dtype=np.uint8)
    g_max = np.full(N_GENES, 255, dtype=np.uint8)
    g_mid_floor = np.full(N_GENES, 127, dtype=np.uint8)
    g_mid_ceil = np.full(N_GENES, 128, dtype=np.uint8)

    cost_zero = float(gen.gene_cost(g_zero[None, :])[0])
    cost_max = float(gen.gene_cost(g_max[None, :])[0])
    cost_mid_floor = float(gen.gene_cost(g_mid_floor[None, :])[0])
    cost_mid_ceil = float(gen.gene_cost(g_mid_ceil[None, :])[0])
    mean_extremes = 0.5 * (cost_zero + cost_max)

    assert cost_zero == 0.0
    assert cost_mid_floor < mean_extremes
    assert cost_mid_ceil < mean_extremes

    # Test strict convexity across 40 random distinct genome pairs
    for _ in range(40):
        g_a = rng.integers(0, 256, size=N_GENES, dtype=np.uint8)
        g_b = rng.integers(0, 256, size=N_GENES, dtype=np.uint8)
        if np.array_equal(g_a, g_b):
            continue
        g_mix = ((g_a.astype(int) + g_b.astype(int)) // 2).astype(np.uint8)
        c_a = float(gen.gene_cost(g_a[None, :])[0])
        c_b = float(gen.gene_cost(g_b[None, :])[0])
        c_mix = float(gen.gene_cost(g_mix[None, :])[0])
        assert c_mix < 0.5 * (c_a + c_b)


def test_max_all_genome_not_viable_vs_mid_genome_seeded():
    """Max-all genome is non-viable vs mid genome under capped resource intake."""
    rng = np.random.default_rng(102)
    g_mid = np.full(N_GENES, 128, dtype=np.uint8)
    g_max = np.full(N_GENES, 255, dtype=np.uint8)

    cost_mid = float(gen.gene_cost(g_mid[None, :])[0])
    cost_max = float(gen.gene_cost(g_max[None, :])[0])

    metab_mid = gen.trait(g_mid, G_METAB)
    metab_max = gen.trait(g_max, G_METAB)

    # Ecological environment where intake saturates at 1.30 * base
    for base in (0.9, 1.0, 1.15):
        intake = 1.30 * base
        net_mid = intake - base * metab_mid - cost_mid
        net_max = intake - base * metab_max - cost_max
        assert net_mid > 0 > net_max

    # Multi-tick energy simulation with bounded foraging intake under default metab
    cfg = WorldConfig(base_metab=1.0)
    energy_mid = 24.0
    energy_max = 24.0
    for tick in range(150):
        foraging_noise = rng.uniform(0.95, 1.05)
        intake_mid = min(1.35, 1.25 * gen.trait(g_mid, G_ASSIM)) * foraging_noise
        intake_max = min(1.35, 1.25 * gen.trait(g_max, G_ASSIM)) * foraging_noise
        energy_mid += intake_mid - (cfg.base_metab * metab_mid + cost_mid)
        energy_max += intake_max - (cfg.base_metab * metab_max + cost_max)

    assert energy_mid > 24.0
    assert energy_max < 0.0


def test_crossover_keeps_bytes_from_parents_seeded():
    """Crossover retains shared bytes and full parent bytes when mask matches."""
    rng = np.random.default_rng(103)
    g1 = rng.integers(0, 256, size=N_GENES, dtype=np.uint8)
    g2 = rng.integers(0, 256, size=N_GENES, dtype=np.uint8)

    # Make specific genes share identical bytes between parents
    shared_genes = [1, 4, 8, 12]
    g2[shared_genes] = g1[shared_genes]

    for _ in range(100):
        child = gen.crossover(g1, g2, rng)
        # Any byte identical in both parents must be preserved exactly
        np.testing.assert_array_equal(child[shared_genes], g1[shared_genes])
        # Every bit must originate from either parent 1 or parent 2
        assert np.all(((child ^ g1) & (child ^ g2)) == 0)

    # Completely identical parents produce the exact same genome
    identical = gen.crossover(g1, g1, rng)
    np.testing.assert_array_equal(identical, g1)


def test_mutation_rate_near_p_statistically_seeded():
    """Mutation flips bits with probability near p within statistical limits."""
    rng = np.random.default_rng(104)
    n_samples = 2500
    zero_genome = np.zeros(N_GENES, dtype=np.uint8)

    for p in (gen.MUTATION_RATE, gen.ASEXUAL_MUTATION_RATE, 0.03):
        samples = np.array([gen.mutate(zero_genome, rng, p=p) for _ in range(n_samples)])
        flips = np.unpackbits(samples)
        total_bits = flips.size
        observed_p = float(flips.mean())
        std_err = np.sqrt(p * (1.0 - p) / total_bits)
        z_score = abs(observed_p - p) / std_err
        assert z_score < 3.5
        assert abs(observed_p - p) < 0.002


def test_reproduce_energy_conservation_exact_accounting_seeded():
    """Reproduction exact energy conservation: parent loss = child gain + dissipated cost."""
    rng = np.random.default_rng(105)

    for base in (0.5, 1.0, 2.0, 3.0):
        cfg = WorldConfig(base_metab=base)
        endowment = gen.CHILD_ENDOWMENT * base
        birth_cost = gen.BIRTH_COST * base

        for partner in (None, 1):
            a = _make_agent_population(4)
            initial_parent_energy = float(a["energy"][0])
            total_before = float(a["energy"].sum())

            success = gen.reproduce(a, 0, partner, 2, rng, 42, cfg)
            assert success

            parent_after = float(a["energy"][0])
            child_after = float(a["energy"][2])
            parent_loss = initial_parent_energy - parent_after
            total_after = float(a["energy"].sum())

            assert child_after == pytest.approx(endowment)
            assert parent_loss == pytest.approx(child_after + birth_cost)
            assert total_before - total_after == pytest.approx(birth_cost)
            assert a["wealth_peak"][2] == pytest.approx(child_after)


def test_reproduce_knowledge_inheritance_ratio_conf_hops_seeded():
    """Child inherits ~30% occupied memory slots with conf*0.6, hops+1, and correct source."""
    rng = np.random.default_rng(106)
    cfg = WorldConfig()

    a = _make_agent_population(4)
    # Populate all 32 knowledge slots in parent 0
    for s in range(MEM_SLOTS):
        a["m_kind"][0, s] = K_PROP
        a["m_subj"][0, s] = s * 3
        a["m_val"][0, s] = [float(s), float(s * 2), float(s * 3)]
        a["m_conf"][0, s] = 0.5 + 0.4 * (s / MEM_SLOTS)
        a["m_stamp"][0, s] = 10 + s
        a["m_hops"][0, s] = min(s, 127)

    counts = []
    for run_idx in range(120):
        # Reset parent energy and child slot
        a["energy"][0] = 120.0
        for k in a:
            a[k][2] = 0
        a["alive"][2] = False
        a["inv_cid"][2] = -1
        a["attacked_by"][2] = -1
        a["parent"][2] = -1
        a["m_src"][2] = -1

        success = gen.reproduce(a, 0, 1, 2, rng, 100 + run_idx, cfg)
        assert success

        inherited_slots = np.flatnonzero(a["m_kind"][2] != K_EMPTY)
        counts.append(len(inherited_slots))

        # Expected 30% of 32 slots is 9.6 -> stochastic rounding gives 9 or 10
        assert len(inherited_slots) in (9, 10)

        for s in inherited_slots:
            assert a["m_conf"][2, s] == pytest.approx(a["m_conf"][0, s] * 0.6)
            assert a["m_hops"][2, s] == min(127, a["m_hops"][0, s] + 1)
            assert a["m_src"][2, s] == a["id"][0]
            assert a["m_stamp"][2, s] == a["m_stamp"][0, s]
            assert a["m_subj"][2, s] == a["m_subj"][0, s]
            np.testing.assert_array_equal(a["m_val"][2, s], a["m_val"][0, s])

        # Non-inherited slots must remain cleared
        non_inherited = np.flatnonzero(a["m_kind"][2] == K_EMPTY)
        assert len(non_inherited) == MEM_SLOTS - len(inherited_slots)
        assert np.all(a["m_conf"][2, non_inherited] == 0.0)
        assert np.all(a["m_src"][2, non_inherited] == -1)

    mean_inherited = np.mean(counts)
    assert 9.3 <= mean_inherited <= 9.9


def test_lifespan_scales_with_longev_trait_seeded():
    """Lifespan ticks scales strictly monotonically and proportionally with G_LONGEV."""
    cfg = WorldConfig(ticks_per_day=24)
    lifespans = []

    for byte_val in range(256):
        row = np.zeros(N_GENES, dtype=np.uint8)
        row[G_LONGEV] = byte_val
        lt = gen.lifespan_ticks(row, cfg)
        lifespans.append(lt)

    # Monotonically non-decreasing across byte range
    assert np.all(np.diff(lifespans) > 0)

    # Proportion matches trait range [0.6, 1.6]
    assert lifespans[0] == pytest.approx(24 * 50 * 0.6)
    assert lifespans[255] == pytest.approx(24 * 50 * 1.6)
    assert lifespans[255] / lifespans[0] == pytest.approx(1.6 / 0.6)

    # Soft hazard increases with age and is strictly lower for longer-lived genome
    low_longev = np.zeros(N_GENES, dtype=np.uint8)
    high_longev = np.full(N_GENES, 255, dtype=np.uint8)
    h_low = gen.age_hazard(low_longev, 800, cfg)
    h_high = gen.age_hazard(high_longev, 800, cfg)
    assert h_low > h_high > 0.0


def test_gene_diversity_zero_for_clones_and_positive_with_variance_seeded():
    """gene_diversity returns 0.0 for clone populations and > 0 when variation exists."""
    rng = np.random.default_rng(108)

    for pop_size in (2, 5, 20, 50):
        a = alloc_agents(pop_size)
        random_genome = rng.integers(0, 256, size=N_GENES, dtype=np.uint8)

        # All clones with same random genome
        a["genome"][:] = random_genome
        assert gen.gene_diversity(a, np.arange(pop_size)) == pytest.approx(0.0, abs=1e-12)

        # All clones with all-zeros or all-255s
        a["genome"][:] = 0
        assert gen.gene_diversity(a, np.arange(pop_size)) == 0.0
        a["genome"][:] = 255
        assert gen.gene_diversity(a, np.arange(pop_size)) == 0.0

        # Flip 1 bit in 1 agent
        a["genome"][0, 0] ^= 1
        assert gen.gene_diversity(a, np.arange(pop_size)) > 0.0


def test_reproduce_spatial_neighbor_selection_no_wrap_seeded():
    """Child placement samples neighbors within world grid without coordinate wrapping."""
    rng = np.random.default_rng(109)
    cfg = WorldConfig(width=6, height=6)

    # Corner test: (0, 0) and bottom-right corner
    for corner in ((0, 0), (cfg.width - 1, cfg.height - 1)):
        a = _make_agent_population(4)
        a["x"][0], a["y"][0] = corner

        for _ in range(60):
            a["energy"][0] = 120.0
            a["alive"][2] = False
            a["energy"][2] = 0.0
            a["inv_qty"][2] = 0.0
            a["x"][2], a["y"][2] = 0, 0

            success = gen.reproduce(a, 0, None, 2, rng, 1, cfg)
            assert success

            cx, cy = int(a["x"][2]), int(a["y"][2])
            assert 0 <= cx < cfg.width
            assert 0 <= cy < cfg.height
            manhattan = abs(cx - corner[0]) + abs(cy - corner[1])
            assert manhattan <= 1


def test_reproduce_fecundity_threshold_gate_seeded():
    """Reproduction requires parent energy strictly above threshold determined by fecundity."""
    cfg = WorldConfig(base_metab=1.0)
    base = cfg.base_metab
    endowment = gen.CHILD_ENDOWMENT * base
    cost = gen.BIRTH_COST * base

    # High fecundity (byte 255 -> trait 2.0) vs low fecundity (byte 0 -> trait 0.5)
    thresh_high = endowment + cost + gen.REPRO_RESERVE * base / 2.0  # 24 + 2 + 2.5 = 28.5
    thresh_low = endowment + cost + gen.REPRO_RESERVE * base / 0.5   # 24 + 2 + 10.0 = 36.0

    a = _make_agent_population(4)
    a["genome"][0, G_FECUND] = 255  # high fecundity

    # Exactly at threshold -> must fail
    a["energy"][0] = thresh_high
    assert not gen.reproduce(a, 0, None, 2, np.random.default_rng(1), 1, cfg)

    # Barely above threshold -> succeeds
    a["energy"][0] = thresh_high + 0.05
    assert gen.reproduce(a, 0, None, 2, np.random.default_rng(2), 1, cfg)

    # Same energy for low-fecundity parent fails
    a = _make_agent_population(4)
    a["genome"][0, G_FECUND] = 0  # low fecundity
    a["energy"][0] = thresh_high + 0.05
    assert not gen.reproduce(a, 0, None, 2, np.random.default_rng(3), 1, cfg)


def test_reproduce_l2_model_inheritance_sexual_and_asexual_seeded():
    """Child inherits l2 weights/biases: 0.5x parent in asexual, 0.25x each in sexual."""
    rng = np.random.default_rng(111)
    cfg = WorldConfig()

    # Asexual
    a = _make_agent_population(4)
    a["l2_w"][0] = 6.0
    a["l2_b"][0] = 4.0
    assert gen.reproduce(a, 0, None, 2, rng, 1, cfg)
    np.testing.assert_array_equal(a["l2_w"][2], 3.0)
    np.testing.assert_array_equal(a["l2_b"][2], 2.0)
    np.testing.assert_array_equal(a["l2_w"][0], 6.0)
    np.testing.assert_array_equal(a["l2_b"][0], 4.0)

    # Sexual
    a = _make_agent_population(4)
    a["l2_w"][0], a["l2_w"][1] = 4.0, 12.0
    a["l2_b"][0], a["l2_b"][1] = 2.0, 6.0
    assert gen.reproduce(a, 0, 1, 2, rng, 2, cfg)
    np.testing.assert_array_equal(a["l2_w"][2], 4.0)  # 0.25 * 4 + 0.25 * 12 = 1 + 3 = 4
    np.testing.assert_array_equal(a["l2_b"][2], 2.0)  # 0.25 * 2 + 0.25 * 6 = 0.5 + 1.5 = 2
