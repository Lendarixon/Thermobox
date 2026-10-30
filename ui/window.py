"""Pygame renderer; it never reads ecology, other agents, or global events."""
from __future__ import annotations

import os

os.environ.setdefault('PYGAME_HIDE_SUPPORT_PROMPT', '1')
import numpy as np
import pygame

from .game import compact, HELP_LINES

BG = (14, 20, 27)
PANEL = (23, 32, 42)
FG = (223, 232, 238)
MUTED = (145, 165, 180)
ACCENT = (103, 224, 183)
FOG_COLOR = (7, 11, 17)

BIOME_COLORS = {
    0: (25, 60, 130),    # ocean
    1: (235, 242, 246),  # ice
    2: (180, 190, 185),  # tundra
    3: (70, 130, 120),   # taiga
    4: (45, 110, 55),    # temperate forest
    5: (110, 170, 90),   # grassland
    6: (214, 186, 120),  # desert
    7: (150, 160, 90),   # savanna
    8: (30, 95, 45),     # rainforest
    9: (90, 140, 110),   # wetland
    10: (135, 135, 135), # alpine
}
ZONE_LEGEND = [
    'ocean', 'ice', 'tundra', 'taiga', 'temp.forest', 'grass', 'desert',
    'savanna', 'rainforest', 'wetland', 'alpine',
]
RIVER_COLOR = (40, 90, 220)


class Window:
    def __init__(self, game):
        self.game = game
        if game.sim.tick == 0 and not game.help_visible:
            game.welcome()
        self.full_map = False
        self.text_bounds = []
        pygame.display.init()
        pygame.font.init()
        self.screen = pygame.display.set_mode((1280, 720))
        pygame.display.set_caption('Thermobox | a life in a chemical world')
        self.font = pygame.font.SysFont(None, 21)
        self.small = pygame.font.SysFont(None, 19)
        self.title = pygame.font.SysFont(None, 28)
        pygame.key.set_repeat(250, 120)

    def text(self, text, x, y, color=FG, font=None, width=None):
        font = font or self.font
        text = str(text)
        if width:
            if font.size(text)[0] > width:
                while text and font.size(text + '...')[0] > width:
                    text = text[:-1]
                text = (text + '...') if text else '...'
        # Record un-clipped glyph bounds so layout checks catch screen overflow.
        self.text_bounds.append((text, pygame.Rect(x, y, *font.size(text))))
        self.screen.blit(font.render(text, True, color), (x, y))

    def panel(self, rect, title):
        pygame.draw.rect(self.screen, PANEL, rect, border_radius=8)
        self.text(title, rect[0] + 12, rect[1] + 9, ACCENT)

    def events(self, events):
        for event in events:
            if event.type == pygame.QUIT:
                self.game.running = False
            elif event.type == pygame.MOUSEWHEEL:
                self.game.knowledge_scroll = max(0, min(len(self.game.memory_lines()) - 1,
                                                       self.game.knowledge_scroll - event.y * 3))
            elif event.type == pygame.KEYDOWN:
                key = pygame.key.name(event.key)
                if key == 'm' and not (self.game.menu or self.game.input_prompt or self.game.help_visible):
                    self.full_map = not self.full_map
                    continue
                key = {'return': 'enter', '[+]': '+', 'keypad +': '+', 'keypad -': '-'}.get(key, key)
                if event.key == pygame.K_s and (getattr(event, 'mod', 0) & pygame.KMOD_SHIFT):
                    key = 'S'
                if getattr(event, 'unicode', '') == '+':
                    key = '+'
                self.game.key(key, getattr(event, 'unicode', ''))

    def cell_color(self, x, y, dx=0.15, dy=0.15):
        """Return (r, g, b) colour of cell (x, y) on the map screen."""
        if not hasattr(self, 'map_geometry'):
            return FOG_COLOR
        ox, oy, size, x0, y0, cols, rows = self.map_geometry
        if not (x0 <= x < x0 + cols and y0 <= y < y0 + rows):
            return FOG_COLOR
        px = int(ox + (x - x0 + dx) * size)
        py = int(oy + (y - y0 + dy) * size)
        if not self.screen.get_rect().collidepoint(px, py):
            return FOG_COLOR
        return tuple(self.screen.get_at((px, py))[:3])

    get_cell_color = cell_color

    def draw_map(self):
        g, v = self.game, self.game.view
        rect = pygame.Rect(12, 58, 626, 476)
        self.panel(rect, 'MAP   white ring: you | dot size: strength | M: zoom / world')
        area = pygame.Rect(24, 92, 602, 402)
        w, h = g.sim.cfg.width, g.sim.cfg.height
        cols, rows = (w, h) if self.full_map else (min(w, 21), min(h, 15))
        x0 = max(0, min(v['x'] - cols // 2, w - cols))
        y0 = max(0, min(v['y'] - rows // 2, h - rows))
        size = min(area.width / cols, area.height / rows)
        ox = area.x + (area.width - size * cols) / 2
        oy = area.y + (area.height - size * rows) / 2
        self.map_geometry = (ox, oy, size, x0, y0, cols, rows)
        pygame.draw.rect(self.screen, FOG_COLOR, (ox, oy, cols * size, rows * size))
        visible = {(c['x'], c['y']): c for c in v.get('cells', [])}

        geo_layer = getattr(g, 'geo_layer', None)
        terrain = getattr(geo_layer, 'terrain', None) if geo_layer else None
        has_geo = terrain is not None and 'biome' in terrain

        for (x, y), cell in g.known_cells.items():
            if not (x0 <= x < x0 + cols and y0 <= y < y0 + rows):
                continue
            live = (x, y) in visible
            if has_geo:
                b_id = int(terrain['biome'][y, x])
                is_water = bool(terrain['water'][y, x]) if 'water' in terrain else (b_id == 0)
                elev_val = float(terrain['elevation'][y, x]) if 'elevation' in terrain else 0.0
                river_val = float(terrain['river'][y, x]) if 'river' in terrain else 0.0

                base_c = list(BIOME_COLORS.get(0 if is_water else b_id, (110, 170, 90)))
                if not is_water:
                    shade = 0.85 + 0.30 * min(max(elev_val, 0.0), 1.0)
                    base_c = [min(255, max(0, int(ch * shade))) for ch in base_c]
                r_alpha = min(max(river_val, 0.0), 1.0)
                if r_alpha > 0:
                    base_c = [min(255, max(0, int(ch * (1.0 - r_alpha) + rc * r_alpha)))
                              for ch, rc in zip(base_c, RIVER_COLOR)]

                if not live:
                    color = tuple(int(ch * 0.4) for ch in base_c)
                else:
                    color = tuple(base_c)
            else:
                bio = sum(cell.get('bio', []))
                stock = sum(cell.get('stock', []))
                # Perceived biomass is green; mineral richness is blue.
                color = (40, int(55 + 130 * bio / (bio + 10)), int(55 + 110 * stock / (stock + 25)))
                if not live:
                    color = tuple(int(c * 0.4) for c in color)
            left, top = round(ox + (x - x0) * size), round(oy + (y - y0) * size)
            tile = pygame.Rect(left, top, max(1, round(ox + (x - x0 + 1) * size) - left),
                               max(1, round(oy + (y - y0 + 1) * size) - top))
            pygame.draw.rect(self.screen, color, tile)
            if 'terrain' in cell and size >= 10:
                # Never infer terrain from hidden Ecology arrays.
                self.text(str(cell['terrain']), tile.x + 1, tile.y, MUTED, self.small, int(size))
            if live:
                agents = visible[(x, y)].get('agents', [])
                for n, agent in enumerate(agents):
                    columns = max(1, int(len(agents) ** .5 + .99))
                    radius = max(1, min(int(size * .23), round(size * .1 * agent.get('strength', 1))))
                    pygame.draw.circle(self.screen, (250, 193, 106),
                        (int(tile.x + (n % columns + .5) * tile.width / columns),
                         int(tile.y + (n // columns + .5) * tile.height / columns)), radius)
        px, py = int(ox + (v['x'] - x0 + .5) * size), int(oy + (v['y'] - y0 + .5) * size)
        pygame.draw.circle(self.screen, (255, 255, 255), (px, py), max(3, int(size * .48)), 2)
        if has_geo:
            try:
                summary = g.planet_summary()
            except (AttributeError, TypeError):
                summary = ''
            # One line for position + planet; the legend gets the two lines left inside the panel.
            self.text('Pos %d,%d | black: unknown | dim: memory%s' %
                      (v['x'], v['y'], (' | ' + summary) if summary else ''), 24, 496, MUTED, self.small, 600)
            legend_items = [
                (name, BIOME_COLORS[i]) for i, name in enumerate(ZONE_LEGEND)
            ] + [('river', (40, 90, 220))]
            lx, ly = 24, 513
            for name, col in legend_items:
                if lx + 11 + self.small.size(name)[0] + 7 > 626:
                    lx, ly = 24, ly + 15
                pygame.draw.rect(self.screen, col, (lx, ly, 8, 8))
                self.text(name, lx + 11, ly - 3, MUTED, self.small)
                lx += 11 + self.small.size(name)[0] + 7
        else:
            self.text('Position %d,%d | black: unknown | dim: memory | green: plants | blue: minerals (%s)' %
                      (v['x'], v['y'], ', '.join(g.label(i) for i in range(g.sim.cfg.n_elements))), 24, 505, MUTED, self.small, 600)

    def draw_status(self):
        g, v = self.game, self.game.view
        self.panel((650, 58, 274, 330), 'YOUR AGENT #%s' % v.get('id', '?'))
        lines = ['Energy %.2f' % v.get('energy', 0), 'Health %.1f%%' % (100 * v.get('health', 0)),
                 'Age %d ticks | generation %d' % (v.get('age', 0), g.generation),
                 '']
        if v.get('body') and v.get('symbols'):
            # Elemental body: fill per required element in birth units (2.0 = ready to divide).
            from ui.text import body_lines
            n = len(v['symbols'])
            lines.append('BODY (birth units, 2.0 = can divide)')
            lines += body_lines(v['body'][:n], v['body_birth'][:n], v['symbols'])
        else:
            lines.append('GENES AS TRAITS')
            traits = list(v.get('traits', {}).items())
            for i in range(0, len(traits), 3):
                lines.append('  '.join('%s %.2g' % (k, value) for k, value in traits[i:i + 3]))
        lines += ['', 'INVENTORY']
        lines += ['%s: %.2f' % (g.label(c), q) for c, q in v.get('inv', {}).items()]
        if not v.get('inv'):
            lines.append('(empty - press H to harvest)')

        social_layer = getattr(g, 'social_layer', None)
        info_layer = getattr(g, 'info_layer', None)
        matter_layer = getattr(g, 'matter_layer', None)

        if social_layer is not None:
            p_idx = g.sim.player
            if p_idx is None or p_idx < 0 or p_idx >= len(g.sim.a['alive']):
                matching = np.flatnonzero(g.sim.a['id'] == v.get('id', -1))
                p_idx = int(matching[0]) if len(matching) > 0 else None
            if p_idx is not None and hasattr(social_layer, 'sex_chr') and 0 <= p_idx < len(social_layer.sex_chr):
                is_male = (int(social_layer.sex_chr[p_idx, 0]) + int(social_layer.sex_chr[p_idx, 1])) >= 1
                sex_str = 'M' if is_male else 'F'
                expr_vals = [float(x) for x in social_layer.expr[p_idx, :4]]
                comp_vals = [float(x) for x in social_layer.competence[p_idx, :6]]

                lines.append('')
                lines.append('Sex: %s | Expr: %s' % (sex_str, ' '.join('%.2f' % x for x in expr_vals)))
                lines.append('Competence:')
                def _cbar(val, length=5):
                    pct = max(0.0, min(1.0, float(val)))
                    filled = int(round(pct * length))
                    return '=' * filled + '-' * (length - filled)
                lines.append('  harv [%s] %.2f  react [%s] %.2f' %
                             (_cbar(comp_vals[0]), comp_vals[0], _cbar(comp_vals[1]), comp_vals[1]))
                lines.append('  trade [%s] %.2f  seize [%s] %.2f' %
                             (_cbar(comp_vals[2]), comp_vals[2], _cbar(comp_vals[3]), comp_vals[3]))
                lines.append('  info  [%s] %.2f  move  [%s] %.2f' %
                             (_cbar(comp_vals[4]), comp_vals[4], _cbar(comp_vals[5]), comp_vals[5]))

        if info_layer is not None:
            rate = getattr(info_layer, '_last_success_rate', 0.0)
            if getattr(info_layer, '_cumulative_attempts', 0) > 0:
                rate = float(info_layer._cumulative_hits) / float(info_layer._cumulative_attempts)
            lines.append('channel success %d%%' % round(rate * 100))

        if matter_layer is not None:
            count = g.known_deposited_matter_count()
            lines.append('%d known cells with deposited matter' % count)

        for n, line in enumerate(lines):
            y_pos = 94 + n * 16
            if y_pos >= 312:  # the autopilot/rules block below starts at y=322
                break
            self.text(line, 662, y_pos, FG, self.small, 250)
        self.text('AUTOPILOT [P]: %s' % ('ON' if g.autopilot else 'OFF'), 662, 322, ACCENT, self.small)
        self.text('X: %d editable rules (first match wins)' % len(g.sim.player_rules),
                  662, 340, FG, self.small, 250)
        self.text('Manual turns override delegation' if len(g.sim.player_rules) else 'No rules: manual control / P autopilot',
                  662, 358, MUTED, self.small, 250)

    def draw_goals(self):
        g = self.game
        self.panel((650, 394, 274, 140), 'GOALS')
        for n, line in enumerate(g.goal_lines()[:5]):
            self.text(line, 662, 425 + n * 16, FG, self.small, 250)
        try:
            total = int(g.lineage_total())
        except (TypeError, ValueError):
            total = 0
        self.text('Lineage score %d' % total, 662, 505, ACCENT, self.small, 250)

    def draw_knowledge(self):
        g = self.game
        self.panel((936, 58, 332, 476), 'KNOWLEDGE   confidence sorted')
        self.text('Lazy-decayed confidence | PgUp/PgDn / wheel', 948, 90, MUTED, self.small, 305)
        lines = g.memory_lines()
        offset = max(0, min(g.knowledge_scroll, max(0, len(lines) - 1)))
        for n, line in enumerate(lines[offset:offset + 21]):
            self.text(line, 948, 113 + n * 18, FG, self.small, 307)
        self.text('Lines %d-%d / %d | %d occupied exposed slots' %
                  (offset + 1, min(len(lines), offset + 21), len(lines), len(g.memories())),
                  948, 510, MUTED, self.small, 307)

    def draw_menu(self):
        g = self.game
        if not g.menu and not g.input_prompt:
            return
        rect = pygame.Rect(110, 110, 1060, 440)
        pygame.draw.rect(self.screen, (40, 58, 72), rect, border_radius=10)
        pygame.draw.rect(self.screen, ACCENT, rect, 2, border_radius=10)
        self.text('Space pauses world | Esc cancels | Up/Down and Enter select', 130, 128, MUTED)
        if g.input_prompt:
            self.text(g.input_prompt, 130, 174, ACCENT, self.title)
            self.text(g.input_text + '_', 130, 218, FG, self.title)
            self.text('Backspace edits the default; Enter confirms.', 130, 266, MUTED)
            return
        title, choices = g.menu
        self.text(title, 130, 174, ACCENT, self.title, 1000)
        if not choices:
            self.text('Nothing available yet. Esc closes this panel.', 130, 218)
        start = max(0, g.menu_index - 8)
        for row, (label, _) in enumerate(choices[start:start + 10]):
            index = start + row
            if index == g.menu_index:
                pygame.draw.rect(self.screen, (55, 87, 99), (126, 214 + row * 28, 1008, 27))
            self.text(('> ' if index == g.menu_index else '  ') + label,
                      134, 218 + row * 28, FG, width=990)
        self.text('%d options | selection %d' % (len(choices), g.menu_index + 1 if choices else 0),
                  130, 516, MUTED)

    def draw(self):
        g = self.game
        self.text_bounds.clear()
        self.screen.fill(BG)
        self.text('THERMOBOX', 18, 16, ACCENT, self.title)
        self.text('%s  | tick %d | speed %d (%d ticks/batch) | %d queued | AUTOPILOT %s' %
                  ('PAUSED' if g.paused else 'RUNNING', g.sim.tick, g.speed,
                   g.ticks_by_speed[g.speed - 1], len(g._manual), 'ON' if g.autopilot else 'OFF'), 225, 21, FG, width=1035)
        pygame.draw.rect(self.screen, PANEL, (225, 43, 1030, 3))
        phase = 0 if g.paused else min(1, g._elapsed / g.batch_interval)
        pygame.draw.rect(self.screen, ACCENT, (225, 43, max(2, int(1030 * phase)), 3))
        self.draw_map()
        self.draw_status()
        self.draw_goals()
        self.draw_knowledge()
        self.text(g.hint(), 24, 544, ACCENT, width=1230)
        self.panel((12, 570, 1256, 94), 'EVENT LOG')
        for n, line in enumerate(list(g.log)[-3:]):
            self.text(line, 24, 599 + n * 19, FG, self.small, 1230)
        self.text('Arrows/WASD move | H harvest | B harvest menu | C consume | R react | T trade | F seize | E experiment',
                  18, 676, FG, self.small)
        self.text('Z rest | Shift+S store | X rules | P autopilot | Space start/pause | F1 help | M map | 1-5 speed | F5/F9 save/load | Esc quit',
                  18, 696, MUTED, self.small)
        self.draw_menu()
        if g.summary_overlay:
            self.draw_summary()
        if g.help_visible:
            self.draw_help()
        pygame.display.flip()

    def draw_summary(self):
        g = self.game
        lines = list(g.summary_overlay or [])
        rect = pygame.Rect(340, 230, 600, 90 + 26 * len(lines))
        pygame.draw.rect(self.screen, (30, 47, 61), rect, border_radius=10)
        pygame.draw.rect(self.screen, ACCENT, rect, 2, border_radius=10)
        self.text('LIFE ENDED', rect.x + 24, rect.y + 14, ACCENT, self.title)
        for n, line in enumerate(lines):
            self.text(line, rect.x + 24, rect.y + 52 + n * 26, FG, width=rect.width - 48)
        self.text('Press any key to continue', rect.x + 24, rect.bottom - 30, MUTED, self.small)

    def draw_help(self):
        rect = pygame.Rect(100, 112, 1080, 462)
        pygame.draw.rect(self.screen, (30, 47, 61), rect, border_radius=10)
        pygame.draw.rect(self.screen, ACCENT, rect, 2, border_radius=10)
        self.text('WELCOME | PAUSED | Press Space to start', 124, 132, ACCENT, self.title)
        for n, line in enumerate(HELP_LINES):
            self.text(line, 124, 180 + n * 27, FG, width=1030)


def run(game, max_frames=None, realtime=True, event_source=None):
    """event_source(frame) can return synthetic pygame events for CI."""
    window = Window(game)
    if not realtime and event_source is None:
        # The CLI's finite smoke run intentionally advances without keyboard.
        game.help_visible = False
        game.paused = False
    clock = pygame.time.Clock()
    frame = 0
    try:
        while game.running and (max_frames is None or frame < max_frames):
            dt = clock.tick(30) / 1000 if realtime else 1 / 30
            events = pygame.event.get()
            if event_source:
                events.extend(event_source(frame) or [])
            window.events(events)
            game.update(dt, force=not realtime)
            window.draw()
            frame += 1
    finally:
        pygame.quit()
    return frame
