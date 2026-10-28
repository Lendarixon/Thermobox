"""World discovery layer for Thermobox.

Integrates entrepreneurial discovery tracking (DiscoveryTracker) and deception
accounting (DeceptionLedger) into the layered Thermobox simulation architecture.

Features:
- Consumes new sim.events each tick (explore, react, seize, recover, etc.)
- Attributes new compound discoveries from sim.chem.n_compounds growth to the
  react/explore agent that synthesized them, or -1 when unattributable (e.g. ambient).
- Tracks recipe adoptions across agents from react/explore events.
- Consumes trade executions from sim market stats (sim.trades_window) when accessible.
  Note on trades: If market trade records are unavailable or empty (e.g. in pure
  barter mode without active matching orders), trade processing is skipped and
  trade-dependent metrics (such as price dispersion trend and arbitrage share)
  are omitted from metrics() until valid trade data appears.
- Exposes deception ledger via self.ledger, record_lie(), and sim-level accessor
  sim.deception_log().
- Serializes tracker and ledger state via state_dict() / load_state_dict().
"""
from __future__ import annotations

from collections import defaultdict
from typing import Any, Iterable, Sequence
import numpy as np

from .discovery import DiscoveryTracker
from .layers import Layer
from .ledger import DeceptionLedger


class DiscoveryLayer(Layer):
    """World layer tracking entrepreneurial discovery diffusion and deception."""

    name = "discovery"

    def __init__(self, sim: Any, window: int = 100) -> None:
        super().__init__(sim)
        self.window: int = int(window)
        self.tracker: DiscoveryTracker = DiscoveryTracker()
        self.ledger: DeceptionLedger = DeceptionLedger(capacity=20000)

        self.last_consumed_tick: int = getattr(sim, "tick", 0) if sim is not None else 0
        self.last_n_compounds: int = (
            getattr(sim.chem, "n_compounds", 0)
            if (sim is not None and hasattr(sim, "chem"))
            else 0
        )

        if self.sim is not None:
            self.sim.deception_log = self.deception_log

    def on_init(self) -> None:
        """Called once at sim initialization or after loading."""
        if self.sim is not None:
            self.last_consumed_tick = getattr(self.sim, "tick", 0)
            if hasattr(self.sim, "chem"):
                self.last_n_compounds = getattr(self.sim.chem, "n_compounds", 0)
            self.sim.deception_log = self.deception_log

    def deception_log(self) -> np.ndarray:
        """Return structured numpy array of recorded deceptions in chronological order."""
        return self.ledger.to_array()

    def record_lie(
        self,
        tick: int | None = None,
        speaker: int = -1,
        listener: int = -1,
        kind: int = 0,
        subject: int = 0,
        true_value: float = 0.0,
        told_value: float = 0.0,
        stored: bool = False,
        acted: bool = False,
        listener_gain: float = 0.0,
        speaker_gain: float = 0.0,
        resolved: bool = False,
        **kwargs: Any,
    ) -> int:
        """Record a deceptive communication into the bounded deception ledger."""
        if tick is None:
            tick = getattr(self.sim, "tick", 0) if self.sim is not None else 0
        return self.ledger.record(
            tick=int(tick),
            speaker=int(speaker),
            listener=int(listener),
            kind=int(kind),
            subject=int(subject),
            true_value=float(true_value),
            told_value=float(told_value),
            stored=bool(stored),
            acted=bool(acted),
            listener_gain=float(listener_gain),
            speaker_gain=float(speaker_gain),
            resolved=bool(resolved),
        )

    def mark_acted(
        self,
        speaker: int,
        listener: int,
        subject: int,
        tick: int | None = None,
        listener_gain: float = 0.0,
    ) -> bool:
        """Mark matching lie in ledger as acted upon and assign listener gain."""
        return self.ledger.mark_acted(
            speaker=int(speaker),
            listener=int(listener),
            subject=int(subject),
            tick=int(tick) if tick is not None else None,
            listener_gain=float(listener_gain),
        )

    def resolve(
        self,
        window: int | tuple[int, int] | None,
        speaker_gain_fn_or_arrays: Any,
    ) -> int:
        """Resolve statements in ledger within window."""
        return self.ledger.resolve(
            window=window,
            speaker_gain_fn_or_arrays=speaker_gain_fn_or_arrays,
        )

    def after_step(self) -> None:
        """End-of-tick hook: consume new events, compound growth, and trades."""
        if self.sim is None:
            return

        current_tick = int(getattr(self.sim, "tick", 0))
        self.tracker.advance(current_tick)

        # 1. Gather new events since last consumed tick
        all_events: list[dict[str, Any]] = getattr(self.sim, "events", [])
        new_events: list[dict[str, Any]] = [
            e for e in all_events
            if self.last_consumed_tick < e.get("tick", -1) <= current_tick
        ]

        reactions = getattr(self.sim, "reactions", [])

        # 2. Check chemical compound growth
        current_n_compounds = (
            getattr(self.sim.chem, "n_compounds", self.last_n_compounds)
            if hasattr(self.sim, "chem")
            else self.last_n_compounds
        )

        if current_n_compounds > self.last_n_compounds:
            for cid in range(self.last_n_compounds, current_n_compounds):
                attributable_agent = -1
                for e in new_events:
                    if e.get("type") in ("react", "explore"):
                        rid = e.get("detail", {}).get("reaction")
                        if (
                            rid is not None
                            and isinstance(rid, (int, np.integer))
                            and 0 <= rid < len(reactions)
                        ):
                            rxn = reactions[rid]
                            if cid in getattr(rxn, "produces", {}):
                                attributable_agent = int(e.get("agent", -1))
                                break
                self.tracker.note_discovery(
                    tick=current_tick,
                    agent_id=attributable_agent,
                    class_id=cid,
                    kind="compound",
                )
            self.last_n_compounds = current_n_compounds

        # 3. Process recipe adoptions from react/explore events
        for e in new_events:
            if e.get("type") in ("react", "explore"):
                rid = e.get("detail", {}).get("reaction")
                if rid is not None:
                    ev_tick = int(e.get("tick", current_tick))
                    agent_id = int(e.get("agent", -1))
                    recipe_key = f"recipe_{rid}"

                    # Note discovery on first encounter of recipe
                    if recipe_key not in self.tracker.first_discovery_tick:
                        self.tracker.note_discovery(
                            tick=ev_tick,
                            agent_id=agent_id,
                            class_id=recipe_key,
                            kind="recipe",
                        )

                    # Note adoption by this agent under recipe_key and raw integer id
                    self.tracker.note_adoption(
                        tick=ev_tick,
                        agent_id=agent_id,
                        class_id=recipe_key,
                    )
                    self.tracker.note_adoption(
                        tick=ev_tick,
                        agent_id=agent_id,
                        class_id=rid,
                    )

                    # Also note adoption for produced compounds
                    if isinstance(rid, (int, np.integer)) and 0 <= rid < len(reactions):
                        rxn = reactions[rid]
                        for produced_cid in getattr(rxn, "produces", {}):
                            self.tracker.note_adoption(
                                tick=ev_tick,
                                agent_id=agent_id,
                                class_id=produced_cid,
                            )

        # 4. Ingest trades from sim market stats if accessible
        trades_window = getattr(self.sim, "trades_window", None)
        if trades_window:
            for tr in trades_window:
                t_tick = getattr(tr, "tick", None)
                if t_tick is None and isinstance(tr, (tuple, list)):
                    t_tick = tr[0]
                elif isinstance(tr, dict):
                    t_tick = tr.get("tick")

                if t_tick is not None and self.last_consumed_tick < int(t_tick) <= current_tick:
                    if hasattr(tr, "cell"):
                        cell = int(tr.cell)
                        b_id = getattr(tr, "a_id", None)
                        s_id = getattr(tr, "b_id", None)
                        a_cid = int(tr.a_cid)
                        a_qty = float(tr.a_qty)
                        b_cid = int(tr.b_cid)
                        b_qty = float(tr.b_qty)
                    elif isinstance(tr, dict):
                        cell = int(tr.get("cell", 0))
                        b_id = tr.get("a_id")
                        s_id = tr.get("b_id")
                        a_cid = int(tr.get("a_cid", -1))
                        a_qty = float(tr.get("a_qty", 0.0))
                        b_cid = int(tr.get("b_cid", -1))
                        b_qty = float(tr.get("b_qty", 0.0))
                    else:
                        _, cell, b_id, s_id, a_cid, a_qty, b_cid, b_qty = tr
                        cell = int(cell)
                        a_cid = int(a_cid)
                        a_qty = float(a_qty)
                        b_cid = int(b_cid)
                        b_qty = float(b_qty)

                    if a_qty > 0 and b_qty > 0 and a_cid != b_cid:
                        pair_key = (min(a_cid, b_cid), max(a_cid, b_cid))
                        price_ratio = float(b_qty / a_qty if a_cid < b_cid else a_qty / b_qty)
                        self.tracker.note_trade(
                            tick=int(t_tick),
                            cell=cell,
                            pair_key=pair_key,
                            price_ratio=price_ratio,
                            buyer_id=int(b_id) if b_id is not None else None,
                            seller_id=int(s_id) if s_id is not None else None,
                        )

        self.last_consumed_tick = current_tick

    def metrics(self) -> dict[str, Any]:
        """Extra discovery metric keys (disc_*) merged into simulation metrics."""
        if self.sim is not None and hasattr(self.sim, "a") and "alive" in self.sim.a:
            alive_mask = self.sim.a["alive"]
            alive_count: int | list[int] = int(np.sum(alive_mask))
            if "id" in self.sim.a:
                alive_ids = [int(x) for x in self.sim.a["id"][alive_mask]]
                if alive_ids:
                    alive_count = alive_ids
        else:
            alive_count = 1

        snap = self.tracker.snapshot(alive_count=alive_count, window=self.window)

        out: dict[str, Any] = {
            "disc_new_classes_per_capita": float(snap["new_classes_per_capita"]),
            "disc_first_discoverers_share": float(snap["first_in_population_discoverers_share"]),
            "disc_first_in_population_discoverers_share": float(snap["first_in_population_discoverers_share"]),
            "disc_discoverer_concentration": float(snap["discoverer_concentration"]),
            "disc_adoption_lag": float(snap["adoption_lag"]),
            "disc_equilibrium_index": float(snap["equilibrium_index"]),
            "disc_new_classes_window": int(snap["new_classes_window"]),
        }

        # Include price dispersion metrics only if trades were recorded
        if len(self.tracker.trades) > 0:
            out["disc_price_dispersion_trend"] = snap["price_dispersion_trend"]
            out["disc_price_dispersion_slope"] = float(snap["price_dispersion_slope"])
            out["disc_price_dispersion_last"] = float(snap["price_dispersion_last"])
            out["disc_arbitrage_share"] = float(snap["arbitrage_share"])

        return out

    def state_dict(self) -> dict[str, Any]:
        """Serialize layer state to dictionary."""
        d: dict[str, Any] = {
            "last_consumed_tick": self.last_consumed_tick,
            "last_n_compounds": self.last_n_compounds,
            "window": self.window,
        }

        if hasattr(self.tracker, "to_dict"):
            d["tracker"] = self.tracker.to_dict()
        else:
            d["tracker"] = {
                "current_tick": self.tracker.current_tick,
                "first_discovery_tick": dict(self.tracker.first_discovery_tick),
                "first_discovery_agent": dict(self.tracker.first_discovery_agent),
                "first_discovery_kind": dict(self.tracker.first_discovery_kind),
                "first_discoverers": set(self.tracker.first_discoverers),
                "discoveries": list(self.tracker.discoveries),
                "agent_discoveries": dict(self.tracker.agent_discoveries),
                "class_adoptions": {k: dict(v) for k, v in self.tracker.class_adoptions.items()},
                "pair_trade_count": dict(self.tracker.pair_trade_count),
                "pair_price_sum": dict(self.tracker.pair_price_sum),
                "trades": list(self.tracker.trades),
                "trades_by_tick": {k: list(v) for k, v in self.tracker.trades_by_tick.items()},
            }

        if hasattr(self.ledger, "to_dict"):
            d["ledger"] = self.ledger.to_dict()

        return d

    def load_state_dict(self, d: dict[str, Any]) -> None:
        """Restore layer state from dictionary."""
        self.last_consumed_tick = int(d.get("last_consumed_tick", self.last_consumed_tick))
        self.last_n_compounds = int(d.get("last_n_compounds", self.last_n_compounds))
        self.window = int(d.get("window", self.window))

        if "tracker" in d:
            t_data = d["tracker"]
            if hasattr(self.tracker, "from_dict"):
                self.tracker = self.tracker.from_dict(t_data)
            elif hasattr(DiscoveryTracker, "from_dict"):
                self.tracker = DiscoveryTracker.from_dict(t_data)
            elif isinstance(t_data, dict):
                self.tracker.current_tick = int(t_data.get("current_tick", 0))
                self.tracker.first_discovery_tick = dict(t_data.get("first_discovery_tick", {}))
                self.tracker.first_discovery_agent = dict(t_data.get("first_discovery_agent", {}))
                self.tracker.first_discovery_kind = dict(t_data.get("first_discovery_kind", {}))
                self.tracker.first_discoverers = set(t_data.get("first_discoverers", set()))
                self.tracker.discoveries = list(t_data.get("discoveries", []))
                self.tracker.agent_discoveries = defaultdict(int, t_data.get("agent_discoveries", {}))
                self.tracker.class_adoptions = defaultdict(
                    dict,
                    {k: dict(v) for k, v in t_data.get("class_adoptions", {}).items()},
                )
                self.tracker.pair_trade_count = defaultdict(int, t_data.get("pair_trade_count", {}))
                self.tracker.pair_price_sum = defaultdict(float, t_data.get("pair_price_sum", {}))
                self.tracker.trades = list(t_data.get("trades", []))
                self.tracker.trades_by_tick = defaultdict(
                    list,
                    {int(k): list(v) for k, v in t_data.get("trades_by_tick", {}).items()},
                )

        if "ledger" in d:
            l_data = d["ledger"]
            if hasattr(self.ledger, "from_dict"):
                self.ledger = self.ledger.from_dict(l_data)
            elif hasattr(DeceptionLedger, "from_dict"):
                self.ledger = DeceptionLedger.from_dict(l_data)
