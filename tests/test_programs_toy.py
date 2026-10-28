"""tests/test_programs_toy.py

Tests for Card V5: Self-contained toy world for evolvable programs.
Tests VM execution, evolution operators, toy world physics, condition setups,
and end-to-end report generation.
"""

from pathlib import Path
import numpy as np
import pytest

from scripts.program_toy_world import (
    DEFAULT_OPS,
    DEFAULT_OP_COST,
    ProgramSubsystem,
    ToyWorld,
    fallback_canonical,
    fallback_decompile,
    fallback_program_hash,
    fallback_seed_programs,
    fallback_vm_run,
    run_condition_simulation,
    run_full_suite,
    write_experiment_report,
)

REPO_ROOT = Path(__file__).resolve().parent.parent


class MockWorld:
    """Mock world for VM unit tests."""

    def __init__(self):
        self.energy = np.array([42.0], dtype=np.float32)
        self.held = np.array([5.0], dtype=np.float32)
        self.age = np.array([10], dtype=np.int32)
        self.cell_stock = 12.5

    def sense_self(self, rows, which):
        if which == 0:
            return self.energy
        elif which == 3:
            return self.held
        elif which == 4:
            return self.age.astype(np.float32)
        return np.array([1.0], dtype=np.float32)

    def sense_cell(self, rows, element, kind):
        return np.array([self.cell_stock], dtype=np.float32)

    def sense_neigh(self, rows, direction, quantity):
        return np.array([8.0], dtype=np.float32)

    def sense_agent(self, rows, which, quantity):
        return np.array([3.0], dtype=np.float32)

    def sense_held(self, rows, selector, prop):
        return self.held


def test_fallback_vm_arithmetic_and_budget():
    world = MockWorld()
    # Program:
    # 0: SET r0, 10
    # 1: SET r1, 5
    # 2: ADD r2, r0, r1  (r2 = 15)
    # 3: SUB r3, r2, r1  (r3 = 10)
    # 4: CMP_GT r4, r2, r3 (r4 = 1.0)
    # 5: HALT
    prog = np.zeros((1, 8, 4), dtype=np.int16)
    prog[0, 0] = [DEFAULT_OPS["SET"], 0, 10, 0]
    prog[0, 1] = [DEFAULT_OPS["SET"], 1, 5, 0]
    prog[0, 2] = [DEFAULT_OPS["ADD"], 2, 0, 1]
    prog[0, 3] = [DEFAULT_OPS["SUB"], 3, 2, 1]
    prog[0, 4] = [DEFAULT_OPS["CMP_GT"], 4, 2, 3]
    prog[0, 5] = [DEFAULT_OPS["HALT"], 0, 0, 0]

    regs = np.zeros((1, 8), dtype=np.float32)
    pc = np.zeros(1, dtype=np.int32)

    res = fallback_vm_run(prog, regs, pc, world, budget=8)
    assert res["regs"][0, 0] == 10.0
    assert res["regs"][0, 1] == 5.0
    assert res["regs"][0, 2] == 15.0
    assert res["regs"][0, 3] == 10.0
    assert res["regs"][0, 4] == 1.0
    assert res["used"][0] == 6
    assert res["cost"][0] > 0.0


def test_fallback_vm_sensors_and_actuator_request():
    world = MockWorld()
    # Program:
    # 0: SENSE_SELF r0, which=0 (energy)
    # 1: SENSE_CELL r1, elem=0, kind=0
    # 2: EAT 0, 0, 0 (actuator)
    prog = np.zeros((1, 8, 4), dtype=np.int16)
    prog[0, 0] = [DEFAULT_OPS["SENSE_SELF"], 0, 0, 0]
    prog[0, 1] = [DEFAULT_OPS["SENSE_CELL"], 1, 0, 0]
    prog[0, 2] = [DEFAULT_OPS["EAT"], 0, 0, 0]

    regs = np.zeros((1, 8), dtype=np.float32)
    pc = np.zeros(1, dtype=np.int32)

    res = fallback_vm_run(prog, regs, pc, world, budget=8)
    assert res["regs"][0, 0] == 42.0
    assert res["regs"][0, 1] == 12.5
    assert res["action_op"][0] == DEFAULT_OPS["EAT"]
    assert res["used"][0] == 3


def test_toy_world_step_and_physics():
    subsystem = ProgramSubsystem()
    rng = np.random.default_rng(123)
    world = ToyWorld(grid_size=16, initial_agents=5, subsystem=subsystem, rng=rng)

    init_energy = world.energy.copy()
    init_tick = world.tick_count

    # Place agent 0 at known position with known food
    world.pos_x[0] = 5
    world.pos_y[0] = 5
    world.food_grid[5, 5] = 20.0
    world.held[0] = 0.0

    # Give agent 0 a TAKE + EAT program
    world.programs[0, 0] = [DEFAULT_OPS["TAKE"], 0, 0, 0]
    world.programs[0, 1] = [DEFAULT_OPS["EAT"], 0, 0, 0]

    world.step()

    assert world.tick_count == init_tick + 1
    assert world.age[0] == 1
    # Check that food was taken into held
    assert world.held[0] > 0.0

    # Step 2: agent executes EAT, consuming held food and gaining energy
    world.step()
    assert world.energy[0] > init_energy[0]


def test_toy_world_move_grad():
    subsystem = ProgramSubsystem()
    rng = np.random.default_rng(456)
    world = ToyWorld(grid_size=16, initial_agents=1, subsystem=subsystem, rng=rng)

    # Place agent at (8, 8) with low food, but neighbor to East (8, 9) has high food
    world.pos_x[0] = 8
    world.pos_y[0] = 8
    world.food_grid.fill(1.0)
    world.food_grid[8, 9] = 50.0  # East neighbor

    # Program: MOVE_GRAD
    world.programs[0, 0] = [DEFAULT_OPS["MOVE_GRAD"], 0, 0, 0]

    world.step()

    # Agent should have moved East to (8, 9)
    assert world.pos_x[0] == 8
    assert world.pos_y[0] == 9


def test_decompile_and_canonical_hash():
    seeds = fallback_seed_programs()
    forage = seeds["forage"]
    decomp = fallback_decompile(forage)
    assert "SENSE_CELL" in decomp
    assert "EAT" in decomp
    assert "MOVE_GRAD" in decomp

    h1 = fallback_program_hash(forage)
    # Add trailing NOPs and check that canonical hash remains invariant
    padded = np.zeros((32, 4), dtype=np.int16)
    padded[:len(forage)] = forage
    h2 = fallback_program_hash(padded)
    assert h1 == h2


def test_conditions_and_tiny_report(tmp_path):
    subsystem = ProgramSubsystem()

    # Run quick 2-generation test across conditions
    results = run_full_suite(
        generations=2,
        ticks_per_gen=5,
        seeds=(1,),
        conditions=("a", "b", "c"),
        grid_size=16,
        subsystem=subsystem,
    )

    assert "a" in results
    assert "b" in results
    assert "c" in results

    out_file = tmp_path / "test_report.md"
    written = write_experiment_report(results, output_path=out_file)
    assert written.exists()

    text = written.read_text(encoding="ascii")
    assert "# Program Toy World Experiment Report" in text
    assert "Honest Scientific Verdict" in text
    assert "Random (No Grad)" in text
    assert "Seeded Repertoire" in text
    assert "Random + MOVE_GRAD" in text
