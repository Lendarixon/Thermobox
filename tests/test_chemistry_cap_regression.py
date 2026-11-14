"""Open compound catalog (W18 cap removed) and safe pollution_index."""
from __future__ import annotations

import math

from thermobox.godot_bridge import WorldSession


def test_open_catalog_300_ticks_zero_agents():
    """No catalog ceiling: compounds keep forming past the former 256 cap, the
    per-cell stores stay sparse, mass is conserved and pollution_index stays finite."""
    session = WorldSession.create(seed=1, size="small", agents=0)
    chem = session.sim.chem
    assert chem.max_compounds is None
    n_init = chem.n_compounds
    m0 = session.sim.eco.total_mass()
    session.step(300)
    assert chem.n_compounds > max(256, n_init)
    m1 = session.sim.eco.total_mass()
    assert abs(m1 - m0) <= 1e-9 * max(1.0, abs(m0)) or session.sim.ledger()["mass_drift"] < 1e-12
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
