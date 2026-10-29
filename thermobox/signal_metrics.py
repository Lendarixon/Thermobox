"""Signal metrics: topographic similarity, message entropy, causal influence."""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np


def _hamming(a: np.ndarray, b: np.ndarray) -> int:
    return int(np.sum(np.asarray(a) != np.asarray(b)))


def _edit_distance(s: Sequence, t: Sequence) -> int:
    """Levenshtein edit distance between two sequences."""
    m, n = len(s), len(t)
    if m == 0:
        return n
    if n == 0:
        return m
    prev = list(range(n + 1))
    for i in range(1, m + 1):
        cur = [i] + [0] * n
        si = s[i - 1]
        for j in range(1, n + 1):
            cost = 0 if si == t[j - 1] else 1
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost)
        prev = cur
    return prev[n]


def _average_ranks(x: np.ndarray) -> np.ndarray:
    """Average ranks (1-based) with ties averaged; numpy only."""
    x = np.asarray(x, dtype=float)
    order = np.argsort(x, kind="mergesort")
    ranks = np.empty_like(order, dtype=float)
    n = len(x)
    i = 0
    while i < n:
        j = i
        while j + 1 < n and x[order[j + 1]] == x[order[i]]:
            j += 1
        avg = (i + j) / 2.0 + 1.0
        ranks[order[i : j + 1]] = avg
        i = j + 1
    return ranks


def _spearman(a: np.ndarray, b: np.ndarray) -> float:
    """Spearman rank correlation via average ranks; 0.0 if undefined."""
    a = np.asarray(a, dtype=float)
    b = np.asarray(b, dtype=float)
    if a.size < 2:
        return 0.0
    ra = _average_ranks(a)
    rb = _average_ranks(b)
    sa = np.std(ra)
    sb = np.std(rb)
    if sa == 0.0 or sb == 0.0:
        return 0.0
    cov = np.mean((ra - np.mean(ra)) * (rb - np.mean(rb)))
    return float(cov / (sa * sb))


def topographic_similarity(meanings: np.ndarray, messages: Sequence) -> float:
    """Spearman correlation of meaning vs message pairwise distances.

    Args:
        meanings: Array of shape (n_samples, n_dims) of discrete meanings;
            pairwise distance is Hamming distance.
        messages: Length-n sequence of messages (strings or token
            sequences); pairwise distance is Levenshtein edit distance.

    Returns:
        Spearman rho in [-1, 1]; 0.0 when undefined (fewer than 2 pairs
        or constant distance vector).
    """
    meanings = np.asarray(meanings)
    messages = list(messages)
    n = len(messages)
    if meanings.shape[0] != n:
        raise ValueError("meanings and messages must have the same length")
    if n < 2:
        return 0.0
    dm: list[float] = []
    ds: list[float] = []
    for i in range(n):
        for j in range(i + 1, n):
            dm.append(float(_hamming(meanings[i], meanings[j])))
            ds.append(float(_edit_distance(messages[i], messages[j])))
    return _spearman(np.asarray(dm), np.asarray(ds))


def message_entropy(messages: Sequence) -> float:
    """Shannon entropy (nats) of the empirical message distribution.

    Args:
        messages: Sequence of hashable messages (strings or tuples).

    Returns:
        Entropy in nats; 0.0 for empty input or a constant message.
    """
    messages = list(messages)
    if len(messages) == 0:
        return 0.0
    keys = []
    for m in messages:
        keys.append(m if isinstance(m, str) else tuple(m))
    _, counts = np.unique(np.asarray(keys, dtype=object), return_counts=True)
    p = counts.astype(float) / counts.sum()
    return float(-np.sum(p * np.log(p)))


def _tv(p: np.ndarray, q: np.ndarray) -> float:
    return 0.5 * float(np.sum(np.abs(p - q)))


def _empirical_dist(sample: np.ndarray, labels: np.ndarray) -> np.ndarray:
    return np.asarray([np.mean(sample == v) for v in labels], dtype=float)


def causal_influence(
    listener_actions_with: np.ndarray,
    listener_actions_without: np.ndarray,
) -> float:
    """Mean total-variation distance between action distributions.

    Args:
        listener_actions_with: Discrete actions sampled with the message,
            shape (n_messages, n_trials) or 1D (n_trials,).
        listener_actions_without: Same-format actions sampled without the
            message; either shape (n_trials,) (shared baseline compared
            against every row of ``with``) or the same shape as ``with``.

    Returns:
        Mean total-variation distance over message contexts; 0.0 for
        identical distributions.
    """
    w = np.asarray(listener_actions_without)
    v = np.asarray(listener_actions_with)
    if v.ndim == 1 and w.ndim == 1:
        labels = np.unique(np.concatenate([v.ravel(), w.ravel()]))
        return _tv(_empirical_dist(v.ravel(), labels), _empirical_dist(w.ravel(), labels))
    if v.ndim == 2 and w.ndim == 1:
        labels = np.unique(np.concatenate([v.ravel(), w.ravel()]))
        q = _empirical_dist(w.ravel(), labels)
        return float(np.mean([_tv(_empirical_dist(row, labels), q) for row in v]))
    if v.ndim == 2 and w.ndim == 2:
        if v.shape != w.shape:
            raise ValueError("shapes must match or `without` must be 1D")
        dists = []
        for row_v, row_w in zip(v, w):
            labels = np.unique(np.concatenate([row_v.ravel(), row_w.ravel()]))
            dists.append(_tv(_empirical_dist(row_v.ravel(), labels), _empirical_dist(row_w.ravel(), labels)))
        return float(np.mean(dists))
    raise ValueError("unsupported shapes: use 1D or 2D arrays")
