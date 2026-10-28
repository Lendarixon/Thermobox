"""Optional local matter -> mineral stock -> Liebig regrowth feedback.

The dissolved reservoir IS eco.stock, not a second uncounted mineral pool.
Its reservoir property reports element masses; ecology stores atom quantities.
All compounds use the same graph/stability weathering law. There are no recipes,
land types, food multipliers, privileged chemistry observations or yield oracles.

Attach with enable_soil(sim), explicitly from a script. No WorldConfig change.
"""
from __future__ import annotations

import copy
import numpy as np

from .layers import Layer
from .contracts import (A_STORE, A_INVEST, A_REST, K_PROP, K_PLACE, K_CLASS,
                        P_STABILITY, P_ENERGY_YIELD, P_NUTRITION,
                        G_LEARN, G_TIMEPREF, G_MEMCAP)
from . import inventory as inv, knowledge


class SoilLayer(Layer):
    name = "soil"

    def __init__(self, sim, learning_delay=12, credit_horizon=192,
                 exploration=.025, application_cost=1.0):
        super().__init__(sim)
        if (learning_delay < 0 or credit_horizon <= learning_delay or
                not 0 <= exploration <= 1 or application_cost <= 0):
            raise ValueError("invalid soil parameters")
        self.learning_delay = int(learning_delay)
        self.credit_horizon = int(credit_horizon)
        self.exploration = float(exploration)
        self.application_cost = float(application_cost)
        self.applied = np.zeros(sim.eco.n_cells, dtype=np.float64)
        self.harvested = np.zeros_like(self.applied)
        self.mineralized = np.zeros_like(self.applied)
        self.pending = {}  # (unique agent id, cell) -> experienced application
        self.harvest_memory = {}  # same key -> (noisy observed yield, stamp)
        self.appliers = set()
        self.seen_agents = set()
        self.applications = self.learning_updates = self.expired = 0
        self.application_log = []
        self.harvest_log = []
        self._temperature = None
        self._install_observer()

    def _install_observer(self):
        if not hasattr(self.sim.eco, '_soil_harvests'):
            self.sim.eco._soil_harvests = []
        self.sim.eco._soil_actor = -1

    @property
    def reservoir(self):
        """Dissolved element masses [cell, element], counted by Ecology only."""
        return self.sim.eco.stock.astype(np.float64) * self.sim.chem.elem_mass

    def mass_total(self):
        # No separately owned matter: stock, waste and MatterLayer own it all.
        return 0.0

    def on_init(self):
        self._install_observer()

    def before_step(self):
        sim, eco = self.sim, self.sim.eco
        self._temperature = sim.cell_temperature(np.arange(eco.n_cells))
        if self._temperature is None:
            eco.__dict__.pop('_soil_temperature', None)
        else:
            eco._soil_temperature = np.asarray(self._temperature, dtype=np.float64)
        eco._soil_harvests.clear()
        eco._soil_actor = -1
        # MatterLayer's store and ecology waste share the same mineralisation
        # law. Taking its ACTUAL float32 difference avoids hidden mass loss.
        for layer in sim.layers:
            if layer is self or not hasattr(layer, 'cm_cid'):
                continue
            for cid in np.unique(layer.cm_cid):
                if cid < 0:
                    continue
                mask = layer.cm_cid == cid
                before = np.where(mask, layer.cm_qty, 0).astype(np.float64)
                retention = eco.weathering_retention(int(cid), self._temperature)
                retention = np.broadcast_to(np.asarray(retention).reshape(-1, 1), mask.shape)
                layer.cm_qty[mask] *= retention[mask]
                lost = (before - np.where(mask, layer.cm_qty, 0)).sum(axis=1)
                counts = np.bincount(sim.chem.graph(int(cid))[0], minlength=eco.n_elements)
                eco.stock += (lost[:, None] * counts).astype(np.float32)
                self.mineralized += lost * sim.chem.mass(int(cid))
                heat = lost * sim.chem.exergy_value(int(cid))
                sim.energy_heat += float(heat.sum())
                if np.any(heat):
                    sim.heat_sink(np.arange(eco.n_cells), heat)

    def harvest_multiplier(self, idx):
        # Sim calls this immediately before resolving each harvest. Queueing
        # outcomes in Ecology avoids wrapping any Sim method or pickle closure.
        if len(idx) == 1:
            self.sim.eco._soil_actor = int(idx[0])
        return np.ones(len(idx), dtype=np.float32)

    def believed_properties(self, i, cid):
        """Personal L2 predictions plus K_PROP observations; never world truth."""
        sim, a = self.sim, self.sim.a
        props = knowledge.l2_predict(a, i, sim.chem.features(cid)).astype(np.float64)
        slots = knowledge._matching(a, i, K_PROP, cid)
        for slot in slots:
            prop = int(a['m_val'][i, slot, 0])
            if 0 <= prop < len(props):
                confidence = float(knowledge._effective(a, i, np.array([slot]), sim.tick)[0])
                props[prop] = ((1 - confidence) * props[prop]
                               + confidence * float(a['m_val'][i, slot, 1]))
        return np.maximum(0, props)

    def _benefit(self, i, cid):
        # Negative subjects reserve a context namespace, not a new fact kind.
        found, value, conf = knowledge.mem_read(self.sim.a, i, K_CLASS,
                                               -1 - cid, self.sim.tick)
        return float(value[1]) * conf if found and int(round(value[0])) == A_STORE else 0.0

    def expected_gain(self, i, cid, qty):
        """Discount delayed experienced gain against predicted item/time value."""
        sim, a = self.sim, self.sim.a
        props = self.believed_properties(i, cid)
        found, place, confidence = knowledge.mem_read(a, i, K_PLACE,
                                                     sim._cell(i), sim.tick)
        richness = max(0., float(place[1]) * confidence) if found else 0.
        patience = 1 - float(a['genome'][i, G_TIMEPREF]) / 255
        # Stability prediction determines the believed wait, not actual decay.
        wait = self.learning_delay * (1 + float(props[P_STABILITY]))
        discount = np.exp(-wait / (8 + self.credit_horizon * patience))
        experienced = self._benefit(i, cid) * qty
        keep = qty * (float(props[P_ENERGY_YIELD]) + .25 * float(props[P_NUTRITION]))
        # Poor remembered returns increase the relative value of improvement.
        return discount * experienced / (1 + .1 * richness) - keep - self.application_cost

    def apply(self, i, cid, qty):
        """Move held matter into this agent's current cell, paying time energy.

        Public helper also used by the forced control. No remote-cell argument.
        """
        sim, a = self.sim, self.sim.a
        i = sim.eco._index(i, len(a['alive']), 'agent')
        cid = sim.eco._index(cid, sim.chem.n_compounds, 'compound')
        qty = sim.eco._amount(qty)
        cost = self.application_cost * sim.cfg.base_metab
        if not a['alive'][i] or a['energy'][i] < cost or qty == 0:
            return 0.0
        cell, aid = sim._cell(i), int(a['id'][i])
        if (aid, cell) in self.pending or inv.total_qty(a, i, cid) <= 0:
            return 0.0
        found, place, confidence = knowledge.mem_read(a, i, K_PLACE, cell, sim.tick)
        baseline = self.harvest_memory.get((aid, cell),
            (max(0., min(8., float(place[1]) * confidence)) if found else 0., sim.tick))[0]
        before = inv.total_qty(a, i, cid)
        inv.remove(a, i, cid, min(qty, before))
        removed = before - inv.total_qty(a, i, cid)
        if removed <= 0:
            return 0.0
        sim.exchange_audit.discard(aid, cid, removed)
        sim._emit(cell, cid, removed)
        sim._pay(i, cost)
        self.pending[aid, cell] = dict(cid=cid, qty=removed, baseline=baseline,
            tick=sim.tick, expected=self._benefit(i, cid) * removed)
        self.applied[cell] += removed * sim.chem.mass(cid)
        self.appliers.add(aid)
        self.applications += 1
        self.application_log.append((sim.tick, aid, cell, cid, removed))
        return removed

    def _learn(self, i, record, observed_gain):
        sim, a = self.sim, self.sim.a
        cid = record['cid']
        prior = self._benefit(i, cid)
        target = np.clip(observed_gain / max(.01, record['qty']), -32, 32)
        surprise = abs(observed_gain - record['expected'])
        rate = (.12 + .25 * float(a['genome'][i, G_LEARN]) / 255)
        rate *= .5 + surprise / (1 + surprise)
        estimate = prior + min(.8, rate) * (target - prior)
        attention = .5 + .5 * float(a['genome'][i, G_MEMCAP]) / 255
        knowledge.mem_write(a, i, K_CLASS, -1 - cid,
            (A_STORE, estimate, 0), .8 * attention, sim.tick, src=int(a['id'][i]))
        self.learning_updates += 1

    def observe_harvest(self, i, cell, kind, taken, requested):
        """Only a noisy experienced harvest enters preferences and K_PLACE."""
        sim, a = self.sim, self.sim.a
        self.harvested[cell] += taken
        self.harvest_log.append((sim.tick, cell, taken))
        if i < 0 or not a['alive'][i]:
            return
        aid = int(a['id'][i])
        attention = .5 + .5 * float(a['genome'][i, G_MEMCAP]) / 255
        observed = max(0., taken * sim.rng.lognormal(-.005, .1))
        knowledge.mem_write(a, i, K_PLACE, cell, (-1-kind, observed, 0),
                            .8, sim.tick, src=aid, attn=attention)
        record = self.pending.get((aid, cell))
        if record is not None and sim.tick - record['tick'] >= self.learning_delay:
            self._learn(i, record, observed - record['baseline'])
            del self.pending[aid, cell]
        self.harvest_memory[aid, cell] = (observed, sim.tick)

    def after_step(self):
        sim, a = self.sim, self.sim.a
        for event in sim.eco._soil_harvests:
            self.observe_harvest(*event)
        sim.eco._soil_harvests.clear()
        alive = np.flatnonzero(a['alive'])
        self.seen_agents.update(a['id'][alive].tolist())
        by_id = {int(a['id'][i]): int(i) for i in alive}
        for key, record in list(self.pending.items()):
            if key[0] not in by_id:
                del self.pending[key]
            elif sim.tick - record['tick'] > self.credit_horizon:
                # An investment with no experienced return loses support too.
                self._learn(by_id[key[0]], record, 0.)
                self.expired += 1
                del self.pending[key]
        if sim.tick % 64 == 0:
            self.harvest_memory = {k: v for k, v in self.harvest_memory.items()
                if k[0] in by_id and sim.tick - v[1] <= self.credit_horizon}
        # The same independent, belief-scored local affordance as MatterLayer.
        # Restrict to an actual decision turn and an available store/study/rest
        # action; never reuse last_action on each of the intervening ticks.
        eligible = alive[((sim.tick + a['id'][alive]) % sim.decide_period == 0)
            & ~a['is_player'][alive]
            & np.isin(a['last_action'][alive], (A_STORE, A_INVEST, A_REST))]
        for i in eligible:
            if (int(a['id'][i]), sim._cell(int(i))) in self.pending:
                continue
            cargo = inv.contents(a, int(i))
            if not cargo:
                continue
            options = [(self.expected_gain(int(i), cid, min(2., qty)), cid, min(2., qty))
                       for cid, qty in cargo.items() if qty > .01]
            if not options:
                continue
            gain, cid, qty = max(options)
            # Paid ignorance/exploration, independent of any true composition
            # or yield ranking. Positive learned returns can drive exploitation.
            explore = sim.rng.random() < self.exploration
            if gain > 0 or explore:
                self.apply(int(i), cid, qty)

    def metrics(self):
        return dict(soil_applications=self.applications,
            soil_applier_share=len(self.appliers) / max(1, len(self.seen_agents)),
            soil_appliers=len(self.appliers), soil_learning_updates=self.learning_updates,
            soil_expired=self.expired, soil_applied_mass=float(self.applied.sum()),
            soil_harvest=float(self.harvested.sum()),
            soil_reservoir_mass=float(self.reservoir.sum()))

    def state_dict(self):
        return copy.deepcopy({key: value for key, value in self.__dict__.items()
                              if key not in ('sim', '_temperature')})

    def load_state_dict(self, state):
        self.__dict__.update(copy.deepcopy(state))
        self._install_observer()


def enable_soil(sim, **kwargs):
    """Script-owned opt-in; idempotent and compatible with Sim checkpoints."""
    for layer in sim.layers:
        if isinstance(layer, SoilLayer):
            return layer
    layer = SoilLayer(sim, **kwargs)
    sim.layers.append(layer)
    layer.on_init()
    return layer
