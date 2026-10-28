"""Tests for headless.py command-line runner."""
from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys

import pytest

from thermobox.contracts import METRIC_KEYS

REPO_ROOT = Path(__file__).resolve().parent.parent
HEADLESS_SCRIPT = REPO_ROOT / "headless.py"


def _run_cli(args: list[str], tmp_path: Path) -> subprocess.CompletedProcess[str]:
    cache_dir = tmp_path / "numba_cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env["NUMBA_CACHE_DIR"] = str(cache_dir)
    env["PYTHONIOENCODING"] = "utf-8"
    if "PYTHONPATH" in env:
        env["PYTHONPATH"] = f"{REPO_ROOT}{os.pathsep}{env['PYTHONPATH']}"
    else:
        env["PYTHONPATH"] = str(REPO_ROOT)
    cmd = [sys.executable, str(HEADLESS_SCRIPT)] + args
    return subprocess.run(
        cmd,
        cwd=str(REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )


def test_headless_cli_execution_and_reports(tmp_path: Path):
    out_dir = tmp_path / "run"
    args = ["--ticks", "30", "--agents", "60", "--seed", "3", "--out", str(out_dir)]
    proc = _run_cli(args, tmp_path)
    assert proc.returncode == 0, f"Process failed: {proc.stderr}"

    metrics_csv = out_dir / "metrics.csv"
    report_md = out_dir / "report.md"
    assert metrics_csv.is_file(), "metrics.csv was not created"
    assert report_md.is_file(), "report.md was not created"

    report_content = report_md.read_text(encoding="utf-8")
    for key in METRIC_KEYS:
        assert key in report_content, f"Expected key {key!r} in report.md"


def test_headless_cli_determinism(tmp_path: Path):
    out_dir1 = tmp_path / "run_seed3_a"
    out_dir2 = tmp_path / "run_seed3_b"
    args1 = ["--ticks", "30", "--agents", "60", "--seed", "3", "--out", str(out_dir1)]
    args2 = ["--ticks", "30", "--agents", "60", "--seed", "3", "--out", str(out_dir2)]

    proc1 = _run_cli(args1, tmp_path)
    proc2 = _run_cli(args2, tmp_path)
    assert proc1.returncode == 0, f"Run 1 failed: {proc1.stderr}"
    assert proc2.returncode == 0, f"Run 2 failed: {proc2.stderr}"

    csv1 = (out_dir1 / "metrics.csv").read_bytes()
    csv2 = (out_dir2 / "metrics.csv").read_bytes()
    assert csv1 == csv2, "metrics.csv differs between identical seed runs"


@pytest.mark.parametrize(
    "bad_args",
    [
        ["--ticks", "-1"],
        ["--agents", "-10"],
        ["--progress-every", "0"],
        ["--unrecognized-argument"],
    ],
)
def test_headless_cli_bad_args(tmp_path: Path, bad_args: list[str]):
    proc = _run_cli(bad_args, tmp_path)
    assert proc.returncode != 0, f"Expected nonzero exit code for args {bad_args}"
