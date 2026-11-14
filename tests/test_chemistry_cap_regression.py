"""Regression tests for W18: bounded compound catalog and safe pollution_index."""
from __future__ import annotations

import math

from thermobox.godot_bridge import WorldSession


def test_no_runaway_chemistry_720_ticks_zero_agents():
    """720 ticks with agents=0 must not explode n_compounds or crash pollution_index."""
    session = WorldSession.create(seed=1, size="small", agents=0)
    n_init = session.sim.chem.n_compounds
    n_200 = None
    for tick in range(1, 721):
        session.step(1)
        if tick == 200:
            n_200 = session.sim.chem.n_compounds
    n_720 = session.sim.chem.n_compounds
    assert n_init > 0
    assert n_720 <= 256
    assert n_720 == n_200
    pi = session.sim.eco.pollution_index()
    assert math.isfinite(pi) and pi >= 0.0


def test_pollution_index_ignores_out_of_bounds_cid():
    """Out-of-range waste_cid entries must not raise IndexError in pollution_index."""
    session = WorldSession.create(seed=1, size="small", agents=0)
    eco = session.sim.eco
    eco.waste_cid[0, 0] = eco.chem.n_compounds + 50
    eco.waste_qty[0, 0] = 1.0
    pi = eco.pollution_index()
    assert math.isfinite(pi) and pi >= 0.0
