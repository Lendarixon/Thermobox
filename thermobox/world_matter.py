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
    P_ENERGY_YIELD,
    P_NUTRITION,
    K_PROP,
    A_STORE,
    A_HARVEST,
)
from thermobox.layers import Layer
from thermobox import matter_effects
from thermobox import inventory as inv

_MASK64 = 0xFFFFFFFFFFFFFFFF
_SM64_C1 = np.uint64(0xBF58476D1CE4E5B9)
_SM64_C2 = np.uint64(0x94D049BB133111EB)
_SM64_C3 = np.uint64(0x9E3779B97F4A7C15)
_SM64_C4 = np.uint64(0xD6E8FEB86659FD93)
_PROP_OFFSETS = np.arange(1, PROP_DIM + 1, dtype=np.uint64)
_INV_2_53 = np.float64(1.0 / (1 << 53))
_TWO_PI = np.float64(2.0 * np.pi)
_PERCEPTION_NOISE_STD = np.float64(0.05)


def _splitmix64(x: np.ndarray) -> np.ndarray:
    """Vectorized SplitMix64 mixing step (Steele et al. 2014)."""
    with np.errstate(over="ignore"):
        x = (x ^ (x >> np.uint64(30))) * _SM64_C1
        x = (x ^ (x >> np.uint64(27))) * _SM64_C2
        return x ^ (x >> np.uint64(31))


def _perception_noise_batch(
    seed: int,
    agent_id: int,
    tick: int,
    cids: np.ndarray,
) -> np.ndarray:
    """Deterministic N(0, 0.05) perception noise per (seed, agent_id, tick, cid).

    Uses SplitMix64 hashing followed by Box-Muller transform so each agent's
    perception is independent of shared world RNG call order.
    """
    base_sat = (
        ((int(seed) & _MASK64) * 0x9E3779B97F4A7C15)
        ^ ((int(agent_id) & _MASK64) * 0xBF58476D1CE4E5B9)
        ^ ((int(tick) & _MASK64) * 0x94D049BB133111EB)
    ) & _MASK64
    cids_u = np.asarray(cids, dtype=np.int64).astype(np.uint64)
    with np.errstate(over="ignore"):
        base = (np.uint64(base_sat) ^ (cids_u * _SM64_C4))[:, None]
        h1 = _splitmix64(base + _PROP_OFFSETS[None, :] * _SM64_C3)
        h2 = _splitmix64(h1 + _SM64_C4)
    u1 = ((h1 >> np.uint64(11)).astype(np.float64) + 1.0) * _INV_2_53
    u2 = (h2 >> np.uint64(11)).astype(np.float64) * _INV_2_53
    z = np.sqrt(-2.0 * np.log(u1)) * np.cos(_TWO_PI * u2)
    return (_PERCEPTION_NOISE_STD * z).astype(np.float32)


class MatterLayer(Layer):
    """World layer managing durable deposited cell matter and action multipliers."""

    name = "matter"

    def __init__(self, sim, decay_rate: float = 0.02):
        super().__init__(sim)
        self.decay_rate = float(decay_rate)
        self.C = int(self.sim.cfg.width * self.sim.cfg.height)
        self.cm_cid = np.full((self.C, 4), -1, dtype=np.int32)
        self.cm_qty = np.zeros((self.C, 4), dtype=np.float32)
        self.traffic = np.zeros(self.C, dtype=np.float32)
        self._called_in_sim_step = False
        self._hook_sim_step()

    def _hook_sim_step(self):
        if not hasattr(self.sim, "step"):
            return
        if getattr(self.sim, "_matter_hooked", False):
            return

        orig_step = self.sim.step

        def wrapped_step(*args, **kwargs):
            res = orig_step(*args, **kwargs)
            if not getattr(self, "_called_in_sim_step", False):
                self.after_step()
            self._called_in_sim_step = False
            return res

        self.sim.step = wrapped_step
        self.sim._matter_hooked = True

    def on_init(self):
        """Ensure cell store dimensions match world dimensions."""
        expected_c = int(self.sim.cfg.width * self.sim.cfg.height)
        if self.cm_cid.shape[0] != expected_c:
            self.C = expected_c
            self.cm_cid = np.full((self.C, 4), -1, dtype=np.int32)
            self.cm_qty = np.zeros((self.C, 4), dtype=np.float32)
        if self.traffic.shape[0] != expected_c:
            self.traffic = np.zeros(expected_c, dtype=np.float32)
        self._hook_sim_step()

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

    def _agent_id(self, i: int) -> int:
        """Return permanent agent ID for slot i (falls back to slot index if absent)."""
        a = getattr(self.sim, "a", None)
        if a is not None:
            names = getattr(getattr(a, "dtype", None), "names", None)
            if names is not None and "id" in names:
                return int(a["id"][i])
            if isinstance(a, dict) and "id" in a:
                return int(a["id"][i])
        return int(i)

    def get_believed_properties_batch(self, i: int, cids) -> np.ndarray:
        """Estimate property vectors (M, PROP_DIM) for compounds cids as believed by agent i.

        Uses knowledge K_PROP slots or sim L2; falls back to true properties with
        deterministic per-(seed, agent_id, tick, cid) noise.
        """
        cids_arr = np.asarray(cids, dtype=np.int64)
        m = int(cids_arr.shape[0])
        if m == 0:
            return np.zeros((0, PROP_DIM), dtype=np.float32)

        seed = int(getattr(getattr(self.sim, "cfg", None), "seed", 0))
        agent_id = self._agent_id(int(i))
        tick = int(getattr(self.sim, "tick", 0))
        noise_mat = _perception_noise_batch(seed, agent_id, tick, cids_arr)

        believed = np.zeros((m, PROP_DIM), dtype=np.float32)
        # 1. Fallback baseline: true properties with deterministic per-agent noise
        for idx, cid_val in enumerate(cids_arr):
            try:
                true_p = self.sim.chem.properties(int(cid_val))
                believed[idx] = np.maximum(0.0, true_p + noise_mat[idx])
            except Exception:
                believed[idx] = 0.0

        # 2. Sim L2 model if trained (only update properties where L2 was trained)
        try:
            if hasattr(self.sim.chem, "features") and "l2_w" in self.sim.a:
                w = self.sim.a["l2_w"][i]
                b = self.sim.a["l2_b"][i]
                active = np.any(np.abs(w) > 1e-4, axis=1)
                if np.any(active):
                    w_act = w[active]
                    b_act = b[active]
                    for idx, cid_val in enumerate(cids_arr):
                        feat = self.sim.chem.features(int(cid_val))
                        believed[idx, active] = np.maximum(0.0, w_act @ feat + b_act)
        except Exception:
            pass

        # 3. Knowledge K_PROP slots override / reinforce
        try:
            kinds = self.sim.a["m_kind"][i]
            subjs = self.sim.a["m_subj"][i]
            vals = self.sim.a["m_val"][i]
            confs = self.sim.a["m_conf"][i]

            k_mask = (kinds == K_PROP) & (confs > 0)
            if np.any(k_mask):
                k_slots = np.flatnonzero(k_mask)
                k_subjs = subjs[k_slots]
                for idx, cid_val in enumerate(cids_arr):
                    cid_int = int(cid_val)
                    matched = k_slots[k_subjs == cid_int]
                    for slot in matched:
                        p_idx = int(vals[slot, 0])
                        if 0 <= p_idx < PROP_DIM:
                            conf = float(confs[slot])
                            observed = float(vals[slot, 1])
                            believed[idx, p_idx] = (1.0 - conf) * believed[idx, p_idx] + conf * observed
        except Exception:
            pass

        return believed

    # --- believed properties and expected effect --------------------
    def get_believed_properties(self, i: int, cid: int) -> np.ndarray:
        """Estimate property vector for compound cid as believed by agent i.

        Uses knowledge K_PROP slots or sim L2; falls back to true properties with noise.
        """
        return self.get_believed_properties_batch(i, [int(cid)])[0]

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
        (b) Traffic tracking: decayed visit counts per cell.
        (c) Affordance step (independent of which action the sim chose):
            - Pickup: agent evaluates stored matter's believed value (exergy/nutrition
              and spoilage) vs cost (road loss in traffic + carry load). If value > cost,
              or deliberate A_HARVEST on untrafficked cell, picks up if space available.
            - Deposit: agent evaluates carried cargo utility as road (expected reduction
              in future movement cost for recent traffic revisit frequency + carry relief)
              minus value of keeping (believed exergy/nutrition and spoilage). Deposits with
              probability sigmoid(gain) when beneficial, or unconditionally for A_STORE.
        """
        self._called_in_sim_step = True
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

        # (b) Traffic tracking
        self.traffic *= 0.95
        alive = np.flatnonzero(self.sim.a["alive"])
        if len(alive) == 0:
            return

        ax = self.sim.a["x"][alive].astype(np.int32)
        ay = self.sim.a["y"][alive].astype(np.int32)
        acells = ay * w + ax
        np.add.at(self.traffic, acells, 1.0)

        # (c) Affordance step for alive agents
        actions = self.sim.a["last_action"][alive]
        for idx_k in range(len(alive)):
            i = int(alive[idx_k])
            cell = int(acells[idx_k])
            act = int(actions[idx_k])
            tr = float(self.traffic[cell])
            tr_factor = tr / 10.0

            # 1. Pickup evaluation
            c_mask = (self.cm_cid[cell] >= 0) & (self.cm_qty[cell] > 0)
            if np.any(c_mask):
                valid_slots = np.flatnonzero(c_mask)
                slot_cids = self.cm_cid[cell, valid_slots]
                b_props_all = self.get_believed_properties_batch(i, slot_cids)
                for s_idx, slot in enumerate(valid_slots):
                    cid = int(slot_cids[s_idx])
                    qty = float(self.cm_qty[cell, slot])
                    if cid < 0 or qty <= 0:
                        continue
                    b_props = b_props_all[s_idx]
                    b_energy = float(b_props[P_ENERGY_YIELD])
                    b_nutr = float(b_props[P_NUTRITION])
                    b_dens = float(b_props[P_DENSITY])
                    b_stab = float(b_props[P_STABILITY])
                    spoil = max(0.0, 1.0 - b_stab)

                    if b_energy > 0.05:
                        item_val = (b_energy * 2.0 + b_nutr) * min(qty, 8.0) * (1.0 - 0.5 * spoil)
                    else:
                        item_val = 0.05

                    carry_cost = 0.25 * float(np.log1p(min(qty, 8.0) * b_dens))
                    road_cost = 0.7 * tr_factor
                    total_cost = road_cost + carry_cost

                    if item_val > total_cost or (act == A_HARVEST and tr < 1.0):
                        take_qty = qty if act == A_HARVEST else min(qty, 8.0)
                        added = inv.add(self.sim.a, i, cid, take_qty)
                        if added > 0:
                            rem = qty - added
                            if rem <= 1e-9:
                                self.cm_qty[cell, slot] = 0.0
                                self.cm_cid[cell, slot] = -1
                            else:
                                self.cm_qty[cell, slot] = np.float32(rem)
                        if added < qty:
                            break

            # 2. Deposit evaluation
            cargo = inv.contents(self.sim.a, i)
            if not cargo:
                continue

            cell_cids = self.cm_cid[cell]
            cell_qtys = self.cm_qty[cell]
            has_slot = np.any((cell_cids < 0) | (cell_qtys <= 0))

            cand_cids = []
            cand_qtys = []
            for cid, qty in cargo.items():
                if qty <= 0:
                    continue
                if not ((cid in cell_cids) or has_slot):
                    continue
                cand_cids.append(cid)
                cand_qtys.append(qty)

            best_cid, best_qty, best_gain = None, 0.0, -999.0
            if cand_cids:
                b_props_all = self.get_believed_properties_batch(i, cand_cids)
                for idx_c, (cid, qty) in enumerate(zip(cand_cids, cand_qtys)):
                    b_props = b_props_all[idx_c]
                    b_energy = float(b_props[P_ENERGY_YIELD])
                    b_nutr = float(b_props[P_NUTRITION])
                    b_dens = float(b_props[P_DENSITY])
                    b_stab = float(b_props[P_STABILITY])
                    spoil = max(0.0, 1.0 - b_stab)

                    dep_qty = qty if act == A_STORE else min(qty, 8.0)

                    # Road potential evaluated with agent's believed properties
                    move_eff = matter_effects.effect(
                        b_props.reshape(1, PROP_DIM),
                        np.array([max(dep_qty, 2.0)], dtype=np.float32),
                        "move",
                    )["multiplier"]
                    road_reduction = max(0.0, 1.0 - move_eff)
                    expected_move_reduction = road_reduction * tr_factor
                    carry_reduction = 0.25 * float(np.log1p(dep_qty * b_dens))
                    benefit_reduction = expected_move_reduction + carry_reduction

                    if b_energy > 0.05:
                        keep_val = (b_energy * 2.0 + b_nutr) * dep_qty * (1.0 - 0.5 * spoil)
                    else:
                        keep_val = 0.1

                    gain = benefit_reduction - keep_val - 0.8
                    if gain > best_gain:
                        best_gain = gain
                        best_cid = cid
                        best_qty = dep_qty

            if best_cid is not None:
                prob = 1.0 / (1.0 + np.exp(-np.clip(best_gain, -20.0, 20.0)))
                if act == A_STORE or (best_gain > 0 and self.sim.rng.random() < prob):
                    removed = inv.remove(self.sim.a, i, best_cid, best_qty)
                    if removed > 0:
                        self.deposit(cell, best_cid, removed)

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
        - matter_traffic_mass_corr: Pearson correlation between cell traffic and deposited mass
        """
        has_deposit = np.any((self.cm_cid >= 0) & (self.cm_qty > 0), axis=1)
        cells_with_deposit = int(np.sum(has_deposit))
        deposited_mass = float(self.mass_total())

        if cells_with_deposit == 0:
            mean_move_mult = 1.0
            traffic_corr = 0.0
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

            cell_mass = np.zeros(self.C, dtype=np.float32)
            for c in indices:
                mask = (self.cm_cid[c] >= 0) & (self.cm_qty[c] > 0)
                cell_mass[c] = sum(
                    float(self.sim.chem.mass(int(cid))) * float(q)
                    for cid, q in zip(self.cm_cid[c][mask], self.cm_qty[c][mask])
                )
            if np.std(self.traffic) > 1e-6 and np.std(cell_mass) > 1e-6:
                traffic_corr = float(np.corrcoef(self.traffic, cell_mass)[0, 1])
                if not np.isfinite(traffic_corr):
                    traffic_corr = 0.0
            else:
                traffic_corr = 0.0

        return {
            "matter_cells_with_deposit": cells_with_deposit,
            "matter_deposited_mass": deposited_mass,
            "matter_mean_move_multiplier_on_deposits": mean_move_mult,
            "matter_traffic_mass_corr": traffic_corr,
        }

    def state_dict(self) -> dict:
        """Serialize state for checkpointing."""
        return {
            "cm_cid": self.cm_cid.copy(),
            "cm_qty": self.cm_qty.copy(),
            "decay_rate": self.decay_rate,
            "traffic": self.traffic.copy(),
        }

    def load_state_dict(self, d: dict):
        """Restore state from checkpoint dict."""
        if "cm_cid" in d:
            self.cm_cid = np.array(d["cm_cid"], dtype=np.int32).copy()
        if "cm_qty" in d:
            self.cm_qty = np.array(d["cm_qty"], dtype=np.float32).copy()
        if "decay_rate" in d:
            self.decay_rate = float(d["decay_rate"])
        if "traffic" in d:
            self.traffic = np.array(d["traffic"], dtype=np.float32).copy()
