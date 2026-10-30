"""Curses-free ASCII fallback with nonblocking Windows/POSIX input."""
from __future__ import annotations

import os
import sys
import time

from .game import HELP_LINES


class Keyboard:
    def __enter__(self):
        self.saved = None
        if os.name != 'nt' and sys.stdin.isatty():
            import termios
            import tty
            self.saved = termios.tcgetattr(sys.stdin)
            tty.setcbreak(sys.stdin.fileno())
        return self

    def __exit__(self, *args):
        if self.saved is not None:
            import termios
            termios.tcsetattr(sys.stdin, termios.TCSADRAIN, self.saved)

    def read(self):
        if os.name == 'nt':
            import msvcrt
            if not msvcrt.kbhit():
                return None
            c = msvcrt.getwch()
            if c in ('\x00', '\xe0'):
                code = msvcrt.getwch()
                return {'H': 'up', 'P': 'down', 'K': 'left', 'M': 'right',
                        ';': 'f1', '?': 'f5', 'C': 'f9', 'I': 'pageup', 'Q': 'pagedown'}.get(code, '')
            return c
        import select
        if not select.select([sys.stdin], [], [], 0)[0]:
            return None
        # os.read avoids TextIO buffering swallowing keys from select().
        c = os.read(sys.stdin.fileno(), 1).decode('ascii', 'ignore')
        if c == '\x1b' and select.select([sys.stdin], [], [], .001)[0]:
            seq = os.read(sys.stdin.fileno(), 16).decode('ascii', 'ignore')
            return {'[A': 'up', '[B': 'down', '[C': 'right', '[D': 'left',
                    'OP': 'f1', '[11~': 'f1', '[15~': 'f5', '[20~': 'f9', '[5~': 'pageup', '[6~': 'pagedown'}.get(seq, '')
        return c


def frame(game):
    v = game.view
    lines = ['THERMOBOX | %s | tick %d | speed %d | player #%s | generation %d' %
             ('PAUSED' if game.paused else 'RUNNING', game.sim.tick, game.speed, v.get('id'), game.generation),
             'Energy %.2f | health %.1f%% | age %d | position %d,%d' %
             (v['energy'], 100 * v['health'], v['age'], v['x'], v['y'])]
    width, height = game.sim.cfg.width, game.sim.cfg.height
    # Player-centered viewport; it never samples hidden world state.
    x0 = max(0, min(v['x'] - 20, width - min(width, 42)))
    y0 = max(0, min(v['y'] - 7, height - min(height, 15)))
    seen = {(c['x'], c['y']): c for c in v.get('cells', [])}
    lines.append('MAP @ you / o seen agent / * biomass / : minerals / , memory / ? fog')
    try:
        elements = ', '.join(game.label(i) for i in range(game.sim.cfg.n_elements))
    except (ValueError, TypeError, AttributeError):
        elements = ''
    if elements:
        lines.append('Elements: ' + elements)
    for y in range(y0, min(height, y0 + 15)):
        row = ''
        for x in range(x0, min(width, x0 + 42)):
            if (x, y) == (v['x'], v['y']):
                symbol = '@'
            elif (x, y) in seen:
                c = seen[(x, y)]
                symbol = 'o' if c.get('agents') else '*' if sum(c.get('bio', [])) > 1 else ':'
            else:
                symbol = ',' if (x, y) in game.known_cells else '?'
            row += symbol
        lines.append(row)
    lines.append('TRAITS ' + ' '.join('%s=%.2g' % item for item in v.get('traits', {}).items()))
    if v.get('body') and v.get('symbols'):
        from ui.text import body_lines
        n = len(v['symbols'])
        lines.append('BODY ' + ' | '.join(body_lines(v['body'][:n], v['body_birth'][:n], v['symbols'])))
    lines.append('INVENTORY ' + (', '.join('%s:%.2f' % (game.label(c), q) for c, q in v.get('inv', {}).items()) or '(empty)'))
    lines.append('AUTOPILOT [P] %s | X: %d editable rules' %
                 ('ON' if game.autopilot else 'OFF', len(game.sim.player_rules)))
    lines.append('GOALS')
    try:
        lines.extend(game.goal_lines())
    except (ValueError, TypeError, AttributeError):
        pass
    try:
        lines.append('Lineage score %d' % int(game.lineage_total()))
    except (ValueError, TypeError, AttributeError):
        pass
    if getattr(game, 'summary_overlay', None):
        lines.append('LIFE SUMMARY (press any key)')
        lines.extend(list(game.summary_overlay))
    lines.append(game.hint())
    lines.append('KNOWLEDGE (confidence sorted; [ / ] scroll)')
    for line in game.memory_lines()[game.knowledge_scroll:game.knowledge_scroll + 8]:
        lines.append(line if len(line) <= 100 else line[:97] + '...')
    lines.append('EVENTS')
    lines.extend(list(game.log)[-3:])
    if game.menu:
        lines.append('MENU: ' + game.menu[0])
        choices = game.menu[1]
        start = max(0, game.menu_index - 4)
        lines.extend(('> ' if n == game.menu_index else '  ') + label
                     for n, (label, _) in enumerate(choices) if start <= n < start + 8)
        if not choices:
            lines.append('(nothing available; Esc closes)')
    if game.input_prompt:
        lines.append(game.input_prompt + ': ' + game.input_text + '_')
    if game.help_visible:
        lines.extend(['HELP / PAUSED / Press Space to start'] + list(HELP_LINES))
    lines += ['WASD/arrows move, H harvest, B harvest menu, C consume, R react, T trade, F seize, E experiment',
              'Z rest, S store, X rules, P autopilot, F1 help, Space pause, 1-5/+/- speed, F5/F9 save/load, Q quit',
              'Menus: Up/Down or W/S + Enter; Esc cancels. Numbers: Backspace edits default.']
    return '\n'.join(lines).encode('ascii', 'replace').decode('ascii')


def run(game, max_frames=None):
    interactive = sys.stdout.isatty()
    with Keyboard() as keyboard:
        n = 0
        try:
            while game.running and (max_frames is None or n < max_frames):
                start = time.perf_counter()
                for _ in range(32):
                    c = keyboard.read()
                    if c is None or c == '':
                        break
                    key = {' ': 'space', '\r': 'enter', '\n': 'enter', '\x1b': 'escape',
                           '\x08': 'backspace', '\x7f': 'backspace', '[': 'pageup', ']': 'pagedown'}.get(c, c)
                    game.key(key, c if len(c) == 1 else '')
                game.update(.1, force=max_frames is not None)
                if interactive or n % 10 == 0 or n == (max_frames or 0) - 1:
                    print(('\x1b[2J\x1b[H' if interactive else '') + frame(game), flush=True)
                n += 1
                if max_frames is None:
                    time.sleep(max(0, .1 - (time.perf_counter() - start)))
        except KeyboardInterrupt:
            game.running = False
    return n
