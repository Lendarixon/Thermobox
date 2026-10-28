"""Tests for scripts/planet_run.py conforming to Card PC of prompts/t_planet.md."""
from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys
import numpy as np
import pytest

_PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from scripts.planet_run import (
    label_continents,
    get_land_mask,
    place_founders,
    run_planet,
)
from thermobox.contracts import WorldConfig
from thermobox.sim import Sim


def test_label_continents_basic():
    """Verify continent flood-fill correctly labels and sorts components by size."""
    h, w = 10, 20
    land = np.zeros((h, w), dtype=bool)
    # Continent A: 4 cells
    land[1:3, 1:3] = True
    # Continent B: 9 cells
    land[5:8, 5:8] = True
    # Continent C: wrapping across date line (left and right edges at row 4)
    land[4, 0] = True
    land[4, w - 1] = True

    labels_wrapped, sizes_wrapped = label_continents(land, wrap_x=True)
    # Continent B has 9 cells, Continent A has 4 cells, Continent C has 2 cells
    assert len(sizes_wrapped) == 3
    assert sizes_wrapped[1] == 9
    assert sizes_wrapped[2] == 4
    assert sizes_wrapped[3] == 2
    # Verify Continent C cells share the same label
    assert labels_wrapped[4, 0] == labels_wrapped[4, w - 1] == 3

    # Without wrapping, Continent C splits into two separate 1-cell islands
    labels_nowrap, sizes_nowrap = label_continents(land, wrap_x=False)
    assert len(sizes_nowrap) == 4


def test_place_founders_groups_agents_on_land():
    """Verify place_founders clusters agents in bands on land weighted by capacity."""
    cfg = WorldConfig(seed=42, width=90, height=45, n_agents=120, max_agents=240, geography=True)
    sim = Sim(cfg)
    rng = np.random.default_rng(42)

    band_size = 12
    place_founders(sim, band_size=band_size, rng=rng)

    land_mask = get_land_mask(sim)
    alive = sim.a["alive"]
    ax = sim.a["x"][alive]
    ay = sim.a["y"][alive]

    # Every placed founder must be on land
    assert np.all(land_mask[ay, ax]), "Some founders were placed in water"

    # Founders should be grouped in exactly 120 // 12 = 10 distinct band centers
    coords = set(zip(ax, ay))
    assert len(coords) == 10, f"Expected 10 distinct band locations, got {len(coords)}"


def test_planet_run_tiny_config(tmp_path: Path):
    """Card PC test: tiny config (width=90, height=45, 2000 agents, 20 ticks) runs and writes report."""
    out_target = tmp_path / "planet_42"
    result = run_planet(
        agents=2000,
        ticks=20,
        seed=42,
        width=90,
        height=45,
        band=12,
        out=str(out_target),
        interval=5,
        png=True,
    )

    # Verify execution return values
    assert result["ticks"] == 20
    assert result["agents"] == 2000
    assert result["alive"] > 0
    assert result["tps"] > 0.0
    assert len(result["continent_sizes"]) > 0

    # Verify report markdown file was created and is non-empty
    md_file = tmp_path / "planet_42.md"
    assert md_file.exists(), f"Expected markdown report at {md_file}"
    content = md_file.read_text(encoding="utf-8")
    assert len(content) > 200

    # Verify required sections per card PC
    assert "20 / 20" in content
    assert "TPS" in content or "ticks/s" in content.lower()
    assert "Population by Continent" in content
    assert "Continent 1" in content
    assert "Emergent Tribes" in content or "Tribes" in content
    assert "Violence and Trade" in content
    assert "Vital Rates" in content
    assert "Birth Rate" in content
    assert "Death Rate" in content

    # Verify optional PNG maps via pygame dummy
    density_png = tmp_path / "planet_42_density.png"
    tribes_png = tmp_path / "planet_42_tribes.png"
    assert density_png.exists() and density_png.stat().st_size > 0
    assert tribes_png.exists() and tribes_png.stat().st_size > 0


def test_planet_run_cli(tmp_path: Path):
    """Test planet_run CLI invocation via subprocess with arguments."""
    cli_out = tmp_path / "cli_planet_99"
    script_path = _PROJECT_ROOT / "scripts" / "planet_run.py"
    env = dict(os.environ)
    env["PYTHONPATH"] = str(_PROJECT_ROOT)
    env["NUMBA_CACHE_DIR"] = str(_PROJECT_ROOT / ".numba_cache")

    cmd = [
        sys.executable,
        str(script_path),
        "--width", "90",
        "--height", "45",
        "--agents", "2000",
        "--ticks", "20",
        "--seed", "99",
        "--band", "12",
        "--out", str(cli_out),
        "--k", "10",
        "--png",
    ]

    res = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=120)
    assert res.returncode == 0, f"CLI failed with error:\nSTDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}"

    report_path = tmp_path / "cli_planet_99.md"
    assert report_path.exists(), "CLI report markdown was not written"
    report_text = report_path.read_text(encoding="utf-8")
    assert "# Planet Simulation Report: Seed 99" in report_text
    assert "Population by Continent" in report_text


def test_planet_run_fallback_when_tribe_layer_absent(tmp_path: Path, monkeypatch):
    """Verify scenario runs and warns cleanly when TribeLayer is absent."""
    import sys

    # Hide thermobox.world_tribes
    monkeypatch.setitem(sys.modules, "thermobox.world_tribes", None)

    out_file = tmp_path / "no_tribe_report"
    with pytest.warns(UserWarning, match="TribeLayer absent"):
        result = run_planet(
            agents=100,
            ticks=5,
            seed=1,
            width=90,
            height=45,
            band=10,
            out=str(out_file),
            interval=5,
            png=False,
        )

    assert result["alive"] > 0
    report_path = tmp_path / "no_tribe_report.md"
    assert report_path.exists()
    content = report_path.read_text(encoding="utf-8")
    assert "Tribe Layer**: Absent" in content
