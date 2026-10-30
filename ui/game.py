"""Shared nonblocking controller. World information comes only from player_view."""
from __future__ import annotations

from collections import deque
import json
from pathlib import Path
import time

from thermobox.contracts import (A_MOVE, A_HARVEST, A_CONSUME, A_REACT,
    A_OFFER, A_SEIZE, A_EXPLORE, A_REST, A_STORE, A_ACCEPT, MEM_SLOTS)

from .text import compound_label, knowledge_line
from .goals import LifeTracker, life_summary, lineage_score, objectives


ACTION_NAMES = {A_MOVE: 'move', A_HARVEST: 'harvest', A_CONSUME: 'consume',
                A_REACT: 'react', A_OFFER: 'trade', A_SEIZE: 'seize',
                A_EXPLORE: 'experiment', A_REST: 'rest', A_STORE: 'store'}

HELP_LINES = (
    'A life in a chemical world: one physics from planet to economy',
    'Space starts / pauses time. Begin paused and choose your pace with 1-5.',
    'MAP: a generated planet; zone names (tundra, savanna...) only label climate.',
    'Black fog is unknown; dim tiles are old observations. Dots are seen agents.',
    'BODY: you are made of elements (C H O N P S); bars show each in birth units.',
    'Food is what plants build from CO2, water and light; eating burns it with O2.',
    'The lowest bar limits you. Others may hold what you lack: trade (T) or take.',
    'KNOWLEDGE: observations and stories, sorted by confidence. PgUp/PgDn scroll.',
    'Confidence fades with time. Source and hops help you judge a report.',
    'X RULES: starter rules eat when hungry, seek plants, and rest when hurt.',
    'Select a rule to edit or remove it. First match wins; manual actions go first.',
    'P AUTOPILOT: let the same decision logic as an NPC take your turns.',
    'Death continues through a nearby child or a newborn with NPC birth energy.',
    'F1 closes / reopens help. Space closes help and starts time.')


def compact(value):
    if isinstance(value, (list, tuple)):
        return ','.join('%.2g' % x if isinstance(x, (int, float)) else str(x)
                        for x in value)
    return str(value)


class Game:
    ticks_by_speed = (1, 2, 4, 8, 16)
    batch_interval = 0.5
    frame_budget = 0.012

    def __init__(self, sim, save_dir=None):
        self.sim = sim
        self.sim.add_player()
        self.save_dir = Path(save_dir or Path(__file__).resolve().parents[1] / 'saves')
        self.paused = False
        # The controller also serves headless callers. Interactive entry points
        # call welcome() before their first frame.
        self.help_visible = False
        self.speed = 1
        self.running = True
        self.generation = 1
        self.log = deque(maxlen=100)
        self.known_cells = {}
        self.knowledge_scroll = 0
        self.menu = None
        self.menu_index = 0
        self.input_prompt = None
        self.input_text = ''
        self._input_done = None
        self._manual = deque(maxlen=24)
        self._pending_ticks = 0
        self._elapsed = 0.0
        self._message_keys = deque(maxlen=100)
        self._seen_events = 0
        self._seen_trades = set()
        self.view = {}
        self.refresh()
        self.tracker = LifeTracker(generation=self.generation)
        self.tracker.pid = self.view.get('id')
        self.tracker.observe(dict(self.view), [], [], self.view.get('id'))
        self.summary_overlay = None
        if self.autopilot:
            self.note('AUTOPILOT on (NPC logic weighs food and body elements). P switches to your rules; X edits; F1 help.')
        else:
            self.note('Starter rules active: eat / seek plants / rest. X edits; P autopilot; F1 help.')

    def welcome(self):
        self.paused = True
        self.help_visible = True

    @property
    def social_layer(self):
        return next((l for l in getattr(self.sim, 'layers', []) if l.__class__.__name__ == 'SocialLayer'), None)

    @property
    def geo_layer(self):
        return next((l for l in getattr(self.sim, 'layers', []) if l.__class__.__name__ == 'GeographyLayer'), None)

    @property
    def info_layer(self):
        return next((l for l in getattr(self.sim, 'layers', []) if l.__class__.__name__ == 'InfoLayer'), None)

    @property
    def matter_layer(self):
        return next((l for l in getattr(self.sim, 'layers', []) if l.__class__.__name__ == 'MatterLayer'), None)

    def known_deposited_matter_count(self):
        layer = self.matter_layer
        if not layer or not hasattr(layer, 'cm_qty'):
            return 0
        w = self.sim.cfg.width
        count = 0
        for (cx, cy) in self.known_cells.keys():
            c_idx = cy * w + cx
            if 0 <= c_idx < len(layer.cm_qty) and (layer.cm_qty[c_idx] > 0).any():
                count += 1
        return count

    @property
    def autopilot(self):
        return getattr(self.sim, 'player_autopilot', False)

    def planet_summary(self):
        """One-line planet summary (solvent, life basis, mean temperature)."""
        text = ''
        try:
            planet = getattr(self.geo_layer, 'planet', None) or {}
            if not planet:
                terrain = getattr(self.geo_layer, 'terrain', None) or {}
                planet = terrain.get('planet') or {}
            if not planet:
                planet = getattr(self.sim.cfg, 'planet_info', None) or {}
            if isinstance(planet.get('summary'), str):
                text = planet['summary']
        except (AttributeError, TypeError):
            pass
        cap = (getattr(self.sim.cfg, 'capacity_info', None) or {}).get('predicted')
        if cap:
            # Founders are a declared initial condition far below what the land could feed (full capture bound).
            text = (text + ' | ' if text else '') + 'land could feed ~%.2g' % float(cap)
        return text

    def label(self, cid):
        try:
            return compound_label(self.sim.chem, int(cid))
        except (ValueError, TypeError, IndexError):
            return 'Compound %s' % cid

    def hint(self):
        if self.paused:
            return 'Press Space to start / resume. F1: help. X: edit starter rules.'
        if self.autopilot:
            return 'AUTOPILOT is choosing like an NPC. Press P to take control.'
        food = self.sim.food_cid
        food_name = self.label(food)
        if self.view.get('energy', 0) < 80 * self.sim.cfg.base_metab:
            if self.view.get('inv', {}).get(food, 0) > .01:
                return 'You are hungry: press C to eat carried food (%s). Starter rules also eat for you.' % food_name
            cell = next((c for c in self.view.get('cells', [])
                         if (c['x'], c['y']) == (self.view['x'], self.view['y'])), {})
            if cell.get('bio', [0])[0] >= 4:
                return 'Press H to harvest plants (%s) here, then press C to eat. Starter rules also gather food.' % food_name
            return 'Plants are scarce here: move toward greener visible cells. Rules will seek food (%s).' % food_name
        if self.view.get('health', 1) < .9:
            return 'You are hurt: press Z to rest. X: review your rules.'
        return 'Food reserve is comfortable. Explore with arrows, inspect knowledge, or press P to watch.'

    def note(self, message):
        self.log.append('[%d] %s' % (self.sim.tick, message))

    def refresh(self):
        view = self.sim.player_view()
        if not view or not view.get('alive', True):
            self.note('Player died. Finding a successor...')
            self.sim.succeed_player()
            view = self.sim.player_view()
        if self.view and view.get('id') != self.view.get('id'):
            self.sim.succeed_player()  # Also safe when Sim already succeeded in step().
            self.generation += 1
            self.note('Player died. Successor #%s, generation %d.' % (view.get('id'), self.generation))
            self.known_cells.clear()
            self._manual.clear()
            self.menu = None
            self.input_prompt = None
        self.view = view
        for cell in view.get('cells', []):
            remembered = dict(cell)
            remembered.pop('agents', None)
            remembered['observed_tick'] = view.get('tick', self.sim.tick)
            self.known_cells[(int(cell['x']), int(cell['y']))] = remembered
        for msg in view.get('messages', []):
            key = json.dumps(msg, sort_keys=True, default=str)
            if key not in self._message_keys:
                self._message_keys.append(key)
                try:
                    sender = int(msg.get('sender', -1))
                    count = int(msg.get('count', 0))
                except (TypeError, ValueError, AttributeError):
                    sender, count = -1, 0
                if sender >= 0 and count > 0:
                    self.note('Heard %d facts from agent #%d.' % (count, sender))

    def memories(self):
        return sorted(self.view.get('knowledge', []),
                      key=lambda m: -float(m.get('conf_eff', 0)))

    def memory_lines(self):
        result = []
        width = int(self.sim.cfg.width)
        chem = self.sim.chem
        def name(cid):
            try:
                return compound_label(chem, int(cid))
            except (ValueError, TypeError, IndexError):
                return 'Compound %s' % cid
        for n, m in enumerate(self.memories(), 1):
            sid = m.get('subject_id')
            if sid is None:
                try:
                    sid = int(str(m.get('subject', '')).split()[-1].split(',')[0])
                except (ValueError, IndexError):
                    sid = -1
            try:
                value = [float(v) for v in (m.get('value', []) or [])]
            except (TypeError, ValueError):
                value = []
            while len(value) < 3:
                value.append(0.0)
            slot = dict(kind=m.get('kind', '?'), subject=int(sid), value=value,
                        conf_eff=float(m.get('conf_eff', 0)), age_ticks=int(m.get('age_ticks', 0)),
                        src=int(m.get('src', -1)), hops=int(m.get('hops', 0)))
            resource = m.get('resource')
            if resource is not None and slot['kind'] == 'place':
                # Body worlds code one memory per (cell, resource): 0/1 biomass kinds, 2+e free element e.
                slot['value'][0] = -1.0 - resource if resource < 2 else float(resource - 2)
            try:
                body = knowledge_line(slot, width, name)
                if resource is not None and resource >= 2 and body.startswith('Matter'):
                    body = name(resource - 2) + body[len('Matter'):]
            except (ValueError, TypeError, IndexError, KeyError):
                body = '%s %s' % (slot['kind'], self.label(sid) if slot['kind'] != 'place' else sid)
            result.append('%02d %s' % (n, body))
        for n in range(len(result) + 1, MEM_SLOTS + 1):
            result.append('%02d empty' % n)
        return result

    def matches(self, condition):
        v = self.view
        for key, value in condition.items():
            if key == 'energy_lt':
                ok = v.get('energy', 0) < float(value)
            elif key == 'health_lt':
                ok = v.get('health', 0) < float(value)
            elif key in ('inv_has', 'inv_missing'):
                cid = int(value)
                present = v.get('inv', {}).get(cid, 0) > .01
                ok = present if key == 'inv_has' else not present
            elif key == 'energy_gt':
                ok = v.get('energy', 0) > float(value)
            elif key == 'age_gt':
                ok = v.get('age', 0) > float(value)
            elif key == 'hungry':
                ok = (v.get('energy', 0) < 30 * self.sim.cfg.base_metab) == bool(value)
            else:
                ok = False
            if not ok:
                return False
        return True

    def update(self, dt=1 / 30, force=False):
        """A tick is atomic; no additional tick starts after the frame deadline."""
        if self.paused or not self.running:
            self._pending_ticks = 0
            self._elapsed = 0
            return 0
        self._elapsed += max(0, min(dt, self.batch_interval))
        if force or self._elapsed >= self.batch_interval:
            self._elapsed = 0
            self._pending_ticks = max(self._pending_ticks, self.ticks_by_speed[self.speed - 1])
        deadline = time.perf_counter() + self.frame_budget
        count = 0
        while self._pending_ticks and time.perf_counter() < deadline:
            # Submit only on a decision turn so an action is never overwritten.
            turn = (self.sim.tick + 1 + self.view['id']) % self.sim.decide_period == 0
            if turn:
                if self._manual:
                    self.sim.set_player_action(self._manual.popleft())
                elif not self.autopilot:
                    action = next((a for c, a in self.sim.player_rules if self.matches(c)), None)
                    # Explicit rest prevents unsupported core conditions firing differently.
                    self.sim.set_player_action(dict(action or {'act': A_REST}))
            prev = dict(id=self.view.get('id'), energy=float(self.view.get('energy', 0)),
                        inv=dict(self.view.get('inv', {})),
                        pending=(dict(self.sim._player_action)
                                 if getattr(self.sim, '_player_action', None) is not None else None))
            self.sim.step()
            self._pending_ticks -= 1
            count += 1
            fresh = list(self.sim.events[self._seen_events:])
            trades = list(getattr(self.sim, 'trades_window', []))
            self.refresh()
            ate = bool(self._log_tick(prev))
            try:
                closed = self.tracker.observe(dict(self.view), fresh, trades,
                                              self.view.get('id'), ate=ate)
            except (ValueError, TypeError, AttributeError):
                closed = None
            if closed is not None:
                lines = self.summary_lines()
                for line in lines:
                    self.note(line)
                self.summary_overlay = list(lines)
        return count

    def _fmt_qty(self, cid, qty):
        return '%.2f %s' % (qty, self.label(cid))

    def _log_tick(self, prev):
        """Short readable lines for this tick's events concerning the player."""
        pid = prev.get('id')
        if pid is None:
            self._seen_events = len(self.sim.events)
            return False
        ate = False
        acted = prev.get('pending') or {}
        if not acted and self.sim.player is not None:
            try:
                last = int(self.sim.a['last_action'][self.sim.player])
                acted = {'act': last}
                if last == A_HARVEST:
                    acted = dict(acted)
            except (IndexError, TypeError, KeyError):
                acted = {}
        new_inv = dict(self.view.get('inv', {}))
        new_energy = float(self.view.get('energy', 0))
        old_inv = dict(prev.get('inv', {}) or {})
        old_energy = float(prev.get('energy', 0) or 0)
        if acted.get('act') == A_CONSUME:
            try:
                cid = int(acted.get('cid', -1))
            except (TypeError, ValueError):
                cid = -1
            if cid >= 0:
                self.note('Ate %s (energy %.0f -> %.0f).' % (
                    self._fmt_qty(cid, max(0.0, old_inv.get(cid, 0) - new_inv.get(cid, 0))),
                    old_energy, new_energy))
                ate = True
        elif acted.get('act') == A_HARVEST:
            gained = [(c, new_inv.get(c, 0) - old_inv.get(c, 0)) for c in new_inv]
            gained = [(c, q) for c, q in gained if q > 1e-9]
            if gained:
                self.note('Harvested %s.' % ', '.join(
                    self._fmt_qty(c, q) for c, q in sorted(gained)[:3]))
            else:
                self.note('Harvested nothing here.')
        fresh = self.sim.events[self._seen_events:]
        self._seen_events = len(self.sim.events)
        for e in fresh:
            try:
                agent = int(e.get('agent', -1))
            except (TypeError, ValueError):
                continue
            typ = e.get('type')
            detail = e.get('detail') or {}
            if typ in ('react', 'explore') and agent == pid:
                rid = detail.get('reaction')
                try:
                    rxn = self.sim.reactions[int(rid)]
                    cons = ', '.join(self._fmt_qty(c, q) for c, q in sorted(rxn.consumes.items()))
                    prod = ', '.join(self._fmt_qty(c, q) for c, q in sorted(rxn.produces.items()))
                    made = '%s -> %s' % (cons, prod)
                except (TypeError, ValueError, IndexError, AttributeError):
                    made = 'recipe #%s' % rid
                if typ == 'explore':
                    self.note('Experiment found %s.' % made)
                else:
                    self.note('Reacted %s.' % made)
            elif typ == 'invest' and agent == pid:
                try:
                    cid = int(detail.get('cid', -1))
                except (TypeError, ValueError):
                    cid = -1
                self.note('Studied %s.' % self.label(cid))
            elif typ == 'recover' and agent == pid:
                try:
                    cid = int(detail.get('cid', -1))
                    qty = float(detail.get('qty', 0))
                except (TypeError, ValueError):
                    cid, qty = -1, 0.0
                self.note('Recovered %s from remains.' % self._fmt_qty(cid, qty))
            elif typ == 'seize':
                try:
                    attacker = int(detail.get('attacker', agent))
                    victim = int(detail.get('victim', -1))
                except (TypeError, ValueError):
                    continue
                loot = detail.get('loot') or {}
                try:
                    parts = ', '.join(self._fmt_qty(int(c), float(q))
                                      for c, q in sorted(loot.items()) if float(q) > 0)
                except (TypeError, ValueError):
                    parts = ''
                outcome = detail.get('outcome', '')
                if attacker == pid:
                    line = 'Seized agent #%d (%s).' % (victim, outcome)
                    if parts:
                        line = 'Seized agent #%d (%s), gained %s.' % (victim, outcome, parts)
                    self.note(line)
                elif victim == pid:
                    self.note('Attacked by agent #%d (%s).' % (attacker, outcome))
            elif typ == 'birth':
                try:
                    parent = int(detail.get('parent', -1))
                except (TypeError, ValueError):
                    continue
                if parent == pid and agent != pid:
                    extra = ' (your successor)' if detail.get('succession') else ''
                    self.note('Your child #%d was born%s.' % (agent, extra))
            elif typ == 'death' and agent == pid:
                self.note('You died (%s).' % detail.get('cause', 'unknown'))
        for trade in list(getattr(self.sim, 'trades_window', [])):
            try:
                key = (int(trade.tick), int(trade.a_id), int(trade.b_id),
                       int(trade.a_cid), int(trade.b_cid),
                       round(float(trade.a_qty), 6), round(float(trade.b_qty), 6))
            except (TypeError, ValueError, AttributeError):
                continue
            if key in self._seen_trades:
                continue
            self._seen_trades.add(key)
            if pid == trade.a_id:
                self.note('Traded %s for %s with agent #%d.' % (
                    self._fmt_qty(trade.a_cid, trade.a_qty),
                    self._fmt_qty(trade.b_cid, trade.b_qty), trade.b_id))
            elif pid == trade.b_id:
                self.note('Traded %s for %s with agent #%d.' % (
                    self._fmt_qty(trade.b_cid, trade.b_qty),
                    self._fmt_qty(trade.a_cid, trade.a_qty), trade.a_id))
        return ate

    def goal_lines(self):
        try:
            cap = getattr(self.sim, 'body_energy_cap', None)
            obs = objectives(dict(self.tracker.current), int(0.9 * cap) if cap else 200)
        except (ValueError, TypeError, AttributeError):
            obs = []
        return ['%s %s %s' % ('[x]' if done else '[ ]', name, progress)
                for name, done, progress in obs]

    def lineage_total(self):
        try:
            return lineage_score(self.tracker.past + [self.tracker.current])
        except (ValueError, TypeError, AttributeError):
            return 0

    def summary_lines(self):
        if getattr(self.tracker, 'past', None):
            try:
                base = list(life_summary(dict(self.tracker.past[-1])))
            except (ValueError, TypeError, AttributeError):
                base = []
        else:
            base = []
        return base + ['Lineage score %d' % self.lineage_total()]

    def queue(self, action):
        if action is not None:
            self._manual.append(dict(action))
            self.note('Queued %s%s.' % (ACTION_NAMES.get(action['act'], 'action'),
                      ' (paused)' if self.paused else ''))
        self.menu = None

    def choose(self, title, choices):
        self.menu = (title, choices)
        self.menu_index = 0

    def number(self, prompt, default, done, integer=False, positive=False):
        self.menu = None
        self.input_prompt = prompt
        self.input_text = str(default)
        def validated(text):
            try:
                value = int(text) if integer else float(text)
                import math
                if not math.isfinite(value) or (positive and value <= 0):
                    raise ValueError()
            except ValueError:
                self.note('Enter a valid %snumber.' % ('positive ' if positive else ''))
                return False
            done(value)
            return True
        self._input_done = validated

    def known_goods(self):
        goods = set(int(c) for c in self.view.get('inv', {}))
        for m in self.memories():
            if m.get('kind') in ('class', 'prop', 'price', 'recipe'):
                sid = m.get('subject_id')
                if sid is not None:
                    try:
                        goods.add(int(sid))
                        continue
                    except (ValueError, TypeError):
                        pass
                try:
                    goods.add(int(str(m['subject']).split()[-1]))
                except (ValueError, KeyError):
                    pass
        for c in self.view.get('cells', []):
            goods.update(i for i, q in enumerate(c.get('stock', [])) if q > 0)
            goods.update(int(cid) for cid in c.get('waste', {}))
        return sorted(goods)

    def nearest(self):
        agents = [(abs(c['x'] - self.view['x']) + abs(c['y'] - self.view['y']), a['id'])
                  for c in self.view.get('cells', []) for a in c.get('agents', [])]
        return min(agents, default=(None, None))[1]

    def action_menu(self, action, done=None):
        done = done or self.queue
        if action == A_MOVE:
            self.choose('Move direction', [(label, lambda d=d: done({'act': A_MOVE, 'dir': d}))
                        for label, d in [('North', (0, -1)), ('South', (0, 1)),
                                         ('West', (-1, 0)), ('East', (1, 0))]])
        elif action == A_HARVEST:
            choices = [('Plants (%s)' % self.label(self.sim.eco.bio_cids[0]), ('bio', 0)),
                       ('Grazers (%s)' % self.label(self.sim.eco.bio_cids[1]), ('bio', 1))]
            choices += [(self.label(i), ('elem', i)) for i in range(self.sim.cfg.n_elements)]
            self.choose('Harvest target', [(label, lambda t=t: done({'act': action, 'target': t}))
                                          for label, t in choices])
        elif action == A_CONSUME:
            choices = [('%s (%.2f carried)' % (self.label(cid), q),
                        lambda c=cid: self.number('Consume quantity', 4,
                            lambda v: done({'act': action, 'cid': c, 'qty': v}), positive=True))
                       for cid, q in self.view.get('inv', {}).items() if q > 0]
            self.choose('Consume carried compound', choices)
        elif action == A_REACT:
            recipes = {}
            for m in self.memories():
                if m.get('kind') == 'recipe' and m.get('value'):
                    try:
                        rid = int(m['value'][0])
                    except (TypeError, ValueError, IndexError):
                        continue
                    sid = m.get('subject_id')
                    try:
                        sid = int(sid if sid is not None else str(m.get('subject', '')).split()[-1])
                    except (TypeError, ValueError):
                        continue
                    recipes[rid] = '%s; dG %+.1f' % (self.label(sid), float(m['value'][1]))
            self.choose('Known reactions (E discovers recipes)',
                        [('%s (recipe %d)' % (label, r),
                          lambda r=r: done({'act': action, 'reaction': r})) for r, label in recipes.items()])
        elif action == A_OFFER:
            def offer(cid, qty, c, r):
                # Both schemas: legacy market reads give/want; the energy/body market reads *_cid/*_qty.
                done({'act': A_OFFER, 'give': (cid, qty), 'want': c,
                      'give_cid': int(cid), 'give_qty': float(qty), 'want_cid': int(c), 'want_qty': float(r)})

            def want(cid, qty):
                self.choose('Want which known compound?', [(self.label(c),
                    lambda c=c: self.number('Want quantity of %s' % self.label(c), 1,
                                            lambda r, c=c: offer(cid, qty, c, r), positive=True))
                    for c in self.known_goods() if c != cid])
            self.choose('Give which compound?', [('%s (%.2f carried)' % (self.label(c), q),
                lambda c=c, q=q: self.number('Offer quantity (up to %.2f)' % q, min(q, 1),
                    lambda n: want(c, min(n, q)), positive=True))
                for c, q in self.view.get('inv', {}).items() if q > 0])
        elif action == A_SEIZE:
            target = self.nearest()
            if target is None:
                self.note('No agent seen. Seize needs a target in your cell when it resolves.')
            else:
                done({'act': action, 'target_id': target})
                self.note('Target #%d; seize requires the same cell.' % target)
        else:
            done({'act': action})

    def rules_menu(self):
        choices = [('Add if-then rule', self.condition_menu)]
        choices += [('%d: %s' % (i + 1, self.rule_label(c, a)),
                     lambda i=i: self.edit_rule(i))
                    for i, (c, a) in enumerate(self.sim.player_rules)]
        self.choose('Delegation rules (first matching rule wins)', choices)

    def rule_label(self, condition, action):
        names = {'energy_lt': 'energy below', 'health_lt': 'health below',
                 'inv_has': 'carrying', 'inv_missing': 'missing',
                 'hungry': 'hungry', 'energy_gt': 'energy above', 'age_gt': 'age above'}
        parts = []
        for k, v in condition.items():
            if k in ('inv_has', 'inv_missing'):
                try:
                    v = self.label(int(v))
                except (ValueError, TypeError):
                    pass
            parts.append('%s %s' % (names.get(k, k), v))
        label = 'if ' + ', '.join(parts)
        label += ' -> ' + ACTION_NAMES.get(action['act'], str(action['act']))
        if action.get('seek_food'):
            label += ' plants (walk to visible food if depleted)'
        return label

    def edit_rule(self, index):
        def change():
            def replace(condition, action):
                self.sim.player_rules[index] = (condition, dict(action))
                self.note('Rule %d edited.' % (index + 1))
                self.rules_menu()
            self.condition_menu(replace)
        self.choose('Rule %d: edit or remove' % (index + 1), [
            ('Edit condition and action', change),
            ('Remove rule', lambda: self.remove_rule(index))])

    def remove_rule(self, index):
        del self.sim.player_rules[index]
        self.note('Rule removed.')
        self.rules_menu()

    def condition_menu(self, replace=None):
        def actions(condition):
            def added(action):
                if replace is not None:
                    replace(condition, action)
                    return
                self.sim.player_rules.append((condition, dict(action)))
                self.note('Rule added: %s.' % self.rule_label(condition, action))
                self.rules_menu()
            self.choose('Then do...', [(name, lambda a=a: self.action_menu(a, added))
                        for a, name in ACTION_NAMES.items()])
        known = ', '.join(self.label(c) for c in self.known_goods()[:8]) or 'none yet'
        self.choose('If condition...', [
            ('Energy below...', lambda: self.number('Energy threshold', 30, lambda v: actions({'energy_lt': v}))),
            ('Health below...', lambda: self.number('Health threshold (0 to 1)', 0.5, lambda v: actions({'health_lt': v}))),
            ('Inventory has compound... (known: %s)' % known, lambda: self.number('Compound number', 0, lambda v: actions({'inv_has': v}), integer=True)),
            ('Inventory lacks compound... (known: %s)' % known, lambda: self.number('Compound number', 0, lambda v: actions({'inv_missing': v}), integer=True)),
            ('Hungry (energy below 30 x base metabolism)', lambda: actions({'hungry': True}))])

    def save(self):
        try:
            self.save_dir.mkdir(parents=True, exist_ok=True)
            self.sim.save(self.save_dir / 'quicksave.npz')
            state = dict(generation=self.generation, speed=self.speed,
                         known_cells=list(self.known_cells.values()), paused=self.paused,
                         tracker=self.tracker.to_dict())
            (self.save_dir / 'quicksave.ui.json').write_text(json.dumps(state), encoding='ascii')
            self.note('Saved to saves/quicksave.npz.')
        except (OSError, ValueError) as exc:
            self.note('Save failed: %s' % exc)

    def load(self):
        try:
            sim = type(self.sim).load(self.save_dir / 'quicksave.npz')
            state = {}
            meta = self.save_dir / 'quicksave.ui.json'
            if meta.exists():
                state = json.loads(meta.read_text(encoding='ascii'))
            sim.add_player()
            self.sim = sim
            self.view = {}
            self.known_cells = {(c['x'], c['y']): c for c in state.get('known_cells', [])}
            self.generation = int(state.get('generation', 1))
            self.speed = max(1, min(5, int(state.get('speed', 1))))
            self.paused = bool(state.get('paused', True))
            self.help_visible = False
            self._manual.clear()
            self._pending_ticks = 0
            self._elapsed = 0
            self._seen_events = 0
            self._seen_trades = set()
            self.menu = None
            self.input_prompt = None
            self.summary_overlay = None
            try:
                self.tracker = LifeTracker.from_dict(state.get('tracker'))
            except (ValueError, TypeError, AttributeError):
                self.tracker = LifeTracker(generation=int(state.get('generation', 1)))
            self.refresh()
            self.tracker.pid = self.view.get('id')
            try:
                self.tracker.current['generation'] = int(self.generation)
            except (TypeError, ValueError):
                pass
            self._seen_events = len(self.sim.events)
            primed = set()
            for trade in list(getattr(self.sim, 'trades_window', [])):
                try:
                    primed.add((int(trade.tick), int(trade.a_id), int(trade.b_id),
                                int(trade.a_cid), int(trade.b_cid),
                                round(float(trade.a_qty), 6), round(float(trade.b_qty), 6)))
                except (TypeError, ValueError, AttributeError):
                    continue
            self._seen_trades = primed
            self.tracker._seen_trades |= set(primed)
            self.note('Loaded saves/quicksave.npz.')
        except (OSError, ValueError, EOFError, KeyError, TypeError) as exc:
            self.note('Load failed: %s' % exc)

    def key(self, key, text=''):
        if self.summary_overlay is not None:
            self.summary_overlay = None
        if key == 'f1':
            self.help_visible = not self.help_visible
            if self.help_visible:
                self.paused = True
            return
        if self.help_visible:
            if key in ('escape', 'space'):
                self.help_visible = False
                if key == 'space':
                    self.paused = False
            return
        if key == 'p':
            self.sim.player_autopilot = not self.autopilot
            self.note('AUTOPILOT %s. Manual actions still go first.' % ('ON' if self.autopilot else 'OFF'))
            return
        if key == 'space':
            self.paused = not self.paused
            self.note('Paused.' if self.paused else 'Running.')
            return
        if self.input_prompt:
            if key == 'escape':
                self.input_prompt = None
            elif key == 'backspace':
                self.input_text = self.input_text[:-1]
            elif key == 'enter':
                # Clear first: callback may open another input field.
                callback, value, prompt = self._input_done, self.input_text, self.input_prompt
                self.input_prompt = None
                if not callback(value):
                    self.input_prompt = prompt
            elif text and all(c in '0123456789.-' for c in text):
                self.input_text += text
            return
        if key in ('f5', 'f9'):
            (self.save if key == 'f5' else self.load)()
            return
        if self.menu:
            choices = self.menu[1]
            if key in ('escape', 'x'):
                self.menu = None
            elif key in ('up', 'w') and choices:
                self.menu_index = (self.menu_index - 1) % len(choices)
            elif key in ('down', 's') and choices:
                self.menu_index = (self.menu_index + 1) % len(choices)
            elif key == 'a' and self.menu[0].startswith('Delegation'):
                self.condition_menu()
            elif key in ('enter', 'right') and choices:
                callback = choices[self.menu_index][1]
                self.menu = None
                callback()
            return
        if key in ('escape', 'q'):
            self.running = False
        elif key in ('1', '2', '3', '4', '5'):
            self.speed = int(key)
        elif key in ('+', '=', '-'):
            self.speed = max(1, min(5, self.speed + (-1 if key == '-' else 1)))
        elif key == 'x':
            self.rules_menu()
        elif key in ('pageup', 'pagedown'):
            self.knowledge_scroll = max(0, min(len(self.memory_lines()) - 1,
                self.knowledge_scroll + (-6 if key == 'pageup' else 6)))
        elif key == 'S':
            self.queue({'act': A_STORE})
        elif key in ('up', 'w', 'down', 's', 'left', 'a', 'right', 'd'):
            direction = {'up': (0, -1), 'w': (0, -1), 'down': (0, 1), 's': (0, 1),
                         'left': (-1, 0), 'a': (-1, 0), 'right': (1, 0), 'd': (1, 0)}[key]
            self.queue({'act': A_MOVE, 'dir': direction})
        elif key == 'h':
            self.queue({'act': A_HARVEST, 'target': ('bio', 0)})
        elif key == 'b':
            self.action_menu(A_HARVEST)
        elif key in ('c', 'r', 't', 'f', 'e', 'z'):
            self.action_menu({'c': A_CONSUME, 'r': A_REACT, 't': A_OFFER,
                              'f': A_SEIZE, 'e': A_EXPLORE, 'z': A_REST}[key])
