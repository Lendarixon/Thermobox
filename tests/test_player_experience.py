"""Player acceptance: no manual input, equal economics, and visible controls.

Lifetime samples use the initial cohort with right censoring at 600 ticks.
No inventory/energy injections, mortality exemptions, or altered NPC rules.
"""
import os
os.environ['SDL_VIDEODRIVER'] = 'dummy'
os.environ['SDL_AUDIODRIVER'] = 'dummy'
os.environ['PYGAME_HIDE_SUPPORT_PROMPT'] = '1'

import numpy as np
import pytest
import pygame

from thermobox import genetics, inventory as inv
from thermobox.contracts import WorldConfig, A_MOVE, A_REST, A_HARVEST, A_CONSUME
from thermobox.sim import Sim
from ui.game import Game, HELP_LINES
from ui.window import Window
from ui.tui import frame


@pytest.fixture(scope='module')
def lifetime_samples():
    samples = []
    for seed in range(1, 6):
        sim = Sim(WorldConfig(seed=seed, n_agents=1500, max_agents=20000))
        p = sim.add_player()
        player_id = int(sim.a['id'][p])
        assert 55 <= sim.a['energy'][p] <= 85
        assert inv.contents(sim.a, p) == {}
        lifetimes = {i: 600 for i in range(1, 1501)}
        player_lifetime = 600
        for _ in range(600):
            sim.step()  # Idle human: ship defaults work without any UI adapter.
            for event in sim.events:
                if event['tick'] == sim.tick and event['type'] == 'death':
                    if event['agent'] in lifetimes:
                        lifetimes[event['agent']] = sim.tick
                    if event['agent'] == player_id:
                        player_lifetime = sim.tick
        assert abs(sim.ledger()['mass_drift']) < 1e-3
        # Same float32 ledger tolerance as test_sim's 500-tick conservation
        # contract; an absolute 1e-3 is below accumulated world-size roundoff.
        assert abs(sim.ledger()['energy_balance_err']) < .1
        samples.append((player_lifetime, np.median(list(lifetimes.values()))))
    print('Five-seed (player lifetime, NPC cohort median), censored at 600:', samples)
    return samples


def test_idle_player_lifetime_distribution(lifetime_samples):
    assert np.median([p for p, _ in lifetime_samples]) >= 150, lifetime_samples


def test_starter_rules_survive_400_and_match_npc_median(lifetime_samples):
    assert sum(p >= 400 for p, _ in lifetime_samples) >= 4, lifetime_samples
    assert np.median([p for p, _ in lifetime_samples]) >= np.median(
        [npc for _, npc in lifetime_samples]), lifetime_samples


def small_sim(seed=1):
    return Sim(WorldConfig(seed=seed, n_agents=0, max_agents=8, width=16, height=16))


def test_successor_endowment_ledger_rules_and_no_stale_action():
    sim = small_sim()
    p = sim.add_player()
    rules = list(sim.player_rules)
    sim.player_autopilot = True
    parent_id = int(sim.a['id'][p])
    location = int(sim.a['x'][p]), int(sim.a['y'][p])
    sim.set_player_action({'act': A_MOVE, 'dir': (1, 0)})
    sim._die(p, 'starve')
    before = sim.ledger()
    child = sim.succeed_player()
    assert sim.a['parent'][child] == parent_id
    assert (sim.a['x'][child], sim.a['y'][child]) == location
    assert sim.a['energy'][child] == genetics.CHILD_ENDOWMENT * sim.cfg.base_metab
    assert sim.a['wealth_peak'][child] == sim.a['energy'][child]
    assert sim.a['age_ticks'][child] == 0
    assert inv.contents(sim.a, child) == {}
    assert sim.player_rules == rules
    assert sim.player_autopilot
    assert sim._player_action is None
    assert sim.a['is_player'].sum() == 1
    assert sim.ledger()['energy_balance_err'] == pytest.approx(before['energy_balance_err'], abs=1e-8)
    assert sim.ledger()['mass_total'] == before['mass_total']
    assert sim.succeed_player() == child
    # An intentionally empty ruleset stays empty, including fallback births.
    sim.player_rules.clear()
    sim._die(child, 'starve')
    sim.succeed_player()
    assert sim.player_rules == []


def test_existing_child_keeps_endowment_inventory_and_knowledge():
    sim = small_sim()
    p = sim.add_player()
    child = 1
    assert genetics.reproduce(sim.a, p, None, child, sim.rng, sim.tick, sim.cfg)
    sim.a['x'][child], sim.a['y'][child] = sim.a['x'][p], sim.a['y'][p]
    # Transfer real harvested matter, not a synthetic inventory gift.
    cid = sim.food_cid
    sim._put(child, cid, sim.eco.harvest_bio(sim._cell(child), 0, 2))
    fields = ('energy', 'wealth_peak', 'genome', 'inv_cid', 'inv_qty', 'm_kind', 'l2_b')
    expected = {k: sim.a[k][child].copy() for k in fields}
    sim._die(p, 'starve')
    boundary = sim._energy_boundary
    assert sim.succeed_player() == child
    assert sim._energy_boundary == boundary
    for k in fields:
        np.testing.assert_array_equal(sim.a[k][child], expected[k])


def test_autopilot_uses_real_npc_chooser_manual_priority_and_save(tmp_path, monkeypatch):
    sim = small_sim()
    game = Game(sim, save_dir=tmp_path)
    game.key('p')
    assert game.autopilot
    original = sim._choose
    choices = []
    def choose(indices):
        result = original(indices)
        if sim.player in result:
            choices.append(result[sim.player])
        return result
    monkeypatch.setattr(sim, '_choose', choose)
    for _ in range(sim.decide_period):
        game.update(force=True)
    assert len(choices) == 1
    assert sim.a['last_action'][sim.player] == choices[-1]['act']
    game.queue({'act': A_REST})
    for _ in range(sim.decide_period):
        game.update(force=True)
    assert len(choices) == 1  # A queued manual action owns this turn.
    assert sim.a['last_action'][sim.player] == A_REST
    monkeypatch.delattr(sim, '_choose')  # Don't serialize a test-local callback.
    game.save()
    game.key('p')
    assert not game.autopilot
    game.load()
    assert game.autopilot


def test_starter_rule_conditions_and_ui_dispatch_agree():
    sim = small_sim()
    game = Game(sim)
    headless = small_sim()
    headless.add_player()
    for _ in range(160):
        for condition, _ in sim.player_rules:
            assert game.matches(condition) == sim._condition(sim.player, condition)
        game.update(force=True)
        headless.step()
        # Include harsh environments and succession: UI rule dispatch must not
        # change any physical result relative to headless starter delegation.
        for field in sim.a:
            np.testing.assert_array_equal(sim.a[field], headless.a[field])
        assert sim.events == headless.events
    assert sim.tick == headless.tick == 160
    assert any('harvest' in game.rule_label(c, a) for c, a in sim.player_rules)


def test_help_pause_hints_rule_edit_and_dummy_layout():
    game = Game(small_sim())
    window = Window(game)
    try:
        assert game.paused and game.help_visible
        assert game.update(force=True) == 0
        window.draw()
        assert 'Press Space' in frame(game)
        assert all(line.isascii() for line in HELP_LINES)
        assert any('MAP:' in text for text, _ in window.text_bounds)
        assert any('Confidence fades' in text for text, _ in window.text_bounds)
        assert all(window.screen.get_rect().contains(rect) for _, rect in window.text_bounds)
        window.events([pygame.event.Event(pygame.KEYDOWN, key=pygame.K_SPACE, unicode=' ')])
        assert not game.paused and not game.help_visible
        game.update(force=True)
        assert game.sim.tick == 1
        assert 'press C' in game.hint() or 'harvest' in game.hint() or 'Plants' in game.hint()
        window.draw()
        ox, oy, size, x0, y0, cols, rows = window.map_geometry
        assert size >= 25  # Default player-centered cells are readable.
        assert cols == 16 and rows == 15
        # Reopen help pauses time; closing help does not silently resume it.
        game.key('f1')
        assert game.help_visible and game.paused
        game.key('f1')
        assert not game.help_visible and game.paused
        assert 'Press Space' in game.hint()
        game.key('x')
        game.key('down')
        game.key('enter')  # Rule detail.
        game.key('enter')  # Edit.
        game.key('enter')  # Energy condition.
        game.input_text = '65'
        game.key('enter')
        for _ in range(7):
            game.key('down')
        game.key('enter')  # Rest replaces just the selected rule.
        assert game.sim.player_rules[0] == ({'energy_lt': 65.0}, {'act': A_REST})
        game.menu = None
        game.key('p')
        window.draw()
        assert any('AUTOPILOT ON' in text for text, _ in window.text_bounds)
    finally:
        pygame.quit()


def test_map_fog_memory_dimming_and_strength_are_view_only():
    game = Game(small_sim())
    window = Window(game)
    try:
        game.help_visible = False
        game.view['x'] = game.view['y'] = 7
        game.view['cells'] = [dict(x=7, y=7, bio=[8, 0], stock=[4], agents=[]),
                              dict(x=8, y=7, bio=[8, 0], stock=[4],
                                   agents=[dict(id=12, strength=2)])]
        game.known_cells = {(c['x'], c['y']): dict(c) for c in game.view['cells']}
        game.known_cells[(6, 7)] = dict(x=6, y=7, bio=[8, 0], stock=[4],
                                       agents=[dict(id=99, strength=999)])
        window.draw_map()
        ox, oy, size, x0, y0, _, _ = window.map_geometry
        def pixel(x, y, dx=.15, dy=.15):
            return window.screen.get_at((int(ox + (x - x0 + dx) * size),
                                         int(oy + (y - y0 + dy) * size)))[:3]
        assert sum(pixel(6, 7)) < sum(pixel(7, 7))
        assert pixel(5, 7) == (7, 11, 17)
        # A stale agent list is never rendered, even in remembered cell data.
        assert pixel(6, 7, .5, .5) != (250, 193, 106)
        assert pixel(8, 7, .5, .5) == (250, 193, 106)
        strong = pixel(8, 7, .5 + 3 / size, .5)
        game.view['cells'][1]['agents'][0]['strength'] = .5
        window.draw_map()
        assert strong == (250, 193, 106)
        assert pixel(8, 7, .5 + 3 / size, .5) != strong
    finally:
        pygame.quit()
