"""W9: block programs inside `Sim` behind `WorldConfig.blocks`.

Runs the same world twice (flag off / flag on), in bounded chunks, checkpointing
between chunks with `Sim.save` / `Sim.load`, and writes one JSON record per tick
sample so the two runs can be compared without re-simulating.

    venv/Scripts/python.exe -B scripts/blocks_run.py --seed 1 --size small \
        --ticks 600 --chunk 100 --out docs/night_1114/w9_blocks

Each chunk is a separate process invocation (``--resume``) so no single call
exceeds the session timeout; the two variants share the same seed, world
generator and flags, differing only in ``blocks``.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

import numpy as np

from thermobox.sim import Sim


def build_sim(seed: int, size: str, blocks: bool) -> Sim:
    """The world `scripts/godot_server.py --seed/--size` builds, plus the block flag."""
    from thermobox.worldgen import generate_world

    cfg = generate_world(int(seed), str(size))
    cfg.blocks = bool(blocks)
    return Sim(cfg, thermodynamics=cfg.thermodynamics)


def sample(sim: Sim, blocks: bool) -> dict:
    """One comparison row: population, generations, trades, ledger, block journal."""
    a = sim.a
    alive = np.flatnonzero(a["alive"])
    ledger = sim.ledger()
    row = {
        "tick": int(sim.tick),
        "alive": int(alive.size),
        "births": int(sim.births),
        "deaths": int(sim.deaths),
        "trades_total": int(sim.trades_total),
        "trades_window": int(len(sim.trades_window)),
        "energy_agent": float(a["energy"].sum(dtype=np.float64)),
        "energy_heat": float(sim.energy_heat),
        "energy_stored": float(ledger["energy_stored"]),
        "energy_balance_err": float(ledger["energy_balance_err"]),
        "mass_drift": float(ledger["mass_drift"]),
        "element_rel_err": float(max(abs(x) for x in ledger.get("element_relative_error", [0.0]))),
        "action_counts": {str(k): int(v) for k, v in enumerate(sim.action_counts)},
    }
    if blocks:
        stats = sim.block_stats
        row.update(
            generation=int(stats.get("generation", 0)),
            programs=dict(stats.get("programs", {})),
            sequences=dict(stats.get("sequences", {})),
            by_generation=dict(stats.get("by_generation", {})),
            opcodes=dict(stats.get("opcodes", {})),
            deposited_cells=int(stats.get("deposited_cells", 0)),
            deposited_mass=float(stats.get("deposited_mass", 0.0)),
            hot_cells=int(stats.get("hot_cells", 0)),
            hot_mass=float(stats.get("hot_mass", 0.0)),
            tick_temperatures=dict(stats.get("tick_temperatures", {})),
            combustions=int(stats.get("combustions", 0)),
        )
    return row


def run_chunk(variant: str, out: Path, seed: int, size: str, ticks: int, chunk: int,
              resume: bool) -> dict:
    blocks = variant == "blocks"
    ckpt = out / f"{variant}_ck.npz"
    if resume and ckpt.exists():
        sim = Sim.load(ckpt)
    else:
        sim = build_sim(seed, size, blocks)
    rows_path = out / f"{variant}.jsonl"
    start = int(sim.tick)
    t0 = time.perf_counter()
    rows = []
    for _ in range(int(chunk)):
        if sim.tick >= int(ticks):
            break
        sim.step()
        if sim.tick % 10 == 0 or sim.tick == int(ticks):
            rows.append(sample(sim, blocks))
    elapsed = time.perf_counter() - t0
    with rows_path.open("a", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(row, sort_keys=True) + "\n")
    sim.save(ckpt)
    summary = {
        "variant": variant,
        "tick_from": start,
        "tick_to": int(sim.tick),
        "elapsed_s": round(elapsed, 2),
        "alive": int(sim.a["alive"].sum()),
        "births": int(sim.births),
        "deaths": int(sim.deaths),
        "trades": int(sim.trades_total),
        "done": bool(sim.tick >= int(ticks)),
    }
    if blocks:
        summary["blocks_line"] = sim.block_stats_line()[:400]
    return summary


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="W9 block-program comparison run")
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--size", default="small")
    p.add_argument("--ticks", type=int, default=600)
    p.add_argument("--chunk", type=int, default=100)
    p.add_argument("--variant", choices=["ref", "blocks", "both"], default="both")
    p.add_argument("--out", type=Path, default=Path("docs/night_1114/w9_blocks"))
    p.add_argument("--resume", action="store_true")
    args = p.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    variants = ["ref", "blocks"] if args.variant == "both" else [args.variant]
    for variant in variants:
        print(json.dumps(run_chunk(variant, args.out, args.seed, args.size, args.ticks,
                                   args.chunk, args.resume), sort_keys=True), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
