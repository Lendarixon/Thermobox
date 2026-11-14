"""Physical block-based action VM, evolution, imitation, and chemistry-consistent building.

Implements W8:
- Physical primitive blocks, each with an energy cost grounded in physics:
  - SENSE(prop, direction): sensory transduction cost
  - MOVE(dir): mechanical work = force * distance (scaled by MatterLayer/matter_effects)
  - TAKE(cid_or_target, mass): mechanical pickup work; transfers mass & thermal energy
  - RELEASE(cid, mass): deposits mass & thermal energy into cell MatterLayer
  - APPLY_HEAT(energy_per_mass): transfers energy from agent store to matter thermal energy (dE = m * c_p * dT)
  - COMBINE(cid_a, cid_b): chemical reaction via Chem.react, only if thermodynamics permits
  - EMIT(signal, price): broadcasts signal/motif to cellmates at energy cost
  - REMEMBER(slot, reg) / RECALL(slot, reg): working-memory read/write with storage cost
  - IF(cond_reg, cmp_mode, target_pc): conditional branch over sensations/body state
  - CALL(sub_id): subroutine call with storage overhead
  - EVAL(): portfolio energy calculation (choose_body) as a costly block (cost > 0)
  - CONSUME(cid_slot, mass): metabolic intake from inventory
  - OFFER(target_slot): barter proposal with cellmate
  - HALT(): end turn

- Chemistry-consistent building:
  - Deposited matter in a cell is tracked as (cid, qty, temperature, cohesion).
  - Thermal insulation / body heat loss is derived from Fourier's Law of Heat Conduction
    (J. B. J. Fourier, Theorie analytique de la chaleur, 1822):
      Q_dot = (T_body - T_env) / (R_0 + sum_k L_k / (k_th_k * A))
  - Shelter defense multiplier delegates to thermobox.matter_effects.effect(..., "defend").
  - Fire / combustion is ordinary exothermic oxidation in chem, continuing when
    reactants/oxidizer are present and T allows Arrhenius/barrier activation.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
from typing import Any

import numpy as np

from thermobox.contracts import (
    A_CONSUME,
    A_HARVEST,
    A_IDLE,
    A_MOVE,
    A_OFFER,
    G_METAB,
    G_SPEED,
    INV_SLOTS,
    PROP_DIM,
    P_DENSITY,
    P_ENERGY_YIELD,
    P_HARDNESS,
    P_NUTRITION,
    P_POWER,
    P_STABILITY,
    P_TOXICITY,
)
from thermobox import inventory as inv
from thermobox import matter_effects
from thermobox.physics.thermo import K_B


# ---------------- Physical Constants (Reduced Units) ----------------
# Reduced Boltzmann constant K_B = 1.0 imported from thermobox.physics.thermo.
# Dulong-Petit molar/molecular heat capacity scale: 3 * K_B per atom in reduced units.
_DULONG_PETIT_PER_ATOM: float = 3.0 * K_B
# Bare convective/radiative boundary heat transfer coefficient h_0 (reduced units).
_BARE_HEAT_TRANSFER_H0: float = 0.25
# Reference thermal conductivity scale k_0 for deposited matter (reduced units).
_MATTER_CONDUCTIVITY_K0: float = 0.5
# Sensory transduction cost fraction of base_metab (small positive physical cost).
_SENSE_COST_FRAC: float = 0.02
# Mechanical pickup/placement work per unit mass (fraction of base_metab).
_PICK_PLACE_WORK_PER_MASS: float = 0.02
# Working memory read/write & logic branch cost fraction of base_metab.
_MEM_COST_FRAC: float = 0.015
_LOGIC_COST_FRAC: float = 0.01
_CALL_COST_FRAC: float = 0.02
_SUB_STORAGE_COST_PER_INSTR: float = 0.005
# Portfolio evaluation (EVAL) cognitive energy cost fraction of base_metab (> 0).
_EVAL_COST_FRAC: float = 0.25
# Minimum broadcast EMIT cost fraction of base_metab.
_EMIT_MIN_COST_FRAC: float = 0.05
# Imitation copy cost fraction of base_metab.
_IMITATE_COST_FRAC: float = 0.10


# ---------------- Block Opcode Table ----------------
MAX_BLOCK_PROGRAM_LEN: int = 32
MAX_SUBROUTINES: int = 8
MAX_SUB_LEN: int = 8
NUM_REGS: int = 8
NUM_MEM_SLOTS: int = 4
DEFAULT_STEP_BUDGET: int = 16

B_OPS: dict[str, int] = {
    "NOP": 0,
    "SENSE": 1,
    "MOVE": 2,
    "TAKE": 3,
    "RELEASE": 4,
    "APPLY_HEAT": 5,
    "COMBINE": 6,
    "EMIT": 7,
    "REMEMBER": 8,
    "RECALL": 9,
    "IF": 10,
    "CALL": 11,
    "EVAL": 12,
    "CONSUME": 13,
    "OFFER": 14,
    "HALT": 15,
}
B_OP_NAMES: dict[int, str] = {v: k for k, v in B_OPS.items()}
N_B_OPS: int = len(B_OPS)

# SENSE property selectors
SENSE_ENERGY: int = 0
SENSE_HEALTH: int = 1
SENSE_TEMP: int = 2
SENSE_CARRIED_MASS: int = 3
SENSE_CELL_BIO: int = 4
SENSE_CELL_WASTE: int = 5
SENSE_CELL_MATTER_MASS: int = 6
SENSE_CELL_MATTER_TEMP: int = 7
SENSE_NEIGH_AGENTS: int = 8
SENSE_SIGNAL: int = 9
N_SENSE_PROPS: int = 10

# Directions: 0=here, 1=(1,0), 2=(-1,0), 3=(0,1), 4=(0,-1)
DIRS: tuple[tuple[int, int], ...] = ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1))


def compound_heat_capacity(chem: Any, cid: int) -> float:
    """Molecular heat capacity C_p in reduced units via Dulong-Petit (3 * K_B * n_atoms)."""
    atoms, _ = chem.graph(int(cid))
    return float(max(1, len(atoms)) * _DULONG_PETIT_PER_ATOM)


def block_energy_cost(
    op: int,
    a: int = 0,
    b: int = 0,
    c: int = 0,
    *,
    base_metab: float = 1.0,
    mass: float = 1.0,
    move_mult: float = 1.0,
) -> float:
    """Physical energy cost of executing a single block instruction.

    All costs are >= 0 and derived from physical work / metabolic scaling:
    - SENSE: _SENSE_COST_FRAC * base_metab
    - MOVE: 0.1 * base_metab * move_mult (force * displacement)
    - TAKE / RELEASE: _PICK_PLACE_WORK_PER_MASS * base_metab * max(0, mass)
    - APPLY_HEAT: max(0, energy_per_mass) * max(0, mass) (computed dynamically; nominal here)
    - COMBINE: 0.05 * base_metab (activation/handling work; reaction dH/barrier paid in chem.react)
    - EMIT: max(_EMIT_MIN_COST_FRAC * base_metab, 0.01 * max(0, b) * base_metab)
    - REMEMBER / RECALL: _MEM_COST_FRAC * base_metab
    - IF: _LOGIC_COST_FRAC * base_metab
    - CALL: _CALL_COST_FRAC * base_metab
    - EVAL: _EVAL_COST_FRAC * base_metab (strictly > 0)
    - CONSUME / OFFER: _LOGIC_COST_FRAC * base_metab
    - NOP / HALT: 0.0
    """
    bm = float(max(1e-6, base_metab))
    if op == B_OPS["NOP"] or op == B_OPS["HALT"]:
        return 0.0
    if op == B_OPS["SENSE"]:
        return _SENSE_COST_FRAC * bm
    if op == B_OPS["MOVE"]:
        return 0.1 * bm * float(max(0.0, move_mult))
    if op == B_OPS["TAKE"] or op == B_OPS["RELEASE"]:
        return _PICK_PLACE_WORK_PER_MASS * bm * float(max(0.0, mass))
    if op == B_OPS["APPLY_HEAT"]:
        e_per_m = max(0.0, float(b) * 0.1)
        return e_per_m * float(max(0.0, mass))
    if op == B_OPS["COMBINE"]:
        return 0.05 * bm
    if op == B_OPS["EMIT"]:
        return max(_EMIT_MIN_COST_FRAC * bm, 0.01 * max(0.0, float(b)) * bm)
    if op == B_OPS["REMEMBER"] or op == B_OPS["RECALL"]:
        return _MEM_COST_FRAC * bm
    if op == B_OPS["IF"]:
        return _LOGIC_COST_FRAC * bm
    if op == B_OPS["CALL"]:
        return _CALL_COST_FRAC * bm
    if op == B_OPS["EVAL"]:
        return _EVAL_COST_FRAC * bm
    if op == B_OPS["CONSUME"] or op == B_OPS["OFFER"]:
        return _LOGIC_COST_FRAC * bm
    return 0.0


# ---------------- Chemistry-Consistent Building & Fourier Law ----------------

def fourier_heat_loss(
    body_temp: float,
    env_temp: float,
    surface_area: float,
    deposit_props: np.ndarray | None,
    deposit_qtys: np.ndarray | None,
    deposit_masses: np.ndarray | None = None,
    deposit_cohesion: np.ndarray | None = None,
) -> float:
    """Compute heat flux Q_dot from body to environment via Fourier's Law of Heat Conduction.

    Source: J. B. J. Fourier, *Theorie analytique de la chaleur* (1822):
        Q_dot = (T_body - T_env) / R_eff

    where total thermal resistance R_eff = R_0 + R_matter:
    - R_0 = 1 / (h_0 * A): bare convective/radiative boundary resistance.
    - R_matter = sum_k L_k / (k_th_k * A): series thermal resistance of deposited matter.
      - Thickness L_k = m_k / (rho_k * A), where rho_k = max(P_DENSITY, 0.05).
      - Thermal conductivity k_th_k = k_0 * (0.2 + 0.8 * rho_k) * (1 - 0.5 * s_k * (1 - rho_k))
        boosted slightly by structural cohesion if present.
    Positive Q_dot means heat flows out of the body (cooling when T_body > T_env).
    """
    A = max(float(surface_area), 1e-4)
    r_0 = 1.0 / (_BARE_HEAT_TRANSFER_H0 * A)
    r_matter = 0.0

    if deposit_props is not None and deposit_qtys is not None:
        props = np.asarray(deposit_props, dtype=np.float64)
        qtys = np.asarray(deposit_qtys, dtype=np.float64)
        if props.ndim == 1 and props.size == PROP_DIM:
            props = props.reshape(1, PROP_DIM)
        if qtys.ndim == 0:
            qtys = qtys.reshape(1)
        k_n = min(props.shape[0], qtys.shape[0])
        for k in range(k_n):
            q = float(qtys[k])
            if q <= 0.0:
                continue
            rho = max(float(props[k, P_DENSITY]), 0.05)
            stab = float(np.clip(props[k, P_STABILITY], 0.0, 1.0))
            m_k = float(deposit_masses[k]) if deposit_masses is not None else q
            thickness = m_k / (rho * A)
            k_th = _MATTER_CONDUCTIVITY_K0 * (0.2 + 0.8 * rho) * (1.0 - 0.5 * stab * (1.0 - rho))
            if deposit_cohesion is not None:
                coh = float(np.clip(deposit_cohesion[k], 0.0, 1.0))
                k_th *= (1.0 - 0.25 * coh)
            k_th = max(k_th, 1e-4)
            r_matter += thickness / (k_th * A)

    r_eff = r_0 + r_matter
    return float((float(body_temp) - float(env_temp)) / r_eff)


def shelter_defense_multiplier(
    deposit_props: np.ndarray | None,
    deposit_qtys: np.ndarray | None,
) -> float:
    """Protection/defense multiplier from deposited cell matter via matter_effects."""
    if deposit_props is None or deposit_qtys is None:
        return 1.0
    p_arr = np.asarray(deposit_props, dtype=np.float32)
    q_arr = np.asarray(deposit_qtys, dtype=np.float32)
    if p_arr.size == 0 or q_arr.size == 0 or float(np.sum(np.maximum(q_arr, 0.0))) <= 0.0:
        return 1.0
    return float(matter_effects.effect(p_arr, q_arr, "defend")["multiplier"])


class MatterDepositState:
    """Tracks (cid, qty, temperature, cohesion) per cell deposit & carried thermal state.

    Bridges to MatterLayer when present so cm_cid and cm_qty stay synchronized.
    """

    def __init__(self, n_cells: int, n_agents: int, matter_layer: Any = None, ambient_temp: float = 1.0):
        self.C = int(n_cells)
        self.N = int(n_agents)
        self.matter_layer = matter_layer
        self.ambient_temp = float(ambient_temp)
        if matter_layer is not None:
            self.cm_cid = matter_layer.cm_cid
            self.cm_qty = matter_layer.cm_qty
        else:
            self.cm_cid = np.full((self.C, 4), -1, dtype=np.int32)
            self.cm_qty = np.zeros((self.C, 4), dtype=np.float32)
        self.cm_temp = np.full((self.C, 4), self.ambient_temp, dtype=np.float32)
        self.cm_cohesion = np.zeros((self.C, 4), dtype=np.float32)
        self.cell_temp = np.full(self.C, self.ambient_temp, dtype=np.float32)
        self.inv_temp = np.full((self.N, INV_SLOTS), self.ambient_temp, dtype=np.float32)
        self.cell_signal = np.zeros(self.C, dtype=np.int64)
        self.cell_signal_motif: dict[int, np.ndarray] = {}
        self.cell_signal_sender: dict[int, int] = {}

    def ensure_agent_capacity(self, n_agents: int) -> None:
        if n_agents > self.inv_temp.shape[0]:
            extra = n_agents - self.inv_temp.shape[0]
            pad = np.full((extra, INV_SLOTS), self.ambient_temp, dtype=np.float32)
            self.inv_temp = np.vstack([self.inv_temp, pad])
            self.N = n_agents

    def deposit(self, cell: int, cid: int, qty: float, temp: float, chem: Any) -> float:
        """Deposit qty of cid at temperature `temp` into cell; conserves mass & thermal energy."""
        if qty <= 0.0:
            return 0.0
        cell = int(cell)
        cid = int(cid)
        qty = float(qty)
        temp = float(temp)
        props = chem.properties(cid)
        coh_new = float(np.clip(0.5 * (props[P_HARDNESS] + props[P_STABILITY]), 0.0, 1.0))

        for s in range(4):
            if self.cm_cid[cell, s] == cid:
                old_q = float(self.cm_qty[cell, s])
                old_t = float(self.cm_temp[cell, s])
                new_q = old_q + qty
                if new_q > 0.0:
                    self.cm_temp[cell, s] = np.float32((old_q * old_t + qty * temp) / new_q)
                    self.cm_cohesion[cell, s] = np.float32(
                        (old_q * float(self.cm_cohesion[cell, s]) + qty * coh_new) / new_q
                    )
                self.cm_qty[cell, s] = np.float32(new_q)
                return qty

        for s in range(4):
            if self.cm_cid[cell, s] < 0 or self.cm_qty[cell, s] <= 0.0:
                self.cm_cid[cell, s] = cid
                self.cm_qty[cell, s] = np.float32(qty)
                self.cm_temp[cell, s] = np.float32(temp)
                self.cm_cohesion[cell, s] = np.float32(coh_new)
                return qty

        return 0.0

    def pickup(self, cell: int, cid: int, qty: float) -> tuple[float, float]:
        """Remove up to qty of cid from cell; returns (taken_qty, temp_of_taken)."""
        if qty <= 0.0:
            return 0.0, float(self.cell_temp[int(cell)])
        cell = int(cell)
        cid = int(cid)
        qty = float(qty)
        for s in range(4):
            if self.cm_cid[cell, s] == cid and self.cm_qty[cell, s] > 0.0:
                current = float(self.cm_qty[cell, s])
                temp = float(self.cm_temp[cell, s])
                taken = min(qty, current)
                rem = current - taken
                if rem <= 1e-9:
                    self.cm_qty[cell, s] = 0.0
                    self.cm_cid[cell, s] = -1
                    self.cm_temp[cell, s] = np.float32(self.cell_temp[cell])
                    self.cm_cohesion[cell, s] = 0.0
                else:
                    self.cm_qty[cell, s] = np.float32(rem)
                return taken, temp
        return 0.0, float(self.cell_temp[cell])

    def cell_total_mass(self, cell: int, chem: Any) -> float:
        cell = int(cell)
        tot = 0.0
        for s in range(4):
            c = int(self.cm_cid[cell, s])
            q = float(self.cm_qty[cell, s])
            if c >= 0 and q > 0.0:
                tot += float(chem.mass(c)) * q
        return tot

    def cell_mean_temp(self, cell: int) -> float:
        cell = int(cell)
        mask = (self.cm_cid[cell] >= 0) & (self.cm_qty[cell] > 0.0)
        if not np.any(mask):
            return float(self.cell_temp[cell])
        qs = self.cm_qty[cell][mask]
        ts = self.cm_temp[cell][mask]
        return float(np.sum(qs * ts) / max(float(np.sum(qs)), 1e-9))

    def total_deposited_mass(self, chem: Any) -> float:
        mask = (self.cm_cid >= 0) & (self.cm_qty > 0.0)
        if not np.any(mask):
            return 0.0
        cids = self.cm_cid[mask]
        qtys = self.cm_qty[mask]
        uniq = np.unique(cids)
        masses = {int(c): float(chem.mass(int(c))) for c in uniq}
        return float(sum(masses[int(c)] * float(q) for c, q in zip(cids, qtys)))

    def cell_heat_loss(self, cell: int, body_temp: float, surface_area: float, chem: Any) -> float:
        """Heat loss of an agent at `cell` using Fourier's Law over deposited matter."""
        cell = int(cell)
        mask = (self.cm_cid[cell] >= 0) & (self.cm_qty[cell] > 0.0)
        if not np.any(mask):
            return fourier_heat_loss(body_temp, float(self.cell_temp[cell]), surface_area, None, None)
        cids = self.cm_cid[cell][mask]
        qtys = self.cm_qty[cell][mask]
        props = np.array([chem.properties(int(c)) for c in cids], dtype=np.float32)
        masses = np.array([chem.mass(int(c)) * float(q) for c, q in zip(cids, qtys)], dtype=np.float64)
        cohs = self.cm_cohesion[cell][mask]
        return fourier_heat_loss(
            body_temp,
            float(self.cell_temp[cell]),
            surface_area,
            props,
            qtys,
            deposit_masses=masses,
            deposit_cohesion=cohs,
        )

    def step_combustion_and_cooling(self, chem: Any, rng: np.random.Generator, cooling_rate: float = 0.02) -> int:
        """Advance exothermic reactions (fire/combustion) in cells with hot deposits, plus passive cooling.

        A reaction runs if:
        1. Cell has deposited compounds that form a valid exothermic reaction in `chem`.
        2. Temperature T >= activation proxy (barrier / (3 * K_B)) or Arrhenius rate_factor > 0.1.
        3. `chem.react` succeeds (strictly conserving mass & energy).
        Returns count of reactions fired.
        """
        fired = 0
        active_cells = np.flatnonzero(np.any((self.cm_cid >= 0) & (self.cm_qty > 0.0), axis=1))
        for cell in active_cells:
            cell = int(cell)
            mask = (self.cm_cid[cell] >= 0) & (self.cm_qty[cell] > 0.0)
            cids = [int(c) for c in self.cm_cid[cell][mask]]
            qtys = {int(c): float(q) for c, q in zip(self.cm_cid[cell][mask], self.cm_qty[cell][mask])}
            t_mean = self.cell_mean_temp(cell)
            if len(cids) >= 1 and t_mean > self.cell_temp[cell]:
                rxns = chem.candidate_reactions(cids, rng, join_trials=2, exchange=True)
                for rxn in rxns:
                    if rxn.dG >= 0.0:
                        continue
                    # Thermal activation energy check: thermal energy available ~ K_B * T * n_mols
                    if t_mean * K_B * 3.0 < rxn.barrier:
                        continue
                    if all(qtys.get(rc, 0.0) >= rq for rc, rq in rxn.consumes.items()):
                        e_in = float(rxn.barrier)
                        res = chem.react(qtys, rxn, e_in, T=t_mean)
                        if res.ok:
                            for rc, rq in rxn.consumes.items():
                                self.pickup(cell, rc, float(rq))
                            heat_total = float(res.heat) + float(res.released)
                            prod_cp = sum(
                                compound_heat_capacity(chem, pc) * float(pq)
                                for pc, pq in res.produced.items()
                            )
                            new_t = t_mean + heat_total / max(prod_cp, 1e-6)
                            for pc, pq in res.produced.items():
                                self.deposit(cell, pc, float(pq), new_t, chem)
                            fired += 1
                            break
            # Passive Newton cooling toward ambient cell_temp
            for s in range(4):
                if self.cm_cid[cell, s] >= 0 and self.cm_qty[cell, s] > 0.0:
                    dt = float(self.cell_temp[cell]) - float(self.cm_temp[cell, s])
                    self.cm_temp[cell, s] = np.float32(float(self.cm_temp[cell, s]) + cooling_rate * dt)
        return fired


# ---------------- Program Representation & Founder Programs ----------------

def make_block_program(instructions: list[tuple[int, int, int, int]], length: int = MAX_BLOCK_PROGRAM_LEN) -> np.ndarray:
    """Pack instruction tuples (op, a, b, c) into np.int16[length, 4] padded with NOP."""
    if length > MAX_BLOCK_PROGRAM_LEN:
        raise ValueError(f"Program length {length} exceeds {MAX_BLOCK_PROGRAM_LEN}")
    prog = np.zeros((length, 4), dtype=np.int16)
    n = min(len(instructions), length)
    if n > 0:
        prog[:n] = np.asarray(instructions[:n], dtype=np.int16)
    return prog


def program_hash(prog: np.ndarray) -> str:
    """Deterministic short SHA-256 hex digest of a block program."""
    arr = np.ascontiguousarray(prog, dtype=np.int16)
    return hashlib.sha256(arr.tobytes()).hexdigest()[:16]


def build_founder_programs() -> dict[str, np.ndarray]:
    """Build the 5 founder action programs + EVAL portfolio program in physical blocks.

    Founders correspond to the 5 body-mode actions:
    - idle (ждать)
    - consume (есть)
    - harvest (собирать)
    - move (идти)
    - offer (предлагать обмен)
    - eval_body (EVAL portfolio block + HALT)
    """
    O = B_OPS
    return {
        "idle": make_block_program([
            (O["SENSE"], 0, SENSE_ENERGY, 0),
            (O["HALT"], 0, 0, 0),
        ]),
        "consume": make_block_program([
            (O["SENSE"], 0, SENSE_ENERGY, 0),
            (O["CONSUME"], 0, 8, 0),
            (O["HALT"], 0, 0, 0),
        ]),
        "harvest": make_block_program([
            (O["SENSE"], 0, SENSE_CELL_BIO, 0),
            (O["IF"], 0, 0, 3),            # if cell_bio > 0 goto 3
            (O["MOVE"], 1, 0, 0),           # else move dir 1
            (O["TAKE"], 0, 4, 0),           # take bio/matter
            (O["HALT"], 0, 0, 0),
        ]),
        "move": make_block_program([
            (O["SENSE"], 0, SENSE_CELL_BIO, 1),
            (O["IF"], 0, 0, 3),            # if bio east > 0 goto 3
            (O["MOVE"], 3, 0, 0),           # else move south
            (O["MOVE"], 1, 0, 0),           # move east
            (O["HALT"], 0, 0, 0),
        ]),
        "offer": make_block_program([
            (O["SENSE"], 0, SENSE_NEIGH_AGENTS, 0),
            (O["IF"], 0, 0, 3),            # if neighbor present goto 3
            (O["MOVE"], 2, 0, 0),           # else move west
            (O["OFFER"], 0, 0, 0),
            (O["HALT"], 0, 0, 0),
        ]),
        "eval_body": make_block_program([
            (O["EVAL"], 0, 0, 0),
            (O["HALT"], 0, 0, 0),
        ]),
    }


# ---------------- Batch Block Interpreter ----------------

@dataclass
class BlockAgentState:
    """Per-agent state for the batch block VM (registers, memory, subroutines, signals)."""
    programs: np.ndarray                          # int16[N, L, 4]
    regs: np.ndarray                              # float32[N, 8]
    mem: np.ndarray                               # float32[N, 4]
    subroutines: np.ndarray                       # int16[N, MAX_SUBROUTINES, MAX_SUB_LEN, 4]
    sub_lens: np.ndarray                          # int16[N, MAX_SUBROUTINES]
    last_costs: np.ndarray                        # float32[N]
    total_eval_calls: int = 0
    total_release_calls: int = 0
    total_combine_calls: int = 0
    total_heat_calls: int = 0
    total_emit_calls: int = 0
    total_imitate_calls: int = 0

    @classmethod
    def create(cls, n_agents: int, default_program: np.ndarray | None = None) -> "BlockAgentState":
        progs = np.zeros((n_agents, MAX_BLOCK_PROGRAM_LEN, 4), dtype=np.int16)
        if default_program is not None:
            L = min(default_program.shape[0], MAX_BLOCK_PROGRAM_LEN)
            progs[:, :L, :] = default_program[:L]
        return cls(
            programs=progs,
            regs=np.zeros((n_agents, NUM_REGS), dtype=np.float32),
            mem=np.zeros((n_agents, NUM_MEM_SLOTS), dtype=np.float32),
            subroutines=np.zeros((n_agents, MAX_SUBROUTINES, MAX_SUB_LEN, 4), dtype=np.int16),
            sub_lens=np.zeros((n_agents, MAX_SUBROUTINES), dtype=np.int16),
            last_costs=np.zeros(n_agents, dtype=np.float32),
        )

    def ensure_capacity(self, n_agents: int, default_program: np.ndarray | None = None) -> None:
        cur = self.programs.shape[0]
        if n_agents <= cur:
            return
        extra = n_agents - cur
        new_p = np.zeros((extra, MAX_BLOCK_PROGRAM_LEN, 4), dtype=np.int16)
        if default_program is not None:
            L = min(default_program.shape[0], MAX_BLOCK_PROGRAM_LEN)
            new_p[:, :L, :] = default_program[:L]
        self.programs = np.concatenate([self.programs, new_p], axis=0)
        self.regs = np.vstack([self.regs, np.zeros((extra, NUM_REGS), dtype=np.float32)])
        self.mem = np.vstack([self.mem, np.zeros((extra, NUM_MEM_SLOTS), dtype=np.float32)])
        self.subroutines = np.concatenate(
            [self.subroutines, np.zeros((extra, MAX_SUBROUTINES, MAX_SUB_LEN, 4), dtype=np.int16)], axis=0
        )
        self.sub_lens = np.vstack([self.sub_lens, np.zeros((extra, MAX_SUBROUTINES), dtype=np.int16)])
        self.last_costs = np.concatenate([self.last_costs, np.zeros(extra, dtype=np.float32)])


class BlockVM:
    """Batch numpy interpreter for agent block programs with physical energy accounting."""

    def __init__(self, budget: int = DEFAULT_STEP_BUDGET):
        self.budget = int(max(1, budget))

    def _sense_batch(
        self,
        sim: Any,
        matter: MatterDepositState,
        idx: np.ndarray,
        prop_ids: np.ndarray,
        dir_ids: np.ndarray,
    ) -> np.ndarray:
        """Vectorized/batch sensory readout for active agents."""
        a = sim.a
        w, h = int(sim.cfg.width), int(sim.cfg.height)
        n = len(idx)
        out = np.zeros(n, dtype=np.float32)

        ax = a["x"][idx].astype(np.int32)
        ay = a["y"][idx].astype(np.int32)
        dx = np.array([DIRS[int(d) % len(DIRS)][0] for d in dir_ids], dtype=np.int32)
        dy = np.array([DIRS[int(d) % len(DIRS)][1] for d in dir_ids], dtype=np.int32)
        tx = np.clip(ax + dx, 0, w - 1)
        ty = np.clip(ay + dy, 0, h - 1)
        tcells = ty * w + tx

        for k in range(n):
            i = int(idx[k])
            p = int(prop_ids[k]) % N_SENSE_PROPS
            tc = int(tcells[k])
            if p == SENSE_ENERGY:
                out[k] = float(a["energy"][i])
            elif p == SENSE_HEALTH:
                out[k] = float(a["health"][i])
            elif p == SENSE_TEMP:
                out[k] = float(matter.cell_temp[tc])
            elif p == SENSE_CARRIED_MASS:
                cids = a["inv_cid"][i]
                qtys = a["inv_qty"][i]
                valid = (cids >= 0) & (qtys > 0.0)
                out[k] = float(sum(sim.chem.mass(int(c)) * float(q) for c, q in zip(cids[valid], qtys[valid])))
            elif p == SENSE_CELL_BIO:
                out[k] = float(np.sum(sim.eco.bio[tc])) if hasattr(sim.eco, "bio") else 0.0
            elif p == SENSE_CELL_WASTE:
                out[k] = float(np.sum(sim.eco.waste_qty[tc])) if hasattr(sim.eco, "waste_qty") else 0.0
            elif p == SENSE_CELL_MATTER_MASS:
                out[k] = float(matter.cell_total_mass(tc, sim.chem))
            elif p == SENSE_CELL_MATTER_TEMP:
                out[k] = float(matter.cell_mean_temp(tc))
            elif p == SENSE_NEIGH_AGENTS:
                here = a["alive"] & (a["x"] == int(ax[k])) & (a["y"] == int(ay[k]))
                out[k] = float(max(0, int(np.sum(here)) - 1))
            elif p == SENSE_SIGNAL:
                out[k] = float(matter.cell_signal[tc])
        return out

    def run_batch(
        self,
        sim: Any,
        state: BlockAgentState,
        matter: MatterDepositState,
        idx: np.ndarray,
        *,
        eval_fn: Any = None,
    ) -> dict[int, dict[str, Any]]:
        """Execute up to `self.budget` block instructions per agent in `idx` deterministically.

        Returns {agent_idx: action_dict} compatible with Sim.step().
        """
        idx = np.asarray(idx, dtype=np.int32)
        n = len(idx)
        actions: dict[int, dict[str, Any]] = {}
        if n == 0:
            return actions

        a = sim.a
        w, h = int(sim.cfg.width), int(sim.cfg.height)
        bm = float(sim.cfg.base_metab)

        pc = np.zeros(n, dtype=np.int32)
        halted = np.zeros(n, dtype=bool)
        in_sub = np.zeros(n, dtype=bool)
        sub_id = np.zeros(n, dtype=np.int32)
        sub_pc = np.zeros(n, dtype=np.int32)
        ret_pc = np.zeros(n, dtype=np.int32)
        planned: list[dict[str, Any] | None] = [None] * n
        step_cost = np.zeros(n, dtype=np.float32)

        # Charge subroutine storage overhead once per decision
        for k in range(n):
            i = int(idx[k])
            total_sub_instr = int(np.sum(state.sub_lens[i]))
            if total_sub_instr > 0:
                sc = total_sub_instr * _SUB_STORAGE_COST_PER_INSTR * bm
                paid = min(float(a["energy"][i]), sc)
                a["energy"][i] -= np.float32(paid)
                step_cost[k] += np.float32(paid)

        for _ in range(self.budget):
            active_k = np.flatnonzero(~halted)
            if active_k.size == 0:
                break

            # Fetch instructions for active agents
            ops = np.zeros(active_k.size, dtype=np.int16)
            args = np.zeros((active_k.size, 3), dtype=np.int16)
            for pos, k in enumerate(active_k):
                i = int(idx[k])
                if in_sub[k]:
                    sid = int(sub_id[k]) % MAX_SUBROUTINES
                    spc = int(sub_pc[k])
                    if spc >= int(state.sub_lens[i, sid]):
                        in_sub[k] = False
                        pc[k] = ret_pc[k]
                if not in_sub[k]:
                    p_cur = int(pc[k])
                    if p_cur < 0 or p_cur >= MAX_BLOCK_PROGRAM_LEN:
                        halted[k] = True
                        ops[pos] = B_OPS["HALT"]
                        continue
                    instr = state.programs[i, p_cur]
                else:
                    instr = state.subroutines[i, int(sub_id[k]) % MAX_SUBROUTINES, int(sub_pc[k])]
                ops[pos] = instr[0]
                args[pos] = instr[1:4]

            # Batch SENSE where applicable
            sense_mask = ops == B_OPS["SENSE"]
            if np.any(sense_mask):
                s_pos = np.flatnonzero(sense_mask)
                s_idx = idx[active_k[s_pos]]
                s_vals = self._sense_batch(sim, matter, s_idx, args[s_pos, 1], args[s_pos, 2])
                for sp, val in zip(s_pos, s_vals):
                    k = active_k[sp]
                    i = int(idx[k])
                    cost = block_energy_cost(B_OPS["SENSE"], base_metab=bm)
                    if float(a["energy"][i]) >= cost:
                        a["energy"][i] -= np.float32(cost)
                        step_cost[k] += np.float32(cost)
                        dst_reg = int(args[sp, 0]) % NUM_REGS
                        state.regs[i, dst_reg] = np.float32(val)
                    else:
                        halted[k] = True
                    if in_sub[k]:
                        sub_pc[k] += 1
                    else:
                        pc[k] += 1

            # Execute remaining instructions
            for pos, k in enumerate(active_k):
                if halted[k] or sense_mask[pos]:
                    continue
                i = int(idx[k])
                op = int(ops[pos])
                pa, pb, pc_arg = int(args[pos, 0]), int(args[pos, 1]), int(args[pos, 2])
                cell = int(a["y"][i]) * w + int(a["x"][i])

                if op == B_OPS["NOP"]:
                    if in_sub[k]:
                        sub_pc[k] += 1
                    else:
                        pc[k] += 1
                    continue

                if op == B_OPS["HALT"]:
                    halted[k] = True
                    continue

                if op == B_OPS["IF"]:
                    cost = block_energy_cost(op, base_metab=bm)
                    if float(a["energy"][i]) < cost:
                        halted[k] = True
                        continue
                    a["energy"][i] -= np.float32(cost)
                    step_cost[k] += np.float32(cost)
                    rval = float(state.regs[i, pa % NUM_REGS])
                    mode = pb % 4
                    cond = (
                        (mode == 0 and rval > 0.0)
                        or (mode == 1 and rval <= 0.0)
                        or (mode == 2 and rval > float(state.regs[i, 1]))
                        or (mode == 3 and rval < float(state.regs[i, 1]))
                    )
                    if cond and not in_sub[k]:
                        pc[k] = pc_arg % MAX_BLOCK_PROGRAM_LEN
                    else:
                        if in_sub[k]:
                            sub_pc[k] += 1
                        else:
                            pc[k] += 1
                    continue

                if op == B_OPS["REMEMBER"]:
                    cost = block_energy_cost(op, base_metab=bm)
                    if float(a["energy"][i]) < cost:
                        halted[k] = True
                        continue
                    a["energy"][i] -= np.float32(cost)
                    step_cost[k] += np.float32(cost)
                    state.mem[i, pa % NUM_MEM_SLOTS] = state.regs[i, pb % NUM_REGS]
                    if in_sub[k]:
                        sub_pc[k] += 1
                    else:
                        pc[k] += 1
                    continue

                if op == B_OPS["RECALL"]:
                    cost = block_energy_cost(op, base_metab=bm)
                    if float(a["energy"][i]) < cost:
                        halted[k] = True
                        continue
                    a["energy"][i] -= np.float32(cost)
                    step_cost[k] += np.float32(cost)
                    state.regs[i, pb % NUM_REGS] = state.mem[i, pa % NUM_MEM_SLOTS]
                    if in_sub[k]:
                        sub_pc[k] += 1
                    else:
                        pc[k] += 1
                    continue

                if op == B_OPS["CALL"]:
                    sid = pa % MAX_SUBROUTINES
                    if int(state.sub_lens[i, sid]) <= 0 or in_sub[k]:
                        pc[k] += 1
                        continue
                    cost = block_energy_cost(op, base_metab=bm)
                    if float(a["energy"][i]) < cost:
                        halted[k] = True
                        continue
                    a["energy"][i] -= np.float32(cost)
                    step_cost[k] += np.float32(cost)
                    in_sub[k] = True
                    sub_id[k] = sid
                    sub_pc[k] = 0
                    ret_pc[k] = pc[k] + 1
                    continue

                if op == B_OPS["EMIT"]:
                    cost = block_energy_cost(op, pa, pb, pc_arg, base_metab=bm)
                    if float(a["energy"][i]) < cost:
                        halted[k] = True
                        continue
                    a["energy"][i] -= np.float32(cost)
                    step_cost[k] += np.float32(cost)
                    sig = int(pa) if pa != 0 else 1
                    matter.cell_signal[cell] = sig
                    # Broadcast a motif slice from the agent's program
                    start = int(pb) % max(1, MAX_BLOCK_PROGRAM_LEN - 4)
                    matter.cell_signal_motif[cell] = state.programs[i, start : start + 4].copy()
                    matter.cell_signal_sender[cell] = i
                    state.total_emit_calls += 1
                    if in_sub[k]:
                        sub_pc[k] += 1
                    else:
                        pc[k] += 1
                    continue

                if op == B_OPS["EVAL"]:
                    cost = block_energy_cost(op, base_metab=bm)
                    if float(a["energy"][i]) < cost:
                        halted[k] = True
                        continue
                    a["energy"][i] -= np.float32(cost)
                    step_cost[k] += np.float32(cost)
                    state.total_eval_calls += 1
                    if eval_fn is not None:
                        res_dict = eval_fn(sim, np.array([i], dtype=np.int32))
                        planned[k] = res_dict.get(i, dict(act=A_IDLE))
                    if in_sub[k]:
                        sub_pc[k] += 1
                    else:
                        pc[k] += 1
                    continue

                if op == B_OPS["RELEASE"]:
                    # Deposit from inventory slot (or cid) into cell MatterLayer
                    cargo = inv.contents(a, i)
                    if cargo:
                        cids_held = sorted(cargo.keys())
                        cid = cids_held[pa % len(cids_held)]
                        req_q = max(0.1, float(abs(pb) if pb != 0 else 1.0))
                        qty = min(req_q, cargo[cid])
                        m_rel = qty * float(sim.chem.mass(cid))
                        cost = block_energy_cost(op, base_metab=bm, mass=m_rel)
                        if float(a["energy"][i]) >= cost and qty > 0.0:
                            a["energy"][i] -= np.float32(cost)
                            step_cost[k] += np.float32(cost)
                            # Find temperature of carried cid
                            slot_mask = a["inv_cid"][i] == cid
                            t_car = float(np.mean(matter.inv_temp[i][slot_mask])) if np.any(slot_mask) else float(matter.cell_temp[cell])
                            removed = inv.remove(a, i, cid, qty)
                            if removed > 0.0:
                                deposited = matter.deposit(cell, cid, removed, t_car, sim.chem)
                                if deposited < removed:
                                    # Return undeposited remainder to preserve mass strictly
                                    inv.add(a, i, cid, removed - deposited)
                                else:
                                    state.total_release_calls += 1
                    if in_sub[k]:
                        sub_pc[k] += 1
                    else:
                        pc[k] += 1
                    continue

                if op == B_OPS["APPLY_HEAT"]:
                    # Transfer thermal energy from agent store to deposited or carried matter
                    req_e_per_m = max(0.05, float(abs(pb) if pb != 0 else 1) * 0.1)
                    # Prefer deposited matter in cell; fallback to carried slot 0
                    c_mask = (matter.cm_cid[cell] >= 0) & (matter.cm_qty[cell] > 0.0)
                    if np.any(c_mask):
                        s0 = int(np.flatnonzero(c_mask)[0])
                        cid = int(matter.cm_cid[cell, s0])
                        qty = float(matter.cm_qty[cell, s0])
                        m_tot = qty * float(sim.chem.mass(cid))
                        dE = min(float(a["energy"][i]) * 0.5, req_e_per_m * m_tot)
                        if dE > 0.0:
                            cp = compound_heat_capacity(sim.chem, cid)
                            dT = dE / max(qty * cp, 1e-6)
                            a["energy"][i] -= np.float32(dE)
                            step_cost[k] += np.float32(dE)
                            matter.cm_temp[cell, s0] = np.float32(float(matter.cm_temp[cell, s0]) + dT)
                            state.total_heat_calls += 1
                    else:
                        for s in range(INV_SLOTS):
                            cid = int(a["inv_cid"][i, s])
                            qty = float(a["inv_qty"][i, s])
                            if cid >= 0 and qty > 0.0:
                                m_tot = qty * float(sim.chem.mass(cid))
                                dE = min(float(a["energy"][i]) * 0.5, req_e_per_m * m_tot)
                                if dE > 0.0:
                                    cp = compound_heat_capacity(sim.chem, cid)
                                    dT = dE / max(qty * cp, 1e-6)
                                    a["energy"][i] -= np.float32(dE)
                                    step_cost[k] += np.float32(dE)
                                    matter.inv_temp[i, s] = np.float32(float(matter.inv_temp[i, s]) + dT)
                                    state.total_heat_calls += 1
                                break
                    if in_sub[k]:
                        sub_pc[k] += 1
                    else:
                        pc[k] += 1
                    continue

                if op == B_OPS["COMBINE"]:
                    cost = block_energy_cost(op, base_metab=bm)
                    cargo = inv.contents(a, i)
                    if cargo and float(a["energy"][i]) >= cost:
                        cids = sorted(cargo.keys())
                        t_cell = float(matter.cell_temp[cell])
                        rxns = sim.chem.candidate_reactions(cids, sim.rng, join_trials=3, exchange=True)
                        for rxn in rxns:
                            if all(cargo.get(rc, 0.0) >= rq for rc, rq in rxn.consumes.items()):
                                e_in = min(float(a["energy"][i]) - cost, max(0.0, float(rxn.barrier) + max(0.0, float(rxn.dG))))
                                res = sim.chem.react(cargo, rxn, e_in, T=t_cell)
                                if res.ok:
                                    a["energy"][i] -= np.float32(cost + e_in)
                                    a["energy"][i] += np.float32(res.released)
                                    step_cost[k] += np.float32(cost + e_in)
                                    for rc, rq in rxn.consumes.items():
                                        inv.remove(a, i, rc, float(rq))
                                    for pc_id, pq in res.produced.items():
                                        inv.add(a, i, int(pc_id), float(pq))
                                    matter.cell_temp[cell] = np.float32(t_cell + float(res.heat) * 0.05)
                                    state.total_combine_calls += 1
                                    break
                    if in_sub[k]:
                        sub_pc[k] += 1
                    else:
                        pc[k] += 1
                    continue

                if op == B_OPS["TAKE"]:
                    # First try picking up from MatterDepositState (preserving temperature!)
                    c_mask = (matter.cm_cid[cell] >= 0) & (matter.cm_qty[cell] > 0.0)
                    if np.any(c_mask):
                        s0 = int(np.flatnonzero(c_mask)[0])
                        cid = int(matter.cm_cid[cell, s0])
                        req_q = max(0.1, float(abs(pb) if pb != 0 else 1.0))
                        m_req = min(req_q, float(matter.cm_qty[cell, s0])) * float(sim.chem.mass(cid))
                        cost = block_energy_cost(op, base_metab=bm, mass=m_req)
                        if float(a["energy"][i]) >= cost:
                            taken, t_taken = matter.pickup(cell, cid, req_q)
                            if taken > 0.0:
                                added = inv.add(a, i, cid, taken)
                                if added < taken:
                                    matter.deposit(cell, cid, taken - added, t_taken, sim.chem)
                                if added > 0.0:
                                    a["energy"][i] -= np.float32(cost)
                                    step_cost[k] += np.float32(cost)
                                    slot_mask = a["inv_cid"][i] == cid
                                    if np.any(slot_mask):
                                        matter.inv_temp[i, slot_mask] = np.float32(t_taken)
                        if in_sub[k]:
                            sub_pc[k] += 1
                        else:
                            pc[k] += 1
                        continue
                    # Otherwise emit A_HARVEST for Sim resolution
                    target = ("bio", 0) if (pa % 2 == 0) else ("elem", pa % sim.cfg.n_elements)
                    planned[k] = dict(act=A_HARVEST, target=target, qty=float(max(1, abs(pb))))
                    halted[k] = True
                    continue

                if op == B_OPS["MOVE"]:
                    d_idx = (pa % 4) + 1
                    dvec = DIRS[d_idx]
                    planned[k] = dict(act=A_MOVE, dir=dvec)
                    halted[k] = True
                    continue

                if op == B_OPS["CONSUME"]:
                    cargo = inv.contents(a, i)
                    if cargo:
                        cids_held = sorted(cargo.keys())
                        cid = cids_held[pa % len(cids_held)]
                        qty = min(cargo[cid], float(max(1, abs(pb))))
                        planned[k] = dict(act=A_CONSUME, cid=cid, qty=qty)
                    else:
                        planned[k] = dict(act=A_IDLE)
                    halted[k] = True
                    continue

                if op == B_OPS["OFFER"]:
                    planned[k] = dict(act=A_IDLE)
                    if eval_fn is not None:
                        res_dict = eval_fn(sim, np.array([i], dtype=np.int32))
                        cand = res_dict.get(i, dict(act=A_IDLE))
                        if cand.get("act") == A_OFFER:
                            planned[k] = cand
                    halted[k] = True
                    continue

        for k in range(n):
            i = int(idx[k])
            state.last_costs[i] = step_cost[k]
            actions[i] = planned[k] if planned[k] is not None else dict(act=A_IDLE)

        return actions


# ---------------- Evolution, Imitation, and Compression ----------------

def mutate_program(
    prog: np.ndarray,
    rng: np.random.Generator,
    *,
    p_insert: float = 0.25,
    p_delete: float = 0.25,
    p_replace: float = 0.50,
) -> np.ndarray:
    """Mutate a block program via insert, delete, or replace; deterministic from rng."""
    out = np.array(prog, dtype=np.int16, copy=True)
    L = out.shape[0]
    active = [idx for idx in range(L) if out[idx, 0] != B_OPS["NOP"]]
    if not active:
        active_len = 0
    else:
        active_len = active[-1] + 1

    r = float(rng.random())
    valid_ops = [v for k, v in B_OPS.items() if k != "NOP"]

    if r < p_insert and active_len < L:
        pos = int(rng.integers(0, active_len + 1))
        out[pos + 1 :] = out[pos:-1]
        op = int(valid_ops[int(rng.integers(len(valid_ops)))])
        out[pos] = [op, int(rng.integers(0, 8)), int(rng.integers(0, 8)), int(rng.integers(0, L))]
    elif r < p_insert + p_delete and active_len > 1:
        pos = int(rng.integers(0, active_len))
        out[pos:-1] = out[pos + 1 :]
        out[-1] = [B_OPS["NOP"], 0, 0, 0]
    else:
        pos = int(rng.integers(0, max(1, active_len)))
        op = int(valid_ops[int(rng.integers(len(valid_ops)))])
        out[pos] = [op, int(rng.integers(0, 8)), int(rng.integers(0, 8)), int(rng.integers(0, L))]
    return out


def crossover_programs(prog_a: np.ndarray, prog_b: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Single-point crossover between two parent block programs."""
    L = min(prog_a.shape[0], prog_b.shape[0])
    cut = int(rng.integers(1, max(2, L)))
    child = np.zeros_like(prog_a)
    child[:cut] = prog_a[:cut]
    child[cut:L] = prog_b[cut:L]
    return child


def imitate_neighbor_motif(
    sim: Any,
    state: BlockAgentState,
    matter: MatterDepositState,
    agent_idx: int,
    rng: np.random.Generator,
) -> bool:
    """Copy an emitted subroutine motif from the agent's cell into its subroutine table with energy cost."""
    w = int(sim.cfg.width)
    cell = int(sim.a["y"][agent_idx]) * w + int(sim.a["x"][agent_idx])
    motif = matter.cell_signal_motif.get(cell)
    sender = matter.cell_signal_sender.get(cell, -1)
    if motif is None or sender == agent_idx:
        return False
    cost = _IMITATE_COST_FRAC * float(sim.cfg.base_metab)
    if float(sim.a["energy"][agent_idx]) < cost:
        return False
    sim.a["energy"][agent_idx] -= np.float32(cost)

    # Place into an empty subroutine slot (or overwrite random slot)
    lens = state.sub_lens[agent_idx]
    empty = np.flatnonzero(lens == 0)
    sid = int(empty[0]) if empty.size > 0 else int(rng.integers(MAX_SUBROUTINES))
    mlen = min(len(motif), MAX_SUB_LEN)
    state.subroutines[agent_idx, sid, :, :] = 0
    state.subroutines[agent_idx, sid, :mlen, :] = motif[:mlen]
    state.sub_lens[agent_idx, sid] = np.int16(mlen)
    state.total_imitate_calls += 1
    return True


def compress_repeated_motifs(
    state: BlockAgentState,
    agent_idx: int,
    motif_len: int = 2,
) -> int | None:
    """Compress a repeated subsequence in agent's program into a subroutine + CALL(sub_id).

    Returns the allocated subroutine id if compression occurred, else None.
    """
    prog = state.programs[agent_idx]
    L = prog.shape[0]
    counts: dict[bytes, list[int]] = {}
    for s in range(L - motif_len + 1):
        sl = prog[s : s + motif_len]
        if np.all(sl[:, 0] == B_OPS["NOP"]) or np.any(sl[:, 0] == B_OPS["CALL"]):
            continue
        key = np.ascontiguousarray(sl, dtype=np.int16).tobytes()
        positions = counts.setdefault(key, [])
        if not positions or s >= positions[-1] + motif_len:
            positions.append(s)

    best_key, best_pos = None, []
    for key, pos_list in counts.items():
        if len(pos_list) >= 2 and len(pos_list) > len(best_pos):
            best_key, best_pos = key, pos_list
    if best_key is None:
        return None

    empty = np.flatnonzero(state.sub_lens[agent_idx] == 0)
    if empty.size == 0:
        return None
    sid = int(empty[0])
    motif_arr = np.frombuffer(best_key, dtype=np.int16).reshape(motif_len, 4)
    state.subroutines[agent_idx, sid, :motif_len] = motif_arr
    state.sub_lens[agent_idx, sid] = np.int16(motif_len)

    # Replace occurrences with CALL(sid) + NOPs
    for p in best_pos:
        prog[p] = [B_OPS["CALL"], sid, 0, 0]
        for j in range(1, motif_len):
            prog[p + j] = [B_OPS["NOP"], 0, 0, 0]
    return sid
