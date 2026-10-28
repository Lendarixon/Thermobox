"""Tests for Card V6: thermobox.programs.cognition.

Verifies:
- Monotonic effects:
  - Hungrier -> smaller budget.
  - More toxin -> more sensor noise.
  - Fever / cold -> smaller budget.
  - Damage / toxin -> smaller budget.
  - Memory / learn genes -> higher budget and max_len.
  - Usable program length in [4, 32] bounds.
  - Corruption probability rises with toxin, damage, fever.
- Brain cost convex in budget and strictly positive.
- Reflex triggers fire on the right physical state (pain, hunger, thermal, threat).
- Override costs > 0 when suppressing active reflexes, 0 when inactive.
- Determinism with a seeded RNG for corruption and sensor noise.
- Vectorized execution and exact array shapes for N agents.
"""
from __future__ import annotations

import numpy as np
import pytest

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
from thermobox.programs.cognition import (
    REFLEX_PAIN,
    REFLEX_HUNGER,
    REFLEX_THERMAL,
    REFLEX_THREAT,
    N_REFLEXES,
    MAX_REFLEX_LEN,
    REFLEX_GENOME_BYTES,
    ReflexTable,
    cognitive_limits,
    compute_brain_cost,
    reflex_priority,
    override_cost,
    mutate_reflex,
    corrupt_program,
    apply_sensor_noise,
    reflex_from_genome,
    OPS,
)


def make_genes(
    learn: int = 128,
    memcap: int = 128,
    risk: int = 128,
    aggr: int = 128,
    metab: int = 128,
    toxres: int = 128,
    longev: int = 128,
    n: int = 1,
) -> np.ndarray:
    """Create a uint8[N, 16] genome array with specified traits."""
    g = np.full((n, N_GENES), 128, dtype=np.uint8)
    g[:, G_LEARN] = learn
    g[:, G_MEMCAP] = memcap
    g[:, G_RISK] = risk
    g[:, G_AGGR] = aggr
    g[:, G_METAB] = metab
    g[:, G_TOXRES] = toxres
    g[:, G_LONGEV] = longev
    return g


class TestCognitiveLimitsMonotonicity:
    """Verify all monotonic physiological dependencies on cognitive limits."""

    def test_hungrier_smaller_budget(self):
        """Hungrier agents (lower fuel/energy) have smaller or equal instruction budget."""
        genes = make_genes(learn=200, memcap=200, n=1)
        energies = [50.0, 30.0, 20.0, 10.0, 5.0, 2.0, 0.0]
        budgets = []
        for e in energies:
            res = cognitive_limits(
                energy=e,
                health=1.0,
                T_body=1.0,
                T_opt=1.0,
                toxin_load=0.0,
                damage=0.0,
                genes_uint8=genes,
            )
            budgets.append(int(res["budget"][0]))

        # Monotonically non-increasing as energy falls
        diffs = np.diff(budgets)
        assert np.all(diffs <= 0), f"Budget not monotonically decreasing with hunger: {budgets}"
        # Significant hunger drop must strictly reduce budget
        assert budgets[-1] < budgets[0], f"Starvation did not reduce budget: {budgets}"

    def test_more_toxin_more_sensor_noise(self):
        """Increasing toxin load strictly increases sensor noise sigma."""
        genes = make_genes(n=1)
        toxins = np.linspace(0.0, 10.0, 11)
        noises = []
        for tox in toxins:
            res = cognitive_limits(
                energy=20.0,
                health=1.0,
                T_body=1.0,
                T_opt=1.0,
                toxin_load=tox,
                damage=0.0,
                genes_uint8=genes,
            )
            noises.append(float(res["sensor_noise"][0]))

        diffs = np.diff(noises)
        assert np.all(diffs > 0), f"Sensor noise not strictly increasing with toxin: {noises}"

    def test_fever_and_cold_reduce_budget(self):
        """Thermal stress (fever or hypothermia) impairs cognitive budget."""
        genes = make_genes(learn=220, memcap=220, n=1)
        optimal = cognitive_limits(
            energy=20.0, health=1.0, T_body=1.0, T_opt=1.0, toxin_load=0.0, damage=0.0, genes_uint8=genes
        )["budget"][0]

        # Fever
        fever = cognitive_limits(
            energy=20.0, health=1.0, T_body=2.0, T_opt=1.0, toxin_load=0.0, damage=0.0, genes_uint8=genes
        )["budget"][0]
        # Hypothermia
        cold = cognitive_limits(
            energy=20.0, health=1.0, T_body=0.0, T_opt=1.0, toxin_load=0.0, damage=0.0, genes_uint8=genes
        )["budget"][0]

        assert fever < optimal, f"Fever did not reduce budget ({fever} vs {optimal})"
        assert cold < optimal, f"Hypothermia did not reduce budget ({cold} vs {optimal})"

    def test_damage_and_toxin_reduce_budget(self):
        """Structural damage and chemical toxins impair cognitive budget."""
        genes = make_genes(learn=220, memcap=220, n=1)
        pristine = cognitive_limits(
            energy=20.0, health=1.0, T_body=1.0, T_opt=1.0, toxin_load=0.0, damage=0.0, genes_uint8=genes
        )["budget"][0]
        damaged = cognitive_limits(
            energy=20.0, health=0.5, T_body=1.0, T_opt=1.0, toxin_load=5.0, damage=4.0, genes_uint8=genes
        )["budget"][0]

        assert damaged < pristine

    def test_genes_increase_budget(self):
        """Higher learn and memory genes expand instruction budget."""
        low_genes = make_genes(learn=10, memcap=10, n=1)
        high_genes = make_genes(learn=250, memcap=250, n=1)

        b_low = cognitive_limits(20.0, 1.0, 1.0, 1.0, 0.0, 0.0, low_genes)["budget"][0]
        b_high = cognitive_limits(20.0, 1.0, 1.0, 1.0, 0.0, 0.0, high_genes)["budget"][0]

        assert b_high > b_low
        assert 1 <= b_low <= 16
        assert 1 <= b_high <= 16

    def test_max_len_bounds_and_monotonicity(self):
        """Usable program length scales in [4, 32] from memory gene and health."""
        min_genes = make_genes(memcap=0, n=1)
        max_genes = make_genes(memcap=255, n=1)

        l_min = cognitive_limits(20.0, 0.0, 1.0, 1.0, 0.0, 0.0, min_genes)["max_len"][0]
        l_max = cognitive_limits(20.0, 1.0, 1.0, 1.0, 0.0, 0.0, max_genes)["max_len"][0]

        assert l_min == 4
        assert l_max == 32

        # Health degradation monotonically reduces max_len
        healths = [1.0, 0.75, 0.5, 0.25, 0.0]
        lens = [
            cognitive_limits(20.0, h, 1.0, 1.0, 0.0, 0.0, max_genes)["max_len"][0]
            for h in healths
        ]
        assert np.all(np.diff(lens) <= 0)

    def test_corruption_p_rises_with_toxin_damage_fever(self):
        """Corruption probability rises with toxin, damage, and fever."""
        genes = make_genes(n=1)
        base = cognitive_limits(20.0, 1.0, 1.0, 1.0, 0.0, 0.0, genes)["corruption_p"][0]
        assert base == pytest.approx(0.0, abs=1e-5)

        with_toxin = cognitive_limits(20.0, 1.0, 1.0, 1.0, 5.0, 0.0, genes)["corruption_p"][0]
        with_damage = cognitive_limits(20.0, 1.0, 1.0, 1.0, 0.0, 4.0, genes)["corruption_p"][0]
        with_fever = cognitive_limits(20.0, 1.0, 2.0, 1.0, 0.0, 0.0, genes)["corruption_p"][0]

        assert with_toxin > base
        assert with_damage > base
        assert with_fever > base
        assert all(0.0 <= p <= 1.0 for p in (with_toxin, with_damage, with_fever))


class TestBrainCost:
    """Verify brain_cost is strictly positive and convex in budget."""

    def test_brain_cost_positive(self):
        """Metabolic brain cost is strictly positive for all valid limits."""
        genes = make_genes(n=10)
        limits = cognitive_limits(
            energy=np.linspace(0, 50, 10),
            health=np.linspace(0.1, 1.0, 10),
            T_body=np.ones(10),
            T_opt=np.ones(10),
            toxin_load=np.zeros(10),
            damage=np.zeros(10),
            genes_uint8=genes,
        )
        assert np.all(limits["brain_cost"] > 0.0)

    def test_brain_cost_convex_in_budget(self):
        """Brain cost must be convex in budget (increasing marginal cost)."""
        budgets = np.arange(1, 17, dtype=np.int32)
        costs = np.array([compute_brain_cost(b, max_len=16) for b in budgets], dtype=np.float32)
        d1 = np.diff(costs)
        d2 = np.diff(d1)

        assert np.all(costs > 0), "Brain cost must be positive"
        assert np.all(d1 > 0), "Brain cost must be strictly increasing with budget"
        assert np.all(d2 > 0), f"Brain cost must be strictly convex in budget: d2={d2}"

    def test_brain_cost_scales_with_max_len(self):
        """Brain cost scales with (1 + max_len / 32)."""
        c_short = compute_brain_cost(budget=8, max_len=4)
        c_long = compute_brain_cost(budget=8, max_len=32)
        assert c_long > c_short
        # Ratio check: (1 + 32/32) / (1 + 4/32) = 2.0 / 1.125 = 1.777...
        assert c_long / c_short == pytest.approx(2.0 / 1.125, rel=1e-3)


class TestReflexTriggers:
    """Verify instinctual reflex triggers fire on physical state and respect thresholds."""

    def test_triggers_fire_on_right_state(self):
        """Each reflex fires specifically on its matching physical emergency."""
        # 1. Baseline: no stress -> no reflex (-1)
        normal_state = {"pain": 0.0, "hunger": 0.0, "thermal": 0.0, "threat": 0.0}
        assert reflex_priority(normal_state) == -1

        # 2. Pain trigger (acute damage rate) -> REFLEX_PAIN (0)
        pain_state = {"pain": 1.5, "hunger": 0.0, "thermal": 0.0, "threat": 0.0}
        assert reflex_priority(pain_state) == REFLEX_PAIN

        # 3. Hunger trigger (starvation / fuel low) -> REFLEX_HUNGER (1)
        hunger_state = {"pain": 0.0, "fuel": 0.0, "thermal": 0.0, "threat": 0.0}
        assert reflex_priority(hunger_state) == REFLEX_HUNGER

        # 4. Thermal stress trigger (fever / cold) -> REFLEX_THERMAL (2)
        thermal_state = {"pain": 0.0, "hunger": 0.0, "T_body": 2.2, "T_opt": 1.0, "threat": 0.0}
        assert reflex_priority(thermal_state) == REFLEX_THERMAL

        # 5. Threat trigger (nearby predator / competitor) -> REFLEX_THREAT (3)
        threat_state = {"pain": 0.0, "hunger": 0.0, "thermal": 0.0, "threat": 2.0}
        assert reflex_priority(threat_state) == REFLEX_THREAT

    def test_triggers_with_state_array(self):
        """reflex_priority works with 1D and 2D arrays."""
        # State array: [pain, hunger, thermal, threat]
        arr_pain = np.array([1.0, 0.0, 0.0, 0.0])
        arr_hunger = np.array([0.0, 1.0, 0.0, 0.0])
        arr_thermal = np.array([0.0, 0.0, 1.0, 0.0])
        arr_threat = np.array([0.0, 0.0, 0.0, 1.0])
        arr_none = np.array([0.1, 0.1, 0.1, 0.1])

        assert reflex_priority(arr_pain) == REFLEX_PAIN
        assert reflex_priority(arr_hunger) == REFLEX_HUNGER
        assert reflex_priority(arr_thermal) == REFLEX_THERMAL
        assert reflex_priority(arr_threat) == REFLEX_THREAT
        assert reflex_priority(arr_none) == -1

    def test_gene_modulated_thresholds(self):
        """Reflex thresholds depend on genome traits."""
        # Cautious agent (low risk) triggers pain reflex more easily than bold agent (high risk)
        genes_cautious = make_genes(risk=20, n=1)
        genes_bold = make_genes(risk=240, n=1)

        moderate_pain = {"pain": 0.4, "hunger": 0.0, "thermal": 0.0, "threat": 0.0}
        assert reflex_priority(moderate_pain, genes_uint8=genes_cautious) == REFLEX_PAIN
        assert reflex_priority(moderate_pain, genes_uint8=genes_bold) == -1


class TestOverrideCost:
    """Verify override costs for suppressing instinctual reflexes."""

    def test_override_cost_positive_when_active(self):
        """Overriding an active reflex costs energy (> 0)."""
        for r in (REFLEX_PAIN, REFLEX_HUNGER, REFLEX_THERMAL, REFLEX_THREAT):
            cost = override_cost(r)
            assert cost > 0.0

    def test_override_cost_zero_when_inactive(self):
        """No override cost when no reflex is active (-1)."""
        assert override_cost(-1) == 0.0

    def test_override_cost_with_state_dict(self):
        """override_cost accepts state dict directly."""
        active_state = {"pain": 1.2, "hunger": 0.0, "thermal": 0.0, "threat": 0.0}
        idle_state = {"pain": 0.0, "hunger": 0.0, "thermal": 0.0, "threat": 0.0}

        assert override_cost(active_state) > 0.0
        assert override_cost(idle_state) == 0.0

    def test_override_cost_vectorized(self):
        """Vectorized override cost matches active reflex mask."""
        active = np.array([REFLEX_PAIN, -1, REFLEX_THREAT, -1], dtype=np.int32)
        costs = override_cost(active)
        assert costs.shape == (4,)
        assert costs[0] > 0.0
        assert costs[1] == 0.0
        assert costs[2] > 0.0
        assert costs[3] == 0.0


class TestDeterminismAndCorruption:
    """Verify seeded RNG determinism for instruction corruption and sensor noise."""

    def test_corruption_determinism_with_seed(self):
        """Seeded corrupt_program produces identical outputs across runs."""
        prog = np.zeros((8, 4), dtype=np.int16)
        prog[:, 0] = OPS["NOP"]

        c1 = corrupt_program(prog, corruption_p=0.5, rng=42)
        c2 = corrupt_program(prog, corruption_p=0.5, rng=42)
        c3 = corrupt_program(prog, corruption_p=0.5, rng=99)

        assert np.array_equal(c1, c2), "Identical seed must yield identical corruption"
        assert not np.array_equal(c1, c3), "Different seed must yield different corruption"

    def test_corrupted_instructions_are_valid(self):
        """Corrupted instructions adhere to VM contract bounds."""
        prog = np.zeros((32, 4), dtype=np.int16)
        corrupted = corrupt_program(prog, corruption_p=1.0, rng=123)

        assert np.all(corrupted[:, 0] >= 0)
        assert np.all(corrupted[:, 0] < len(OPS))
        assert np.all(corrupted[:, 1] >= 0)
        assert np.all(corrupted[:, 1] < 8)

    def test_sensor_noise_determinism(self):
        """apply_sensor_noise is deterministic with a seed."""
        sensed = np.ones(10, dtype=np.float32)
        n1 = apply_sensor_noise(sensed, sigma=0.5, rng=77)
        n2 = apply_sensor_noise(sensed, sigma=0.5, rng=77)
        n3 = apply_sensor_noise(sensed, sigma=0.5, rng=88)

        assert np.array_equal(n1, n2)
        assert not np.array_equal(n1, n3)


class TestReflexTableAndGenome:
    """Verify ReflexTable genome serialization, decoding, and mutations."""

    def test_reflex_table_default(self):
        """Default ReflexTable sets up 4 valid reflex programs."""
        table = ReflexTable.default()
        assert len(table) == N_REFLEXES
        for r in range(N_REFLEXES):
            prog = table.get_program(r)
            assert prog.shape == (MAX_REFLEX_LEN, 4)
            assert prog[0, 0] in OPS.values()

    def test_reflex_table_roundtrip_genome(self):
        """ReflexTable encodes to 96 bytes and decodes back faithfully."""
        table = ReflexTable.default()
        genome_bytes = table.to_genome()
        assert genome_bytes.shape == (REFLEX_GENOME_BYTES,)

        decoded_table = reflex_from_genome(genome_bytes)
        assert np.array_equal(table.programs, decoded_table.programs)

    def test_mutate_reflex_determinism(self):
        """mutate_reflex alters genome bytes reproducibly under seeded RNG."""
        raw_bytes = np.zeros(REFLEX_GENOME_BYTES, dtype=np.uint8)
        m1 = mutate_reflex(raw_bytes, rng=42, mutation_rate=0.2)
        m2 = mutate_reflex(raw_bytes, rng=42, mutation_rate=0.2)
        m3 = mutate_reflex(raw_bytes, rng=99, mutation_rate=0.2)

        assert np.array_equal(m1, m2)
        assert not np.array_equal(m1, m3)
        assert np.sum(m1 != raw_bytes) > 0


class TestShapesForNAgents:
    """Verify exact output shapes for arbitrary N agents."""

    @pytest.mark.parametrize("n", [1, 5, 50, 500])
    def test_vectorized_shapes_for_n(self, n: int):
        """All limits, reflexes, and costs preserve exact [N] shapes."""
        genes = make_genes(n=n)
        energy = np.linspace(5, 40, n, dtype=np.float32)
        health = np.linspace(0.2, 1.0, n, dtype=np.float32)
        t_body = np.ones(n, dtype=np.float32)
        t_opt = np.ones(n, dtype=np.float32)
        toxin = np.zeros(n, dtype=np.float32)
        damage = np.zeros(n, dtype=np.float32)

        # 1. cognitive_limits
        res = cognitive_limits(energy, health, t_body, t_opt, toxin, damage, genes)
        assert res["budget"].shape == (n,)
        assert res["budget"].dtype == np.int32
        assert res["max_len"].shape == (n,)
        assert res["max_len"].dtype == np.int32
        assert res["sensor_noise"].shape == (n,)
        assert res["sensor_noise"].dtype == np.float32
        assert res["corruption_p"].shape == (n,)
        assert res["corruption_p"].dtype == np.float32
        assert res["brain_cost"].shape == (n,)
        assert res["brain_cost"].dtype == np.float32

        # 2. ReflexTable batch
        table = ReflexTable.default(n_agents=n)
        assert table.programs.shape == (n, N_REFLEXES, MAX_REFLEX_LEN, 4)
        assert table.to_genome().shape == (n, REFLEX_GENOME_BYTES)

        # 3. reflex_priority batch
        state_batch = np.zeros((n, 4), dtype=np.float32)
        state_batch[:, 0] = 1.0  # Pain emergency for all
        active = reflex_priority(state_batch, genes_uint8=genes)
        assert active.shape == (n,)
        assert active.dtype == np.int32
        assert np.all(active == REFLEX_PAIN)

        # 4. override_cost batch
        costs = override_cost(active)
        assert costs.shape == (n,)
        assert costs.dtype == np.float32
        assert np.all(costs > 0.0)

        # 5. corrupt_program batch
        progs = np.zeros((n, 8, 4), dtype=np.int16)
        corrupted = corrupt_program(progs, res["corruption_p"], rng=42)
        assert corrupted.shape == (n, 8, 4)
        assert corrupted.dtype == np.int16
