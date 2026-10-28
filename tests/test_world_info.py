"""Tests for thermobox/world_info.py (InfoLayer).

Verifies:
- exchange_phase returns True and runs alongside real Sim.
- Energy is never negative across 100 ticks of simulation and manual calls.
- Communication success rate is strictly bounded in [0, 1].
- Association agreement increases with repeated interaction vs initial.
- All metrics are finite and properly formatted.
- State roundtrip (lexicon production and association arrays) is exact.
- Mass total is conserved at 0.0.
"""
from __future__ import annotations

import sys
from pathlib import Path
import numpy as np
import pytest

# Ensure workspace root and fallback packages are accessible
_WORKSPACE_ROOT = Path(__file__).resolve().parents[1]
_FALLBACK_REPO = Path(r"C:\Users\ninja\Desktop\Thermobox")
for p in (_WORKSPACE_ROOT, _FALLBACK_REPO):
    if str(p) not in sys.path and p.exists():
        sys.path.insert(0, str(p))

import thermobox
_LOCAL_TB = str(_WORKSPACE_ROOT / "thermobox")
if _LOCAL_TB not in thermobox.__path__:
    thermobox.__path__.insert(0, _LOCAL_TB)

from thermobox.contracts import WorldConfig, A_TELL
from thermobox.sim import Sim
from thermobox import channels, knowledge
from thermobox.world_info import InfoLayer


def test_vertical_slice_100_ticks():
    """Run real Sim(WorldConfig(n_agents=200, width=24, height=24, max_agents=800), flags False)

    Verifies over 100 ticks:
    - exchange_phase returns True.
    - Energy of all alive agents remains non-negative (>= 0).
    - Success rate is in [0, 1].
    - Metrics are finite floats.
    - Mass total is 0.0.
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
    layer = InfoLayer(sim)

    assert layer.mass_total() == 0.0

    for tick in range(100):
        # exchange_phase hook called once per tick
        handled = layer.exchange_phase()
        assert handled is True

        sim.step()

        # Energy is never negative
        alive = sim.a["alive"]
        assert np.all(sim.a["energy"][alive] >= 0.0)

    # Check metrics
    m = layer.metrics()
    expected_keys = {
        "info_success_rate",
        "info_energy_spent",
        "info_assoc_agreement_within_cells",
        "info_distinct_patterns_per_meaning",
        "info_mutual_information_bits",
    }
    assert expected_keys.issubset(m.keys())

    for k, v in m.items():
        assert isinstance(v, float)
        assert np.isfinite(v), f"Metric {k} must be finite, got {v}"

    assert 0.0 <= m["info_success_rate"] <= 1.0
    assert m["info_energy_spent"] >= 0.0
    assert 0.0 <= m["info_assoc_agreement_within_cells"] <= 1.0
    assert 0.0 <= m["info_distinct_patterns_per_meaning"] <= 1.0
    assert m["info_mutual_information_bits"] >= 0.0


def test_agreement_increases_with_repeated_interaction():
    """Verify association agreement between agents strictly increases with repeated interaction."""
    cfg = WorldConfig(n_agents=10, width=8, height=8, max_agents=50)
    sim = Sim(cfg)
    layer = InfoLayer(sim, n_meanings=32, symbols=4, alphabet=8)

    # Place agents 0 and 1 in the exact same cell with ample energy
    sim.a["alive"][0] = True
    sim.a["alive"][1] = True
    sim.a["x"][0] = 2
    sim.a["y"][0] = 2
    sim.a["x"][1] = 2
    sim.a["y"][1] = 2
    sim.a["energy"][0] = 500.0
    sim.a["energy"][1] = 500.0
    sim.a["last_action"][0] = A_TELL

    initial_agreement = channels.association_agreement(layer.lexicons, 0, 1)

    # Perform repeated targeted interactions between speaker 0 and listener 1
    spec = layer.spec
    for step in range(60):
        meaning = step % 8
        pattern = channels.encode(layer.lexicons, speaker=0, meaning=meaning, rng=sim.rng)
        emit_cost, attend_cost = channels.costs(pattern, spec)
        sim.a["energy"][0] -= emit_cost
        sim.a["energy"][1] -= attend_cost

        # Ostensive learning and imitation
        channels.imitate_convention(layer.lexicons, learner=1, teacher=0, meaning=meaning, weight=0.6)
        channels.learn_ostensive(layer.lexicons, listener=1, pattern=pattern, referent_meaning=meaning, lr=0.3)
        channels.learn_ostensive(layer.lexicons, listener=0, pattern=pattern, referent_meaning=meaning, lr=0.1)

    final_agreement = channels.association_agreement(layer.lexicons, 0, 1)
    assert final_agreement > initial_agreement
    assert final_agreement >= 0.25


def test_state_roundtrip():
    """Verify state_dict and load_state_dict accurately preserve lexicon arrays and metrics."""
    cfg = WorldConfig(n_agents=20, width=10, height=10, max_agents=40)
    sim = Sim(cfg)
    layer1 = InfoLayer(sim)

    # Run several exchange steps to perturb state
    for _ in range(5):
        layer1.exchange_phase()

    state = layer1.state_dict()
    assert "production" in state
    assert "assoc" in state
    assert "heat_spent" in state

    layer2 = InfoLayer(sim)
    layer2.load_state_dict(state)

    np.testing.assert_array_equal(layer1.lexicons.production, layer2.lexicons.production)
    np.testing.assert_array_equal(layer1.lexicons.assoc, layer2.lexicons.assoc)
    assert layer1.heat_spent == layer2.heat_spent
    assert layer1._cumulative_hits == layer2._cumulative_hits
    assert layer1._cumulative_attempts == layer2._cumulative_attempts


def test_poor_agents_skip_and_never_negative_energy():
    """Verify that agents with zero energy do not transmit or attend, preventing negative energy."""
    cfg = WorldConfig(n_agents=4, width=4, height=4, max_agents=10)
    sim = Sim(cfg)
    layer = InfoLayer(sim)

    sim.a["energy"][:] = 0.0
    sim.a["last_action"][:] = A_TELL

    layer.exchange_phase()

    assert np.all(sim.a["energy"] >= 0.0)
    assert layer.heat_spent == 0.0
