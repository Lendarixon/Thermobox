"""W8 Toy Run: small Sim with BlockVM replacing choose_body (no sim.py edits).

Runs:
1. 100-tick baseline comparison: raw choose_body vs eval_body founder (measures action divergence).
2. 600-tick evolutionary run with inheritance (mutation + crossover), imitation (EMIT/SENSE),
   compression (CALL subroutines), RELEASE deposits (proto-buildings), and hot mass transfer.
"""
from __future__ import annotations

import argparse
from collections import Counter
import os
import sys

import numpy as np

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from thermobox.blocks import (
    B_OPS,
    B_OP_NAMES,
    BlockAgentState,
    BlockVM,
    MatterDepositState,
    build_founder_programs,
    compress_repeated_motifs,
    crossover_programs,
    fourier_heat_loss,
    imitate_neighbor_motif,
    mutate_program,
    program_hash,
)
from thermobox.contracts import A_IDLE, WorldConfig
from thermobox import decide_energy
from thermobox.decide_energy import choose_body
from thermobox.sim import Sim
from thermobox.world_matter import MatterLayer

_ORIG_DECIDE_ENERGY_CHOOSE = decide_energy.choose


def _block_choose_dispatch(sim, idx):
    if isinstance(sim, BlockSim):
        return sim._choose(idx)
    return _ORIG_DECIDE_ENERGY_CHOOSE(sim, idx)


def decode_program(prog: np.ndarray) -> str:
    parts = []
    for row in prog:
        op, a, b, c = int(row[0]), int(row[1]), int(row[2]), int(row[3])
        if op == B_OPS["NOP"]:
            continue
        name = B_OP_NAMES.get(op, f"OP{op}")
        if name == "HALT":
            parts.append("HALT")
            break
        parts.append(f"{name}({a},{b},{c})")
    return " -> ".join(parts) if parts else "NOP"


class BlockSim(Sim):
    """Subclass of Sim that routes autonomous decisions through BlockVM without editing sim.py."""

    def __init__(self, cfg: WorldConfig, *, budget: int = 16, founder_mode: str = "mixed"):
        super().__init__(cfg)
        self.matter_layer = MatterLayer(self)
        self.matter_state = MatterDepositState(
            cfg.width * cfg.height,
            cfg.max_agents,
            matter_layer=self.matter_layer,
            ambient_temp=1.0,
        )
        self.vm = BlockVM(budget=budget)
        founders = build_founder_programs()
        self.block_state = BlockAgentState.create(cfg.max_agents, default_program=founders["eval_body"])

        if founder_mode == "eval_only":
            self.block_state.programs[:] = founders["eval_body"]
        else:
            keys = ["eval_body", "harvest", "move", "consume", "offer", "idle"]
            for i in range(cfg.n_agents):
                k = keys[i % len(keys)]
                p = founders[k].copy()
                if i % 3 == 0:
                    p = mutate_program(p, self.rng)
                self.block_state.programs[i] = p

        self.founder_hashes = {program_hash(p): name for name, p in founders.items()}
        self.hot_takes = 0
        self.hot_releases = 0
        self.combustions = 0
        self.compressions = 0

    def _choose(self, idx):
        self.block_state.ensure_capacity(len(self.a["alive"]))
        self.matter_state.ensure_agent_capacity(len(self.a["alive"]))
        return self.vm.run_batch(self, self.block_state, self.matter_state, idx, eval_fn=choose_body)

    def step_with_blocks(self):
        # Track pre-step hot inventory count
        hot_before = int(np.sum(self.matter_state.inv_temp > self.matter_state.ambient_temp + 0.05))
        decide_energy.choose = _block_choose_dispatch
        try:
            self.step()
        finally:
            decide_energy.choose = _ORIG_DECIDE_ENERGY_CHOOSE
        self.block_state.ensure_capacity(len(self.a["alive"]))
        self.matter_state.ensure_agent_capacity(len(self.a["alive"]))

        hot_after = int(np.sum(self.matter_state.inv_temp > self.matter_state.ambient_temp + 0.05))
        if hot_after > hot_before:
            self.hot_takes += hot_after - hot_before

        # Inheritance on newborns
        alive = np.flatnonzero(self.a["alive"])
        newborns = alive[self.a["born"][alive] == self.tick]
        for child in newborns:
            child = int(child)
            parent_id = int(self.a["parent"][child])
            matches = np.flatnonzero(self.a["id"] == parent_id)
            if matches.size > 0:
                p_idx = int(matches[0])
                p_prog = self.block_state.programs[p_idx]
                # Crossover with a same-cell alive neighbor if present
                cx, cy = int(self.a["x"][child]), int(self.a["y"][child])
                mates = alive[(self.a["x"][alive] == cx) & (self.a["y"][alive] == cy) & (alive != child) & (alive != p_idx)]
                if mates.size > 0:
                    m_idx = int(mates[int(self.rng.integers(mates.size))])
                    c_prog = crossover_programs(p_prog, self.block_state.programs[m_idx], self.rng)
                else:
                    c_prog = p_prog.copy()
                self.block_state.programs[child] = mutate_program(c_prog, self.rng)

        # Periodic social imitation & motif compression
        if self.tick % 5 == 0:
            for i in alive:
                i = int(i)
                cell = int(self.a["y"][i]) * self.cfg.width + int(self.a["x"][i])
                if self.matter_state.cell_signal[cell] > 0:
                    imitate_neighbor_motif(self, self.block_state, self.matter_state, i, self.rng)

        if self.tick % 50 == 0:
            for i in alive:
                if compress_repeated_motifs(self.block_state, int(i), motif_len=2) is not None:
                    self.compressions += 1

        # Cell combustion & passive cooling
        self.combustions += self.matter_state.step_combustion_and_cooling(self.chem, self.rng)
        hot_cells = int(np.sum(self.matter_state.cm_temp > self.matter_state.ambient_temp + 0.05))
        self.hot_releases = max(self.hot_releases, hot_cells)


def measure_founder_divergence(seed: int = 7, ticks: int = 100) -> dict:
    cfg_ref = WorldConfig(
        seed=seed, width=16, height=16, n_agents=30, max_agents=120,
        n_elements=9, body_model="chnops_v1", thermodynamics="formation",
        chem_elements="real", chem_canonical="fast", decider="energy",
        established_population=True, geography=True,
    )
    sim_ref = Sim(cfg_ref)
    for _ in range(ticks):
        sim_ref.step()

    sim_blk = BlockSim(
        WorldConfig(
            seed=seed, width=16, height=16, n_agents=30, max_agents=120,
            n_elements=9, body_model="chnops_v1", thermodynamics="formation",
            chem_elements="real", chem_canonical="fast", decider="energy",
            established_population=True, geography=True,
        ),
        founder_mode="eval_only",
    )
    for _ in range(ticks):
        sim_blk.step_with_blocks()

    c_ref = sim_ref.action_counts.astype(np.float64)
    c_blk = sim_blk.action_counts.astype(np.float64)
    p_ref = c_ref / max(1.0, c_ref.sum())
    p_blk = c_blk / max(1.0, c_blk.sum())
    tvd = 0.5 * float(np.sum(np.abs(p_ref - p_blk)))
    return {
        "ticks": ticks,
        "ref_alive": int(sim_ref.a["alive"].sum()),
        "blk_alive": int(sim_blk.a["alive"].sum()),
        "ref_counts": c_ref[:8].astype(int).tolist(),
        "blk_counts": c_blk[:8].astype(int).tolist(),
        "tvd": tvd,
    }


def run_toy(seed: int = 42, ticks: int = 600) -> None:
    div = measure_founder_divergence(seed=7, ticks=100)
    print("=== 1. Founder vs choose_body (100 ticks) ===")
    print(f"TVD: {div['tvd']:.4f} | ref_alive={div['ref_alive']} blk_alive={div['blk_alive']}")
    print(f"ref_counts[0..7]: {div['ref_counts']}")
    print(f"blk_counts[0..7]: {div['blk_counts']}")

    cfg = WorldConfig(
        seed=seed, width=16, height=16, n_agents=48, max_agents=180,
        n_elements=9, body_model="chnops_v1", thermodynamics="formation",
        chem_elements="real", chem_canonical="fast", decider="energy",
        established_population=True, geography=True,
    )
    sim = BlockSim(cfg, budget=16, founder_mode="mixed")
    for _ in range(ticks):
        sim.step_with_blocks()

    alive = np.flatnonzero(sim.a["alive"])
    hashes = Counter()
    hash_to_prog = {}
    for i in alive:
        h = program_hash(sim.block_state.programs[int(i)])
        hashes[h] += 1
        if h not in hash_to_prog:
            hash_to_prog[h] = sim.block_state.programs[int(i)]

    dep_cells = int(np.sum(np.any((sim.matter_state.cm_cid >= 0) & (sim.matter_state.cm_qty > 0), axis=1)))
    dep_mass = sim.matter_state.total_deposited_mass(sim.chem)
    # Sample insulation ratio on first deposited cell if any
    insul_ratio = 1.0
    if dep_cells > 0:
        c0 = int(np.flatnonzero(np.any((sim.matter_state.cm_cid >= 0) & (sim.matter_state.cm_qty > 0), axis=1))[0])
        q_bare = fourier_heat_loss(1.5, 1.0, 1.0, None, None)
        q_shel = sim.matter_state.cell_heat_loss(c0, 1.5, 1.0, sim.chem)
        insul_ratio = q_shel / max(q_bare, 1e-9)

    print(f"\n=== 2. Evolutionary Toy Run ({ticks} ticks, seed={seed}) ===")
    print(f"Alive: {len(alive)} | Total births: {int(sim.a['id'].max() + 1 - cfg.n_agents)}")
    print(f"EVAL calls: {sim.block_state.total_eval_calls} | RELEASE calls: {sim.block_state.total_release_calls}")
    print(f"APPLY_HEAT calls: {sim.block_state.total_heat_calls} | COMBINE calls: {sim.block_state.total_combine_calls}")
    print(f"EMIT calls: {sim.block_state.total_emit_calls} | IMITATE calls: {sim.block_state.total_imitate_calls} | Compressions: {sim.compressions}")
    print(f"Deposited cells (proto-buildings): {dep_cells} | Total deposited mass: {dep_mass:.2f} | Sample heat_loss ratio: {insul_ratio:.3f}")
    print(f"Hot takes: {sim.hot_takes} | Hot cells peak: {sim.hot_releases} | Combustions fired: {sim.combustions}")
    print("\nTop 8 surviving programs:")
    for h, cnt in hashes.most_common(8):
        tag = sim.founder_hashes.get(h, "NOVEL")
        print(f"  [{tag}] {h} (n={cnt}): {decode_program(hash_to_prog[h])}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--ticks", type=int, default=600)
    args = parser.parse_args()
    run_toy(seed=args.seed, ticks=args.ticks)
