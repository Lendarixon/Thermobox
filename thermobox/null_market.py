"""Zero-intelligence barter null model (pure numpy).

Agents are grouped into cells; in each round agents are randomly paired
within their cell and each pair performs one bidirectional barter trade
with random feasible quantities (never more than currently held).
"""

from __future__ import annotations

import numpy as np


def simulate(
    inv: np.ndarray,
    cell: np.ndarray,
    n_rounds: int,
    rng: np.random.Generator,
) -> list[tuple[int, int, int, float, int, float]]:
    """Run a zero-intelligence barter simulation.

    Args:
        inv: Initial holdings, shape (n_agents, n_goods), non-negative floats.
        cell: Cell index per agent, shape (n_agents,).
        n_rounds: Number of rounds (each round pairs agents within cells).
        rng: Seeded random generator; all randomness comes from it.

    Returns:
        List of trades as (giver, receiver, good_out, qty_out, good_in,
        qty_in). ``giver`` gives ``qty_out`` of ``good_out`` to ``receiver``
        and receives ``qty_in`` of ``good_in`` in return. The input ``inv``
        is not mutated.

    Raises:
        ValueError: On bad shapes, negative holdings, or negative rounds.
    """
    inv = np.asarray(inv, dtype=float)
    cell = np.asarray(cell)
    if inv.ndim != 2:
        raise ValueError("inv must be 2D (n_agents, n_goods)")
    if cell.ndim != 1 or cell.shape[0] != inv.shape[0]:
        raise ValueError("cell must be 1D with len == n_agents")
    if np.any(inv < 0):
        raise ValueError("inv must be non-negative")
    if int(n_rounds) < 0:
        raise ValueError("n_rounds must be >= 0")
    n_rounds = int(n_rounds)
    n_agents, n_goods = inv.shape
    if n_agents == 0 or n_goods == 0:
        return []

    holdings = inv.copy()
    trades: list[tuple[int, int, int, float, int, float]] = []
    for _ in range(n_rounds):
        for c in np.unique(cell):
            idx = np.where(cell == c)[0]
            if idx.size < 2:
                continue
            order = rng.permutation(idx)
            for k in range(0, len(order) - 1, 2):
                a = int(order[k])
                b = int(order[k + 1])
                held_a = np.where(holdings[a] > 0)[0]
                held_b = np.where(holdings[b] > 0)[0]
                if held_a.size == 0 or held_b.size == 0:
                    continue
                good_out = int(rng.choice(held_a))
                candidates_b = held_b[held_b != good_out] if n_goods > 1 else held_b
                if candidates_b.size == 0:
                    candidates_b = held_b
                good_in = int(rng.choice(candidates_b))
                max_out = float(holdings[a, good_out])
                max_in = float(holdings[b, good_in])
                if max_out <= 0.0 or max_in <= 0.0:
                    continue
                qty_out = float(rng.random() * max_out)
                qty_in = float(rng.random() * max_in)
                if qty_out <= 0.0 or qty_in <= 0.0:
                    continue
                # Same-good barter would be a net transfer only; skip it so
                # every recorded trade is a genuine two-good exchange.
                if good_out == good_in:
                    continue
                holdings[a, good_out] -= qty_out
                holdings[b, good_in] -= qty_in
                holdings[a, good_in] += qty_in
                holdings[b, good_out] += qty_out
                trades.append((a, b, good_out, qty_out, good_in, qty_in))
    return trades


def resale_share(trades: list[tuple[int, int, int, float, int, float]]) -> float:
    """Share of trades where the giver previously received the given good.

    An agent is deemed to have received a good if it appeared as ``good_out``
    in an earlier trade where the agent was the receiver, or as ``good_in``
    in an earlier trade where the agent was the giver.

    Args:
        trades: Trade list as returned by :func:`simulate`.

    Returns:
        Fraction of trades that are resales; 0.0 when there are no trades.
    """
    if len(trades) == 0:
        return 0.0
    received: dict[int, set[int]] = {}
    n_resale = 0
    for giver, receiver, good_out, _q_out, good_in, _q_in in trades:
        if good_out in received.get(giver, set()):
            n_resale += 1
        received.setdefault(receiver, set()).add(int(good_out))
        received.setdefault(giver, set()).add(int(good_in))
    return n_resale / len(trades)
