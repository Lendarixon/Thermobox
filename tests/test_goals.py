"""B2 goals: tracker meals / children / death+succession, goal lines, save/load."""
from thermobox.contracts import WorldConfig, A_CONSUME
from thermobox.sim import Sim
from thermobox import inventory as inv, genetics
from ui.game import Game


def make_game(tmp_path, seed=11):
    sim = Sim(WorldConfig(seed=seed, width=16, height=16, n_agents=0, max_agents=12))
    p = sim.add_player()
    game = Game(sim, save_dir=tmp_path)
    sim.a["x"][p] = sim.a["y"][p] = 8
    sim.a["energy"][p] = 100
    game.refresh()
    return game


def test_tracker_counts_forced_consume(tmp_path):
    game = make_game(tmp_path)
    sim = game.sim
    p = sim.player
    inv.add(sim.a, p, sim.food_cid, 8)
    game.refresh()
    game.queue({"act": A_CONSUME, "cid": sim.food_cid, "qty": 4})
    for _ in range(sim.decide_period + 1):
        game.update(force=True)
        if game.tracker.current.get("meals", 0) >= 1:
            break
    assert game.tracker.current.get("meals", 0) >= 1


def test_tracker_counts_forced_child_and_death(tmp_path):
    from thermobox.contracts import G_FECUND
    game = make_game(tmp_path)
    sim = game.sim
    p = sim.player
    old_id = int(sim.a["id"][p])
    # Force fertility through the real sim birth path: max fecundity, adult
    # age, topped-up energy; sim.step then emits a real birth event.
    sim.a["genome"][p, G_FECUND] = 255
    sim.a["age_ticks"][p] = 200
    for _ in range(3000):
        sim.a["energy"][p] = 150
        game.update(force=True)
        if game.tracker.current.get("children", 0) >= 1:
            break
    assert game.tracker.current.get("children", 0) == 1
    sim.kill(sim.player, cause="test-cause")
    for _ in range(4):
        game.update(force=True)
        if game.generation == 2:
            break
    assert game.generation == 2
    assert len(game.tracker.past) == 1
    assert game.tracker.past[0]["cause"] == "test-cause"
    assert game.tracker.current["generation"] == 2
    assert game.summary_overlay
    lines = game.goal_lines()
    assert len(lines) == 5
    assert all(l.startswith("[x] ") or l.startswith("[ ] ") for l in lines)
    assert all("/" in l for l in lines)


def test_goal_lines_format(tmp_path):
    game = make_game(tmp_path)
    lines = game.goal_lines()
    assert [l.split("] ", 1)[1].rsplit(" ", 1)[0] for l in lines] == [
        "Survive 500 ticks", "Raise a child", "Discover a reaction",
        "Complete a trade", "Store 200 energy"]
    assert lines[0].endswith("0/500")


def test_save_load_round_trip_keeps_tracker(tmp_path):
    game = make_game(tmp_path)
    sim = game.sim
    inv.add(sim.a, sim.player, sim.food_cid, 8)
    game.refresh()
    game.queue({"act": A_CONSUME, "cid": sim.food_cid, "qty": 4})
    for _ in range(sim.decide_period + 1):
        game.update(force=True)
        if game.tracker.current.get("meals", 0) >= 1:
            break
    assert game.tracker.current.get("meals", 0) >= 1
    game.save()
    before_current = dict(game.tracker.current)
    before_past = [dict(r) for r in game.tracker.past]
    before_gen = game.generation
    game.load()
    assert game.generation == before_gen
    assert game.tracker.current == before_current
    assert game.tracker.past == before_past
    assert game.tracker.current.get("meals", 0) >= 1
