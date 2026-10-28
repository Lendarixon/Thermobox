import hashlib
import json

import numpy as np

from thermobox.contracts import *
from thermobox.sim import Sim
from thermobox import genetics, inventory as inv, knowledge


def config(**kwargs):
    values = dict(seed=1, width=16, height=16, n_agents=300, max_agents=600)
    values.update(kwargs)
    return WorldConfig(**values)


def digest(sim):
    return hashlib.sha256(json.dumps(sim.metrics.history, sort_keys=True).encode("ascii")).hexdigest()


def test_vertical_slice_determinism_and_conservation():
    first, second = Sim(config()), Sim(config())
    for _ in range(300):
        first.step()
        second.step()
    assert digest(first) == digest(second)
    for key in first.a:
        np.testing.assert_array_equal(first.a[key], second.a[key])
    assert abs(first.ledger()["mass_drift"]) < 1e-3
    assert np.all(first.a["energy"] >= 0)
    assert np.all(first.a["inv_qty"] >= 0)
    assert np.all(first.eco.stock >= 0)
    assert first.action_counts[A_MOVE] > 0
    assert first.action_counts[A_HARVEST] > 0
    assert first.action_counts[A_CONSUME] > 0


def test_500_tick_mass_ledger():
    sim = Sim(config(n_agents=80, max_agents=160, width=10, height=10))
    for _ in range(500):
        sim.step()
    assert abs(sim.ledger()["mass_drift"]) < 1e-3
    assert abs(sim.ledger()["energy_balance_err"]) < 0.1


def test_births_and_deaths_1500_ticks():
    sim = Sim(config(n_agents=60, max_agents=120, width=8, height=8))
    for _ in range(1500):
        sim.step()
    assert sim.births > 0
    assert sim.deaths > 0
    assert sum(row["births"] for row in sim.metrics.history) <= sim.births
    assert len(sim.events) <= 5000
    assert abs(sim.ledger()["mass_drift"]) < 1e-3


def test_player_view_privacy():
    sim = Sim(config(n_agents=2))
    p = sim.add_player()
    sim.a["x"][p] = sim.a["y"][p] = 0
    sim.a["genome"][p, G_PERCEPT] = 0
    sim.a["x"][0] = sim.a["y"][0] = 15
    sim.a["x"][1], sim.a["y"][1] = 1, 0
    knowledge.mem_write(sim.a, p, K_PLACE, 255, (-1, 99999, 0), 1, 0)
    knowledge.mem_write(sim.a, 1, K_PROP, sim.food_cid, (0, 123456, 0), 1, 0)
    view = sim.player_view()
    assert {c["cell"] for c in view["cells"]} == {0, 1, 16}
    assert all(abs(c["x"]) + abs(c["y"]) <= 1 for c in view["cells"])
    assert "123456" not in json.dumps(view)
    assert "99999" not in json.dumps(view)
    for cell in view["cells"]:
        for other in cell["agents"]:
            assert set(other) == {"id", "strength"}
            assert other["id"] != sim.a["id"][0]
    view["cells"][0]["stock"][0] = -999
    assert sim.eco.stock[0, 0] >= 0


def test_player_rules_manual_priority_and_consumption_mass():
    sim = Sim(config(n_agents=0, max_agents=4, width=4, height=4))
    p = sim.add_player()
    sim.a["energy"][p] = 10
    inv.add(sim.a, p, sim.food_cid, 8)
    mass = sim._mass_total()
    influx = sim.eco.influx_total
    sim.player_rules = [({"energy_lt": 30}, {"act": A_CONSUME, "cid": sim.food_cid, "qty": 8})]
    sim.set_player_action({"act": A_STORE})
    while (sim.tick + 1 + sim.a["id"][p]) % sim.decide_period:
        sim.step()
    sim.step()
    assert sim.a["last_action"][p] == A_STORE
    for _ in range(sim.decide_period):
        sim.step()
    assert sim.a["last_action"][p] == A_CONSUME
    assert inv.total_qty(sim.a, p, sim.food_cid) == 0
    assert abs(sim._mass_total() - mass - (sim.eco.influx_total - influx)) / mass < 1e-3


def test_succession_child_and_newborn_keep_rules():
    sim = Sim(config(n_agents=0, max_agents=5, width=4, height=4))
    p = sim.add_player()
    sim.a["energy"][p] = 100
    for child in (1, 2):
        assert genetics.reproduce(sim.a, p, None, child, sim.rng, sim.tick, sim.cfg)
    sim.a["energy"][1], sim.a["energy"][2] = 12, 18
    sim.player_rules = [({}, {"act": A_REST})]
    sim._die(p, "starve")
    assert sim.succeed_player() == 2
    sim._die(2, "starve")
    successor = sim.succeed_player()
    assert sim.a["alive"][successor]
    assert sim.a["is_player"].sum() == 1
    assert sim.player_rules == [({}, {"act": A_REST})]


def test_checkpoint_exact_continuation(tmp_path):
    sim = Sim(config(n_agents=20, max_agents=40, width=6, height=6))
    p = sim.add_player()
    sim.player_rules = [({}, {"act": A_REST})]
    sim.set_player_action({"act": A_MOVE, "dir": (1, 0)})
    for _ in range(25):
        sim.step()
    checkpoint = tmp_path / "world.npz"
    sim.save(checkpoint)
    restored = Sim.load(checkpoint)
    for _ in range(30):
        sim.step()
        restored.step()
    assert digest(sim) == digest(restored)
    assert sim.player == restored.player
    assert sim.player_rules == restored.player_rules
    assert sim.events == restored.events
    for key in sim.a:
        np.testing.assert_array_equal(sim.a[key], restored.a[key])


def test_budget_controller_limits_births_without_deleting_agents():
    sim = Sim(config(n_agents=10, max_agents=20, width=3, height=3))
    sim.last_tps = 1
    assert sim.regulate(5) == 16
    assert sim.a["alive"].sum() == 10
    sim.last_tps = 10
    assert sim.regulate(5) > 16


def test_explicit_barter_respects_give_and_want_and_preserves_mass():
    sim = Sim(config(n_agents=1, max_agents=3, width=3, height=3))
    p = sim.add_player()
    sim.a["x"][:] = sim.a["y"][:] = 1
    sim.a["genome"][:, G_CARRY] = 255
    inv.add(sim.a, p, 0, 12, age=3)
    inv.add(sim.a, 0, 1, 12, age=7)
    inv.add(sim.a, 0, 2, 1)
    sim._offers = {p: dict(act=A_OFFER, give=(0, 2), want=1), 0: dict(act=A_ACCEPT)}
    mass = sim._mass_total()
    trades = sim._clear_market([p, 0])
    assert len(trades) == 1
    trade = trades[0]
    assert trade.a_cid == 0 and trade.b_cid == 1
    assert 0 < trade.a_qty <= 2
    assert inv.total_qty(sim.a, p, 2) == 0
    assert abs(sim._mass_total() - mass) / mass < 1e-6


def test_reaction_and_death_drop_conserve_atoms_and_exergy():
    sim = Sim(config(n_agents=0, max_agents=2, width=3, height=3))
    p = sim.add_player()
    sim.a["energy"][p] = 100
    # Harvest real matter so the ledger has no synthetic inventory injection.
    for elem in (0, 1):
        q = sim.eco.harvest(sim._cell(p), elem, 2)
        sim._put(p, elem, q)
    mass = sim._mass_total()
    sim._reaction(p, dict(act=A_REACT))
    assert sim.reactions
    assert any(c >= sim.cfg.n_elements for c in inv.contents(sim.a, p))
    sim._die(p, "toxin")
    assert not sim.a["alive"][p]
    assert sim.a["energy"][p] == 0
    assert sim.a["inv_qty"][p].sum() == 0
    assert abs(sim._mass_total() - mass) / mass < 1e-6


def test_standing_orders_match_between_decision_turns(monkeypatch):
    sim = Sim(config(n_agents=2, max_agents=2, width=3, height=3))
    sim.a["x"][:] = sim.a["y"][:] = 1
    sim.a["genome"][:, G_CARRY] = 255
    inv.add(sim.a, 0, 0, 12)
    inv.add(sim.a, 1, 1, 12)
    sim._offers[0] = dict(act=A_OFFER)
    sim._offers[1] = dict(act=A_ACCEPT)
    monkeypatch.setattr(sim, "_choose", lambda idx: {})
    sim.step()
    assert sim.trades_total == 1


def test_headless_writes_required_reports(tmp_path, capsys):
    from headless import main
    assert main(["--ticks", "2", "--agents", "5", "--out", str(tmp_path)]) == 0
    assert (tmp_path / "metrics.csv").read_text(encoding="ascii").startswith("tick,n_alive,")
    report = (tmp_path / "report.md").read_text(encoding="ascii")
    assert "chemistry_plateau" in report
    assert "mass_drift" in report
    assert "assembly_max" in report
    capsys.readouterr().out.encode("ascii")
