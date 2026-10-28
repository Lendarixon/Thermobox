"""Thermobox discovery tracker: dynamic-efficiency & entrepreneurial discovery metrics.

Tracks discovery events, adoptions, and market price dispersion across cells to measure
the dynamic discovery process vs equilibrium state.
"""
from __future__ import annotations

from collections import defaultdict
from typing import Any, Iterable, Sequence
import numpy as np

VALID_KINDS = frozenset({'compound', 'recipe', 'route', 'trade_pair'})


def gini_coefficient(values: Sequence[float] | np.ndarray) -> float:
    """Compute the Gini coefficient of an array of non-negative values."""
    x = np.asarray(values, dtype=np.float64)
    if x.size <= 1:
        return 0.0
    if np.all(x == x[0]):
        return 0.0
    total = float(np.sum(x))
    if total <= 0.0:
        return 0.0
    x_sorted = np.sort(x)
    n = len(x_sorted)
    index = np.arange(1, n + 1, dtype=np.float64)
    gini = (2.0 * np.sum(index * x_sorted) - (n + 1) * total) / (n * total)
    return float(np.clip(gini, 0.0, 1.0))


class DiscoveryTracker:
    """Tracks entrepreneurial discoveries, adoption diffusion, and cross-cell arbitrage."""

    def __init__(self) -> None:
        self.current_tick: int = 0

        # Discoveries: class_id -> first tick, agent, kind
        self.first_discovery_tick: dict[Any, int] = {}
        self.first_discovery_agent: dict[Any, int] = {}
        self.first_discovery_kind: dict[Any, str] = {}
        self.first_discoverers: set[int] = set()

        # All discovery events
        self.discoveries: list[dict[str, Any]] = []
        self.agent_discoveries: dict[int, int] = defaultdict(int)

        # Adoptions: class_id -> {agent_id: first_adopt_tick}
        self.class_adoptions: dict[Any, dict[int, int]] = defaultdict(dict)

        # Trades:
        # Running price sums and counts per pair_key
        self.pair_trade_count: dict[Any, int] = defaultdict(int)
        self.pair_price_sum: dict[Any, float] = defaultdict(float)

        # List of all trades
        self.trades: list[dict[str, Any]] = []
        self.trades_by_tick: dict[int, list[dict[str, Any]]] = defaultdict(list)

    def note_discovery(
        self,
        tick: int,
        agent_id: int,
        class_id: Any,
        kind: str,
    ) -> None:
        if kind not in VALID_KINDS:
            raise ValueError(f"Invalid discovery kind '{kind}'. Expected one of {sorted(VALID_KINDS)}")
        self.current_tick = max(self.current_tick, tick)

        # First in population discovery check
        if class_id not in self.first_discovery_tick:
            self.first_discovery_tick[class_id] = tick
            self.first_discovery_agent[class_id] = agent_id
            self.first_discovery_kind[class_id] = kind
            self.first_discoverers.add(agent_id)

        self.agent_discoveries[agent_id] += 1
        self.discoveries.append({
            "tick": tick,
            "agent_id": agent_id,
            "class_id": class_id,
            "kind": kind,
        })

    def note_adoption(
        self,
        tick: int,
        agent_id: int,
        class_id: Any,
    ) -> None:
        self.current_tick = max(self.current_tick, tick)
        if agent_id not in self.class_adoptions[class_id]:
            self.class_adoptions[class_id][agent_id] = tick

    def note_trade(
        self,
        tick: int,
        cell: int,
        pair_key: Any,
        price_ratio: float,
        *args: Any,
        buyer_id: int | None = None,
        seller_id: int | None = None,
        agent_id: int | None = None,
        **kwargs: Any,
    ) -> None:
        self.current_tick = max(self.current_tick, tick)

        if len(args) == 1 and agent_id is None and buyer_id is None:
            agent_id = args[0]
        elif len(args) >= 2:
            if buyer_id is None:
                buyer_id = args[0]
            if seller_id is None:
                seller_id = args[1]

        # Update running mean for this pair_key
        self.pair_trade_count[pair_key] += 1
        self.pair_price_sum[pair_key] += float(price_ratio)
        running_mean = self.pair_price_sum[pair_key] / self.pair_trade_count[pair_key]

        trade_record = {
            "tick": tick,
            "cell": cell,
            "pair_key": pair_key,
            "price_ratio": float(price_ratio),
            "running_mean": running_mean,
            "buyer_id": buyer_id,
            "seller_id": seller_id,
            "agent_id": agent_id,
        }
        self.trades.append(trade_record)
        self.trades_by_tick[tick].append(trade_record)

    def advance(self, tick: int) -> None:
        self.current_tick = max(self.current_tick, tick)

    def new_classes_per_capita(
        self,
        alive_count: int | float | Iterable[int],
        window: int,
    ) -> float:
        if isinstance(alive_count, (int, float, np.integer, np.floating)):
            n_alive = float(alive_count)
        else:
            n_alive = float(len(alive_count))
        if n_alive <= 0.0:
            return 0.0

        now = self.current_tick
        min_tick = now - window
        new_count = sum(
            1 for c, t in self.first_discovery_tick.items()
            if min_tick < t <= now
        )
        return float(new_count / n_alive)

    def first_in_population_discoverers_share(
        self,
        alive_count: int | float | Iterable[int],
    ) -> float:
        if isinstance(alive_count, (int, float, np.integer, np.floating)):
            n_alive = float(alive_count)
            if n_alive <= 0.0:
                return 0.0
            return float(min(1.0, len(self.first_discoverers) / n_alive))
        else:
            alive_set = set(alive_count)
            if not alive_set:
                return 0.0
            return float(len(self.first_discoverers & alive_set) / len(alive_set))

    def discoverer_concentration(
        self,
        alive_count: int | float | Iterable[int] | None = None,
    ) -> float:
        if not self.agent_discoveries:
            return 0.0

        if alive_count is not None:
            if isinstance(alive_count, (int, np.integer)) and alive_count > len(self.agent_discoveries):
                counts = list(self.agent_discoveries.values()) + [0] * (int(alive_count) - len(self.agent_discoveries))
            elif isinstance(alive_count, (set, list, tuple)):
                counts = [self.agent_discoveries.get(aid, 0) for aid in alive_count]
            else:
                counts = list(self.agent_discoveries.values())
        else:
            counts = list(self.agent_discoveries.values())

        return gini_coefficient(counts)

    def adoption_lag(self) -> float:
        lags: list[float] = []
        for class_id, t_disc in self.first_discovery_tick.items():
            adoptions = self.class_adoptions.get(class_id, {})
            disc_agent = self.first_discovery_agent.get(class_id)
            other_adopt_ticks = sorted(
                t for aid, t in adoptions.items() if aid != disc_agent
            )
            if len(other_adopt_ticks) >= 3:
                lags.append(float(other_adopt_ticks[2] - t_disc))
            else:
                all_adopt_ticks = sorted(adoptions.values())
                if len(all_adopt_ticks) >= 3:
                    lags.append(float(all_adopt_ticks[2] - t_disc))

        if not lags:
            return 0.0
        return float(np.median(lags))

    def price_dispersion_trend(self) -> tuple[float, float]:
        if not self.trades_by_tick:
            return 0.0, 0.0

        sorted_ticks = sorted(self.trades_by_tick.keys())
        tick_cvs: list[tuple[int, float]] = []

        for t in sorted_ticks:
            trades_at_t = self.trades_by_tick[t]
            by_pair: dict[Any, dict[int, list[float]]] = defaultdict(lambda: defaultdict(list))
            for tr in trades_at_t:
                by_pair[tr["pair_key"]][tr["cell"]].append(tr["price_ratio"])

            pair_cvs: list[float] = []
            for pair, cell_dict in by_pair.items():
                if len(cell_dict) >= 2:
                    cell_means = [np.mean(prices) for prices in cell_dict.values()]
                    mean_val = float(np.mean(cell_means))
                    if mean_val > 0:
                        std_val = float(np.std(cell_means))
                        pair_cvs.append(std_val / mean_val)
                    else:
                        pair_cvs.append(0.0)
                else:
                    pair_cvs.append(0.0)

            if pair_cvs:
                avg_cv = float(np.mean(pair_cvs))
            else:
                avg_cv = 0.0
            tick_cvs.append((t, avg_cv))

        if not tick_cvs:
            return 0.0, 0.0

        last_value = float(tick_cvs[-1][1])
        if len(tick_cvs) < 2:
            return 0.0, last_value

        t_arr = np.array([pt[0] for pt in tick_cvs], dtype=np.float64)
        y_arr = np.array([pt[1] for pt in tick_cvs], dtype=np.float64)
        var_t = float(np.var(t_arr))
        if var_t <= 0.0:
            slope = 0.0
        else:
            cov = float(np.mean((t_arr - np.mean(t_arr)) * (y_arr - np.mean(y_arr))))
            slope = cov / var_t

        return float(slope), last_value

    def arbitrage_share(self, window: int) -> float:
        now = self.current_tick
        min_tick = now - window
        trades_in_window = [tr for tr in self.trades if min_tick < tr["tick"] <= now]
        if not trades_in_window:
            return 0.0

        # Mean price ratio per pair in window
        pair_prices: dict[Any, list[float]] = defaultdict(list)
        for tr in trades_in_window:
            pair_prices[tr["pair_key"]].append(tr["price_ratio"])
        pair_mean_ratio = {pair: float(np.mean(plist)) for pair, plist in pair_prices.items()}

        has_agent_info = any(
            tr["agent_id"] is not None or tr["buyer_id"] is not None or tr["seller_id"] is not None
            for tr in trades_in_window
        )

        arbitrage_trades_indices: set[int] = set()

        if has_agent_info:
            agent_buys: dict[int, list[tuple[int, int, Any]]] = defaultdict(list)
            agent_sells: dict[int, list[tuple[int, int, Any]]] = defaultdict(list)

            for idx, tr in enumerate(trades_in_window):
                cell = tr["cell"]
                pair = tr["pair_key"]
                price = tr["price_ratio"]
                rmean = pair_mean_ratio.get(pair, tr["running_mean"])

                buyer = tr["buyer_id"]
                seller = tr["seller_id"]
                agent = tr["agent_id"]

                if buyer is not None and price < rmean:
                    agent_buys[buyer].append((idx, cell, pair))
                if seller is not None and price > rmean:
                    agent_sells[seller].append((idx, cell, pair))

                if agent is not None:
                    if price < rmean:
                        agent_buys[agent].append((idx, cell, pair))
                    elif price > rmean:
                        agent_sells[agent].append((idx, cell, pair))

            for agent, buys in agent_buys.items():
                sells = agent_sells.get(agent, [])
                for b_idx, b_cell, b_pair in buys:
                    for s_idx, s_cell, s_pair in sells:
                        if b_cell != s_cell and b_pair == s_pair:
                            arbitrage_trades_indices.add(b_idx)
                            arbitrage_trades_indices.add(s_idx)
        else:
            below_cells: dict[Any, set[int]] = defaultdict(set)
            above_cells: dict[Any, set[int]] = defaultdict(set)
            for tr in trades_in_window:
                pair = tr["pair_key"]
                cell = tr["cell"]
                price = tr["price_ratio"]
                rmean = pair_mean_ratio.get(pair, tr["running_mean"])
                if price < rmean:
                    below_cells[pair].add(cell)
                elif price > rmean:
                    above_cells[pair].add(cell)

            for idx, tr in enumerate(trades_in_window):
                pair = tr["pair_key"]
                cell = tr["cell"]
                price = tr["price_ratio"]
                rmean = pair_mean_ratio.get(pair, tr["running_mean"])
                if price < rmean:
                    if any(other_cell != cell for other_cell in above_cells.get(pair, set())):
                        arbitrage_trades_indices.add(idx)
                elif price > rmean:
                    if any(other_cell != cell for other_cell in below_cells.get(pair, set())):
                        arbitrage_trades_indices.add(idx)

        return float(len(arbitrage_trades_indices) / len(trades_in_window))

    def equilibrium_index(
        self,
        alive_count: int | float | Iterable[int],
        window: int,
    ) -> float:
        now = self.current_tick
        min_tick = now - window
        new_classes_in_window = sum(
            1 for c, t in self.first_discovery_tick.items()
            if min_tick < t <= now
        )
        _slope, last_cv = self.price_dispersion_trend()

        eq_disc = 1.0 / (1.0 + float(new_classes_in_window))
        eq_disp = 1.0 / (1.0 + 10.0 * float(last_cv))
        return float(np.clip(eq_disc * eq_disp, 0.0, 1.0))

    def snapshot(
        self,
        alive_count: int | float | Iterable[int],
        window: int,
    ) -> dict[str, Any]:
        now = self.current_tick
        min_tick = now - window
        new_classes_count = sum(
            1 for c, t in self.first_discovery_tick.items()
            if min_tick < t <= now
        )
        new_classes_pc = self.new_classes_per_capita(alive_count, window)
        first_disc_share = self.first_in_population_discoverers_share(alive_count)
        gini = self.discoverer_concentration(alive_count)
        med_lag = self.adoption_lag()
        slope, last_cv = self.price_dispersion_trend()
        arb_share = self.arbitrage_share(window)
        eq_index = self.equilibrium_index(alive_count, window)

        return {
            "new_classes_per_capita": float(new_classes_pc),
            "first_in_population_discoverers_share": float(first_disc_share),
            "discoverer_concentration": float(gini),
            "adoption_lag": float(med_lag),
            "price_dispersion_trend": (float(slope), float(last_cv)),
            "price_dispersion_slope": float(slope),
            "price_dispersion_last": float(last_cv),
            "arbitrage_share": float(arb_share),
            "equilibrium_index": float(eq_index),
            "new_classes_window": int(new_classes_count),
        }
