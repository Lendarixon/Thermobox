import numpy as np
import pytest

from thermobox.contracts import (
    WorldConfig,
    A_REST,
    A_MOVE,
    G_PERCEPT,
)
from thermobox.sim import Sim
from thermobox import genetics, inventory as inv


def test_determinism_per_seed_equal_metrics_80_ticks():
    cfg1 = WorldConfig(n_agents=150, width=24, height=24, seed=42)
    cfg2 = WorldConfig(n_agents=150, width=24, height=24, seed=42)
    sim1 = Sim(cfg1)
    sim2 = Sim(cfg2)
    for _ in range(80):
        sim1.step()
        sim2.step()
    assert sim1.tick == 80 and sim2.tick == 80
    assert sim1.metrics.history == sim2.metrics.history
    for key in sim1.a:
        np.testing.assert_array_equal(sim1.a[key], sim2.a[key])


def test_no_negative_energy_and_inventory():
    cfg = WorldConfig(n_agents=150, width=24, height=24, seed=17)
    sim = Sim(cfg)
    for _ in range(80):
        sim.step()
        assert np.all(sim.a["energy"] >= 0)
        assert np.all(sim.a["inv_qty"] >= 0)
    assert np.all(sim.eco.stock >= 0)


def test_mass_ledger_drift_below_tolerance():
    cfg = WorldConfig(n_agents=150, width=24, height=24, seed=23)
    sim = Sim(cfg)
    for _ in range(120):
        sim.step()
    ledger = sim.ledger()
    assert abs(ledger["mass_drift"]) < 1e-3
    assert abs(ledger["mass_drift_absolute"]) < 1.0


def test_alive_agents_always_inside_map_boundaries():
    cfg = WorldConfig(n_agents=150, width=24, height=24, seed=31)
    sim = Sim(cfg)
    for _ in range(80):
        sim.step()
        alive = sim.a["alive"]
        assert np.all(sim.a["x"][alive] >= 0)
        assert np.all(sim.a["x"][alive] < sim.cfg.width)
        assert np.all(sim.a["y"][alive] >= 0)
        assert np.all(sim.a["y"][alive] < sim.cfg.height)


def test_dead_agents_have_empty_inventory():
    cfg = WorldConfig(n_agents=150, width=24, height=24, seed=99)
    sim = Sim(cfg)
    for _ in range(80):
        sim.step()
    alive_idx = np.flatnonzero(sim.a["alive"])[0]
    inv.add(sim.a, alive_idx, sim.food_cid, 5.0)
    assert inv.total_qty(sim.a, alive_idx, sim.food_cid) > 0
    sim._die(alive_idx, "starve")
    dead = ~sim.a["alive"]
    assert dead.sum() > 0
    assert np.all(sim.a["inv_qty"][dead] == 0)
    assert np.all(sim.a["inv_cid"][dead] == -1)
    assert np.all(sim.a["energy"][dead] == 0)


def test_save_load_roundtrip_gives_identical_subsequent_states(tmp_path):
    cfg = WorldConfig(n_agents=150, width=24, height=24, seed=55)
    sim = Sim(cfg)
    for _ in range(30):
        sim.step()
    save_path = tmp_path / "sim_checkpoint.npz"
    sim.save(save_path)
    restored = Sim.load(save_path)
    for _ in range(30):
        sim.step()
        restored.step()
    assert sim.tick == restored.tick == 60
    assert sim.metrics.history == restored.metrics.history
    for key in sim.a:
        np.testing.assert_array_equal(sim.a[key], restored.a[key])


def test_regulate_shrinks_and_grows_active_limit():
    cfg = WorldConfig(n_agents=150, width=24, height=24, max_agents=1000, seed=1)
    sim = Sim(cfg)
    sim.active_limit = 500
    target_tps = 10.0
    sim.last_tps = 2.0
    shrunk = sim.regulate(target_tps)
    assert shrunk < 500
    sim.last_tps = 20.0
    grown = sim.regulate(target_tps)
    assert grown > shrunk
    sim.last_tps = 10.0
    unchanged = sim.regulate(target_tps)
    assert unchanged == grown


def test_player_view_contains_no_data_beyond_perception_radius():
    cfg = WorldConfig(n_agents=150, width=24, height=24, seed=42)
    sim = Sim(cfg)
    p = sim.add_player()
    for _ in range(10):
        sim.step()
    view = sim.player_view()
    px, py = view["x"], view["y"]
    radius = genetics.trait(sim.a["genome"][p], G_PERCEPT)
    assert len(view["cells"]) > 0
    for cell in view["cells"]:
        dist = abs(cell["x"] - px) + abs(cell["y"] - py)
        assert dist <= radius
        for other in cell["agents"]:
            assert set(other.keys()) == {"id", "strength"}
    visible_cells = {c["cell"] for c in view["cells"]}
    far_x = (px + radius + 2) % cfg.width
    far_y = (py + radius + 2) % cfg.height
    far_cell = far_y * cfg.width + far_x
    assert far_cell not in visible_cells
    for k in view["knowledge"]:
        if k["kind"] == "place":
            parts = k["subject"].replace("cell ", "").split(",")
            cx, cy = int(parts[0]), int(parts[1])
            assert abs(cx - px) + abs(cy - py) <= radius


def test_player_rules_fire_in_order():
    cfg = WorldConfig(n_agents=150, width=24, height=24, seed=42)
    sim = Sim(cfg)
    p = sim.add_player()
    sim.player_rules = [
        ({"energy_lt": 100}, {"act": A_MOVE, "dir": (1, 0)}),
        ({"energy_lt": 200}, {"act": A_REST}),
    ]
    sim.a["energy"][p] = 50.0
    while (sim.tick + sim.a["id"][p]) % sim.decide_period != 0:
        sim.step()
    sim.step()
    assert sim.a["last_action"][p] == A_MOVE

    sim.a["energy"][p] = 150.0
    while (sim.tick + sim.a["id"][p]) % sim.decide_period != 0:
        sim.step()
    sim.step()
    assert sim.a["last_action"][p] == A_REST


def test_player_manual_action_preempts_rules():
    cfg = WorldConfig(n_agents=150, width=24, height=24, seed=42)
    sim = Sim(cfg)
    p = sim.add_player()
    sim.player_rules = [({}, {"act": A_REST})]
    sim.set_player_action({"act": A_MOVE, "dir": (0, 1)})
    while (sim.tick + sim.a["id"][p]) % sim.decide_period != 0:
        sim.step()
    sim.step()
    assert sim.a["last_action"][p] == A_MOVE
    for _ in range(sim.decide_period):
        sim.step()
    assert sim.a["last_action"][p] == A_REST


def test_active_limit_gates_population_births():
    cfg = WorldConfig(n_agents=150, width=24, height=24, max_agents=300, seed=10)
    sim = Sim(cfg)
    initial_alive = int(sim.a["alive"].sum())
    sim.active_limit = initial_alive
    for _ in range(40):
        sim.step()
    assert sim.a["alive"].sum() <= sim.active_limit
