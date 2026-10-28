"""Release gates: missing physics integration must fail visibly, never skip."""
import inspect

import numpy as np

from thermobox.chem import Chem
from thermobox.contracts import WorldConfig
from thermobox.sim import Sim


def test_physics_configuration_activates_chemistry_and_layer():
    assert "physics" in inspect.signature(Chem).parameters, "Card H: Chem physics mode is missing"
    sim = Sim(WorldConfig(seed=1, width=8, height=8, n_agents=8, max_agents=16, physics=True))
    assert getattr(sim.chem, "physics", False), "Sim did not enable physical chemistry"
    layers = [layer for layer in sim.layers if type(layer).__name__ == "PhysicsLayer"]
    assert len(layers) == 1, "Card D / sim wiring: PhysicsLayer must be active exactly once"
    assert layers[0].knowledge_inheritance_fraction() == 0.0
    assert sim.cell_temperature(np.array([0, 1])) is not None
    for _ in range(200):
        sim.step()
        ledger = sim.ledger()
        assert abs(ledger["mass_drift"]) < 1e-6
