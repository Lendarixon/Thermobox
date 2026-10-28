"""Genetic programming evolution operators, validation, canonicalisation, and decompilation.

Operates on Thermobox programs (shape [L, 4] np.int16 arrays of (op, a, b, c)).
All operators are deterministic given a random number generator and preserve validity.
"""
from __future__ import annotations

import hashlib
import re
from typing import Any, Sequence

import numpy as np

MAX_PROGRAM_LEN = 32
MAX_LOOP_ITERS = 16
NUM_REGISTERS = 8

# Fallback op table matching the shared contract (prompts/t_prog.md)
FALLBACK_OPS: dict[str, int] = {
    # Control
    "NOP": 0,
    "JMP": 1,
    "JZ": 2,
    "JNZ": 3,
    "LOOP": 4,
    "HALT": 5,
    # Arithmetic & registers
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
    # Actuators (request action)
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

DEFAULT_OPS = FALLBACK_OPS
FALLBACK_OP_NAMES: dict[int, str] = {v: k for k, v in FALLBACK_OPS.items()}
DEFAULT_OP_NAMES = FALLBACK_OP_NAMES

# Which operands (1='a', 2='b', 3='c') are agent registers r[0..7] for each op
OP_REGISTER_ROLES: dict[str, tuple[int, ...]] = {
    "NOP": (),
    "JMP": (),
    "JZ": (1,),
    "JNZ": (1,),
    "LOOP": (1,),
    "HALT": (),
    "SET": (1,),
    "ADD": (1, 2, 3),
    "SUB": (1, 2, 3),
    "MUL": (1, 2, 3),
    "CMP_LT": (1, 2, 3),
    "CMP_GT": (1, 2, 3),
    "MOV": (1, 2),
    "SENSE_SELF": (1,),
    "SENSE_CELL": (1,),
    "SENSE_NEIGH": (1,),
    "SENSE_AGENT": (1,),
    "SENSE_HELD": (1,),
    "MOVE": (1,),
    "MOVE_GRAD": (),
    "TAKE": (),
    "PUT": (),
    "EAT": (),
    "COMBINE": (),
    "HEAT": (1,),
    "GIVE": (1,),
    "SEIZE": (),
    "EMIT": (1,),
    "IMITATE": (),
    "REST": (),
}

# Fallback instruction energy cost table for bloat control
FALLBACK_OP_COST: dict[int, float] = {
    FALLBACK_OPS["NOP"]: 0.05,
    FALLBACK_OPS["HALT"]: 0.05,
    FALLBACK_OPS["JMP"]: 0.25,
    FALLBACK_OPS["JZ"]: 0.3,
    FALLBACK_OPS["JNZ"]: 0.3,
    FALLBACK_OPS["LOOP"]: 0.6,
    FALLBACK_OPS["SET"]: 0.2,
    FALLBACK_OPS["ADD"]: 0.2,
    FALLBACK_OPS["SUB"]: 0.2,
    FALLBACK_OPS["MUL"]: 0.3,
    FALLBACK_OPS["CMP_LT"]: 0.2,
    FALLBACK_OPS["CMP_GT"]: 0.2,
    FALLBACK_OPS["MOV"]: 0.15,
    FALLBACK_OPS["SENSE_SELF"]: 0.5,
    FALLBACK_OPS["SENSE_CELL"]: 0.7,
    FALLBACK_OPS["SENSE_NEIGH"]: 0.7,
    FALLBACK_OPS["SENSE_AGENT"]: 0.8,
    FALLBACK_OPS["SENSE_HELD"]: 0.6,
    FALLBACK_OPS["MOVE"]: 2.0,
    FALLBACK_OPS["MOVE_GRAD"]: 2.5,
    FALLBACK_OPS["TAKE"]: 1.2,
    FALLBACK_OPS["PUT"]: 1.0,
    FALLBACK_OPS["EAT"]: 1.5,
    FALLBACK_OPS["COMBINE"]: 3.0,
    FALLBACK_OPS["HEAT"]: 2.0,
    FALLBACK_OPS["GIVE"]: 1.2,
    FALLBACK_OPS["SEIZE"]: 3.0,
    FALLBACK_OPS["EMIT"]: 1.0,
    FALLBACK_OPS["IMITATE"]: 1.5,
    FALLBACK_OPS["REST"]: 0.2,
}


def get_ops() -> dict[str, int]:
    """Retrieve OPS dictionary from vm.py, falling back to shared contract table."""
    try:
        from thermobox.programs import vm
        ops = getattr(vm, "OPS", None)
        if isinstance(ops, dict) and ops:
            return ops
    except Exception:
        pass
    return FALLBACK_OPS


def get_op_names() -> dict[int, str]:
    """Retrieve OP_NAMES dictionary from vm.py, falling back to shared contract table."""
    try:
        from thermobox.programs import vm
        op_names = getattr(vm, "OP_NAMES", None)
        if isinstance(op_names, dict) and op_names:
            return op_names
        ops = getattr(vm, "OPS", None)
        if isinstance(ops, dict) and ops:
            return {int(v): str(k) for k, v in ops.items()}
    except Exception:
        pass
    return FALLBACK_OP_NAMES


def get_op_cost() -> dict[int, float]:
    """Retrieve OP_COST dictionary from vm.py, falling back to default cost model."""
    try:
        from thermobox.programs import vm
        cost = getattr(vm, "OP_COST", None)
        if isinstance(cost, dict) and cost:
            return {int(k): float(v) for k, v in cost.items()}
        elif hasattr(cost, "__getitem__"):
            return {i: float(cost[i]) for i in range(len(cost))}
    except Exception:
        pass
    return FALLBACK_OP_COST


# ---------------------------------------------------------------------------
# RNG helpers
# ---------------------------------------------------------------------------

def _get_rng(rng: Any = None) -> np.random.Generator:
    if rng is None:
        return np.random.default_rng()
    if isinstance(rng, (int, np.integer)):
        return np.random.default_rng(int(rng))
    if isinstance(rng, np.random.Generator):
        return rng
    # If a legacy RandomState or object with randint/rand was passed, adapt or wrap
    return rng


def _rng_integers(rng: Any, low: int, high: int | None = None, size: int | tuple[int, ...] | None = None) -> Any:
    if high is None:
        low, high = 0, low
    if hasattr(rng, "integers"):
        return rng.integers(low, high, size=size)
    return rng.randint(low, high, size=size)


def _rng_random(rng: Any, size: int | tuple[int, ...] | None = None) -> Any:
    if hasattr(rng, "random"):
        return rng.random(size=size)
    if size is None:
        return rng.rand()
    if isinstance(size, int):
        return rng.rand(size)
    return rng.rand(*size)


def _rng_choice(rng: Any, a: Sequence[Any] | np.ndarray | int, size: int | None = None,
                replace: bool = True, p: Sequence[float] | None = None) -> Any:
    if hasattr(rng, "choice"):
        return rng.choice(a, size=size, replace=replace, p=p)
    return np.random.default_rng().choice(a, size=size, replace=replace, p=p)


# ---------------------------------------------------------------------------
# Validation and Repair
# ---------------------------------------------------------------------------

def validate(program: Any, max_length: int = MAX_PROGRAM_LEN) -> bool:
    """Check if program satisfies the Thermobox SHARED CONTRACT.

    A valid program is a 2D integer array of shape [L, 4] with L <= max_length (<= 32),
    all opcode integers defined, register indices in 0..7, jump/loop targets in 0..L-1,
    and loop bounds in 1..MAX_LOOP_ITERS.
    """
    if program is None:
        return False
    try:
        arr = np.asarray(program)
    except Exception:
        return False

    if arr.ndim != 2 or arr.shape[1] != 4:
        return False

    l_prog = arr.shape[0]
    if l_prog > max_length:
        return False
    if l_prog == 0:
        return True

    op_names = get_op_names()

    for i in range(l_prog):
        op = int(arr[i, 0])
        if op not in op_names:
            return False
        name = op_names[op]
        a, b, c = int(arr[i, 1]), int(arr[i, 2]), int(arr[i, 3])

        # Control instructions
        if name == "JMP":
            if not (0 <= c < l_prog):
                return False
        elif name in ("JZ", "JNZ"):
            if not (0 <= a < NUM_REGISTERS):
                return False
            if not (0 <= c < l_prog):
                return False
        elif name == "LOOP":
            if not (0 <= a < NUM_REGISTERS):
                return False
            if not (1 <= b <= MAX_LOOP_ITERS):
                return False
            if not (0 <= c < l_prog):
                return False
        else:
            # Check register positions
            for col in OP_REGISTER_ROLES.get(name, ()):
                reg_val = int(arr[i, col])
                if not (0 <= reg_val < NUM_REGISTERS):
                    return False

            # Sensor operand bounds
            if name == "SENSE_SELF":
                if not (0 <= b <= 4):
                    return False
            elif name == "SENSE_CELL":
                if not (0 <= c <= 2) or b < 0:
                    return False
            elif name == "SENSE_NEIGH":
                if not (0 <= b <= 3) or c < 0:
                    return False
            elif name == "SENSE_AGENT":
                if not (0 <= b <= 2) or not (0 <= c <= 3):
                    return False
            elif name in ("SENSE_HELD", "MOVE_GRAD"):
                if b < 0 or c < 0:
                    return False

    return True


def repair(program: Any, max_length: int = MAX_PROGRAM_LEN) -> np.ndarray:
    """Repair any program array or sequence into a strictly valid program.

    Clamps registers to 0..7, jump targets to 0..L-1, loop bounds to 1..MAX_LOOP_ITERS,
    replaces unknown opcodes with NOP, and slices length to max_length.
    """
    if program is None:
        return np.zeros((0, 4), dtype=np.int16)

    try:
        arr = np.asarray(program, dtype=np.int16)
    except Exception:
        return np.zeros((0, 4), dtype=np.int16)

    if arr.ndim == 1:
        if arr.shape[0] == 4:
            arr = arr.reshape(1, 4)
        else:
            return np.zeros((0, 4), dtype=np.int16)
    elif arr.ndim != 2 or arr.shape[1] != 4:
        return np.zeros((0, 4), dtype=np.int16)

    if arr.shape[0] > max_length:
        arr = arr[:max_length]

    l_prog = arr.shape[0]
    if l_prog == 0:
        return np.zeros((0, 4), dtype=np.int16)

    repaired = arr.copy()
    op_names = get_op_names()
    ops = get_ops()
    nop_code = ops.get("NOP", 0)

    for i in range(l_prog):
        op = int(repaired[i, 0])
        if op not in op_names:
            repaired[i] = [nop_code, 0, 0, 0]
            continue

        name = op_names[op]

        # Register clamping
        for col in OP_REGISTER_ROLES.get(name, ()):
            val = int(repaired[i, col])
            repaired[i, col] = np.int16(int(np.clip(val, 0, NUM_REGISTERS - 1)))

        # Control flow targets and loop bounds
        if name in ("JMP", "JZ", "JNZ", "LOOP"):
            target = int(repaired[i, 3])
            repaired[i, 3] = np.int16(int(np.clip(target, 0, max(0, l_prog - 1))))

        if name == "LOOP":
            bound = int(repaired[i, 2])
            repaired[i, 2] = np.int16(int(np.clip(bound, 1, MAX_LOOP_ITERS)))

        # Specific sensor clamping
        if name == "SENSE_SELF":
            repaired[i, 2] = np.int16(int(np.clip(repaired[i, 2], 0, 4)))
        elif name == "SENSE_CELL":
            repaired[i, 2] = np.int16(max(0, int(repaired[i, 2])))
            repaired[i, 3] = np.int16(int(np.clip(repaired[i, 3], 0, 2)))
        elif name == "SENSE_NEIGH":
            repaired[i, 2] = np.int16(int(np.clip(repaired[i, 2], 0, 3)))
            repaired[i, 3] = np.int16(max(0, int(repaired[i, 3])))
        elif name == "SENSE_AGENT":
            repaired[i, 2] = np.int16(int(np.clip(repaired[i, 2], 0, 2)))
            repaired[i, 3] = np.int16(int(np.clip(repaired[i, 3], 0, 3)))
        elif name in ("SENSE_HELD", "MOVE_GRAD"):
            repaired[i, 2] = np.int16(max(0, int(repaired[i, 2])))
            repaired[i, 3] = np.int16(max(0, int(repaired[i, 3])))

    return repaired


def validate_or_repair(program: Any, max_length: int = MAX_PROGRAM_LEN) -> np.ndarray:
    """Return program if already valid, otherwise repair and return a valid program."""
    if validate(program, max_length=max_length):
        return np.asarray(program, dtype=np.int16).copy()
    return repair(program, max_length=max_length)


# ---------------------------------------------------------------------------
# Canonical Form and Hash
# ---------------------------------------------------------------------------

def canonical(program: Any) -> np.ndarray:
    """Compute the canonical form of a program.

    Strips trailing dead NOP tail and normalises register identifiers by order of
    first appearance (mapping to r0, r1, ...), making programs with equivalent
    structure produce identical canonical forms.
    """
    prog = repair(program)
    l_prog = prog.shape[0]
    if l_prog == 0:
        return np.zeros((0, 4), dtype=np.int16)

    ops = get_ops()
    op_names = get_op_names()
    nop_code = ops.get("NOP", 0)

    # Strip unused trailing NOPs (dead tail)
    last = l_prog
    while last > 0 and int(prog[last - 1, 0]) == nop_code:
        last -= 1

    if last == 0:
        return np.zeros((0, 4), dtype=np.int16)

    can = prog[:last].copy()

    # Normalise register identifiers across register-bearing fields
    reg_map: dict[int, int] = {}
    for i in range(len(can)):
        op = int(can[i, 0])
        name = op_names.get(op, "NOP")
        for col in OP_REGISTER_ROLES.get(name, ()):
            r = int(can[i, col])
            if r not in reg_map:
                reg_map[r] = len(reg_map) % NUM_REGISTERS
            can[i, col] = np.int16(reg_map[r])

    # Re-clamp jump targets that may have pointed to stripped tail
    for i in range(len(can)):
        op = int(can[i, 0])
        name = op_names.get(op, "NOP")
        if name in ("JMP", "JZ", "JNZ", "LOOP"):
            can[i, 3] = np.int16(min(int(can[i, 3]), len(can) - 1))

    return can


def program_hash(program: Any) -> str:
    """Return a 16-hex-character deterministic hash of the program's canonical form.

    Guaranteed stable under NOP padding and dead tail variation.
    """
    can = canonical(program)
    return hashlib.sha256(can.tobytes()).hexdigest()[:16]


# ---------------------------------------------------------------------------
# Program Generation
# ---------------------------------------------------------------------------

def _random_instruction(op_name: str, op_code: int, length: int, rng: Any) -> list[int]:
    """Generate valid operands (a, b, c) for a given op_name."""
    max_target = max(1, length)

    if op_name in ("NOP", "HALT", "REST"):
        return [op_code, 0, 0, 0]

    if op_name == "JMP":
        target = int(_rng_integers(rng, 0, max_target))
        return [op_code, 0, 0, target]

    if op_name in ("JZ", "JNZ"):
        reg = int(_rng_integers(rng, 0, NUM_REGISTERS))
        target = int(_rng_integers(rng, 0, max_target))
        return [op_code, reg, 0, target]

    if op_name == "LOOP":
        reg = int(_rng_integers(rng, 0, NUM_REGISTERS))
        bound = int(_rng_integers(rng, 1, min(MAX_LOOP_ITERS, 8) + 1))
        target = int(_rng_integers(rng, 0, max_target))
        return [op_code, reg, bound, target]

    if op_name == "SET":
        reg = int(_rng_integers(rng, 0, NUM_REGISTERS))
        val = int(_rng_integers(rng, -32, 33))
        return [op_code, reg, val, 0]

    if op_name in ("ADD", "SUB", "MUL", "CMP_LT", "CMP_GT"):
        dst = int(_rng_integers(rng, 0, NUM_REGISTERS))
        src1 = int(_rng_integers(rng, 0, NUM_REGISTERS))
        src2 = int(_rng_integers(rng, 0, NUM_REGISTERS))
        return [op_code, dst, src1, src2]

    if op_name == "MOV":
        dst = int(_rng_integers(rng, 0, NUM_REGISTERS))
        src = int(_rng_integers(rng, 0, NUM_REGISTERS))
        return [op_code, dst, src, 0]

    if op_name == "SENSE_SELF":
        reg = int(_rng_integers(rng, 0, NUM_REGISTERS))
        which = int(_rng_integers(rng, 0, 5))
        return [op_code, reg, which, 0]

    if op_name == "SENSE_CELL":
        reg = int(_rng_integers(rng, 0, NUM_REGISTERS))
        elem = int(_rng_integers(rng, 0, 8))
        kind = int(_rng_integers(rng, 0, 3))
        return [op_code, reg, elem, kind]

    if op_name == "SENSE_NEIGH":
        reg = int(_rng_integers(rng, 0, NUM_REGISTERS))
        direction = int(_rng_integers(rng, 0, 4))
        qty = int(_rng_integers(rng, 0, 8))
        return [op_code, reg, direction, qty]

    if op_name == "SENSE_AGENT":
        reg = int(_rng_integers(rng, 0, NUM_REGISTERS))
        which = int(_rng_integers(rng, 0, 3))
        qty = int(_rng_integers(rng, 0, 4))
        return [op_code, reg, which, qty]

    if op_name == "SENSE_HELD":
        reg = int(_rng_integers(rng, 0, NUM_REGISTERS))
        slot = int(_rng_integers(rng, 0, 8))
        prop = int(_rng_integers(rng, 0, 8))
        return [op_code, reg, slot, prop]

    if op_name == "MOVE":
        dir_or_reg = int(_rng_integers(rng, 0, NUM_REGISTERS))
        return [op_code, dir_or_reg, 0, 0]

    if op_name == "MOVE_GRAD":
        qty = int(_rng_integers(rng, 0, 8))
        elem = int(_rng_integers(rng, 0, 8))
        return [op_code, 0, qty, elem]

    if op_name in ("TAKE", "PUT", "EAT", "SEIZE", "IMITATE"):
        sel = int(_rng_integers(rng, 0, 8))
        return [op_code, sel, 0, 0]

    if op_name == "COMBINE":
        sel1 = int(_rng_integers(rng, 0, 8))
        sel2 = int(_rng_integers(rng, 0, 8))
        return [op_code, sel1, sel2, 0]

    if op_name in ("HEAT", "GIVE", "EMIT"):
        reg = int(_rng_integers(rng, 0, NUM_REGISTERS))
        return [op_code, reg, 0, 0]

    return [op_code, 0, 0, 0]


def random_program(rng: Any = None, length: int = 8, op_weights: dict[str, float] | Sequence[float] | None = None,
                   pad_to: int | None = None, max_length: int = MAX_PROGRAM_LEN) -> np.ndarray:
    """Generate a valid random Thermobox program of given length.

    Args:
        rng: numpy RNG (default_rng, RandomState, integer seed, or None).
        length: number of generated instructions (bounded by max_length).
        op_weights: optional weights for opcode selection (dict name->weight or sequence).
        pad_to: optional total length to pad with NOPs up to pad_to (e.g. 32).
        max_length: upper bound on active instructions (default 32).
    """
    rng = _get_rng(rng)
    actual_length = int(np.clip(length, 0, max_length))
    if actual_length == 0:
        target_len = pad_to if pad_to is not None else 0
        return np.zeros((target_len, 4), dtype=np.int16)

    ops = get_ops()

    # Determine op candidate list and probabilities
    if op_weights is None:
        # Uniform choice across non-NOP instructions by default, with small NOP chance
        op_list = [k for k in ops.keys() if k != "NOP"]
        weights = np.ones(len(op_list), dtype=np.float64)
    elif isinstance(op_weights, dict):
        op_list = [k for k in op_weights.keys() if k in ops]
        weights = np.array([max(0.0, float(op_weights[k])) for k in op_list], dtype=np.float64)
    else:
        # Sequence of weights corresponding to op table
        op_list = list(ops.keys())[:len(op_weights)]
        weights = np.array([max(0.0, float(w)) for w in op_weights[:len(op_list)]], dtype=np.float64)

    total_w = np.sum(weights)
    if total_w <= 0:
        probs = np.ones(len(op_list)) / len(op_list)
    else:
        probs = weights / total_w

    instructions = []
    for _ in range(actual_length):
        chosen_name = _rng_choice(rng, op_list, p=probs)
        chosen_code = ops[chosen_name]
        inst = _random_instruction(chosen_name, chosen_code, actual_length, rng)
        instructions.append(inst)

    prog = np.array(instructions, dtype=np.int16)

    if pad_to is not None and pad_to > actual_length:
        total_len = min(pad_to, max_length)
        padded = np.zeros((total_len, 4), dtype=np.int16)
        nop_code = ops.get("NOP", 0)
        padded[:, 0] = nop_code
        padded[:actual_length] = prog
        prog = padded

    return repair(prog, max_length=max_length)


# ---------------------------------------------------------------------------
# Mutation Operators
# ---------------------------------------------------------------------------

def mutate_point_change(program: Any, rng: Any = None, rate: float = 0.05,
                        op_weights: dict[str, float] | None = None) -> np.ndarray:
    """Mutate program instructions in-place with per-instruction rate.

    Either replaces the instruction opcode or randomly modifies an operand.
    """
    rng = _get_rng(rng)
    prog = repair(program).copy()
    l_prog = len(prog)
    if l_prog == 0:
        return prog

    ops = get_ops()
    op_names = get_op_names()
    op_list = list(ops.keys())

    for i in range(l_prog):
        if _rng_random(rng) < rate:
            if _rng_random(rng) < 0.5:
                # Replace with new random instruction
                new_name = _rng_choice(rng, op_list)
                prog[i] = _random_instruction(new_name, ops[new_name], l_prog, rng)
            else:
                # Mutate an operand
                op_name = op_names.get(int(prog[i, 0]), "NOP")
                col = int(_rng_choice(rng, [1, 2, 3]))
                if col in OP_REGISTER_ROLES.get(op_name, ()):
                    prog[i, col] = np.int16(int(_rng_integers(rng, 0, NUM_REGISTERS)))
                elif op_name in ("JMP", "JZ", "JNZ", "LOOP") and col == 3:
                    prog[i, 3] = np.int16(int(_rng_integers(rng, 0, l_prog)))
                elif op_name == "LOOP" and col == 2:
                    prog[i, 2] = np.int16(int(_rng_integers(rng, 1, MAX_LOOP_ITERS + 1)))
                elif op_name == "SET" and col == 2:
                    prog[i, 2] = np.int16(int(prog[i, 2]) + int(_rng_choice(rng, [-2, -1, 1, 2])))
                else:
                    prog[i, col] = np.int16(max(0, int(prog[i, col]) + int(_rng_choice(rng, [-1, 1]))))

    return repair(prog)


# Alias
mutate_point = mutate_point_change


def mutate_insert(program: Any, rng: Any = None, rate: float = 0.05,
                  max_length: int = MAX_PROGRAM_LEN) -> np.ndarray:
    """Insert newly generated instructions with per-instruction rate."""
    rng = _get_rng(rng)
    prog = repair(program)
    l_prog = len(prog)
    if l_prog >= max_length:
        return prog.copy()

    ops = get_ops()
    op_list = list(ops.keys())
    rows = [prog[i].copy() for i in range(l_prog)]

    idx = 0
    while idx <= len(rows) and len(rows) < max_length:
        if _rng_random(rng) < rate:
            new_name = _rng_choice(rng, op_list)
            new_inst = np.array(_random_instruction(new_name, ops[new_name], len(rows) + 1, rng), dtype=np.int16)
            rows.insert(idx, new_inst)
            idx += 1  # Skip past newly inserted instruction
        idx += 1

    if not rows:
        return np.zeros((0, 4), dtype=np.int16)

    result = np.vstack(rows)[:max_length]
    return repair(result, max_length=max_length)


def mutate_delete(program: Any, rng: Any = None, rate: float = 0.05,
                  min_length: int = 1) -> np.ndarray:
    """Delete instructions with per-instruction rate, preserving at least min_length."""
    rng = _get_rng(rng)
    prog = repair(program)
    l_prog = len(prog)
    if l_prog <= min_length:
        return prog.copy()

    keep = []
    for i in range(l_prog):
        if _rng_random(rng) >= rate or (len(keep) + (l_prog - i - 1) < min_length):
            keep.append(i)

    if not keep:
        keep = [0]

    result = prog[keep].copy()
    return repair(result)


def mutate_duplicate_block(program: Any, rng: Any = None, rate: float = 0.05,
                           max_length: int = MAX_PROGRAM_LEN, block_size: int | None = None) -> np.ndarray:
    """Duplicate a block of instructions and insert elsewhere with per-instruction rate."""
    rng = _get_rng(rng)
    prog = repair(program)
    l_prog = len(prog)
    if l_prog == 0 or l_prog >= max_length:
        return prog.copy()

    # Trigger with rate per instruction
    trigger_prob = min(1.0, rate * l_prog)
    if _rng_random(rng) >= trigger_prob:
        return prog.copy()

    max_k = min(4, max_length - l_prog, l_prog)
    if max_k < 1:
        return prog.copy()

    k = block_size if block_size is not None else int(_rng_integers(rng, 1, max_k + 1))
    src = int(_rng_integers(rng, 0, l_prog - k + 1))
    block = prog[src:src + k].copy()

    dst = int(_rng_integers(rng, 0, l_prog + 1))
    result = np.vstack([prog[:dst], block, prog[dst:]])[:max_length]
    return repair(result, max_length=max_length)


def mutate_swap(program: Any, rng: Any = None, rate: float = 0.05) -> np.ndarray:
    """Swap two instructions with per-instruction rate."""
    rng = _get_rng(rng)
    prog = repair(program).copy()
    l_prog = len(prog)
    if l_prog < 2:
        return prog

    for i in range(l_prog):
        if _rng_random(rng) < rate:
            j = int(_rng_integers(rng, 0, l_prog))
            if i != j:
                prog[[i, j]] = prog[[j, i]]

    return repair(prog)


mutate_swap_instructions = mutate_swap


def mutate_tweak_constant(program: Any, rng: Any = None, rate: float = 0.05) -> np.ndarray:
    """Tweak constants (SET immediate, LOOP bounds, targets, registers) with per-instruction rate."""
    rng = _get_rng(rng)
    prog = repair(program).copy()
    l_prog = len(prog)
    if l_prog == 0:
        return prog

    op_names = get_op_names()

    for i in range(l_prog):
        if _rng_random(rng) < rate:
            op_name = op_names.get(int(prog[i, 0]), "NOP")
            delta = int(_rng_choice(rng, [-2, -1, 1, 2]))
            if op_name == "SET":
                prog[i, 2] = np.int16(int(prog[i, 2]) + delta)
            elif op_name == "LOOP":
                prog[i, 2] = np.int16(int(np.clip(int(prog[i, 2]) + delta, 1, MAX_LOOP_ITERS)))
                prog[i, 3] = np.int16(int(np.clip(int(prog[i, 3]) + delta, 0, l_prog - 1)))
            elif op_name in ("JMP", "JZ", "JNZ"):
                prog[i, 3] = np.int16(int(np.clip(int(prog[i, 3]) + delta, 0, l_prog - 1)))
            else:
                col = int(_rng_choice(rng, [1, 2, 3]))
                if col in OP_REGISTER_ROLES.get(op_name, ()):
                    prog[i, col] = np.int16((int(prog[i, col]) + delta) % NUM_REGISTERS)
                else:
                    prog[i, col] = np.int16(max(0, int(prog[i, col]) + delta))

    return repair(prog)


def mutate(program: Any, rng: Any = None, rate: float = 0.05,
           max_length: int = MAX_PROGRAM_LEN, min_length: int = 1) -> np.ndarray:
    """Master mutation function applying point, tweak, insert, delete, block dup, and swap."""
    rng = _get_rng(rng)
    prog = repair(program, max_length=max_length)

    # Apply tweak and point change with rate
    mut = mutate_point_change(prog, rng, rate=rate)
    mut = mutate_tweak_constant(mut, rng, rate=rate)

    # Structural mutations with probability scaled by rate
    if _rng_random(rng) < min(1.0, rate * 2.0):
        mut = mutate_swap(mut, rng, rate=rate)

    if _rng_random(rng) < min(1.0, rate * 1.5) and len(mut) < max_length:
        mut = mutate_insert(mut, rng, rate=rate, max_length=max_length)

    if _rng_random(rng) < min(1.0, rate * 1.5) and len(mut) > min_length:
        mut = mutate_delete(mut, rng, rate=rate, min_length=min_length)

    if _rng_random(rng) < min(1.0, rate * 1.2) and len(mut) < max_length:
        mut = mutate_duplicate_block(mut, rng, rate=rate, max_length=max_length)

    return repair(mut, max_length=max_length)


# ---------------------------------------------------------------------------
# Crossover Operator
# ---------------------------------------------------------------------------

def crossover(p1: Any, p2: Any, rng: Any = None, two_point: bool | None = None,
              max_length: int = MAX_PROGRAM_LEN, return_both: bool = False) -> np.ndarray | tuple[np.ndarray, np.ndarray]:
    """Crossover two parent programs at instruction boundaries.

    Supports one-point or two-point crossover. Returns a single child array
    by default (or a tuple of (child1, child2) if return_both=True).
    Guarantees child programs are valid and within max_length.
    """
    rng = _get_rng(rng)
    prog1 = repair(p1, max_length=max_length)
    prog2 = repair(p2, max_length=max_length)

    l1, l2 = len(prog1), len(prog2)
    if l1 == 0 and l2 == 0:
        empty = np.zeros((0, 4), dtype=np.int16)
        return (empty, empty) if return_both else empty
    if l1 == 0:
        return (prog2.copy(), prog2.copy()) if return_both else prog2.copy()
    if l2 == 0:
        return (prog1.copy(), prog1.copy()) if return_both else prog1.copy()

    use_two_point = two_point if two_point is not None else bool(_rng_random(rng) < 0.5)

    if not use_two_point or l1 < 2 or l2 < 2:
        # One-point crossover at instruction boundaries
        pt1 = int(_rng_integers(rng, 1, l1 + 1)) if l1 > 1 else 1
        pt2 = int(_rng_integers(rng, 0, l2)) if l2 > 1 else 0

        child1_rows = np.vstack([prog1[:pt1], prog2[pt2:]]) if (pt1 > 0 or (l2 - pt2) > 0) else prog1
        child2_rows = np.vstack([prog2[:pt2], prog1[pt1:]]) if (pt2 > 0 or (l1 - pt1) > 0) else prog2
    else:
        # Two-point crossover at instruction boundaries
        pts1 = sorted([int(_rng_integers(rng, 0, l1 + 1)), int(_rng_integers(rng, 0, l1 + 1))])
        pts2 = sorted([int(_rng_integers(rng, 0, l2 + 1)), int(_rng_integers(rng, 0, l2 + 1))])

        child1_parts = [prog1[:pts1[0]], prog2[pts2[0]:pts2[1]], prog1[pts1[1]:]]
        child2_parts = [prog2[:pts2[0]], prog1[pts1[0]:pts1[1]], prog2[pts2[1]:]]

        child1_valid = [p for p in child1_parts if len(p) > 0]
        child2_valid = [p for p in child2_parts if len(p) > 0]

        child1_rows = np.vstack(child1_valid) if child1_valid else prog1
        child2_rows = np.vstack(child2_valid) if child2_valid else prog2

    if len(child1_rows) > max_length:
        child1_rows = child1_rows[:max_length]
    if len(child2_rows) > max_length:
        child2_rows = child2_rows[:max_length]

    c1 = repair(child1_rows, max_length=max_length)
    c2 = repair(child2_rows, max_length=max_length)

    return (c1, c2) if return_both else c1


# ---------------------------------------------------------------------------
# Decompiler & Compiler (Scratch-like Blocks)
# ---------------------------------------------------------------------------

def _format_instruction(name: str, a: int, b: int, c: int) -> str:
    """Format single instruction into readable assembly string with clear operands."""
    if name in ("NOP", "HALT", "REST"):
        return name

    if name == "JMP":
        return f"JMP target={c}"

    if name in ("JZ", "JNZ"):
        return f"{name} r{a}, target={c}"

    if name == "LOOP":
        return f"LOOP r{a}, max={b}, target={c}"

    if name == "SET":
        return f"SET r{a}, {b}"

    if name in ("ADD", "SUB", "MUL", "CMP_LT", "CMP_GT"):
        return f"{name} r{a}, r{b}, r{c}"

    if name == "MOV":
        return f"MOV r{a}, r{b}"

    if name == "SENSE_SELF":
        return f"SENSE_SELF r{a}, which={b}"

    if name == "SENSE_CELL":
        return f"SENSE_CELL r{a}, elem={b}, kind={c}"

    if name == "SENSE_NEIGH":
        return f"SENSE_NEIGH r{a}, dir={b}, qty={c}"

    if name == "SENSE_AGENT":
        return f"SENSE_AGENT r{a}, who={b}, qty={c}"

    if name == "SENSE_HELD":
        return f"SENSE_HELD r{a}, slot={b}, prop={c}"

    if name == "MOVE":
        return f"MOVE {a}"

    if name == "MOVE_GRAD":
        return f"MOVE_GRAD qty={b}, elem={c}"

    if name in ("TAKE", "PUT", "EAT", "SEIZE", "IMITATE"):
        return f"{name} {a}"

    if name == "COMBINE":
        return f"COMBINE {a}, {b}"

    if name in ("HEAT", "GIVE", "EMIT"):
        return f"{name} r{a}"

    return f"{name} {a}, {b}, {c}"


def decompile(program: Any, line_numbers: bool = True, indent_spaces: int = 2) -> str:
    """Decompile a program into readable Scratch-like blocks with indentation for loops and ifs.

    Args:
        program: Thermobox program array shape [L, 4].
        line_numbers: whether to prefix lines with '00: ', '01: ' etc.
        indent_spaces: spaces per nesting level.
    """
    prog = repair(program)
    l_prog = len(prog)
    if l_prog == 0:
        return ""

    op_names = get_op_names()

    # Compute indentation nesting spans:
    # A JZ/JNZ with forward target c creates a block spanning (i + 1) to (c - 1)
    # A LOOP with target c creates a loop body
    indent_level = [0] * l_prog
    for i in range(l_prog):
        op = int(prog[i, 0])
        name = op_names.get(op, "NOP")
        c = int(prog[i, 3])
        if name in ("JZ", "JNZ") and c > i + 1:
            for k in range(i + 1, min(c, l_prog)):
                indent_level[k] += 1
        elif name == "LOOP":
            if c > i + 1:
                for k in range(i + 1, min(c, l_prog)):
                    indent_level[k] += 1
            elif c <= i:
                for k in range(c, i + 1):
                    indent_level[k] += 1
        elif name == "JMP" and c > i + 1:
            for k in range(i + 1, min(c, l_prog)):
                indent_level[k] += 1

    lines = []
    for i in range(l_prog):
        name = op_names.get(int(prog[i, 0]), "NOP")
        a, b, c = int(prog[i, 1]), int(prog[i, 2]), int(prog[i, 3])
        inst_text = _format_instruction(name, a, b, c)
        indent = " " * (min(indent_level[i], 4) * indent_spaces)

        if line_numbers:
            lines.append(f"{i:02d}: {indent}{inst_text}")
        else:
            lines.append(f"{indent}{inst_text}")

    return "\n".join(lines)


def compile(text: str) -> np.ndarray:
    """Compile / parse decompiled Scratch-like text back into a Thermobox program array.

    Roundtrip inverse of decompile(program).
    """
    if not text or not text.strip():
        return np.zeros((0, 4), dtype=np.int16)

    ops = get_ops()
    rows = []

    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue

        # Strip optional line number prefix e.g. "00: " or "0: "
        line = re.sub(r"^\d+:\s*", "", line).strip()
        if not line:
            continue

        # Split instruction name from rest of arguments
        parts = line.split(None, 1)
        op_name = parts[0].upper()
        arg_str = parts[1] if len(parts) > 1 else ""

        if op_name not in ops:
            continue
        op_code = ops[op_name]

        # Parse operands
        a, b, c = 0, 0, 0

        if op_name in ("NOP", "HALT", "REST"):
            pass
        elif op_name == "JMP":
            m = re.search(r"(?:target=)?(\d+)", arg_str)
            if m:
                c = int(m.group(1))
        elif op_name in ("JZ", "JNZ"):
            m = re.search(r"r(\d+)[,\s]+(?:target=)?(\d+)", arg_str)
            if m:
                a, c = int(m.group(1)), int(m.group(2))
        elif op_name == "LOOP":
            m = re.search(r"r(\d+)[,\s]+(?:max=)?(\d+)[,\s]+(?:target=)?(\d+)", arg_str)
            if m:
                a, b, c = int(m.group(1)), int(m.group(2)), int(m.group(3))
        elif op_name == "SET":
            m = re.search(r"r(\d+)[,\s]+(-?\d+)", arg_str)
            if m:
                a, b = int(m.group(1)), int(m.group(2))
        elif op_name in ("ADD", "SUB", "MUL", "CMP_LT", "CMP_GT"):
            m = re.search(r"r(\d+)[,\s]+r(\d+)[,\s]+r(\d+)", arg_str)
            if m:
                a, b, c = int(m.group(1)), int(m.group(2)), int(m.group(3))
        elif op_name == "MOV":
            m = re.search(r"r(\d+)[,\s]+r(\d+)", arg_str)
            if m:
                a, b = int(m.group(1)), int(m.group(2))
        elif op_name == "SENSE_SELF":
            m = re.search(r"r(\d+)[,\s]+(?:which=)?(\d+)", arg_str)
            if m:
                a, b = int(m.group(1)), int(m.group(2))
        elif op_name == "SENSE_CELL":
            m = re.search(r"r(\d+)[,\s]+(?:elem=)?(\d+)[,\s]+(?:kind=)?(\d+)", arg_str)
            if m:
                a, b, c = int(m.group(1)), int(m.group(2)), int(m.group(3))
        elif op_name == "SENSE_NEIGH":
            m = re.search(r"r(\d+)[,\s]+(?:dir=)?(\d+)[,\s]+(?:qty=)?(\d+)", arg_str)
            if m:
                a, b, c = int(m.group(1)), int(m.group(2)), int(m.group(3))
        elif op_name == "SENSE_AGENT":
            m = re.search(r"r(\d+)[,\s]+(?:who=)?(\d+)[,\s]+(?:qty=)?(\d+)", arg_str)
            if m:
                a, b, c = int(m.group(1)), int(m.group(2)), int(m.group(3))
        elif op_name == "SENSE_HELD":
            m = re.search(r"r(\d+)[,\s]+(?:slot=)?(\d+)[,\s]+(?:prop=)?(\d+)", arg_str)
            if m:
                a, b, c = int(m.group(1)), int(m.group(2)), int(m.group(3))
        elif op_name == "MOVE":
            m = re.search(r"r?(\d+)", arg_str)
            if m:
                a = int(m.group(1))
        elif op_name == "MOVE_GRAD":
            m = re.search(r"(?:qty=)?(\d+)[,\s]+(?:elem=)?(\d+)", arg_str)
            if m:
                b, c = int(m.group(1)), int(m.group(2))
        elif op_name in ("TAKE", "PUT", "EAT", "SEIZE", "IMITATE"):
            m = re.search(r"(\d+)", arg_str)
            if m:
                a = int(m.group(1))
        elif op_name == "COMBINE":
            m = re.search(r"(\d+)[,\s]+(\d+)", arg_str)
            if m:
                a, b = int(m.group(1)), int(m.group(2))
        elif op_name in ("HEAT", "GIVE", "EMIT"):
            m = re.search(r"r?(\d+)", arg_str)
            if m:
                a = int(m.group(1))

        rows.append([op_code, a, b, c])

    if not rows:
        return np.zeros((0, 4), dtype=np.int16)

    arr = np.array(rows, dtype=np.int16)
    return repair(arr)


# Aliases for parser/compiler
assemble = compile
parse_program = compile


# ---------------------------------------------------------------------------
# Bloat Control (Execution Cost Estimate)
# ---------------------------------------------------------------------------

def execution_cost_estimate(program: Any, budget: int = 8, op_cost: dict[int, float] | None = None) -> float:
    """Estimate the execution energy cost of a program for bloat control.

    Considers base instruction energy, actuator energy premiums, loop iteration bounds,
    and program length penalties. Trailing NOPs incur zero cost.
    """
    prog = repair(program)
    l_prog = len(prog)
    if l_prog == 0:
        return 0.0

    cost_table = op_cost if op_cost is not None else get_op_cost()
    ops = get_ops()
    op_names = get_op_names()
    nop_code = ops.get("NOP", 0)

    # Strip dead NOP tail
    last = l_prog
    while last > 0 and int(prog[last - 1, 0]) == nop_code:
        last -= 1

    if last == 0:
        return 0.0

    total_cost = 0.0
    for i in range(last):
        op = int(prog[i, 0])
        name = op_names.get(op, "NOP")
        inst_cost = cost_table.get(op, 0.5)

        if name == "LOOP":
            max_iters = min(int(prog[i, 2]), budget)
            total_cost += inst_cost * max(1, max_iters)
        else:
            total_cost += inst_cost

    # Length bloat penalty
    length_penalty = 0.05 * last
    return float(total_cost + length_penalty)


__all__ = [
    "MAX_PROGRAM_LEN",
    "MAX_LOOP_ITERS",
    "NUM_REGISTERS",
    "DEFAULT_OPS",
    "DEFAULT_OP_NAMES",
    "FALLBACK_OPS",
    "FALLBACK_OP_NAMES",
    "FALLBACK_OP_COST",
    "get_ops",
    "get_op_names",
    "get_op_cost",
    "validate",
    "repair",
    "validate_or_repair",
    "canonical",
    "program_hash",
    "random_program",
    "mutate_point_change",
    "mutate_point",
    "mutate_insert",
    "mutate_delete",
    "mutate_duplicate_block",
    "mutate_swap",
    "mutate_swap_instructions",
    "mutate_tweak_constant",
    "mutate",
    "crossover",
    "decompile",
    "compile",
    "assemble",
    "parse_program",
    "execution_cost_estimate",
]
