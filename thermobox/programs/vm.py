"""Vectorised virtual machine interpreter for Thermobox program agents.

Adheres to the SHARED CONTRACT in prompts/t_prog.md:
- Program: np.int16 array shape [N, L, 4] = (op, a, b, c), L <= 32; unused tail = NOP (op 0).
- Registers: r[0..7] float32 per agent, program counter pc int32, loop counters bounded.
- Op codes: dict name -> code (OPS), reverse (OP_NAMES).
- Energy cost model: OP_COST table.
- Execution: each agent runs at most BUDGET (default 8) instructions per decision.
- World interface: vectorised sensor methods (sense_self, sense_cell, sense_neigh,
  sense_agent, sense_held); actuators are requested, never executed inside the VM.
"""
from __future__ import annotations

from typing import Any
import numpy as np

# Contract constants
MAX_PROGRAM_LEN = 32
DEFAULT_BUDGET = 8
NUM_REGISTERS = 8
HARD_LOOP_BOUND = 16

# Shared opcode mapping (Contract: 0..29)
OPS: dict[str, int] = {
    # Control
    "NOP": 0,
    "JMP": 1,
    "JZ": 2,
    "JNZ": 3,
    "LOOP": 4,
    "HALT": 5,
    # Arithmetic / Registers
    "SET": 6,
    "ADD": 7,
    "SUB": 8,
    "MUL": 9,
    "CMP_LT": 10,
    "CMP_GT": 11,
    "MOV": 12,
    # Sensors (write to register a)
    "SENSE_SELF": 13,
    "SENSE_CELL": 14,
    "SENSE_NEIGH": 15,
    "SENSE_AGENT": 16,
    "SENSE_HELD": 17,
    # Actuators (request action, world decides physical cost & outcome)
    "MOVE": 18,
    "MOVE_GRAD": 19,
    "TAKE": 20,
    "PUT": 21,
    "EAT": 22,
    "COMBINE": 23,
    "HEAT": 24,
    "GIVE": 25,
    "SEIZE": 26,
    "EMIT": 27,
    "IMITATE": 28,
    "REST": 29,
}

OP_NAMES: dict[int, str] = {v: k for k, v in OPS.items()}

CONTROL_OPS = {OPS["NOP"], OPS["JMP"], OPS["JZ"], OPS["JNZ"], OPS["LOOP"], OPS["HALT"]}
ARITH_OPS = {
    OPS["SET"],
    OPS["ADD"],
    OPS["SUB"],
    OPS["MUL"],
    OPS["CMP_LT"],
    OPS["CMP_GT"],
    OPS["MOV"],
}
SENSOR_OPS = {
    OPS["SENSE_SELF"],
    OPS["SENSE_CELL"],
    OPS["SENSE_NEIGH"],
    OPS["SENSE_AGENT"],
    OPS["SENSE_HELD"],
}
ACTUATOR_OPS = {
    OPS["MOVE"],
    OPS["MOVE_GRAD"],
    OPS["TAKE"],
    OPS["PUT"],
    OPS["EAT"],
    OPS["COMBINE"],
    OPS["HEAT"],
    OPS["GIVE"],
    OPS["SEIZE"],
    OPS["EMIT"],
    OPS["IMITATE"],
    OPS["REST"],
}

# Raw costs matching thermobox energy cost model
_RAW_COSTS: dict[int, float] = {
    OPS["NOP"]: 0.05,
    OPS["HALT"]: 0.05,
    OPS["JMP"]: 0.25,
    OPS["JZ"]: 0.30,
    OPS["JNZ"]: 0.30,
    OPS["LOOP"]: 0.60,
    OPS["SET"]: 0.20,
    OPS["ADD"]: 0.20,
    OPS["SUB"]: 0.20,
    OPS["MUL"]: 0.30,
    OPS["CMP_LT"]: 0.20,
    OPS["CMP_GT"]: 0.20,
    OPS["MOV"]: 0.15,
    OPS["SENSE_SELF"]: 0.50,
    OPS["SENSE_CELL"]: 0.70,
    OPS["SENSE_NEIGH"]: 0.70,
    OPS["SENSE_AGENT"]: 0.80,
    OPS["SENSE_HELD"]: 0.60,
    OPS["MOVE"]: 2.00,
    OPS["MOVE_GRAD"]: 2.50,
    OPS["TAKE"]: 1.20,
    OPS["PUT"]: 1.00,
    OPS["EAT"]: 1.50,
    OPS["COMBINE"]: 3.00,
    OPS["HEAT"]: 2.00,
    OPS["GIVE"]: 1.20,
    OPS["SEIZE"]: 3.00,
    OPS["EMIT"]: 1.00,
    OPS["IMITATE"]: 1.50,
    OPS["REST"]: 0.20,
}


class CostTable(np.ndarray):
    """Cost table supporting both numpy array vector indexing and dict-like name/code lookup."""

    def __new__(cls, input_array: Any):
        obj = np.asarray(input_array, dtype=np.float32).view(cls)
        return obj

    def __getitem__(self, key: Any) -> Any:
        if isinstance(key, str):
            if key in OPS:
                return float(super().__getitem__(OPS[key]))
            raise KeyError(f"Unknown op name: {key}")
        return super().__getitem__(key)

    def get(self, key: Any, default: Any = None) -> Any:
        try:
            return self[key]
        except Exception:
            return default

    def items(self):
        for code, name in OP_NAMES.items():
            yield name, float(self[code])

    def keys(self):
        return OPS.keys()

    def values(self):
        for code in range(len(self)):
            yield float(self[code])


_cost_list = [_RAW_COSTS[code] for code in range(len(OPS))]
OP_COST: CostTable = CostTable(_cost_list)


def run(
    programs: np.ndarray,
    regs: np.ndarray | None = None,
    pc: np.ndarray | None = None,
    world: Any = None,
    rows: np.ndarray | None = None,
    budget: int = DEFAULT_BUDGET,
) -> dict[str, np.ndarray]:
    """Execute vectorised programs across N agents for up to `budget` instructions.

    Parameters:
      programs: shape [N, L, 4] np.int16 array of (op, a, b, c).
      regs: shape [N, 8] float32 array of registers r[0..7] (defaults to zeros).
      pc: shape [N] int32 array of program counters (defaults to zeros).
      world: world object implementing sensor interface (or None).
      rows: shape [N] int32 array of row indices passed to world sensors (defaults to 0..N-1).
      budget: max instructions per decision (default 8).

    Returns dict containing:
      action_op: shape [N] np.int16 opcode of requested actuator or 0 (NOP/none).
      action_arg: shape [N, 3] np.int16 operands [a, b, c] of requested actuator.
      used: shape [N] np.int32 count of instructions executed.
      cost: shape [N] np.float32 total energy cost accumulated.
      regs: shape [N, 8] np.float32 updated registers.
      pc: shape [N] np.int32 updated program counters.
    """
    progs = np.asarray(programs, dtype=np.int16)
    if progs.ndim == 2:
        progs = progs[np.newaxis, ...]

    if progs.ndim != 3 or progs.shape[2] != 4:
        raise ValueError(f"programs must have shape [N, L, 4], got {progs.shape}")

    n, length, _ = progs.shape

    if regs is None:
        out_regs = np.zeros((n, NUM_REGISTERS), dtype=np.float32)
    else:
        out_regs = np.array(regs, dtype=np.float32, copy=True)
        if out_regs.ndim == 1:
            out_regs = out_regs[np.newaxis, :]
        if out_regs.shape != (n, NUM_REGISTERS):
            padded = np.zeros((n, NUM_REGISTERS), dtype=np.float32)
            valid_cols = min(NUM_REGISTERS, out_regs.shape[1])
            valid_rows = min(n, out_regs.shape[0])
            padded[:valid_rows, :valid_cols] = out_regs[:valid_rows, :valid_cols]
            out_regs = padded

    if pc is None:
        out_pc = np.zeros(n, dtype=np.int32)
    else:
        out_pc = np.array(pc, dtype=np.int32, copy=True)
        if out_pc.ndim == 0:
            out_pc = np.full(n, int(out_pc), dtype=np.int32)

    if rows is None:
        row_indices = np.arange(n, dtype=np.int32)
    else:
        row_indices = np.array(rows, dtype=np.int32, copy=True)
        if row_indices.ndim == 0:
            row_indices = np.full(n, int(row_indices), dtype=np.int32)

    action_op = np.zeros(n, dtype=np.int16)
    action_arg = np.zeros((n, 3), dtype=np.int16)
    used = np.zeros(n, dtype=np.int32)
    cost = np.zeros(n, dtype=np.float32)

    if length == 0 or budget <= 0 or n == 0:
        return {
            "action_op": action_op,
            "action_arg": action_arg,
            "used": used,
            "cost": cost,
            "regs": out_regs,
            "pc": out_pc,
        }

    # Ensure initial program counter is within bounds
    out_pc = np.mod(out_pc, length)
    halted = np.zeros(n, dtype=bool)

    num_ops = len(OP_COST)
    nop_code = OPS["NOP"]
    nop_cost = float(OP_COST[nop_code])

    for _ in range(budget):
        active_idx = np.flatnonzero(~halted)
        if active_idx.size == 0:
            break

        cur_pcs = out_pc[active_idx] % length
        insts = progs[active_idx, cur_pcs]
        ops = insts[:, 0]
        a_vals = insts[:, 1]
        b_vals = insts[:, 2]
        c_vals = insts[:, 3]

        # Invalid opcodes treated as NOP (guaranteed bounded execution)
        is_valid = (ops >= 0) & (ops < num_ops)
        eff_ops = np.where(is_valid, ops, nop_code)

        # Account instruction cost and usage
        cost[active_idx] += OP_COST[eff_ops]
        used[active_idx] += 1

        uops = np.unique(eff_ops)
        for uop in uops:
            m = eff_ops == uop
            sub = active_idx[m]
            sub_a = a_vals[m]
            sub_b = b_vals[m]
            sub_c = c_vals[m]
            sub_pc = cur_pcs[m]

            # -------------------------------------------------------------
            # Control Instructions
            # -------------------------------------------------------------
            if uop == OPS["NOP"]:
                out_pc[sub] = (sub_pc + 1) % length

            elif uop == OPS["JMP"]:
                out_pc[sub] = np.clip(sub_c, 0, length - 1)

            elif uop == OPS["JZ"]:
                reg_idx = sub_a % NUM_REGISTERS
                cond = out_regs[sub, reg_idx] == 0.0
                target = np.clip(sub_c, 0, length - 1)
                next_pc = (sub_pc + 1) % length
                out_pc[sub] = np.where(cond, target, next_pc)

            elif uop == OPS["JNZ"]:
                reg_idx = sub_a % NUM_REGISTERS
                cond = out_regs[sub, reg_idx] != 0.0
                target = np.clip(sub_c, 0, length - 1)
                next_pc = (sub_pc + 1) % length
                out_pc[sub] = np.where(cond, target, next_pc)

            elif uop == OPS["LOOP"]:
                reg_idx = sub_a % NUM_REGISTERS
                bound = np.clip(sub_b, 1, HARD_LOOP_BOUND)
                cur_cnt = out_regs[sub, reg_idx]
                should_loop = cur_cnt + 1.0 < bound
                target = np.clip(sub_c, 0, length - 1)
                next_pc = (sub_pc + 1) % length
                out_regs[sub, reg_idx] = np.where(should_loop, cur_cnt + 1.0, 0.0)
                out_pc[sub] = np.where(should_loop, target, next_pc)

            elif uop == OPS["HALT"]:
                out_pc[sub] = (sub_pc + 1) % length
                halted[sub] = True

            # -------------------------------------------------------------
            # Arithmetic & Register Instructions
            # -------------------------------------------------------------
            elif uop == OPS["SET"]:
                dst = sub_a % NUM_REGISTERS
                out_regs[sub, dst] = sub_b.astype(np.float32)
                out_pc[sub] = (sub_pc + 1) % length

            elif uop == OPS["ADD"]:
                dst = sub_a % NUM_REGISTERS
                s1 = sub_b % NUM_REGISTERS
                s2 = sub_c % NUM_REGISTERS
                out_regs[sub, dst] = out_regs[sub, s1] + out_regs[sub, s2]
                out_pc[sub] = (sub_pc + 1) % length

            elif uop == OPS["SUB"]:
                dst = sub_a % NUM_REGISTERS
                s1 = sub_b % NUM_REGISTERS
                s2 = sub_c % NUM_REGISTERS
                out_regs[sub, dst] = out_regs[sub, s1] - out_regs[sub, s2]
                out_pc[sub] = (sub_pc + 1) % length

            elif uop == OPS["MUL"]:
                dst = sub_a % NUM_REGISTERS
                s1 = sub_b % NUM_REGISTERS
                s2 = sub_c % NUM_REGISTERS
                prod = out_regs[sub, s1] * out_regs[sub, s2]
                out_regs[sub, dst] = np.nan_to_num(prod, nan=0.0, posinf=1e6, neginf=-1e6)
                out_pc[sub] = (sub_pc + 1) % length

            elif uop == OPS["CMP_LT"]:
                dst = sub_a % NUM_REGISTERS
                s1 = sub_b % NUM_REGISTERS
                s2 = sub_c % NUM_REGISTERS
                out_regs[sub, dst] = np.where(out_regs[sub, s1] < out_regs[sub, s2], 1.0, 0.0).astype(np.float32)
                out_pc[sub] = (sub_pc + 1) % length

            elif uop == OPS["CMP_GT"]:
                dst = sub_a % NUM_REGISTERS
                s1 = sub_b % NUM_REGISTERS
                s2 = sub_c % NUM_REGISTERS
                out_regs[sub, dst] = np.where(out_regs[sub, s1] > out_regs[sub, s2], 1.0, 0.0).astype(np.float32)
                out_pc[sub] = (sub_pc + 1) % length

            elif uop == OPS["MOV"]:
                dst = sub_a % NUM_REGISTERS
                src = sub_b % NUM_REGISTERS
                out_regs[sub, dst] = out_regs[sub, src]
                out_pc[sub] = (sub_pc + 1) % length

            # -------------------------------------------------------------
            # Sensor Instructions (write to register a)
            # -------------------------------------------------------------
            elif uop == OPS["SENSE_SELF"]:
                dst = sub_a % NUM_REGISTERS
                out_pc[sub] = (sub_pc + 1) % length
                if world is not None and hasattr(world, "sense_self"):
                    for w in np.unique(sub_b):
                        w_mask = sub_b == w
                        w_sub = sub[w_mask]
                        w_dst = dst[w_mask]
                        w_rows = row_indices[w_sub]
                        try:
                            res = np.asarray(world.sense_self(w_rows, int(w)), dtype=np.float32)
                            out_regs[w_sub, w_dst] = res
                        except Exception:
                            out_regs[w_sub, w_dst] = 0.0
                else:
                    out_regs[sub, dst] = 0.0

            elif uop == OPS["SENSE_CELL"]:
                dst = sub_a % NUM_REGISTERS
                out_pc[sub] = (sub_pc + 1) % length
                if world is not None and hasattr(world, "sense_cell"):
                    pairs = set(zip(sub_b.tolist(), sub_c.tolist()))
                    for elem, kind in pairs:
                        p_mask = (sub_b == elem) & (sub_c == kind)
                        p_sub = sub[p_mask]
                        p_dst = dst[p_mask]
                        p_rows = row_indices[p_sub]
                        try:
                            res = np.asarray(world.sense_cell(p_rows, int(elem), int(kind)), dtype=np.float32)
                            out_regs[p_sub, p_dst] = res
                        except Exception:
                            out_regs[p_sub, p_dst] = 0.0
                else:
                    out_regs[sub, dst] = 0.0

            elif uop == OPS["SENSE_NEIGH"]:
                dst = sub_a % NUM_REGISTERS
                out_pc[sub] = (sub_pc + 1) % length
                if world is not None and hasattr(world, "sense_neigh"):
                    pairs = set(zip(sub_b.tolist(), sub_c.tolist()))
                    for direction, quantity in pairs:
                        p_mask = (sub_b == direction) & (sub_c == quantity)
                        p_sub = sub[p_mask]
                        p_dst = dst[p_mask]
                        p_rows = row_indices[p_sub]
                        try:
                            res = np.asarray(world.sense_neigh(p_rows, int(direction), int(quantity)), dtype=np.float32)
                            out_regs[p_sub, p_dst] = res
                        except Exception:
                            out_regs[p_sub, p_dst] = 0.0
                else:
                    out_regs[sub, dst] = 0.0

            elif uop == OPS["SENSE_AGENT"]:
                dst = sub_a % NUM_REGISTERS
                out_pc[sub] = (sub_pc + 1) % length
                if world is not None and hasattr(world, "sense_agent"):
                    pairs = set(zip(sub_b.tolist(), sub_c.tolist()))
                    for which, quantity in pairs:
                        p_mask = (sub_b == which) & (sub_c == quantity)
                        p_sub = sub[p_mask]
                        p_dst = dst[p_mask]
                        p_rows = row_indices[p_sub]
                        try:
                            res = np.asarray(world.sense_agent(p_rows, int(which), int(quantity)), dtype=np.float32)
                            out_regs[p_sub, p_dst] = res
                        except Exception:
                            out_regs[p_sub, p_dst] = 0.0
                else:
                    out_regs[sub, dst] = 0.0

            elif uop == OPS["SENSE_HELD"]:
                dst = sub_a % NUM_REGISTERS
                out_pc[sub] = (sub_pc + 1) % length
                if world is not None and hasattr(world, "sense_held"):
                    pairs = set(zip(sub_b.tolist(), sub_c.tolist()))
                    for selector, prop in pairs:
                        p_mask = (sub_b == selector) & (sub_c == prop)
                        p_sub = sub[p_mask]
                        p_dst = dst[p_mask]
                        p_rows = row_indices[p_sub]
                        try:
                            res = np.asarray(world.sense_held(p_rows, int(selector), int(prop)), dtype=np.float32)
                            out_regs[p_sub, p_dst] = res
                        except Exception:
                            out_regs[p_sub, p_dst] = 0.0
                else:
                    out_regs[sub, dst] = 0.0

            # -------------------------------------------------------------
            # Actuator Instructions (request action, halt current decision)
            # -------------------------------------------------------------
            elif uop in ACTUATOR_OPS:
                action_op[sub] = uop
                action_arg[sub, 0] = sub_a
                action_arg[sub, 1] = sub_b
                action_arg[sub, 2] = sub_c
                out_pc[sub] = (sub_pc + 1) % length
                halted[sub] = True

            else:
                out_pc[sub] = (sub_pc + 1) % length

    return {
        "action_op": action_op,
        "action_arg": action_arg,
        "used": used,
        "cost": cost,
        "regs": out_regs,
        "pc": out_pc,
    }
