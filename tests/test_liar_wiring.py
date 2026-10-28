"""Tests for Liar Ledger Wiring and Deception Tracking."""
from __future__ import annotations

import sys
from pathlib import Path
import numpy as np
import pytest

# Ensure repository root is in sys.path
_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from thermobox.contracts import WorldConfig
from thermobox.sim import Sim
from thermobox.world_info import InfoLayer
from thermobox.world_disc import DiscoveryLayer
from thermobox.ledger import LEDGER_DTYPE, top_liars, liar_gain_vs_matched
from scripts.liar_report import run_report, main as report_main


def test_sim_200_ticks_high_lie_probability(monkeypatch: pytest.MonkeyPatch) -> None:
    """Run real Sim for 200 ticks with high lie probability.

    Verifies:
    - Ledger records > 0 with valid schema and fields.
    - True values differ from told values for deceptive transmissions.
    - Record speaker and listener fields strictly align with valid agent IDs.
    - Belief storage, action tracking, and speaker gain resolutions occur.
    """
    # Force high lie probability by monkeypatching InfoLayer.lie_scale
    monkeypatch.setattr(InfoLayer, "lie_scale", 100.0)

    cfg = WorldConfig(
        n_agents=200,
        width=24,
        height=24,
        max_agents=800,
        info_channels=True,
        discovery_metrics=True,
        seed=42,
    )
    sim = Sim(cfg)

    # Verify discovery layer exists and sim.deception_log is bound
    disc_layers = [l for l in sim.layers if isinstance(l, DiscoveryLayer)]
    assert len(disc_layers) == 1
    assert hasattr(sim, "deception_log")
    assert callable(sim.deception_log)

    # Step for 200 ticks
    for _ in range(200):
        sim.step()

    log = sim.deception_log()
    assert isinstance(log, np.ndarray)
    assert len(log) > 0, "Expected ledger records > 0 when lie probability is forced high"

    # Schema verification
    for field_name in LEDGER_DTYPE.names:
        assert field_name in log.dtype.names

    # Ticks are valid
    assert np.all(log["tick"] >= 0)
    assert np.all(log["tick"] <= 200)

    # Deceptive distortion invariant: told_value != true_value
    assert np.all(log["told_value"] != log["true_value"])

    # Agent ID alignment: all speakers and listeners are valid agent IDs born in the simulation
    max_id = int(np.max(sim.a["id"]))
    all_agent_ids = set(range(1, max_id + 1))
    speakers = log["speaker"]
    listeners = log["listener"]

    assert np.all(speakers >= 1)
    assert np.all(listeners >= 1)
    assert np.all(speakers <= max_id)
    assert np.all(listeners <= max_id)

    for sp in speakers:
        assert int(sp) in all_agent_ids, f"Speaker ID {sp} not in valid agent IDs"
    for ls in listeners:
        assert int(ls) in all_agent_ids, f"Listener ID {ls} not in valid agent IDs"
    for sp, ls in zip(speakers, listeners):
        assert int(sp) != int(ls), "Speaker and listener should be distinct agents"

    # Verify stored share, acted share, and speaker gain resolutions
    stored_count = int(np.sum(log["stored"]))
    acted_count = int(np.sum(log["acted"]))
    resolved_count = int(np.sum(log["resolved"]))

    assert stored_count > 0, "Expected at least some deceptive beliefs to be stored"
    assert acted_count > 0, "Expected at least some stored deceptive beliefs to be acted upon"
    assert resolved_count > 0, "Expected at least some statements to resolve speaker gains over window"

    # Verify top_liars ranking works on live ledger
    ranked = top_liars(log, k=5)
    assert len(ranked) == 5
    assert ranked[0]["lies"] >= ranked[1]["lies"]


def test_private_ledger_fallback_when_disc_absent(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify InfoLayer maintains a private ledger when DiscoveryLayer is absent."""
    monkeypatch.setattr(InfoLayer, "lie_scale", 100.0)

    cfg = WorldConfig(
        n_agents=100,
        width=16,
        height=16,
        max_agents=400,
        info_channels=True,
        discovery_metrics=False,
        seed=123,
    )
    sim = Sim(cfg)

    # Ensure DiscoveryLayer is absent
    disc_layers = [l for l in sim.layers if isinstance(l, DiscoveryLayer)]
    assert len(disc_layers) == 0

    # Ensure sim.deception_log is still bound via InfoLayer
    assert hasattr(sim, "deception_log")
    assert callable(sim.deception_log)

    for _ in range(30):
        sim.step()

    log = sim.deception_log()
    assert isinstance(log, np.ndarray)
    assert len(log) > 0
    assert np.all(log["told_value"] != log["true_value"])


def test_liar_report_script_runs_on_tiny_config(tmp_path: Path) -> None:
    """Verify that scripts/liar_report.py runs cleanly on a tiny config."""
    out_md = tmp_path / "test_report.md"
    result = run_report(seed=7, ticks=25, agents=60, out_file=str(out_md))

    assert "total_lies" in result
    assert "believed_share" in result
    assert "top_10" in result
    assert "matched_results" in result
    assert "report_text" in result

    assert out_md.exists()
    content = out_md.read_text(encoding="utf-8")
    assert "# Thermobox Deception & Liar Ledger Report" in content
    assert "**Seed**: 7" in content

    # Test CLI entry point main()
    cli_out_md = tmp_path / "cli_report.md"
    report_main(["7", "15", "50", "--out", str(cli_out_md)])
    assert cli_out_md.exists()
    cli_content = cli_out_md.read_text(encoding="utf-8")
    assert "# Thermobox Deception & Liar Ledger Report" in cli_content
