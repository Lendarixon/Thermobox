"""Open, mass-accounted ecology with reflecting (non-wrapping) boundaries.

Stock and biomass quantities count molecules, not mass. Biomass of both kinds
has the composition of bio_cids[kind], a food dimer of food_element. Growth
imports mineral matter from the environment; influx_total records its mass.
Biological transfers, diffusion and reactions conserve each element, up to
float32 storage roundoff. Sunlight supplies energy, never matter.

A full waste row cannot represent an arbitrary mixture exactly. The lowest
relevance slot (elements before compounds, smallest quantity within a class)
is mineralized into stock before merging the incoming material into the row.
This conservative coarse graining preserves atoms instead of relabeling them.
"""
from .contracts import *
from . import inventory as inv
from .knowledge import njit


@njit(cache=True)
def _store_kernel(cids, quantities, stock, counts, cell, cid, qty):
    if qty == 0:
        return -1, 0.0
    slot, free = -1, -1
    old, old_qty = -1, 0.0
    for index in range(CELL_WASTE_SLOTS):
        if cids[cell, index] == cid:
            slot = index
            break
        if free < 0 and (cids[cell, index] < 0 or quantities[cell, index] == 0):
            free = index
    if slot < 0:
        slot = free
        if slot < 0:
            slot = 0
            for s in range(1, CELL_WASTE_SLOTS):
                first = cids[cell, s] >= stock.shape[1]
                second = cids[cell, slot] >= stock.shape[1]
                if first < second or (first == second and quantities[cell, s] < quantities[cell, slot]):
                    slot = s
            old, old_qty = cids[cell, slot], float(quantities[cell, slot])
            for elem in range(stock.shape[1]):
                stock[cell, elem] = float(stock[cell, elem]) + counts[old, elem] * old_qty
        quantities[cell, slot] = 0
        cids[cell, slot] = cid
    # numpy 2 scalar += rounds the Python quantity to float32 before adding.
    quantities[cell, slot] = quantities[cell, slot] + np.float32(qty)
    return old, old_qty


@njit(cache=True)
def _diffuse_kernel(cids, quantities, stock, counts, neighbors, degrees, rate):
    cells = cids.shape[0]
    # A cell receives at most four slots from itself and its four neighbors.
    keys = np.full((cells, 20), -1, dtype=np.int32)
    amounts = np.zeros((cells, 20), dtype=np.float64)
    lengths = np.zeros(cells, dtype=np.int32)
    for cell in range(cells):
        degree = degrees[cell]
        for slot in range(CELL_WASTE_SLOTS):
            cid, qty = cids[cell, slot], float(quantities[cell, slot])
            if cid < 0 or qty <= 0:
                continue
            # Bonded material moves more slowly than monomers. This retains
            # local reaction chains while leaving all elemental diffusion exact.
            local_rate = rate / np.sqrt(max(1, counts[cid].sum())) if degree else 0.0
            for edge in range(degree + 1):
                other = cell if edge == 0 else neighbors[cell, edge - 1]
                amount = qty * (1 - local_rate) if edge == 0 else qty * local_rate / degree
                found = -1
                for k in range(lengths[other]):
                    if keys[other, k] == cid:
                        found = k
                        break
                if found < 0:
                    found = lengths[other]
                    lengths[other] += 1
                    keys[other, found] = cid
                amounts[other, found] += amount
    cids[:] = -1
    quantities[:] = 0
    for cell in range(cells):
        order = np.argsort(keys[cell, :lengths[cell]])
        for k in order:
            cid, qty = keys[cell, k], amounts[cell, k]
            if qty == 0:
                continue
            slot = -1
            for s in range(CELL_WASTE_SLOTS):
                if cids[cell, s] < 0 or quantities[cell, s] == 0:
                    slot = s
                    break
            if slot < 0:
                slot = 0
                for s in range(1, CELL_WASTE_SLOTS):
                    old_element = cids[cell, slot] >= stock.shape[1]
                    new_element = cids[cell, s] >= stock.shape[1]
                    if (new_element < old_element or (new_element == old_element
                            and quantities[cell, s] < quantities[cell, slot])):
                        slot = s
                old = cids[cell, slot]
                for elem in range(stock.shape[1]):
                    stock[cell, elem] = (float(stock[cell, elem])
                        + counts[old, elem] * float(quantities[cell, slot]))
            cids[cell, slot] = cid
            quantities[cell, slot] = qty


@njit(cache=True)
def _diffuse_formation_kernel(cids, quantities, counts, neighbors, degrees, rate, physical=False):
    """Accumulate in source/slot/edge order, then place in sorted cid order.

    No fastmath: float64 transfers and each float32 store are part of the
    simulation's fingerprint. Unplaced entries are returned to Python overflow.
    """
    cells, slots = cids.shape
    keys = np.full((cells, slots * 5), -1, dtype=np.int32)
    amounts = np.zeros(keys.shape, dtype=np.float64)
    lengths = np.zeros(cells, dtype=np.int32)
    for cell in range(cells):
        degree = degrees[cell]
        for slot in range(slots):
            cid = cids[cell, slot]
            q = np.float64(quantities[cell, slot])
            if cid < 0 or q <= 0:
                continue
            n_atoms = counts[cid].sum()
            local_rate = rate / np.sqrt(max(1, n_atoms)) if degree else 0.0
            if physical:
                # rate=4*D*dt/dx^2: each real face has the same flux. At a
                # reflecting boundary missing faces do not increase mobility.
                local_rate *= degree / 4.0
            for edge in range(degree + 1):
                other = cell if edge == 0 else neighbors[cell, edge - 1]
                amount = q * (1 - local_rate) if edge == 0 else q * local_rate / degree
                if amount <= 0:
                    continue
                found = -1
                for k in range(lengths[other]):
                    if keys[other, k] == cid:
                        found = k
                        break
                if found < 0:
                    found = lengths[other]
                    lengths[other] += 1
                    keys[other, found] = cid
                amounts[other, found] += amount
    cids[:] = -1
    quantities[:] = 0
    for cell in range(cells):
        # At most 5 * slots keys; insertion sort also orders returned overflow.
        for k in range(1, lengths[cell]):
            cid, amount = keys[cell, k], amounts[cell, k]
            j = k
            while j > 0 and keys[cell, j - 1] > cid:
                keys[cell, j] = keys[cell, j - 1]
                amounts[cell, j] = amounts[cell, j - 1]
                j -= 1
            keys[cell, j], amounts[cell, j] = cid, amount
        for k in range(lengths[cell]):
            for slot in range(slots):
                if cids[cell, slot] < 0 or quantities[cell, slot] <= 0:
                    cids[cell, slot] = keys[cell, k]
                    if physical:
                        quantities[cell, slot] = amounts[cell, k]
                    else:
                        quantities[cell, slot] = np.float32(amounts[cell, k])
                    keys[cell, k] = -1
                    break
    return keys, amounts


@njit(cache=True)
def _formation_solar(budget, cell, need):
    if need <= 0 or budget is None:
        return 0.0
    avail = budget[cell]
    paid = min(need, max(0.0, avail))
    budget[cell] = avail - paid
    return paid


@njit(cache=True)
def _retry_formation_kernel(cids, quantities, keys, values, physical=False):
    placed = np.zeros(len(keys), dtype=np.bool_)
    for k in range(len(keys)):
        cell, cid = keys[k]
        qty = values[k]
        if qty <= 0:
            placed[k] = True
            continue
        for slot in range(cids.shape[1]):
            if cids[cell, slot] == cid:
                if physical:
                    quantities[cell, slot] = quantities[cell, slot] + qty
                else:
                    quantities[cell, slot] = quantities[cell, slot] + np.float32(qty)
                placed[k] = True
                break
        if not placed[k]:
            for slot in range(cids.shape[1]):
                if cids[cell, slot] < 0 or quantities[cell, slot] <= 0:
                    cids[cell, slot] = cid
                    if physical:
                        quantities[cell, slot] = qty
                    else:
                        quantities[cell, slot] = np.float32(qty)
                    placed[k] = True
                    break
    return placed


@njit(cache=True)
def _weather_formation_kernel(cids, quantities, stock, budget, cid, cells,
                              wants, haves, H, counts, exported, physical=False):
    for cell in cells:
        want = min(wants[cell], haves[cell])
        dH = -H * want
        if dH > 0:
            paid = _formation_solar(budget, cell, dH)
            if paid < dH - 1e-12:
                want = want * (paid / dH)
                dH = -H * want
        rem = want
        for slot in range(cids.shape[1]):
            if rem <= 0:
                break
            if cids[cell, slot] != cid:
                continue
            take = min(np.float64(quantities[cell, slot]), rem)
            quantities[cell, slot] = max(0.0, np.float64(quantities[cell, slot]) - take)
            rem -= take
            if quantities[cell, slot] <= 0:
                cids[cell, slot] = -1
        done = want - max(0.0, rem)
        if done > 0:
            for elem in range(stock.shape[1]):
                if physical:
                    stock[cell, elem] = stock[cell, elem] + counts[elem] * done
                else:
                    stock[cell, elem] = stock[cell, elem] + np.float32(counts[elem] * done)
            if -H * done < 0:
                exported += 0.0
            if dH < 0:
                exported += -(dH * (done / want) if want > 0 else 0.0)
    return exported


@njit(cache=True)
def _weather_overflow_kernel(stock, budget, keys, values, retentions,
                             energies, counts, physical=False):
    changed = np.zeros(len(keys), dtype=np.bool_)
    for k in range(len(keys)):
        cell, cid = keys[k]
        qty = values[k]
        if cid < stock.shape[1] or qty <= 0:
            continue
        lost = qty * (1.0 - retentions[cid])
        if lost <= 1e-12:
            continue
        dH = -energies[cid] * lost
        if dH > 0:
            paid = _formation_solar(budget, cell, dH)
            if paid < dH - 1e-12:
                lost = lost * (paid / dH)
        if lost <= 0:
            continue
        values[k] = qty - lost
        changed[k] = True
        for elem in range(stock.shape[1]):
            if physical:
                stock[cell, elem] = stock[cell, elem] + counts[cid, elem] * lost
            else:
                stock[cell, elem] = stock[cell, elem] + np.float32(counts[cid, elem] * lost)
    return changed


@njit(cache=True)
def _biology_formation_kernel(bio, stock, food_element, budget, p0, g0,
                              nutrient0, growth, eaten, died, H0, H1,
                              reaction_barrier, exported):
    for cell in range(len(p0)):
        gr, ea, di = growth[cell], eaten[cell], died[cell]
        dH = H0 * (gr - ea) + H1 * (0.6 * ea - di)
        barrier = reaction_barrier * max(0.0, gr) / 1.0
        need = max(dH, barrier if gr > 0 else max(0.0, dH), 0.0)
        paid = 0.0
        if need > 0:
            paid = _formation_solar(budget, cell, need)
            if paid < need - 1e-12:
                scale = paid / need
                gr *= scale
                ea *= scale
                di *= scale
                dH = H0 * (gr - ea) + H1 * (0.6 * ea - di)
            else:
                paid = need
        bio[cell, 0] = p0[cell] + gr - ea
        bio[cell, 1] = g0[cell] + 0.6 * ea - di
        stock[cell, food_element] = nutrient0[cell] - 2 * gr + 2 * (0.4 * ea + di)
        exported += paid - dH
    return exported


class Ecology:
    def __init__(self, cfg: WorldConfig, chem, rng, thermodynamics: str = "legacy"):
        if thermodynamics not in ("legacy", "formation"):
            raise ValueError("thermodynamics must be legacy or formation")
        if getattr(chem, "thermodynamics", "legacy") != thermodynamics:
            thermodynamics = getattr(chem, "thermodynamics", thermodynamics)
        self.thermodynamics = thermodynamics
        self.overflow = {}
        self._solar_budget = None
        self._formation_export = 0.0
        # Producer (oxygenic primary production) mode, opt-in via Sim in
        # body_model="chnops_v1" worlds only. Legacy and non-producer
        # formation paths never read these attributes.
        self.producer_mode = False
        self.producer = None
        self._producer_T = None
        self._producer_insol = None
        self._producer_Ea = None
        if (int(cfg.width) != cfg.width or int(cfg.height) != cfg.height
                or cfg.width <= 0 or cfg.height <= 0):
            raise ValueError("world dimensions must be positive integers")
        if cfg.n_elements != chem.n_elements:
            raise ValueError("configuration and chemistry element counts differ")
        self.cfg, self.chem, self.rng = cfg, chem, rng
        self.width, self.height = int(cfg.width), int(cfg.height)
        self.n_cells = self.width * self.height
        self.n_elements = chem.n_elements
        self.influx_total = 0.0
        self.energy_in_total = 0.0
        # Formation energies are immutable per compound (chem never retrains
        # them), so cache them across ticks; atom counts likewise.
        self._formation_cache = {}
        self.regrowth_rate = 0.025
        self.seed_rate = 1e-6
        self.diffusion_rate = 0.12
        self.sunlight = 4.0  # energy per cell per step, including unused sunlight
        self.reaction_stride = 1
        self.mineral_contact = 0.0
        # Each element requires both cyclic successors; neither is consumed.
        e = np.arange(self.n_elements)
        self.limiting_elements = np.column_stack(((e + 1) % self.n_elements,
                                                  (e + 2) % self.n_elements))
        field = rng.random((self.height, self.width, self.n_elements))
        # Local smoothing, with edge replication rather than toroidal patches.
        for _ in range(4):
            pad = np.pad(field, ((1, 1), (1, 1), (0, 0)), mode="edge")
            field = (pad[1:-1, 1:-1] + pad[:-2, 1:-1] + pad[2:, 1:-1]
                     + pad[1:-1, :-2] + pad[1:-1, 2:]) / 5.0
        abundance = np.asarray(chem.elem_rarity, dtype=np.float64)
        self.cap = (40.0 * abundance * (0.2 + 1.6 * field)).reshape(
            self.n_cells, self.n_elements).astype(np.float32)
        self.stock = (0.7 * self.cap).astype(np.float32)
        self.terrain = np.minimum(3, (field.mean(axis=2) * 4).astype(np.int8)).ravel()
        self.waste_cid = np.full((self.n_cells, CELL_WASTE_SLOTS), -1, dtype=np.int32)
        self.waste_qty = np.zeros((self.n_cells, CELL_WASTE_SLOTS), dtype=np.float32)
        self.food_element = int(np.argmax(abundance))
        food = chem.intern((self.food_element,) * 2, ((0, 1, 1),))
        self.bio_cids = np.array([food, food], dtype=np.int32)
        self.bio_mass = np.array([chem.mass(food)] * 2, dtype=np.float64)
        self.bio = np.column_stack((0.02 * self.cap[:, self.food_element],
                                    0.002 * self.cap[:, self.food_element])).astype(np.float32)
        self.neighbors = []
        for cell in range(self.n_cells):
            y, x = divmod(cell, self.width)
            self.neighbors.append(tuple(n for yes, n in (
                (x > 0, cell - 1), (x + 1 < self.width, cell + 1),
                (y > 0, cell - self.width), (y + 1 < self.height, cell + self.width)) if yes))

    def open_solar_budget(self):
        """Create exactly one per-cell solar work budget and register input once."""
        import numpy as np
        if self._solar_budget is not None:
            return self._solar_budget
        self._solar_budget = np.full(self.n_cells, float(self.sunlight),
                                     dtype=np.float64)
        if getattr(self, 'physical_units', False):
            self._solar_budget *= self.solar_factor
        self.energy_in_total += float(self._solar_budget.sum())
        return self._solar_budget

    def finalize_solar_budget(self):
        """Export unspent remainder exactly once; returns exported amount."""
        import numpy as np
        if self._solar_budget is None:
            return 0.0
        rem = float(np.sum(self._solar_budget))
        self._solar_budget = None
        self._formation_export += rem
        return rem

    def formation_heat(self, cid):
        """Cached formation energy of one compound (immutable chemistry)."""
        cid = int(cid)
        hit = self._formation_cache.get(cid)
        if hit is None:
            hit = self._formation_cache[cid] = float(self.chem.formation_energy(cid))
        return hit

    def _pay_solar(self, cell, need):
        import numpy as np
        need = float(need)
        if need <= 0:
            return 0.0
        if self._solar_budget is None:
            return 0.0
        cell = int(cell)
        avail = float(self._solar_budget[cell])
        paid = min(need, max(0.0, avail))
        self._solar_budget[cell] = avail - paid
        return paid

    def _store_formation(self, cell, cid, qty):
        import numpy as np
        cell, cid, qty = int(cell), int(cid), float(qty)
        if qty == 0:
            return -1, 0.0
        row_c = self.waste_cid[cell]
        row_q = self.waste_qty[cell]
        for s in range(len(row_c)):
            if int(row_c[s]) == cid:
                if getattr(self, 'physical_units', False):
                    row_q[s] = float(row_q[s]) + qty
                else:
                    row_q[s] = float(row_q[s]) + np.float32(qty)
                return -1, 0.0
        for s in range(len(row_c)):
            if int(row_c[s]) < 0 or float(row_q[s]) <= 0:
                row_c[s] = cid
                row_q[s] = qty if getattr(self, 'physical_units', False) else np.float32(qty)
                return -1, 0.0
        key = (cell, cid)
        self.overflow[key] = float(self.overflow.get(key, 0.0)) + qty
        return -1, 0.0

    def _retry_overflow(self):
        import numpy as np
        if not self.overflow:
            return None
        # Keys are unique and compare natively; sorting the keys and carrying
        # the values in one lookup pass beats sorting item tuples.
        keys = sorted(self.overflow)
        values = np.array([self.overflow[key] for key in keys], dtype=np.float64)
        key_array = np.asarray(keys, dtype=np.int64)
        placed = _retry_formation_kernel(
            self.waste_cid, self.waste_qty, key_array, values,
            getattr(self, 'physical_units', False))
        if placed.any():
            for k in np.flatnonzero(placed):
                del self.overflow[keys[k]]
        # The kernel never mutates values; the caller may reuse this exact
        # ordering, compacting out placed keys instead of sorting again.
        return keys, key_array, values, placed

    def overflow_mass(self):
        import numpy as np
        total = 0.0
        for (cell, cid), qty in self.overflow.items():
            try:
                total += float(self.chem.mass(int(cid))) * float(qty)
            except Exception:
                total += float(qty)
        return float(total)

    def overflow_H(self):
        total = 0.0
        for (cell, cid), qty in self.overflow.items():
            try:
                total += float(self.chem.formation_energy(int(cid))) * float(qty)
            except Exception:
                continue
        return float(total)

    @staticmethod
    def _index(value, size, name):
        if not isinstance(value, (int, np.integer)) or not 0 <= value < size:
            raise ValueError("invalid " + name)
        return int(value)

    @staticmethod
    def _amount(amount):
        amount = float(amount)
        if not np.isfinite(amount) or amount < 0:
            raise ValueError("amount must be finite and nonnegative")
        return amount

    def harvest(self, cell, elem, amount):
        cell = self._index(cell, self.n_cells, "cell")
        elem = self._index(elem, self.n_elements, "element")
        taken = min(self._amount(amount), float(self.stock[cell, elem]))
        self.stock[cell, elem] -= taken
        return taken

    def harvest_bio(self, cell, kind, amount):
        """Return food quantity removed; its compound id is bio_cids[kind]."""
        cell = self._index(cell, self.n_cells, "cell")
        kind = self._index(kind, 2, "biomass kind")
        taken = min(self._amount(amount), float(self.bio[cell, kind]))
        self.bio[cell, kind] -= taken
        # Optional observation queue; the soil layer supplies the acting row.
        if hasattr(self, '_soil_harvests'):
            self._soil_harvests.append((getattr(self, '_soil_actor', -1),
                                       cell, kind, taken, float(amount)))
        return taken

    def weathering_retention(self, cid, temperature=None):
        """Fraction retained per tick, shared by waste and durable cell matter.

        T uses the physics module's reduced units (reference T=1). The
        stability-dependent barrier changes rates by Arrhenius relative to
        that reference. Without a temperature field this is the original law.
        """
        if temperature is None and 'properties' not in self.chem.__dict__:
            # Cache only while properties come from Chem's own (per-compound fixed) table; a replaced
            # property source (instance attribute) is always recomputed.
            cid = int(cid)
            cache = self.__dict__.get('_retention_cache')
            sig = getattr(self.chem, '_property_signature', None)
            if cache is None or cache[0] is not sig and cache[0] != sig:
                cache = (sig, {})
                self.__dict__['_retention_cache'] = cache
            hit = cache[1].get(cid)
            if hit is None:
                hit = cache[1][cid] = self._weathering_retention_uncached(cid, None)
            return hit
        if temperature is None:
            return self._weathering_retention_uncached(int(cid), None)
        temperature = np.asarray(temperature, dtype=np.float64)
        return self._weathering_retention_uncached(cid, temperature)

    def _weathering_retention_uncached(self, cid, temperature):
        """Uncached retention computation shared by both call paths."""
        if cid < self.n_elements:
            rate, barrier = -np.log(.98), 0.1
        else:
            stability = max(0, float(self.chem.properties(int(cid))[P_STABILITY]))
            rate, barrier = .0002 + .0004 / (.1 + stability), stability
        if temperature is None:
            return np.exp(-rate)
        temperature = np.asarray(temperature, dtype=np.float64)
        factor = np.where(temperature > 0, np.exp(np.clip(
            barrier * (1 - 1 / np.maximum(temperature, 1e-12)), -80, 8)), 0)
        return np.exp(-rate * factor)

    def _mineralize(self, cell, cid, qty):
        counts = np.bincount(self.chem.graph(cid)[0], minlength=self.n_elements)
        self.stock[cell] += counts * qty

    def _store(self, cell, cid, qty):
        if getattr(self, "thermodynamics", "legacy") == "formation":
            return self._store_formation(cell, cid, qty)
        self._ensure_atom_counts()
        return _store_kernel(self.waste_cid, self.waste_qty, self.stock, self._atom_counts,
                             int(cell), int(cid), float(qty))

    def _ensure_atom_counts(self):
        count = self.chem.n_compounds
        if not hasattr(self, '_atom_counts_used'):
            self._atom_counts_used = 0
            self._atom_counts = np.zeros((max(64, count * 2), self.n_elements), dtype=np.int64)
        if len(self._atom_counts) < count:
            grown = np.zeros((count * 2, self.n_elements), dtype=np.int64)
            grown[:self._atom_counts_used] = self._atom_counts[:self._atom_counts_used]
            self._atom_counts = grown
        for c in range(self._atom_counts_used, count):
            self._atom_counts[c] = np.bincount(self.chem.graph(c)[0], minlength=self.n_elements)
        self._atom_counts_used = count

    def emit(self, cell, cid, qty):
        cell = self._index(cell, self.n_cells, "cell")
        cid = self._index(cid, self.chem.n_compounds, "compound")
        qty = self._amount(qty)
        self._store(cell, cid, qty)
        return qty

    def _regrow(self):
        if getattr(self, 'physical_units', False):
            # A finite SI inventory is not logistic growth or a boundary flux.
            return
        stock = self.stock.astype(np.float64)
        ratio = np.divide(stock, self.cap, out=np.zeros_like(stock), where=self.cap > 0)
        ratio = np.clip(ratio, 0, 1)
        limit = np.min(ratio[:, self.limiting_elements], axis=2)
        # Over-cap deposits are retained rather than silently destroyed.
        growth = (self.regrowth_rate * stock * (1 - ratio) * limit
                  + self.seed_rate * self.cap * (1 - ratio))
        after = (stock + growth).astype(np.float32)
        self.influx_total += float(np.sum((after.astype(np.float64) - stock)
                                         * self.chem.elem_mass))
        self.stock[:] = after

    def _biology(self):
        """Bounded Euler Lotka-Volterra fluxes, with nutrient recycling.

        dp = .16*p*(1-p/K) + .002*K - .02*p*g;
        dg = .6*.02*p*g - .025*g, K=.8*mineral capacity.
        Plants require two food-element atoms per food molecule. Predation's
        unassimilated 40 percent and grazer mortality return those atoms.
        """
        if getattr(self, "thermodynamics", "legacy") == "formation":
            if getattr(self, "producer_mode", False):
                return self._biology_producers()
            return self._biology_formation()
        p, g = self.bio[:, 0].astype(np.float64), self.bio[:, 1].astype(np.float64)
        nutrient = self.stock[:, self.food_element].astype(np.float64)
        capacity = np.maximum(0.1, 0.8 * self.cap[:, self.food_element])
        growth = 0.16 * p * (1 - p / capacity) + 0.002 * capacity
        # Photosynthesis has a real local sunlight budget. Dormant seeds can
        # recolonize a stripped patch using mineral matter, never free food.
        exergy = self.chem.exergy_value(int(self.bio_cids[0]))
        if exergy > 0:
            # Finite conversion efficiency and local toxic load limit carrying
            # capacity through food flux, independently of the agent slot cap.
            load = np.zeros(self.n_cells)
            for cid in np.unique(self.waste_cid):
                if cid >= 0:
                    load += (np.where(self.waste_cid == cid, self.waste_qty, 0).sum(axis=1)
                             * self.chem.properties(int(cid))[P_TOXICITY])
            growth = np.minimum(growth, 0.32 * self.sunlight / exergy / (1 + 0.025 * load))
        growth = np.maximum(-p, np.minimum(growth, nutrient / 2))
        p += growth
        nutrient -= 2 * growth
        eaten = np.minimum(p, 0.02 * p * g)
        died = np.minimum(g, 0.025 * g)
        p -= eaten
        g += 0.6 * eaten - died
        nutrient += 2 * (0.4 * eaten + died)
        self.bio[:, 0], self.bio[:, 1] = p, g
        self.stock[:, self.food_element] = nutrient

    def _biology_formation(self):
        """Formation-mode biology: same kinetic fluxes, paid atom transforms."""
        import numpy as np
        p0 = self.bio[:, 0].astype(np.float64)
        g0 = self.bio[:, 1].astype(np.float64)
        nutrient0 = self.stock[:, self.food_element].astype(np.float64)
        capacity = np.maximum(0.1, 0.8 * self.cap[:, self.food_element])
        growth = 0.16 * p0 * (1 - p0 / capacity) + 0.002 * capacity
        load = np.zeros(self.n_cells)
        for cid in np.unique(self.waste_cid):
            if cid >= 0:
                try:
                    tox = float(self.chem.properties(int(cid))[P_TOXICITY])
                except Exception:
                    tox = 0.0
                load += (np.where(self.waste_cid == cid, self.waste_qty, 0).sum(axis=1)
                         * tox)
        if not getattr(self, 'physical_units', False):
            growth = np.minimum(growth, 0.32 * float(self.sunlight) / max(1e-9, 1.0) / (1 + 0.025 * load))
        # In the SI world the kernel below limits formation by the actual
        # local solar work and chemical barrier/enthalpy, not 0.32 energy
        # units relabelled as a quantity of molecules.
        growth = np.maximum(-p0, np.minimum(growth, nutrient0 / 2))
        eaten = np.minimum(p0 + np.maximum(growth, 0), 0.02 * (p0 + np.maximum(growth, 0)) * g0)
        died = np.minimum(g0, 0.025 * g0)
        H0 = float(self.chem.formation_energy(int(self.bio_cids[0])))
        H1 = float(self.chem.formation_energy(int(self.bio_cids[1])))
        # The atom->food reaction is identical for every cell in this step.
        # Compute its barrier once (including the current chemistry mode/T).
        try:
            rxn = self.chem._reaction({int(self.food_element): 2},
                                      [int(self.bio_cids[0])], ())
            barrier = float(rxn.barrier)
        except Exception:
            barrier = 0.0
        self._formation_export = _biology_formation_kernel(
            self.bio, self.stock, self.food_element, self._solar_budget,
            p0, g0, nutrient0, growth, eaten, died, H0, H1,
            barrier, self._formation_export)

    def _biology_producers(self):
        """Producer-mode biology: oxygenic primary production, no grazers.

        Primary production converts the cell's inorganic stock into producer
        biomass plus O2 on solar pay (thermobox/producers.py); the grazer
        pool is removed, its residual atoms recycled to stock. Mass and
        energy ledgers stay exact through the standard paid-reaction rule.
        """
        from . import producers as _producers
        _producers.step(self)

    def _diffuse(self):
        if getattr(self, "thermodynamics", "legacy") == "formation":
            return self._diffuse_formation()
        # Snapshot all transfers before writing, so no material moves twice.
        if not hasattr(self, '_neighbor_array'):
            self._neighbor_array = np.full((self.n_cells, 4), -1, dtype=np.int32)
            self._degrees = np.array([len(n) for n in self.neighbors], dtype=np.int32)
            for cell, neighbors in enumerate(self.neighbors):
                self._neighbor_array[cell, :len(neighbors)] = neighbors
        self._ensure_atom_counts()
        _diffuse_kernel(self.waste_cid, self.waste_qty, self.stock, self._atom_counts,
                        self._neighbor_array, self._degrees, float(self.diffusion_rate))

    def _diffuse_formation(self):
        """Formation-mode diffusion: identical transport, but a full row never
        mineralizes for free -- excess goes to the coalescing overflow store."""
        import numpy as np
        if not hasattr(self, '_neighbor_array'):
            self._neighbor_array = np.full((self.n_cells, 4), -1, dtype=np.int32)
            self._degrees = np.array([len(n) for n in self.neighbors], dtype=np.int32)
            for cell, neighbors in enumerate(self.neighbors):
                self._neighbor_array[cell, :len(neighbors)] = neighbors
        self._ensure_atom_counts()
        keys, amounts = _diffuse_formation_kernel(
            self.waste_cid, self.waste_qty, self._atom_counts,
            self._neighbor_array, self._degrees, float(self.diffusion_rate),
            getattr(self, 'physical_units', False))
        for cell, k in zip(*np.nonzero(keys >= 0)):
            key = (int(cell), int(keys[cell, k]))
            self.overflow[key] = float(self.overflow.get(key, 0.0)) + float(amounts[cell, k])

    def _react_waste(self, cells=None):
        if getattr(self, "thermodynamics", "legacy") == "formation":
            return self._react_waste_formation(cells)
        for cell in range(self.n_cells) if cells is None else cells:
            contents = {int(c): float(q) for c, q in zip(
                self.waste_cid[cell], self.waste_qty[cell]) if c >= 0 and q >= 0.05}
            # A sampled dissolved mineral can meet deposited molecules under
            # the remaining sunlight. It stays in stock until actually used;
            # unused contact is neither an emission nor new matter.
            dissolved = -1
            contact = getattr(self, 'mineral_contact', 0.0)
            if contact > 0 and self.rng.random() < contact:
                dissolved = int(self.rng.integers(self.n_elements))
                available = min(2.0, float(self.stock[cell, dissolved]))
                if available >= .05:
                    contents[dissolved] = contents.get(dissolved, 0.0) + available
            if not contents:
                continue
            candidates = self.chem.candidate_reactions(sorted(contents), self.rng, join_trials=4)
            for idx in self.rng.permutation(len(candidates)):
                rxn = candidates[int(idx)]
                extent = min(1.0, min(contents.get(c, 0) / q for c, q in rxn.consumes.items()))
                if extent <= 0:
                    continue
                budget = float(self._reaction_budget[cell]) if hasattr(self, '_reaction_budget') else self.sunlight
                delta = (sum(self.chem.exergy_value(c) * q for c, q in rxn.produces.items())
                         - sum(self.chem.exergy_value(c) * q for c, q in rxn.consumes.items()))
                catalyst = next((c for c in rxn.catalysts if c not in rxn.consumes
                                 and contents.get(c, 0) >= .05), None)
                barrier = rxn.barrier * (.5 if catalyst is not None else 1.)
                required = max(barrier, rxn.dG, delta, 0)
                if required > 0:
                    extent = min(extent, budget / required)
                if extent <= 1e-6:
                    continue
                result = self.chem.react({c: q / extent for c, q in contents.items()}, rxn,
                                         energy_in=budget / extent, catalyst=catalyst)
                if not result.ok:
                    continue
                for cid, qty in result.consumed.items():
                    needed = qty * extent
                    slots = np.flatnonzero(self.waste_cid[cell] == cid)
                    if slots.size:
                        slot = int(slots[0])
                        taken = min(needed, float(self.waste_qty[cell, slot]))
                        self.waste_qty[cell, slot] = max(0, float(self.waste_qty[cell, slot]) - taken)
                        needed -= taken
                        if self.waste_qty[cell, slot] <= 0:
                            self.waste_cid[cell, slot] = -1
                    if needed > 0:
                        assert cid == dissolved and needed <= float(self.stock[cell, cid]) + 1e-6
                        self.stock[cell, cid] = max(0, float(self.stock[cell, cid]) - needed)
                for cid, qty in result.produced.items():
                    self._store(cell, cid, qty * extent)
                break  # at most one batch uses this cell's sunlight budget

    def _react_waste_formation(self, cells=None):
        import numpy as np
        from .energy import required_work
        chem, rng = self.chem, self.rng
        waste_cid, waste_qty = self.waste_cid, self.waste_qty
        stock = self.stock
        overflow = self.overflow
        n_elements = self.n_elements
        formation_heat = self.formation_heat
        candidate_reactions = chem.candidate_reactions
        react = chem.react
        solar_budget = self._solar_budget
        store = self._store_formation
        # Materialise once: an iterator argument must not be consumed by the grouping below.
        seq = range(self.n_cells) if cells is None else (cells if isinstance(cells, range) else list(cells))
        # Snapshot in dict insertion order. A reaction only changes its own
        # cell; refresh that row on a repeated cell in a caller-provided seq.
        # Only visited cells ever consult the store, so entries elsewhere
        # skip the grouping work.
        if cells is None:
            wanted = None
        else:
            wanted = set(seq)
        overflow_rows = {}
        for (cc, cid), q in overflow.items():
            if wanted is not None and cc not in wanted:
                continue
            overflow_rows.setdefault(cc, []).append((cid, q))
        visited = set()
        for cell in seq:
            contents = {int(c): float(q) for c, q in zip(
                waste_cid[cell], waste_qty[cell]) if c >= 0 and q >= 0.05}
            if cell in visited:
                overflow_rows[cell] = [(c, q) for (cc, c), q in overflow.items()
                                       if cc == cell]
            visited.add(cell)
            for c2, q in overflow_rows.get(cell, ()):
                contents[int(c2)] = contents.get(int(c2), 0.0) + float(q)
            dissolved = -1
            contact = getattr(self, 'mineral_contact', 0.0)
            if contact > 0 and rng.random() < contact:
                dissolved = int(rng.integers(n_elements))
                available = min(2.0, float(stock[cell, dissolved]))
                if available >= .05:
                    contents[dissolved] = contents.get(dissolved, 0.0) + available
            if not contents:
                continue
            candidates = candidate_reactions(sorted(contents), rng, join_trials=4)
            for idx in rng.permutation(len(candidates)):
                rxn = candidates[int(idx)]
                try:
                    extent = min(1.0, min(contents.get(c, 0) / q for c, q in rxn.consumes.items()))
                except Exception:
                    continue
                if extent <= 0:
                    continue
                dH = (sum(formation_heat(c) * q for c, q in rxn.produces.items())
                      - sum(formation_heat(c) * q for c, q in rxn.consumes.items()))
                catalyst = next((c for c in rxn.catalysts if c not in rxn.consumes
                                 and contents.get(c, 0) >= .05), None)
                barrier = rxn.barrier * (.5 if catalyst is not None else 1.)
                need = required_work(dH, barrier) * extent
                paid = 0.0
                unit_need = required_work(dH, barrier)
                if need > 0:
                    paid = self._pay_solar(cell, need)
                    if paid < need - 1e-12:
                        extent = paid / unit_need if unit_need > 0 else 0.0
                    else:
                        paid = need
                    if extent <= 1e-6:
                        solar_budget[cell] += paid
                        continue
                result = react({c: q / extent for c, q in contents.items()}, rxn,
                               energy_in=unit_need,
                               catalyst=catalyst)
                if not result.ok:
                    # fund actual barrier if our estimate was short
                    solar_budget[cell] += paid
                    continue
                for cid, qty in result.consumed.items():
                    needed = qty * extent
                    slots = np.flatnonzero(waste_cid[cell] == cid)
                    if slots.size:
                        slot = int(slots[0])
                        taken = min(needed, float(waste_qty[cell, slot]))
                        waste_qty[cell, slot] = max(0, float(waste_qty[cell, slot]) - taken)
                        needed -= taken
                        if waste_qty[cell, slot] <= 0:
                            waste_cid[cell, slot] = -1
                    if needed > 1e-12:
                        key = (cell, int(cid))
                        if key in overflow:
                            take = min(needed, float(overflow[key]))
                            overflow[key] = float(overflow[key]) - take
                            needed -= take
                            if overflow[key] <= 1e-12:
                                del overflow[key]
                    if needed > 0:
                        assert cid == dissolved and needed <= float(stock[cell, cid]) + 1e-6
                        stock[cell, cid] = max(0, float(stock[cell, cid]) - needed)
                for cid, qty in result.produced.items():
                    store(cell, cid, qty * extent)
                self._formation_export += paid - dH * extent
                break

    def step(self, tick):
        """Advance one tick; tick is a caller label, not a random seed."""
        if getattr(self, "thermodynamics", "legacy") == "formation":
            return self._step_formation(tick)
        self._regrow()
        # Hydrolysis/weathering returns each compound's actual atoms to stock.
        # The Sim's ecology exergy difference accounts for the released heat.
        # Compute each loss from its actual float32 before/after difference.
        for cid in np.unique(self.waste_cid):
            if cid < self.n_elements:
                continue
            mask = self.waste_cid == cid
            before_qty = np.where(mask, self.waste_qty, 0).astype(np.float64)
            temperature = getattr(self, '_soil_temperature', None)
            retention = self.weathering_retention(int(cid), temperature)
            retention = np.broadcast_to(np.asarray(retention).reshape(-1, 1), mask.shape)
            self.waste_qty[mask] *= retention[mask]
            lost = (before_qty - np.where(mask, self.waste_qty, 0)).sum(axis=1)
            counts = np.bincount(self.chem.graph(int(cid))[0], minlength=self.n_elements)
            self.stock += (lost[:, None] * counts).astype(np.float32)
        # Mineral waste is available to roots again after weathering. Without
        # this transfer, food atoms accumulate in an inaccessible waste pool.
        for elem in range(self.n_elements):
            mask = self.waste_cid == elem
            temperature = getattr(self, '_soil_temperature', None)
            fraction = .02 if temperature is None else (
                1 - self.weathering_retention(elem, temperature))[:, None]
            recycled = np.where(mask, self.waste_qty * fraction, 0)
            self.waste_qty -= recycled
            self.stock[:, elem] += recycled.sum(axis=1)
        before = self.bio.astype(np.float64).copy()
        self._biology()
        bio_energy = np.maximum(0, (self.bio.astype(np.float64) - before) @ np.array(
            [self.chem.exergy_value(int(c)) for c in self.bio_cids]))
        self._reaction_budget = np.maximum(0, self.sunlight - bio_energy)
        self._diffuse()
        self.energy_in_total += self.n_cells * self.sunlight
        self._react_waste(range(tick % self.reaction_stride, self.n_cells, self.reaction_stride))

    def _step_formation(self, tick):
        """Formation step: budget already opened by Sim; never re-registers solar."""
        import numpy as np
        self._regrow()
        # A placement-free retry leaves the store untouched (and its kernel
        # never mutates the values), so the weather block below reuses the
        # exact same ordering instead of sorting the store twice per tick.
        retry_cache = self._retry_overflow()
        weathering = {}
        self._ensure_atom_counts()
        _atom_counts = self._atom_counts
        _formation_heat = self.formation_heat
        # weathering with signed dH + shared work rule
        for cid in np.unique(self.waste_cid):
            if cid < 0 or cid < self.n_elements:
                continue
            mask = self.waste_cid == cid
            before_qty = np.where(mask, self.waste_qty, 0).astype(np.float64)
            retention = self.weathering_retention(int(cid))
            retention = np.broadcast_to(np.asarray(retention).reshape(-1, 1), mask.shape)
            target = before_qty * (1.0 - retention)
            H = _formation_heat(cid)
            counts = _atom_counts[int(cid)]
            weathering[int(cid)] = (float(retention[0, 0]), H, counts)
            # Keep NumPy's original slot reduction and sorted cid traversal.
            wants = target.sum(axis=1)
            self._formation_export = _weather_formation_kernel(
                self.waste_cid, self.waste_qty, self.stock, self._solar_budget,
                int(cid), np.flatnonzero(wants > 1e-12), wants,
                before_qty.sum(axis=1), H, counts, self._formation_export,
                getattr(self, 'physical_units', False))
        elem_mask = ((self.waste_cid >= 0)
                     & (self.waste_cid < self.n_elements))
        recycled_all = np.where(elem_mask, self.waste_qty * .02, 0)
        self.waste_qty -= recycled_all
        for elem in range(self.n_elements):
            self.stock[:, elem] += (recycled_all
                                    * (self.waste_cid == elem)).sum(axis=1)
        # Sorted (cell, cid) order also defines solar consumption and float32
        # stock additions. Preserve it in the overflow kernel, without a sum.
        if self.overflow:
            if retry_cache is not None and len(retry_cache[0]) - int(retry_cache[3].sum()) == len(self.overflow):
                keys, key_array, values, placed = retry_cache
                if placed.any():
                    # Compacting a sorted subsequence preserves sorted order
                    # exactly, without sorting the store twice per tick.
                    keep = ~placed
                    keys = [k for k, kp in zip(keys, keep) if kp]
                    key_array = key_array[keep]
                    values = values[keep]
            else:
                # Keys are unique and compare natively; sorting the keys and
                # carrying the values in one lookup pass beats item tuples.
                keys = sorted(self.overflow)
                values = np.array([self.overflow[key] for key in keys], dtype=np.float64)
                key_array = np.asarray(keys, dtype=np.int64)
            retentions = np.ones(self.chem.n_compounds, dtype=np.float64)
            energies = np.zeros(self.chem.n_compounds, dtype=np.float64)
            self._ensure_atom_counts()
            for cid in dict.fromkeys(int(c) for _, c in keys):
                if cid < self.n_elements:
                    continue
                if cid in weathering:
                    retentions[cid], energies[cid], _ = weathering[cid]
                else:
                    retentions[cid] = self.weathering_retention(cid)
                    energies[cid] = _formation_heat(cid)
            changed = _weather_overflow_kernel(
                self.stock, self._solar_budget, key_array, values,
                retentions, energies, self._atom_counts,
                getattr(self, 'physical_units', False))
            for k in np.flatnonzero(changed):
                key = keys[k]
                if values[k] <= 1e-12:
                    del self.overflow[key]
                else:
                    self.overflow[key] = float(values[k])
        self._biology()
        self._diffuse()
        # NOTE: no energy_in_total increment and no _reaction_budget here;
        # Sim owns the single solar budget in formation mode.
        self._react_waste(range(tick % self.reaction_stride, self.n_cells, self.reaction_stride))

    def toxicity(self, cell):
        """Quantity-weighted mean toxicity; an empty cell has toxicity zero."""
        cell = self._index(cell, self.n_cells, "cell")
        weighted, total = 0.0, 0.0
        for cid, qty in zip(self.waste_cid[cell], self.waste_qty[cell]):
            if cid >= 0 and qty > 0:
                weighted += float(self.chem.properties(int(cid))[P_TOXICITY]) * float(qty)
                total += float(qty)
        return weighted / total if total else 0.0

    def pollution_index(self):
        """Mean toxic waste load per cell (quantity times toxicity)."""
        n_c = int(self.chem.n_compounds)
        toxicity = np.zeros(n_c, dtype=np.float64)
        for cid in np.unique(self.waste_cid):
            icid = int(cid)
            if 0 <= icid < n_c:
                toxicity[icid] = self.chem.properties(icid)[P_TOXICITY]
        valid = (self.waste_cid >= 0) & (self.waste_cid < n_c) & (self.waste_qty > 0)
        return float(np.sum(toxicity[self.waste_cid[valid]]
                            * self.waste_qty[valid].astype(np.float64))) / self.n_cells

    def total_mass(self):
        mass = float(np.sum(self.stock.astype(np.float64) * self.chem.elem_mass))
        mass += float(np.sum(self.bio.astype(np.float64) * self.bio_mass))
        for cid in np.unique(self.waste_cid):
            if cid >= 0:
                mass += self.chem.mass(int(cid)) * float(
                    self.waste_qty[self.waste_cid == cid].sum(dtype=np.float64))
        mass += self.overflow_mass()
        return mass
