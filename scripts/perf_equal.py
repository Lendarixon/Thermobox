"""W16: bit-equality harness for the sim step.

Runs the same world twice (optionally in two different interpreters / code
versions, see scripts/w16_equal.sh) and compares the complete observable state.

Usage (single process, both runs in the same interpreter):
    python scripts/perf_equal.py --ticks 300 --out docs/night_1114/W16_equal.json

Usage (two processes, one per code version):
    python scripts/perf_equal.py --ticks 300 --dump A.json
    python scripts/perf_equal.py --ticks 300 --dump B.json
    python scripts/perf_equal.py --compare A.json B.json

The dump is a JSON file with:
  * counters: tick, alive, births, deaths, violent_deaths, trades_total,
    max/mean generation, mean energy, ledger (mass_drift, max elem rel err,
    energy_balance_err), chronicle length, milestones length;
  * a sha256 over every array in `sim.a` (name, dtype, shape, raw bytes) plus
    the ecology store (stock, bio, waste_cid, waste_qty), the matter layer
    (cm_cid, cm_qty, traffic) and the RNG bit-generator state;
  * the same hash again at every checkpoint tick, so a divergence is located
    in time instead of only detected at the end.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("NUMBA_CACHE_DIR", str(ROOT / ".numba_cache"))

FLAGS = "matter_effects,modifiers,diurnal"


def _session(seed: int, size: str, flags: str):
    from thermobox.godot_bridge import WorldSession

    return WorldSession.create(seed=seed, size=size, with_player=False, flags=flags)


def _hash_arrays(h, label: str, arrays) -> None:
    """Feed (name, array) pairs into sha256 in a fixed order."""
    for name, arr in arrays:
        a = np.ascontiguousarray(arr)
        h.update(label.encode())
        h.update(name.encode())
        h.update(str(a.dtype).encode())
        h.update(str(a.shape).encode())
        h.update(a.tobytes())


def state_hashes(sim) -> dict[str, str]:
    """sha256 of the agent array, the ecology store, the matter layer and the RNG."""
    out: dict[str, str] = {}

    h = hashlib.sha256()
    a = sim.a
    for key in sorted(a.keys()):
        _hash_arrays(h, "a", [(key, a[key])])
    out["sim.a"] = h.hexdigest()

    h = hashlib.sha256()
    eco = sim.eco
    for name in ("stock", "bio", "waste_cid", "waste_qty"):
        if hasattr(eco, name):
            _hash_arrays(h, "eco", [(name, getattr(eco, name))])
    out["eco"] = h.hexdigest()

    h = hashlib.sha256()
    matter = None
    for layer in getattr(sim, "layers", []) or []:
        if type(layer).__name__ == "MatterLayer":
            matter = layer
            break
    if matter is None:
        matter = getattr(sim, "matter", None)
    if matter is not None:
        for name in ("cm_cid", "cm_qty", "traffic"):
            if hasattr(matter, name):
                _hash_arrays(h, "matter", [(name, getattr(matter, name))])
    out["matter"] = h.hexdigest()

    h = hashlib.sha256()
    gen = getattr(sim, "rng", None)
    bg = getattr(gen, "bit_generator", None)
    if bg is not None:
        h.update(json.dumps(bg.state, sort_keys=True, default=str).encode())
    out["rng"] = h.hexdigest()

    h = hashlib.sha256()
    _hash_arrays(h, "terrain", [(k, v) for k, v in sorted(getattr(sim, "terrain", {}).items())
                                if isinstance(v, np.ndarray)])
    out["terrain"] = h.hexdigest()
    return out


def counters(session) -> dict:
    sim = session.sim
    a = sim.a
    alive = np.flatnonzero(a["alive"])
    gens = [session.generation_of(int(a["id"][i])) for i in alive.tolist()]
    led = sim.ledger()
    return {
        "tick": int(sim.tick),
        "alive": int(len(alive)),
        "births": int(sim.births),
        "deaths": int(sim.deaths),
        "violent_deaths": int(sim.violent_deaths),
        "trades_total": int(sim.trades_total),
        "max_generation": int(max(gens, default=0)),
        "mean_generation": float(np.mean(gens)) if gens else 0.0,
        "mean_energy": float(a["energy"][alive].mean()) if len(alive) else 0.0,
        "ledger": {
            "mass_drift": float(led["mass_drift"]),
            "max_elem_rel_err": float(max(abs(x) for x in led["element_relative_error"])),
            "energy_balance_err": float(led["energy_balance_err"]),
        },
        "chronicle": int(len(session.chronicle)),
        "milestones": int(len(session.milestones)),
        "events": int(len(sim.events)),
    }


def run(seed: int, size: str, flags: str, ticks: int, every: int, warm: bool) -> dict:
    if warm:
        # Compile the numba kernels on a throwaway identical world so the
        # measured run shows steady-state cost only.
        w = _session(seed, size, flags)
        for _ in range(2):
            w.step(1)
        del w
    session = _session(seed, size, flags)
    t0 = time.perf_counter()
    checkpoints = []
    done = 0
    while done < ticks:
        n = min(every, ticks - done)
        session.step(n)
        done += n
        checkpoints.append({"tick": done, "hashes": state_hashes(session.sim)})
    dt = time.perf_counter() - t0
    return {
        "seed": seed, "size": size, "flags": flags, "ticks": ticks,
        "seconds": dt, "ticks_per_s": ticks / dt if dt else 0.0,
        "checkpoints": checkpoints,
        "final": {"counters": counters(session), "hashes": state_hashes(session.sim)},
    }


def compare(a: dict, b: dict) -> dict:
    diffs = []
    for ca, cb in zip(a["checkpoints"], b["checkpoints"]):
        if ca["tick"] != cb["tick"]:
            diffs.append(f"checkpoint tick mismatch {ca['tick']} vs {cb['tick']}")
            continue
        for key, va in ca["hashes"].items():
            if va != cb["hashes"].get(key):
                diffs.append(f"tick {ca['tick']}: {key} hash differs")
    fa, fb = a["final"]["counters"], b["final"]["counters"]
    for key in fa:
        if fa[key] != fb[key]:
            diffs.append(f"counter {key}: {fa[key]!r} vs {fb[key]!r}")
    for key, va in a["final"]["hashes"].items():
        if va != b["final"]["hashes"].get(key):
            diffs.append(f"final {key} hash differs")
    return {
        "equal": not diffs,
        "diffs": diffs,
        "ticks_per_s": {"a": a["ticks_per_s"], "b": b["ticks_per_s"],
                        "speedup": (b["ticks_per_s"] / a["ticks_per_s"]) if a["ticks_per_s"] else None},
        "final_a": fa, "final_b": fb,
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--size", default="small")
    ap.add_argument("--flags", default=FLAGS)
    ap.add_argument("--ticks", type=int, default=300)
    ap.add_argument("--every", type=int, default=50)
    ap.add_argument("--warm", action="store_true", help="warm the JIT on a throwaway world first")
    ap.add_argument("--dump", default=None, help="write the result of one run to this JSON file")
    ap.add_argument("--compare", nargs=2, default=None, metavar=("A", "B"),
                    help="compare two previously dumped runs")
    ap.add_argument("--out", default=None, help="with no --dump/--compare: run twice in-process")
    args = ap.parse_args(argv)

    if args.compare:
        a = json.loads(Path(args.compare[0]).read_text(encoding="utf-8"))
        b = json.loads(Path(args.compare[1]).read_text(encoding="utf-8"))
        res = compare(a, b)
        text = json.dumps(res, indent=2)
        print(text)
        if args.out:
            Path(args.out).write_text(text, encoding="utf-8")
        return 0 if res["equal"] else 1

    res = run(args.seed, args.size, args.flags, args.ticks, args.every, args.warm)
    if args.dump:
        Path(args.dump).write_text(json.dumps(res, indent=2), encoding="utf-8")
        print(f"{args.dump}: {args.ticks} ticks in {res['seconds']:.2f}s "
              f"({res['ticks_per_s']:.2f} tick/s)")
        return 0

    # In-process A/B: the same code twice, which must be identical (sanity gate
    # for the harness itself). A real A/B across code versions uses --dump.
    a = run(args.seed, args.size, args.flags, args.ticks, args.every, args.warm)
    b = run(args.seed, args.size, args.flags, args.ticks, args.every, args.warm)
    res = compare(a, b)
    text = json.dumps(res, indent=2)
    print(text)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    return 0 if res["equal"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
