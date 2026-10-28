
import pytest

from unittest.mock import patch, MagicMock

from thermobox.sim import Sim

from thermobox.contracts import WorldConfig

from ui.game import Game
from thermobox.contracts import A_MOVE

import tempfile

import json

from pathlib import Path



def test_game_initialization():

    config = WorldConfig(seed=3, n_agents=120, width=24, height=24, max_agents=1000)

    sim = Sim(config)

    with tempfile.TemporaryDirectory() as tmp_path:

        game = Game(sim, save_dir=tmp_path)
        game.welcome()

        assert game.paused is True

        assert game.speed == 1



def test_game_update_paused():

    config = WorldConfig(seed=3, n_agents=120, width=24, height=24, max_agents=1000)

    sim = Sim(config)

    with tempfile.TemporaryDirectory() as tmp_path:

        game = Game(sim, save_dir=tmp_path)

        game.paused = True

        assert game.update() == 0



def test_game_speed_change():

    config = WorldConfig(seed=3, n_agents=120, width=24, height=24, max_agents=1000)

    sim = Sim(config)

    with tempfile.TemporaryDirectory() as tmp_path:

        game = Game(sim, save_dir=tmp_path)

        for speed in range(1, 6):

            game.speed = speed

            assert 1 <= game.speed <= 5



def test_game_key_movement():

    config = WorldConfig(seed=3, n_agents=120, width=24, height=24, max_agents=1000)

    sim = Sim(config)

    with tempfile.TemporaryDirectory() as tmp_path:

        game = Game(sim, save_dir=tmp_path)

        game.key('up')

        assert len(game._manual) == 1

        assert game._manual[0]['act'] == A_MOVE



def test_game_hint():

    config = WorldConfig(seed=3, n_agents=120, width=24, height=24, max_agents=1000)

    sim = Sim(config)

    with tempfile.TemporaryDirectory() as tmp_path:

        game = Game(sim, save_dir=tmp_path)

        hint = game.hint()

        assert isinstance(hint, str)

        assert len(hint) > 0



def test_game_memory_lines():

    config = WorldConfig(seed=3, n_agents=120, width=24, height=24, max_agents=1000)

    sim = Sim(config)

    with tempfile.TemporaryDirectory() as tmp_path:

        game = Game(sim, save_dir=tmp_path)

        lines = game.memory_lines()

        assert isinstance(lines, list)



def test_game_matches_energy_lt():

    config = WorldConfig(seed=3, n_agents=120, width=24, height=24, max_agents=1000)

    sim = Sim(config)

    with tempfile.TemporaryDirectory() as tmp_path:

        game = Game(sim, save_dir=tmp_path)

        assert game.matches({'energy_lt': 100}) is True



def test_game_save_load():

    config = WorldConfig(seed=3, n_agents=120, width=24, height=24, max_agents=1000)

    sim = Sim(config)

    with tempfile.TemporaryDirectory() as tmp_path:

        game = Game(sim, save_dir=tmp_path)

        game.save()

        game.load()

        assert game.sim.tick == 0



def test_game_rules_menu():

    config = WorldConfig(seed=3, n_agents=120, width=24, height=24, max_agents=1000)

    sim = Sim(config)

    with tempfile.TemporaryDirectory() as tmp_path:

        game = Game(sim, save_dir=tmp_path)

        game.rules_menu()

        assert game.menu is not None

