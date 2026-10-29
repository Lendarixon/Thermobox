"""Tests for thermobox.null_market."""

import numpy as np

from thermobox.null_market import resale_share, simulate


def _replay(inv0, trades, n_agents, n_goods):
    inv = inv0.copy()
    for giver, receiver, good_out, qty_out, good_in, qty_in in trades:
        assert qty_out <= inv[giver, good_out] + 1e-9
        assert qty_in <= inv[receiver, good_in] + 1e-9
        assert qty_out > 0 and qty_in > 0
        inv[giver, good_out] -= qty_out
        inv[receiver, good_in] -= qty_in
        inv[giver, good_in] += qty_in
        inv[receiver, good_out] += qty_out
        assert np.all(inv >= -1e-9)
    return inv


def test_totals_conserved():
    rng = np.random.default_rng(0)
    inv0 = rng.uniform(1.0, 5.0, size=(8, 3))
    cell = np.array([0, 0, 0, 0, 1, 1, 1, 1])
    trades = simulate(inv0, cell, 20, np.random.default_rng(1))
    assert len(trades) > 0
    inv1 = _replay(inv0, trades, 8, 3)
    np.testing.assert_allclose(inv1.sum(axis=0), inv0.sum(axis=0), rtol=1e-9)


def test_no_negative_holdings():
    rng = np.random.default_rng(2)
    inv0 = rng.uniform(0.0, 3.0, size=(6, 2))
    cell = np.zeros(6, dtype=int)
    trades = simulate(inv0, cell, 30, np.random.default_rng(3))
    _replay(inv0, trades, 6, 2)  # asserts non-negativity inside


def test_same_seed_same_trades():
    inv0 = np.full((6, 2), 2.0)
    cell = np.array([0, 0, 0, 1, 1, 1])
    t1 = simulate(inv0, cell, 10, np.random.default_rng(42))
    t2 = simulate(inv0, cell, 10, np.random.default_rng(42))
    assert t1 == t2


def test_only_same_cell_pairs_trade():
    inv0 = np.full((6, 3), 3.0)
    cell = np.array([0, 0, 1, 1, 2, 2])
    trades = simulate(inv0, cell, 25, np.random.default_rng(7))
    assert len(trades) > 0
    for giver, receiver, *_ in trades:
        assert cell[giver] == cell[receiver]


def test_resale_share_logic():
    assert resale_share([]) == 0.0
    # Agent 1 receives good 0 then gives it away -> resale share 0.5.
    trades = [(0, 1, 0, 1.0, 1, 1.0), (1, 0, 0, 0.5, 1, 0.5)]
    assert resale_share(trades) == 0.5
