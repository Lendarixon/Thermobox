"""Acceptance and unit tests for genetic programming evolution operators (Card V2).

Verifies:
- All operators keep programs valid under the SHARED CONTRACT.
- Crossover mixes parents at instruction boundaries.
- Canonical form and program hash are stable under NOP padding and register renaming.
- Decompile produces readable Scratch-like blocks with indentation and roundtrips cleanly.
- Full determinism given identical random seeds.
- Bloat control execution cost estimates.
"""
from __future__ import annotations

import numpy as np
import pytest

from thermobox.programs.evolve import (
    FALLBACK_OPS,
    MAX_LOOP_ITERS,
    MAX_PROGRAM_LEN,
    NUM_REGISTERS,
    canonical,
    compile,
    crossover,
    decompile,
    execution_cost_estimate,
    get_op_names,
    get_ops,
    mutate,
    mutate_delete,
    mutate_duplicate_block,
    mutate_insert,
    mutate_point_change,
    mutate_swap,
    mutate_tweak_constant,
    program_hash,
    random_program,
    repair,
    validate,
)


def test_fallback_table_contract():
    ops = get_ops()
    op_names = get_op_names()
    assert "NOP" in ops
    assert ops["NOP"] == 0
    # Shared contract ops
    expected_ops = [
        "NOP", "JMP", "JZ", "JNZ", "LOOP", "HALT",
        "SET", "ADD", "SUB", "MUL", "CMP_LT", "CMP_GT", "MOV",
        "SENSE_SELF", "SENSE_CELL", "SENSE_NEIGH", "SENSE_AGENT", "SENSE_HELD",
        "MOVE", "MOVE_GRAD", "TAKE", "PUT", "EAT", "COMBINE",
        "HEAT", "GIVE", "SEIZE", "EMIT", "IMITATE", "REST"
    ]
    for name in expected_ops:
        assert name in ops, f"Missing op {name} in ops"
        code = ops[name]
        assert op_names[code] == name


def test_random_program_generation():
    rng = np.random.default_rng(42)
    # Different lengths
    for length in (1, 4, 8, 16, 32):
        p = random_program(rng, length=length)
        assert p.shape == (length, 4)
        assert p.dtype == np.int16
        assert validate(p)

    # Padding with NOPs
    p_pad = random_program(rng, length=6, pad_to=32)
    assert p_pad.shape == (32, 4)
    assert validate(p_pad)
    # Check that tail is NOPs
    ops = get_ops()
    assert np.all(p_pad[6:, 0] == ops["NOP"])

    # Custom op_weights
    weights = {"MOVE": 10.0, "EAT": 5.0}
    p_custom = random_program(rng, length=10, op_weights=weights)
    assert p_custom.shape == (10, 4)
    assert validate(p_custom)
    for row in p_custom:
        assert row[0] in (ops["MOVE"], ops["EAT"])


def test_validate_and_repair():
    ops = get_ops()
    # Construct a valid program
    valid_prog = np.array([
        [ops["SET"], 0, 10, 0],
        [ops["ADD"], 1, 0, 0],
        [ops["LOOP"], 2, 4, 0],
        [ops["HALT"], 0, 0, 0],
    ], dtype=np.int16)
    assert validate(valid_prog)

    # Broken register
    broken_reg = valid_prog.copy()
    broken_reg[0, 1] = 99  # invalid register > 7
    assert not validate(broken_reg)
    repaired_reg = repair(broken_reg)
    assert validate(repaired_reg)
    assert repaired_reg[0, 1] == 7  # clamped to NUM_REGISTERS - 1

    # Broken jump target
    broken_target = valid_prog.copy()
    broken_target[2, 3] = 50  # target >= len(prog)
    assert not validate(broken_target)
    repaired_target = repair(broken_target)
    assert validate(repaired_target)
    assert repaired_target[2, 3] == len(valid_prog) - 1

    # Broken loop bound
    broken_loop = valid_prog.copy()
    broken_loop[2, 2] = 0  # max iters <= 0
    assert not validate(broken_loop)
    repaired_loop = repair(broken_loop)
    assert validate(repaired_loop)
    assert repaired_loop[2, 2] == 1

    # Broken opcode
    broken_op = valid_prog.copy()
    broken_op[1, 0] = 9999
    assert not validate(broken_op)
    repaired_op = repair(broken_op)
    assert validate(repaired_op)
    assert repaired_op[1, 0] == ops["NOP"]

    # Exceeding MAX_PROGRAM_LEN
    huge_prog = np.zeros((50, 4), dtype=np.int16)
    assert not validate(huge_prog)
    repaired_huge = repair(huge_prog)
    assert len(repaired_huge) == MAX_PROGRAM_LEN
    assert validate(repaired_huge)


def test_operators_keep_programs_valid():
    rng = np.random.default_rng(100)
    for _ in range(50):
        length = int(rng.integers(3, 20))
        prog = random_program(rng, length=length)
        assert validate(prog)

        # Test individual mutation operators with various rates
        for rate in (0.01, 0.1, 0.5, 1.0):
            p_pt = mutate_point_change(prog, rng, rate=rate)
            assert validate(p_pt), f"mutate_point_change produced invalid program at rate {rate}"

            p_ins = mutate_insert(prog, rng, rate=rate)
            assert validate(p_ins), f"mutate_insert produced invalid program at rate {rate}"
            assert len(p_ins) <= MAX_PROGRAM_LEN

            p_del = mutate_delete(prog, rng, rate=rate, min_length=1)
            assert validate(p_del), f"mutate_delete produced invalid program at rate {rate}"
            assert len(p_del) >= 1

            p_dup = mutate_duplicate_block(prog, rng, rate=rate)
            assert validate(p_dup), f"mutate_duplicate_block produced invalid program at rate {rate}"
            assert len(p_dup) <= MAX_PROGRAM_LEN

            p_sw = mutate_swap(prog, rng, rate=rate)
            assert validate(p_sw), f"mutate_swap produced invalid program at rate {rate}"

            p_tw = mutate_tweak_constant(prog, rng, rate=rate)
            assert validate(p_tw), f"mutate_tweak_constant produced invalid program at rate {rate}"

            p_mut = mutate(prog, rng, rate=rate)
            assert validate(p_mut), f"mutate produced invalid program at rate {rate}"
            assert len(p_mut) <= MAX_PROGRAM_LEN


def test_crossover_mixes_parents():
    ops = get_ops()
    rng = np.random.default_rng(2026)

    # Parent 1: 10 ADD instructions
    p1 = np.zeros((10, 4), dtype=np.int16)
    p1[:, 0] = ops["ADD"]
    p1[:, 1] = 0
    p1[:, 2] = 1
    p1[:, 3] = 2

    # Parent 2: 10 SUB instructions
    p2 = np.zeros((10, 4), dtype=np.int16)
    p2[:, 0] = ops["SUB"]
    p2[:, 1] = 3
    p2[:, 2] = 4
    p2[:, 3] = 5

    # Run multiple crossovers and verify children mix both parents
    mixed_found = False
    for _ in range(20):
        child = crossover(p1, p2, rng)
        assert validate(child)
        has_add = np.any(child[:, 0] == ops["ADD"])
        has_sub = np.any(child[:, 0] == ops["SUB"])
        if has_add and has_sub:
            mixed_found = True

    assert mixed_found, "Crossover failed to mix both parent instruction sets"

    # Both one-point and two-point explicitly
    c_one = crossover(p1, p2, rng, two_point=False)
    assert validate(c_one)

    c_two = crossover(p1, p2, rng, two_point=True)
    assert validate(c_two)

    # return_both=True
    c1, c2 = crossover(p1, p2, rng, return_both=True)
    assert validate(c1)
    assert validate(c2)


def test_canonical_hash_stable_under_nop_padding():
    rng = np.random.default_rng(777)
    ops = get_ops()
    nop_code = ops["NOP"]

    # Generate an active program of length 5
    p_base = random_program(rng, length=5)
    while np.any(p_base[-1, 0] == nop_code):
        p_base = random_program(rng, length=5)

    # Create padded versions with different amounts of trailing NOPs
    p_pad10 = np.zeros((10, 4), dtype=np.int16)
    p_pad10[:, 0] = nop_code
    p_pad10[:5] = p_base

    p_pad20 = np.zeros((20, 4), dtype=np.int16)
    p_pad20[:, 0] = nop_code
    p_pad20[:5] = p_base

    p_pad32 = np.zeros((32, 4), dtype=np.int16)
    p_pad32[:, 0] = nop_code
    p_pad32[:5] = p_base

    # Canonical forms must be identical
    can_base = canonical(p_base)
    can_pad10 = canonical(p_pad10)
    can_pad20 = canonical(p_pad20)
    can_pad32 = canonical(p_pad32)

    np.testing.assert_array_equal(can_base, can_pad10)
    np.testing.assert_array_equal(can_base, can_pad20)
    np.testing.assert_array_equal(can_base, can_pad32)

    # Program hashes must be strictly identical
    h_base = program_hash(p_base)
    h_pad10 = program_hash(p_pad10)
    h_pad20 = program_hash(p_pad20)
    h_pad32 = program_hash(p_pad32)

    assert h_base == h_pad10 == h_pad20 == h_pad32
    assert len(h_base) == 16


def test_canonical_normalises_registers():
    ops = get_ops()
    # Program A uses registers r5 and r2
    pA = np.array([
        [ops["SET"], 5, 42, 0],
        [ops["ADD"], 2, 5, 5],
        [ops["HALT"], 0, 0, 0],
    ], dtype=np.int16)

    # Program B has identical logic using registers r0 and r1
    pB = np.array([
        [ops["SET"], 0, 42, 0],
        [ops["ADD"], 1, 0, 0],
        [ops["HALT"], 0, 0, 0],
    ], dtype=np.int16)

    # Program C has identical logic using registers r7 and r3
    pC = np.array([
        [ops["SET"], 7, 42, 0],
        [ops["ADD"], 3, 7, 7],
        [ops["HALT"], 0, 0, 0],
    ], dtype=np.int16)

    canA = canonical(pA)
    canB = canonical(pB)
    canC = canonical(pC)

    np.testing.assert_array_equal(canA, canB)
    np.testing.assert_array_equal(canA, canC)
    assert program_hash(pA) == program_hash(pB) == program_hash(pC)


def test_decompile_roundtrip_readable():
    ops = get_ops()
    # Construct a structured program with a loop and branch
    prog = np.array([
        [ops["SET"], 0, 10, 0],
        [ops["SET"], 1, 0, 0],
        [ops["LOOP"], 2, 4, 5],
        [ops["ADD"], 1, 1, 0],
        [ops["MOVE"], 1, 0, 0],
        [ops["JZ"], 1, 0, 7],
        [ops["EAT"], 0, 0, 0],
        [ops["HALT"], 0, 0, 0],
    ], dtype=np.int16)

    text = decompile(prog)
    assert isinstance(text, str)
    assert len(text.splitlines()) == len(prog)

    # Check readable Scratch-like features: op names and indentation
    assert "SET r0, 10" in text
    assert "LOOP r2, max=4, target=5" in text
    assert "EAT" in text
    assert "HALT" in text

    # Check that body instructions inside loop/branch have indentation
    lines = text.splitlines()
    assert lines[3].startswith("03:   ") or "  " in lines[3]

    # Roundtrip compile -> decompile
    compiled = compile(text)
    np.testing.assert_array_equal(compiled, prog)
    roundtrip_text = decompile(compiled)
    assert roundtrip_text == text


def test_decompile_roundtrip_fuzz():
    rng = np.random.default_rng(999)
    for _ in range(25):
        length = int(rng.integers(2, 16))
        prog = random_program(rng, length=length)
        text = decompile(prog)
        compiled = compile(text)
        assert validate(compiled)
        # Decompiled text of compiled program matches original text
        assert decompile(compiled) == text


def test_determinism():
    seed = 12345
    p1 = random_program(seed, length=12)
    p2 = random_program(seed, length=12)
    np.testing.assert_array_equal(p1, p2)

    m1 = mutate(p1, rng=999, rate=0.2)
    m2 = mutate(p1, rng=999, rate=0.2)
    np.testing.assert_array_equal(m1, m2)

    c1 = crossover(p1, m1, rng=888)
    c2 = crossover(p1, m1, rng=888)
    np.testing.assert_array_equal(c1, c2)

    assert program_hash(p1) == program_hash(p2)
    assert decompile(p1) == decompile(p2)


def test_execution_cost_estimate_bloat_control():
    ops = get_ops()

    # Empty / all NOP program
    empty = np.zeros((0, 4), dtype=np.int16)
    assert execution_cost_estimate(empty) == 0.0

    nop_prog = np.zeros((16, 4), dtype=np.int16)
    assert execution_cost_estimate(nop_prog) == 0.0

    # Short lightweight program (SET + ADD)
    short_prog = np.array([
        [ops["SET"], 0, 5, 0],
        [ops["ADD"], 0, 0, 0],
    ], dtype=np.int16)
    short_cost = execution_cost_estimate(short_prog)
    assert short_cost > 0.0

    # Heavy actuator program (MOVE + COMBINE + SEIZE)
    heavy_prog = np.array([
        [ops["MOVE"], 1, 0, 0],
        [ops["COMBINE"], 0, 1, 0],
        [ops["SEIZE"], 2, 0, 0],
    ], dtype=np.int16)
    heavy_cost = execution_cost_estimate(heavy_prog)
    assert heavy_cost > short_cost

    # Loop multiplies execution cost
    loop_prog = np.array([
        [ops["LOOP"], 0, 8, 0],
    ], dtype=np.int16)
    loop_cost = execution_cost_estimate(loop_prog)
    assert loop_cost > short_cost

    # NOP padding does not change active cost
    padded_short = np.zeros((32, 4), dtype=np.int16)
    padded_short[:2] = short_prog
    padded_cost = execution_cost_estimate(padded_short)
    assert np.isclose(short_cost, padded_cost)
