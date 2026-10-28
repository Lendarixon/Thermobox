"""Integration test: run scripts/terrain_preview.py on a tiny map and check the PNG."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = PROJECT_ROOT / "scripts" / "terrain_preview.py"


def test_terrain_preview_writes_png(tmp_path: Path) -> None:
    out_png = tmp_path / "tiny.png"
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join(
        [str(PROJECT_ROOT), env.get("PYTHONPATH", "")]
    ).rstrip(os.pathsep)
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "3", "24", "24", str(out_png)],
        env=env,
        capture_output=True,
        text=True,
        timeout=300,
    )
    assert result.returncode == 0, (
        f"preview script failed (rc={result.returncode})\n"
        f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
    )
    assert out_png.exists(), f"PNG not created at {out_png}"
    assert out_png.stat().st_size > 0, "PNG is empty"
