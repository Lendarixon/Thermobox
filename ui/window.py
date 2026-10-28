"""Pygame renderer; it never reads ecology, other agents, or global events."""
from __future__ import annotations

import os

os.environ.setdefault('PYGAME_HIDE_SUPPORT_PROMPT', '1')
import pygame

from .game import compact

BG = (14, 20, 27)
PANEL = (23, 32, 42)
FG = (223, 232, 238)
MUTED = (145, 165, 180)
ACCENT = (103, 224, 183)


class Window:
    def __init__(self, game):
        self.game = game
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
                key = {'return': 'enter', '[+]': '+', 'keypad +': '+', 'keypad -': '-'}.get(key, key)
                if event.key == pygame.K_s and (getattr(event, 'mod', 0) & pygame.KMOD_SHIFT):
                    key = 'S'
                if getattr(event, 'unicode', '') == '+':
                    key = '+'
                self.game.key(key, getattr(event, 'unicode', ''))

    def draw_map(self):
        g, v = self.game, self.game.view
        rect = pygame.Rect(12, 58, 626, 476)
        self.panel(rect, 'WORLD   @ you / dots seen agents / dim cells remembered')
        area = pygame.Rect(24, 92, 602, 402)
        w, h = g.sim.cfg.width, g.sim.cfg.height
        size = min(area.width / w, area.height / h)
        ox = area.x + (area.width - size * w) / 2
        oy = area.y + (area.height - size * h) / 2
        pygame.draw.rect(self.screen, (7, 11, 17), (ox, oy, w * size, h * size))
        visible = {(c['x'], c['y']): c for c in v.get('cells', [])}
        for (x, y), cell in g.known_cells.items():
            if not (0 <= x < w and 0 <= y < h):
                continue
            live = (x, y) in visible
            bio = sum(cell.get('bio', []))
            stock = sum(cell.get('stock', []))
            # Perceived biomass is green; mineral richness is blue.
            color = (40, int(55 + 130 * bio / (bio + 10)), int(55 + 110 * stock / (stock + 25)))
            if not live:
                color = tuple(int(c * 0.4) for c in color)
            tile = pygame.Rect(round(ox + x * size), round(oy + y * size), max(1, int(size)), max(1, int(size)))
            pygame.draw.rect(self.screen, color, tile)
            if 'terrain' in cell and size >= 10:
                # Never infer terrain from hidden Ecology arrays.
                self.text(str(cell['terrain']), tile.x + 1, tile.y, MUTED, self.small, int(size))
            if live:
                for n, agent in enumerate(visible[(x, y)].get('agents', [])[:5]):
                    pygame.draw.circle(self.screen, (250, 193, 106),
                        (int(tile.centerx + (n % 3 - 1) * max(1, size / 5)),
                         int(tile.centery + (n // 3) * max(1, size / 5))), max(1, int(size / 7)))
        px, py = int(ox + (v['x'] + .5) * size), int(oy + (v['y'] + .5) * size)
        pygame.draw.circle(self.screen, (255, 255, 255), (px, py), max(3, int(size * .48)), 2)
        self.text('Position %d,%d | black = unknown | green = biomass | blue = minerals' %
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
            self.text(line, 662, 94 + n * 18, FG, self.small, 250)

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
        self.screen.fill(BG)
        self.text('THERMOBOX', 18, 16, ACCENT, self.title)
        self.text('%s  | tick %d | speed %d (%d ticks/batch) | %d queued actions' %
                  ('PAUSED' if g.paused else 'RUNNING', g.sim.tick, g.speed,
                   g.ticks_by_speed[g.speed - 1], len(g._manual)), 225, 21, FG)
        self.draw_map()
        self.draw_status()
        self.draw_knowledge()
        self.panel((12, 546, 1256, 118), 'EVENT LOG')
        for n, line in enumerate(list(g.log)[-4:]):
            self.text(line, 24, 575 + n * 20, FG, self.small, 1230)
        self.text('Arrows/WASD move | H harvest | B harvest menu | C consume | R react | T trade | F seize | E experiment',
                  18, 676, FG, self.small)
        self.text('Z rest | Shift+S store | X rules | Space pause | 1-5 / +/- speed | F5 save | F9 load | Esc quit',
                  18, 696, MUTED, self.small)
        self.draw_menu()
        pygame.display.flip()


def run(game, max_frames=None, realtime=True, event_source=None):
    """event_source(frame) can return synthetic pygame events for CI."""
    window = Window(game)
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
