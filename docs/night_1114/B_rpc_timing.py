"""Time each Godot-facing RPC of WorldSession (docs/night_1114 measurement).

Builds a world exactly like scripts/godot_server.py does, then times each RPC
5 times (median + min/max) and prints a table. No code under test is modified.

Usage:
  venv\\Scripts\\python.exe -B docs/night_1114/B_rpc_timing.py --seed 1 --size small
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from thermobox.godot_bridge import WorldSession  # noqa: E402

REPS = 5


def timed(fn):
    t0 = time.perf_counter()
    out = fn()
    dt = (time.perf_counter() - t0) * 1000.0
    return dt, out


def measure(label, fn, reps=REPS):
    times = []
    last = None
    err = None
    for _ in range(reps):
        try:
            dt, last = timed(fn)
        except Exception as exc:  # report verbatim, never guess
            err = f"{type(exc).__name__}: {exc}"
            break
        times.append(dt)
    if err:
        return {"label": label, "error": err}
    return {
        "label": label,
        "median_ms": round(statistics.median(times), 2),
        "min_ms": round(min(times), 2),
        "max_ms": round(max(times), 2),
        "n": len(times),
    }


def payload_bytes(obj):
    try:
        return len(json.dumps(obj, allow_nan=False).encode("utf-8"))
    except Exception:
        return -1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--size", default="small")
    ap.add_argument("--reps", type=int, default=REPS)
    args = ap.parse_args()

    t0 = time.perf_counter()
    sess = WorldSession.create(seed=args.seed, size=args.size,
                               flags="matter_effects,modifiers")
    build_s = time.perf_counter() - t0
    sim = sess.sim
    px = int(sim.a["x"][sim.player]) if sim.player is not None else sim.cfg.width // 2
    py = int(sim.a["y"][sim.player]) if sim.player is not None else sim.cfg.height // 2

    rows = []

    def rpc(cmd, **kw):
        req = {"cmd": cmd}
        req.update(kw)
        return sess.rpc(req)

    rows.append({"label": "world build (WorldSession.create)", "median_ms": round(build_s * 1000, 1),
                 "min_ms": round(build_s * 1000, 1), "max_ms": round(build_s * 1000, 1), "n": 1})

    # Warm-up so first-call import/alloc costs do not pollute every row.
    rpc("ping"); rpc("status"); rpc("player")

    rows.append(measure("ping", lambda: rpc("ping"), args.reps))
    rows.append(measure("status", lambda: rpc("status"), args.reps))
    rows.append(measure("step 1", lambda: rpc("step", ticks=1), args.reps))
    rows.append(measure("step 10", lambda: rpc("step", ticks=10), args.reps))
    rows.append(measure("overworld", lambda: rpc("overworld"), args.reps))
    rows.append(measure("agents_all", lambda: rpc("agents_all"), args.reps))
    rows.append(measure("events_since(0)", lambda: rpc("events_since", tick=0), args.reps))
    rows.append(measure("mechanisms_patch(250m)", lambda: rpc("mechanisms_patch", x0_m=px * 1000.0, z0_m=py * 1000.0, size_m=250.0), args.reps))
    rows.append(measure("chunk grid16 @player", lambda: rpc("chunk", cx=px, cy=py, grid_size=16), args.reps))
    rows.append(measure("player", lambda: rpc("player"), args.reps))
    idx = int(sim.player) if sim.player is not None else 0
    rows.append(measure("agent(player_idx)", lambda: rpc("agent", agent_idx=idx), args.reps))
    rows.append(measure("action move (no step)", lambda: rpc("action", action={"act": "move", "dir": [1, 0]}), args.reps))
    rows.append(measure("action move (auto_step)", lambda: rpc("action", action={"act": "move", "dir": [1, 0]}, auto_step=True), args.reps))
    rows.append(measure("action harvest (auto_step)", lambda: rpc("action", action={"act": "harvest", "target": ["bio", 0], "qty": 8}, auto_step=True), args.reps))
    rows.append(measure("action harvest (until_turn)", lambda: rpc("action", action={"act": "harvest", "target": ["bio", 0], "qty": 8}, until_turn=True), args.reps))
    rows.append(measure("compounds catalog", lambda: rpc("compounds"), 1))

    # Payload sizes (bytes on the wire, one sample each).
    sizes = {}
    for label, fn in (
        ("ping", lambda: rpc("ping")),
        ("status", lambda: rpc("status")),
        ("overworld", lambda: rpc("overworld")),
        ("agents_all", lambda: rpc("agents_all")),
        ("events_since", lambda: rpc("events_since", tick=0)),
        ("mechanisms_patch", lambda: rpc("mechanisms_patch", x0_m=px * 1000.0, z0_m=py * 1000.0, size_m=250.0)),
        ("chunk grid16", lambda: rpc("chunk", cx=px, cy=py, grid_size=16)),
        ("player", lambda: rpc("player")),
        ("agent", lambda: rpc("agent", agent_idx=idx)),
        ("compounds", lambda: rpc("compounds")),
    ):
        try:
            sizes[label] = payload_bytes(fn())
        except Exception as exc:
            sizes[label] = f"ERR {type(exc).__name__}: {exc}"

    # Sustained throughput: 100 ticks in one call, 3 reps.
    tp = measure("step 100 (throughput)", lambda: rpc("step", ticks=100), 3)

    st = sess.status_summary()
    out = {
        "seed": args.seed, "size": args.size,
        "player_idx": sim.player, "player_cell": [px, py],
        "world_shape": [int(sim.cfg.width), int(sim.cfg.height)],
        "decide_period": int(getattr(sim, "decide_period", 1)),
        "body_model": str(getattr(sim.cfg, "body_model", "off")),
        "decider": str(getattr(sim.cfg, "decider", "legacy")),
        "thermodynamics": str(getattr(sim, "thermodynamics", "legacy")),
        "timings": rows,
        "payload_bytes": sizes,
        "final_status": st,
    }
    outp = Path(__file__).with_name("B_rpc_timing.json")
    outp.write_text(json.dumps(out, indent=2, default=str), encoding="utf-8")

    print(f"world {args.size} {sim.cfg.width}x{sim.cfg.height} seed={args.seed} "
          f"decider={out['decider']} body={out['body_model']} thermo={out['thermodynamics']} "
          f"decide_period={out['decide_period']}")
    print(f"{'rpc':34s} {'median':>9s} {'min':>9s} {'max':>9s}  bytes")
    for r in rows:
        if "error" in r:
            print(f"{r['label']:34s}  ERROR {r['error']}")
            continue
        print(f"{r['label']:34s} {r['median_ms']:9.2f} {r['min_ms']:9.2f} {r['max_ms']:9.2f}")
    print("--- payload bytes ---")
    for k, v in sizes.items():
        print(f"{k:34s} {v}")
    print(f"--- throughput: {tp.get('median_ms')} ms / 100 ticks "
          f"=> {100000.0 / tp['median_ms']:.2f} ticks/s" if "median_ms" in tp else tp)
    print(f"final: alive={st['alive']} births={st['births']} deaths={st['deaths']} "
          f"trades={st['trades_total']} max_gen={st['max_generation']} tick={st['tick']}")
    print(f"wrote {outp}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
