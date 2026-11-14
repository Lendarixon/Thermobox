"""One-command verification of the night's work on Thermobox.

Runs the whole chain in order and writes docs/night_1114/VERIFY.md:

  1. apply_w17.py --check   (shell-integration patches still anchor cleanly)
  2. pytest                 (python side of the engine)
  3. Godot headless smokes  (SmokeTest, ObserverSmoke, MenuSmoke, TerrainDeterminismTest)
  4. optional release build (--build)

Usage:
    python scripts/night_verify.py            # everything except the build
    python scripts/night_verify.py --build    # also rebuild dist/ and verify it
    python scripts/night_verify.py --list     # show the steps, run nothing
    python scripts/night_verify.py --only godot

Exit code is 0 only when every step passed. Nothing here edits game code:
step 1 is a dry run, the rest only read.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GODOT = Path(os.environ.get(
    "GODOT",
    r"C:\Users\ninja\Desktop\Godot_v4.7.2-stable_win64.exe\Godot_v4.7.2-stable_win64_console.exe",
))
REPORT = ROOT / "docs" / "night_1114" / "VERIFY.md"


def clean_env() -> dict:
    """Hermes exports PYTHONPATH/PYTHONHOME pointing at its own venv.

    A project python started with those set imports Hermes's numpy instead of
    the project's, so they are dropped for every child process.
    """
    env = dict(os.environ)
    for key in ("PYTHONPATH", "PYTHONHOME"):
        env.pop(key, None)
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    return env


def godot_script(script: str) -> list[str]:
    return [str(GODOT), "--headless", "--path", str(ROOT / "godot"), "--script", script]


def steps(include_build: bool) -> list[tuple[str, list[str], int, str]]:
    """(name, argv, timeout_s, what a pass proves)."""
    py = sys.executable
    out = [
        ("patches", [py, "scripts/apply_w17.py", "--check"], 120,
         "W17 shell patches still match their anchors (dry run, no writes)"),
        ("pytest", [py, "-m", "pytest", "-q", "tests"], 900,
         "engine tests pass"),
        ("smoke", godot_script("res://scripts/SmokeTest.gd"), 300,
         "client boots, world builds, sim ticks"),
        ("observer", godot_script("res://scripts/observer/ObserverSmoke.gd"), 300,
         "observer scene: agents placed, LOD nodes, frame budget"),
        ("menu", godot_script("res://scripts/menu/MenuSmoke.gd"), 300,
         "main menu, settings, language switch"),
        ("terrain", godot_script("res://scripts/TerrainDeterminismTest.gd"), 300,
         "terrain SDF and chunk meshing are deterministic"),
    ]
    if include_build:
        out.append(("build", [py, "scripts/build_release.py", "--verify"], 1800,
                    "dist/Thermobox builds and its bundled server answers RPC"))
    return out


def run(name: str, argv: list[str], timeout: int) -> tuple[bool, float, str]:
    started = time.time()
    try:
        proc = subprocess.run(
            argv, cwd=str(ROOT), env=clean_env(), timeout=timeout,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        )
        text = proc.stdout.decode("utf-8", "replace")
        return proc.returncode == 0, time.time() - started, text
    except subprocess.TimeoutExpired as exc:
        partial = (exc.stdout or b"").decode("utf-8", "replace")
        return False, time.time() - started, partial + f"\n[timeout after {timeout}s]"
    except FileNotFoundError as exc:
        return False, time.time() - started, f"[not found] {exc}"


def tail(text: str, limit: int = 40) -> str:
    lines = [ln for ln in text.strip().splitlines() if ln.strip()]
    return "\n".join(lines[-limit:])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--build", action="store_true", help="also rebuild and verify dist/")
    ap.add_argument("--only", default="", help="run only steps whose name contains this")
    ap.add_argument("--list", action="store_true", help="list steps and exit")
    args = ap.parse_args()

    plan = steps(args.build)
    if args.only:
        plan = [s for s in plan if args.only.lower() in s[0].lower()]
    if args.list:
        for name, argv, timeout, proves in plan:
            print(f"{name:10s} {timeout:5d}s  {proves}")
            print(f"           {' '.join(argv)}")
        return 0
    if not plan:
        print("no steps matched")
        return 2

    if not GODOT.exists() and any(s[0] in ("smoke", "observer", "menu", "terrain") for s in plan):
        print(f"godot not found: {GODOT}\nset GODOT=<path to console exe>")
        return 2

    results = []
    for name, argv, timeout, proves in plan:
        print(f"[{name}] {' '.join(argv)}", flush=True)
        ok, secs, text = run(name, argv, timeout)
        results.append((name, ok, secs, proves, text))
        print(f"[{name}] {'PASS' if ok else 'FAIL'} {secs:.1f}s", flush=True)
        if not ok:
            print(tail(text, 25), flush=True)

    failed = [r for r in results if not r[1]]
    lines = [
        "# VERIFY — прогон проверок Thermobox",
        "",
        f"Команда: `python scripts/night_verify.py{' --build' if args.build else ''}`",
        f"Итог: **{len(results) - len(failed)}/{len(results)} шагов пройдено**",
        "",
        "| Шаг | Итог | Время | Что доказывает |",
        "|---|---|---|---|",
    ]
    for name, ok, secs, proves, _ in results:
        lines.append(f"| `{name}` | {'PASS' if ok else '**FAIL**'} | {secs:.1f} с | {proves} |")
    for name, ok, secs, proves, text in results:
        if ok:
            continue
        lines += ["", f"## {name} — вывод", "", "```", tail(text, 60), "```"]
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\nreport: {REPORT}")
    print(f"{len(results) - len(failed)}/{len(results)} passed")
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
