"""MatterPool layer: the world as parcels of real compounds, with fire.

Owner requirement: "soil" is a convention. The planet is stored as actual
constituent matter: huge lumps of interned compounds. An agent can split off
a small piece (take) and interact with it; lumps nobody touches stay as big
lumps (no per-gram objects). Optimisation by merging: lumps with the same cid
in one cell are one slot (lazy coalescing); when the fixed table is full, the
smallest lump is moved into a neighbouring cell holding the same cid, or --
if no neighbour holds it -- dissolved into ecology.stock (its actual atoms),
conserving mass. Agent trash, corpses (via the shared waste store) and
spoiled food enter the same table through a scavenging flow.

Ecology bridge (minimal, additive only): ecology.stock is the bioavailable
fraction, released ONLY by weathering/dissolution of lumps via the existing
shared law Ecology.weathering_retention (Arrhenius in T_cell). Mass is never
created. ecology.py is untouched.

Fire is emergent, no recipe: an ambient atmosphere is modelled as an
infinite-reservoir oxidiser compound (a ready combination, never free atoms).
Cells hotter than both the ignition floor and a candidate reaction's barrier
burn lump fuel + atmospheric oxidiser via chem.react at T_cell. Reaction heat
raises T_cell; ash stays as lumps; gases leave to the atmosphere. Atmospheric
mass entering/leaving is tracked per element (atm_atoms) and counted in
mass_total(), so the sim ledger stays closed. Heat diffuses to neighbours and
is lost toward ambient; agents in hot cells take health damage.

Agent affordance (no scripts): heat(cell, energy) pays energy to raise T_cell
(friction/spark); take/put move pieces through the same belief-and-surprise
learning pattern as world_soil (noisy memory beliefs, K_CLASS benefit learned
from experienced outcomes). Nothing hard-codes "make fire".

Attach with enable_pool(sim); default OFF, WorldConfig unchanged.
"""

from __future__ import annotations

import numpy as np

from .contracts import (
    PROP_DIM,
    P_STABILITY,
    P_ENERGY_YIELD,
    P_NUTRITION,
    P_DENSITY,
    K_PROP,
    K_CLASS,
    K_PLACE,
    A_STORE,
    A_REST,
    A_REACT,
    A_EXPLORE,
    A_INVEST,
)
from .layers import Layer
from . import inventory as inv, knowledge
from .physics.thermo import arrhenius

#: ambient reference temperature (reduced units, same convention as physics)
T_AMBIENT = 1.0


class PoolLayer(Layer):
    name = "pool"

    def __init__(self, sim, K=8, ignition_T=1.6, tolerable_T=2.0,
                 heat_cap=6.0, cooling_rate=0.05, diffusion_rate=0.10,
                 exploration=0.03, heat_cost=3.0, burn_cap=2.0,
                 ox_per_tick=3.0):
        super().__init__(sim)
        if int(K) < 2:
            raise ValueError("K must be >= 2")
        for v in (ignition_T, tolerable_T, heat_cap, heat_cost, burn_cap,
                  ox_per_tick):
            if not np.isfinite(v) or v <= 0:
                raise ValueError("pool parameters must be finite and positive")
        if not 0 <= exploration <= 1 or not 0 <= cooling_rate <= 1 \
                or not 0 <= diffusion_rate <= 1:
            raise ValueError("invalid pool rate parameters")
        self.K = int(K)
        self.ignition_T = float(ignition_T)
        self.tolerable_T = float(tolerable_T)
        self.heat_cap = float(heat_cap)
        self.cooling_rate = float(cooling_rate)
        self.diffusion_rate = float(diffusion_rate)
        self.exploration = float(exploration)
        self.heat_cost = float(heat_cost)
        self.burn_cap = float(burn_cap)
        self.ox_per_tick = float(ox_per_tick)
        self.C = int(sim.cfg.width * sim.cfg.height)
        self.pool_cid = np.full((self.C, self.K), -1, dtype=np.int32)
        self.pool_qty = np.zeros((self.C, self.K), dtype=np.float32)
        self.T_cell = np.full(self.C, T_AMBIENT, dtype=np.float64)
        self._atm_atoms = np.zeros(sim.cfg.n_elements, dtype=np.float64)
        self._seeded = False
        self.ox_cid = -1
        self.fire_rxns = {}          # fuel cid -> Reaction (exothermic, uses ox)
        self.fire_events = 0
        self._ignited = set()
        self.burned_mass = 0.0
        self.merged_mass = 0.0
        self.mineralized_mass = 0.0
        self.heats = 0
        self.ignitions = 0
        self.trash_seen = 0
        self.learning_updates = 0
        self._burned_mark = np.zeros(self.C, dtype=np.float64)
        self.pending = {}            # (agent id, cell) -> heat record
        self.expired = 0
        self.credit_horizon = 192
        self.rng = np.random.default_rng(int(sim.cfg.seed) + 99991)
        self._atom_cache = {}
        self._heat_probe_cache = None

    # --- setup ------------------------------------------------------
    def on_init(self):
        expected = int(self.sim.cfg.width * self.sim.cfg.height)
        if self.pool_cid.shape[0] != expected:
            self.C = expected
            self.pool_cid = np.full((self.C, self.K), -1, dtype=np.int32)
            self.pool_qty = np.zeros((self.C, self.K), dtype=np.float32)
            self.T_cell = np.full(self.C, T_AMBIENT, dtype=np.float64)
            self._burned_mark = np.zeros(self.C, dtype=np.float64)
            self._seeded = False
        if not self._seeded:
            self._seed_planet()
            self._find_fire_reactions()
            self._seeded = True

    def _seed_planet(self):
        """Seed each cell with a few lumps of interned COMPOUNDS (minerals /
        rock built from the element table), never free atoms. Choice follows
        element rarity, deterministic from seed."""
        chem, eco = self.sim.chem, self.sim.eco
        r = np.random.default_rng(int(self.sim.cfg.seed) + 777)
        rarity = np.asarray(chem.elem_rarity, dtype=np.float64)
        p = rarity / rarity.sum()
        E = chem.n_elements
        # ambient oxidiser: ready combination (dimer of commonest element)
        ox_e = int(np.argmax(rarity))
        self.ox_cid = chem.intern((ox_e, ox_e), ((0, 1, 1),))
        val = chem.elem_valence
        for cell in range(self.C):
            n = 2 + int(r.random() < 0.5)
            for _ in range(n):
                e1 = int(r.choice(E, p=p))
                e2 = int(r.choice(E, p=p))
                try:
                    if r.random() < 0.3 and val[e1] >= 2 and val[e2] >= 1:
                        cid = chem.intern((e1, e2, e1),
                                          ((0, 1, 1), (1, 2, 1)))
                    else:
                        cid = chem.intern((e1, e2), ((0, 1, 1),))
                except ValueError:
                    cid = chem.intern((e1, e1), ((0, 1, 1),))
                assert cid >= E, "seeded matter must be compounds, not atoms"
                qty = float(8.0 + 24.0 * r.random())
                self._raw_put(cell, cid, qty)

    def _raw_put(self, cell, cid, qty):
        """Direct insert used only at seeding time (table known to be empty)."""
        for s in range(self.K):
            if self.pool_cid[cell, s] == cid:
                self.pool_qty[cell, s] += np.float32(qty)
                return
        for s in range(self.K):
            if self.pool_cid[cell, s] < 0:
                self.pool_cid[cell, s] = cid
                self.pool_qty[cell, s] = np.float32(qty)
                return

    def _find_fire_reactions(self, trials=400):
        """Discover exothermic fuel+oxidiser reactions among seeded lumps.

        Uses a private Generator so the sim RNG stream is untouched. No
        recipe is hard-coded: whatever candidate_reactions yields that is
        exothermic and consumes a lump plus the oxidiser qualifies."""
        chem = self.sim.chem
        search_rng = np.random.default_rng(int(self.sim.cfg.seed) + 31337)
        cids = sorted({int(c) for c in np.unique(self.pool_cid) if c >= 0}
                      | {int(self.ox_cid)})
        for _ in range(trials):
            try:
                cands = chem.candidate_reactions(cids, search_rng)
            except Exception:
                continue
            for rxn in cands:
                if self.ox_cid not in rxn.consumes or rxn.dG >= -0.05:
                    continue
                fuels = [c for c in rxn.consumes if c != self.ox_cid
                         and c in cids and c >= chem.n_elements]
                if not fuels:
                    continue
                for f in fuels:
                    if f not in self.fire_rxns or \
                            rxn.dG < self.fire_rxns[f].dG:
                        self.fire_rxns[f] = rxn
            if len(self.fire_rxns) >= 8:
                break

    # --- atom bookkeeping --------------------------------------------
    def _counts(self, cid):
        cid = int(cid)
        hit = self._atom_cache.get(cid)
        if hit is None:
            hit = np.bincount(self.sim.chem.graph(cid)[0],
                              minlength=self.sim.cfg.n_elements)
            if len(self._atom_cache) > 4096:
                self._atom_cache.clear()
            self._atom_cache[cid] = hit
        return hit

    # --- split / merge -------------------------------------------------
    def take(self, cell, cid, qty):
        """Split up to qty off the cell's lump of cid. Never more than
        exists, never teleport (cell-local only). Returns qty taken."""
        cell, cid, qty = int(cell), int(cid), float(qty)
        if not 0 <= cell < self.C or qty <= 0:
            return 0.0
        for s in range(self.K):
            if self.pool_cid[cell, s] == cid:
                cur = float(self.pool_qty[cell, s])
                got = min(qty, cur)
                rem = cur - got
                if rem <= 1e-9:
                    self.pool_qty[cell, s] = 0.0
                    self.pool_cid[cell, s] = -1
                else:
                    self.pool_qty[cell, s] = np.float32(rem)
                return got
        return 0.0

    def put(self, cell, cid, qty):
        """Merge qty of cid into the cell's lump table (lazy coalescing).
        When slots are full, move the smallest lump into a neighbouring cell
        holding the same cid, else dissolve it into ecology.stock (its actual
        atoms). Mass is conserved; moved/dissolved mass reported in metrics.
        Returns qty merged."""
        cell, cid, qty = int(cell), int(cid), float(qty)
        if not 0 <= cell < self.C or qty <= 0:
            return 0.0
        for s in range(self.K):
            if self.pool_cid[cell, s] == cid:
                self.pool_qty[cell, s] += np.float32(qty)
                return qty
        for s in range(self.K):
            if self.pool_cid[cell, s] < 0 or self.pool_qty[cell, s] <= 0:
                self.pool_cid[cell, s] = cid
                self.pool_qty[cell, s] = np.float32(qty)
                return qty
        # table full: evict the smallest lump
        victim = int(np.argmin(np.where(self.pool_cid[cell] >= 0,
                                        self.pool_qty[cell], np.inf)))
        vcid = int(self.pool_cid[cell, victim])
        vqty = float(self.pool_qty[cell, victim])
        vmass = vqty * self.sim.chem.mass(vcid)
        moved = False
        for nb in self.sim.eco.neighbors[cell]:
            for s in range(self.K):
                if self.pool_cid[nb, s] == vcid:
                    self.pool_qty[nb, s] += np.float32(vqty)
                    moved = True
                    break
            if moved:
                break
        if not moved:
            counts = self._counts(vcid)
            self.sim.eco.stock[cell] += (counts * vqty).astype(np.float32)
            self.mineralized_mass += vmass
        self.merged_mass += vmass
        self.pool_cid[cell, victim] = cid
        self.pool_qty[cell, victim] = np.float32(qty)
        return qty

    def lump_stability(self, cid):
        """Compound stability for durable-structure reads (buildings are
        lumps with durable structure; see POOL_NOTES.md)."""
        try:
            return float(self.sim.chem.properties(int(cid))[P_STABILITY])
        except Exception:
            return 0.0

    # --- agent affordances ----------------------------------------------
    def heat(self, i, energy):
        """Agent friction/spark: pay personal energy, raise current cell T."""
        sim, a = self.sim, self.sim.a
        i = int(i)
        energy = float(energy)
        if not np.isfinite(energy) or energy <= 0 or not a["alive"][i]:
            return 0.0
        if float(a["energy"][i]) < energy:
            return 0.0
        cell = int(a["y"][i]) * int(sim.cfg.width) + int(a["x"][i])
        paid = sim._pay(i, energy)
        self.T_cell[cell] += paid / self.heat_cap
        self.heats += 1
        aid = int(a["id"][i])
        if (aid, cell) not in self.pending:
            self.pending[aid, cell] = dict(tick=sim.tick,
                                           burned=self._burned_mark[cell],
                                           expected=0.0)
        return paid

    def agent_take(self, i, cid, qty):
        """Agent splits a piece off its current cell's lump into inventory."""
        sim, a = self.sim, self.sim.a
        i = int(i)
        cell = int(a["y"][i]) * int(sim.cfg.width) + int(a["x"][i])
        got = self.take(cell, cid, qty)
        if got <= 0:
            return 0.0
        stored = inv.add(a, i, int(cid), got)
        if stored < got:  # inventory full: remainder stays in the lump
            self.put(cell, int(cid), got - stored)
        return stored

    def agent_put(self, i, cid, qty):
        """Agent drops carried matter into its current cell's lump table."""
        sim, a = self.sim, self.sim.a
        i = int(i)
        removed = inv.remove(a, i, int(cid), float(qty))
        if removed <= 0:
            return 0.0
        cell = int(a["y"][i]) * int(sim.cfg.width) + int(a["x"][i])
        sim.exchange_audit.discard(int(a["id"][i]), int(cid), removed)
        return self.put(cell, int(cid), removed)

    def believed_properties(self, i, cid):
        """Noisy personal belief: L2 prediction + K_PROP memory, never truth."""
        sim, a = self.sim, self.sim.a
        cid = int(cid)
        props = knowledge.l2_predict(a, i, sim.chem.features(cid)).astype(
            np.float64)
        slots = knowledge._matching(a, i, K_PROP, cid)
        for slot in slots:
            prop = int(a["m_val"][i, slot, 0])
            if 0 <= prop < len(props):
                conf = float(knowledge._effective(a, i, np.array([slot]),
                                                  sim.tick)[0])
                props[prop] = ((1 - conf) * props[prop]
                               + conf * float(a["m_val"][i, slot, 1]))
        noise = sim.rng.normal(0.0, 0.05, size=len(props))
        return np.maximum(0.0, props + noise)

    def _benefit(self, i, cid):
        found, value, conf = knowledge.mem_read(self.sim.a, i, K_CLASS,
                                                -100000 - cid, self.sim.tick)
        return float(value[1]) * conf if found else 0.0

    def _learn(self, i, cid, observed_gain, qty):
        sim, a = self.sim, self.sim.a
        prior = self._benefit(i, cid)
        target = np.clip(observed_gain / max(0.01, qty), -32, 32)
        surprise = abs(observed_gain)
        rate = 0.12 + 0.25 * float(a["genome"][i, 4]) / 255.0
        rate *= 0.5 + surprise / (1 + surprise)
        estimate = prior + min(0.8, rate) * (target - prior)
        attn = 0.5 + 0.5 * float(a["genome"][i, 2]) / 255.0
        knowledge.mem_write(a, i, K_CLASS, -100000 - cid,
                            (A_STORE, estimate, 0), 0.8 * attn, sim.tick,
                            src=int(a["id"][i]))
        self.learning_updates += 1

    # --- fire ------------------------------------------------------------
    def _hot_cells(self):
        return np.flatnonzero(self.T_cell >= self.ignition_T)

    def _burn_cell(self, cell):
        """Try one exothermic fuel+oxidiser reaction in a hot cell at T_cell.
        Returns net heat added (>= 0)."""
        chem = self.sim.chem
        T = float(self.T_cell[cell])
        lump_cids = [int(c) for c in self.pool_cid[cell]
                     if c >= 0 and float(
                         self.pool_qty[cell, list(self.pool_cid[cell]).index(c)]
                     ) > 0]
        if not lump_cids:
            return 0.0
        for fuel in lump_cids:
            rxn = self.fire_rxns.get(fuel)
            if rxn is None or rxn.dG >= -0.05:
                continue
            if T < max(float(rxn.barrier), self.ignition_T):
                continue
            rate = arrhenius(float(rxn.barrier), T)
            if self.rng.random() > rate:
                continue
            avail = {}
            for c, q in rxn.consumes.items():
                if c == self.ox_cid:
                    avail[c] = self.ox_per_tick
                else:
                    avail[c] = sum(float(self.pool_qty[cell, s])
                                   for s in range(self.K)
                                   if self.pool_cid[cell, s] == c)
            try:
                extent = min(1.0, min(avail.get(c, 0) / q
                                      for c, q in rxn.consumes.items()))
            except ZeroDivisionError:
                continue
            extent = min(extent, self.burn_cap)
            if extent <= 1e-6:
                continue
            energy_in = float(rxn.barrier) * extent
            reactants = {c: avail[c] / extent for c in rxn.consumes}
            res = chem.react(reactants, rxn, energy_in / extent
                             if extent else 0.0)
            if not res.ok:
                continue
            # consume fuel lumps; oxidiser comes from the atmosphere
            for c, q in res.consumed.items():
                if c != self.ox_cid:
                    self.take(cell, c, q * extent)
                else:
                    self._atm_atoms = self._atm_atoms - self._counts(c) * (
                        q * extent)
            # products: small compounds leave as gas, rest become ash lumps
            for c, q in res.produced.items():
                atoms, _ = chem.graph(int(c))
                if len(atoms) <= 2:
                    self._atm_atoms = self._atm_atoms + self._counts(c) * (
                        q * extent)
                else:
                    self.put(cell, int(c), q * extent)
            heat = float(res.heat) * extent
            net = max(0.0, heat - energy_in)
            self.T_cell[cell] += net / self.heat_cap
            fuel_mass = sum(chem.mass(c) * q for c, q in res.consumed.items()
                            if c != self.ox_cid) * extent
            self.burned_mass += fuel_mass
            self._burned_mark[cell] += fuel_mass
            self.fire_events += 1
            if cell not in self._ignited:
                self._ignited.add(cell)
                self.ignitions += 1
            self.sim.energy_heat += net
            # T_cell above already holds the heat. Forward it to the sim
            # ONLY when another layer owns the temperature field (e.g.
            # physics); otherwise heat_sink would add it to T_cell twice.
            if self._other_owns_temperature():
                try:
                    self.sim.heat_sink(np.array([cell], dtype=np.int64),
                                       np.array([net], dtype=np.float64))
                except Exception:
                    pass
            return net
        return 0.0

    def _is_fuel_cell(self, cell):
        return any(self.fire_rxns.get(int(c)) is not None
                   for c in self.pool_cid[cell] if c >= 0)

    # --- hooks -------------------------------------------------------------
    def on_death(self, idx):
        # Corpses/inventory already enter eco waste via Sim._die; the
        # scavenging flow below moves them into lumps (trash goes in here).
        self.trash_seen += len(np.atleast_1d(np.asarray(idx)))

    def _other_owns_temperature(self):
        for layer in self.sim.layers:
            if layer is self:
                continue
            try:
                if layer.cell_temperature(np.array([0])) is not None:
                    return True
            except Exception:
                continue
        return False

    def heat_sink(self, cell_array, q_array):
        """External reaction heat warms our lumps -- unless another layer
        owns the temperature field (then it already accounts for it)."""
        if self._other_owns_temperature():
            return
        cells = np.atleast_1d(np.asarray(cell_array, dtype=np.int64))
        qs = np.atleast_1d(np.asarray(q_array, dtype=np.float64))
        for c, q in zip(cells, qs):
            if 0 <= int(c) < self.C:
                self.T_cell[int(c)] += float(q) / self.heat_cap

    def cell_temperature(self, cells):
        return np.asarray(
            self.T_cell[np.atleast_1d(np.asarray(cells, dtype=np.int64))],
            dtype=np.float32)

    def before_step(self):
        # weathering: lumps dissolve ONLY into their actual atoms in stock
        sim, eco = self.sim, self.sim.eco
        T = self.T_cell
        for cid in np.unique(self.pool_cid):
            if cid < 0:
                continue
            mask = self.pool_cid == cid
            before = np.where(mask, self.pool_qty, 0).astype(np.float64)
            try:
                retention = eco.weathering_retention(int(cid), T)
            except Exception:
                retention = eco.weathering_retention(int(cid))
            retention = np.broadcast_to(
                np.asarray(retention, dtype=np.float64).reshape(-1, 1),
                mask.shape)
            self.pool_qty[mask] *= retention[mask].astype(np.float32)
            lost = (before - np.where(mask, self.pool_qty, 0)).sum(axis=1)
            if float(np.abs(lost).sum()) <= 0:
                continue
            counts = self._counts(int(cid))
            eco.stock += (lost[:, None] * counts).astype(np.float32)
            self.mineralized_mass += float(
                (lost * sim.chem.mass(int(cid))).sum())
            heat = lost * sim.chem.exergy_value(int(cid))
            sim.energy_heat += float(heat.sum())
        # clear emptied slots
        empty = (self.pool_qty <= 1e-9) & (self.pool_cid >= 0)
        self.pool_cid[empty] = -1
        self.pool_qty[empty] = 0.0

    def after_step(self):
        sim, a = self.sim, self.sim.a
        # fire on hot cells
        for cell in self._hot_cells():
            self._burn_cell(int(cell))
        # heat diffusion + loss to sink
        w = int(sim.cfg.width)
        T2 = self.T_cell.copy()
        Tn = T2.reshape(int(sim.cfg.height), w)
        lap = np.zeros_like(Tn)
        lap[:, 1:] += Tn[:, :-1]
        lap[:, :-1] += Tn[:, 1:]
        lap[1:, :] += Tn[:-1, :]
        lap[:-1, :] += Tn[1:, :]
        deg = np.zeros_like(Tn)
        deg[:, 1:] += 1
        deg[:, :-1] += 1
        deg[1:, :] += 1
        deg[:-1, :] += 1
        mean_nb = np.divide(lap, np.maximum(deg, 1), out=Tn.copy(),
                            where=deg > 0)
        Tn += self.diffusion_rate * (mean_nb - Tn)
        Tn += self.cooling_rate * (T_AMBIENT - Tn)
        self.T_cell = Tn.ravel()
        # heat damage: ordinary hook, proportional to excess temperature
        alive = np.flatnonzero(a["alive"])
        if len(alive):
            cells = (a["y"][alive].astype(int) * w
                     + a["x"][alive].astype(int))
            excess = self.T_cell[cells] - self.tolerable_T
            hot = excess > 0
            if np.any(hot):
                rows = alive[hot]
                a["health"][rows] = np.maximum(
                    0.0, a["health"][rows] - 0.02 * excess[hot]).astype(
                        np.float32)
            # trash scavenging: strided cells absorb waste into lumps
            stride = np.arange(sim.tick % 4, self.C, 4)
            for cell in stride:
                for s in range(eco_slots(sim)):
                    c = int(sim.eco.waste_cid[cell, s])
                    q = float(sim.eco.waste_qty[cell, s])
                    if c < 0 or q <= 0.05:
                        continue
                    move = min(q, 1.0)
                    sim.eco.waste_qty[cell, s] = q - move
                    if sim.eco.waste_qty[cell, s] <= 0:
                        sim.eco.waste_cid[cell, s] = -1
                    self.put(int(cell), c, move)
            self._afford(alive)
        #_learning from experienced fire outcomes
        by_id = {int(a["id"][i]): int(i) for i in alive}
        for key, rec in list(self.pending.items()):
            aid, cell = key
            if aid not in by_id:
                del self.pending[key]
                continue
            i = by_id[aid]
            gained = self._burned_mark[cell] - rec["burned"]
            if gained > 0.01:
                fuel = next((int(c) for c in self.pool_cid[cell]
                             if c >= 0), self.ox_cid)
                self._learn(i, fuel, gained * 2.0, 1.0)
                del self.pending[key]
            elif sim.tick - rec["tick"] > self.credit_horizon:
                self._learn(i, self.ox_cid, 0.0, 1.0)
                self.expired += 1
                del self.pending[key]

    def _afford(self, alive):
        """Belief-scored local affordance on decision turns only."""
        sim, a = self.sim, self.sim.a
        elig = alive[((sim.tick + a["id"][alive]) % sim.decide_period == 0)
                     & ~a["is_player"][alive]
                     & np.isin(a["last_action"][alive],
                               (A_STORE, A_INVEST, A_REST, A_REACT,
                                A_EXPLORE))]
        for i in elig:
            i = int(i)
            cell = int(a["y"][i]) * int(sim.cfg.width) + int(a["x"][i])
            # take: split off believed-valuable pieces
            for s in range(self.K):
                cid = int(self.pool_cid[cell, s])
                qty = float(self.pool_qty[cell, s])
                if cid < 0 or qty <= 0:
                    continue
                b = self.believed_properties(i, cid)
                val = (float(b[P_ENERGY_YIELD]) * 2.0
                       + float(b[P_NUTRITION])) * min(qty, 8.0)
                cost = (0.25 * float(np.log1p(min(qty, 8.0)
                                              * float(b[P_DENSITY]))) + 0.4)
                if val > cost and float(a["energy"][i]) > 45:
                    self.agent_take(i, cid, min(qty, 8.0))
                    break
            # put: drop believed-low-value cargo
            cargo = inv.contents(a, i)
            for cid, qty in cargo.items():
                if qty <= 0.01:
                    continue
                b = self.believed_properties(i, cid)
                keep = qty * (float(b[P_ENERGY_YIELD])
                              + 0.25 * float(b[P_NUTRITION]))
                if keep < 0.5 and a["last_action"][i] in (A_STORE, A_REST):
                    self.agent_put(i, cid, min(qty, 2.0))
                    break
            # heat: paid exploration, scored by believed fuel value
            lumps = [(int(self.pool_cid[cell, s]),
                      float(self.pool_qty[cell, s]))
                     for s in range(self.K)
                     if self.pool_cid[cell, s] >= 0]
            if lumps and self.T_cell[cell] < self.ignition_T \
                    and float(a["energy"][i]) > 55 * sim.cfg.base_metab:
                best = max(float(self.believed_properties(i, c)[P_ENERGY_YIELD])
                           for c, _ in lumps)
                gain = best * 2.0 - 1.5
                if (gain > 0 or sim.rng.random() < self.exploration) \
                        and sim.rng.random() < 1.0 / (
                            1.0 + np.exp(-np.clip(gain, -20, 20))) \
                        * 0.2 + 0.005:
                    self.heat(i, min(self.heat_cost,
                                     float(a["energy"][i]) - 40))

    # --- accounting -------------------------------------------------------
    def pool_mass(self):
        mask = (self.pool_cid >= 0) & (self.pool_qty > 0)
        if not np.any(mask):
            return 0.0
        total = 0.0
        for cid in np.unique(self.pool_cid[mask]):
            total += float(self.sim.chem.mass(int(cid))) * float(
                self.pool_qty[mask & (self.pool_cid == cid)].sum(
                    dtype=np.float64))
        return float(total)

    def mass_total(self):
        """Lump mass + atmospheric balance (mass taken from / given to the
        infinite reservoir), so fire's gas exchange stays ledger-closed."""
        atm = float(self._atm_atoms @ self.sim.chem.elem_mass)
        return self.pool_mass() + atm

    def metrics(self):
        lumps = int(np.sum((self.pool_cid >= 0) & (self.pool_qty > 0)))
        return dict(pool_lumps=lumps,
                    pool_lumps_per_cell=lumps / max(1, self.C),
                    pool_merged_mass=float(self.merged_mass),
                    pool_mineralized_mass=float(self.mineralized_mass),
                    pool_fire_events=int(self.fire_events),
                    pool_burned_mass=float(self.burned_mass),
                    pool_ignitions=int(self.ignitions),
                    pool_max_T=float(self.T_cell.max()),
                    pool_mean_T=float(self.T_cell.mean()),
                    pool_heats=int(self.heats),
                    pool_learning_updates=int(self.learning_updates),
                    pool_expired=int(self.expired),
                    pool_mass=float(self.mass_total()),
                    pool_atm_mass=float(
                        self._atm_atoms @ self.sim.chem.elem_mass),
                    pool_trash_seen=int(self.trash_seen))

    def state_dict(self):
        return dict(pool_cid=self.pool_cid.copy(),
                    pool_qty=self.pool_qty.copy(),
                    T_cell=self.T_cell.copy(),
                    atm_atoms=self._atm_atoms.copy(),
                    ox_cid=self.ox_cid,
                    fire_rxns=dict(self.fire_rxns),
                    fire_events=self.fire_events,
                    burned_mass=self.burned_mass,
                    merged_mass=self.merged_mass,
                    mineralized_mass=self.mineralized_mass,
                    heats=self.heats,
                    ignitions=self.ignitions,
                    trash_seen=self.trash_seen,
                    learning_updates=self.learning_updates,
                    burned_mark=self._burned_mark.copy(),
                    pending=dict(self.pending),
                    expired=self.expired,
                    ignited=sorted(self._ignited),
                    seeded=self._seeded,
                    rng_state=self.rng.bit_generator.state,
                    K=self.K, ignition_T=self.ignition_T,
                    tolerable_T=self.tolerable_T, heat_cap=self.heat_cap,
                    cooling_rate=self.cooling_rate,
                    diffusion_rate=self.diffusion_rate,
                    exploration=self.exploration,
                    heat_cost=self.heat_cost, burn_cap=self.burn_cap,
                    ox_per_tick=self.ox_per_tick)

    def load_state_dict(self, d):
        self.pool_cid = np.array(d["pool_cid"], dtype=np.int32).copy()
        self.pool_qty = np.array(d["pool_qty"], dtype=np.float32).copy()
        self.T_cell = np.array(d["T_cell"], dtype=np.float64).copy()
        self._atm_atoms = np.array(d["atm_atoms"], dtype=np.float64).copy()
        self.ox_cid = int(d["ox_cid"])
        self.fire_rxns = dict(d.get("fire_rxns", {}))
        for k in ("fire_events", "heats", "ignitions", "trash_seen",
                  "learning_updates", "expired"):
            setattr(self, k, int(d.get(k, 0)))
        for k in ("burned_mass", "merged_mass", "mineralized_mass"):
            setattr(self, k, float(d.get(k, 0.0)))
        self._burned_mark = np.array(
            d.get("burned_mark", np.zeros(self.C))).copy()
        self.pending = dict(d.get("pending", {}))
        self._ignited = set(int(c) for c in d.get("ignited", []))
        self._seeded = bool(d.get("seeded", True))
        self.C = int(self.pool_cid.shape[0])
        for k in ("K", "ignition_T", "tolerable_T", "heat_cap",
                  "cooling_rate", "diffusion_rate", "exploration",
                  "heat_cost", "burn_cap", "ox_per_tick"):
            if k in d:
                setattr(self, k, d[k])
        try:
            self.rng.bit_generator.state = d["rng_state"]
        except Exception:
            pass
        self._atom_cache = {}


def eco_slots(sim):
    try:
        return int(sim.eco.waste_cid.shape[1])
    except Exception:
        return 4


def enable_pool(sim, **kwargs):
    """Script-owned opt-in; idempotent. Registers seeded mass in the ledger
    so the pre-existing planet parcels do not read as drift."""
    for layer in sim.layers:
        if isinstance(layer, PoolLayer):
            return layer
    layer = PoolLayer(sim, **kwargs)
    sim.layers.append(layer)
    layer.on_init()
    sim._mass_initial += layer.mass_total()
    return layer
