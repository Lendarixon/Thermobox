"""Read-only action-return log layer (Task B2).

Records, per action id and hunger tercile, the agent energy change from the
decision that chose the action to the next decision of the same agent
(respecting `sim.decide_period`).

Window semantics (Task B2-fix): for consecutive decisions of one agent at
ticks T0 < T1, the window credited to the action chosen at T0 is
``B(T1) - B(T0)``, where ``B`` is the pre-tick (before_step) energy. This
includes the immediate effect of the T0 action (e.g. CONSUME's energy gain)
and excludes the T1 action's effect. The previous code used post-step
energies (``E(T1) - E(T0)``), which credited each action's immediate gain
to the PREVIOUS action (CONSUME looked like pure metabolism, HARVEST
looked like it gained energy).

Read-only guarantees (verified by `tests/test_actlog.py` hash test):
- never writes to `sim.a`, `sim.eco`, or any other sim state;
- never touches `sim.rng` (no draws);
- all hook multipliers use the `Layer` defaults (all ones), so the
  `_spoil_until_death_layered` path reduces exactly to the no-layer path
  (`rate ** 1.0` branch is skipped via `sm != 1.0` check, `* 1.0` is exact).
"""
from __future__ import annotations

import numpy as np

from .contracts import N_ACTIONS
from .layers import Layer

ACTION_NAMES = [
    "IDLE", "MOVE", "HARVEST", "REACT", "OFFER", "ACCEPT", "STORE",
    "CONSUME", "INVEST", "EXPLORE", "SEIZE", "IMITATE", "REST",
    "MATE", "TELL",
]

N_TERC = 3


def hunger_of(energy: float, base_metab: float) -> float:
    """Same hunger definition as `Sim._choose`, clipped to [0, 2]."""
    h = (80.0 * base_metab - float(energy)) / (40.0 * base_metab)
    return float(min(2.0, max(0.0, h)))


def tercile_of(energy: float, base_metab: float) -> int:
    h = hunger_of(energy, base_metab)
    if h < 2.0 / 3.0:
        return 0
    if h < 4.0 / 3.0:
        return 1
    return 2


class ActionLogLayer(Layer):
    """Read-only `Layer` named ``actlog`` measuring per-action energy returns."""

    name = "actlog"

    def __init__(self, sim):
        super().__init__(sim)
        self.counts = np.zeros((N_ACTIONS, N_TERC), dtype=np.int64)
        self._deltas: dict[tuple[int, int], list[float]] = {
            (a, t): [] for a in range(N_ACTIONS) for t in range(N_TERC)
        }
        # agent id -> (energy at last decision, action at last decision, tercile)
        # NOTE: the stored energy is the PRE-decision (before_step) energy at
        # the decision tick, so the next window excludes the next action's
        # immediate effect (sim.py writes `last_action` at sim.py:1597 BEFORE
        # `_consume` adds energy at sim.py:1707-1708 within the same tick).
        self._prev: dict[int, tuple[float, int, int]] = {}
        # read-only snapshots (copies, never written back)
        self._pre_energy = None
        self._pre_energy_map: dict[int, float] = {}
        self._pre_last_action = None
        self._pre_ids: np.ndarray | None = None
        self._pre_terc: dict[int, int] = {}
        self._pre_action_counts: np.ndarray | None = None

    # -- read-only hooks -------------------------------------------------
    def before_step(self):
        a = self.sim.a
        # Copies only; nothing is written back to the sim.
        self._pre_energy = np.array(a["energy"], copy=True)
        self._pre_last_action = np.array(a["last_action"], copy=True)
        alive = np.flatnonzero(np.array(a["alive"], copy=False))
        self._pre_ids = np.array(a["id"][alive], copy=True)
        pre_e = np.array(a["energy"][alive], copy=False).tolist()
        self._pre_energy_map = {
            int(i): float(e) for i, e in zip(self._pre_ids.tolist(), pre_e)
        }
        bm = float(self.sim.cfg.base_metab)
        self._pre_terc = {
            int(i): tercile_of(float(e), bm)
            for i, e in zip(self._pre_ids.tolist(), pre_e)
        }
        self._pre_action_counts = np.array(self.sim.action_counts, copy=True)

    def after_step(self):
        a = self.sim.a
        # Read-only post-step snapshot.
        _post_energy = np.array(a["energy"], copy=True)
        _post_last_action = np.array(a["last_action"], copy=True)
        del _post_energy, _post_last_action
        if self._pre_ids is None:
            return
        tick = int(self.sim.tick)
        dp = int(max(1, getattr(self.sim, "decide_period", 4)))
        bm = float(self.sim.cfg.base_metab)
        # id -> row over ALL slots (dead rows keep their id unless reused).
        all_ids = np.array(a["id"], copy=False)
        id_to_row: dict[int, int] = {}
        for row, aid in enumerate(all_ids.tolist()):
            if int(aid) > 0:
                id_to_row[int(aid)] = row
        cur_ids_set = set(id_to_row.keys())
        # Exact per-action decisions this tick from the sim's own counter
        # (covers deciders that died and whose slot was reused for a birth).
        if self._pre_action_counts is not None:
            delta_counts = (np.asarray(self.sim.action_counts, dtype=np.int64)
                            - np.asarray(self._pre_action_counts, dtype=np.int64))
        else:
            delta_counts = np.zeros(N_ACTIONS, dtype=np.int64)
        # Expected decider ids: alive at decision time with (tick + id) % dp == 0.
        expected = [int(i) for i in self._pre_ids.tolist()
                    if (tick + int(i)) % dp == 0]
        observed_per_act = np.zeros(N_ACTIONS, dtype=np.int64)
        missing: list[int] = []
        for aid in expected:
            row = id_to_row.get(aid)
            if row is None:
                missing.append(aid)  # slot reused by a newborn id
                continue
            act = int(np.array(a["last_action"], copy=False)[row])
            if not 0 <= act < N_ACTIONS:
                continue
            # Decision-time (pre-action) energy and tercile: the window for
            # the PREVIOUS action ends here, before this tick's CONSUME gain
            # / metabolism is applied.
            b_cur = self._pre_energy_map.get(aid)
            if b_cur is None:  # defensive: id was alive pre-tick by construction
                b_cur = float(np.array(a["energy"], copy=False)[row])
                terc_pre = tercile_of(b_cur, bm)
            else:
                terc_pre = self._pre_terc.get(aid, tercile_of(b_cur, bm))
            observed_per_act[act] += 1
            self.counts[act, int(terc_pre)] += 1
            prev = self._prev.get(aid)
            if prev is not None:
                pe, pa, pt = prev
                self._deltas[(pa, pt)].append(float(b_cur) - pe)
            self._prev[aid] = (float(b_cur), act, int(terc_pre))
        # Residual: decisions whose row was recycled before we could read it.
        # Attribute the exact missing per-action counts (keeps the layer total
        # identical to sim.decisions_total); tercile falls back to the
        # pre-decision snapshot, delta is unknowable so no delta is stored.
        residual = delta_counts - observed_per_act
        for act in range(N_ACTIONS):
            for _ in range(int(max(0, residual[act]))):
                aid = missing.pop(0) if missing else None
                terc = self._pre_terc.get(aid, 1) if aid is not None else 1
                self.counts[int(act), int(terc)] += 1
                if aid is not None:
                    self._prev.pop(aid, None)
        # Drop baselines for agents fully gone (dead, never reused).
        for aid in list(self._prev.keys()):
            if aid not in cur_ids_set:
                del self._prev[aid]
        self._pre_ids = None
        self._pre_energy_map = {}

    # -- reporting --------------------------------------------------------
    def total_counted(self) -> int:
        return int(self.counts.sum())

    def summary(self) -> dict:
        out: dict[str, dict] = {}
        for act in range(N_ACTIONS):
            per_t = []
            for t in range(N_TERC):
                d = np.asarray(self._deltas[(act, t)], dtype=np.float64)
                if d.size:
                    per_t.append({
                        "count": int(self.counts[act, t]),
                        "n_deltas": int(d.size),
                        "mean": float(d.mean()),
                        "p10": float(np.quantile(d, 0.10)),
                        "p50": float(np.quantile(d, 0.50)),
                        "p90": float(np.quantile(d, 0.90)),
                    })
                else:
                    per_t.append({
                        "count": int(self.counts[act, t]),
                        "n_deltas": 0,
                        "mean": None, "p10": None, "p50": None, "p90": None,
                    })
            out[str(act)] = {"name": ACTION_NAMES[act], "terciles": per_t}
        return out

    def to_dict(self) -> dict:
        return {
            "layer": self.name,
            "tick": int(self.sim.tick),
            "decide_period": int(max(1, getattr(self.sim, "decide_period", 4))),
            "decisions_total": int(getattr(self.sim, "decisions_total", 0)),
            "counted_total": self.total_counted(),
            "actions": self.summary(),
        }

    def markdown_table(self) -> str:
        lines = ["| action | tercile | n | mean dE | p10 | p50 | p90 |",
                 "|---|---|---|---|---|---|---|"]
        s = self.summary()
        for act in range(N_ACTIONS):
            for t in range(N_TERC):
                e = s[str(act)]["terciles"][t]
                f = lambda v: "n/a" if v is None else f"{v:+.2f}"
                lines.append(
                    f"| {s[str(act)]['name']} | {t} | {e['count']} | "
                    f"{f(e['mean'])} | {f(e['p10'])} | {f(e['p50'])} | {f(e['p90'])} |")
        return "\n".join(lines) + "\n"
