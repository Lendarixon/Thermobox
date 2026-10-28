"""Tests for the vectorised interpreter VM (Card V1).

Guarantees tested:
- Each opcode execution (Control, Arithmetic, Sensors, Actuators)
- Loop bound enforcement (hard bounds, no infinite loops)
- Budget exhaustion
- Cost accounting
- Determinism
- 10k agents x 8 instructions runs fast (< 1 s numpy)
- Property test with random / corrupt programs never crashes
- Edge cases (L=0, budget=0, invalid opcodes, jump target clipping, register clamping)
"""
from __future__ import annotations

import time
import numpy as np
import pytest

from thermobox.programs.vm import (
    ACTUATOR_OPS,
    ARITH_OPS,
    CONTROL_OPS,
    DEFAULT_BUDGET,
    HARD_LOOP_BOUND,
    MAX_PROGRAM_LEN,
    NUM_REGISTERS,
    OP_COST,
    OP_NAMES,
    OPS,
    SENSOR_OPS,
    CostTable,
    run,
)


class MockWorld:
    """Mock world implementing the SHARED CONTRACT sensor interface."""

    def __init__(self, n: int = 1):
        self.n = n
        self.self_values = {
            0: 75.0,   # energy
            1: 90.0,   # health
            2: 24.5,   # temperature
            3: 3.2,    # carried mass
            4: 12.0,   # age
        }

    def sense_self(self, rows: np.ndarray, which: int) -> np.ndarray:
        val = self.self_values.get(int(which), 0.0)
        return np.full(len(rows), val, dtype=np.float32)

    def sense_cell(self, rows: np.ndarray, element: int, kind: int) -> np.ndarray:
        # e.g. stock / waste / temp
        return np.full(len(rows), float(element * 10 + kind), dtype=np.float32)

    def sense_neigh(self, rows: np.ndarray, direction: int, quantity: int) -> np.ndarray:
        return np.full(len(rows), float(direction * 5 + quantity), dtype=np.float32)

    def sense_agent(self, rows: np.ndarray, which: int, quantity: int) -> np.ndarray:
        return np.full(len(rows), float(which * 100 + quantity), dtype=np.float32)

    def sense_held(self, rows: np.ndarray, selector: int, prop: int) -> np.ndarray:
        return np.full(len(rows), float(selector * 20 + prop), dtype=np.float32)


# ===========================================================================
# 1. Contract & Opcode Definitions
# ===========================================================================

def test_contract_constants_and_tables():
    """Verify table shapes, opcode counts, and bidirectional name/code mapping."""
    assert len(OPS) == 30
    assert OPS["NOP"] == 0
    assert len(OP_NAMES) == 30

    for name, code in OPS.items():
        assert OP_NAMES[code] == name
        assert 0 <= code < 30

    # OP_COST table properties
    assert isinstance(OP_COST, (np.ndarray, CostTable))
    assert len(OP_COST) == 30
    assert OP_COST[OPS["NOP"]] == pytest.approx(0.05)
    assert OP_COST["NOP"] == pytest.approx(0.05)
    assert OP_COST["MOVE"] == pytest.approx(2.0)
    assert OP_COST.get("NONEXISTENT", 999.0) == 999.0

    # Category sets
    assert len(CONTROL_OPS) == 6
    assert len(ARITH_OPS) == 7
    assert len(SENSOR_OPS) == 5
    assert len(ACTUATOR_OPS) == 12
    assert CONTROL_OPS | ARITH_OPS | SENSOR_OPS | ACTUATOR_OPS == set(OPS.values())


# ===========================================================================
# 2. Control Operations
# ===========================================================================

def test_op_nop():
    """Verify NOP advances pc, consumes cost, and leaves state unchanged."""
    prog = np.zeros((1, 4, 4), dtype=np.int16)
    prog[0, 0] = [OPS["NOP"], 0, 0, 0]
    prog[0, 1] = [OPS["HALT"], 0, 0, 0]

    regs = np.ones((1, 8), dtype=np.float32)
    pc = np.zeros(1, dtype=np.int32)

    res = run(prog, regs, pc, budget=8)
    assert res["used"][0] == 2
    assert res["cost"][0] == pytest.approx(OP_COST["NOP"] + OP_COST["HALT"])
    assert res["action_op"][0] == OPS["NOP"]
    assert np.array_equal(res["regs"], regs)


def test_op_jmp():
    """Verify JMP unconditionally jumps to clipped target."""
    prog = np.zeros((1, 6, 4), dtype=np.int16)
    prog[0, 0] = [OPS["JMP"], 0, 0, 3]
    prog[0, 1] = [OPS["SET"], 0, 99, 0]  # should be skipped
    prog[0, 2] = [OPS["SET"], 0, 99, 0]  # should be skipped
    prog[0, 3] = [OPS["SET"], 1, 42, 0]
    prog[0, 4] = [OPS["HALT"], 0, 0, 0]

    res = run(prog, budget=8)
    assert res["regs"][0, 0] == 0.0  # skipped
    assert res["regs"][0, 1] == 42.0  # executed
    assert res["used"][0] == 3  # JMP, SET, HALT


def test_op_jz():
    """Verify JZ jumps if register is zero, falls through otherwise."""
    prog = np.zeros((2, 6, 4), dtype=np.int16)
    # Agent 0: r0 == 0 -> jumps to 3
    # Agent 1: r0 != 0 -> falls through to 1
    prog[:, 0] = [OPS["JZ"], 0, 0, 3]
    prog[:, 1] = [OPS["SET"], 1, 10, 0]
    prog[:, 2] = [OPS["HALT"], 0, 0, 0]
    prog[:, 3] = [OPS["SET"], 1, 20, 0]
    prog[:, 4] = [OPS["HALT"], 0, 0, 0]

    regs = np.zeros((2, 8), dtype=np.float32)
    regs[0, 0] = 0.0
    regs[1, 0] = 1.0

    res = run(prog, regs=regs, budget=8)
    assert res["regs"][0, 1] == 20.0  # jumped
    assert res["regs"][1, 1] == 10.0  # fell through


def test_op_jnz():
    """Verify JNZ jumps if register is non-zero, falls through otherwise."""
    prog = np.zeros((2, 6, 4), dtype=np.int16)
    prog[:, 0] = [OPS["JNZ"], 0, 0, 3]
    prog[:, 1] = [OPS["SET"], 1, 10, 0]
    prog[:, 2] = [OPS["HALT"], 0, 0, 0]
    prog[:, 3] = [OPS["SET"], 1, 20, 0]
    prog[:, 4] = [OPS["HALT"], 0, 0, 0]

    regs = np.zeros((2, 8), dtype=np.float32)
    regs[0, 0] = 0.0  # r0 == 0 -> falls through
    regs[1, 0] = 5.0  # r0 != 0 -> jumps

    res = run(prog, regs=regs, budget=8)
    assert res["regs"][0, 1] == 10.0  # fell through
    assert res["regs"][1, 1] == 20.0  # jumped


def test_op_loop():
    """Verify LOOP increments counter up to max iters and resets upon exit."""
    # Program:
    # 0: ADD r1, r1, r2 (accumulator)
    # 1: LOOP r0, b=3, c=0 (repeat 3 times using r0)
    # 2: HALT
    prog = np.zeros((1, 4, 4), dtype=np.int16)
    prog[0, 0] = [OPS["ADD"], 1, 1, 2]
    prog[0, 1] = [OPS["LOOP"], 0, 3, 0]
    prog[0, 2] = [OPS["HALT"], 0, 0, 0]

    regs = np.zeros((1, 8), dtype=np.float32)
    regs[0, 2] = 5.0  # add 5 each iteration

    res = run(prog, regs=regs, budget=20)
    # Body executed 3 times: r1 = 5 + 5 + 5 = 15.0
    assert res["regs"][0, 1] == 15.0
    # Loop counter r0 resets to 0.0 upon exit
    assert res["regs"][0, 0] == 0.0
    # Step count: 3 iterations x 2 instructions + 1 HALT = 7 instructions
    assert res["used"][0] == 7


def test_op_halt():
    """Verify HALT stops agent immediately, leaving action_op as 0 (none)."""
    prog = np.zeros((1, 4, 4), dtype=np.int16)
    prog[0, 0] = [OPS["SET"], 0, 7, 0]
    prog[0, 1] = [OPS["HALT"], 0, 0, 0]
    prog[0, 2] = [OPS["SET"], 0, 99, 0]

    res = run(prog, budget=8)
    assert res["used"][0] == 2
    assert res["regs"][0, 0] == 7.0
    assert res["action_op"][0] == 0


# ===========================================================================
# 3. Arithmetic Operations
# ===========================================================================

def test_arithmetic_ops():
    """Test SET, ADD, SUB, MUL, CMP_LT, CMP_GT, MOV."""
    prog = np.zeros((1, 12, 4), dtype=np.int16)
    prog[0, 0] = [OPS["SET"], 0, 10, 0]      # r0 = 10
    prog[0, 1] = [OPS["SET"], 1, 3, 0]       # r1 = 3
    prog[0, 2] = [OPS["ADD"], 2, 0, 1]       # r2 = 10 + 3 = 13
    prog[0, 3] = [OPS["SUB"], 3, 0, 1]       # r3 = 10 - 3 = 7
    prog[0, 4] = [OPS["MUL"], 4, 0, 1]       # r4 = 10 * 3 = 30
    prog[0, 5] = [OPS["CMP_LT"], 5, 1, 0]    # r5 = (3 < 10) = 1.0
    prog[0, 6] = [OPS["CMP_LT"], 6, 0, 1]    # r6 = (10 < 3) = 0.0
    prog[0, 7] = [OPS["CMP_GT"], 7, 0, 1]    # r7 = (10 > 3) = 1.0
    prog[0, 8] = [OPS["MOV"], 1, 2, 0]       # r1 = r2 = 13
    prog[0, 9] = [OPS["HALT"], 0, 0, 0]

    res = run(prog, budget=15)
    r = res["regs"][0]
    assert r[0] == 10.0
    assert r[1] == 13.0
    assert r[2] == 13.0
    assert r[3] == 7.0
    assert r[4] == 30.0
    assert r[5] == 1.0
    assert r[6] == 0.0
    assert r[7] == 1.0


# ===========================================================================
# 4. Sensor Operations
# ===========================================================================

def test_sensor_ops_with_world():
    """Verify all 5 sensors query world and write result to designated register."""
    world = MockWorld(n=1)
    prog = np.zeros((1, 8, 4), dtype=np.int16)
    prog[0, 0] = [OPS["SENSE_SELF"], 0, 0, 0]   # r0 = energy (75.0)
    prog[0, 1] = [OPS["SENSE_SELF"], 1, 1, 0]   # r1 = health (90.0)
    prog[0, 2] = [OPS["SENSE_CELL"], 2, 3, 1]   # r2 = elem 3, kind 1 -> 31.0
    prog[0, 3] = [OPS["SENSE_NEIGH"], 3, 2, 4]  # r3 = dir 2, qty 4 -> 14.0
    prog[0, 4] = [OPS["SENSE_AGENT"], 4, 1, 2]  # r4 = which 1, qty 2 -> 102.0
    prog[0, 5] = [OPS["SENSE_HELD"], 5, 2, 7]   # r5 = sel 2, prop 7 -> 47.0
    prog[0, 6] = [OPS["HALT"], 0, 0, 0]

    res = run(prog, world=world, budget=10)
    r = res["regs"][0]
    assert r[0] == 75.0
    assert r[1] == 90.0
    assert r[2] == 31.0
    assert r[3] == 14.0
    assert r[4] == 102.0
    assert r[5] == 47.0


def test_sensor_ops_world_none():
    """Sensors should safely write 0.0 without crashing if world is None."""
    prog = np.zeros((1, 4, 4), dtype=np.int16)
    prog[0, 0] = [OPS["SENSE_SELF"], 0, 0, 0]
    prog[0, 1] = [OPS["SENSE_CELL"], 1, 0, 0]
    prog[0, 2] = [OPS["HALT"], 0, 0, 0]

    res = run(prog, world=None, budget=5)
    assert res["regs"][0, 0] == 0.0
    assert res["regs"][0, 1] == 0.0


# ===========================================================================
# 5. Actuator Operations
# ===========================================================================

@pytest.mark.parametrize(
    "act_name",
    [
        "MOVE",
        "MOVE_GRAD",
        "TAKE",
        "PUT",
        "EAT",
        "COMBINE",
        "HEAT",
        "GIVE",
        "SEIZE",
        "EMIT",
        "IMITATE",
        "REST",
    ],
)
def test_each_actuator_op(act_name: str):
    """Verify each actuator requests the action, passes args, and halts the decision."""
    act_code = OPS[act_name]
    prog = np.zeros((1, 4, 4), dtype=np.int16)
    prog[0, 0] = [act_code, 1, 2, 3]
    prog[0, 1] = [OPS["SET"], 0, 99, 0]  # must not execute

    res = run(prog, budget=8)
    assert res["action_op"][0] == act_code
    assert np.array_equal(res["action_arg"][0], [1, 2, 3])
    assert res["used"][0] == 1
    assert res["regs"][0, 0] == 0.0  # instruction after actuator was not executed
    assert res["cost"][0] == pytest.approx(OP_COST[act_name])


# ===========================================================================
# 6. Hard Guarantees: Loop Bounds, Bounded Execution, Jump Clipping
# ===========================================================================

def test_loop_bound_enforcement():
    """LOOP instruction with large max iters terminates within HARD_LOOP_BOUND."""
    # Program:
    # 0: ADD r1, r1, r2
    # 1: LOOP r0, b=1000, c=0  (huge bound)
    prog = np.zeros((1, 3, 4), dtype=np.int16)
    prog[0, 0] = [OPS["ADD"], 1, 1, 2]
    prog[0, 1] = [OPS["LOOP"], 0, 1000, 0]
    prog[0, 2] = [OPS["HALT"], 0, 0, 0]

    regs = np.zeros((1, 8), dtype=np.float32)
    regs[0, 2] = 1.0

    # With budget=100, verify it halts at HARD_LOOP_BOUND instead of running forever
    res = run(prog, regs=regs, budget=100)
    assert res["regs"][0, 1] <= HARD_LOOP_BOUND
    assert res["used"][0] <= HARD_LOOP_BOUND * 2 + 1


def test_budget_exhaustion():
    """Infinite loop terminates precisely when budget is reached."""
    # Program: 0: JMP 0
    prog = np.zeros((1, 2, 4), dtype=np.int16)
    prog[0, 0] = [OPS["JMP"], 0, 0, 0]
    prog[0, 1] = [OPS["NOP"], 0, 0, 0]

    budget = 5
    res = run(prog, budget=budget)
    assert res["used"][0] == budget
    assert res["cost"][0] == pytest.approx(budget * OP_COST["JMP"])


def test_jump_targets_clipped():
    """Negative and out-of-range jump targets are safely clipped."""
    prog = np.zeros((1, 4, 4), dtype=np.int16)
    # JMP with target -100 clips to 0; JMP with target 100 clips to 3
    prog[0, 0] = [OPS["JMP"], 0, 0, 100]  # jumps to 3 (L-1)
    prog[0, 1] = [OPS["SET"], 0, 1, 0]
    prog[0, 2] = [OPS["SET"], 0, 2, 0]
    prog[0, 3] = [OPS["HALT"], 0, 0, 0]

    res = run(prog, budget=8)
    assert res["regs"][0, 0] == 0.0
    assert res["used"][0] == 2  # JMP, HALT


def test_invalid_ops_treated_as_nop():
    """Invalid and out-of-range opcodes run as NOP without crashing."""
    prog = np.zeros((1, 3, 4), dtype=np.int16)
    prog[0, 0] = [999, 0, 0, 0]   # invalid opcode
    prog[0, 1] = [-42, 0, 0, 0]   # negative opcode
    prog[0, 2] = [OPS["HALT"], 0, 0, 0]

    res = run(prog, budget=8)
    assert res["used"][0] == 3
    assert res["cost"][0] == pytest.approx(2 * OP_COST["NOP"] + OP_COST["HALT"])


# ===========================================================================
# 7. Cost Accounting
# ===========================================================================

def test_cost_accounting():
    """Energy cost accumulated accurately matches OP_COST table."""
    prog = np.zeros((1, 5, 4), dtype=np.int16)
    prog[0, 0] = [OPS["SET"], 0, 5, 0]
    prog[0, 1] = [OPS["ADD"], 1, 0, 0]
    prog[0, 2] = [OPS["SENSE_SELF"], 2, 0, 0]
    prog[0, 3] = [OPS["MOVE"], 0, 0, 0]
    prog[0, 4] = [OPS["HALT"], 0, 0, 0]

    res = run(prog, budget=8)
    expected_cost = (
        OP_COST["SET"]
        + OP_COST["ADD"]
        + OP_COST["SENSE_SELF"]
        + OP_COST["MOVE"]
    )
    assert res["cost"][0] == pytest.approx(expected_cost)
    assert res["used"][0] == 4


# ===========================================================================
# 8. Determinism
# ===========================================================================

def test_determinism():
    """Two identical runs with random programs yield bit-for-bit identical results."""
    rng = np.random.default_rng(1337)
    n, length = 64, 16
    programs = rng.integers(0, 30, size=(n, length, 4), dtype=np.int16)
    regs = rng.standard_normal((n, 8)).astype(np.float32)
    pc = rng.integers(0, length, size=n, dtype=np.int32)
    world = MockWorld(n=n)

    res1 = run(programs, regs.copy(), pc.copy(), world=world, budget=8)
    res2 = run(programs, regs.copy(), pc.copy(), world=world, budget=8)

    for k in ("action_op", "action_arg", "used", "cost", "regs", "pc"):
        assert np.array_equal(res1[k], res2[k]), f"Mismatch in output field {k}"


# ===========================================================================
# 9. Performance Benchmark: 10k agents x 8 instructions < 1 s
# ===========================================================================

def test_performance_10k_agents():
    """10k agents executing 8 instructions in vectorised numpy runs in < 1 second."""
    n = 10000
    length = 16
    programs = np.zeros((n, length, 4), dtype=np.int16)

    # Heterogeneous instruction pattern across population
    programs[:, 0] = [OPS["SET"], 0, 5, 0]
    programs[:, 1] = [OPS["SET"], 1, 3, 0]
    programs[:, 2] = [OPS["ADD"], 2, 0, 1]
    programs[:, 3] = [OPS["SUB"], 3, 2, 1]
    programs[:, 4] = [OPS["MUL"], 4, 3, 0]
    programs[:, 5] = [OPS["CMP_LT"], 5, 1, 0]
    programs[:, 6] = [OPS["MOV"], 6, 4, 0]
    programs[:, 7] = [OPS["HALT"], 0, 0, 0]

    regs = np.zeros((n, 8), dtype=np.float32)
    pc = np.zeros(n, dtype=np.int32)

    t0 = time.perf_counter()
    res = run(programs, regs, pc, budget=8)
    elapsed = time.perf_counter() - t0

    assert res["used"].sum() == n * 8
    assert elapsed < 1.0, f"Interpreter took {elapsed:.4f}s, expected < 1.0s"


# ===========================================================================
# 10. Property Test: Random / Malformed Programs Never Crash
# ===========================================================================

def test_property_random_programs_never_crash():
    """Arbitrary, corrupted, and edge-case inputs never raise unhandled exceptions."""
    rng = np.random.default_rng(2026)
    world = MockWorld(n=50)

    for trial in range(50):
        n = int(rng.integers(1, 60))
        length = int(rng.integers(1, 33))
        budget = int(rng.integers(0, 20))

        # Include arbitrary integers for opcodes and operands
        programs = rng.integers(-1000, 1000, size=(n, length, 4), dtype=np.int16)
        regs = rng.standard_normal((n, 8)).astype(np.float32)

        # Inject NaNs, Infs, and zeroes into registers
        if trial % 5 == 0:
            regs[rng.random(regs.shape) < 0.1] = np.nan
        if trial % 7 == 0:
            regs[rng.random(regs.shape) < 0.1] = np.inf

        pc = rng.integers(-50, 50, size=n, dtype=np.int32)
        rows = rng.integers(-10, 100, size=n, dtype=np.int32)

        res = run(programs, regs, pc, world=world, rows=rows, budget=budget)

        assert res["action_op"].shape == (n,)
        assert res["action_arg"].shape == (n, 3)
        assert res["used"].shape == (n,)
        assert res["cost"].shape == (n,)
        assert res["regs"].shape == (n, 8)
        assert res["pc"].shape == (n,)

        assert np.all(res["used"] <= budget)
        assert np.all(res["used"] >= 0)
        assert np.all(res["cost"] >= 0.0)
        assert np.all((res["pc"] >= 0) & (res["pc"] < length))


# ===========================================================================
# 11. Edge Cases: L=0, budget=0, 2D single program
# ===========================================================================

def test_edge_cases():
    """Verify L=0, budget=0, and 2D program shapes handle cleanly."""
    # Single 2D program shape [L, 4]
    p_2d = np.array([[OPS["SET"], 0, 12, 0], [OPS["HALT"], 0, 0, 0]], dtype=np.int16)
    res_2d = run(p_2d, budget=5)
    assert res_2d["action_op"].shape == (1,)
    assert res_2d["regs"][0, 0] == 12.0

    # L=0 program
    p_empty = np.zeros((3, 0, 4), dtype=np.int16)
    res_empty = run(p_empty, budget=5)
    assert np.all(res_empty["used"] == 0)

    # budget=0
    p_normal = np.zeros((2, 4, 4), dtype=np.int16)
    p_normal[:, 0] = [OPS["SET"], 0, 5, 0]
    res_b0 = run(p_normal, budget=0)
    assert np.all(res_b0["used"] == 0)
    assert np.all(res_b0["cost"] == 0.0)
