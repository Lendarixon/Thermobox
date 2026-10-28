"""UI tests for optional world layers in Thermobox."""
import os
os.environ['SDL_VIDEODRIVER'] = 'dummy'
os.environ['SDL_AUDIODRIVER'] = 'dummy'
os.environ['PYGAME_HIDE_SUPPORT_PROMPT'] = '1'

import pygame
import pytest

from thermobox.contracts import WorldConfig
from thermobox.sim import Sim
from ui.game import Game
from ui.window import Window, run, FOG_COLOR


def cell_color(window, x, y, dx=0.15, dy=0.15):
    """Helper returning the (r, g, b) colour of cell (x, y) on the window screen."""
    return window.cell_color(x, y, dx=dx, dy=dy)


def get_cell_color(window, x, y, dx=0.15, dy=0.15):
    """Alias helper returning the (r, g, b) colour of cell (x, y) on the window screen."""
    return window.cell_color(x, y, dx=dx, dy=dy)


def test_ui_layers_30_frames_with_all_flags_on():
    """Run 30 frames with geography, sexes, matter_effects, info_channels active without exception."""
    cfg = WorldConfig(
        geography=True,
        sexes=True,
        matter_effects=True,
        info_channels=True,
        n_agents=150,
        width=24,
        height=24,
        seed=42,
    )
    sim = Sim(cfg)
    game = Game(sim)
    frames = run(game, max_frames=30, realtime=False)
    assert frames == 30


def test_ui_layers_30_frames_with_all_flags_off():
    """Run 30 frames with all layer flags off without exception."""
    cfg = WorldConfig(
        geography=False,
        sexes=False,
        matter_effects=False,
        info_channels=False,
        n_agents=150,
        width=24,
        height=24,
        seed=42,
    )
    sim = Sim(cfg)
    game = Game(sim)
    frames = run(game, max_frames=30, realtime=False)
    assert frames == 30


def test_ui_layers_drawing_and_fog():
    """Verify drawing details when layers are active: terrain, legend, social, info, matter, fog."""
    cfg = WorldConfig(
        geography=True,
        sexes=True,
        matter_effects=True,
        info_channels=True,
        n_agents=150,
        width=24,
        height=24,
        seed=42,
    )
    sim = Sim(cfg)
    game = Game(sim)
    game.help_visible = False
    window = Window(game)
    try:
        game.help_visible = False
        window.draw()

        # 1. Unknown cell keeps fog colour (7, 11, 17)
        known = set(game.known_cells.keys())
        ox, oy, size, x0, y0, cols, rows = window.map_geometry
        unknown_cell = None
        for cy in range(y0, y0 + rows):
            for cx in range(x0, x0 + cols):
                if (cx, cy) not in known:
                    unknown_cell = (cx, cy)
                    break
            if unknown_cell:
                break

        assert unknown_cell is not None
        assert cell_color(window, *unknown_cell) == FOG_COLOR
        assert window.cell_color(*unknown_cell) == (7, 11, 17)

        # 2. Known cell has terrain colour (not fog)
        px, py = game.view['x'], game.view['y']
        assert (px, py) in known
        assert cell_color(window, px, py) != FOG_COLOR

        # 3. Terrain legend is drawn
        labels = [t for t, _ in window.text_bounds]
        assert any('Ocean' in t for t in labels)
        assert any('Forest' in t for t in labels)
        assert any('River' in t for t in labels)

        # 4. SocialLayer: player's own sex, expression, competence bars
        soc = game.social_layer
        assert soc is not None
        p_row = sim.player
        expected_sex = 'M' if (int(soc.sex_chr[p_row, 0]) + int(soc.sex_chr[p_row, 1])) >= 1 else 'F'
        assert any(f'Sex: {expected_sex}' in t for t in labels)
        assert any('Expr:' in t for t in labels)
        assert any('Competence:' in t for t in labels)
        assert any('harv' in t for t in labels)
        assert any('react' in t for t in labels)

        # 5. InfoLayer: channel success x%
        assert any('channel success' in t for t in labels)

        # 6. MatterLayer: count of known cells with deposited matter
        assert any('known cells with deposited matter' in t for t in labels)

        # Deposit matter in the player's cell and check count updates
        mat = game.matter_layer
        assert mat is not None
        player_cell_idx = py * cfg.width + px
        mat.deposit(player_cell_idx, cid=1, qty=10.0)
        assert game.known_deposited_matter_count() >= 1
        window.draw()
        updated_labels = [t for t, _ in window.text_bounds]
        assert any('1 known cells with deposited matter' in t for t in updated_labels)
    finally:
        pygame.quit()


def test_ui_layers_all_flags_off_unchanged():
    """Verify that when layers are off, plain fog palette is used and no layer UI is drawn."""
    cfg = WorldConfig(
        geography=False,
        sexes=False,
        matter_effects=False,
        info_channels=False,
        n_agents=150,
        width=24,
        height=24,
        seed=42,
    )
    sim = Sim(cfg)
    game = Game(sim)
    game.help_visible = False
    window = Window(game)
    try:
        game.help_visible = False
        window.draw()

        known = set(game.known_cells.keys())
        ox, oy, size, x0, y0, cols, rows = window.map_geometry
        unknown_cell = None
        for cy in range(y0, y0 + rows):
            for cx in range(x0, x0 + cols):
                if (cx, cy) not in known:
                    unknown_cell = (cx, cy)
                    break
            if unknown_cell:
                break

        assert unknown_cell is not None
        # Unknown cell keeps fog colour
        assert cell_color(window, *unknown_cell) == (7, 11, 17)

        # Layer UI should not be present
        labels = [t for t, _ in window.text_bounds]
        assert not any('channel success' in t for t in labels)
        assert not any('known cells with deposited matter' in t for t in labels)
        assert not any('Sex:' in t for t in labels)
        assert not any('Competence:' in t for t in labels)
        assert not any('Ocean' in t for t in labels)
        # Default map text is present
        assert any('green: plants | blue: minerals' in t for t in labels)
    finally:
        pygame.quit()
