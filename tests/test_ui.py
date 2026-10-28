"""UI contract tests: real Sim, real pygame drawing, synthetic keyboard input."""
import os
os.environ['SDL_VIDEODRIVER'] = 'dummy'
os.environ['SDL_AUDIODRIVER'] = 'dummy'
os.environ['PYGAME_HIDE_SUPPORT_PROMPT'] = '1'

import pygame

from thermobox.contracts import WorldConfig, A_REST, A_HARVEST, A_MOVE
from thermobox.sim import Sim
from ui.game import Game
from ui.window import run
from ui.tui import frame


def make_game(tmp_path, agents=12):
    return Game(Sim(WorldConfig(seed=4, width=10, height=10,
                               n_agents=agents, max_agents=100)), save_dir=tmp_path)


def key(code, unicode='', mod=0):
    return pygame.event.Event(pygame.KEYDOWN, key=code, unicode=unicode, mod=mod)


def test_dummy_200_frames_with_keyboard(tmp_path):
    game = make_game(tmp_path)
    starter_rules = list(game.sim.player_rules)
    records = {}
    schedule = {
        0: [key(pygame.K_SPACE, ' ')],
        1: [key(pygame.K_RIGHT)], 4: [key(pygame.K_h, 'h')],
        10: [key(pygame.K_SPACE, ' ')], 30: [key(pygame.K_SPACE, ' ')],
        40: [key(pygame.K_x, 'x')], 41: [key(pygame.K_RETURN)],
        42: [key(pygame.K_RETURN)], 43: [key(pygame.K_RETURN)],
        44: [key(pygame.K_DOWN) for _ in range(7)],
        45: [key(pygame.K_RETURN)], 46: [key(pygame.K_x, 'x')],
        60: [key(pygame.K_5, '5')], 62: [key(pygame.K_MINUS, '-')],
        65: [key(pygame.K_1, '1')],
        70: [key(pygame.K_s, 'S', pygame.KMOD_SHIFT)],
        80: [key(pygame.K_PAGEDOWN)], 90: [key(pygame.K_PAGEUP)],
    }
    def events(n):
        if n in (11, 30):
            records[n] = game.sim.tick
        if n == 5:
            records['commands'] = list(game.log)
        return schedule.get(n, [])
    assert run(game, max_frames=200, realtime=False, event_source=events) == 200
    assert records[11] == records[30]
    assert game.sim.player_rules == starter_rules + [({'energy_lt': 30.0}, {'act': A_REST})]
    assert game.sim.tick >= 170
    assert any('Queued move' in s for s in records['commands'])
    assert any('Queued harvest' in s for s in records['commands'])
    assert game.view['alive']
    assert not game.paused


def test_move_pause_harvest_and_rule_priority(tmp_path):
    game = make_game(tmp_path, agents=0)  # Always add player even if population is empty.
    start = game.view['x'], game.view['y']
    direction = 'left' if start[0] > 0 else 'right'
    game.key('space')
    game.key(direction)
    for _ in range(4):
        assert game.update(force=True) == 0
    assert game.sim.tick == 0
    game.key('space')
    for _ in range(game.sim.decide_period):
        game.update(force=True)
    assert game.view['x'] == start[0] + (-1 if direction == 'left' else 1)
    game.key('h')
    assert game._manual[-1] == {'act': A_HARVEST, 'target': ('bio', 0)}
    game.sim.player_rules[:] = [({'hungry': True}, {'act': A_REST})]
    assert game.matches({'energy_lt': game.view['energy'] + 1})
    assert game.matches({'health_lt': 1.1})
    game.view['inv'] = {12: 2.0}
    assert game.matches({'inv_has': 12})
    assert not game.matches({'inv_has': 13})


def test_rule_adapter_dispatch_and_manual_override(tmp_path, monkeypatch):
    game = make_game(tmp_path, agents=0)
    game.sim.player_rules[:] = [({'inv_has': 7}, {'act': A_REST})]
    game.view['inv'] = {7: 1.0}
    sent = []
    monkeypatch.setattr(game.sim, 'set_player_action', lambda action: sent.append(action))
    monkeypatch.setattr(game.sim, 'step', lambda: setattr(game.sim, 'tick', game.sim.tick + 1))
    # Freeze view during this dispatch check; a real step normally updates it.
    monkeypatch.setattr(game, 'refresh', lambda: None)
    for _ in range(game.sim.decide_period):
        game.update(force=True)
    assert sent[-1] == {'act': A_REST}
    game.queue({'act': A_MOVE, 'dir': (1, 0)})
    for _ in range(game.sim.decide_period):
        game.update(force=True)
    assert sent[-1]['act'] == A_MOVE


def test_save_load_rules_and_ui_state(tmp_path):
    game = make_game(tmp_path, agents=0)
    game.sim.player_rules[:] = [({'hungry': True}, {'act': A_REST})]
    game.generation = 3
    game.speed = 4
    old_id = game.view['id']
    old_cells = dict(game.known_cells)
    game.key('f5')
    assert (tmp_path / 'quicksave.npz').is_file()
    game.sim.player_rules.clear()
    game.generation = 9
    game.key('f9')
    assert game.sim.player_rules == [({'hungry': True}, {'act': A_REST})]
    assert game.generation == 3 and game.speed == 4
    assert game.view['id'] == old_id
    assert set(game.known_cells) == set(old_cells)
    assert any('Loaded' in line for line in game.log)


def test_menus_knowledge_fog_and_ascii(tmp_path):
    game = make_game(tmp_path, agents=0)
    game.sim.player_rules.clear()
    exposed = {(c['x'], c['y']) for c in game.view['cells']}
    assert set(game.known_cells) == exposed
    assert '?' in frame(game)
    assert frame(game).isascii()
    game.view['knowledge'] = [
        dict(kind='recipe', subject='subject 12', value=[2, -3, 0], conf_eff=.2,
             age_ticks=17, src=4, hops=2),
        dict(kind='prop', subject='subject 10', value=[0, 3, 0], conf_eff=.9,
             age_ticks=2, src=-1, hops=0)]
    assert game.memories()[0]['conf_eff'] == .9
    assert 'source 4' in '\n'.join(game.memory_lines())
    game.key('r')
    assert len(game.menu[1]) == 1
    game.key('enter')
    assert game._manual[-1] == {'act': 3, 'reaction': 2}
    game.view['inv'] = {10: 4.0, 12: 2.0}
    game.key('t')
    game.key('enter')
    assert game.input_prompt.startswith('Offer quantity')
    game.key('enter')
    assert game.menu[0].startswith('Want')
    game.key('enter')
    assert game._manual[-1]['give'] == (10, 1.0)
    game.key('x')
    game.sim.player_rules.append(({'health_lt': .5}, {'act': A_REST}))
    game.rules_menu()
    game.key('down')
    game.key('enter')
    game.key('down')  # Rule detail: remove rather than edit.
    game.key('enter')
    assert game.sim.player_rules == []


def test_succession_visible_and_clears_old_observations(tmp_path, monkeypatch):
    game = make_game(tmp_path, agents=0)
    view = dict(game.view, id=game.view['id'] + 1)
    game.known_cells[(999, 999)] = {'x': 999, 'y': 999}
    calls = []
    monkeypatch.setattr(game.sim, 'player_view', lambda: view)
    monkeypatch.setattr(game.sim, 'succeed_player', lambda: calls.append(True))
    game.refresh()
    assert calls and game.generation == 2
    assert (999, 999) not in game.known_cells
    assert 'Player died' in game.log[-1]


def test_slow_atomic_tick_defers_remaining_work_and_pause_clears_it(tmp_path, monkeypatch):
    game = make_game(tmp_path, agents=0)
    game.speed = 5
    now = [100.0]
    monkeypatch.setattr('ui.game.time.perf_counter', lambda: now[0])
    def slow_step():
        game.sim.tick += 1
        now[0] += .08
    monkeypatch.setattr(game.sim, 'step', slow_step)
    assert game.update(force=True) == 1
    assert game._pending_ticks == 15
    # The controller returns after one tick, allowing input/rendering to run.
    game.key('space')
    assert game.update(force=True) == 0
    assert game._pending_ticks == 0
