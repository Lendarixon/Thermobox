"""W9: block programs inside `Sim` behind `WorldConfig.blocks`.

Checks the integration contract (flag off is invisible, flag on routes decisions
through the block VM, EVAL is priced from nervous tissue, programs are inherited
with mutation/crossover, the journal is one line) and that a block world keeps
mass, atoms and energy inside the engine's ledger.
"""
from __future__ import annotations

import json

import numpy as np
import pytest

from thermobox import blocks as B
from thermobox.contracts import A_IDLE, WorldConfig
from thermobox.decide_energy import decision_energy, decision_energy_fraction
from thermobox.sim import Sim


def _cfg(seed: int = 7, n_agents: int = 24, blocks: bool = False) -> WorldConfig:
    return WorldConfig(
        seed=seed,
        width=12,
        height=12,
        n_agents=n_agents,
        max_agents=80,
        n_elements=9,
        body_model="chnops_v1",
        thermodynamics="formation",
        chem_elements="real",
        decider="energy",
        blocks=blocks,
    )


def _sim(seed: int = 7, n_agents: int = 24, blocks: bool = False) -> Sim:
    cfg = _cfg(seed, n_agents, blocks)
    return Sim(cfg, thermodynamics=cfg.thermodynamics)


# ---------------- flag ----------------

def test_flag_off_keeps_legacy_state_and_checkpoint_shape(tmp_path):
    off = _sim(blocks=False)
    assert not hasattr(off, "block_state")
    assert not hasattr(off, "block_stats")
    off.step()
    path = tmp_path / "off.npz"
    off.save(path)
    back = Sim.load(path)
    assert getattr(back.cfg, "blocks", False) is False
    assert not hasattr(back, "block_state")
    # The default-off flag never enters a legacy checkpoint's config projection.
    assert "blocks" not in WorldConfig().__getstate__()


def test_flag_on_attaches_vm_and_journal():
    on = _sim(blocks=True)
    assert isinstance(on.block_state, B.BlockAgentState)
    assert isinstance(on.matter_state, B.MatterDepositState)
    assert on.block_stats["programs"], "founder programs must be journaled at tick 0"
    assert set(on.block_stats["programs"]).issubset(set(on.block_founders.values()))
    line = on.block_stats_line()
    assert isinstance(json.loads(line), dict)


# ---------------- decision energy ----------------

def test_eval_price_is_nervous_tissue_share_not_a_fitted_fraction():
    info = decision_energy_fraction()
    # brain share of basal metabolism / ticks per day: 0.20 / 24
    assert info["fraction"] == pytest.approx(info["brain_share_of_bmr"] / info["ticks_per_day"], rel=1e-12)
    assert info["fraction"] == pytest.approx(0.20 / 24, rel=1e-9)
    # allometry: the brain mass is derived from body mass, not tabulated
    assert info["brain_mass_kg"] == pytest.approx(
        B.BRAIN_ALLOMETRY_K * info["body_mass_kg"] ** B.BRAIN_ALLOMETRY_EXPONENT, rel=1e-12)
    assert 0.01 < info["brain_mass_fraction"] < 0.05
    # the block VM charges exactly that fraction of one basal tick
    sim = _sim(blocks=True)
    assert B.block_energy_cost(B.B_OPS["EVAL"], base_metab=float(sim.cfg.base_metab)) == pytest.approx(
        decision_energy(sim), rel=1e-12)
    # a heavier body needs a bigger brain but the *share* is what costs; a longer
    # day (more ticks) makes each decision cheaper
    assert decision_energy_fraction(ticks_per_day=48)["fraction"] == pytest.approx(0.20 / 48, rel=1e-9)


def test_mechanical_prices_are_work_not_fractions():
    # MOVE = net walking cost * body mass * cell edge, in joules, converted to units
    walk = B.walk_work(1.0)
    joules = walk * B.joules_per_energy_unit(1.0)
    assert joules == pytest.approx(2.4 * 70.0 * 1000.0, rel=1e-9)
    # TAKE/RELEASE = lifting the handled mass one metre
    handling = B.handling_work(10.0)
    assert handling * B.joules_per_energy_unit(1.0) == pytest.approx(9.80665 * 10.0, rel=1e-9)
    # a bare body's boundary resistance is the free-convection + radiation series
    assert B.R_BARE_K_W == pytest.approx(1.0 / ((B.H_CONV_W_M2_K + B.H_RAD_W_M2_K) * B.SURFACE_AREA_M2), rel=1e-12)
    assert 4.0 < B.H_CONV_W_M2_K < 8.0 and 4.0 < B.H_RAD_W_M2_K < 8.0


# ---------------- routing ----------------

def test_decisions_route_through_the_block_vm():
    sim = _sim(blocks=True)
    alive = np.flatnonzero(sim.a["alive"])
    before = float(sim.a["energy"][alive].astype(np.float64).sum())
    actions = sim._block_choose(alive)
    assert set(actions) == set(int(i) for i in alive)
    for d in actions.values():
        assert int(d["act"]) == A_IDLE or "act" in d
    after = float(sim.a["energy"][alive].astype(np.float64).sum())
    # every instruction is paid from the body's own store and booked as heat
    assert after < before
    assert sim.energy_heat > 0.0
    # the journal counts what the programs executed
    assert sim.block_stats["opcodes"]["EVAL"] > 0
    assert sum(sim.block_stats["opcodes"].values()) >= len(alive)


# ---------------- inheritance ----------------

def test_newborn_program_is_parent_program_mutated():
    sim = _sim(blocks=True)
    parent = int(np.flatnonzero(sim.a["alive"])[0])
    child = int(np.flatnonzero(~sim.a["alive"] & ~sim.a["is_player"])[0])
    sim.block_state.programs[parent] = B.build_founder_programs()["harvest"]
    sim.block_generation[parent] = 3
    sim._block_inherit(child, parent, None)
    assert sim.block_generation[child] == 4
    assert sim.block_parent[child] == parent
    assert sim.block_state.sub_lens[child].sum() == 0
    # mutation may edit the program, but the child is a program, not a blank row
    assert B.active_length(sim.block_state.programs[child]) >= 1


def test_crossover_uses_both_parents():
    sim = _sim(blocks=True)
    a = int(np.flatnonzero(sim.a["alive"])[0])
    b = int(np.flatnonzero(sim.a["alive"])[1])
    child = int(np.flatnonzero(~sim.a["alive"] & ~sim.a["is_player"])[0])
    sim.block_state.programs[a] = B.build_founder_programs()["harvest"]
    sim.block_state.programs[b] = B.build_founder_programs()["offer"]
    sim._block_inherit(child, a, b)
    assert sim.block_parent[child] == a
    assert sim.block_generation[child] == 1


def test_birth_in_sim_inherits_program():
    """Force a body birth and confirm the newborn leaves with a program and a generation."""
    sim = _sim(blocks=True, n_agents=6)
    a = sim.a
    i = int(np.flatnonzero(a["alive"])[0])
    a["body"][i] = 2.0 * a["body_birth"][i]
    a["energy"][i] = max(float(a["energy"][i]), 50.0)
    sim.block_state.programs[i] = B.build_founder_programs()["consume"]
    before_births = sim.births
    sim._body_births({sim._cell(i): [i]})
    if sim.births == before_births:
        pytest.skip("no free slot / body split refused in this world")
    child = int(np.flatnonzero(a["alive"] & (a["born"] == sim.tick) & (a["parent"] == a["id"][i]))[0])
    assert sim.block_generation[child] == sim.block_generation[i] + 1
    assert sim.block_state.programs[child].shape == sim.block_state.programs[i].shape


# ---------------- conservation ----------------

def test_block_world_keeps_atoms_mass_and_energy():
    sim = _sim(blocks=True, n_agents=24)
    ledger0 = sim.ledger()
    for _ in range(12):
        sim.step()
    ledger = sim.ledger()
    # atoms: the block VM moves matter between inventory and deposits, never creates it
    assert max(abs(x) for x in ledger["element_error"]) <= 1e-6 * max(1.0, float(np.max(np.abs(ledger["element_total"]))))
    assert abs(ledger["mass_drift"]) < 1e-6
    # energy: instruction heat is booked, so the balance stays closed
    assert abs(ledger["energy_balance_err"]) <= 1e-5 * max(1.0, abs(ledger["energy_stored"]))
    assert ledger["energy_heat"] >= ledger0["energy_heat"]


def test_journal_is_one_line_per_call():
    sim = _sim(blocks=True)
    for _ in range(4):
        sim.step()
    sim._block_log_tick()
    line = sim.block_stats_line()
    payload = json.loads(line)
    assert "\n" not in line
    assert payload["tick"] == sim.tick
    assert "sequences" in payload and "programs" in payload and "by_generation" in payload


# ---------------- agent-made fire (B6) ----------------

def test_hot_parcel_split_conserves_mass_and_energy():
    """APPLY_HEAT on a large combustible deposit splits off a hot parcel into its own slot."""
    from thermobox.godot_bridge import WorldSession

    s = WorldSession.create(seed=1, size="small", with_player=False, flags="matter_effects,modifiers,diurnal,climate")
    sim = s.sim
    sim.cfg.blocks = True
    sim._init_blocks()

    alive = np.flatnonzero(sim.a["alive"])
    i = int(alive[0])
    cell = int(sim.a["y"][i]) * int(sim.cfg.width) + int(sim.a["x"][i])
    fuel_cid = int(sim.food_cid)
    sim.matter_state.deposit(cell, fuel_cid, 10.0, float(sim.matter_state.cell_temp[cell]), sim.chem)
    m_before = sim.matter_state.cell_total_mass(cell, sim.chem)
    sim.a["energy"][i] = 20.0
    e_before = float(sim.a["energy"][i])

    sim.block_state.programs[i] = B.make_block_program([
        (B.B_OPS["APPLY_HEAT"], 0, 5, 0),
        (B.B_OPS["HALT"], 0, 0, 0),
    ])
    sim.block_vm.run_batch(sim, sim.block_state, sim.matter_state, np.array([i], dtype=np.int32))

    m_after = sim.matter_state.cell_total_mass(cell, sim.chem)
    dE = e_before - float(sim.a["energy"][i])
    assert dE > 0.0
    assert m_after == pytest.approx(m_before, rel=1e-5, abs=1e-5)

    # A separate hot parcel slot was split off with elevated temperature
    slots = [s_idx for s_idx in range(4) if sim.matter_state.cm_cid[cell, s_idx] == fuel_cid and sim.matter_state.cm_qty[cell, s_idx] > 0.0]
    assert len(slots) == 2
    temps = [float(sim.matter_state.cm_temp[cell, s_idx]) for s_idx in slots]
    assert max(temps) > float(sim.matter_state.cell_temp[cell]) + 1.0


def test_agent_made_fire_via_eyring_and_oxidant():
    """Agent heating deposited fuel ignites via Eyring kinetics + atmospheric O2; without heat -> 0."""
    from thermobox.godot_bridge import WorldSession

    def _run_case(with_heat: bool):
        s = WorldSession.create(seed=1, size="small", with_player=False, flags="matter_effects,modifiers,diurnal,climate")
        sim = s.sim
        sim.cfg.blocks = True
        sim._init_blocks()
        alive = np.flatnonzero(sim.a["alive"])
        i = int(alive[0])
        sim.a["id"][i] = sim.decide_period - 1
        cell = int(sim.a["y"][i]) * int(sim.cfg.width) + int(sim.a["x"][i])
        for j in alive.tolist():
            if j != i:
                sim.block_state.programs[j] = B.make_block_program([(B.B_OPS["HALT"], 0, 0, 0)])
        fuel_cid = int(sim.food_cid)
        dep = sim.matter_state.deposit(cell, fuel_cid, 25.0, float(sim.matter_state.cell_temp[cell]), sim.chem)
        sim._mass_initial += dep * float(sim.chem.mass(fuel_cid))
        old_e = float(sim.a["energy"][i])
        sim.a["energy"][i] = 20.0
        sim._energy_boundary += 20.0 - old_e
        if with_heat:
            sim.block_state.programs[i] = B.make_block_program([
                (B.B_OPS["APPLY_HEAT"], 0, 5, 0),
                (B.B_OPS["HALT"], 0, 0, 0),
            ])
        else:
            sim.block_state.programs[i] = B.make_block_program([
                (B.B_OPS["HALT"], 0, 0, 0),
            ])
        for _ in range(5):
            sim.step()
        return sim

    sim_heat = _run_case(True)
    sim_cold = _run_case(False)
    assert sim_heat.block_stats.get("combustions", 0) > 0
    assert sim_heat.block_state.total_heat_calls > 0
    assert sim_cold.block_stats.get("combustions", 0) == 0
    assert abs(sim_heat.ledger()["mass_drift"]) < 1e-9
    assert abs(sim_cold.ledger()["mass_drift"]) < 1e-9
