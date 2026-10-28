"""Pygame renderer; it never reads ecology, other agents, or global events."""
from __future__ import annotations

import os

os.environ.setdefault('PYGAME_HIDE_SUPPORT_PROMPT', '1')
import pygame

from .game import compact, HELP_LINES

BG = (14, 20, 27)
PANEL = (23, 32, 42)
FG = (223, 232, 238)
MUTED = (145, 165, 180)
ACCENT = (103, 224, 183)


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
            while text and font.size(text)[0] > width:
                text = text[:-1]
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
        pygame.draw.rect(self.screen, (7, 11, 17), (ox, oy, cols * size, rows * size))
        visible = {(c['x'], c['y']): c for c in v.get('cells', [])}
        for (x, y), cell in g.known_cells.items():
            if not (x0 <= x < x0 + cols and y0 <= y < y0 + rows):
                continue
            live = (x, y) in visible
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
        self.text('Position %d,%d | black: unknown | dim: memory | green: plants | blue: minerals' %
                  (v['x'], v['y']), 24, 505, MUTED, self.small, 600)

    def draw_status(self):
        g, v = self.game, self.game.view
        self.panel((650, 58, 274, 476), 'YOUR AGENT #%s' % v.get('id', '?'))
        lines = ['Energy %.2f' % v.get('energy', 0), 'Health %.1f%%' % (100 * v.get('health', 0)),
                 'Age %d ticks | generation %d' % (v.get('age', 0), g.generation),
                 '', 'GENES AS TRAITS']
        traits = list(v.get('traits', {}).items())
        for i in range(0, len(traits), 2):
            lines.append('  '.join('%s %.2g' % (k, value) for k, value in traits[i:i + 2]))
        lines += ['', 'INVENTORY']
        lines += ['Compound %s: %.2f' % (c, q) for c, q in v.get('inv', {}).items()]
        if not v.get('inv'):
            lines.append('(empty - press H to harvest)')
        for n, line in enumerate(lines):
            self.text(line, 662, 94 + n * 16, FG, self.small, 250)
        self.text('AUTOPILOT [P]: %s' % ('ON' if g.autopilot else 'OFF'), 662, 478, ACCENT, self.small)
        self.text('X: %d editable rules (first match wins)' % len(g.sim.player_rules),
                  662, 494, FG, self.small, 250)
        self.text('Manual turns override delegation' if len(g.sim.player_rules) else 'No rules: manual control / P autopilot',
                  662, 510, MUTED, self.small, 250)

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
        if g.help_visible:
            self.draw_help()
        pygame.display.flip()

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
