"""W16: cProfile of 100 ticks on the godot_server world (small, flags, diurnal).

Usage: python scripts/w16_profile.py [--ticks 100] [--out docs/night_1114/W16_profile_before.txt]
"""
from __future__ import annotations

import argparse
import cProfile
import io
import os
import pstats
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("NUMBA_CACHE_DIR", str(ROOT / ".numba_cache"))


def make_session(seed: int = 1, size: str = "small"):
    from thermobox.godot_bridge import WorldSession

    tokens = ["matter_effects", "modifiers", "diurnal"]
    return WorldSession.create(seed=seed, size=size, with_player=False, flags=",".join(tokens))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ticks", type=int, default=100)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--size", default="small")
    ap.add_argument("--out", default=str(ROOT / "docs/night_1114/W16_profile_before.txt"))
    ap.add_argument("--no-profile", action="store_true", help="only time the run")
    args = ap.parse_args(argv)

    t0 = time.perf_counter()
    session = make_session(args.seed, args.size)
    t_build = time.perf_counter() - t0
    # warm JIT on a throwaway world so the profile shows steady-state cost
    warm = make_session(args.seed, args.size)
    for _ in range(2):
        warm.step(1)
    del warm

    if args.no_profile:
        t0 = time.perf_counter()
        session.step(args.ticks)
        dt = time.perf_counter() - t0
        print(f"build={t_build:.2f}s ticks={args.ticks} time={dt:.2f}s rate={args.ticks/dt:.2f} tick/s")
        return 0

    prof = cProfile.Profile()
    t0 = time.perf_counter()
    prof.enable()
    session.step(args.ticks)
    prof.disable()
    dt = time.perf_counter() - t0

    buf = io.StringIO()
    stats = pstats.Stats(prof, stream=buf).strip_dirs().sort_stats("cumulative")
    stats.print_stats(30)
    body = buf.getvalue()
    header = (
        f"W16 profile: WorldSession.create(seed={args.seed}, size={args.size}, with_player=False,\n"
        f"  flags=matter_effects,modifiers,diurnal), {args.ticks} ticks after a 2-tick JIT warmup.\n"
        f"wall={dt:.2f}s  rate={args.ticks/dt:.2f} tick/s  build={t_build:.2f}s\n"
        f"python={sys.version.split()[0]}\n\n"
    )
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(header + body, encoding="utf-8")
    print(header)
    print(body)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
