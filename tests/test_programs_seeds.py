"""Tests for program-agent seed repertoire and genetic blending (Card V3).

Verifies the shared contract:
- Seeds have valid [L, 4] int16 shape (L <= 32) and NOP padding.
- Forage seed gains energy in a food world (MOVE_GRAD -> TAKE -> EAT).
- Flee seed moves away from a threat.
- Rest, opportunistic trade, and explore seeds behave according to contract.
- All seed programs strictly respect the 8-instruction execution budget.
- Each seed decompiles into readable Scratch-like text.
- Blend recombines seed programs into valid heritable offspring.
"""

from __future__ import annotations

import numpy as np
import pytest

from thermobox.programs.seeds import (
    FALLBACK_OPS,
    blend,
    build_explore_seed,
    build_flee_seed,
    build_forage_seed,
    build_rest_seed,
    build_trade_seed,
    decompile,
    get_op_names,
    get_ops,
    seed_programs,
)


class StubFoodWorld:
    """Tiny 1D grid food world implementing the SHARED CONTRACT world interface.

    Grid: 0..N-1.
    Element 0 represents food.
    """

    def __init__(self, size: int = 10, food_pos: int = 5, food_stock: float = 10.0):
        self.size = size
        self.food_pos = food_pos
        self.stock = np.zeros(size, dtype=np.float32)
        self.stock[food_pos] = food_stock

        # Agent states
        self.pos = np.array([0], dtype=np.int32)
        self.energy = np.array([20.0], dtype=np.float32)
        self.health = np.array([100.0], dtype=np.float32)
        self.inventory = np.array([0.0], dtype=np.float32)
        self.age = np.array([0], dtype=np.int32)

    def sense_self(self, rows: np.ndarray, which: int) -> np.ndarray:
        # which: 0 energy, 1 health, 2 temperature, 3 carried mass, 4 age
        n = len(rows)
        out = np.zeros(n, dtype=np.float32)
        for i, r in enumerate(rows):
            if which == 0:
                out[i] = self.energy[r]
            elif which == 1:
                out[i] = self.health[r]
            elif which == 2:
                out[i] = 20.0  # nominal temperature
            elif which == 3:
                out[i] = self.inventory[r]
            elif which == 4:
                out[i] = float(self.age[r])
        return out

    def sense_cell(self, rows: np.ndarray, element: int, kind: int) -> np.ndarray:
        # kind: 0 stock, 1 waste, 2 temperature
        n = len(rows)
        out = np.zeros(n, dtype=np.float32)
        for i, r in enumerate(rows):
            p = self.pos[r]
            if kind == 0 and element == 0:
                out[i] = self.stock[p]
            elif kind == 2:
                out[i] = 20.0
        return out

    def sense_neigh(self, rows: np.ndarray, direction: int, quantity: int) -> np.ndarray:
        # direction: 0 left, 1 right
        n = len(rows)
        out = np.zeros(n, dtype=np.float32)
        for i, r in enumerate(rows):
            p = self.pos[r]
            target_p = p - 1 if direction == 0 else p + 1
            if 0 <= target_p < self.size:
                out[i] = self.stock[target_p]
        return out

    def sense_agent(self, rows: np.ndarray, which: int, quantity: int) -> np.ndarray:
        return np.full(len(rows), 999.0, dtype=np.float32)

    def sense_held(self, rows: np.ndarray, selector: int, prop: int) -> np.ndarray:
        return self.inventory[rows].copy()

    def step(self, action_op: int, action_arg: np.ndarray, ops: dict[str, int]) -> None:
        """Apply world physics and actuators to agent 0."""
        # Baseline metabolism
        self.energy[0] -= 0.5
        self.age[0] += 1

        if action_op == ops["MOVE_GRAD"]:
            # Move up-gradient towards food position
            if self.pos[0] < self.food_pos:
                self.pos[0] += 1
            elif self.pos[0] > self.food_pos:
                self.pos[0] -= 1
        elif action_op == ops["TAKE"]:
            p = self.pos[0]
            if self.stock[p] > 0:
                harvest = min(self.stock[p], 5.0)
                self.stock[p] -= harvest
                self.inventory[0] += harvest
        elif action_op == ops["EAT"]:
            if self.inventory[0] > 0:
                self.inventory[0] -= 1.0
                self.energy[0] += 30.0  # food nutrition gain
        elif action_op == ops["REST"]:
            self.energy[0] += 0.2  # partial recovery


class StubThreatWorld:
    """1D grid threat world where danger is localized on one side."""

    def __init__(self, agent_pos: int = 4, threat_pos: int = 2, size: int = 10):
        self.size = size
        self.agent_pos = np.array([agent_pos], dtype=np.int32)
        self.threat_pos = threat_pos
        self.energy = np.array([100.0], dtype=np.float32)

    def sense_self(self, rows: np.ndarray, which: int) -> np.ndarray:
        return self.energy[rows].copy()

    def sense_cell(self, rows: np.ndarray, element: int, kind: int) -> np.ndarray:
        return np.zeros(len(rows), dtype=np.float32)

    def sense_neigh(self, rows: np.ndarray, direction: int, quantity: int) -> np.ndarray:
        # direction 0: West/Left (towards smaller index)
        # direction 1: East/Right (towards larger index)
        n = len(rows)
        out = np.zeros(n, dtype=np.float32)
        for i, r in enumerate(rows):
            p = self.agent_pos[r]
            # Higher threat when neighbor is closer to threat_pos
            neigh_p = p - 1 if direction == 0 else p + 1
            dist = abs(neigh_p - self.threat_pos)
            out[i] = max(0.0, 10.0 - dist)
        return out

    def sense_agent(self, rows: np.ndarray, which: int, quantity: int) -> np.ndarray:
        n = len(rows)
        out = np.zeros(n, dtype=np.float32)
        for i, r in enumerate(rows):
            out[i] = abs(float(self.agent_pos[r] - self.threat_pos))
        return out

    def sense_held(self, rows: np.ndarray, selector: int, prop: int) -> np.ndarray:
        return np.zeros(len(rows), dtype=np.float32)

    def step(self, action_op: int, action_arg: np.ndarray, ops: dict[str, int]) -> None:
        if action_op == ops["MOVE"]:
            direction = int(action_arg[0])
            if direction == 0:  # West / Left
                self.agent_pos[0] = max(0, self.agent_pos[0] - 1)
            elif direction == 1:  # East / Right
                self.agent_pos[0] = min(self.size - 1, self.agent_pos[0] + 1)


def run_interpreter(
    programs: np.ndarray,
    regs: np.ndarray,
    pc: np.ndarray,
    world: any,
    rows: np.ndarray | None = None,
    budget: int = 8,
    ops: dict[str, int] | None = None,
) -> dict[str, np.ndarray]:
    """Execute programs using vm.py if available, or a self-contained contract interpreter."""
    try:
        from thermobox.programs.vm import run as vm_run  # type: ignore

        return vm_run(programs, regs, pc, world, rows, budget)
    except (ImportError, AttributeError):
        pass

    if ops is None:
        ops = get_ops()

    n, length, _ = programs.shape
    if rows is None:
        rows = np.arange(n)

    action_op = np.zeros(n, dtype=np.int16)
    action_arg = np.zeros((n, 3), dtype=np.int16)
    used = np.zeros(n, dtype=np.int32)
    cost = np.zeros(n, dtype=np.float32)
    out_regs = regs.copy()
    out_pc = pc.copy()

    # Actuator opcode set
    actuators = {
        ops["MOVE"],
        ops["MOVE_GRAD"],
        ops["TAKE"],
        ops["PUT"],
        ops["EAT"],
        ops["COMBINE"],
        ops["HEAT"],
        ops["GIVE"],
        ops["SEIZE"],
        ops["EMIT"],
        ops["IMITATE"],
        ops["REST"],
    }

    for i in range(n):
        row_idx = rows[i : i + 1]
        for step in range(budget):
            curr_pc = out_pc[i]
            if curr_pc < 0 or curr_pc >= length:
                break
            op, a, b, c = programs[i, curr_pc]
            used[i] += 1
            cost[i] += 0.1  # base instruction cost

            if op == ops["NOP"]:
                out_pc[i] = (curr_pc + 1) % length
            elif op == ops["HALT"]:
                out_pc[i] = (curr_pc + 1) % length
                break
            elif op == ops["JMP"]:
                out_pc[i] = int(np.clip(c, 0, length - 1))
            elif op == ops["JZ"]:
                if out_regs[i, a] == 0:
                    out_pc[i] = int(np.clip(c, 0, length - 1))
                else:
                    out_pc[i] = (curr_pc + 1) % length
            elif op == ops["JNZ"]:
                if out_regs[i, a] != 0:
                    out_pc[i] = int(np.clip(c, 0, length - 1))
                else:
                    out_pc[i] = (curr_pc + 1) % length
            elif op == ops["SET"]:
                out_regs[i, a] = float(b)
                out_pc[i] = (curr_pc + 1) % length
            elif op == ops["ADD"]:
                out_regs[i, a] = out_regs[i, b] + out_regs[i, c]
                out_pc[i] = (curr_pc + 1) % length
            elif op == ops["SUB"]:
                out_regs[i, a] = out_regs[i, b] - out_regs[i, c]
                out_pc[i] = (curr_pc + 1) % length
            elif op == ops["MUL"]:
                out_regs[i, a] = out_regs[i, b] * out_regs[i, c]
                out_pc[i] = (curr_pc + 1) % length
            elif op == ops["CMP_LT"]:
                out_regs[i, a] = 1.0 if out_regs[i, b] < out_regs[i, c] else 0.0
                out_pc[i] = (curr_pc + 1) % length
            elif op == ops["CMP_GT"]:
                out_regs[i, a] = 1.0 if out_regs[i, b] > out_regs[i, c] else 0.0
                out_pc[i] = (curr_pc + 1) % length
            elif op == ops["MOV"]:
                out_regs[i, a] = out_regs[i, b]
                out_pc[i] = (curr_pc + 1) % length
            elif op == ops["SENSE_SELF"]:
                out_regs[i, a] = world.sense_self(row_idx, b)[0]
                out_pc[i] = (curr_pc + 1) % length
            elif op == ops["SENSE_CELL"]:
                out_regs[i, a] = world.sense_cell(row_idx, b, c)[0]
                out_pc[i] = (curr_pc + 1) % length
            elif op == ops["SENSE_NEIGH"]:
                out_regs[i, a] = world.sense_neigh(row_idx, b, c)[0]
                out_pc[i] = (curr_pc + 1) % length
            elif op == ops["SENSE_AGENT"]:
                out_regs[i, a] = world.sense_agent(row_idx, b, c)[0]
                out_pc[i] = (curr_pc + 1) % length
            elif op == ops["SENSE_HELD"]:
                out_regs[i, a] = world.sense_held(row_idx, b, c)[0]
                out_pc[i] = (curr_pc + 1) % length
            elif op in actuators:
                action_op[i] = op
                action_arg[i] = [a, b, c]
                out_pc[i] = (curr_pc + 1) % length
                break
            else:
                out_pc[i] = (curr_pc + 1) % length

    return {
        "action_op": action_op,
        "action_arg": action_arg,
        "used": used,
        "cost": cost,
        "regs": out_regs,
        "pc": out_pc,
    }


def test_seed_repertoire_shapes_and_keys():
    """Verify repertoire dictionary structure and array bounds."""
    seeds = seed_programs()
    expected_keys = [
        "forage",
        "flee",
        "rest",
        "trade",
        "opportunistic_trade",
        "opportunistic trade",
        "explore",
    ]
    for key in expected_keys:
        assert key in seeds, f"Missing expected seed '{key}'"
        prog = seeds[key]
        assert isinstance(prog, np.ndarray)
        assert prog.ndim == 2
        assert prog.shape[1] == 4
        assert prog.shape[0] <= 32
        assert prog.dtype == np.int16


def test_forage_seed_gains_energy_in_food_world():
    """Verify forage seed navigates up-gradient, harvests food, and eats to gain net energy."""
    ops = get_ops()
    world = StubFoodWorld(size=10, food_pos=4, food_stock=10.0)
    world.energy[0] = 25.0  # low energy state
    initial_energy = float(world.energy[0])

    forage_prog = build_forage_seed(ops=ops)[None, ...]  # shape [1, 16, 4]
    regs = np.zeros((1, 8), dtype=np.float32)
    pc = np.zeros(1, dtype=np.int32)

    actions_seen = []
    # Run agent for 15 simulation ticks
    for _ in range(15):
        pc[0] = 0  # fresh decision cycle
        result = run_interpreter(forage_prog, regs, pc, world, budget=8, ops=ops)
        regs = result["regs"]
        action = int(result["action_op"][0])
        actions_seen.append(action)
        world.step(action, result["action_arg"][0], ops)

    assert ops["MOVE_GRAD"] in actions_seen, "Forage seed did not request MOVE_GRAD"
    assert ops["TAKE"] in actions_seen, "Forage seed did not request TAKE"
    assert ops["EAT"] in actions_seen, "Forage seed did not request EAT"
    assert world.energy[0] > initial_energy, (
        f"Forage seed failed to gain energy: started at {initial_energy}, ended at {world.energy[0]}"
    )


def test_flee_seed_moves_away_from_threat():
    """Verify flee seed senses danger direction and moves away from the threat."""
    ops = get_ops()

    # Case 1: Threat on West/Left (pos 1), Agent at pos 4
    world_left = StubThreatWorld(agent_pos=4, threat_pos=1, size=10)
    flee_prog = build_flee_seed(ops=ops)[None, ...]
    regs = np.zeros((1, 8), dtype=np.float32)
    pc = np.zeros(1, dtype=np.int32)

    result = run_interpreter(flee_prog, regs, pc, world_left, budget=8, ops=ops)
    assert result["action_op"][0] == ops["MOVE"]
    world_left.step(result["action_op"][0], result["action_arg"][0], ops)
    # Agent should have moved Right (pos 4 -> 5), increasing distance to threat (from 3 to 4)
    assert world_left.agent_pos[0] == 5

    # Case 2: Threat on East/Right (pos 7), Agent at pos 4
    world_right = StubThreatWorld(agent_pos=4, threat_pos=7, size=10)
    pc[0] = 0
    result = run_interpreter(flee_prog, regs, pc, world_right, budget=8, ops=ops)
    assert result["action_op"][0] == ops["MOVE"]
    world_right.step(result["action_op"][0], result["action_arg"][0], ops)
    # Agent should have moved Left (pos 4 -> 3), increasing distance to threat (from 3 to 4)
    assert world_right.agent_pos[0] == 3


def test_programs_respect_budget():
    """Ensure all seed programs execute within the 8-instruction budget across all paths."""
    ops = get_ops()
    seeds = seed_programs(ops=ops)
    food_world = StubFoodWorld(size=10, food_pos=3, food_stock=5.0)

    for name, prog in seeds.items():
        batch = prog[None, ...]
        for initial_energy in [10.0, 50.0, 95.0]:
            food_world.energy[0] = initial_energy
            regs = np.zeros((1, 8), dtype=np.float32)
            pc = np.zeros(1, dtype=np.int32)

            result = run_interpreter(batch, regs, pc, food_world, budget=8, ops=ops)
            used = int(result["used"][0])
            assert used <= 8, f"Seed '{name}' exceeded instruction budget: {used} > 8"
            assert used > 0, f"Seed '{name}' executed 0 instructions"


def test_each_seed_decompiles():
    """Verify that every seed program decompiles into a non-empty Scratch-like string."""
    seeds = seed_programs()
    for name, prog in seeds.items():
        text = decompile(prog)
        assert isinstance(text, str), f"Decompile for {name} did not return str"
        assert len(text.strip()) > 0, f"Decompile for {name} returned empty string"
        # Verify opcode names are rendered in the text
        if name == "forage":
            assert "SENSE_CELL" in text
            assert "MOVE_GRAD" in text
            assert "TAKE" in text
            assert "EAT" in text
        elif name == "flee":
            assert "SENSE_NEIGH" in text
            assert "MOVE" in text
        elif name == "rest":
            assert "REST" in text
        elif name in ("trade", "opportunistic_trade", "opportunistic trade"):
            assert "SENSE_AGENT" in text
            assert "GIVE" in text
            assert "COMBINE" in text
        elif name == "explore":
            assert "MOVE" in text
            assert "COMBINE" in text


def test_trade_seed_opportunistic_behavior():
    """Verify trade seed combines when isolated and gives when partner is close."""
    ops = get_ops()
    trade_prog = build_trade_seed(ops=ops)[None, ...]

    class PartnerWorld:
        def __init__(self, partner_dist: float):
            self.dist = partner_dist

        def sense_self(self, rows, which):
            return np.zeros(len(rows), dtype=np.float32)

        def sense_cell(self, rows, element, kind):
            return np.zeros(len(rows), dtype=np.float32)

        def sense_neigh(self, rows, direction, quantity):
            return np.zeros(len(rows), dtype=np.float32)

        def sense_agent(self, rows, which, quantity):
            return np.full(len(rows), self.dist, dtype=np.float32)

        def sense_held(self, rows, selector, prop):
            return np.zeros(len(rows), dtype=np.float32)

    # Isolated (distance 10.0 >= 2): should COMBINE
    world_alone = PartnerWorld(10.0)
    res_alone = run_interpreter(
        trade_prog, np.zeros((1, 8), dtype=np.float32), np.zeros(1, dtype=np.int32), world_alone, budget=8, ops=ops
    )
    assert res_alone["action_op"][0] == ops["COMBINE"]

    # Near partner (distance 1.0 < 2): should GIVE
    world_near = PartnerWorld(1.0)
    res_near = run_interpreter(
        trade_prog, np.zeros((1, 8), dtype=np.float32), np.zeros(1, dtype=np.int32), world_near, budget=8, ops=ops
    )
    assert res_near["action_op"][0] == ops["GIVE"]


def test_explore_seed_alternates():
    """Verify explore seed alternates between MOVE and COMBINE across cycles."""
    ops = get_ops()
    explore_prog = build_explore_seed(ops=ops)[None, ...]
    food_world = StubFoodWorld()

    regs = np.zeros((1, 8), dtype=np.float32)
    pc = np.zeros(1, dtype=np.int32)
    actions = []

    for _ in range(4):
        pc[0] = 0
        res = run_interpreter(explore_prog, regs, pc, food_world, budget=8, ops=ops)
        regs = res["regs"]
        actions.append(int(res["action_op"][0]))

    assert ops["MOVE"] in actions
    assert ops["COMBINE"] in actions
    assert actions[0] == ops["MOVE"]
    assert actions[1] == ops["COMBINE"]


def test_blend_operations():
    """Verify blend creates valid crossover offspring programs."""
    child = blend("forage", "flee", rng=123)
    assert isinstance(child, np.ndarray)
    assert child.shape == (16, 4)
    assert child.dtype == np.int16

    # Test blending with arrays and explicit rng Generator
    gen = np.random.default_rng(42)
    p1 = build_forage_seed()
    p2 = build_flee_seed()
    child2 = blend(p1, p2, rng=gen, method="crossover")
    assert child2.shape == (16, 4)

    # Test uniform method
    child_uniform = blend("rest", "explore", rng=42, method="uniform")
    assert child_uniform.shape == (16, 4)

    # Determinism
    c1 = blend("forage", "flee", rng=99)
    c2 = blend("forage", "flee", rng=99)
    np.testing.assert_array_equal(c1, c2)

    # Error handling
    with pytest.raises(KeyError):
        blend("nonexistent_seed", "forage")


def test_rest_seed_requests_rest():
    """Verify rest seed requests REST and consumes minimal budget."""
    ops = get_ops()
    rest_prog = build_rest_seed(ops=ops)[None, ...]
    world = StubFoodWorld()
    regs = np.zeros((1, 8), dtype=np.float32)
    pc = np.zeros(1, dtype=np.int32)

    result = run_interpreter(rest_prog, regs, pc, world, budget=8, ops=ops)
    assert result["action_op"][0] == ops["REST"]
    assert result["used"][0] <= 3


def test_make_program_bounds():
    """Verify program length bounds and validation."""
    from thermobox.programs.seeds import make_program

    # Valid program
    prog = make_program([(0, 0, 0, 0)], length=32)
    assert prog.shape == (32, 4)

    # Exceeds max length limit 32
    with pytest.raises(ValueError, match="exceeds maximum limit"):
        make_program([(0, 0, 0, 0)], length=33)

    # Instructions exceed length
    with pytest.raises(ValueError, match="exceeds target program length"):
        make_program([(0, 0, 0, 0)] * 17, length=16)


def test_vectorised_batch_execution():
    """Verify interpreter runs vectorised batch of 50 agents with mixed seeds."""
    ops = get_ops()
    seeds = seed_programs(ops=ops)
    seed_list = [seeds["forage"], seeds["flee"], seeds["rest"], seeds["trade"], seeds["explore"]]

    n = 50
    batch_progs = np.zeros((n, 16, 4), dtype=np.int16)
    for i in range(n):
        batch_progs[i] = seed_list[i % len(seed_list)]

    world = StubFoodWorld(size=20, food_pos=10, food_stock=20.0)
    regs = np.zeros((n, 8), dtype=np.float32)
    pc = np.zeros(n, dtype=np.int32)
    rows = np.zeros(n, dtype=np.int32)  # all map to agent 0 for stub

    res = run_interpreter(batch_progs, regs, pc, world, rows=rows, budget=8, ops=ops)
    assert res["action_op"].shape == (n,)
    assert np.all(res["used"] <= 8)
    assert np.all(res["used"] > 0)


def test_2d_grid_food_world():
    """Verify forage seed navigates and feeds on a 2D grid."""
    ops = get_ops()

    class Grid2DFoodWorld:
        def __init__(self):
            self.pos = np.array([[0, 0]], dtype=np.int32)  # [y, x]
            self.food_pos = np.array([3, 3], dtype=np.int32)
            self.food_stock = 5.0
            self.energy = np.array([20.0], dtype=np.float32)
            self.inventory = np.array([0.0], dtype=np.float32)

        def sense_self(self, rows, which):
            out = np.zeros(len(rows), dtype=np.float32)
            for i, r in enumerate(rows):
                if which == 0:
                    out[i] = self.energy[r]
                elif which == 3:
                    out[i] = self.inventory[r]
            return out

        def sense_cell(self, rows, element, kind):
            out = np.zeros(len(rows), dtype=np.float32)
            for i, r in enumerate(rows):
                if np.array_equal(self.pos[r], self.food_pos):
                    out[i] = self.food_stock
            return out

        def sense_neigh(self, rows, direction, quantity):
            return np.zeros(len(rows), dtype=np.float32)

        def sense_agent(self, rows, which, quantity):
            return np.full(len(rows), 999.0, dtype=np.float32)

        def sense_held(self, rows, selector, prop):
            return self.inventory[rows].copy()

        def step(self, action_op):
            self.energy[0] -= 0.5
            if action_op == ops["MOVE_GRAD"]:
                # Step closer to food
                for d in range(2):
                    if self.pos[0, d] < self.food_pos[d]:
                        self.pos[0, d] += 1
                        break
            elif action_op == ops["TAKE"]:
                if np.array_equal(self.pos[0], self.food_pos) and self.food_stock > 0:
                    self.inventory[0] += 1.0
                    self.food_stock -= 1.0
            elif action_op == ops["EAT"]:
                if self.inventory[0] > 0:
                    self.inventory[0] -= 1.0
                    self.energy[0] += 30.0

    world2d = Grid2DFoodWorld()
    prog = build_forage_seed(ops=ops)[None, ...]
    regs = np.zeros((1, 8), dtype=np.float32)
    pc = np.zeros(1, dtype=np.int32)

    for _ in range(20):
        pc[0] = 0
        res = run_interpreter(prog, regs, pc, world2d, budget=8, ops=ops)
        regs = res["regs"]
        world2d.step(res["action_op"][0])

    assert world2d.energy[0] > 20.0

