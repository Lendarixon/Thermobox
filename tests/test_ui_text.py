"""A4 readable English UI: labels, memory lines, and event log."""
import numpy as np

from thermobox.contracts import WorldConfig, A_CONSUME
from thermobox.sim import Sim
from thermobox import inventory as inv
from ui.game import Game
from ui.text import compound_label, formula_name, knowledge_line


def test_compound_label_real_symbols():
    from thermobox.chem import Chem
    chem = Chem(1, 9, elements="real")
    assert chem.element_symbols is not None
    for e in range(9):
        assert compound_label(chem, e) == chem.element_symbols[e]


def test_compound_label_random_letters():
    from thermobox.chem import Chem
    chem = Chem(4, 8)
    assert chem.element_symbols is None
    assert [compound_label(chem, e) for e in range(8)] == list("ABCDEFGH")


def test_compound_label_isomer_suffix():
    from thermobox.chem import Chem
    chem = Chem(4, 8)
    pair = None
    for a in range(8):
        for b in range(a, 8):
            for c in range(8):
                atoms = (a, b, c)
                variants = []
                for bonds in (tuple(sorted(((0, 1, 1), (1, 2, 1)))),
                              tuple(sorted(((0, 1, 1), (0, 2, 1)))),
                              tuple(sorted(((0, 2, 1), (1, 2, 1))))):
                    try:
                        variants.append(chem.intern(atoms, bonds))
                    except ValueError:
                        pass
                uniq = sorted(set(variants))
                if len(uniq) > 1:
                    pair = uniq[:2]
                    break
            if pair:
                break
        if pair:
            break
    assert pair is not None, "no same-formula pair found"
    base = formula_name(list(chem.graph(pair[0])[0]),
                        [chr(ord("A") + i) for i in range(8)])
    assert compound_label(chem, pair[0]) == "%s#1" % base
    assert compound_label(chem, pair[1]) == "%s#2" % base


def test_memory_lines_have_no_raw_tuple(tmp_path):
    sim = Sim(WorldConfig(seed=4, width=16, height=16, n_agents=0, max_agents=12))
    sim.add_player()
    game = Game(sim, save_dir=tmp_path)
    game.refresh()
    lines = game.memory_lines()
    assert lines
    assert "[" not in "".join(lines)
    assert "]" not in "".join(lines)
    assert any("empty" in line for line in lines)


def test_event_log_shows_consume(tmp_path):
    sim = Sim(WorldConfig(seed=4, width=16, height=16, n_agents=0, max_agents=12))
    p = sim.add_player()
    game = Game(sim, save_dir=tmp_path)
    sim.a["x"][p] = sim.a["y"][p] = 8
    sim.a["energy"][p] = 10
    inv.add(sim.a, p, sim.food_cid, 8)
    game.refresh()
    label = compound_label(sim.chem, sim.food_cid)
    game.queue({"act": A_CONSUME, "cid": sim.food_cid, "qty": 4})
    for _ in range(game.sim.decide_period + 1):
        game.update(force=True)
        if any("Ate" in line and label in line for line in game.log):
            break
    assert any("Ate" in line and label in line for line in game.log)
    assert all("= [" not in line for line in game.log if "Ate" in line)
    assert all("Compound " not in line for line in game.log if "Ate" in line)
