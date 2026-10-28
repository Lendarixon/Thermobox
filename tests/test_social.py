"""Unit tests for thermobox.social module."""
import numpy as np
import pytest

from thermobox.social import (
    N_CONTEXTS,
    CONTEXT_NAMES,
    CTX_HARVEST,
    CTX_REACT,
    CTX_TRADE,
    CTX_SEIZE,
    CTX_INFORM,
    CTX_MOVE,
    PRESTIGE_WEIGHTS,
    init_competence,
    update_competence,
    competence_scalar,
    competence_vector,
    prestige,
    perceive,
    relatedness,
    mate_score,
    choose_mate,
    sigmoid,
)


def test_context_classes():
    assert N_CONTEXTS == 6
    assert len(CONTEXT_NAMES) == 6
    assert CTX_HARVEST == 0
    assert CTX_REACT == 1
    assert CTX_TRADE == 2
    assert CTX_SEIZE == 3
    assert CTX_INFORM == 4
    assert CTX_MOVE == 5


def test_competence_converges_to_outcome_ratio():
    """Verify competence converges to outcome ratio via EMA squashed by sigmoid."""
    n_agents = 3
    comp = init_competence(n_agents)
    assert comp.shape == (n_agents, 6)
    assert np.allclose(comp, 0.5)

    # Agent 0: superior performance (realized 1.5, expected 0.5 -> delta = +1.0)
    # Agent 1: baseline neutral performance (realized 0.5, expected 0.5 -> delta = 0.0)
    # Agent 2: inferior performance (realized 0.0, expected 1.0 -> delta = -1.0)
    ctx = CTX_HARVEST
    rate = 0.1
    for _ in range(250):
        update_competence(
            comp,
            idx=np.array([0, 1, 2]),
            ctx_class=ctx,
            realized=np.array([1.5, 0.5, 0.0]),
            expected=np.array([0.5, 0.5, 1.0]),
            rate=rate,
        )

    # Theoretical convergence targets: sigmoid(delta)
    expected_0 = sigmoid(1.0)
    expected_1 = sigmoid(0.0)
    expected_2 = sigmoid(-1.0)

    assert np.isclose(comp[0, ctx], expected_0, atol=1e-3)
    assert np.isclose(comp[1, ctx], expected_1, atol=1e-3)
    assert np.isclose(comp[2, ctx], expected_2, atol=1e-3)

    # Outcome ratio ordering
    assert comp[0, ctx] > comp[1, ctx] > comp[2, ctx]

    # Test summary helpers
    vec = competence_vector(comp, 0)
    assert vec.shape == (6,)
    assert np.isclose(vec[ctx], comp[0, ctx])

    scalar_means = competence_scalar(comp)
    assert scalar_means.shape == (3,)
    assert scalar_means[0] > scalar_means[2]


def test_prestige_monotone():
    """Verify prestige is strictly monotone in each of its inputs and bounded in [0, 1]."""
    # Baseline input arrays
    energy = np.array([50.0, 50.0], dtype=np.float32)
    trust_in = np.array([0.5, 0.5], dtype=np.float32)
    comp_mean = np.array([0.5, 0.5], dtype=np.float32)
    kin = np.array([2.0, 2.0], dtype=np.float32)
    wealth_rank = np.array([0.5, 0.5], dtype=np.float32)

    base_p = prestige(energy, trust_in, comp_mean, kin, wealth_rank)
    assert base_p.shape == (2,)
    assert 0.0 <= base_p[0] <= 1.0

    # 1. Monotone in energy
    p_energy_inc = prestige(energy + 50.0, trust_in, comp_mean, kin, wealth_rank)
    assert np.all(p_energy_inc > base_p)

    # 2. Monotone in trust_in
    p_trust_inc = prestige(energy, trust_in + 0.3, comp_mean, kin, wealth_rank)
    assert np.all(p_trust_inc > base_p)

    # 3. Monotone in comp_mean
    p_comp_inc = prestige(energy, trust_in, comp_mean + 0.3, kin, wealth_rank)
    assert np.all(p_comp_inc > base_p)

    # 4. Monotone in kin
    p_kin_inc = prestige(energy, trust_in, comp_mean, kin + 5.0, wealth_rank)
    assert np.all(p_kin_inc > base_p)

    # 5. Monotone in wealth_rank
    p_wealth_inc = prestige(energy, trust_in, comp_mean, kin, wealth_rank + 0.3)
    assert np.all(p_wealth_inc > base_p)

    # Extreme bounds test
    min_p = prestige(np.zeros(2), np.zeros(2), np.zeros(2), np.zeros(2), np.zeros(2))
    max_p = prestige(np.full(2, 1e6), np.ones(2), np.ones(2), np.full(2, 1e6), np.ones(2))
    assert np.all(min_p >= 0.0)
    assert np.all(max_p <= 1.0)
    assert np.all(max_p > min_p)

    # Check documented weights
    assert np.isclose(sum(PRESTIGE_WEIGHTS.values()), 1.0)


def test_perception_noise_ordering():
    """Verify perception noise shrinks with perception/vigilance and grows with distance."""
    rng = np.random.default_rng(12345)
    true_val = 10.0
    n_samples = 15000

    # Test perception ordering (vigilance: high vs low, same distance)
    obs_high_v = np.array([perceive(true_val, vigilance_or_percept=0.9, distance=2.0, rng=rng) for _ in range(n_samples)])
    obs_low_v = np.array([perceive(true_val, vigilance_or_percept=0.1, distance=2.0, rng=rng) for _ in range(n_samples)])

    std_high_v = np.std(obs_high_v)
    std_low_v = np.std(obs_low_v)
    # Higher vigilance -> smaller noise variance
    assert std_high_v < std_low_v

    # Test distance ordering (distance: short vs long, same vigilance)
    obs_short_d = np.array([perceive(true_val, vigilance_or_percept=0.5, distance=1.0, rng=rng) for _ in range(n_samples)])
    obs_long_d = np.array([perceive(true_val, vigilance_or_percept=0.5, distance=10.0, rng=rng) for _ in range(n_samples)])

    std_short_d = np.std(obs_short_d)
    std_long_d = np.std(obs_long_d)
    # Larger distance -> larger noise variance
    assert std_short_d < std_long_d


def test_relatedness():
    """Verify kinship lookup from parent pedigree matches biological coefficients."""
    # Lineage setup:
    # 0, 1: Founders (grandparents)
    # 2: Child of 0 and 1
    # 3: Child of 0 and 1 (full sibling of 2)
    # 4: Child of 2 (grandchild of 0, 1)
    # 5: Child of 3 (cousin of 4)
    # 6: Unrelated agent
    parent_arrays = np.array([
        [-1, -1],  # 0
        [-1, -1],  # 1
        [0, 1],    # 2
        [0, 1],    # 3
        [2, -1],   # 4
        [3, -1],   # 5
        [-1, -1],  # 6
    ])

    # Self
    assert np.isclose(relatedness(parent_arrays, 4, 4), 1.0)
    # Parent - offspring (4 and 2)
    assert np.isclose(relatedness(parent_arrays, 4, 2), 0.5)
    # Full siblings (2 and 3)
    assert np.isclose(relatedness(parent_arrays, 2, 3), 0.5)
    # Grandparent - grandchild (4 and 0)
    assert np.isclose(relatedness(parent_arrays, 4, 0), 0.25)
    # Cousins (4 and 5)
    assert np.isclose(relatedness(parent_arrays, 4, 5), 0.125)
    # Unrelated (4 and 6)
    assert np.isclose(relatedness(parent_arrays, 4, 6), 0.0)

    # 1D single-parent pedigree
    p_1d = np.array([-1, 0, 1])
    assert np.isclose(relatedness(p_1d, 1, 0), 0.5)
    assert np.isclose(relatedness(p_1d, 2, 0), 0.25)


def test_kin_penalty_reduces_choice_of_close_relatives():
    """Verify kin avoidance penalty (k * kinship^2) statistically reduces inbreeding."""
    rng = np.random.default_rng(999)
    # Two candidates with identical scores
    scores = np.array([2.0, 2.0])
    # Candidate 0 is unrelated (kinship 0.0), Candidate 1 is close relative (kinship 0.5)
    kinship = np.array([0.0, 0.5])
    courtship_budget = 10.0

    choices = [choose_mate(scores, kinship, courtship_budget, rng=rng, k=3.0) for _ in range(3000)]
    c0_count = choices.count(0)
    c1_count = choices.count(1)

    # Unrelated candidate chosen much more frequently
    assert c0_count > c1_count * 1.5
    # Relative is penalized but not banned (emergent soft penalty)
    assert c1_count > 0


def test_assortment_emerges_when_similarity_weight_positive():
    """Verify positive assortment emerges when similarity weight is positive."""
    rng = np.random.default_rng(42)

    # Two types of choosers: Low trait (0.2) and High trait (0.8)
    cand_traits = np.array([0.1, 0.3, 0.7, 0.9])
    kinship = np.zeros(len(cand_traits))

    pref_high_sim = {
        "health": 0.0,
        "wealth": 0.0,
        "competence": 0.0,
        "prestige": 0.0,
        "similarity": 3.0,
        "novelty": 0.0,
    }

    low_chooser_trait = 0.2
    high_chooser_trait = 0.8

    # Similarity = negative distance to chooser's trait
    sim_for_low = 1.0 - np.abs(cand_traits - low_chooser_trait)
    sim_for_high = 1.0 - np.abs(cand_traits - high_chooser_trait)

    scores_low = mate_score(pref_high_sim, {"similarity": sim_for_low})
    scores_high = mate_score(pref_high_sim, {"similarity": sim_for_high})

    n_trials = 2000
    chosen_traits_low = []
    chosen_traits_high = []

    for _ in range(n_trials):
        idx_low = choose_mate(scores_low, kinship, courtship_cost_budget=5.0, rng=rng)
        idx_high = choose_mate(scores_high, kinship, courtship_cost_budget=5.0, rng=rng)
        chosen_traits_low.append(cand_traits[idx_low])
        chosen_traits_high.append(cand_traits[idx_high])

    mean_low = np.mean(chosen_traits_low)
    mean_high = np.mean(chosen_traits_high)

    # Significant positive assortment
    assert mean_high > mean_low
    assert mean_low < 0.4
    assert mean_high > 0.6


def test_budget_exhaustion():
    """Verify choose_mate returns -1 when courtship cost budget is insufficient."""
    scores = np.array([5.0, 4.0])
    kinship = np.zeros(2)

    # Exhausted budget
    assert choose_mate(scores, kinship, courtship_cost_budget=0.0) == -1
    assert choose_mate(scores, kinship, courtship_cost_budget=-1.0) == -1
    # Empty candidates
    assert choose_mate(np.array([]), np.array([]), courtship_cost_budget=10.0) == -1


def test_determinism():
    """Verify identical seeds produce bitwise identical sequences."""
    rng1 = np.random.default_rng(2026)
    rng2 = np.random.default_rng(2026)

    obs1 = [perceive(5.0, 0.5, 2.0, rng=rng1) for _ in range(10)]
    obs2 = [perceive(5.0, 0.5, 2.0, rng=rng2) for _ in range(10)]
    assert np.allclose(obs1, obs2)

    scores = np.array([1.0, 2.0, 3.0])
    kinship = np.array([0.0, 0.1, 0.2])
    choices1 = [choose_mate(scores, kinship, 5.0, rng=rng1) for _ in range(10)]
    choices2 = [choose_mate(scores, kinship, 5.0, rng=rng2) for _ in range(10)]
    assert choices1 == choices2


def test_prestige_alternative_signature():
    """Verify prestige works when called with (energy, trust, success_rate, kin_count, comp, ctx_idx)."""
    energy = np.array([100.0, 20.0])
    trust = np.array([0.8, 0.2])
    success_rate = np.array([0.9, 0.3])
    kin_count = np.array([4.0, 0.0])
    comp = np.array([[0.9, 0.8, 0.7, 0.6, 0.5, 0.4], [0.3, 0.2, 0.1, 0.2, 0.3, 0.2]])

    p = prestige(energy, trust, success_rate, kin_count, comp, CTX_HARVEST)
    assert p.shape == (2,)
    assert 0.0 <= p[0] <= 1.0
    assert 0.0 <= p[1] <= 1.0
    assert p[0] > p[1]


def test_mate_score_matrix_and_deviation_bonus():
    """Verify mate_score with array candidates and expression deviation bonus."""
    # Weights: health, wealth, competence, prestige, similarity, novelty
    pref_array = np.array([1.0, 1.0, 1.0, 1.0, 0.0, 2.0])
    # 2 candidates with 6 traits
    cands = np.array([
        [0.8, 50.0, 0.7, 0.6, 0.5, 0.1],
        [0.8, 50.0, 0.7, 0.6, 0.5, 0.1],
    ])
    # Candidate 1 gets an expression deviation bonus
    bonus = np.array([0.0, 0.5])
    scores = mate_score(pref_array, cands, expression_deviation_bonus=bonus)
    assert scores.shape == (2,)
    assert scores[1] > scores[0]
    assert np.isclose(scores[1] - scores[0], 2.0 * 0.5)


def test_relatedness_dict_input():
    """Verify relatedness works when parent_arrays is a dict with 'parent' and 'id'."""
    data = {
        "id": np.array([100, 101, 102]),
        "parent": np.array([-1, 100, 101]),
    }
    # 102 is child of 101, 101 is child of 100
    assert np.isclose(relatedness(data, 102, 101), 0.5)
    assert np.isclose(relatedness(data, 102, 100), 0.25)
    assert np.isclose(relatedness(data, 100, 102), 0.25)

