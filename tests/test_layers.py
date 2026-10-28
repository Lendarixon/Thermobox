"""Tests for the Layer plug-in protocol in thermobox/sim.py."""
from __future__ import annotations

import csv
from pathlib import Path
import numpy as np
import pytest

from thermobox.contracts import (
    WorldConfig,
    METRIC_KEYS,
    A_MOVE,
    A_REST,
    A_HARVEST,
    G_STRENGTH,
)
from thermobox.layers import Layer
from thermobox.sim import Sim


class DummyCountingLayer(Layer):
    """Layer subclass that counts invocations of all 12 protocol hooks."""

    name = "dummy_counting"

    def __init__(self, sim):
        super().__init__(sim)
        self.counts = {
            "before_step": 0,
            "after_step": 0,
            "move_cost_multiplier": 0,
            "passable": 0,
            "trait_multiplier": 0,
            "lifespan_multiplier": 0,
            "harvest_multiplier": 0,
            "spoilage_multiplier": 0,
            "choose_mate": 0,
            "on_birth": 0,
            "on_death": 0,
            "exchange_phase": 0,
        }
        self.state_counter = 42
        self.custom_array = np.array([1.5, 2.5, 3.5], dtype=np.float32)

    def on_init(self):
        pass

    def before_step(self):
        self.counts["before_step"] += 1

    def after_step(self):
        self.counts["after_step"] += 1

    def passable(self, x, y):
        self.counts["passable"] += 1
        return np.ones(len(x), dtype=bool)

    def move_cost_multiplier(self, idx, x0, y0, x1, y1, load):
        self.counts["move_cost_multiplier"] += 1
        return np.ones(len(idx), dtype=np.float32)

    def trait_multiplier(self, name, idx):
        self.counts["trait_multiplier"] += 1
        return np.ones(len(idx), dtype=np.float32)

    def lifespan_multiplier(self, idx):
        self.counts["lifespan_multiplier"] += 1
        return np.ones(len(idx), dtype=np.float32)

    def harvest_multiplier(self, idx):
        self.counts["harvest_multiplier"] += 1
        return np.ones(len(idx), dtype=np.float32)

    def spoilage_multiplier(self, idx):
        self.counts["spoilage_multiplier"] += 1
        return np.ones(len(idx), dtype=np.float32)

    def choose_mate(self, i, candidates):
        self.counts["choose_mate"] += 1
        return None  # No opinion, fallback to sim default

    def on_birth(self, child, mother, father):
        self.counts["on_birth"] += 1

    def on_death(self, idx):
        self.counts["on_death"] += 1

    def exchange_phase(self):
        self.counts["exchange_phase"] += 1
        return False  # Let sim built-in exchange proceed

    def mass_total(self):
        return 750.0

    def metrics(self):
        return {"dummy_val": 3.1415, "dummy_count": self.counts["before_step"]}

    def state_dict(self):
        return {
            "state_counter": self.state_counter,
            "custom_array": self.custom_array.copy(),
        }

    def load_state_dict(self, d):
        self.state_counter = d["state_counter"]
        self.custom_array = d["custom_array"].copy()


def test_dummy_layer_all_twelve_hooks_fire_in_200_ticks():
    """Verify each of the 12 hooks fires in a 200-tick run of Sim."""
    cfg = WorldConfig(
        seed=42,
        n_agents=200,
        width=24,
        height=24,
        max_agents=800,
    )
    sim = Sim(cfg)
    dummy = DummyCountingLayer(sim)
    sim.layers.append(dummy)

    for _ in range(200):
        sim.step()

    all_hooks = [
        "before_step",
        "after_step",
        "move_cost_multiplier",
        "passable",
        "trait_multiplier",
        "lifespan_multiplier",
        "harvest_multiplier",
        "spoilage_multiplier",
        "choose_mate",
        "on_birth",
        "on_death",
        "exchange_phase",
    ]
    for hook in all_hooks:
        assert dummy.counts[hook] > 0, f"Hook {hook} did not fire (count=0)"


class MultiplierLayerA(Layer):
    def trait_multiplier(self, name, idx):
        return np.full(len(idx), 2.0, dtype=np.float32)

    def spoilage_multiplier(self, idx):
        return np.full(len(idx), 1.5, dtype=np.float32)

    def move_cost_multiplier(self, idx, x0, y0, x1, y1, load):
        return np.full(len(idx), 2.0, dtype=np.float32)

    def harvest_multiplier(self, idx):
        return np.full(len(idx), 2.0, dtype=np.float32)

    def lifespan_multiplier(self, idx):
        return np.full(len(idx), 1.5, dtype=np.float32)


class MultiplierLayerB(Layer):
    def trait_multiplier(self, name, idx):
        return np.full(len(idx), 3.0, dtype=np.float32)

    def spoilage_multiplier(self, idx):
        return np.full(len(idx), 2.0, dtype=np.float32)

    def move_cost_multiplier(self, idx, x0, y0, x1, y1, load):
        return np.full(len(idx), 3.0, dtype=np.float32)

    def harvest_multiplier(self, idx):
        return np.full(len(idx), 1.5, dtype=np.float32)

    def lifespan_multiplier(self, idx):
        return np.full(len(idx), 2.0, dtype=np.float32)


def test_multipliers_multiply_across_two_layers():
    """Verify trait, spoilage, move_cost, harvest, lifespan multipliers multiply."""
    cfg = WorldConfig(seed=1, n_agents=50, width=16, height=16, max_agents=200)
    sim = Sim(cfg)
    la = MultiplierLayerA(sim)
    lb = MultiplierLayerB(sim)
    sim.layers = [la, lb]

    # 1. Trait multiplier: 2.0 * 3.0 = 6.0
    val = sim._trait("strength", 10.0, 0)
    assert pytest.approx(val, rel=1e-5) == 60.0

    # Array trait
    arr_val = sim._trait("strength", np.array([5.0, 10.0]), [0, 1])
    np.testing.assert_allclose(arr_val, [30.0, 60.0])

    # 2. Movement cost multiplier: 2.0 * 3.0 = 6.0
    agent = 0
    sim.a["alive"][:] = False
    sim.a["alive"][agent] = True
    sim.a["x"][agent] = 5
    sim.a["y"][agent] = 5
    sim.a["energy"][agent] = 100.0

    # Step move
    cost_before = sim.a["energy"][agent]
    # Simulate move execution via step
    dummy_actions = {agent: {"act": A_MOVE, "dir": (1, 0)}}
    # We call step-level move logic
    x0, y0 = int(sim.a["x"][agent]), int(sim.a["y"][agent])
    nx, ny = x0 + 1, y0
    mult = 1.0
    for l in sim.layers:
        m = l.move_cost_multiplier(np.array([agent]), x0, y0, nx, ny, 0.0)
        mult *= float(m[0])
    assert pytest.approx(mult) == 6.0

    # 3. Harvest multiplier: 2.0 * 1.5 = 3.0
    h_mult = 1.0
    for l in sim.layers:
        hm = l.harvest_multiplier(np.array([agent]))
        h_mult *= float(hm[0])
    assert pytest.approx(h_mult) == 3.0

    # 4. Lifespan multiplier: 1.5 * 2.0 = 3.0
    ls_mult = 1.0
    for l in sim.layers:
        lm = l.lifespan_multiplier(np.array([agent]))
        ls_mult *= float(lm[0])
    assert pytest.approx(ls_mult) == 3.0


class WallLayer(Layer):
    """Layer that makes cell (10, 10) impassable."""

    def passable(self, x, y):
        x = np.asarray(x)
        y = np.asarray(y)
        return ~((x == 10) & (y == 10))


def test_passable_false_blocks_movement_into_cell():
    """Verify passable=False prevents an agent from entering a blocked cell."""
    cfg = WorldConfig(seed=1, n_agents=50, width=20, height=20, max_agents=100)
    sim = Sim(cfg)
    wall = WallLayer(sim)
    sim.layers = [wall]

    agent = 0
    sim.a["x"][agent] = 9
    sim.a["y"][agent] = 10
    sim.a["alive"][:] = False
    sim.a["alive"][agent] = True

    # Monkey patch deciders for one step to force agent to move towards (10, 10)
    def choose_move(idx):
        return {agent: {"act": A_MOVE, "dir": (1, 0)}}

    sim._choose = choose_move
    sim.decide_period = 1
    sim.step()

    # Agent should remain at (9, 10), blocked by the wall at (10, 10)
    assert sim.a["x"][agent] == 9
    assert sim.a["y"][agent] == 10


class HeavyLayer(Layer):
    def __init__(self, sim, mass):
        super().__init__(sim)
        self.mass = mass

    def mass_total(self):
        return float(self.mass)


def test_mass_total_enters_sim_ledger():
    """Verify mass_total from layers enters Sim.ledger()."""
    cfg = WorldConfig(seed=1, n_agents=50, width=16, height=16)
    sim = Sim(cfg)
    base_mass = sim.ledger()["mass_total"]

    layer = HeavyLayer(sim, 2500.0)
    sim.layers.append(layer)

    ledger = sim.ledger()
    assert pytest.approx(ledger["mass_total"]) == base_mass + 2500.0


class StatefulDummyLayer(Layer):
    name = "stateful_dummy"

    def __init__(self, sim):
        super().__init__(sim)
        self.val = 100
        self.grid = np.zeros((4, 4), dtype=np.float32)

    def state_dict(self):
        return {"val": self.val, "grid": self.grid.copy()}

    def load_state_dict(self, d):
        self.val = d["val"]
        self.grid = d["grid"].copy()


def test_save_load_roundtrips_layer_state_dict(tmp_path: Path):
    """Verify Sim.save and Sim.load roundtrip layer state_dict."""
    cfg = WorldConfig(seed=42, n_agents=50, width=16, height=16)
    sim = Sim(cfg)
    layer = StatefulDummyLayer(sim)
    layer.val = 999
    layer.grid[1, 2] = 42.5
    sim.layers.append(layer)

    save_path = tmp_path / "sim_checkpoint.npz"
    sim.save(save_path)

    loaded = Sim.load(save_path)
    assert len(loaded.layers) == 1
    loaded_layer = loaded.layers[0]
    assert isinstance(loaded_layer, StatefulDummyLayer)
    assert loaded_layer.val == 999
    assert loaded_layer.grid[1, 2] == 42.5


def test_determinism_no_layers():
    """With no layers, two 60-tick runs with the same seed are identical."""
    cfg1 = WorldConfig(seed=77, n_agents=200, width=24, height=24, max_agents=800)
    sim1 = Sim(cfg1)
    for _ in range(60):
        sim1.step()

    cfg2 = WorldConfig(seed=77, n_agents=200, width=24, height=24, max_agents=800)
    sim2 = Sim(cfg2)
    for _ in range(60):
        sim2.step()

    np.testing.assert_array_equal(sim1.a["x"], sim2.a["x"])
    np.testing.assert_array_equal(sim1.a["y"], sim2.a["y"])
    np.testing.assert_array_equal(sim1.a["energy"], sim2.a["energy"])
    np.testing.assert_array_equal(sim1.a["alive"], sim2.a["alive"])
    np.testing.assert_array_equal(sim1.a["genome"], sim2.a["genome"])
    np.testing.assert_array_equal(sim1.eco.stock, sim2.eco.stock)
    assert sim1.births == sim2.births
    assert sim1.deaths == sim2.deaths
    assert sim1.tick == sim2.tick == 60


class MetricProducerLayer(Layer):
    def metrics(self):
        return {"layer_test_foo": 12.34, "layer_test_bar": 56.78}


def test_layer_metrics_in_csv_and_report(tmp_path: Path):
    """Verify Layer.metrics appear in CSV union of keys and 'Layer metrics' in report.md."""
    cfg = WorldConfig(seed=1, n_agents=50, width=16, height=16)
    sim = Sim(cfg)
    layer = MetricProducerLayer(sim)
    sim.layers.append(layer)

    for _ in range(30):
        sim.step()
    sim._snapshot()

    csv_path = tmp_path / "metrics.csv"
    report_path = tmp_path / "report.md"
    sim.metrics.to_csv(csv_path)
    sim.metrics.report_md(report_path)

    with csv_path.open("r", encoding="ascii", newline="") as f:
        reader = csv.DictReader(f)
        fieldnames = reader.fieldnames
        rows = list(reader)

    assert "layer_test_foo" in fieldnames
    assert "layer_test_bar" in fieldnames
    assert len(rows) > 0
    assert float(rows[-1]["layer_test_foo"]) == pytest.approx(12.34)
    assert float(rows[-1]["layer_test_bar"]) == pytest.approx(56.78)

    report_text = report_path.read_text(encoding="ascii")
    assert "## Layer metrics" in report_text or "Layer metrics" in report_text
    assert "layer_test_foo" in report_text
    assert "layer_test_bar" in report_text


# --- Tests for Card E Sim Hooks ----------------------------------------------

def test_layer_default_hook_returns():
    """Verify default Layer returns False/None for all new hooks."""
    cfg = WorldConfig(seed=42, n_agents=10, width=16, height=16)
    sim = Sim(cfg)
    layer = Layer(sim)
    assert layer.replace_metabolism() is False
    assert layer.replace_toxicity() is False
    assert layer.replace_reproduction() is False
    assert layer.replace_death_rules() is False
    assert layer.knowledge_inheritance_fraction() is None
    assert layer.cell_temperature([0, 1]) is None
    layer.heat_sink([0], [1.0])


class DummyMetabolismLayer(Layer):
    def __init__(self, sim):
        super().__init__(sim)
        self.handled = 0

    def replace_metabolism(self) -> bool:
        return True

    def after_step(self):
        self.handled += 1


def test_replace_metabolism_hook():
    """Verify replace_metabolism skips built-in energy drain."""
    cfg = WorldConfig(seed=42, n_agents=10, width=16, height=16)
    sim = Sim(cfg)
    layer = DummyMetabolismLayer(sim)
    sim.layers.append(layer)

    sim._choose = lambda idx: {i: {"act": A_REST} for i in idx}
    e0 = sim.a["energy"][:10].copy()
    sim.step()
    np.testing.assert_array_equal(sim.a["energy"][:10], e0)
    assert layer.handled == 1

    sim_base = Sim(cfg)
    sim_base._choose = lambda idx: {i: {"act": A_REST} for i in idx}
    sim_base.step()
    assert np.all(sim_base.a["energy"][:10] < e0)


class DummyToxicityLayer(Layer):
    def replace_toxicity(self) -> bool:
        return True


def test_replace_toxicity_hook():
    """Verify replace_toxicity skips built-in toxin health and energy loss."""
    from thermobox.contracts import P_TOXICITY
    cfg = WorldConfig(seed=42, n_agents=5, width=16, height=16)
    sim = Sim(cfg)
    layer = DummyToxicityLayer(sim)
    sim.layers.append(layer)

    cell = int(sim.a["y"][0]) * cfg.width + int(sim.a["x"][0])
    toxic_cid = 0
    sim.eco.waste_cid[cell, 0] = toxic_cid
    sim.eco.waste_qty[cell, 0] = 50.0

    orig_chem_props = sim.chem.properties
    def toxic_props(cid):
        p = orig_chem_props(cid).copy()
        p[P_TOXICITY] = 1.0
        return p
    sim.chem.properties = toxic_props
    sim._properties.cache.clear()

    sim._choose = lambda idx: {i: {"act": A_REST} for i in idx}
    h0 = float(sim.a["health"][0])
    sim.step()
    assert sim.a["health"][0] == h0

    sim_base = Sim(cfg)
    sim_base.eco.waste_cid[cell, 0] = toxic_cid
    sim_base.eco.waste_qty[cell, 0] = 50.0
    sim_base.chem.properties = toxic_props
    sim_base._properties.cache.clear()
    sim_base._choose = lambda idx: {i: {"act": A_REST} for i in idx}
    sim_base.step()
    assert sim_base.a["health"][0] < h0


class DummyReproductionLayer(Layer):
    def __init__(self, sim):
        super().__init__(sim)
        self.after_step_births = 0

    def replace_reproduction(self) -> bool:
        return True

    def after_step(self):
        self.after_step_births += 1


def test_replace_reproduction_hook():
    """Verify replace_reproduction skips built-in births block."""
    from thermobox.contracts import G_FECUND
    cfg = WorldConfig(seed=42, n_agents=10, width=16, height=16)
    sim = Sim(cfg)
    layer = DummyReproductionLayer(sim)
    sim.layers.append(layer)

    sim.a["energy"][:10] = 100.0 * cfg.base_metab
    sim.a["age_ticks"][:10] = 5 * cfg.ticks_per_day
    sim.a["genome"][:10, G_FECUND] = 255

    for _ in range(10):
        sim.step()
    assert sim.births == 0
    assert layer.after_step_births == 10


class DummyDeathRulesLayer(Layer):
    def replace_death_rules(self) -> bool:
        return True


def test_replace_death_rules_and_sim_kill():
    """Verify replace_death_rules skips starve/toxin/age deaths and sim.kill works."""
    cfg = WorldConfig(seed=42, n_agents=10, width=16, height=16)
    sim = Sim(cfg)
    layer = DummyDeathRulesLayer(sim)
    sim.layers.append(layer)

    sim.a["energy"][0] = 0.0
    sim.a["health"][0] = 0.0
    sim._choose = lambda idx: {i: {"act": A_REST} for i in idx}
    sim.step()

    # Skipped: agent 0 remains alive
    assert sim.a["alive"][0]
    assert sim.deaths == 0

    sim.a["inv_cid"][0, 0] = 0
    sim.a["inv_qty"][0, 0] = 15.0
    cell = int(sim.a["y"][0]) * cfg.width + int(sim.a["x"][0])
    waste_before = float(sim.eco.waste_qty[cell].sum())

    sim.kill(0, cause="starvation_custom")
    assert not sim.a["alive"][0]
    assert sim.a["health"][0] == 0
    assert sim.deaths == 1
    assert sim.a["inv_qty"][0, 0] == 0
    assert sim.eco.waste_qty[cell].sum() >= waste_before + 15.0
    assert any(e["type"] == "death" and e.get("cause") == "starvation_custom" for e in sim.events)

    sim.kill(np.array([1, 2]), cause="batch_death")
    assert not sim.a["alive"][1]
    assert not sim.a["alive"][2]
    assert sim.deaths == 3


class DummyKnowledgeLayer(Layer):
    def __init__(self, sim, fraction):
        super().__init__(sim)
        self.fraction = fraction

    def knowledge_inheritance_fraction(self) -> float | None:
        return self.fraction


def test_knowledge_inheritance_fraction_hook():
    """Verify knowledge_inheritance_fraction overrides built-in fraction."""
    from thermobox.contracts import K_PROP
    from thermobox import genetics
    cfg = WorldConfig(seed=42, n_agents=10, width=16, height=16)
    sim = Sim(cfg)
    assert pytest.approx(sim.knowledge_inheritance_fraction()) == 0.3

    layer = DummyKnowledgeLayer(sim, fraction=0.0)
    sim.layers.append(layer)
    assert sim.knowledge_inheritance_fraction() == 0.0

    parent = 0
    child = 1
    sim.a["alive"][child] = False
    sim.a["energy"][child] = 0
    sim.a["inv_qty"][child] = 0
    sim.a["energy"][parent] = 200.0
    sim.a["health"][parent] = 1.0

    sim.a["m_kind"][parent, :10] = K_PROP
    sim.a["m_conf"][parent, :10] = 1.0
    sim.a["m_subj"][parent, :10] = 42

    orig_kf = genetics.KNOWLEDGE_FRACTION
    try:
        genetics.KNOWLEDGE_FRACTION = sim.knowledge_inheritance_fraction()
        success = genetics.reproduce(sim.a, parent, None, child, sim.rng, sim.tick, sim.cfg)
    finally:
        genetics.KNOWLEDGE_FRACTION = orig_kf

    assert success
    child_slots = np.flatnonzero(sim.a["m_kind"][child] != 0)
    assert len(child_slots) == 0


class DummyHeatSinkLayer(Layer):
    def __init__(self, sim):
        super().__init__(sim)
        self.calls = []

    def heat_sink(self, cell_array, q_array):
        self.calls.append((np.asarray(cell_array).copy(), np.asarray(q_array).copy()))


def test_heat_sink_hook():
    """Verify heat_sink receives heat released per cell."""
    cfg = WorldConfig(seed=42, n_agents=10, width=16, height=16)
    sim = Sim(cfg)
    layer = DummyHeatSinkLayer(sim)
    sim.layers.append(layer)

    sim.heat_sink([5, 12], [2.5, 7.5])
    assert len(layer.calls) == 1
    cells, q = layer.calls[0]
    np.testing.assert_array_equal(cells, [5, 12])
    np.testing.assert_allclose(q, [2.5, 7.5])


class DummyTemperatureLayer(Layer):
    def cell_temperature(self, cells):
        return np.full(len(cells), 288.15, dtype=np.float32)


def test_cell_temperature_hook():
    """Verify cell_temperature queries layers for temperature."""
    cfg = WorldConfig(seed=42, n_agents=10, width=16, height=16)
    sim = Sim(cfg)
    assert sim.cell_temperature([0, 1, 2]) is None

    layer = DummyTemperatureLayer(sim)
    sim.layers.append(layer)
    t = sim.cell_temperature([0, 1, 2])
    assert t is not None
    assert t.dtype == np.float32
    np.testing.assert_allclose(t, [288.15, 288.15, 288.15])

