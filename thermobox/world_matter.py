"""Thermobox World Matter Layer: Durable cell matter store and emergent infrastructure.

OWNER REQUIREMENT: no building types; infrastructure emerges from matter with
graph-derived properties through one generic law (thermobox.matter_effects).
"""
from __future__ import annotations

import numpy as np

from thermobox.contracts import (
    PROP_DIM,
    P_TOXICITY,
    P_DENSITY,
    P_HARDNESS,
    P_STABILITY,
    P_POWER,
    K_PROP,
    A_STORE,
    A_HARVEST,
)
from thermobox.layers import Layer
from thermobox import matter_effects
from thermobox import inventory as inv


class MatterLayer(Layer):
    """World layer managing durable deposited cell matter and action multipliers."""

    name = "matter"

    def __init__(self, sim, decay_rate: float = 0.02):
        super().__init__(sim)
        self.decay_rate = float(decay_rate)
        self.C = int(self.sim.cfg.width * self.sim.cfg.height)
        self.cm_cid = np.full((self.C, 4), -1, dtype=np.int32)
        self.cm_qty = np.zeros((self.C, 4), dtype=np.float32)

    def on_init(self):
        """Ensure cell store dimensions match world dimensions."""
        expected_c = int(self.sim.cfg.width * self.sim.cfg.height)
        if self.cm_cid.shape[0] != expected_c:
            self.C = expected_c
            self.cm_cid = np.full((self.C, 4), -1, dtype=np.int32)
            self.cm_qty = np.zeros((self.C, 4), dtype=np.float32)

    # --- cell deposit helpers ---------------------------------------
    def deposit(self, cell: int, cid: int, qty: float) -> float:
        """Deposit qty of cid into cell store. Returns qty deposited."""
        if qty <= 0:
            return 0.0
        cell = int(cell)
        cid = int(cid)
        qty = float(qty)

        # Merge if cid already present in a slot
        for s in range(4):
            if self.cm_cid[cell, s] == cid:
                self.cm_qty[cell, s] += np.float32(qty)
                return qty

        # Otherwise find first free slot
        for s in range(4):
            if self.cm_cid[cell, s] < 0 or self.cm_qty[cell, s] <= 0:
                self.cm_cid[cell, s] = cid
                self.cm_qty[cell, s] = np.float32(qty)
                return qty

        return 0.0

    def pickup(self, cell: int, cid: int, qty: float) -> float:
        """Remove up to qty of cid from cell store. Returns qty removed."""
        if qty <= 0:
            return 0.0
        cell = int(cell)
        cid = int(cid)
        qty = float(qty)

        for s in range(4):
            if self.cm_cid[cell, s] == cid:
                current = float(self.cm_qty[cell, s])
                taken = min(qty, current)
                rem = current - taken
                if rem <= 1e-9:
                    self.cm_qty[cell, s] = 0.0
                    self.cm_cid[cell, s] = -1
                else:
                    self.cm_qty[cell, s] = np.float32(rem)
                return taken

        return 0.0

    # --- believed properties and expected effect --------------------
    def get_believed_properties(self, i: int, cid: int) -> np.ndarray:
        """Estimate property vector for compound cid as believed by agent i.

        Uses knowledge K_PROP slots or sim L2; falls back to true properties with noise.
        """
        cid = int(cid)

        # 1. Fallback baseline: true properties with noise
        try:
            true_p = self.sim.chem.properties(cid)
            noise = self.sim.rng.normal(0.0, 0.05, size=PROP_DIM).astype(np.float32)
            believed = np.maximum(0.0, true_p + noise)
        except Exception:
            believed = np.zeros(PROP_DIM, dtype=np.float32)

        # 2. Sim L2 model if trained (weights non-zero)
        try:
            if hasattr(self.sim.chem, "features") and "l2_w" in self.sim.a:
                w = self.sim.a["l2_w"][i]
                b = self.sim.a["l2_b"][i]
                if np.any(np.abs(w) > 1e-5):
                    feat = self.sim.chem.features(cid)
                    pred = w @ feat + b
                    believed = np.asarray(pred, dtype=np.float32).copy()
        except Exception:
            pass

        # 3. Knowledge K_PROP slots override / reinforce
        try:
            kinds = self.sim.a["m_kind"][i]
            subjs = self.sim.a["m_subj"][i]
            vals = self.sim.a["m_val"][i]
            confs = self.sim.a["m_conf"][i]

            matches = np.flatnonzero((kinds == K_PROP) & (subjs == cid) & (confs > 0))
            for slot in matches:
                p_idx = int(vals[slot, 0])
                if 0 <= p_idx < PROP_DIM:
                    conf = float(confs[slot])
                    observed = float(vals[slot, 1])
                    believed[p_idx] = (1.0 - conf) * believed[p_idx] + conf * observed
        except Exception:
            pass

        return believed

    @staticmethod
    def expected_effect(b_props: np.ndarray, qty: float) -> float:
        """Compute the expected utility/effect of depositing qty of matter with properties b_props.

        Considers infrastructure improvements:
        - road movement cost reduction: 1.0 - move_cost
        - storage preservation: 1.0 - spoilage_rate
        - fortification defense bonus: defense_multiplier - 1.0
        - catalytic reaction enhancement: reaction_rate - 1.0
        """
        if qty <= 0:
            return 0.0
        p_mat = np.asarray(b_props, dtype=np.float32).reshape(1, PROP_DIM)
        q_arr = np.array([qty], dtype=np.float32)

        # Move effect (road improves speed/lowers cost -> score < 0, mult < 1)
        move_eff = matter_effects.effect(p_mat, q_arr, "move")["multiplier"]
        road_benefit = max(0.0, 1.0 - move_eff)

        # Store effect (container lowers spoilage rate -> mult < 1)
        store_eff = matter_effects.effect(p_mat, q_arr, "store")["multiplier"]
        store_benefit = max(0.0, 1.0 - store_eff)

        # Defend effect (defense boosts combat strength -> mult > 1)
        defend_eff = matter_effects.effect(p_mat, q_arr, "defend")["multiplier"]
        defend_benefit = max(0.0, defend_eff - 1.0)

        # React effect (catalysts boost reaction efficiency -> mult > 1)
        react_eff = matter_effects.effect(p_mat, q_arr, "react")["multiplier"]
        react_benefit = max(0.0, react_eff - 1.0)

        return float(max(road_benefit, store_benefit, defend_benefit, react_benefit))

    # --- hooks -----------------------------------------------------
    def move_cost_multiplier(self, idx, x0, y0, x1, y1, load):
        """Multiplier on the energy cost of moving idx from (x0,y0) to (x1,y1).

        Uses matter_effects.move_cost with matter deposited at destination cell,
        carried matter in agent inventory, and carried load mass.
        """
        idx = np.asarray(idx, dtype=np.int32)
        n = len(idx)
        if n == 0:
            return np.zeros(0, dtype=np.float32)

        w = self.sim.cfg.width
        h = self.sim.cfg.height

        x1_arr = np.asarray(x1)
        y1_arr = np.asarray(y1)
        if x1_arr.ndim == 0:
            x1_arr = np.full(n, x1_arr)
        if y1_arr.ndim == 0:
            y1_arr = np.full(n, y1_arr)

        if load is None:
            load_arr = np.zeros(n, dtype=np.float32)
        else:
            load_arr = np.asarray(load, dtype=np.float32)
            if load_arr.ndim == 0:
                load_arr = np.full(n, load_arr)

        results = np.ones(n, dtype=np.float32)

        for k in range(n):
            i = int(idx[k])
            dest_x = int(np.clip(x1_arr[k], 0, w - 1))
            dest_y = int(np.clip(y1_arr[k], 0, h - 1))
            dest_cell = dest_y * w + dest_x

            # 1. Matter at destination cell
            c_mask = (self.cm_cid[dest_cell] >= 0) & (self.cm_qty[dest_cell] > 0)
            if np.any(c_mask):
                c_cids = self.cm_cid[dest_cell][c_mask]
                c_qtys = self.cm_qty[dest_cell][c_mask]
                c_props = np.array([self.sim.chem.properties(int(c)) for c in c_cids], dtype=np.float32)
            else:
                c_props = None
                c_qtys = None

            # 2. Carried matter in agent inventory
            inv_cids = self.sim.a["inv_cid"][i]
            inv_qtys = self.sim.a["inv_qty"][i]
            inv_mask = (inv_cids >= 0) & (inv_qtys > 0)
            if np.any(inv_mask):
                car_cids = inv_cids[inv_mask]
                car_qtys = inv_qtys[inv_mask]
                car_props = np.array([self.sim.chem.properties(int(c)) for c in car_cids], dtype=np.float32)
            else:
                car_props = None
                car_qtys = None

            m_cost = matter_effects.move_cost(
                1.0,
                c_props,
                c_qtys,
                car_props,
                car_qtys,
                load_mass=float(load_arr[k]),
            )
            results[k] = np.float32(m_cost)

        return results

    def spoilage_multiplier(self, idx):
        """Multiplier on spoilage rate from agent's carried stable matter."""
        idx = np.asarray(idx, dtype=np.int32)
        n = len(idx)
        if n == 0:
            return np.zeros(0, dtype=np.float32)

        results = np.ones(n, dtype=np.float32)
        for k in range(n):
            i = int(idx[k])
            inv_cids = self.sim.a["inv_cid"][i]
            inv_qtys = self.sim.a["inv_qty"][i]
            inv_mask = (inv_cids >= 0) & (inv_qtys > 0)
            if not np.any(inv_mask):
                results[k] = 1.0
                continue

            car_cids = inv_cids[inv_mask]
            car_qtys = inv_qtys[inv_mask]
            car_props = np.array([self.sim.chem.properties(int(c)) for c in car_cids], dtype=np.float32)

            # Filter for stable matter (container-like)
            stable_mask = car_props[:, P_STABILITY] > 0.5
            if np.any(stable_mask):
                mult = matter_effects.spoilage_rate_multiplier(car_props[stable_mask], car_qtys[stable_mask])
            else:
                mult = matter_effects.spoilage_rate_multiplier(car_props, car_qtys)

            results[k] = np.float32(mult)

        return results

    def harvest_multiplier(self, idx):
        """Multiplier on harvest yield from carried tool-like matter (hardness x power)."""
        idx = np.asarray(idx, dtype=np.int32)
        n = len(idx)
        if n == 0:
            return np.zeros(0, dtype=np.float32)

        results = np.ones(n, dtype=np.float32)
        for k in range(n):
            i = int(idx[k])
            inv_cids = self.sim.a["inv_cid"][i]
            inv_qtys = self.sim.a["inv_qty"][i]
            inv_mask = (inv_cids >= 0) & (inv_qtys > 0)
            if not np.any(inv_mask):
                results[k] = 1.0
                continue

            car_cids = inv_cids[inv_mask]
            car_qtys = inv_qtys[inv_mask]
            car_props = np.array([self.sim.chem.properties(int(c)) for c in car_cids], dtype=np.float32)

            # Tool effectiveness scales with hardness x power
            tool_scores = car_props[:, P_HARDNESS] * car_props[:, P_POWER]
            best_tool = int(np.argmax(tool_scores))
            if tool_scores[best_tool] > 0:
                mult = matter_effects.harvest_multiplier(
                    car_props[best_tool : best_tool + 1], car_qtys[best_tool : best_tool + 1]
                )
            else:
                any_tool = (car_props[:, P_HARDNESS] > 0) | (car_props[:, P_POWER] > 0)
                if np.any(any_tool):
                    mult = matter_effects.harvest_multiplier(car_props[any_tool], car_qtys[any_tool])
                else:
                    mult = 1.0

            results[k] = np.float32(mult)

        return results

    # --- simulation step lifecycle ---------------------------------
    def after_step(self):
        """End of tick processing:

        (a) Decay of stored matter by (1 - P_STABILITY) * decay_rate, returned
            to cell as waste via sim.eco.emit(cell, cid, qty) (mass conserved).
        (b) Agents with last_action == A_STORE deposit a believed-useful item
            maximising believed effect (when expected effect > 0) into their cell.
            Agents with last_action == A_HARVEST pick up deposited matter at their
            cell if they have inventory room.
        """
        w = self.sim.cfg.width

        # (a) Decay of stored matter
        active_cells, active_slots = np.nonzero((self.cm_cid >= 0) & (self.cm_qty > 0))
        for cell, slot in zip(active_cells, active_slots):
            cid = int(self.cm_cid[cell, slot])
            qty = float(self.cm_qty[cell, slot])
            if qty <= 0:
                continue

            props = self.sim.chem.properties(cid)
            stability = float(props[P_STABILITY])
            decay_frac = max(0.0, min(1.0, (1.0 - stability) * self.decay_rate))
            if decay_frac <= 0.0:
                continue

            decay_qty = qty * decay_frac
            rem = qty - decay_qty
            if rem <= 1e-9:
                decay_qty = qty
                self.cm_qty[cell, slot] = 0.0
                self.cm_cid[cell, slot] = -1
            else:
                self.cm_qty[cell, slot] = np.float32(rem)

            self.sim.eco.emit(cell, cid, decay_qty)

        # (b) Agent actions: A_STORE (deposit) and A_HARVEST (pickup)
        alive = np.flatnonzero(self.sim.a["alive"])
        if len(alive) == 0:
            return

        actions = self.sim.a["last_action"][alive]

        # 1. A_STORE -> deposit
        storing = alive[actions == A_STORE]
        for i in storing:
            cx = int(self.sim.a["x"][i])
            cy = int(self.sim.a["y"][i])
            cell = cy * w + cx

            # Check if cell has room (existing matching cid or free slot)
            cell_cids = self.cm_cid[cell]
            cell_qtys = self.cm_qty[cell]

            cargo = inv.contents(self.sim.a, i)
            if not cargo:
                continue

            best_cid = None
            best_qty = 0.0
            best_eff = 0.0

            for cid, qty in cargo.items():
                if qty <= 0:
                    continue
                # Must be able to fit in cell
                has_slot = (cid in cell_cids) or np.any((cell_cids < 0) | (cell_qtys <= 0))
                if not has_slot:
                    continue

                b_props = self.get_believed_properties(i, cid)
                eff = self.expected_effect(b_props, qty)
                if eff > best_eff:
                    best_eff = eff
                    best_cid = cid
                    best_qty = qty

            if best_cid is not None and best_eff > 0.0:
                # Remove from agent inventory and deposit into cell store
                removed = inv.remove(self.sim.a, i, best_cid, best_qty)
                if removed > 0:
                    self.deposit(cell, best_cid, removed)

        # 2. A_HARVEST -> pick up deposited matter at cell
        harvesting = alive[actions == A_HARVEST]
        for i in harvesting:
            cx = int(self.sim.a["x"][i])
            cy = int(self.sim.a["y"][i])
            cell = cy * w + cx

            for slot in range(4):
                cid = int(self.cm_cid[cell, slot])
                qty = float(self.cm_qty[cell, slot])
                if cid < 0 or qty <= 0:
                    continue

                added = inv.add(self.sim.a, i, cid, qty)
                if added > 0:
                    rem = qty - added
                    if rem <= 1e-9:
                        self.cm_qty[cell, slot] = 0.0
                        self.cm_cid[cell, slot] = -1
                    else:
                        self.cm_qty[cell, slot] = np.float32(rem)
                if added < qty:
                    # Inventory full
                    break

    # --- accounting / persistence / metrics ------------------------
    def mass_total(self) -> float:
        """Sum over cell store of mass of cids (chem.mass(cid) * qty)."""
        mask = (self.cm_cid >= 0) & (self.cm_qty > 0)
        if not np.any(mask):
            return 0.0

        cids = self.cm_cid[mask]
        qtys = self.cm_qty[mask]
        unique_cids = np.unique(cids)
        masses = {c: float(self.sim.chem.mass(int(c))) for c in unique_cids}

        total = sum(masses[c] * float(q) for c, q in zip(cids, qtys))
        return float(total)

    def metrics(self) -> dict[str, float | int]:
        """Extra metrics merged into summary:

        - matter_cells_with_deposit: count of cells with >= 1 active deposit
        - matter_deposited_mass: total mass in cell store
        - matter_mean_move_multiplier_on_deposits: mean movement multiplier on deposited cells
        """
        has_deposit = np.any((self.cm_cid >= 0) & (self.cm_qty > 0), axis=1)
        cells_with_deposit = int(np.sum(has_deposit))
        deposited_mass = float(self.mass_total())

        if cells_with_deposit == 0:
            mean_move_mult = 1.0
        else:
            indices = np.flatnonzero(has_deposit)
            mults = []
            for c in indices:
                mask = (self.cm_cid[c] >= 0) & (self.cm_qty[c] > 0)
                c_cids = self.cm_cid[c][mask]
                c_qtys = self.cm_qty[c][mask]
                c_props = np.array([self.sim.chem.properties(int(cid)) for cid in c_cids], dtype=np.float32)
                m = matter_effects.effect(c_props, c_qtys, "move")["multiplier"]
                mults.append(m)
            mean_move_mult = float(np.mean(mults))

        return {
            "matter_cells_with_deposit": cells_with_deposit,
            "matter_deposited_mass": deposited_mass,
            "matter_mean_move_multiplier_on_deposits": mean_move_mult,
        }

    def state_dict(self) -> dict:
        """Serialize state for checkpointing."""
        return {
            "cm_cid": self.cm_cid.copy(),
            "cm_qty": self.cm_qty.copy(),
            "decay_rate": self.decay_rate,
        }

    def load_state_dict(self, d: dict):
        """Restore state from checkpoint dict."""
        if "cm_cid" in d:
            self.cm_cid = np.array(d["cm_cid"], dtype=np.int32).copy()
        if "cm_qty" in d:
            self.cm_qty = np.array(d["cm_qty"], dtype=np.float32).copy()
        if "decay_rate" in d:
            self.decay_rate = float(d["decay_rate"])
