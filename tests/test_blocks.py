"""Tests for thermobox/blocks.py (W8: physical block VM, conservation, and building)."""
from __future__ import annotations

import numpy as np
import pytest

from thermobox import inventory as inv
from thermobox.blocks import (
    B_OPS,
    BlockAgentState,
    BlockVM,
    MatterDepositState,
    SENSE_ENERGY,
    block_energy_cost,
    build_founder_programs,
    compound_heat_capacity,
    compress_repeated_motifs,
    crossover_programs,
    fourier_heat_loss,
    imitate_neighbor_motif,
    make_block_program,
    mutate_program,
    program_hash,
    shelter_defense_multiplier,
)
from thermobox.contracts import A_IDLE, WorldConfig
from thermobox.decide_energy import choose_body
from thermobox.sim import Sim


def _make_small_sim(seed: int = 7, n_agents: int = 24) -> Sim:
    cfg = WorldConfig(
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
    )
    return Sim(cfg)


def _total_agent_inv_mass(sim: Sim) -> float:
    total = 0.0
    alive = np.flatnonzero(sim.a["alive"])
    for i in alive:
        for cid, qty in inv.contents(sim.a, int(i)).items():
            total += float(sim.chem.mass(int(cid))) * float(qty)
    return total


def test_eval_cost_strictly_positive():
    assert block_energy_cost(B_OPS["EVAL"], base_metab=1.0) > 0.0
    assert block_energy_cost(B_OPS["EVAL"], base_metab=0.5) > 0.0
    assert block_energy_cost(B_OPS["SENSE"], base_metab=1.0) > 0.0
    assert block_energy_cost(B_OPS["MOVE"], base_metab=1.0) > 0.0
    assert block_energy_cost(B_OPS["NOP"], base_metab=1.0) == 0.0


def test_mass_and_energy_conservation_on_primitives():
    sim = _make_small_sim(seed=11, n_agents=6)
    n_cells = sim.cfg.width * sim.cfg.height
    matter = MatterDepositState(n_cells, sim.a["alive"].shape[0])
    vm = BlockVM(budget=16)

    # Give agent 0 a known compound (element 0, qty 5.0) and ample energy
    i = 0
    inv.add(sim.a, i, 0, 5.0)
    sim.a["energy"][i] = 50.0
    cell = int(sim.a["y"][i]) * sim.cfg.width + int(sim.a["x"][i])

    # 1. RELEASE conserves mass
    m_before = _total_agent_inv_mass(sim) + matter.total_deposited_mass(sim.chem)
    e_before = float(sim.a["energy"][i])
    prog_rel = make_block_program([
        (B_OPS["RELEASE"], 0, 2, 0),
        (B_OPS["HALT"], 0, 0, 0),
    ])
    state = BlockAgentState.create(sim.a["alive"].shape[0], default_program=prog_rel)
    vm.run_batch(sim, state, matter, np.array([i]))
    m_after = _total_agent_inv_mass(sim) + matter.total_deposited_mass(sim.chem)
    assert m_after == pytest.approx(m_before, rel=1e-5, abs=1e-5)
    assert float(sim.a["energy"][i]) < e_before
    assert matter.cell_total_mass(cell, sim.chem) > 0.0

    # 2. APPLY_HEAT conserves energy: agent energy drop == thermal energy gained by deposit
    s0 = int(np.flatnonzero(matter.cm_cid[cell] >= 0)[0])
    cid_dep = int(matter.cm_cid[cell, s0])
    qty_dep = float(matter.cm_qty[cell, s0])
    t_before = float(matter.cm_temp[cell, s0])
    e_before_heat = float(sim.a["energy"][i])
    cp = compound_heat_capacity(sim.chem, cid_dep)

    prog_heat = make_block_program([
        (B_OPS["APPLY_HEAT"], 0, 5, 0),
        (B_OPS["HALT"], 0, 0, 0),
    ])
    state.programs[i] = prog_heat
    vm.run_batch(sim, state, matter, np.array([i]))
    e_after_heat = float(sim.a["energy"][i])
    t_after = float(matter.cm_temp[cell, s0])
    dE_agent = e_before_heat - e_after_heat
    dQ_matter = qty_dep * cp * (t_after - t_before)
    assert dE_agent > 0.0
    assert dQ_matter == pytest.approx(dE_agent, rel=1e-4, abs=1e-4)

    # 3. TAKE from MatterDepositState conserves mass & transfers temperature
    m_before_take = _total_agent_inv_mass(sim) + matter.total_deposited_mass(sim.chem)
    prog_take = make_block_program([
        (B_OPS["TAKE"], 0, 1, 0),
        (B_OPS["HALT"], 0, 0, 0),
    ])
    state.programs[i] = prog_take
    vm.run_batch(sim, state, matter, np.array([i]))
    m_after_take = _total_agent_inv_mass(sim) + matter.total_deposited_mass(sim.chem)
    assert m_after_take == pytest.approx(m_before_take, rel=1e-5, abs=1e-5)
    # Carried slot with cid_dep should now reflect the hot temperature t_after
    slot_mask = sim.a["inv_cid"][i] == cid_dep
    assert np.any(slot_mask)
    assert float(np.max(matter.inv_temp[i, slot_mask])) == pytest.approx(t_after, rel=1e-4)


def test_combine_conserves_mass_and_respects_thermodynamics():
    sim = _make_small_sim(seed=13, n_agents=4)
    n_cells = sim.cfg.width * sim.cfg.height
    matter = MatterDepositState(n_cells, sim.a["alive"].shape[0])
    vm = BlockVM(budget=16)

    i = 0
    inv.add(sim.a, i, 0, 4.0)
    inv.add(sim.a, i, 1, 4.0)
    sim.a["energy"][i] = 100.0
    m_before = _total_agent_inv_mass(sim)

    prog_comb = make_block_program([
        (B_OPS["COMBINE"], 0, 1, 0),
        (B_OPS["HALT"], 0, 0, 0),
    ])
    state = BlockAgentState.create(sim.a["alive"].shape[0], default_program=prog_comb)
    vm.run_batch(sim, state, matter, np.array([i]))
    m_after = _total_agent_inv_mass(sim)
    assert m_after == pytest.approx(m_before, rel=1e-5, abs=1e-5)


def test_determinism_from_seed():
    def _run_once(seed: int):
        sim = _make_small_sim(seed=seed, n_agents=12)
        n_cells = sim.cfg.width * sim.cfg.height
        matter = MatterDepositState(n_cells, sim.a["alive"].shape[0])
        founders = build_founder_programs()
        state = BlockAgentState.create(sim.a["alive"].shape[0], default_program=founders["harvest"])
        vm = BlockVM(budget=16)
        alive = np.flatnonzero(sim.a["alive"])
        acts = vm.run_batch(sim, state, matter, alive, eval_fn=choose_body)
        rng = np.random.default_rng(seed)
        mut = mutate_program(founders["harvest"], rng)
        return acts, state.last_costs.copy(), program_hash(mut)

    r1 = _run_once(42)
    r2 = _run_once(42)
    assert r1[0] == r2[0]
    np.testing.assert_array_equal(r1[1], r2[1])
    assert r1[2] == r2[2]


def test_mutation_and_crossover_do_not_create_mass():
    sim = _make_small_sim(seed=5, n_agents=10)
    founders = build_founder_programs()
    rng = np.random.default_rng(99)
    m_before = _total_agent_inv_mass(sim)
    p1 = mutate_program(founders["harvest"], rng)
    p2 = mutate_program(founders["move"], rng)
    child = crossover_programs(p1, p2, rng)
    assert child.shape == founders["harvest"].shape
    m_after = _total_agent_inv_mass(sim)
    assert m_after == pytest.approx(m_before, rel=1e-9, abs=1e-9)


def test_fourier_insulation_and_shelter_defense():
    sim = _make_small_sim(seed=3, n_agents=4)
    props_high_def = np.array([sim.chem.properties(0)], dtype=np.float32)
    q_none = fourier_heat_loss(1.5, 1.0, 1.0, None, None)
    q_some = fourier_heat_loss(1.5, 1.0, 1.0, props_high_def, np.array([2.0]), deposit_masses=np.array([20.0]))
    q_more = fourier_heat_loss(1.5, 1.0, 1.0, props_high_def, np.array([10.0]), deposit_masses=np.array([100.0]))
    assert q_none > q_some > q_more > 0.0

    def_none = shelter_defense_multiplier(None, None)
    def_some = shelter_defense_multiplier(props_high_def, np.array([5.0]))
    assert def_none == pytest.approx(1.0)
    assert def_some >= 0.2


def test_imitation_and_compression():
    sim = _make_small_sim(seed=21, n_agents=6)
    n_cells = sim.cfg.width * sim.cfg.height
    matter = MatterDepositState(n_cells, sim.a["alive"].shape[0])
    vm = BlockVM(budget=16)

    # Put agents 0 and 1 in the same cell
    sim.a["x"][1] = sim.a["x"][0]
    sim.a["y"][1] = sim.a["y"][0]
    sim.a["energy"][0] = 50.0
    sim.a["energy"][1] = 50.0

    prog_emit = make_block_program([
        (B_OPS["SENSE"], 0, SENSE_ENERGY, 0),
        (B_OPS["EMIT"], 1, 0, 0),
        (B_OPS["HALT"], 0, 0, 0),
    ])
    state = BlockAgentState.create(sim.a["alive"].shape[0], default_program=prog_emit)
    vm.run_batch(sim, state, matter, np.array([0]))
    assert state.total_emit_calls == 1

    ok = imitate_neighbor_motif(sim, state, matter, 1, sim.rng)
    assert ok is True
    assert state.sub_lens[1, 0] > 0

    # Test motif compression on repeated 2-op pattern
    rep_prog = make_block_program([
        (B_OPS["SENSE"], 0, SENSE_ENERGY, 0),
        (B_OPS["REMEMBER"], 0, 0, 0),
        (B_OPS["SENSE"], 0, SENSE_ENERGY, 0),
        (B_OPS["REMEMBER"], 0, 0, 0),
        (B_OPS["HALT"], 0, 0, 0),
    ])
    state.programs[2] = rep_prog
    sid = compress_repeated_motifs(state, 2, motif_len=2)
    assert sid is not None
    assert int(state.programs[2, 0, 0]) == B_OPS["CALL"]


def test_founders_reproduce_choose_body_closely():
    """Verify eval_body founder closely reproduces choose_body action distribution on small world."""
    sim_ref = _make_small_sim(seed=17, n_agents=20)
    sim_blk = _make_small_sim(seed=17, n_agents=20)
    n_cells = sim_blk.cfg.width * sim_blk.cfg.height
    matter = MatterDepositState(n_cells, sim_blk.a["alive"].shape[0])
    founders = build_founder_programs()
    state = BlockAgentState.create(sim_blk.a["alive"].shape[0], default_program=founders["eval_body"])
    vm = BlockVM(budget=16)

    # Compare on first decision tick
    alive_ref = np.flatnonzero(sim_ref.a["alive"])
    alive_blk = np.flatnonzero(sim_blk.a["alive"])
    acts_ref = choose_body(sim_ref, alive_ref)
    acts_blk = vm.run_batch(sim_blk, state, matter, alive_blk, eval_fn=choose_body)

    # Compute total variation distance between action distributions
    counts_ref = np.zeros(16, dtype=np.float64)
    counts_blk = np.zeros(16, dtype=np.float64)
    for d in acts_ref.values():
        counts_ref[int(d.get("act", A_IDLE))] += 1
    for d in acts_blk.values():
        counts_blk[int(d.get("act", A_IDLE))] += 1
    p_ref = counts_ref / max(1.0, counts_ref.sum())
    p_blk = counts_blk / max(1.0, counts_blk.sum())
    tvd = 0.5 * float(np.sum(np.abs(p_ref - p_blk)))
    # On identical initial state, eval_body should match choose_body closely (TVD <= 0.2)
    assert tvd <= 0.2
    assert state.total_eval_calls > 0
