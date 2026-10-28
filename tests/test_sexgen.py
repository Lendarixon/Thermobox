"""Tests for thermobox/sexgen.py."""
from __future__ import annotations
import numpy as np
import pytest

from thermobox.sexgen import (
    SEX_FEMALE,
    SEX_MALE,
    TRAIT_NAMES,
    STYLE_DIM,
    STYLE_NAMES,
    EXPR_MIN,
    EXPR_MAX,
    BIO_BASE_TABLE,
    BIO_STYLE_BASE,
    determine_sex,
    is_male,
    is_female,
    inherit_sex,
    sex_ratio,
    male_fraction,
    bio_base,
    bio_base_style,
    effective_style,
    norm_of_sex,
    deviation,
    learn_expression,
    information_cost_multiplier,
    attractiveness_bonus,
)


class TestSexDetermination:
    """Test sex chromosome locus and sex determination."""

    def test_determine_sex_single(self):
        # Allele 0 = X-like, Allele 1 = Y-like
        # Female: sum == 0 ([0, 0])
        female_chr = np.array([0, 0], dtype=np.uint8)
        assert determine_sex(female_chr) == SEX_FEMALE
        assert is_female(female_chr) is True
        assert is_male(female_chr) is False

        # Male: sum >= 1 ([0, 1], [1, 0], [1, 1])
        male_chr_01 = np.array([0, 1], dtype=np.uint8)
        male_chr_10 = np.array([1, 0], dtype=np.uint8)
        male_chr_11 = np.array([1, 1], dtype=np.uint8)

        for m_chr in (male_chr_01, male_chr_10, male_chr_11):
            assert determine_sex(m_chr) == SEX_MALE
            assert is_male(m_chr) is True
            assert is_female(m_chr) is False

    def test_determine_sex_batch(self):
        chrs = np.array([
            [0, 0],  # female
            [0, 1],  # male
            [1, 0],  # male
            [0, 0],  # female
        ], dtype=np.uint8)
        sexes = determine_sex(chrs)
        np.testing.assert_array_equal(sexes, [SEX_FEMALE, SEX_MALE, SEX_MALE, SEX_FEMALE])
        np.testing.assert_array_equal(is_male(chrs), [False, True, True, False])
        np.testing.assert_array_equal(is_female(chrs), [True, False, False, True])


class TestMendelianInheritance:
    """Test Mendelian segregation, 1:1 ratio, and inheritance determinism."""

    def test_mendelian_ratio_1_to_1_over_10000_children(self):
        # Mother XX ([0, 0]), Father XY ([0, 1])
        rng = np.random.default_rng(2026)
        n_children = 10000

        mothers = np.zeros((n_children, 2), dtype=np.uint8)
        fathers = np.tile(np.array([0, 1], dtype=np.uint8), (n_children, 1))

        children = inherit_sex(mothers, fathers, rng=rng)
        assert children.shape == (n_children, 2)
        assert children.dtype == np.uint8

        # All children inherit allele 0 from mother, and 0 or 1 from father
        np.testing.assert_array_equal(children[:, 0], 0)
        assert set(np.unique(children[:, 1])).issubset({0, 1})

        # Check ratio ~ 1.0 (1:1) within small statistical tolerance
        # Standard deviation for Binomial(10000, 0.5) is 50. 3 sigma = 150 -> 4850..5150
        ratio = sex_ratio(children)
        assert abs(ratio - 1.0) < 0.05, f"Expected sex ratio ~1.0, got {ratio}"

        frac = male_fraction(children)
        assert abs(frac - 0.5) < 0.025, f"Expected male fraction ~0.5, got {frac}"

    def test_mendelian_ratio_with_alive_mask(self):
        rng = np.random.default_rng(1234)
        n = 10000
        mothers = np.zeros((n, 2), dtype=np.uint8)
        fathers = np.tile([1, 0], (n, 1)).astype(np.uint8)

        children = inherit_sex(mothers, fathers, rng=rng)
        alive = np.ones(n, dtype=bool)
        alive[::2] = False  # kill half

        ratio = sex_ratio(children, alive=alive)
        assert abs(ratio - 1.0) < 0.08

    def test_inheritance_determinism(self):
        # Two runs with same seed must yield identical children
        mother = np.array([0, 0], dtype=np.uint8)
        father = np.array([0, 1], dtype=np.uint8)

        mothers = np.tile(mother, (100, 1))
        fathers = np.tile(father, (100, 1))

        c1 = inherit_sex(mothers, fathers, rng=np.random.default_rng(777))
        c2 = inherit_sex(mothers, fathers, rng=np.random.default_rng(777))
        np.testing.assert_array_equal(c1, c2)

        # Different seeds yield different realizations
        c3 = inherit_sex(mothers, fathers, rng=np.random.default_rng(888))
        assert not np.array_equal(c1, c3)

    def test_single_child_inheritance(self):
        rng = np.random.default_rng(999)
        mother = np.array([0, 0], dtype=np.uint8)
        father = np.array([0, 1], dtype=np.uint8)
        child = inherit_sex(mother, father, rng=rng)
        assert child.shape == (2,)
        assert child[0] == 0
        assert child[1] in (0, 1)


class TestBiologicalBase:
    """Test biological base multipliers per sex and trait overlap."""

    def test_bio_base_values_and_overlap(self):
        # Female vs Male traits
        # Check specific expected traits: strength, risk, investment, metab, fecund
        assert bio_base(SEX_FEMALE, "investment") == 1.5
        assert bio_base(SEX_MALE, "investment") == 0.6

        assert bio_base(SEX_FEMALE, "strength") == 0.9
        assert bio_base(SEX_MALE, "strength") == 1.1

        assert bio_base(SEX_FEMALE, "risk") == 0.9
        assert bio_base(SEX_MALE, "risk") == 1.1

        # Check trait overlap (neither is extreme/dimorphic: ratio within reasonable range [0.4, 2.5])
        for trait in TRAIT_NAMES:
            f_val = bio_base(SEX_FEMALE, trait)
            m_val = bio_base(SEX_MALE, trait)
            assert 0.4 < f_val < 2.0
            assert 0.4 < m_val < 2.0
            assert 0.4 <= (f_val / m_val) <= 2.5

    def test_bio_base_string_and_array_inputs(self):
        assert bio_base("female", "investment") == 1.5
        assert bio_base("male", "investment") == 0.6

        sex_arr = np.array([SEX_FEMALE, SEX_MALE, SEX_FEMALE], dtype=np.uint8)
        multipliers = bio_base(sex_arr, "strength")
        np.testing.assert_allclose(multipliers, [0.9, 1.1, 0.9])

    def test_unknown_trait_raises(self):
        with pytest.raises(KeyError):
            bio_base(SEX_FEMALE, "nonexistent_trait")


class TestSocialExpressionAndEffectiveStyle:
    """Test effective style, norms, and deviation."""

    def test_effective_style_multiplication(self):
        # effective_style = bio_base * expr
        expr = np.array([1.0, 1.0, 1.0, 1.0], dtype=np.float32)
        eff_female = effective_style(SEX_FEMALE, expr)
        eff_male = effective_style(SEX_MALE, expr)

        np.testing.assert_allclose(eff_female, BIO_STYLE_BASE[SEX_FEMALE])
        np.testing.assert_allclose(eff_male, BIO_STYLE_BASE[SEX_MALE])

        # Test precomputed base multiplier vector
        custom_base = np.array([1.2, 0.8, 1.0, 1.1], dtype=np.float32)
        eff_custom = effective_style(custom_base, expr)
        np.testing.assert_allclose(eff_custom, custom_base)

    def test_norm_of_sex(self):
        # Context group of 4 agents
        expr = np.array([
            [0.8, 0.8, 1.2, 1.0],
            [1.0, 1.0, 1.4, 1.2],
            [1.2, 1.4, 0.8, 0.8],
            [1.0, 1.2, 0.8, 1.0],
        ], dtype=np.float32)
        female_mask = np.array([True, True, False, False])
        male_indices = np.array([2, 3])

        f_norm = norm_of_sex(expr, female_mask)
        m_norm = norm_of_sex(expr, male_indices)

        np.testing.assert_allclose(f_norm, [0.9, 0.9, 1.3, 1.1])
        np.testing.assert_allclose(m_norm, [1.1, 1.3, 0.8, 0.9])

    def test_deviation_zero_at_norm(self):
        norm = np.array([1.0, 0.8, 1.2, 0.9], dtype=np.float32)
        # Individual matching norm exactly must have deviation == 0.0
        dev_exact = deviation(norm, norm)
        assert dev_exact == 0.0

        # Batch where first individual is identical to norm
        expr_batch = np.array([
            [1.0, 0.8, 1.2, 0.9],
            [1.5, 0.5, 0.5, 1.5],
        ], dtype=np.float32)
        dev_batch = deviation(expr_batch, norm)
        assert dev_batch[0] == 0.0
        assert dev_batch[1] > 0.0


class TestSocialLearningAndCosts:
    """Test learn_expression, information_cost_multiplier, attractiveness_bonus, bounds."""

    def test_learn_expression_imitation_step(self):
        expr = np.array([
            [0.6, 0.6, 0.6, 0.6],  # learner (idx 0)
            [1.2, 1.2, 1.2, 1.2],  # teacher (idx 1)
        ], dtype=np.float32)

        # Step towards teacher
        updated = learn_expression(expr, learner=0, teacher=1, prestige_weight=1.0, lr=0.5)
        # delta = 0.5 * 1.0 * (1.2 - 0.6) = 0.3 -> new val = 0.9
        np.testing.assert_allclose(updated[0], [0.9, 0.9, 0.9, 0.9])
        np.testing.assert_allclose(updated[1], [1.2, 1.2, 1.2, 1.2])

    def test_cost_monotone_and_bounds(self):
        # information_cost_multiplier must be monotonically increasing and within [1.0, 2.0]
        devs = np.linspace(0.0, 1.5, 50)
        costs = np.array([information_cost_multiplier(d) for d in devs])

        # Monotonically non-decreasing
        assert np.all(np.diff(costs) >= -1e-7), "Cost must be monotonically increasing"

        # Strictly increasing within [0, 1]
        mask_in_range = devs <= 1.0
        assert np.all(np.diff(costs[mask_in_range]) > 0), "Cost must be strictly increasing in [0, 1]"

        # Bounds: strictly within [1.0, 2.0]
        assert np.all(costs >= 1.0)
        assert np.all(costs <= 2.0)
        assert information_cost_multiplier(0.0) == 1.0
        assert information_cost_multiplier(1.0) == 2.0

    def test_bonus_sign_depends_on_preference_and_bounds(self):
        dev = 0.5  # positive deviation from norm

        # High novelty preference (> 1/3) yields positive bonus
        bonus_high = attractiveness_bonus(dev, novelty_pref=0.9)
        assert bonus_high > 0.0, f"Expected positive bonus for high novelty pref, got {bonus_high}"

        # Low novelty preference (< 1/3) yields negative bonus (conformity preference)
        bonus_low = attractiveness_bonus(dev, novelty_pref=0.1)
        assert bonus_low < 0.0, f"Expected negative bonus for low novelty pref, got {bonus_low}"

        # Zero deviation yields zero bonus regardless of preference
        assert attractiveness_bonus(0.0, novelty_pref=0.9) == 0.0
        assert attractiveness_bonus(0.0, novelty_pref=0.1) == 0.0

        # Test bounds across extreme values
        test_devs = np.array([0.0, 0.5, 1.0, 2.0])
        test_prefs = np.array([0.0, 0.5, 1.0])
        for d in test_devs:
            for p in test_prefs:
                b = attractiveness_bonus(d, p)
                assert -1.0 <= b <= 1.0, f"Bonus {b} out of bounds for dev={d}, pref={p}"

    def test_expression_bounds_clamped(self):
        # Learn step that would exceed bounds is clamped to [EXPR_MIN, EXPR_MAX] = [0.5, 1.5]
        expr = np.array([
            [1.4, 0.6, 1.0, 1.0],
            [1.5, 0.5, 1.0, 1.0],
        ], dtype=np.float32)

        # Huge step pushing learner past EXPR_MAX or below EXPR_MIN
        updated = learn_expression(expr, learner=0, teacher=1, prestige_weight=1.0, lr=10.0)
        assert np.all(updated[0] >= EXPR_MIN)
        assert np.all(updated[0] <= EXPR_MAX)
