"""Tests for thermobox.channels."""
from __future__ import annotations
import numpy as np
import pytest
from thermobox.channels import (
    ChannelSpec,
    Lexicons,
    encode,
    transmit,
    decode,
    learn_from_outcome,
    learn_ostensive,
    imitate_convention,
    costs,
    success_rate,
    association_agreement,
    mutual_information_estimate,
    distinct_patterns_per_meaning,
)


def test_channel_spec():
    spec = ChannelSpec(
        medium="acoustic",
        range=10,
        bandwidth=4,
        alphabet=8,
        noise=0.05,
        persistence=0.0,
        emit_cost=0.2,
        attend_cost=0.05,
    )
    assert spec.medium == "acoustic"
    assert spec.range == 10
    assert spec.bandwidth == 4
    assert spec.alphabet == 8
    assert spec.noise == 0.05
    assert spec.persistence == 0.0
    assert spec.emit_cost == 0.2
    assert spec.attend_cost == 0.05


def test_lexicons_init():
    lex = Lexicons(n_agents=5, n_meanings=12, alphabet=8, symbols=2, rng=42)
    assert lex.production.shape == (5, 12, 2)
    assert lex.assoc.shape == (5, 12, 8)
    assert lex.production.dtype == np.int32
    assert np.all(lex.production >= 0) and np.all(lex.production < 8)
    assert np.all(lex.assoc >= 0.0)


def test_random_agents_low_agreement():
    """Two randomly initialized agents have low agreement."""
    lex = Lexicons(n_agents=10, n_meanings=30, alphabet=16, symbols=2, rng=123)
    agree = association_agreement(lex, 0, 1)
    # Expected agreement for random independent associations across 16 symbols is ~1/16 = 0.0625
    assert 0.0 <= agree <= 0.3


def test_ostensive_training_raises_agreement():
    """Ostensive training raises association agreement between learner and teacher."""
    lex = Lexicons(n_agents=4, n_meanings=20, alphabet=12, symbols=2, rng=7)
    teacher = 0
    learner = 1

    agree_before = association_agreement(lex, teacher, learner)

    # Train learner ostensively on teacher's produced patterns
    for m in range(lex.n_meanings):
        pattern = encode(lex, teacher, m)
        learn_ostensive(lex, learner, pattern, m, lr=2.0)

    agree_after = association_agreement(lex, teacher, learner)
    assert agree_after > agree_before
    assert agree_after >= 0.85


def test_noise_lowers_success():
    """Noise in the channel lowers communication success rate."""
    spec_clean = ChannelSpec("visual", range=20, bandwidth=4, alphabet=10, noise=0.0, persistence=0.0, emit_cost=0.1, attend_cost=0.02)
    spec_noisy = ChannelSpec("visual", range=20, bandwidth=4, alphabet=10, noise=0.8, persistence=0.0, emit_cost=0.1, attend_cost=0.02)

    lex = Lexicons(n_agents=2, n_meanings=15, alphabet=10, symbols=2, rng=99)
    teacher = 0
    learner = 1

    # First train learner ostensively so baseline communication is high
    for m in range(lex.n_meanings):
        learn_ostensive(lex, learner, encode(lex, teacher, m), m, lr=3.0)

    # Test clean transmission
    clean_hits = 0
    rng_test = np.random.default_rng(1001)
    n_trials = 60
    for i in range(n_trials):
        m = i % lex.n_meanings
        pat = encode(lex, teacher, m)
        rx = transmit(pat, distance=1, crowding=0, spec=spec_clean, rng=rng_test)
        decoded_m, _ = decode(lex, learner, rx)
        if decoded_m == m:
            clean_hits += 1

    rate_clean = success_rate(clean_hits, n_trials)

    # Test noisy transmission
    noisy_hits = 0
    for i in range(n_trials):
        m = i % lex.n_meanings
        pat = encode(lex, teacher, m)
        rx = transmit(pat, distance=5, crowding=2, spec=spec_noisy, rng=rng_test)
        decoded_m, _ = decode(lex, learner, rx)
        if decoded_m == m:
            noisy_hits += 1

    rate_noisy = success_rate(noisy_hits, n_trials)

    assert rate_clean >= 0.70
    assert rate_noisy < rate_clean


def test_costs_positive():
    """Costs of emission and attention are strictly positive for non-empty patterns."""
    spec = ChannelSpec("chemical", range=5, bandwidth=3, alphabet=6, noise=0.1, persistence=1.0, emit_cost=0.5, attend_cost=0.1)
    pattern = np.array([2, 5], dtype=np.int32)
    emit, attend = costs(pattern, spec)
    assert emit > 0.0
    assert attend > 0.0
    assert emit == pytest.approx(0.5 * 2)
    assert attend == pytest.approx(0.1 * 2)


def test_imitation_weight_1_copies():
    """Imitation with weight 1.0 makes an exact copy of teacher's convention."""
    lex = Lexicons(n_agents=3, n_meanings=10, alphabet=8, symbols=3, rng=555)
    learner = 1
    teacher = 0
    meaning = 4

    assert not np.array_equal(lex.production[learner, meaning], lex.production[teacher, meaning]) or not np.allclose(lex.assoc[learner, meaning], lex.assoc[teacher, meaning])

    imitate_convention(lex, learner, teacher, meaning, weight=1.0)

    assert np.array_equal(lex.production[learner, meaning], lex.production[teacher, meaning])
    assert np.allclose(lex.assoc[learner, meaning], lex.assoc[teacher, meaning])


def test_determinism():
    """Identical RNG seeds produce identical lexicons and transmission outputs."""
    lex1 = Lexicons(n_agents=4, n_meanings=8, alphabet=6, symbols=2, rng=12345)
    lex2 = Lexicons(n_agents=4, n_meanings=8, alphabet=6, symbols=2, rng=12345)

    assert np.array_equal(lex1.production, lex2.production)
    assert np.array_equal(lex1.assoc, lex2.assoc)

    spec = ChannelSpec("sound", range=15, bandwidth=2, alphabet=6, noise=0.3, persistence=0.0, emit_cost=0.1, attend_cost=0.01)
    pat = np.array([1, 4], dtype=np.int32)

    tx1 = transmit(pat, distance=3, crowding=1, spec=spec, rng=np.random.default_rng(999))
    tx2 = transmit(pat, distance=3, crowding=1, spec=spec, rng=np.random.default_rng(999))

    assert np.array_equal(tx1, tx2)


def test_learn_from_outcome():
    lex = Lexicons(n_agents=2, n_meanings=5, alphabet=6, symbols=2, rng=11)
    pattern = np.array([2, 3], dtype=np.int32)
    meaning = 1

    val_before = float(lex.assoc[0, meaning, 2])
    learn_from_outcome(lex, listener=0, pattern=pattern, meaning_decoded=meaning, reward=1.0, lr=0.5)
    val_after_pos = float(lex.assoc[0, meaning, 2])
    assert val_after_pos > val_before

    learn_from_outcome(lex, listener=0, pattern=pattern, meaning_decoded=meaning, reward=-2.0, lr=0.5)
    val_after_neg = float(lex.assoc[0, meaning, 2])
    assert val_after_neg < val_after_pos


def test_mutual_information_estimate():
    labels_x = np.array([0, 1, 0, 1, 2, 2, 0, 1])
    labels_y_identical = labels_x.copy()
    labels_y_indep = np.array([1, 0, 1, 0, 0, 1, 1, 0])

    mi_high = mutual_information_estimate(labels_x, labels_y_identical)
    mi_low = mutual_information_estimate(labels_x, labels_y_indep)

    assert mi_high > 1.0
    assert mi_low < mi_high


def test_distinct_patterns_per_meaning():
    lex = Lexicons(n_agents=2, n_meanings=10, alphabet=8, symbols=3, rng=77)
    ratio = distinct_patterns_per_meaning(lex, 0)
    assert 0.0 < ratio <= 1.0
