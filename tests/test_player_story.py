"""A player story through the real controller and current simulation."""
import numpy as np

from thermobox.contracts import (WorldConfig, A_MOVE, A_HARVEST, A_CONSUME,
    A_REACT, A_EXPLORE, A_OFFER, A_ACCEPT, A_SEIZE, A_REST, G_CARRY,
    G_STRENGTH, K_PLACE)
from thermobox.sim import Sim
from thermobox import inventory as inv, genetics, knowledge
from ui.game import Game


def assert_private(sim):
    view = sim.player_view()
    radius = view['traits']['percept']
    for cell in view['cells']:
        assert abs(cell['x'] - view['x']) + abs(cell['y'] - view['y']) <= radius
        for agent in cell['agents']:
            assert set(agent) == {'id', 'strength'}
    for memory in view['knowledge']:
        if memory['kind'] == 'place':
            x, y = map(int, memory['subject'].split()[-1].split(','))
            assert abs(x - view['x']) + abs(y - view['y']) <= radius


def dispatch(game, action):
    game.queue(action)
    for _ in range(game.sim.decide_period):
        game.update(force=True)
        assert_private(game.sim)
        if not game._manual:
            assert game.sim.a['last_action'][game.sim.player] == action['act']
            return
    raise AssertionError('queued player action never dispatched')


def test_player_story_actions_rules_death_and_descendant(tmp_path):
    sim = Sim(WorldConfig(seed=4, width=16, height=16, n_agents=0, max_agents=12))
    p = sim.add_player()
    assert sim.add_player() == p
    game = Game(sim, save_dir=tmp_path)
    sim.a['x'][p] = sim.a['y'][p] = 8
    sim.a['genome'][p, G_CARRY] = 255
    sim.a['energy'][p] = 100
    game.refresh()
    knowledge.mem_write(sim.a, p, K_PLACE, 0, (-1, 999, 0), 1, sim.tick)
    assert_private(sim)
    dispatch(game, {'act': A_MOVE, 'dir': (1, 0)})
    assert sim.a['x'][p] == 9
    dispatch(game, {'act': A_HARVEST, 'target': ('bio', 0), 'qty': 8})
    assert inv.total_qty(sim.a, p, sim.food_cid) > 0
    quantity = inv.total_qty(sim.a, p, sim.food_cid)
    dispatch(game, {'act': A_CONSUME, 'cid': sim.food_cid, 'qty': .1})
    assert inv.total_qty(sim.a, p, sim.food_cid) < quantity
    # Choose an available fragmentation recipe; resolution remains unmocked.
    candidates = sim.chem.candidate_reactions([sim.food_cid], np.random.default_rng(12))
    reaction = next(r for r in candidates if sim.food_cid in r.consumes
                    and all(c < sim.cfg.n_elements for c in r.produces))
    sim.reactions.append(reaction)
    dispatch(game, {'act': A_REACT, 'reaction': len(sim.reactions) - 1})
    assert any(e['type'] == 'react' for e in sim.events)
    dispatch(game, {'act': A_EXPLORE})
    assert any(e['type'] == 'explore' for e in sim.events)

    # Create a real child, co-located, and preserve it through the story.
    sim.a['energy'][p] = 150
    child = next(i for i in range(len(sim.a['alive'])) if not sim.a['alive'][i])
    assert genetics.reproduce(sim.a, p, None, child, sim.rng, sim.tick, sim.cfg)
    sim.a['genome'][child, G_CARRY] = 255
    sim.a['energy'][child] = 100
    sim.a['x'][child], sim.a['y'][child] = sim.a['x'][p], sim.a['y'][p]
    # Explicit barter uses normal subjective market clearing and real cargo.
    sim.a['inv_cid'][[p, child]] = -1
    sim.a['inv_qty'][[p, child]] = 0
    inv.add(sim.a, p, 0, 12)
    inv.add(sim.a, child, 1, 12)
    while (sim.tick + 1 + sim.a['id'][p]) % sim.decide_period:
        game.update(force=True)
    sim.a['x'][child], sim.a['y'][child] = sim.a['x'][p], sim.a['y'][p]
    sim._offers[child] = {'act': A_ACCEPT}
    trades = sim.trades_total
    dispatch(game, {'act': A_OFFER, 'give': (0, 2), 'want': 1})
    assert sim.trades_total > trades
    assert inv.total_qty(sim.a, p, 1) > 0

    # Force a survivable attempt; success is stochastic, dispatch is required.
    sim.a['genome'][p, G_STRENGTH] = 0
    sim.a['genome'][child, G_STRENGTH] = 255
    sim.a['health'][p] = sim.a['health'][child] = 1
    while (sim.tick + 1 + sim.a['id'][p]) % sim.decide_period:
        game.update(force=True)
    sim.a['x'][child], sim.a['y'][child] = sim.a['x'][p], sim.a['y'][p]
    dispatch(game, {'act': A_SEIZE, 'target_id': int(sim.a['id'][child])})
    assert any(e['type'] == 'seize' for e in sim.events)
    assert sim.player == p and sim.a['alive'][child]

    sim.player_rules[:] = [({'energy_lt': 1000}, {'act': A_MOVE, 'dir': (-1, 0)})]
    before = int(sim.a['x'][p])
    for _ in range(sim.decide_period):
        game.update(force=True)
    assert sim.a['x'][p] == before - 1
    assert sim.a['last_action'][p] == A_MOVE
    # Manual rest overrides the matching rule for exactly one turn.
    dispatch(game, {'act': A_REST})
    old_id = int(sim.a['id'][p])
    sim.a['x'][child], sim.a['y'][child] = sim.a['x'][p], sim.a['y'][p]
    sim.a['energy'][child] = 100
    sim.a['energy'][p] = 0
    game.update(force=True)
    assert not sim.a['alive'][p]
    assert sim.player == child == sim.succeed_player()
    assert sim.a['parent'][child] == old_id
    assert sim.a['is_player'].sum() == 1
    assert game.generation == 2
    assert sim.player_rules[0][0] == {'energy_lt': 1000}
    assert any(e['type'] == 'death' and e['agent'] == old_id for e in sim.events)
    assert_private(sim)
