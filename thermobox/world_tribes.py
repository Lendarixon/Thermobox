"""Emergent tribal and band structure layer for Thermobox.

Social ties and groups as EMERGENT structure from existing primitives:
- Sparse bond list per agent (K=8): bond_id[N,K], bond_w[N,K] (strength).
- Updated each tick from interactions:
  * Co-location (weak, grows slowly)
  * Kinship (parent/child/sibling via sim.a['parent'] and ids: strong)
  * Trade events and information exchange (positive)
  * Seizures (negative; victim's bond to attacker becomes negative/avoided)
  * Shared meals/gifts if present
- Bonds decay if not reinforced; weakest replaced by stronger new ones (cache).
- Groups: every M ticks (e.g. 20) cheap label-propagation community detection on
  the bond graph -> label[N] (tribe/band id).
- Group-level effects come through generic channels:
  (a) trust: initial trust toward bonded agents seeds K_TRUST slots in knowledge memory
  (b) in-group information exchange gets higher partner probability (choose_partner via
      layer hook if called; otherwise biased through exchange_phase only when no
      InfoLayer is present)
  (c) kin-based inheritance of bonds from parents (child starts with parent's top bonds
      at reduced strength)
  (d) fission when a label grows beyond what bonds can hold (emerges from bond cache limit
      and distance), fusion when bond overlap is high. No leader roles, no taxes.
"""
from __future__ import annotations

import math
from typing import Any, Sequence
import numpy as np

from .layers import Layer
from .contracts import (
    K_TRUST,
    K_EMPTY,
    K_PLACE,
    MEM_SLOTS,
    A_TELL,
    A_IMITATE,
    G_SOCIAL,
)
from . import knowledge

K_DEFAULT = 8
M_DEFAULT = 20
DECAY_DEFAULT = 0.985


class TribeLayer(Layer):
    """Emergent social ties and tribal grouping layer."""

    name = "tribes"

    def __init__(self, sim: Any, k: int = K_DEFAULT, m: int = M_DEFAULT, decay: float = DECAY_DEFAULT) -> None:
        super().__init__(sim)
        self.K = int(k)
        self.M = int(m)
        self.decay = float(decay)

        n = int(self.sim.a["alive"].shape[0])
        self.bond_id = np.full((n, self.K), -1, dtype=np.int64)
        self.bond_w = np.zeros((n, self.K), dtype=np.float32)
        self.label = np.zeros(n, dtype=np.int64)

        self.bond_turnovers_total = 0
        self._turnovers_window = 0

        self.total_seizures = 0
        self.inter_group_seizures = 0
        self._window_seizures = 0
        self._window_inter_seizures = 0

        self.total_trades = 0
        self.inter_group_trades = 0
        self._window_trades = 0
        self._window_inter_trades = 0

        self._last_event_idx = 0
        self._last_step_tick = -1
        self._processed_birth_ids: set[int] = set()

    # --- lifecycle -------------------------------------------------
    def on_init(self) -> None:
        """Initialize layer state arrays aligned with sim.a."""
        n = int(self.sim.a["alive"].shape[0])
        if self.bond_id.shape[0] != n:
            self.bond_id = np.full((n, self.K), -1, dtype=np.int64)
            self.bond_w = np.zeros((n, self.K), dtype=np.float32)
            self.label = np.zeros(n, dtype=np.int64)

        # Initially each agent row begins with its own agent ID as its tribe label
        self.label[:] = self.sim.a["id"]
        self._last_event_idx = len(getattr(self.sim, "events", []))
        self._last_step_tick = -1
        self._processed_birth_ids.clear()

    def before_step(self) -> None:
        """Start of tick: pass."""
        pass

    def after_step(self) -> None:
        """End of tick: process events, trades, co-location, kin, decay, and label propagation."""
        if self._last_step_tick == self.sim.tick:
            return
        self._last_step_tick = int(self.sim.tick)

        a = self.sim.a
        alive_idx = np.flatnonzero(a["alive"])
        if len(alive_idx) == 0:
            return

        # Clean dead rows to avoid stale bonds if on_death was not called
        dead_rows = np.flatnonzero(~a["alive"])
        if len(dead_rows) > 0:
            self.bond_id[dead_rows, :] = -1
            self.bond_w[dead_rows, :] = 0.0
            self.label[dead_rows] = -1

        id_to_row = {int(a["id"][r]): r for r in alive_idx}

        # 1. Process any newborns not caught by on_birth hook
        born_this_tick = alive_idx[a["born"][alive_idx] == self.sim.tick]
        for child in born_this_tick:
            child_id = int(a["id"][child])
            if child_id not in self._processed_birth_ids:
                mother_id = int(a["parent"][child])
                mother = id_to_row.get(mother_id, -1)
                if mother >= 0:
                    self.on_birth(child, mother, -1)
                else:
                    self.bond_id[child, :] = -1
                    self.bond_w[child, :] = 0.0
                    self.label[child] = child_id
                    self._processed_birth_ids.add(child_id)

        # 2. Process trade events
        trades = getattr(self.sim, "trades_window", ())
        for tr in trades:
            if getattr(tr, "tick", self.sim.tick) == self.sim.tick:
                aid = int(getattr(tr, "a_id", -1))
                bid = int(getattr(tr, "b_id", -1))
                if aid >= 0 and bid >= 0 and aid in id_to_row and bid in id_to_row:
                    ra, rb = id_to_row[aid], id_to_row[bid]
                    self._add_or_update_bond(ra, bid, dw=0.25)
                    self._add_or_update_bond(rb, aid, dw=0.25)
                    self.total_trades += 1
                    self._window_trades += 1
                    if self.label[ra] != self.label[rb]:
                        self.inter_group_trades += 1
                        self._window_inter_trades += 1

        # 3. Process seizure events from sim.events
        events = getattr(self.sim, "events", [])
        while self._last_event_idx < len(events):
            e = events[self._last_event_idx]
            self._last_event_idx += 1
            if e.get("type") == "seize":
                detail = e.get("detail", {})
                att_id = int(detail.get("attacker", -1))
                vic_id = int(detail.get("victim", -1))
                if att_id >= 0 and vic_id >= 0:
                    vic_row = id_to_row.get(vic_id)
                    att_row = id_to_row.get(att_id)
                    if vic_row is not None:
                        # Victim's bond to attacker becomes negative / avoided
                        self._add_or_update_bond(vic_row, att_id, set_weight=-1.0)
                    if att_row is not None and vic_row is not None:
                        self.total_seizures += 1
                        self._window_seizures += 1
                        if self.label[att_row] != self.label[vic_row]:
                            self.inter_group_seizures += 1
                            self._window_inter_seizures += 1

        # 4. Co-location reinforcement
        width = int(self.sim.cfg.width)
        cells = a["y"][alive_idx].astype(np.int32) * width + a["x"][alive_idx].astype(np.int32)
        grid: dict[int, list[int]] = {}
        for r, c in zip(alive_idx, cells):
            grid.setdefault(c, []).append(int(r))

        for cell, members in grid.items():
            if len(members) < 2:
                continue
            if len(members) <= 8:
                for idx1 in range(len(members)):
                    i1 = members[idx1]
                    id1 = int(a["id"][i1])
                    for idx2 in range(idx1 + 1, len(members)):
                        i2 = members[idx2]
                        id2 = int(a["id"][i2])
                        self._add_or_update_bond(i1, id2, dw=0.03)
                        self._add_or_update_bond(i2, id1, dw=0.03)
            else:
                for i1 in members:
                    others = [m for m in members if m != i1]
                    chosen = self.sim.rng.choice(others, size=min(4, len(others)), replace=False)
                    for i2 in chosen:
                        id2 = int(a["id"][i2])
                        self._add_or_update_bond(i1, id2, dw=0.03)

        # 5. Decay bonds
        self.bond_w[alive_idx] *= self.decay
        decay_mask = np.abs(self.bond_w[alive_idx]) < 0.01
        for local_i, r in enumerate(alive_idx):
            for k in range(self.K):
                if decay_mask[local_i, k]:
                    self.bond_id[r, k] = -1
                    self.bond_w[r, k] = 0.0

        # 6. Community detection via label propagation every M ticks
        if (self.sim.tick % self.M) == 0:
            self._propagate_labels(alive_idx, id_to_row)

    # --- generic channels ------------------------------------------
    def _add_or_update_bond(
        self, i: int, target_id: int, dw: float = 0.0, set_weight: float | None = None
    ) -> bool:
        """Update or insert target_id in agent i's top-K bond cache."""
        if target_id == self.sim.a["id"][i] or target_id < 0:
            return False

        # Check existing slot
        for k in range(self.K):
            if self.bond_id[i, k] == target_id:
                if set_weight is not None:
                    new_w = set_weight
                else:
                    new_w = float(self.bond_w[i, k]) + dw
                self.bond_w[i, k] = np.clip(new_w, -1.0, 1.0)
                if abs(self.bond_w[i, k]) < 0.01:
                    self.bond_id[i, k] = -1
                    self.bond_w[i, k] = 0.0
                else:
                    self._write_trust(i, target_id, float(self.bond_w[i, k]))
                return True

        # Check empty slot
        w = set_weight if set_weight is not None else dw
        if abs(w) < 0.01:
            return False

        for k in range(self.K):
            if self.bond_id[i, k] < 0 or abs(self.bond_w[i, k]) < 0.01:
                self.bond_id[i, k] = target_id
                self.bond_w[i, k] = np.clip(w, -1.0, 1.0)
                self._write_trust(i, target_id, float(self.bond_w[i, k]))
                return True

        # Cache full: evict weakest if new weight has larger magnitude
        min_k = int(np.argmin(np.abs(self.bond_w[i])))
        if abs(w) > abs(self.bond_w[i, min_k]):
            self.bond_id[i, min_k] = target_id
            self.bond_w[i, min_k] = np.clip(w, -1.0, 1.0)
            self.bond_turnovers_total += 1
            self._turnovers_window += 1
            self._write_trust(i, target_id, float(self.bond_w[i, min_k]))
            return True

        return False

    def _write_trust(self, i: int, target_id: int, w: float) -> None:
        """Channel (a): Seed K_TRUST slots in knowledge memory toward bonded agent."""
        if not self.sim.a["alive"][i]:
            return
        trust_val = max(0.0, min(1.0, 0.5 + 0.5 * w))
        conf = max(0.1, min(0.95, abs(w)))
        knowledge.mem_write(
            self.sim.a,
            i,
            K_TRUST,
            int(target_id),
            (trust_val, 0.0, 0.0),
            conf,
            self.sim.tick,
            src=int(self.sim.a["id"][i]),
        )

    def choose_partner(self, i: int, candidates: Sequence[int]) -> int:
        """Channel (b): Choose partner for information exchange among candidates.

        Biases partner selection toward in-group members and bonded agents.
        """
        valid = [c for c in candidates if c != i and self.sim.a["alive"][c]]
        if not valid:
            return -1
        if len(valid) == 1:
            return valid[0]

        my_label = self.label[i]
        my_bonds = {
            int(self.bond_id[i, k]): float(self.bond_w[i, k])
            for k in range(self.K)
            if self.bond_id[i, k] >= 0
        }

        scores = np.empty(len(valid), dtype=np.float64)
        for idx, c in enumerate(valid):
            cid = int(self.sim.a["id"][c])
            score = 1.0
            if self.label[c] == my_label:
                score += 3.0
            bw = my_bonds.get(cid, 0.0)
            if bw > 0:
                score += 4.0 * bw
            elif bw < 0:
                score = max(0.01, score + 2.0 * bw)
            scores[idx] = score

        tot = scores.sum()
        if tot <= 0:
            return int(self.sim.rng.choice(valid))
        probs = scores / tot
        return int(self.sim.rng.choice(valid, p=probs))

    def exchange_phase(self) -> bool:
        """Handle social information exchange if no InfoLayer is present.

        Returns True if this layer handled social exchange (the sim skips the
        built-in exact exchange). When InfoLayer is present, returns False to defer
        to InfoLayer. In-group and bonded partners receive higher communication probability.
        """
        for layer in getattr(self.sim, "layers", []):
            if getattr(layer, "name", None) == "info" or layer.__class__.__name__ == "InfoLayer":
                return False

        a = self.sim.a
        alive_idx = np.flatnonzero(a["alive"])
        if len(alive_idx) < 2:
            return True

        rng = self.sim.rng
        width = int(self.sim.cfg.width)
        cells = a["y"][alive_idx].astype(np.int32) * width + a["x"][alive_idx].astype(np.int32)
        grid: dict[int, list[int]] = {}
        for r, c in zip(alive_idx, cells):
            grid.setdefault(c, []).append(int(r))

        for cell, members in grid.items():
            if len(members) < 2:
                continue
            for i in members:
                if not a["alive"][i]:
                    continue
                social = float(a["genome"][i, G_SOCIAL]) / 255.0
                act = a["last_action"][i]
                if not (act in (A_TELL, A_IMITATE) or rng.random() < social * 0.15):
                    continue
                j = self.choose_partner(i, members)
                if j < 0 or j == i:
                    continue
                sender, receiver = (j, i) if act == A_IMITATE else (i, j)
                if not a["alive"][sender] or not a["alive"][receiver]:
                    continue

                best_slot = -1
                best_eff = -1.0
                for slot in range(MEM_SLOTS):
                    k = int(a["m_kind"][sender, slot])
                    if k == K_EMPTY:
                        continue
                    eff = float(a["m_conf"][sender, slot]) * math.exp(
                        -knowledge.DEFAULT_DECAY * max(0, self.sim.tick - int(a["m_stamp"][sender, slot]))
                    )
                    if eff > best_eff:
                        best_eff = eff
                        best_slot = slot

                if best_slot >= 0:
                    kind = int(a["m_kind"][sender, best_slot])
                    subj = int(a["m_subj"][sender, best_slot])
                    val = a["m_val"][sender, best_slot]
                    conf = float(best_eff) * 0.9
                    hops = int(a["m_hops"][sender, best_slot]) + 1
                else:
                    kind = K_PLACE
                    subj = int(cell)
                    val = (float(a["last_action"][sender]), float(a["energy"][sender]), 0.0)
                    conf = 0.5
                    hops = 0

                knowledge.mem_write(
                    a, receiver, kind, subj, val, conf, self.sim.tick,
                    src=int(a["id"][sender]), hops=hops
                )
                self._add_or_update_bond(sender, int(a["id"][receiver]), dw=0.15)
                self._add_or_update_bond(receiver, int(a["id"][sender]), dw=0.15)

        return True

    def on_birth(self, child: int, mother: int, father: int = -1) -> None:
        """Channel (c): Kin-based bond creation and inheritance for newborn."""
        child_id = int(self.sim.a["id"][child])
        if child_id in self._processed_birth_ids:
            return
        self._processed_birth_ids.add(child_id)

        # A newborn starts with a fresh bond cache
        self.bond_id[child, :] = -1
        self.bond_w[child, :] = 0.0

        mother_id = int(self.sim.a["id"][mother])

        # Inherit mother's tribe label
        self.label[child] = self.label[mother]

        # Strong reciprocal kin bond with mother
        self._add_or_update_bond(child, mother_id, set_weight=1.0)
        self._add_or_update_bond(mother, child_id, set_weight=1.0)

        # Bond with father if known and alive
        if father >= 0 and self.sim.a["alive"][father]:
            father_id = int(self.sim.a["id"][father])
            self._add_or_update_bond(child, father_id, set_weight=0.8)
            self._add_or_update_bond(father, child_id, set_weight=0.8)

        # Inherit mother's top bonds at reduced strength
        top_indices = np.argsort(-self.bond_w[mother])
        for k in top_indices:
            b_id = int(self.bond_id[mother, k])
            b_w = float(self.bond_w[mother, k])
            if b_id >= 0 and b_w > 0.0 and b_id != child_id:
                self._add_or_update_bond(child, b_id, set_weight=b_w * 0.5)

        # Connect with living siblings (same mother)
        alive_idx = np.flatnonzero(self.sim.a["alive"])
        parents = self.sim.a["parent"]
        for s in alive_idx:
            if s != child and s != mother and parents[s] == mother_id:
                s_id = int(self.sim.a["id"][s])
                self._add_or_update_bond(child, s_id, set_weight=0.6)
                self._add_or_update_bond(s, child_id, set_weight=0.6)

    def on_death(self, idx: Any) -> None:
        """Clean up slots for agents that died."""
        arr = np.atleast_1d(np.asarray(idx, dtype=np.int64))
        for r in arr:
            self.bond_id[r, :] = -1
            self.bond_w[r, :] = 0.0
            self.label[r] = -1

    def _propagate_labels(
        self, alive_idx: np.ndarray, id_to_row: dict[int, int], n_iters: int = 4
    ) -> None:
        """Channel (d): Label-propagation community detection on the bond graph.

        Fission emerges when distance/eviction decays bonds to zero.
        Fusion emerges when bond overlap across groups is high.
        Ties are broken deterministically with min(label).
        """
        for _ in range(n_iters):
            new_labels = self.label.copy()
            for r in alive_idx:
                votes: dict[int, float] = {}
                votes[self.label[r]] = 0.3
                for k in range(self.K):
                    bid = int(self.bond_id[r, k])
                    bw = float(self.bond_w[r, k])
                    if bid >= 0 and bid in id_to_row:
                        partner_row = id_to_row[bid]
                        plabel = self.label[partner_row]
                        votes[plabel] = votes.get(plabel, 0.0) + bw
                best_l = max(votes.keys(), key=lambda l: (votes[l], -l))
                if votes[best_l] > 0.0:
                    new_labels[r] = best_l
                else:
                    new_labels[r] = int(self.sim.a["id"][r])
            self.label[alive_idx] = new_labels[alive_idx]

    # --- metrics & persistence -------------------------------------
    def metrics(self) -> dict[str, float]:
        """Emergent tribal metrics."""
        a = self.sim.a
        alive_idx = np.flatnonzero(a["alive"])
        if len(alive_idx) == 0:
            return {
                "tribe_count": 0.0,
                "tribe_size_median": 0.0,
                "tribe_size_p90": 0.0,
                "tribe_size_max": 0.0,
                "ingroup_bond_share": 1.0,
                "inter_group_seizure_share": 0.0,
                "inter_group_trade_share": 0.0,
                "kin_bond_share": 0.0,
                "bond_turnover": 0.0,
            }

        alive_labels = self.label[alive_idx]
        unique_labels, counts = np.unique(alive_labels, return_counts=True)
        tribe_count = float(len(unique_labels))
        tribe_size_median = float(np.median(counts))
        tribe_size_p90 = float(np.percentile(counts, 90))
        tribe_size_max = float(np.max(counts))

        id_to_row = {int(a["id"][r]): r for r in alive_idx}
        total_pos_bonds = 0
        ingroup_bonds = 0
        kin_bonds = 0

        parents = a["parent"]
        ids = a["id"]

        for r in alive_idx:
            my_label = self.label[r]
            my_parent = int(parents[r])
            my_id = int(ids[r])
            for k in range(self.K):
                pid = int(self.bond_id[r, k])
                w = float(self.bond_w[r, k])
                if pid >= 0 and w > 0.0 and pid in id_to_row:
                    total_pos_bonds += 1
                    partner_row = id_to_row[pid]
                    if self.label[partner_row] == my_label:
                        ingroup_bonds += 1
                    partner_parent = int(parents[partner_row])
                    is_kin = (
                        (my_parent >= 0 and my_parent == pid)
                        or (partner_parent >= 0 and partner_parent == my_id)
                        or (my_parent >= 0 and my_parent == partner_parent)
                    )
                    if is_kin:
                        kin_bonds += 1

        ingroup_bond_share = float(ingroup_bonds / total_pos_bonds) if total_pos_bonds > 0 else 1.0
        kin_bond_share = float(kin_bonds / total_pos_bonds) if total_pos_bonds > 0 else 0.0

        if self._window_seizures > 0:
            inter_group_seizure_share = float(self._window_inter_seizures / self._window_seizures)
        elif self.total_seizures > 0:
            inter_group_seizure_share = float(self.inter_group_seizures / self.total_seizures)
        else:
            inter_group_seizure_share = 0.0

        if self._window_trades > 0:
            inter_group_trade_share = float(self._window_inter_trades / self._window_trades)
        elif self.total_trades > 0:
            inter_group_trade_share = float(self.inter_group_trades / self.total_trades)
        else:
            inter_group_trade_share = 0.0

        bond_turnover = float(self._turnovers_window) / max(1, len(alive_idx) * self.K)
        if bond_turnover == 0.0 and self.bond_turnovers_total > 0:
            bond_turnover = float(self.bond_turnovers_total) / max(1, (self.sim.tick + 1) * len(alive_idx) * self.K)

        self._turnovers_window = 0
        self._window_seizures = 0
        self._window_inter_seizures = 0
        self._window_trades = 0
        self._window_inter_trades = 0

        return {
            "tribe_count": tribe_count,
            "tribe_size_median": tribe_size_median,
            "tribe_size_p90": tribe_size_p90,
            "tribe_size_max": tribe_size_max,
            "ingroup_bond_share": ingroup_bond_share,
            "inter_group_seizure_share": inter_group_seizure_share,
            "inter_group_trade_share": inter_group_trade_share,
            "kin_bond_share": kin_bond_share,
            "bond_turnover": bond_turnover,
        }

    def state_dict(self) -> dict[str, Any]:
        """Serialize state for checkpointing."""
        return {
            "bond_id": self.bond_id.copy(),
            "bond_w": self.bond_w.copy(),
            "label": self.label.copy(),
            "bond_turnovers_total": int(self.bond_turnovers_total),
            "total_seizures": int(self.total_seizures),
            "inter_group_seizures": int(self.inter_group_seizures),
            "total_trades": int(self.total_trades),
            "inter_group_trades": int(self.inter_group_trades),
            "last_event_idx": int(self._last_event_idx),
        }

    def load_state_dict(self, d: dict[str, Any]) -> None:
        """Deserialize state from checkpoint."""
        if "bond_id" in d:
            self.bond_id[:] = d["bond_id"]
        if "bond_w" in d:
            self.bond_w[:] = d["bond_w"]
        if "label" in d:
            self.label[:] = d["label"]
        if "bond_turnovers_total" in d:
            self.bond_turnovers_total = int(d["bond_turnovers_total"])
        if "total_seizures" in d:
            self.total_seizures = int(d["total_seizures"])
        if "inter_group_seizures" in d:
            self.inter_group_seizures = int(d["inter_group_seizures"])
        if "total_trades" in d:
            self.total_trades = int(d["total_trades"])
        if "inter_group_trades" in d:
            self.inter_group_trades = int(d["inter_group_trades"])
        if "last_event_idx" in d:
            self._last_event_idx = int(d["last_event_idx"])


def make_layer(sim: Any) -> TribeLayer:
    """Factory helper for scenario runners."""
    return TribeLayer(sim)
