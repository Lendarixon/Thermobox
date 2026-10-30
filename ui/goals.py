"""Goals panel, end-of-life summary and lineage score.

Pure functions copied verbatim from prompts/p8h_crowd_g2/out/ (crowd group 2):
objectives(record), life_summary(record), lineage_score(records).
Life record keys: ticks_alive, children, recipes, trades, meals, peak_energy,
energy, generation, cause.
"""

from __future__ import annotations


def objectives(record, energy_goal=200):
    """energy_goal: 200 in lab worlds; in SI body worlds the game passes 90% of the body's energy-store capacity."""
    goal = int(energy_goal)
    ticks_alive = record.get("ticks_alive", 0)
    children = record.get("children", 0)
    recipes = record.get("recipes", 0)
    trades = record.get("trades", 0)
    peak_energy = record.get("peak_energy", 0.0)

    return [
        ("Survive 500 ticks", ticks_alive >= 500, f"{min(ticks_alive, 500)}/500"),
        ("Raise a child", children >= 1, f"{min(children, 1)}/1"),
        ("Discover a reaction", recipes >= 1, f"{min(recipes, 1)}/1"),
        ("Complete a trade", trades >= 1, f"{min(trades, 1)}/1"),
        ("Store %d energy" % goal, peak_energy >= goal, f"{int(min(peak_energy, goal))}/{goal}")
    ]


def life_summary(record):
    generation = record.get("generation", 1)
    ticks_alive = record.get("ticks_alive", 0)
    children = record.get("children", 0)
    recipes = record.get("recipes", 0)
    trades = record.get("trades", 0)
    meals = record.get("meals", 0)
    peak_energy = record.get("peak_energy", 0.0)
    energy = record.get("energy", 0.0)
    cause = record.get("cause", "")

    lines = [
        f"Generation {generation}: lived {ticks_alive} ticks",
        f"Children {children}, reactions {recipes}, trades {trades}, meals {meals}",
        f"Peak energy {peak_energy:.0f}",
        "Ended by" if cause else "Still alive"
    ]

    if cause:
        lines[3] = f"Ended by {cause}"

    return lines


def lineage_score(records):
    total = 0
    for record in records:
        ticks_alive = record.get("ticks_alive", 0)
        children = record.get("children", 0)
        recipes = record.get("recipes", 0)
        trades = record.get("trades", 0)
        total += ticks_alive + 100 * children + 50 * recipes + 50 * trades
    return int(total)


def blank_record(generation=1):
    return dict(ticks_alive=0, children=0, recipes=0, trades=0, meals=0,
                peak_energy=0.0, energy=0.0, generation=int(generation), cause="")


class LifeTracker:
    """Per-life record built only from the player's own view, the player's
    events, and the player's trades. The Game feeds it each tick."""

    def __init__(self, generation=1):
        self.past = []
        self.current = blank_record(generation)
        self.pid = None
        self._recipes = set()
        self._seen_trades = set()

    def to_dict(self):
        return dict(
            past=[dict(r) for r in self.past],
            current=dict(self.current),
            pid=self.pid,
            recipes=sorted(self._recipes),
            seen_trades=[list(k) for k in sorted(self._seen_trades)],
        )

    @classmethod
    def from_dict(cls, data):
        data = dict(data or {})
        obj = cls(generation=int(data.get("current", {}).get("generation", 1)))
        obj.past = [dict(r) for r in data.get("past", [])]
        obj.current = dict(data.get("current", blank_record(1)))
        for key, default in (("ticks_alive", 0), ("children", 0), ("recipes", 0),
                             ("trades", 0), ("meals", 0), ("peak_energy", 0.0),
                             ("energy", 0.0), ("generation", 1), ("cause", "")):
            obj.current.setdefault(key, default)
        obj.pid = data.get("pid")
        try:
            obj._recipes = set(int(r) for r in data.get("recipes", []))
        except (TypeError, ValueError):
            obj._recipes = set()
        seen = set()
        for k in data.get("seen_trades", []):
            try:
                seen.add(tuple(k))
            except TypeError:
                continue
        obj._seen_trades = seen
        obj.current["recipes"] = len(obj._recipes)
        return obj

    @staticmethod
    def _trade_key(trade):
        try:
            return (int(trade.tick), int(trade.a_id), int(trade.b_id),
                    int(trade.a_cid), int(trade.b_cid),
                    round(float(trade.a_qty), 6), round(float(trade.b_qty), 6))
        except (TypeError, ValueError, AttributeError):
            return None

    def all_records(self):
        return list(self.past) + [dict(self.current)]

    def observe(self, view, fresh_events, trades_window, pid, ate=False):
        """Fold one tick into the current record. Returns the closed record
        when this tick ended the life, else None."""
        view = view or {}
        if self.pid is None and pid is not None:
            self.pid = pid
        old_pid = self.pid
        try:
            pid = int(pid) if pid is not None else None
        except (TypeError, ValueError):
            pid = None
        fresh_events = list(fresh_events or [])
        trades_window = list(trades_window or [])

        def coerce_int(value, default=-1):
            try:
                return int(value)
            except (TypeError, ValueError):
                return default

        # 1. Children: birth events whose parent is the tracked player.
        if old_pid is not None:
            for e in fresh_events:
                if not isinstance(e, dict) or e.get("type") != "birth":
                    continue
                detail = e.get("detail") or {}
                if not isinstance(detail, dict):
                    continue
                if coerce_int(detail.get("parent"), -2) == old_pid \
                        and coerce_int(e.get("agent"), -3) != old_pid \
                        and not detail.get("succession"):
                    self.current["children"] = int(self.current.get("children", 0)) + 1

        # 2. Recipes / consume events by the tracked player.
        if old_pid is not None:
            for e in fresh_events:
                if not isinstance(e, dict):
                    continue
                if coerce_int(e.get("agent"), -2) != old_pid:
                    continue
                typ = e.get("type")
                detail = e.get("detail") or {}
                if not isinstance(detail, dict):
                    detail = {}
                if typ in ("react", "explore"):
                    try:
                        rid = int(detail.get("reaction"))
                    except (TypeError, ValueError):
                        continue
                    if rid not in self._recipes:
                        self._recipes.add(rid)
                        self.current["recipes"] = len(self._recipes)
                elif typ == "consume":
                    self.current["meals"] = int(self.current.get("meals", 0)) + 1

        # 3. Death of the tracked player: close the record as-is.
        closed = None
        if old_pid is not None:
            for e in fresh_events:
                if not isinstance(e, dict):
                    continue
                if e.get("type") != "death":
                    continue
                if coerce_int(e.get("agent"), -2) != old_pid:
                    continue
                detail = e.get("detail") or {}
                if not isinstance(detail, dict):
                    detail = {}
                cause = detail.get("cause", None)
                if cause is None:
                    cause = e.get("cause", "unknown")
                self.current["cause"] = str(cause)
                self.past.append(dict(self.current))
                closed = dict(self.current)
                self.current = blank_record(int(self.current.get("generation", 1)) + 1)
                self._recipes = set()
                break

        # 4. Trades involving the tracked player (old life) or the successor.
        for trade in trades_window:
            key = self._trade_key(trade)
            if key is None or key in self._seen_trades:
                continue
            self._seen_trades.add(key)
            try:
                involves_old = old_pid is not None and (
                    int(trade.a_id) == old_pid or int(trade.b_id) == old_pid)
                involves_new = pid is not None and (
                    int(trade.a_id) == pid or int(trade.b_id) == pid)
            except (TypeError, ValueError, AttributeError):
                continue
            if not (involves_old or involves_new):
                continue
            if closed is not None and involves_old and not involves_new:
                self.past[-1]["trades"] = int(self.past[-1].get("trades", 0)) + 1
                closed = dict(self.past[-1])
            else:
                self.current["trades"] = int(self.current.get("trades", 0)) + 1

        # 5. Meal evidenced by the player's own consume action this tick.
        if ate:
            if closed is not None and pid is not None and old_pid is not None and pid == old_pid:
                self.past[-1]["meals"] = int(self.past[-1].get("meals", 0)) + 1
                closed = dict(self.past[-1])
            else:
                self.current["meals"] = int(self.current.get("meals", 0)) + 1

        # 6. Succession without a death event: still close and continue.
        if closed is None and old_pid is not None and pid is not None and pid != old_pid:
            self.past.append(dict(self.current))
            closed = dict(self.current)
            self.current = blank_record(int(self.current.get("generation", 1)) + 1)
            self._recipes = set()

        # 7. Current-life stats come only from the player's own view.
        if pid is not None:
            self.pid = pid
            try:
                self.current["ticks_alive"] = int(view.get("age", self.current.get("ticks_alive", 0)))
            except (TypeError, ValueError):
                pass
            try:
                energy = float(view.get("energy", self.current.get("energy", 0.0)))
            except (TypeError, ValueError):
                energy = float(self.current.get("energy", 0.0))
            self.current["energy"] = energy
            try:
                peak = float(self.current.get("peak_energy", 0.0))
            except (TypeError, ValueError):
                peak = 0.0
            self.current["peak_energy"] = max(peak, energy)
        return closed
