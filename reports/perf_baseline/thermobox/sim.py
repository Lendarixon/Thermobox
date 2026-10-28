"""Headless integration of Thermobox's contract-owned modules.

Decisions use observed/remembered places and predicted properties. Resolution
uses physical truth. Quantities are molecules; free energy has no rest mass.
Ecology's recorded mineral influx is subtracted in the mass ledger.
"""
from __future__ import annotations

import pickle
import time
from pathlib import Path

from .contracts import *
from . import inventory as inv, genetics, knowledge, violence
from .chem import Chem
from .ecology import Ecology
from .market import Market
from .metrics import Metrics


class _Properties:
    """Per-tick read cache for modules repeatedly evaluating identical goods."""
    def __init__(self, chem):
        self.chem = chem
        self.cache = {}

    def properties(self, cid):
        cid = int(cid)
        if cid not in self.cache:
            self.cache[cid] = self.chem.properties(cid)
        return self.cache[cid]

    def __getattr__(self, name):
        return getattr(object.__getattribute__(self, "chem"), name)


class _SimMetrics(Metrics):
    """Same adoption definition as Metrics, with batched population scans."""
    def _novelty(self, tick, a, alive):
        agent_ids = a['id'][alive]
        ids = set(int(x) for x in agent_ids)
        threshold = (len(ids) + 1) // 2
        cargo, quantities = a['inv_cid'][alive], a['inv_qty'][alive]
        kinds, subjects = a['m_kind'][alive], a['m_subj'][alive]
        valid = (np.isin(kinds, (K_PROP, K_CLASS, K_RECIPE))
                 & (a['m_conf'][alive] > 0) & (a['m_stamp'][alive] <= tick))
        for cid, created in self._created.items():
            if created > tick:
                continue
            adopted = np.any((cargo == cid) & (quantities > 0), axis=1)
            adopted |= np.any(valid & (subjects == cid), axis=1)
            for agent_id in agent_ids[adopted]:
                self.note_adoption(cid, agent_id, tick)
            times = sorted(max(created, t) for agent_id, t in self._adoptions.get(cid, {}).items()
                           if agent_id in ids and t <= tick)
            if cid not in self._spread and threshold and len(times) >= threshold:
                self._spread[cid] = times[threshold - 1] - created
        return float(np.mean(list(self._spread.values()))) if self._spread else 0.0


class Sim:
    def __init__(self, cfg: WorldConfig):
        if not 0 <= cfg.n_agents <= cfg.max_agents or cfg.max_agents < 1:
            raise ValueError("require 0 <= n_agents <= max_agents and max_agents > 0")
        if cfg.base_metab <= 0 or cfg.ticks_per_day <= 0:
            raise ValueError("metabolism and ticks_per_day must be positive")
        self.cfg = cfg
        self.decide_period = max(1, int(getattr(cfg, "decide_period", 4)))
        self.metric_every = max(1, int(getattr(cfg, "metric_every", 24)))
        self.rng = np.random.default_rng(cfg.seed)
        self.chem = Chem(cfg.seed, cfg.n_elements)
        self.eco = Ecology(cfg, self.chem, self.rng)
        # The ecology's abundance-selected dimer can have ZERO exergy (seed 1).
        # Select edible homodimers and keep its two-atom nutrient stoichiometry.
        foods = [self.chem.intern((e, e), ((0, 1, order),)) for e in range(cfg.n_elements)
                 for order in range(1, min(3, int(self.chem.elem_valence[e])) + 1)]
        edible = [c for c in foods if self.chem.exergy_value(c) > 0]
        if not edible:
            raise ValueError("seed has no edible biomass homodimer")
        self.food_cids = sorted(edible, key=lambda c: -self.chem.exergy_value(c))[:3]
        food = max(edible, key=lambda c: self.chem.exergy_value(c)
                   * float(self.eco.cap[:, self.chem.graph(c)[0][0]].mean()))
        self.food_cid = food
        self._properties = _Properties(self.chem)
        self.eco.food_element = self.chem.graph(food)[0][0]
        self.eco.bio_cids[:] = food
        self.eco.bio_mass[:] = self.chem.mass(food)
        # Start with an established edible community, rather than the old
        # abundance-selected seed population of a different element.
        self.eco.bio[:, 0] = 0.2 * self.eco.cap[:, self.eco.food_element]
        self.eco.bio[:, 1] = 0.02 * self.eco.cap[:, self.eco.food_element]
        # Ambient contact is slower than digestion: stagger illuminated cells
        # without accumulating or reusing the unspent sunlight from past ticks.
        self.eco.reaction_stride = 64
        self.a = alloc_agents(cfg.max_agents)
        n = cfg.n_agents
        self.a["alive"][:n] = True
        self.a["id"][:n] = np.arange(1, n + 1)
        self.a["x"][:n] = self.rng.integers(cfg.width, size=n)
        self.a["y"][:n] = self.rng.integers(cfg.height, size=n)
        self.a["genome"][:n] = self.rng.triangular(16, 128, 240, (n, N_GENES)).astype(np.uint8)
        self.a["energy"][:n] = self.rng.uniform(55, 85, n) * cfg.base_metab
        self.a["health"][:n] = 1
        self.a["wealth_peak"][:n] = self.a["energy"][:n]
        # Weak priors, not a copy of the chemistry model.
        self.a["l2_b"][:n, P_ENERGY_YIELD] = 1
        self.a["l2_b"][:n, P_NUTRITION] = 0.5
        self.market = Market(self.chem, knowledge, self.rng, cfg.width)
        self.metrics = _SimMetrics(cfg)
        self.repos = [knowledge.Repo(64, 0.001)
                      for _ in range(((cfg.width + 7) // 8) * ((cfg.height + 7) // 8))]
        self.tick = 0
        self.events = []
        self.trades_window = []
        self._offers = {}
        self.births = self.deaths = self.violent_deaths = self.trades_total = 0
        self._window_births = self._window_deaths = self._window_violent = 0
        self.energy_heat = 0.0
        self._energy_boundary = float(self.a["energy"].sum(dtype=np.float64))
        self._initial_chemical = self._chemical_energy()
        self._mass_initial = self._mass_total()
        self._influx_initial = self.eco.influx_total
        self._noted = set()
        for cid in set(self.food_cids + [food]):
            self._note(cid)
        self.player = None
        self.player_rules = []
        self._player_action = None
        self._player_dead = None
        self.messages = []
        self.active_limit = cfg.max_agents
        self._budget_elapsed = 0.0
        self._budget_ticks = 0
        self.last_tps = 0.0
        self.decisions_total = 0
        self.decision_seconds = 0.0
        self.action_counts = np.zeros(N_ACTIONS, dtype=np.int64)
        self.reactions = []
        self._snapshot()

    def _cell(self, i):
        return int(self.a["y"][i]) * self.cfg.width + int(self.a["x"][i])

    def _event(self, kind, i, detail=None, **extra):
        self.events.append(dict(tick=self.tick, type=kind, agent=int(self.a["id"][i]),
                                detail={} if detail is None else detail, **extra))
        if len(self.events) > 5000:
            del self.events[:len(self.events) - 5000]

    def _note(self, cid, i=None):
        if cid not in self._noted:
            self._noted.add(cid)
            self.metrics.note_new_class(cid, self.tick)
        if i is not None:
            self.metrics.note_adoption(cid, int(self.a["id"][i]), self.tick)

    def _mass_total(self):
        cids = self.a["inv_cid"]
        valid = cids >= 0
        masses = np.array([self.chem.mass(c) for c in range(self.chem.n_compounds)])
        return self.eco.total_mass() + float(np.sum(
            self.a["inv_qty"][valid].astype(np.float64) * masses[cids[valid]]))

    def _chemical_energy(self):
        """Available chemical exergy, including unharvested biomass."""
        result = float(np.sum(self.eco.bio.astype(np.float64) * np.array(
            [self.chem.exergy_value(int(c)) for c in self.eco.bio_cids])))
        for cids, qty in ((self.a["inv_cid"], self.a["inv_qty"]),
                          (self.eco.waste_cid, self.eco.waste_qty)):
            for cid in np.unique(cids):
                if cid >= 0:
                    result += self.chem.exergy_value(int(cid)) * float(qty[cids == cid].sum(dtype=np.float64))
        return result

    def ledger(self):
        mass = self._mass_total()
        expected = self._mass_initial + self.eco.influx_total - self._influx_initial
        stored = float(self.a["energy"].sum(dtype=np.float64)) + self._chemical_energy()
        return dict(mass_total=mass, mass_initial=self._mass_initial,
                    mass_influx=self.eco.influx_total - self._influx_initial,
                    mass_drift=(mass - expected) / max(1.0, expected),
                    mass_drift_absolute=mass - expected,
                    energy_in=float(self.eco.energy_in_total), energy_heat=self.energy_heat,
                    energy_stored=stored,
                    energy_balance_err=self._energy_boundary + self._initial_chemical
                    + self.eco.energy_in_total - self.energy_heat - stored)

    def _pay(self, i, cost):
        before = float(self.a["energy"][i])
        self.a["energy"][i] = max(0.0, before - max(0.0, cost))
        paid = before - float(self.a["energy"][i])
        self.energy_heat += paid
        return paid

    def _put(self, i, cid, qty, age=0.0):
        room = max(0.0, genetics.trait(self.a["genome"][i], G_CARRY)
                   - float(self.a["inv_qty"][i].sum(dtype=np.float64)))
        stored = inv.add(self.a, i, cid, min(room, qty), age)
        if qty > stored:
            self._emit(self._cell(i), cid, qty - stored)
        if stored:
            self._note(cid, i)

    def _emit(self, cell, cid, qty):
        # Overflow mineralization preserves atoms but dissipates bond exergy.
        row, amounts = self.eco.waste_cid[cell], self.eco.waste_qty[cell]
        if qty > 0 and not np.any(row == cid) and not np.any((row < 0) | (amounts == 0)):
            slot = min(range(CELL_WASTE_SLOTS), key=lambda s: (
                int(row[s] >= self.cfg.n_elements), float(amounts[s]), s))
            self.energy_heat += self.chem.exergy_value(int(row[slot])) * float(amounts[slot])
        return self.eco.emit(cell, cid, qty)

    def _observe(self, i):
        a = self.a
        cell = self._cell(i)
        # Attention is spent on the current cell and one sampled visible cell.
        radius = genetics.trait(a["genome"][i], G_PERCEPT)
        dx = int(self.rng.integers(-radius, radius + 1))
        dy = int(self.rng.integers(-(radius - abs(dx)), radius - abs(dx) + 1))
        x, y = int(a["x"][i]) + dx, int(a["y"][i]) + dy
        seen = [cell]
        if 0 <= x < self.cfg.width and 0 <= y < self.cfg.height:
            other = y * self.cfg.width + x
            if other != cell:
                seen.append(other)
        attention = min(1.0, 0.5 + 0.5 * genetics.gene(a, i, G_MEMCAP))
        for c in seen:
            kind = int(np.argmax(self.eco.bio[c]))
            knowledge.mem_write(a, i, K_PLACE, c, (-1 - kind, float(self.eco.bio[c, kind]), 0),
                                1, self.tick, attn=attention)
        return cell

    def _choose(self, idx):
        """Batch one-step utilities with a discounted move/harvest lookahead.

        Hot candidate generation is numpy-only and independent of population
        density. Memory contains observations; no ecology arrays enter here.
        """
        a, n = self.a, len(idx)
        if not n:
            return {}
        started = time.perf_counter()
        genes = a["genome"][idx].astype(np.float32) / 255
        energy = a["energy"][idx]
        hunger = np.clip((80 * self.cfg.base_metab - energy) / (40 * self.cfg.base_metab), 0, 2)
        ids = a["inv_cid"][idx]
        qty = a["inv_qty"][idx]
        # Predict inventory exergy from L2 and strongest remembered K_PROP.
        safe = np.maximum(ids, 0)
        feats = np.array([self.chem.features(int(c)) for c in np.unique(safe)])
        unique = np.unique(safe)
        features = feats[np.searchsorted(unique, safe)]
        predicted = np.maximum(0, np.einsum("ni,nsi->ns", a["l2_w"][idx, P_ENERGY_YIELD], features)
                               + a["l2_b"][idx, P_ENERGY_YIELD, None])
        kinds, subjects = a["m_kind"][idx], a["m_subj"][idx]
        values = a["m_val"][idx]
        confidence = a["m_conf"][idx] * np.exp(-0.002 * np.maximum(0, self.tick - a["m_stamp"][idx]))
        for slot in range(INV_SLOTS):
            match = (kinds == K_PROP) & (subjects == ids[:, slot, None]) & (values[:, :, 0] == P_ENERGY_YIELD)
            weights = np.where(match, confidence, -1)
            best = weights.argmax(axis=1)
            rows = np.arange(n)
            conf = weights[rows, best]
            predicted[:, slot] = np.where(conf > 0, np.maximum(0, values[rows, best, 1]), predicted[:, slot])
        food_value = predicted * np.minimum(qty, 8) * (ids >= self.cfg.n_elements)
        food_slot = food_value.argmax(axis=1)
        food = food_value[np.arange(n), food_slot]
        cells = a["y"][idx].astype(np.int32) * self.cfg.width + a["x"][idx]
        places = (kinds == K_PLACE) & (values[:, :, 0] < 0)
        richness = np.maximum(0, values[:, :, 1]) * confidence
        current = np.max(np.where(places & (subjects == cells[:, None]), richness, 0), axis=1)
        current_slot = np.argmax(np.where(places & (subjects == cells[:, None]), richness, -1), axis=1)
        harvest_kind = np.clip(-1 - values[np.arange(n), current_slot, 0], 0, 1).astype(int)
        # Only remembered places within the perception horizon are candidates.
        px, py = subjects % self.cfg.width, subjects // self.cfg.width
        dist = np.abs(px - a["x"][idx, None]) + np.abs(py - a["y"][idx, None])
        radii = np.floor(1 + 4 * genes[:, G_PERCEPT] + 0.5)
        discount = 0.8 + 0.19 * genes[:, G_TIMEPREF]
        future = np.where(places & (dist > 0) & (dist <= radii[:, None]),
                          richness * discount[:, None] ** np.maximum(1, dist), -1)
        destination = future.argmax(axis=1)
        best_place = subjects[np.arange(n), destination]
        best_rich = np.maximum(0, future[np.arange(n), destination])
        room = np.maximum(0, 4 + 16 * genes[:, G_CARRY] - qty.sum(axis=1))
        u = np.full((n, N_ACTIONS), -30.0)
        u[:, A_REST] = 0.1 + (1 - a["health"][idx])
        u[:, A_STORE] = 0.05 + 0.3 * (1 - genes[:, G_TIMEPREF])
        u[:, A_CONSUME] = np.where(food > 0.01, 2 * hunger * np.minimum(food, 24) - 0.5, -30)
        # Two-step harvest then consume, valued through an energy-yield prior.
        u[:, A_HARVEST] = np.where(room > 0.1, (0.15 + 2 * hunger)
                                  * np.minimum(np.minimum(current, room), 8) * discount - 1, -20)
        # With a food reserve, raw materials have experimental option value.
        u[:, A_HARVEST] = np.maximum(u[:, A_HARVEST], np.where(
            (energy > 75 * self.cfg.base_metab) & (room > 3), 1 + genes[:, G_LEARN], -20))
        # Moving sacrifices a harvest here. Value only the improvement, with
        # two-step discount (move, then harvest/consume), to avoid endless tours
        # of attractive but stale remembered patches.
        improvement = np.maximum(0, np.minimum(best_rich, room) - np.minimum(current, room))
        u[:, A_MOVE] = (1 + 3 * hunger) * improvement * discount**2 - 0.3
        u[:, A_MOVE] += np.where(current < 0.15, 1 + hunger, 0)
        u[:, A_OFFER] = np.where(qty.sum(axis=1) > 0.5, 0.3 + genes[:, G_TRUST] + genes[:, G_SOCIAL], -20)
        u[:, A_ACCEPT] = u[:, A_OFFER] - 0.1
        price_interest = np.max(np.where(kinds == K_PRICE, confidence, 0), axis=1)
        trust = np.max(np.where(kinds == K_TRUST, values[:, :, 0] * confidence, 0), axis=1)
        u[:, A_OFFER] += 0.3 * (price_interest + trust)
        u[:, A_ACCEPT] += 0.3 * (price_interest + trust)
        u[:, A_TELL] = 0.1 + genes[:, G_SOCIAL]
        u[:, A_IMITATE] = 0.1 + genes[:, G_LEARN]
        # Curiosity loses to urgent needs, but can motivate experiments.
        u[:, A_EXPLORE] = np.where((energy > 50 * self.cfg.base_metab) & (qty.sum(axis=1) >= 2),
                                  0.6 + genes[:, G_LEARN] + genes[:, G_RISK], -20)
        recipe = kinds == K_RECIPE
        expected_dg = np.min(np.where(recipe, values[:, :, 1], 0), axis=1)
        u[:, A_REACT] = np.where((qty.sum(axis=1) >= 2) & (energy > 12),
                                0.6 + genes[:, G_LEARN] - 0.3 * expected_dg, -20)
        danger = np.max(np.where(kinds == K_DANGER, values[:, :, 0] * confidence, 0), axis=1)
        u[:, A_MOVE] += danger * (1 - genes[:, G_RISK])
        u[:, A_STORE] += danger
        episodes = (kinds == K_EPISODE) & (values[:, :, 0] >= 0) & (values[:, :, 0] < N_ACTIONS)
        learned = np.argmax(np.where(episodes, confidence, -1), axis=1)
        for row in np.flatnonzero(episodes.any(axis=1)):
            act = int(values[row, learned[row], 0])
            u[row, act] += 0.4 * genes[row, G_LEARN] * confidence[row, learned[row]]
        # Only visible cell-mates enter combat estimates; hidden cargo does not.
        victims = np.full(n, -1, dtype=np.int32)
        aggressive = np.flatnonzero((genes[:, G_AGGR] > 0.5) & (self.rng.random(n) < 0.08))
        if aggressive.size:
            neighbors = {}
            for j in np.flatnonzero(a["alive"]):
                neighbors.setdefault(self._cell(j), []).append(int(j))
            for row in aggressive:
                i = int(idx[row])
                others = [j for j in neighbors.get(int(cells[row]), ()) if j != i]
                if others:
                    j = others[int(self.rng.integers(len(others)))]
                    victims[row] = j
                    gain = violence.expected_gain(a, i, j, self._properties)
                    u[row, A_SEIZE] = gain * (1 + hunger[row]) + genes[row, G_AGGR] - danger[row]
        # Gumbel-max samples softmax without exponentiating large hunger values.
        noise = self.rng.gumbel(size=u.shape) * (0.35 + 0.4 * genes[:, G_RISK, None])
        acts = np.argmax(u + noise, axis=1)
        actions = {}
        for row, i in enumerate(idx):
            act = int(acts[row])
            d = dict(act=act)
            if act == A_MOVE:
                target = int(best_place[row])
                dx = int(np.sign(target % self.cfg.width - int(a["x"][i])))
                dy = int(np.sign(target // self.cfg.width - int(a["y"][i])))
                if best_rich[row] <= current[row] or not (dx or dy):
                    dx, dy = ((1, 0), (-1, 0), (0, 1), (0, -1))[int(self.rng.integers(4))]
                elif dx and dy:
                    dy = 0
                d["dir"] = (dx, dy)
            elif act == A_CONSUME:
                d.update(cid=int(ids[row, food_slot[row]]), qty=8.0)
            elif act == A_HARVEST:
                # Opportunistic mineral collection when believed plants are scarce.
                d["target"] = (("elem", int(self.rng.integers(self.cfg.n_elements)))
                               if hunger[row] < 0.2 and self.rng.random() < 0.6 else ("bio", int(harvest_kind[row])))
                if d["target"][0] == "bio":
                    # Leave some reproducing biomass: a discounted second
                    # harvest has value, whereas an emptied patch cannot regrow.
                    estimate = max(0.0, float(values[row, current_slot[row], 1]))
                    d["qty"] = max(0.01, min(8, estimate * 0.9))
            elif act == A_SEIZE and victims[row] >= 0:
                d["target_id"] = int(a["id"][victims[row]])
            actions[int(i)] = d
        self.decisions_total += n
        self.decision_seconds += time.perf_counter() - started
        return actions

    def _reaction(self, i, action):
        a = self.a
        cargo = inv.contents(a, i)
        if not cargo:
            return
        explore = action["act"] == A_EXPLORE
        selected = action.get("reaction")
        if selected is not None:
            if not isinstance(selected, (int, np.integer)) or not 0 <= selected < len(self.reactions):
                return
            rxn = self.reactions[selected]
        elif explore:
            rxn = self.chem.explore_random(sorted(cargo), self.rng)
        else:
            candidates = self.chem.candidate_reactions(sorted(cargo), self.rng)
            candidates = [r for r in candidates if all(cargo.get(c, 0) >= q for c, q in r.consumes.items())]
            rxn = min(candidates, key=lambda r: r.dG, default=None)
        if rxn is None:
            return
        self.reactions.append(rxn)
        rid = len(self.reactions) - 1
        knowledge.mem_write(a, i, K_RECIPE, next(iter(rxn.produces)), (rid, rxn.dG, 0),
                            0.8, self.tick)
        if explore:
            self._pay(i, 0.5 * self.cfg.base_metab)
            self._learn_prop(i, next(iter(cargo)))
        delta = (self._chemical_energy_local(rxn.produces)
                 - self._chemical_energy_local(rxn.consumes))
        # Cover product exergy as well as the module's activation requirement.
        # This adapter prevents its formation-sign convention creating free fuel.
        energy = max(rxn.barrier, rxn.dG, delta, 0) + (0.5 if explore else 0)
        if float(a["energy"][i]) < energy:
            return
        result = self.chem.react(cargo, rxn, energy, catalyst=None)
        if not result.ok:
            return
        # Only consumption charges the free store. Reaction release is heat;
        # all useful reaction products remain material in inventory/ecology.
        before = float(a["energy"][i])
        a["energy"][i] = max(0, float(a["energy"][i]) - energy)
        for cid, qty in result.consumed.items():
            inv.remove(a, i, cid, qty)
        for cid, qty in result.produced.items():
            self._put(i, cid, qty)
            self._learn_prop(i, cid)
        # The module's formation/exergy signs differ. Account the actual
        # exergy change rather than double-crediting result.released.
        self.energy_heat += before - float(a["energy"][i]) - delta
        self._event("explore" if explore else "react", i, dict(reaction=rid))

    def _chemical_energy_local(self, contents):
        return sum(self.chem.exergy_value(c) * q for c, q in contents.items())

    def _learn_prop(self, i, cid):
        props = self.chem.properties(cid)
        feat = self.chem.features(cid)
        learn = genetics.trait(self.a["genome"][i], G_LEARN)
        lr = 0.08 * learn / (1 + float(np.dot(feat, feat)))
        knowledge.l2_update(self.a, i, feat, props, lr, np.ones(PROP_DIM))
        knowledge.mem_write(self.a, i, K_PROP, cid, (P_ENERGY_YIELD, props[P_ENERGY_YIELD], 0),
                            1, self.tick)

    def _consume(self, i, d):
        cid = d.get("cid", self.food_cid)
        qty = float(d.get("qty", 8))
        if (not isinstance(cid, (int, np.integer)) or not 0 <= cid < self.chem.n_compounds
                or not np.isfinite(qty) or qty <= 0):
            return
        q = inv.remove(self.a, i, cid, qty)
        if q <= 0:
            return
        available = self.chem.exergy_value(cid) * q
        # Saturation caps assimilation at unity; the rest is waste heat.
        efficiency = min(0.95, 0.8 * genetics.trait(self.a["genome"][i], G_ASSIM))
        before = float(self.a["energy"][i])
        self.a["energy"][i] += available * efficiency
        gain = float(self.a["energy"][i]) - before
        self.energy_heat += available - gain
        for elem, count in zip(*np.unique(self.chem.graph(cid)[0], return_counts=True)):
            self._emit(self._cell(i), int(elem), q * int(count))
            self.a["sat"][i, elem] += q * count
        self._learn_prop(i, cid)

    def _die(self, i, cause):
        a = self.a
        if a["is_player"][i]:
            self._player_dead = (int(a["id"][i]), int(a["x"][i]), int(a["y"][i]),
                                 genetics.trait(a["genome"][i], G_PERCEPT))
        for cid, qty in inv.contents(a, i).items():
            self._emit(self._cell(i), cid, qty)
        a["inv_cid"][i] = -1
        a["inv_qty"][i] = a["inv_age"][i] = 0
        self._pay(i, float(a["energy"][i]))
        a["health"][i] = 0
        a["alive"][i] = False
        self._offers.pop(int(i), None)
        self.deaths += 1
        self._window_deaths += 1
        if cause == "violence":
            self.violent_deaths += 1
            self._window_violent += 1
        self._event("death", i, dict(cause=cause), cause=cause)

    def _knowledge(self, idx, occupants):
        a = self.a
        for i in idx:
            if not a["alive"][i]:
                continue
            cell = self._cell(i)
            neighbors = [j for j in occupants.get(cell, ()) if j != i and a["alive"][j]]
            social = genetics.gene(a, i, G_SOCIAL)
            if neighbors and (a["last_action"][i] in (A_TELL, A_IMITATE) or self.rng.random() < social * 0.1):
                j = neighbors[int(self.rng.integers(len(neighbors)))]
                sender, receiver = (j, i) if a["last_action"][i] == A_IMITATE else (i, j)
                if sender == j and a["energy"][j] <= a["energy"][i]:
                    continue
                found, val, _ = knowledge.mem_read(a, receiver, K_TRUST, int(a["id"][sender]), self.tick)
                trust = float(np.clip(val[0], 0, 1)) if found else genetics.gene(a, receiver, G_TRUST)
                lie = 0.2 * genetics.gene(a, sender, G_AGGR) * (1 - genetics.gene(a, sender, G_TRUST))
                count = knowledge.exchange(a, sender, receiver, self.tick, self.rng, trust, lie)
                if sender == j:
                    knowledge.mem_write(a, i, K_EPISODE, int(a["id"][j]),
                                        (int(a["last_action"][j]), float(a["energy"][j]), 0),
                                        trust * 0.6, self.tick, src=int(a["id"][j]), hops=1)
                    recipes = np.flatnonzero(a["m_kind"][j] == K_RECIPE)
                    if recipes.size:
                        slot = int(recipes[np.argmax(a["m_conf"][j, recipes])])
                        knowledge.mem_write(a, i, K_RECIPE, int(a["m_subj"][j, slot]), a["m_val"][j, slot],
                                            float(a["m_conf"][j, slot]) * trust * 0.6, self.tick,
                                            src=int(a["id"][j]), hops=int(a["m_hops"][j, slot]) + 1)
                if a["is_player"][receiver] and count:
                    self.messages.append(dict(tick=self.tick, sender=int(a["id"][sender]), count=count))
                    self.messages = self.messages[-50:]
            if self.rng.random() < social * 0.15:
                block = (int(a["y"][i]) // 8) * ((self.cfg.width + 7) // 8) + int(a["x"][i]) // 8
                repo = self.repos[block]
                occupied = np.flatnonzero(a["m_kind"][i] != K_EMPTY)
                if occupied.size:
                    slot = int(occupied[np.argmax(a["m_conf"][i, occupied])])
                    kind, subj = int(a["m_kind"][i, slot]), int(a["m_subj"][i, slot])
                    found, val, conf = repo.query(kind, subj, self.tick)
                    if found:
                        knowledge.mem_write(a, i, kind, subj, val, conf * 0.9, self.tick)
                    repo.publish(kind, subj, a["m_val"][i, slot], float(a["m_conf"][i, slot]),
                                 self.tick, int(a["id"][i]))
            if self.tick % 32 == int(a["id"][i]) % 32:
                knowledge.compress(a, i, self.tick)
        # Upkeep belongs to contributors, even between their decision turns.
        id_index = {int(a["id"][i]): int(i) for i in np.flatnonzero(a["alive"])}
        for repo in self.repos:
            repo.decay_unsupported(self.tick)
            contributors = set().union(*(e["contributors"] for e in repo.entries.values())) if repo.entries else set()
            living = [id_index[k] for k in sorted(contributors) if k in id_index]
            if living:
                cost = repo.upkeep_cost() / len(living)
                for i in living:
                    self._pay(i, cost)

    def _clear_market(self, members):
        a = self.a
        offerers = [i for i in members if self._offers.get(i, {}).get("act") == A_OFFER]
        acceptors = [i for i in members if i in self._offers]
        trades, used = [], set()
        for p in acceptors:
            d = self._offers[p]
            if not a["is_player"][p] or "give" not in d:
                continue
            cid, limit = d["give"]
            want = d.get("want")
            used.add(p)  # An unmatched explicit order cannot become a generic one.
            if (not isinstance(cid, (int, np.integer)) or not 0 <= cid < self.chem.n_compounds
                    or not np.isfinite(limit) or limit <= 0):
                continue
            for j in acceptors:
                if j in used or (p not in offerers and j not in offerers):
                    continue
                if want is not None and inv.total_qty(a, j, want) <= 0:
                    continue
                escrow = []
                for trader, allowed, maximum in ((p, cid, float(limit)), (j, want, float("inf"))):
                    for slot in range(INV_SLOTS):
                        c, q = int(a["inv_cid"][trader, slot]), float(a["inv_qty"][trader, slot])
                        if c < 0 or q <= 0:
                            continue
                        keep = min(q, maximum) if allowed is None or allowed == c else 0.0
                        if q > keep:
                            age = float(a["inv_age"][trader, slot])
                            escrow.append((trader, c, inv.remove(a, trader, c, q - keep), age))
                try:
                    batch = self.market.clear_cell(a, [p] if p in offerers else [j],
                                                   [j] if p in offerers else [p], self.tick,
                                                   self.rng, self._properties, knowledge)
                finally:
                    for trader, c, q, age in escrow:
                        self._put(trader, c, q, age)
                if batch:
                    trades.extend(batch)
                    used.add(j)
                    given = batch[0].a_qty if batch[0].a_id == int(a["id"][p]) else batch[0].b_qty
                    self._offers[p]["give"] = (cid, max(0.0, float(limit) - given))
                    break
        trades.extend(self.market.clear_cell(a, [i for i in offerers if i not in used],
                                             [i for i in acceptors if i not in used], self.tick,
                                             self.rng, self._properties, knowledge))
        return trades

    def step(self):
        started = time.perf_counter()
        self.tick += 1
        a = self.a
        self._properties.cache.clear()
        # Unused sunlight and environmental reaction losses are dissipated.
        chemical_before = self._chemical_energy_local_ecology()
        self.eco.step(self.tick)
        self.energy_heat += self.eco.n_cells * self.eco.sunlight - (
            self._chemical_energy_local_ecology() - chemical_before)
        for cid in np.unique(self.eco.waste_cid):
            if cid >= self.cfg.n_elements:
                self._note(int(cid))
        alive = np.flatnonzero(a["alive"])
        active = alive
        if len(alive) > self.active_limit:
            offset = (self.tick * self.active_limit) % len(alive)
            active = np.roll(alive, -offset)[:self.active_limit]
        deciders = active[(self.tick + a["id"][active]) % self.decide_period == 0]
        if self.player is not None and a["alive"][self.player] and self.player not in deciders:
            if (self.tick + a["id"][self.player]) % self.decide_period == 0:
                deciders = np.append(deciders, self.player)
        for i in deciders:
            self._observe(int(i))
        autonomous = deciders[~a["is_player"][deciders]]
        actions = self._choose(autonomous)
        for i in deciders[a["is_player"][deciders]]:
            d = self._player_action
            self._player_action = None
            if d is None:
                d = next((action for condition, action in self.player_rules if self._condition(i, condition)), dict(act=A_REST))
            actions[int(i)] = dict(d)
        # Moves resolve first; all interactions use the new cell.
        for i, d in actions.items():
            act = int(d.get("act", A_REST))
            a["last_action"][i] = act
            self.action_counts[act] += 1
            if act in (A_OFFER, A_ACCEPT):
                self._offers[i] = dict(d)
            else:
                self._offers.pop(i, None)
            if act == A_MOVE:
                dx, dy = d.get("dir", (0, 0))
                dx, dy = int(np.sign(dx)), int(np.sign(dy))
                if dx and dy:
                    dy = 0
                a["x"][i] = np.clip(int(a["x"][i]) + dx, 0, self.cfg.width - 1)
                a["y"][i] = np.clip(int(a["y"][i]) + dy, 0, self.cfg.height - 1)
                if dx or dy:
                    self._pay(i, 0.1 * self.cfg.base_metab)
        occupants = {}
        for i in alive:
            occupants.setdefault(self._cell(i), []).append(int(i))
        for i, d in actions.items():
            if d["act"] != A_HARVEST:
                continue
            kind, target = d.get("target", ("bio", 0))
            amount = max(0, min(float(d.get("qty", 8)), genetics.trait(a["genome"][i], G_CARRY)
                                - float(a["inv_qty"][i].sum())))
            if not np.isfinite(amount):
                continue
            if kind == "elem" and 0 <= target < self.cfg.n_elements:
                # Preserve food carrying room; minerals cannot be eaten.
                raw = float(a["inv_qty"][i, (a["inv_cid"][i] >= 0)
                            & (a["inv_cid"][i] < self.cfg.n_elements)].sum())
                amount = min(amount, max(0, 0.35 * genetics.trait(a["genome"][i], G_CARRY) - raw))
                cid, q = int(target), self.eco.harvest(self._cell(i), int(target), amount)
            elif kind == "bio" and target in (0, 1):
                cid, q = int(self.eco.bio_cids[target]), self.eco.harvest_bio(self._cell(i), int(target), amount)
            else:
                continue
            self._put(i, cid, q)
            if q:
                self._learn_prop(i, cid)
        for i, d in actions.items():
            if d["act"] in (A_REACT, A_EXPLORE):
                self._reaction(i, d)
        for members in occupants.values():
            if not any(i in self._offers for i in members):
                continue
            trades = self._clear_market(members)
            self.trades_window.extend(trades)
            self.trades_total += len(trades)
        for i, d in actions.items():
            if not a["alive"][i] or d["act"] != A_SEIZE:
                continue
            target = d.get("target_id")
            victims = [j for j in occupants.get(self._cell(i), ()) if j != i and a["alive"][j]
                       and (target is None or int(a["id"][j]) == target)]
            if not victims:
                continue
            j = victims[0]
            result = violence.seize(a, i, j, self.tick, self.rng, self._properties, knowledge, self.cfg)
            self.energy_heat += result["energy_cost"]
            for cid, qty in result["drop"].items():
                self._emit(self._cell(i), cid, qty)
            self._event("seize", i, dict(attacker=int(a["id"][i]), victim=int(a["id"][j]),
                        cell=self._cell(i), loot=result["loot"], outcome=result["outcome"]))
            for k, dead in ((i, result["att_dead"]), (j, result["vic_dead"])):
                if dead:
                    self._die(k, "violence")
        for i, d in actions.items():
            if not a["alive"][i]:
                continue
            if d["act"] == A_CONSUME:
                self._consume(i, d)
            elif d["act"] in (A_REST, A_STORE):
                a["health"][i] = min(1, float(a["health"][i]) + 0.003)
        alive = np.flatnonzero(a["alive"])
        if alive.size:
            genome = a["genome"][alive].astype(np.float64) / 255
            cells = a["y"][alive].astype(np.int32) * self.cfg.width + a["x"][alive]
            waste = self.eco.waste_cid
            unique = np.unique(waste[waste >= 0])
            toxicity = np.zeros(max(self.chem.n_compounds, 1))
            for cid in unique:
                toxicity[cid] = self._properties.properties(cid)[P_TOXICITY]
            amounts = self.eco.waste_qty.astype(np.float64)
            totals = amounts.sum(axis=1)
            toxins = np.divide((toxicity[np.maximum(0, waste)] * amounts).sum(axis=1), totals,
                               out=np.zeros_like(totals), where=totals > 0)
            exposure = toxins[cells] * (1 - genome[:, G_TOXRES])
            cost = self.cfg.base_metab * (0.7 + 0.6 * genome[:, G_METAB]) + genetics.gene_cost(a["genome"][alive]) + 0.1 * exposure
            before = a["energy"][alive].copy()
            a["energy"][alive] = np.maximum(0, before - cost)
            self.energy_heat += float(np.sum(before.astype(np.float64) - a["energy"][alive]))
            a["health"][alive] = np.maximum(0, a["health"][alive] - 0.0005 * exposure)
            a["age_ticks"][alive] += 1
            a["sat"][alive] *= 0.99
            a["wealth_peak"][alive] = np.maximum(a["wealth_peak"][alive], a["energy"][alive])
            lifespans = self.cfg.ticks_per_day * 50 * (0.6 + genome[:, G_LONGEV])
            hazard = -np.expm1(-np.maximum(0, ((a["age_ticks"][alive] + 1) / lifespans) ** 6
                                          - (a["age_ticks"][alive] / lifespans) ** 6))
            old_death = self.rng.random(len(alive)) < hazard
            for pos, i in enumerate(alive):
                for cid, qty in violence.spoil(a, int(i), 1, self._properties).items():
                    self._emit(self._cell(i), cid, qty)
                if a["energy"][i] <= 0:
                    self._die(i, "starve")
                elif a["health"][i] <= 0:
                    self._die(i, "toxin")
                elif old_death[pos]:
                    self._die(i, "age")
        # A budget limit gates births; it never silently deletes live matter.
        alive = np.flatnonzero(a["alive"])
        free = iter(np.flatnonzero(~a["alive"] & ~a["is_player"]))
        room = max(0, self.active_limit - len(alive))
        fertile = alive[(a["energy"][alive] > 75 * self.cfg.base_metab)
                         & (a["age_ticks"][alive] >= self.decide_period)]
        for i in fertile:
            if room <= 0:
                break
            if self.rng.random() >= 0.012 * genetics.trait(a["genome"][i], G_FECUND):
                continue
            child = int(next(free))
            mates = [j for j in occupants.get(self._cell(i), ()) if j != i and a["alive"][j]]
            mate = mates[0] if mates else None
            if genetics.reproduce(a, int(i), mate, child, self.rng, self.tick, self.cfg):
                self.energy_heat += genetics.BIRTH_COST * self.cfg.base_metab
                self.births += 1
                self._window_births += 1
                room -= 1
                self._event("birth", child, dict(parent=int(a["id"][i])))
        self._knowledge(deciders, occupants)
        if self.player is not None and not a["alive"][self.player]:
            self.succeed_player()
        if self.tick % self.metric_every == 0:
            self._snapshot()
        self._budget_elapsed += time.perf_counter() - started
        self._budget_ticks += 1
        if self.tick % 50 == 0:
            self.last_tps = self._budget_ticks / max(self._budget_elapsed, 1e-12)
            if getattr(self.cfg, "auto_budget", False):
                self.regulate(float(getattr(self.cfg, "target_tps", 5)))
            self._budget_elapsed = 0
            self._budget_ticks = 0

    def _chemical_energy_local_ecology(self):
        result = float(np.sum(self.eco.bio.astype(np.float64) * np.array(
            [self.chem.exergy_value(int(c)) for c in self.eco.bio_cids])))
        for cid in np.unique(self.eco.waste_cid):
            if cid >= 0:
                result += self.chem.exergy_value(int(cid)) * float(
                    self.eco.waste_qty[self.eco.waste_cid == cid].sum(dtype=np.float64))
        return result

    def _snapshot(self):
        summary = dict(births=self._window_births, deaths_total=self._window_deaths,
                       deaths_violence=self._window_violent, energy_in_total=self.eco.energy_in_total,
                       energy_out_total=self.energy_heat)
        row = self.metrics.snapshot(self.tick, self.a, self.eco, self.chem, self.trades_window, summary)
        # Metrics uses signed formation energy and excludes biomass energy;
        # expose the simulation's explicit exergy ledger in its energy columns.
        ledger = self.ledger()
        row["energy_total"] = ledger["energy_stored"]
        row["energy_balance_err"] = ledger["energy_balance_err"]
        self.metrics.history[-1].update(row)
        self._window_births = self._window_deaths = self._window_violent = 0
        self.trades_window.clear()
        return row

    def regulate(self, target_tps):
        if not np.isfinite(target_tps) or target_tps <= 0:
            raise ValueError("target_tps must be positive")
        ratio = self.last_tps / target_tps if self.last_tps else 1
        self.active_limit = int(np.clip(round(self.active_limit * np.clip(ratio, 0.8, 1.1)),
                                        1, self.cfg.max_agents))
        return self.active_limit

    def add_player(self):
        if self.player is not None and self.a["alive"][self.player]:
            return self.player
        free = np.flatnonzero(~self.a["alive"])
        if not free.size:
            raise ValueError("no free agent slot for player")
        i = int(free[0])
        new_id = int(self.a["id"].max()) + 1
        for key in AGENT_FIELDS:
            self.a[key][i] = 0
        for key in ("inv_cid", "parent", "attacked_by", "m_src"):
            self.a[key][i] = -1
        self.a["alive"][i] = self.a["is_player"][i] = True
        self.a["id"][i] = new_id
        self.a["born"][i] = self.tick
        self.a["health"][i] = 1
        self.a["energy"][i] = 40 * self.cfg.base_metab
        self._energy_boundary += float(self.a["energy"][i])
        self.a["genome"][i] = self.rng.triangular(16, 128, 240, N_GENES).astype(np.uint8)
        self.a["x"][i] = self.rng.integers(self.cfg.width)
        self.a["y"][i] = self.rng.integers(self.cfg.height)
        self.a["l2_b"][i, P_ENERGY_YIELD] = 1
        self.a["wealth_peak"][i] = self.a["energy"][i]
        self.player = i
        self._event("player_join", i)
        return i

    def set_player_action(self, action_dict):
        d = dict(action_dict)
        act = d.get("act", A_REST)
        if not isinstance(act, (int, np.integer)) or not 0 <= act < N_ACTIONS:
            raise ValueError("unknown action")
        d["act"] = int(act)
        self._player_action = d

    def _condition(self, i, condition):
        for key, value in condition.items():
            if key == "energy_lt":
                match = self.a["energy"][i] < value
            elif key == "energy_gt":
                match = self.a["energy"][i] > value
            elif key == "health_lt":
                match = self.a["health"][i] < value
            elif key == "age_gt":
                match = self.a["age_ticks"][i] > value
            else:
                return False
            if not match:
                return False
        return True

    def succeed_player(self):
        if self.player is None:
            return self.add_player()
        if self.a["alive"][self.player] and self.a["is_player"][self.player]:
            return self.player
        old = self.player
        lineage = self._player_dead or (int(self.a["id"][old]), int(self.a["x"][old]),
                                       int(self.a["y"][old]), genetics.trait(self.a["genome"][old], G_PERCEPT))
        parent, x, y, radius = lineage
        self.a["is_player"][:] = False
        alive = np.flatnonzero(self.a["alive"])
        children = alive[(self.a["parent"][alive] == parent)
                         & (np.abs(self.a["x"][alive].astype(int) - x)
                            + np.abs(self.a["y"][alive].astype(int) - y) <= radius)]
        if len(children):
            i = int(children[np.argmax(self.a["energy"][children])])
            self.player = i
            self.a["is_player"][i] = True
        else:
            self.player = None
            i = self.add_player()
            self.a["energy"][i] = genetics.CHILD_ENDOWMENT * self.cfg.base_metab
            self._energy_boundary -= (40 - genetics.CHILD_ENDOWMENT) * self.cfg.base_metab
            self.a["parent"][i] = parent
            self.a["x"][i], self.a["y"][i] = x, y
            self.births += 1
            self._window_births += 1
            self._event("birth", i, dict(parent=parent, succession=True))
        self._player_dead = None
        self._event("player_succession", i, dict(parent=parent))
        return i

    def player_view(self):
        if self.player is None:
            return {}
        i, a = self.player, self.a
        x, y = int(a["x"][i]), int(a["y"][i])
        radius = genetics.trait(a["genome"][i], G_PERCEPT)
        visible = set()
        for cy in range(max(0, y - radius), min(self.cfg.height, y + radius + 1)):
            for cx in range(max(0, x - radius), min(self.cfg.width, x + radius + 1)):
                if abs(cx - x) + abs(cy - y) <= radius:
                    visible.add(cy * self.cfg.width + cx)
        kinds = ["empty", "episode", "class", "prop", "place", "trust", "danger", "price", "recipe"]
        slots = []
        for s in np.flatnonzero(a["m_kind"][i] != K_EMPTY):
            kind, subject = int(a["m_kind"][i, s]), int(a["m_subj"][i, s])
            if kind == K_PLACE and subject not in visible:
                continue
            age = max(0, self.tick - int(a["m_stamp"][i, s]))
            slots.append(dict(kind=kinds[kind], subject=("cell %d,%d" % (subject % self.cfg.width, subject // self.cfg.width)
                              if kind == K_PLACE else "subject %d" % subject), value=a["m_val"][i, s].tolist(),
                              conf_eff=float(a["m_conf"][i, s]) * float(np.exp(-0.002 * age)),
                              age_ticks=age, src=int(a["m_src"][i, s]), hops=int(a["m_hops"][i, s])))
        local = []
        for cell in sorted(visible):
            cy, cx = divmod(cell, self.cfg.width)
            seen = np.flatnonzero(a["alive"] & (a["x"] == cx) & (a["y"] == cy))
            local.append(dict(cell=cell, x=cx, y=cy, stock=self.eco.stock[cell].tolist(),
                              bio=self.eco.bio[cell].tolist(), waste={int(c): float(q) for c, q in
                              zip(self.eco.waste_cid[cell], self.eco.waste_qty[cell]) if c >= 0 and q > 0},
                              agents=[dict(id=int(a["id"][j]), strength=round(genetics.trait(a["genome"][j], G_STRENGTH), 1))
                                      for j in seen if j != i]))
        return dict(tick=self.tick, id=int(a["id"][i]), alive=bool(a["alive"][i]), x=x, y=y,
                    energy=float(a["energy"][i]), health=float(a["health"][i]), age=int(a["age_ticks"][i]),
                    inv=inv.contents(a, i), traits={name: genetics.trait(a["genome"][i], g) for g, name in enumerate(GENE_NAMES)},
                    knowledge=slots, cells=local, messages=[m.copy() for m in self.messages[-20:]])

    def save(self, path):
        """Trusted local checkpoints only: state includes a Python pickle."""
        state = {k: v for k, v in self.__dict__.items() if k not in ("a", "market", "_properties")}
        state["_market_state"] = {k: v for k, v in self.market.__dict__.items() if k != "know"}
        payload = np.frombuffer(pickle.dumps(state, protocol=pickle.HIGHEST_PROTOCOL), dtype=np.uint8)
        with Path(path).open("wb") as stream:
            np.savez_compressed(stream, state=payload, **{"a_" + k: v for k, v in self.a.items()})

    @classmethod
    def load(cls, path):
        with np.load(path, allow_pickle=False) as saved:
            obj = cls.__new__(cls)
            obj.__dict__.update(pickle.loads(saved["state"].tobytes()))
            obj.a = {key: saved["a_" + key].copy() for key in AGENT_FIELDS}
        obj.market = Market(obj.chem, knowledge, obj.rng, obj.cfg.width)
        obj.market.__dict__.update(obj.__dict__.pop("_market_state"))
        obj._properties = _Properties(obj.chem)
        obj._budget_elapsed = 0.0
        obj._budget_ticks = 0
        return obj
