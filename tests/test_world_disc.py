"""Tests for DiscoveryLayer in thermobox.world_disc."""
from __future__ import annotations

import sys
import os
from pathlib import Path
import numpy as np
import pytest

# Ensure local workspace and Desktop Thermobox are properly linked
_ws_path = Path(__file__).resolve().parent.parent
_desktop_path = Path(r"C:\Users\ninja\Desktop\Thermobox")

if str(_ws_path) not in sys.path:
    sys.path.insert(0, str(_ws_path))
if _desktop_path.exists() and str(_desktop_path) not in sys.path:
    sys.path.append(str(_desktop_path))

import thermobox
_local_tb = _ws_path / "thermobox"
if hasattr(thermobox, "__path__") and str(_local_tb) not in thermobox.__path__:
    thermobox.__path__.insert(0, str(_local_tb))

from thermobox.contracts import WorldConfig
from thermobox.discovery import DiscoveryTracker
from thermobox.ledger import DeceptionLedger
from thermobox.sim import Sim
from thermobox.world_disc import DiscoveryLayer


def test_discovery_layer_init():
    """Verify DiscoveryLayer attributes, tracker, ledger, and sim binding."""
    cfg = WorldConfig(n_agents=200, width=24, height=24, max_agents=800)
    sim = Sim(cfg)
    layer = DiscoveryLayer(sim)
    layer.on_init()

    assert layer.name == "discovery"
    assert isinstance(layer.tracker, DiscoveryTracker)
    assert isinstance(layer.ledger, DeceptionLedger)
    assert layer.ledger.capacity == 20000
    assert hasattr(sim, "deception_log")
    assert callable(sim.deception_log)

    log = sim.deception_log()
    assert isinstance(log, np.ndarray)
    assert len(log) == 0
    assert layer.mass_total() == 0.0


def test_record_lie_and_sim_deception_log():
    """Verify record_lie writes to ledger and is accessible via sim.deception_log()."""
    cfg = WorldConfig(n_agents=200, width=24, height=24, max_agents=800)
    sim = Sim(cfg)
    layer = DiscoveryLayer(sim)
    layer.on_init()

    idx0 = layer.record_lie(
        tick=5,
        speaker=12,
        listener=34,
        kind=2,
        subject=7,
        true_value=10.5,
        told_value=1.5,
        stored=True,
        acted=False,
    )
    assert idx0 == 0

    log = sim.deception_log()
    assert len(log) == 1
    rec = log[0]
    assert rec["tick"] == 5
    assert rec["speaker"] == 12
    assert rec["listener"] == 34
    assert rec["kind"] == 2
    assert rec["subject"] == 7
    assert np.isclose(rec["true_value"], 10.5)
    assert np.isclose(rec["told_value"], 1.5)
    assert rec["stored"] is True or rec["stored"] == 1
    assert rec["acted"] is False or rec["acted"] == 0

    # Record second lie without explicit tick (defaults to sim.tick)
    sim.tick = 42
    idx1 = layer.record_lie(speaker=99, listener=100, true_value=0.0, told_value=5.0)
    assert idx1 == 1

    log2 = sim.deception_log()
    assert len(log2) == 2
    assert log2[1]["tick"] == 42
    assert log2[1]["speaker"] == 99


def test_150_ticks_real_sim_manual_layer_calls():
    """Test real Sim over 150 ticks with manual layer calls.

    Verifies:
    - discoveries counted when new compounds appear
    - attributable and ambient discoveries recorded
    - recipe adoptions tracked
    - metric keys present and finite
    - record_lie stores records
    - state roundtrip preserves state
    """
    cfg = WorldConfig(
        n_agents=200,
        width=24,
        height=24,
        max_agents=800,
        geography=False,
        modifiers=False,
        matter_effects=False,
        info_channels=False,
        sexes=False,
        discovery_metrics=False,
    )
    sim = Sim(cfg)
    layer = DiscoveryLayer(sim, window=50)
    layer.on_init()

    init_compounds = sim.chem.n_compounds
    assert init_compounds >= 10

    # Run 150 ticks with manual before_step and after_step calls
    for _ in range(150):
        layer.before_step()
        sim.step()
        layer.after_step()

    # 1. Check discoveries were counted as compounds appeared
    final_compounds = sim.chem.n_compounds
    assert final_compounds > init_compounds, "Sim chemistry must have produced new compounds"

    compound_discoveries = [d for d in layer.tracker.discoveries if d["kind"] == "compound"]
    assert len(compound_discoveries) == (final_compounds - init_compounds), (
        f"Expected {final_compounds - init_compounds} compound discoveries, got {len(compound_discoveries)}"
    )

    # Both attributable and ambient (-1) discoveries should exist
    attributable = [d for d in compound_discoveries if d["agent_id"] != -1]
    ambient = [d for d in compound_discoveries if d["agent_id"] == -1]
    assert len(ambient) > 0, "Ambient discoveries expected from ecology reactions"
    assert len(attributable) > 0, "Agent react/explore discoveries expected"

    # 2. Check adoptions from react/explore events
    assert len(layer.tracker.class_adoptions) > 0, "Recipe adoptions expected from react/explore"

    # 3. Add a lie to ledger
    layer.record_lie(speaker=1, listener=2, kind=1, subject=10, true_value=3.0, told_value=0.0)
    assert len(layer.deception_log()) == 1

    # 4. Check metrics
    m = layer.metrics()
    expected_keys = [
        "disc_new_classes_per_capita",
        "disc_first_discoverers_share",
        "disc_discoverer_concentration",
        "disc_adoption_lag",
        "disc_equilibrium_index",
    ]
    for key in expected_keys:
        assert key in m, f"Metric key {key} missing from layer.metrics()"
        val = m[key]
        assert np.isfinite(val), f"Metric key {key} has non-finite value: {val}"

    # Values within logical bounds
    assert 0.0 <= m["disc_discoverer_concentration"] <= 1.0
    assert 0.0 <= m["disc_first_discoverers_share"] <= 1.0
    assert 0.0 <= m["disc_equilibrium_index"] <= 1.0

    # 5. State roundtrip
    state = layer.state_dict()
    assert "last_consumed_tick" in state
    assert "last_n_compounds" in state
    assert "tracker" in state
    assert "ledger" in state

    restored_layer = DiscoveryLayer(sim, window=50)
    restored_layer.load_state_dict(state)

    assert restored_layer.last_consumed_tick == layer.last_consumed_tick
    assert restored_layer.last_n_compounds == layer.last_n_compounds
    assert len(restored_layer.ledger) == len(layer.ledger)
    assert np.array_equal(restored_layer.deception_log(), layer.deception_log())

    m_restored = restored_layer.metrics()
    for key in expected_keys:
        assert np.isclose(m_restored[key], m[key]), f"Mismatch in metric {key} after roundtrip"


def test_trade_consumption_and_price_dispersion():
    """Verify trades in sim.trades_window are consumed and yield price dispersion metrics."""
    cfg = WorldConfig(n_agents=200, width=24, height=24, max_agents=800)
    sim = Sim(cfg)
    layer = DiscoveryLayer(sim, window=20)
    layer.on_init()

    # Step once to advance tick to 1
    sim.step()

    # Inject mock trade records into sim.trades_window
    from thermobox.market import Trade

    # Trade in cell 0: 2.0 units of cid 10 for 1.0 unit of cid 11 (ratio = 0.5)
    t1 = Trade(tick=1, cell=0, a_id=10, b_id=20, a_cid=10, a_qty=2.0, b_cid=11, b_qty=1.0)
    # Trade in cell 1: 1.0 unit of cid 10 for 3.0 units of cid 11 (ratio = 3.0)
    t2 = Trade(tick=1, cell=1, a_id=30, b_id=40, a_cid=10, a_qty=1.0, b_cid=11, b_qty=3.0)
    sim.trades_window.extend([t1, t2])

    layer.after_step()

    assert len(layer.tracker.trades) == 2

    m = layer.metrics()
    assert "disc_price_dispersion_trend" in m
    assert "disc_price_dispersion_slope" in m
    assert "disc_price_dispersion_last" in m
    assert "disc_arbitrage_share" in m

    assert np.isfinite(m["disc_price_dispersion_slope"])
    assert np.isfinite(m["disc_price_dispersion_last"])
    assert m["disc_price_dispersion_last"] > 0.0
