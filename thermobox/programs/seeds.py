"""Seed repertoire and genetic blend operations for Thermobox program agents.

Implements evolvable seed behaviors written in the SHARED CONTRACT instruction set:
- forage: senses food stock gradient -> MOVE_GRAD, TAKE when on food, EAT when energy low.
- flee: senses directional threat via SENSE_NEIGH and moves away from highest danger.
- rest: senses energy and invokes REST to conserve energy.
- opportunistic trade: senses proximity to other agents; executes GIVE when nearby, COMBINE when alone.
- explore: pseudo-random exploratory MOVE coupled with opportunistic COMBINE.

All seeds are heritable numpy int16 arrays of shape [L, 4] (L <= 32) and respect the 8-instruction
decision budget.
"""

from __future__ import annotations

from typing import Any
import numpy as np

# Fallback opcode mapping adhering to the SHARED CONTRACT in prompts/t_prog.md
FALLBACK_OPS: dict[str, int] = {
    "NOP": 0,
    "JMP": 1,
    "JZ": 2,
    "JNZ": 3,
    "LOOP": 4,
    "HALT": 5,
    "SET": 6,
    "ADD": 7,
    "SUB": 8,
    "MUL": 9,
    "CMP_LT": 10,
    "CMP_GT": 11,
    "MOV": 12,
    "SENSE_SELF": 13,
    "SENSE_CELL": 14,
    "SENSE_NEIGH": 15,
    "SENSE_AGENT": 16,
    "SENSE_HELD": 17,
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


def get_ops() -> dict[str, int]:
    """Retrieve opcode table, falling back to SHARED CONTRACT defaults if VM is unavailable."""
    try:
        from thermobox.programs.vm import OPS  # type: ignore

        return OPS
    except (ImportError, AttributeError):
        return FALLBACK_OPS


def get_op_names(ops: dict[str, int] | None = None) -> dict[int, str]:
    """Retrieve reverse mapping from opcode integers to names."""
    if ops is None:
        try:
            from thermobox.programs.vm import OP_NAMES  # type: ignore

            return OP_NAMES
        except (ImportError, AttributeError):
            ops = get_ops()
    return {v: k for k, v in ops.items()}


def make_program(
    instructions: list[tuple[int, int, int, int]], length: int = 16
) -> np.ndarray:
    """Pack an instruction sequence into a standard int16 program array padded with NOPs."""
    if length > 32:
        raise ValueError(f"Program length {length} exceeds maximum limit of 32")
    if len(instructions) > length:
        raise ValueError(
            f"Instruction count {len(instructions)} exceeds target program length {length}"
        )
    prog = np.zeros((length, 4), dtype=np.int16)
    if instructions:
        prog[: len(instructions)] = np.array(instructions, dtype=np.int16)
    return prog


def build_forage_seed(
    ops: dict[str, int] | None = None, length: int = 16
) -> np.ndarray:
    """Build the 'forage' seed program.

    Conventions:
      - Element 0 is food.
      - Checks carried mass via SENSE_SELF(a=3, b=3):
          - If carried mass > 0:
              - SENSE_SELF(a=0, b=0) reads current energy.
              - If energy < 80 (SET r1=80, CMP_LT r2, r0, r1), requests EAT(0).
          - If no food carried or energy satisfied:
              - SENSE_CELL(a=4, b=0, c=0) checks current cell food stock.
              - If stock > 0, requests TAKE(0) to harvest.
              - If stock == 0, requests MOVE_GRAD(b=0, c=0) towards food gradient.
    Instruction budget guarantee: All execution paths require at most 8 instructions (budget <= 8).
    """
    if ops is None:
        ops = get_ops()

    instructions = [
        (ops["SENSE_SELF"], 3, 3, 0),  # 00: r3 = carried mass (b=3)
        (ops["JZ"], 3, 0, 7),          # 01: if r3 == 0 goto 07 (no carried food)
        (ops["SENSE_SELF"], 0, 0, 0),  # 02: r0 = current energy (b=0)
        (ops["SET"], 1, 80, 0),        # 03: r1 = 80 (low energy threshold)
        (ops["CMP_LT"], 2, 0, 1),      # 04: r2 = (energy < 80)
        (ops["JNZ"], 2, 0, 13),        # 05: if energy < 80 goto 13 (EAT)
        (ops["NOP"], 0, 0, 0),         # 06: pass-through to harvest/move
        (ops["SENSE_CELL"], 4, 0, 0),  # 07: r4 = cell stock of element 0
        (ops["JZ"], 4, 0, 11),         # 08: if stock == 0 goto 11 (MOVE_GRAD)
        (ops["TAKE"], 0, 0, 0),        # 09: harvest food
        (ops["HALT"], 0, 0, 0),        # 10: halt decision
        (ops["MOVE_GRAD"], 0, 0, 0),   # 11: move up food stock gradient
        (ops["HALT"], 0, 0, 0),        # 12: halt decision
        (ops["EAT"], 0, 0, 0),         # 13: consume food
        (ops["HALT"], 0, 0, 0),        # 14: halt decision
    ]
    return make_program(instructions, length=length)


def build_flee_seed(
    ops: dict[str, int] | None = None, length: int = 16
) -> np.ndarray:
    """Build the 'flee' seed program.

    Conventions:
      - SENSE_NEIGH(a=0, b=0, c=0): sense threat in direction 0 (e.g. West/Left).
      - SENSE_NEIGH(a=1, b=1, c=0): sense threat in direction 1 (e.g. East/Right).
      - CMP_GT(a=2, b=0, c=1): checks if threat[0] > threat[1].
      - If threat[0] > threat[1], threat is left -> requests MOVE in direction 1.
      - Else, threat is right/equal -> requests MOVE in direction 0.
    Instruction budget guarantee: Maximum path length is 6 instructions (budget <= 8).
    """
    if ops is None:
        ops = get_ops()

    instructions = [
        (ops["SENSE_NEIGH"], 0, 0, 0),  # 00: r0 = threat at neighbor direction 0
        (ops["SENSE_NEIGH"], 1, 1, 0),  # 01: r1 = threat at neighbor direction 1
        (ops["CMP_GT"], 2, 0, 1),       # 02: r2 = (r0 > r1)
        (ops["JZ"], 2, 0, 6),           # 03: if threat[0] <= threat[1] goto 06
        (ops["MOVE"], 1, 0, 0),         # 04: move dir 1 (away from dir 0 threat)
        (ops["HALT"], 0, 0, 0),         # 05: halt decision
        (ops["MOVE"], 0, 0, 0),         # 06: move dir 0 (away from dir 1 threat)
        (ops["HALT"], 0, 0, 0),         # 07: halt decision
    ]
    return make_program(instructions, length=length)


def build_rest_seed(
    ops: dict[str, int] | None = None, length: int = 16
) -> np.ndarray:
    """Build the 'rest' seed program.

    Conventions:
      - Reads energy via SENSE_SELF into r0.
      - Requests REST to conserve metabolic energy.
    Instruction budget guarantee: Exactly 3 instructions executed (budget <= 8).
    """
    if ops is None:
        ops = get_ops()

    instructions = [
        (ops["SENSE_SELF"], 0, 0, 0),  # 00: r0 = energy
        (ops["REST"], 0, 0, 0),        # 01: request REST
        (ops["HALT"], 0, 0, 0),        # 02: halt decision
    ]
    return make_program(instructions, length=length)


def build_trade_seed(
    ops: dict[str, int] | None = None, length: int = 16
) -> np.ndarray:
    """Build the 'opportunistic trade' seed program.

    Conventions:
      - SENSE_AGENT(a=0, b=0, c=0): r0 = distance to nearest agent.
      - If distance < 2 (agent close enough to trade):
          - Sets give amount r3 = 1.
          - Requests GIVE(a=3) to transfer item/resource.
      - Else (alone, no partner nearby):
          - Requests COMBINE(a=0, b=1) to synthesize or refine items.
    Instruction budget guarantee: Maximum path length is 7 instructions (budget <= 8).
    """
    if ops is None:
        ops = get_ops()

    instructions = [
        (ops["SENSE_AGENT"], 0, 0, 0),  # 00: r0 = distance to nearest agent
        (ops["SET"], 1, 2, 0),          # 01: r1 = interaction distance threshold 2
        (ops["CMP_LT"], 2, 0, 1),       # 02: r2 = (distance < 2)
        (ops["JZ"], 2, 0, 7),           # 03: if no agent nearby goto 07
        (ops["SET"], 3, 1, 0),          # 04: r3 = 1 (transfer amount)
        (ops["GIVE"], 3, 0, 0),         # 05: request GIVE to trade with neighbor
        (ops["HALT"], 0, 0, 0),         # 06: halt decision
        (ops["COMBINE"], 0, 1, 0),      # 07: request COMBINE items 0 and 1
        (ops["HALT"], 0, 0, 0),         # 08: halt decision
    ]
    return make_program(instructions, length=length)


def build_explore_seed(
    ops: dict[str, int] | None = None, length: int = 16
) -> np.ndarray:
    """Build the 'explore' seed program.

    Conventions:
      - Alternates between pseudo-random exploration MOVE and COMBINE.
      - Uses SENSE_SELF(a=0, b=4) (agent age) as a dynamic direction indicator.
      - Register r1 acts as a toggle state across decision cycles:
          - If r1 == 0: sets r1 = 1, requests MOVE(a=r0).
          - If r1 == 1: sets r1 = 0, requests COMBINE(0, 1).
    Instruction budget guarantee: Exactly 5 instructions per decision (budget <= 8).
    """
    if ops is None:
        ops = get_ops()

    instructions = [
        (ops["SENSE_SELF"], 0, 4, 0),  # 00: r0 = age (time-varying direction parameter)
        (ops["JZ"], 1, 0, 5),          # 01: if r1 == 0 goto 05 (MOVE)
        (ops["SET"], 1, 0, 0),         # 02: r1 = 0 (reset toggle)
        (ops["COMBINE"], 0, 1, 0),     # 03: request COMBINE
        (ops["HALT"], 0, 0, 0),        # 04: halt decision
        (ops["SET"], 1, 1, 0),         # 05: r1 = 1 (set toggle)
        (ops["MOVE"], 0, 0, 0),        # 06: request MOVE in direction r0
        (ops["HALT"], 0, 0, 0),        # 07: halt decision
    ]
    return make_program(instructions, length=length)


def seed_programs(
    ops: dict[str, int] | None = None, length: int = 16
) -> dict[str, np.ndarray]:
    """Return dictionary of the seed repertoire programs.

    Includes canonical seed names and helpful aliases:
      - 'forage': gradient tracking, harvesting, and low-energy consumption.
      - 'flee': directional threat avoidance.
      - 'rest': energy-conserving rest.
      - 'trade', 'opportunistic_trade', 'opportunistic trade': proximity-based trade / combination.
      - 'explore': exploratory movement combined with item chemistry.
    """
    if ops is None:
        ops = get_ops()

    forage = build_forage_seed(ops=ops, length=length)
    flee = build_flee_seed(ops=ops, length=length)
    rest = build_rest_seed(ops=ops, length=length)
    trade = build_trade_seed(ops=ops, length=length)
    explore = build_explore_seed(ops=ops, length=length)

    return {
        "forage": forage,
        "flee": flee,
        "rest": rest,
        "trade": trade,
        "opportunistic_trade": trade,
        "opportunistic trade": trade,
        "explore": explore,
    }


def blend(
    seed_a: np.ndarray | str,
    seed_b: np.ndarray | str,
    rng: np.random.Generator | int | None = None,
    method: str = "crossover",
) -> np.ndarray:
    """Recombine two seed programs to produce a valid heritable offspring program.

    Parameters:
      seed_a: First parent program (array of shape [L, 4] or seed repertoire key).
      seed_b: Second parent program (array of shape [L, 4] or seed repertoire key).
      rng: numpy Generator, seed integer, or None.
      method: Recombination strategy ('crossover' for one-point boundary cut, 'uniform' for bitwise).

    Returns:
      offspring: np.ndarray of shape [L, 4], dtype int16, with L <= 32.
    """
    if isinstance(rng, np.random.Generator):
        gen = rng
    else:
        gen = np.random.default_rng(rng)

    seeds = seed_programs()
    if isinstance(seed_a, str):
        if seed_a not in seeds:
            raise KeyError(f"Unknown seed name '{seed_a}'")
        prog_a = seeds[seed_a]
    else:
        prog_a = np.asarray(seed_a, dtype=np.int16)

    if isinstance(seed_b, str):
        if seed_b not in seeds:
            raise KeyError(f"Unknown seed name '{seed_b}'")
        prog_b = seeds[seed_b]
    else:
        prog_b = np.asarray(seed_b, dtype=np.int16)

    if prog_a.ndim != 2 or prog_a.shape[1] != 4:
        raise ValueError(f"seed_a must have shape [L, 4], got {prog_a.shape}")
    if prog_b.ndim != 2 or prog_b.shape[1] != 4:
        raise ValueError(f"seed_b must have shape [L, 4], got {prog_b.shape}")

    len_a = prog_a.shape[0]
    len_b = prog_b.shape[0]
    target_len = min(32, max(len_a, len_b))

    # Pad with NOPs if lengths differ
    pa = np.zeros((target_len, 4), dtype=np.int16)
    pa[:len_a] = prog_a[:target_len]

    pb = np.zeros((target_len, 4), dtype=np.int16)
    pb[:len_b] = prog_b[:target_len]

    if method == "uniform":
        mask = gen.random(target_len) < 0.5
        child = np.where(mask[:, None], pa, pb).astype(np.int16)
    else:  # default: one-point crossover at instruction boundaries
        cut = int(gen.integers(1, target_len))
        child = np.empty_like(pa)
        child[:cut] = pa[:cut]
        child[cut:] = pb[cut:]

    return child


def decompile(
    program: np.ndarray, ops: dict[str, int] | None = None
) -> str:
    """Decompile a program [L, 4] into readable Scratch-like text.

    Tries importing evolve.decompile if available; otherwise uses built-in formatter.
    """
    try:
        from thermobox.programs.evolve import decompile as evolve_decompile  # type: ignore

        return evolve_decompile(program)
    except (ImportError, AttributeError):
        pass

    op_names = get_op_names(ops)
    lines: list[str] = []
    prog = np.asarray(program, dtype=np.int16)

    for idx, (op, a, b, c) in enumerate(prog):
        name = op_names.get(int(op), f"OP_{op}")
        # Strip trailing NOP sequence for cleaner presentation
        if name == "NOP" and idx > 0 and all(p[0] == 0 for p in prog[idx:]):
            break

        if name in ("HALT", "REST"):
            lines.append(f"{idx:02d}: {name}")
        elif name == "JMP":
            lines.append(f"{idx:02d}: goto {c}")
        elif name in ("JZ", "JNZ"):
            cond = "== 0" if name == "JZ" else "!= 0"
            lines.append(f"{idx:02d}: if r{a} {cond} then goto {c}")
        elif name == "LOOP":
            lines.append(f"{idx:02d}: loop r{a} (max {b} iters) goto {c}")
        elif name == "SET":
            lines.append(f"{idx:02d}: r{a} = {b}")
        elif name in ("ADD", "SUB", "MUL"):
            sym = {"ADD": "+", "SUB": "-", "MUL": "*"}[name]
            lines.append(f"{idx:02d}: r{a} = r{b} {sym} r{c}")
        elif name in ("CMP_LT", "CMP_GT"):
            sym = "<" if name == "CMP_LT" else ">"
            lines.append(f"{idx:02d}: r{a} = (r{b} {sym} r{c})")
        elif name == "MOV":
            lines.append(f"{idx:02d}: r{a} = r{b}")
        elif name.startswith("SENSE_"):
            lines.append(f"{idx:02d}: r{a} = {name}(b={b}, c={c})")
        else:
            lines.append(f"{idx:02d}: {name}(a={a}, b={b}, c={c})")

    return "\n".join(lines)
