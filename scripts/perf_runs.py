"""Reproducible, sequential headless validation and scaling measurements."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("NUMBA_CACHE_DIR", str(ROOT / ".numba_cache"))
os.environ["NUMBA_NUM_THREADS"] = "6"
os.environ["OPENBLAS_NUM_THREADS"] = "1"
os.environ["OMP_NUM_THREADS"] = "6"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("phase", choices=("before", "after"))
    parser.add_argument("--scaling-only", action="store_true")
    args = parser.parse_args()
    source = ROOT / "reports/perf_baseline" if args.phase == "before" else ROOT
    output = ROOT / "reports" / ("perf_" + args.phase)
    output.mkdir(exist_ok=True)
    tasks = [("scale_%d" % n, 64, n, 1) for n in (2000, 20000, 50000)]
    if not args.scaling_only:
        tasks += [("seed%d_3000" % seed, 3000, 1000, seed) for seed in (1, 2)]
    for name, ticks, agents, seed in tasks:
        dest = output / name
        dest.mkdir(exist_ok=True)
        command = [sys.executable, str(source / "headless.py"), "--ticks", str(ticks),
                   "--agents", str(agents), "--seed", str(seed), "--out", str(dest),
                   "--progress-every", "100"]
        print("START " + name, flush=True)
        with (dest / "stdout.txt").open("w", encoding="ascii") as log:
            result = subprocess.run(command, cwd=source, stdout=log, stderr=subprocess.STDOUT)
        if result.returncode:
            raise RuntimeError("failed: " + str(dest / "stdout.txt"))
        lines = (dest / "stdout.txt").read_text(encoding="ascii").splitlines()
        summary = json.loads(lines[-1])
        (dest / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="ascii")
        print("DONE %s %.3f tps alive=%d" % (name, summary["ticks_per_second"], summary["alive"]), flush=True)


if __name__ == "__main__":
    main()
