"""Tests for thermobox.signal_metrics."""

import numpy as np

from thermobox.signal_metrics import (
    causal_influence,
    message_entropy,
    topographic_similarity,
)


def test_compositional_topsim_high():
    rng = np.random.default_rng(0)
    n = 60
    meanings = rng.integers(0, 4, size=(n, 2))
    alphabet = ["a", "b", "c", "d"]
    messages = ["".join(alphabet[int(v)] for v in row) for row in meanings]
    assert topographic_similarity(meanings, messages) > 0.9


def test_random_topsim_low():
    rng = np.random.default_rng(1)
    n = 200
    meanings = rng.integers(0, 3, size=(n, 3))
    alphabet = ["a", "b", "c", "d"]
    messages = [
        "".join(alphabet[int(x)] for x in rng.integers(0, 4, size=4)) for _ in range(n)
    ]
    assert abs(topographic_similarity(meanings, messages)) < 0.2


def test_entropy_constant_zero():
    assert message_entropy(["aa", "aa", "aa"]) == 0.0
    assert message_entropy(["a", "b"]) > 0.0


def test_influence_identical_zero():
    rng = np.random.default_rng(2)
    with_a = rng.integers(0, 3, size=(5, 200))
    assert causal_influence(with_a, with_a.copy()) == 0.0
    base = rng.integers(0, 3, size=500)
    assert causal_influence(base, base.copy()) == 0.0


def test_influence_shifted_positive():
    with_a = np.zeros((3, 200), dtype=int)
    without = np.ones(200, dtype=int)
    assert causal_influence(with_a, without) > 0.9
