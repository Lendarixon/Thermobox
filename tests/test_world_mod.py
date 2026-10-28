import sys
from pathlib import Path
import numpy as np
import pytest

# Ensure thermobox root is accessible if running in isolated partial workspace
workspace_tb = (Path(__file__).resolve().parent.parent / "thermobox").resolve()
desktop_tb = Path("C:/Users/ninja/Desktop/Thermobox/thermobox").resolve()

for p in [workspace_tb.parent, desktop_tb.parent]:
    if p.exists() and str(p) not in sys.path:
        sys.path.insert(0, str(p))

try:
    import thermobox
    for tb_dir in [workspace_tb, desktop_tb]:
        if tb_dir.exists() and str(tb_dir) not in thermobox.__path__:
            thermobox.__path__.insert(0, str(tb_dir))
except ImportError:
    pass

from thermobox.contracts import WorldConfig, GENE_NAMES, A_SEIZE
from thermobox.sim import Sim
from thermobox.world_mod import ModifiersLayer


def make_test_sim() -> Sim:
    cfg = WorldConfig(n_agents=150, width=24, height=24, max_agents=500)
    return Sim(cfg)


def test_hungry_strength_multiplier_less_than_fed():
    sim = make_test_sim()
    layer = ModifiersLayer(sim)

    # Agent 0: fed and healthy
    sim.a["health"][0] = 1.0
    sim.a["energy"][0] = 80.0 * sim.cfg.base_metab

    # Agent 1: hungry and healthy
    sim.a["health"][1] = 1.0
    sim.a["energy"][1] = 0.0

    mults = layer.trait_multiplier("strength", np.array([0, 1]))

    assert len(mults) == 2
    assert np.isclose(mults[0], 1.0, atol=1e-3)
    assert mults[1] < 1.0
    assert mults[1] < mults[0]


def test_starved_accumulate_wear_and_lifespan_multiplier():
    sim = make_test_sim()
    layer = ModifiersLayer(sim)

    # Agent 0: fed, healthy, peaceful
    sim.a["health"][0] = 1.0
    sim.a["energy"][0] = 80.0 * sim.cfg.base_metab
    sim.a["attacked_by"][0] = -1
    sim.a["last_action"][0] = 0

    # Agent 1: starved
    sim.a["health"][1] = 1.0
    sim.a["energy"][1] = 0.0
    sim.a["attacked_by"][1] = -1
    sim.a["last_action"][1] = 0

    # Step layer forward
    for _ in range(3):
        layer.after_step()

    assert layer.wear.wear[1] > layer.wear.wear[0]

    mults = layer.lifespan_multiplier(np.array([0, 1]))
    assert mults[1] < 1.0
    assert mults[0] >= 1.0


def test_newborn_and_death_reset():
    sim = make_test_sim()
    layer = ModifiersLayer(sim)

    child_idx = 10
    dead_idx = 20

    # Put arbitrary wear on slots
    layer.wear.wear[child_idx] = 4.5
    layer.wear.wear[dead_idx] = 3.2

    # on_birth resets child wear
    layer.on_birth(child=child_idx, mother=0, father=1)
    assert layer.wear.wear[child_idx] == 0.0
    child_mult = layer.lifespan_multiplier(np.array([child_idx]))
    assert child_mult[0] >= 1.0

    # on_death resets dead wear
    layer.on_death(np.array([dead_idx]))
    assert layer.wear.wear[dead_idx] == 0.0


def test_state_roundtrip():
    sim = make_test_sim()
    layer = ModifiersLayer(sim)

    layer.wear.wear[5] = 1.25
    layer.wear.wear[15] = -0.15
    layer.wear.wear[50] = 2.75

    state = layer.state_dict()
    assert "wear" in state

    layer2 = ModifiersLayer(sim)
    layer2.load_state_dict(state)

    np.testing.assert_allclose(layer2.wear.wear, layer.wear.wear)


def test_hooks_return_aligned_and_finite():
    sim = make_test_sim()
    layer = ModifiersLayer(sim)

    idx = np.array([0, 5, 23, 77, 149])

    # All gene names from contracts
    for gene in GENE_NAMES:
        mult = layer.trait_multiplier(gene, idx)
        assert isinstance(mult, np.ndarray)
        assert mult.shape == (len(idx),)
        assert mult.dtype == np.float32
        assert np.all(np.isfinite(mult))
        assert np.all(mult > 0.0)

    # Lifespan multiplier
    life_mult = layer.lifespan_multiplier(idx)
    assert isinstance(life_mult, np.ndarray)
    assert life_mult.shape == (len(idx),)
    assert life_mult.dtype == np.float32
    assert np.all(np.isfinite(life_mult))
    assert np.all(life_mult > 0.0)

    # Empty array edge case
    empty_idx = np.array([], dtype=int)
    empty_mult = layer.trait_multiplier("strength", empty_idx)
    assert len(empty_mult) == 0
    empty_life = layer.lifespan_multiplier(empty_idx)
    assert len(empty_life) == 0


def test_metrics_present_and_finite():
    sim = make_test_sim()
    layer = ModifiersLayer(sim)

    layer.after_step()
    metrics = layer.metrics()

    assert "mod_mean_wear" in metrics
    assert "mod_mean_lifespan_mult" in metrics
    assert isinstance(metrics["mod_mean_wear"], float)
    assert isinstance(metrics["mod_mean_lifespan_mult"], float)
    assert np.isfinite(metrics["mod_mean_wear"])
    assert np.isfinite(metrics["mod_mean_lifespan_mult"])


def test_stress_causes_wear():
    sim = make_test_sim()
    layer = ModifiersLayer(sim)

    # Agent 0: fed, calm
    sim.a["health"][0] = 1.0
    sim.a["energy"][0] = 80.0 * sim.cfg.base_metab
    sim.a["attacked_by"][0] = -1
    sim.a["last_action"][0] = 0

    # Agent 1: fed, but attacked
    sim.a["health"][1] = 1.0
    sim.a["energy"][1] = 80.0 * sim.cfg.base_metab
    sim.a["attacked_by"][1] = 99
    sim.a["last_action"][1] = 0

    # Agent 2: fed, but seizing
    sim.a["health"][2] = 1.0
    sim.a["energy"][2] = 80.0 * sim.cfg.base_metab
    sim.a["attacked_by"][2] = -1
    sim.a["last_action"][2] = A_SEIZE

    layer.after_step()

    assert layer.wear.wear[1] > layer.wear.wear[0]
    assert layer.wear.wear[2] > layer.wear.wear[0]
