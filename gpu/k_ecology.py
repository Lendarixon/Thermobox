"""Taichi GPU implementation of Thermobox Ecology (Card G1).

Contract:
- Struct-of-arrays cell fields in GpuState (st.cells["stock"], "cap", "bio", "waste_cid", "waste_qty")
- build(st, cfg, **tables) -> GpuEcology
- Taichi CPU backend development and testing only (layout.init("cpu"))
- Atomics used for thread safety (harvest, emit, scalars)
- Exported @ti.func: harvest, emit, harvest_bio
"""
import os
import numpy as np
import taichi as ti
from thermobox.contracts import (
    CELL_WASTE_SLOTS,
    MAX_ELEMENTS,
    P_STABILITY,
    P_TOXICITY,
    WorldConfig,
)

# Module-level placeholders for @ti.func cross-module linkage
harvest = None
emit = None
harvest_bio = None
cell_toxicity = None


class GpuEcology:
    """Wrapper holding closed-over kernels and methods for GPU ecology."""

    def __init__(self, step_fn, regrow_fn, weather_fn, biology_fn, diffuse_fn,
                 harvest_fn, harvest_bio_fn, emit_fn, toxicity_fn, pollution_fn,
                 total_mass_fn, waste_to_host_fn, st, cfg, **kw):
        self._step = step_fn
        self._regrow = regrow_fn
        self._weather = weather_fn
        self._biology = biology_fn
        self._diffuse = diffuse_fn
        self._k_harvest = harvest_fn
        self._k_harvest_bio = harvest_bio_fn
        self._k_emit = emit_fn
        self._toxicity = toxicity_fn
        self._pollution = pollution_fn
        self._total_mass = total_mass_fn
        self._waste_to_host = waste_to_host_fn

        self.st = st
        self.cfg = cfg
        self.n_cells = st.n_cells
        self.n_elements = cfg.n_elements
        self.sunlight = kw.get("sunlight", 4.0)
        self.energy_in_total = 0.0

        for k, v in kw.items():
            setattr(self, k, v)

    @property
    def influx_total(self) -> float:
        return float(self.st.scalars[2])

    @influx_total.setter
    def influx_total(self, val: float):
        self.st.scalars[2] = float(val)

    def step(self, tick: int | None = None):
        """Advance one ecology tick."""
        if tick is not None:
            self.st.tick[None] = int(tick)
        self._step()
        self.energy_in_total += self.n_cells * self.sunlight

    def regrow(self):
        self._regrow()

    def weather(self):
        self._weather()

    def biology(self):
        self._biology()

    def diffuse(self):
        self._diffuse()

    def harvest(self, cell: int, elem: int, amount: float) -> float:
        if not (0 <= cell < self.n_cells):
            raise ValueError("invalid cell")
        if not (0 <= elem < self.n_elements):
            raise ValueError("invalid element")
        amount = float(amount)
        if not np.isfinite(amount) or amount < 0:
            raise ValueError("amount must be finite and nonnegative")
        if amount == 0.0:
            return 0.0
        return float(self._k_harvest(int(cell), int(elem), float(amount)))

    def harvest_bio(self, cell: int, kind: int, amount: float) -> float:
        if not (0 <= cell < self.n_cells):
            raise ValueError("invalid cell")
        if not (0 <= kind < 2):
            raise ValueError("invalid biomass kind")
        amount = float(amount)
        if not np.isfinite(amount) or amount < 0:
            raise ValueError("amount must be finite and nonnegative")
        if amount == 0.0:
            return 0.0
        return float(self._k_harvest_bio(int(cell), int(kind), float(amount)))

    def emit(self, cell: int, cid: int, qty: float) -> float:
        if not (0 <= cell < self.n_cells):
            raise ValueError("invalid cell")
        if not 0 <= cid < self.max_compounds:
            raise ValueError("invalid compound")
        qty = float(qty)
        if not np.isfinite(qty) or qty < 0:
            raise ValueError("amount must be finite and nonnegative")
        if qty == 0.0:
            return 0.0
        self._k_emit(int(cell), int(cid), float(qty))
        return qty

    def toxicity(self, cell: int) -> float:
        if not (0 <= cell < self.n_cells):
            raise ValueError("invalid cell")
        return float(self._toxicity(int(cell)))

    def pollution_index(self) -> float:
        return float(self._pollution())

    def total_mass(self) -> float:
        return float(self._total_mass())

    def waste_to_host(self, max_rows: int = 128, threshold: float = 0.05) -> np.ndarray:
        return self._waste_to_host(max_rows, threshold)


def build(st, cfg: WorldConfig, **tables) -> GpuEcology:
    """Build and bind Taichi ecology kernels on st."""
    global harvest, emit, harvest_bio, cell_toxicity

    C = st.n_cells
    E = cfg.n_elements
    width = cfg.width
    height = cfg.height
    if (st.n_elements != E or st.width != width or st.height != height
            or not 0 < E <= MAX_ELEMENTS):
        raise ValueError("state/config dimensions differ or element count is unsupported")

    # Extract or infer tables
    chem = tables.get("chem", None)

    regrowth_rate = float(tables.get("regrowth_rate", 0.025))
    seed_rate = float(tables.get("seed_rate", 1e-6))
    diffusion_rate = float(tables.get("diffusion_rate", 0.12))
    sunlight = float(tables.get("sunlight", 4.0))

    if chem is not None:
        elem_mass_np = np.asarray(chem.elem_mass, dtype=np.float32)
        food_elem = int(np.argmax(chem.elem_rarity))
        food = int(chem.intern((food_elem,) * 2, ((0, 1, 1),)))
        bio_cids_np = np.array([food, food], dtype=np.int32)
        bio_mass_np = np.array([chem.mass(food)] * 2, dtype=np.float32)
        exergy_val = float(chem.exergy_value(food))

        n_c = max(chem.n_compounds, 64)
        tox_np = np.zeros(n_c, dtype=np.float32)
        stab_np = np.zeros(n_c, dtype=np.float32)
        decay_np = np.zeros(n_c, dtype=np.float32)
        mass_np = np.zeros(n_c, dtype=np.float32)
        atom_counts_np = np.zeros((n_c, E), dtype=np.float32)

        for c in range(chem.n_compounds):
            props = chem.properties(c)
            tox_np[c] = props[P_TOXICITY]
            stab = max(0.0, float(props[P_STABILITY]))
            stab_np[c] = stab
            decay_np[c] = np.exp(-0.0002 - 0.0004 / (0.1 + stab))
            mass_np[c] = chem.mass(c)
            atom_counts_np[c] = np.bincount(chem.graph(c)[0], minlength=E).astype(np.float32)
    else:
        elem_mass_np = np.asarray(tables.get("elem_mass", np.ones(E, dtype=np.float32)), dtype=np.float32)
        food_elem = int(tables.get("food_element", 0))
        bio_cids_np = np.asarray(tables.get("bio_cids", [food_elem, food_elem]), dtype=np.int32)
        bio_mass_np = np.asarray(tables.get("bio_mass", [2.0, 2.0]), dtype=np.float32)
        exergy_val = float(tables.get("exergy", 0.0))

        n_c = int(tables.get("max_compounds", 64))
        tox_np = np.asarray(tables.get("tox", np.zeros(n_c, dtype=np.float32)), dtype=np.float32)
        if len(tox_np) < n_c:
            t = np.zeros(n_c, dtype=np.float32); t[:len(tox_np)] = tox_np; tox_np = t
        stab_np = np.asarray(tables.get("stability", np.zeros(n_c, dtype=np.float32)), dtype=np.float32)
        if len(stab_np) < n_c:
            s = np.zeros(n_c, dtype=np.float32); s[:len(stab_np)] = stab_np; stab_np = s
        decay_np = np.exp(-0.0002 - 0.0004 / (0.1 + np.maximum(0.0, stab_np))).astype(np.float32)
        mass_np = np.asarray(tables.get("mass", np.ones(n_c, dtype=np.float32)), dtype=np.float32)
        if len(mass_np) < n_c:
            m = np.ones(n_c, dtype=np.float32); m[:len(mass_np)] = mass_np; mass_np = m
        atom_counts_np = np.zeros((n_c, E), dtype=np.float32)
        for e in range(min(n_c, E)):
            atom_counts_np[e, e] = 1.0
        if "atom_counts" in tables:
            ac = np.asarray(tables["atom_counts"], dtype=np.float32)
            atom_counts_np[:len(ac), :ac.shape[1]] = ac

    max_cids = len(tox_np)

    # Topology: 4-connected, reflecting boundaries (no wrap)
    deg_np = np.zeros(C, dtype=np.int32)
    nbrs_np = np.full((C, 4), -1, dtype=np.int32)
    for cell in range(C):
        y, x = divmod(cell, width)
        nbrs = []
        if x > 0:
            nbrs.append(cell - 1)
        if x + 1 < width:
            nbrs.append(cell + 1)
        if y > 0:
            nbrs.append(cell - width)
        if y + 1 < height:
            nbrs.append(cell + width)
        deg_np[cell] = len(nbrs)
        for idx, n in enumerate(nbrs):
            nbrs_np[cell, idx] = n

    # Device fields
    stock_f = st.cells["stock"]
    cap_f = st.cells["cap"]
    bio_f = st.cells["bio"]
    waste_cid_f = st.cells["waste_cid"]
    waste_qty_f = st.cells["waste_qty"]
    scalars_f = st.scalars

    buf_cid = ti.field(ti.i32, shape=(C, CELL_WASTE_SLOTS))
    buf_qty = ti.field(ti.f32, shape=(C, CELL_WASTE_SLOTS))
    cell_lock = ti.field(ti.i32, shape=(C,))
    # Per-cell regrowth influx: avoids 4096 threads atomically contending on
    # one scalar. k_prepare writes one entry per cell; k_gather reduces them
    # in a single-thread section before the parallel gather loop.
    influx_f = ti.field(ti.f32, shape=(C,))
    # Hoisted diffusion factor diffusion_rate/sqrt(max(1, atom_sum[cid])):
    # removes sqrt+division from the per-slot hot loop.
    diffuse_factor_f = ti.field(ti.f32, shape=(max_cids,))

    degree_f = ti.field(ti.i32, shape=(C,))
    nbrs_f = ti.field(ti.i32, shape=(C, 4))
    degree_f.from_numpy(deg_np)
    nbrs_f.from_numpy(nbrs_np)

    atom_counts_f = ti.field(ti.f32, shape=(max_cids, E))
    atom_sum_f = ti.field(ti.f32, shape=(max_cids,))
    tox_f = ti.field(ti.f32, shape=(max_cids,))
    decay_f = ti.field(ti.f32, shape=(max_cids,))
    mass_f = ti.field(ti.f32, shape=(max_cids,))
    elem_mass_f = ti.field(ti.f32, shape=(E,))
    bio_mass_f = ti.field(ti.f32, shape=(2,))

    atom_counts_f.from_numpy(atom_counts_np)
    atom_sum_f.from_numpy(atom_counts_np.sum(axis=1))
    tox_f.from_numpy(tox_np)
    decay_f.from_numpy(decay_np)
    mass_f.from_numpy(mass_np)
    elem_mass_f.from_numpy(elem_mass_np)
    bio_mass_f.from_numpy(bio_mass_np)
    diffuse_factor_f.from_numpy(
        (diffusion_rate / np.sqrt(np.maximum(1.0, atom_counts_np.sum(axis=1)))).astype(np.float32))

    host_cells = ti.field(ti.i32, shape=(C,))
    host_count = ti.field(ti.i32, shape=())
    ret_val = ti.field(ti.f32, shape=())

    sun_exergy_factor = (0.32 * sunlight / exergy_val) if exergy_val > 0.0 else 0.0

    # ---------------- Kernel Functions (@ti.func) ----------------
    @ti.func
    def _harvest(cell: ti.i32, elem: ti.i32, amount: ti.f32) -> ti.f32:
        actual = 0.0
        if amount > 0.0 and 0 <= cell < C and 0 <= elem < E:
            old = ti.atomic_sub(stock_f[cell, elem], amount)
            if old <= 0.0:
                ti.atomic_add(stock_f[cell, elem], amount)
                actual = 0.0
            elif old < amount:
                actual = old
                ti.atomic_add(stock_f[cell, elem], amount - old)
            else:
                actual = amount
        return actual

    @ti.func
    def _harvest_bio(cell: ti.i32, kind: ti.i32, amount: ti.f32) -> ti.f32:
        actual = 0.0
        if amount > 0.0 and 0 <= cell < C and 0 <= kind < 2:
            old = ti.atomic_sub(bio_f[cell, kind], amount)
            if old <= 0.0:
                ti.atomic_add(bio_f[cell, kind], amount)
                actual = 0.0
            elif old < amount:
                actual = old
                ti.atomic_add(bio_f[cell, kind], amount - old)
            else:
                actual = amount
        return actual

    @ti.func
    def _emit(cell: ti.i32, cid: ti.i32, qty: ti.f32):
        # Lock-free row update. The per-tick hot path (regrow/weather/
        # biology/gather) never calls this; concurrent same-cell emitters
        # must be serialised by the caller (cell-owned kernels). The old
        # cell spinlock could deadlock a GPU subgroup when the lock owner
        # cannot progress, so it was removed. Sequential results unchanged.
        if qty > 0.0 and 0 <= cid < max_cids and 0 <= cell < C:
            slot = -1
            free = -1
            for index in range(CELL_WASTE_SLOTS):
                if waste_cid_f[cell, index] == cid:
                    slot = index
                    break
                if free < 0 and (waste_cid_f[cell, index] < 0 or waste_qty_f[cell, index] <= 0.0):
                    free = index

            if slot < 0:
                slot = free
                if slot < 0:
                    slot = 0
                    for s in range(1, CELL_WASTE_SLOTS):
                        first = 0
                        if waste_cid_f[cell, s] >= E:
                            first = 1
                        second = 0
                        if waste_cid_f[cell, slot] >= E:
                            second = 1
                        if (first < second) or (first == second and waste_qty_f[cell, s] < waste_qty_f[cell, slot]):
                            slot = s
                    old = waste_cid_f[cell, slot]
                    old_qty = waste_qty_f[cell, slot]
                    if old >= 0 and old_qty > 0.0:
                        for elem in range(E):
                            ti.atomic_add(stock_f[cell, elem], atom_counts_f[old, elem] * old_qty)
                waste_qty_f[cell, slot] = 0.0
                waste_cid_f[cell, slot] = cid

            waste_qty_f[cell, slot] += qty

    @ti.func
    def _cell_toxicity(cell: ti.i32) -> ti.f32:
        weighted = 0.0
        total = 0.0
        for s in range(CELL_WASTE_SLOTS):
            cid = waste_cid_f[cell, s]
            qty = waste_qty_f[cell, s]
            if cid >= 0 and qty > 0.0:
                weighted += qty * tox_f[cid]
                total += qty
        return weighted / total if total > 0.0 else 0.0

    # Bind to module level
    harvest = _harvest
    emit = _emit
    harvest_bio = _harvest_bio
    cell_toxicity = _cell_toxicity

    # ---------------- Kernels ----------------
    @ti.func
    def cell_regrow(c):
        stk = ti.Vector([0.0] * MAX_ELEMENTS)
        ratio = ti.Vector([0.0] * MAX_ELEMENTS)
        for e in range(E):
            s = stock_f[c, e]
            stk[e] = s
            cp = cap_f[c, e]
            r = 0.0
            if cp > 0.0:
                r = ti.min(1.0, ti.max(0.0, s / cp))
            ratio[e] = r

        influx = 0.0
        for e in range(E):
            e1 = (e + 1) % E
            e2 = (e + 2) % E
            limit = ti.min(ratio[e1], ratio[e2])
            r = ratio[e]
            s = stk[e]
            cp = cap_f[c, e]
            growth = regrowth_rate * s * (1.0 - r) * limit + seed_rate * cp * (1.0 - r)
            stock_f[c, e] = s + growth
            influx += growth * elem_mass_f[e]
        return influx

    @ti.kernel
    def k_regrow():
        for c in range(C):
            ti.atomic_add(scalars_f[2], cell_regrow(c))

    @ti.func
    def cell_weather(c):
        for s in range(CELL_WASTE_SLOTS):
            cid = waste_cid_f[c, s]
            qty = waste_qty_f[c, s]
            if cid >= 0 and qty > 0.0:
                if cid >= E:
                    decay = decay_f[cid]
                    new_qty = qty * decay
                    lost = qty - new_qty
                    waste_qty_f[c, s] = new_qty
                    for elem in range(E):
                        stock_f[c, elem] += atom_counts_f[cid, elem] * lost
                else:
                    recycled = qty * 0.02
                    waste_qty_f[c, s] = qty - recycled
                    stock_f[c, cid] += recycled

    @ti.kernel
    def k_weather():
        for c in range(C):
            cell_weather(c)

    @ti.func
    def cell_biology(c):
        p = bio_f[c, 0]
        g = bio_f[c, 1]
        nutrient = stock_f[c, food_elem]
        capacity = ti.max(0.1, 0.8 * cap_f[c, food_elem])
        growth = 0.16 * p * (1.0 - p / capacity) + 0.002 * capacity

        if ti.static(sun_exergy_factor > 0.0):
            load = 0.0
            for s in range(CELL_WASTE_SLOTS):
                cid = waste_cid_f[c, s]
                qty = waste_qty_f[c, s]
                if cid >= 0 and qty > 0.0:
                    load += qty * tox_f[cid]
            sun_cap = sun_exergy_factor / (1.0 + 0.025 * load)
            growth = ti.min(growth, sun_cap)

        growth = ti.max(-p, ti.min(growth, nutrient * 0.5))
        p += growth
        nutrient -= 2.0 * growth

        eaten = ti.min(p, 0.02 * p * g)
        died = ti.min(g, 0.025 * g)
        p -= eaten
        g += 0.6 * eaten - died
        nutrient += 2.0 * (0.4 * eaten + died)

        bio_f[c, 0] = p
        bio_f[c, 1] = g
        stock_f[c, food_elem] = nutrient

    @ti.kernel
    def k_biology():
        for c in range(C):
            cell_biology(c)

    @ti.kernel
    def k_snapshot():
        for c in range(C):
            for s in range(CELL_WASTE_SLOTS):
                buf_cid[c, s] = waste_cid_f[c, s]
                buf_qty[c, s] = waste_qty_f[c, s]

    @ti.kernel
    def k_prepare():
        for c in range(C):
            influx_f[c] = cell_regrow(c)
            cell_weather(c)
            cell_biology(c)
            for s in range(CELL_WASTE_SLOTS):
                buf_cid[c, s] = waste_cid_f[c, s]
                buf_qty[c, s] = waste_qty_f[c, s]

    @ti.kernel
    def k_gather():
        # Single-thread influx reduction (no contended atomics), then the
        # parallel per-cell gather. One launch covers both.
        for _ in range(1):
            total = 0.0
            for i in range(C):
                total += influx_f[i]
            scalars_f[2] += total
        for c in range(C):
            for s in range(CELL_WASTE_SLOTS):
                waste_cid_f[c, s] = -1
                waste_qty_f[c, s] = 0.0
            keys = ti.Vector([-1] * 20)
            amounts = ti.Vector([0.0] * 20)
            length = 0

            for edge in range(5):
                src = c
                if edge > 0:
                    src = nbrs_f[c, edge - 1]
                if src >= 0:
                    src_deg = degree_f[src]
                    for s in range(CELL_WASTE_SLOTS):
                        cid = buf_cid[src, s]
                        qty = buf_qty[src, s]
                        if cid >= 0 and qty > 0.0:
                            lrate = 0.0
                            if src_deg > 0:
                                lrate = diffuse_factor_f[cid]
                            amt = 0.0
                            if edge == 0:
                                amt = qty * (1.0 - lrate)
                            else:
                                amt = qty * lrate / ti.cast(src_deg, ti.f32)

                            if amt > 0.0:
                                found = -1
                                for k in range(length):
                                    if keys[k] == cid:
                                        found = k
                                        break
                                if found >= 0:
                                    amounts[found] += amt
                                else:
                                    keys[length] = cid
                                    amounts[length] = amt
                                    length += 1

            # Sort gathered keys in ascending order
            for i in range(length - 1):
                for j in range(length - 1 - i):
                    if keys[j] > keys[j + 1]:
                        tk = keys[j]
                        keys[j] = keys[j + 1]
                        keys[j + 1] = tk
                        ta = amounts[j]
                        amounts[j] = amounts[j + 1]
                        amounts[j + 1] = ta

            # Place into waste slots with relevance eviction
            for k in range(length):
                cid = keys[k]
                qty = amounts[k]
                if qty > 0.0:
                    slot = -1
                    for s in range(CELL_WASTE_SLOTS):
                        if waste_cid_f[c, s] < 0 or waste_qty_f[c, s] == 0.0:
                            slot = s
                            break
                    if slot < 0:
                        slot = 0
                        for s in range(1, CELL_WASTE_SLOTS):
                            old_el = 0
                            if waste_cid_f[c, slot] >= E:
                                old_el = 1
                            new_el = 0
                            if waste_cid_f[c, s] >= E:
                                new_el = 1
                            if (new_el < old_el) or (new_el == old_el and waste_qty_f[c, s] < waste_qty_f[c, slot]):
                                slot = s
                        old = waste_cid_f[c, slot]
                        old_qty = waste_qty_f[c, slot]
                        if old >= 0 and old_qty > 0.0:
                            for elem in range(E):
                                stock_f[c, elem] += atom_counts_f[old, elem] * old_qty
                    waste_cid_f[c, slot] = cid
                    waste_qty_f[c, slot] = qty

    def k_diffuse():
        k_snapshot()
        k_gather()

    legacy = os.environ.get("THERMOBOX_FLOOR_LEGACY", "0") == "1"

    def do_step():
        if legacy:
            k_regrow()
            k_weather()
            k_biology()
            k_diffuse()
        else:
            k_prepare()
            k_gather()

    @ti.kernel
    def k_do_harvest(cell: ti.i32, elem: ti.i32, amount: ti.f32):
        ret_val[None] = _harvest(cell, elem, amount)

    @ti.kernel
    def k_do_harvest_bio(cell: ti.i32, kind: ti.i32, amount: ti.f32):
        ret_val[None] = _harvest_bio(cell, kind, amount)

    @ti.kernel
    def k_do_emit(cell: ti.i32, cid: ti.i32, qty: ti.f32):
        _emit(cell, cid, qty)

    @ti.kernel
    def k_get_toxicity(cell: ti.i32) -> ti.f32:
        return _cell_toxicity(cell)

    @ti.kernel
    def k_get_pollution() -> ti.f32:
        total = 0.0
        for c in range(C):
            for s in range(CELL_WASTE_SLOTS):
                cid = waste_cid_f[c, s]
                qty = waste_qty_f[c, s]
                if cid >= 0 and qty > 0.0:
                    total += qty * tox_f[cid]
        return total / ti.cast(C, ti.f32)

    @ti.kernel
    def k_get_total_mass() -> ti.f32:
        total = 0.0
        for c in range(C):
            for e in range(E):
                total += stock_f[c, e] * elem_mass_f[e]
            total += bio_f[c, 0] * bio_mass_f[0] + bio_f[c, 1] * bio_mass_f[1]
            for s in range(CELL_WASTE_SLOTS):
                cid = waste_cid_f[c, s]
                qty = waste_qty_f[c, s]
                if cid >= 0 and qty > 0.0:
                    total += qty * mass_f[cid]
        return total

    @ti.kernel
    def k_find_waste_cells(threshold: ti.f32, max_rows: ti.i32):
        host_count[None] = 0
        for c in range(C):
            has_waste = 0
            for s in range(CELL_WASTE_SLOTS):
                if waste_cid_f[c, s] >= 0 and waste_qty_f[c, s] >= threshold:
                    has_waste = 1
            if has_waste == 1:
                idx = ti.atomic_add(host_count[None], 1)
                if idx < max_rows:
                    host_cells[idx] = c

    # Call wrappers
    def do_harvest(cell: int, elem: int, amount: float) -> float:
        k_do_harvest(cell, elem, amount)
        return float(ret_val[None])

    def do_harvest_bio(cell: int, kind: int, amount: float) -> float:
        k_do_harvest_bio(cell, kind, amount)
        return float(ret_val[None])

    def do_emit(cell: int, cid: int, qty: float):
        k_do_emit(cell, cid, qty)

    def do_waste_to_host(max_rows: int = 128, threshold: float = 0.05) -> np.ndarray:
        if int(max_rows) != max_rows or max_rows < 0:
            raise ValueError("max_rows must be a nonnegative integer")
        if not np.isfinite(threshold) or threshold < 0:
            raise ValueError("threshold must be finite and nonnegative")
        if max_rows == 0:
            return np.empty(0, dtype=np.int32)
        k_find_waste_cells(float(threshold), int(max_rows))
        cnt = min(int(host_count[None]), int(max_rows))
        if cnt == 0:
            return np.empty(0, dtype=np.int32)
        return host_cells.to_numpy()[:cnt]

    obj = GpuEcology(
        step_fn=do_step,
        regrow_fn=k_regrow,
        weather_fn=k_weather,
        biology_fn=k_biology,
        diffuse_fn=k_diffuse,
        harvest_fn=do_harvest,
        harvest_bio_fn=do_harvest_bio,
        emit_fn=do_emit,
        toxicity_fn=k_get_toxicity,
        pollution_fn=k_get_pollution,
        total_mass_fn=k_get_total_mass,
        waste_to_host_fn=do_waste_to_host,
        st=st,
        cfg=cfg,
        sunlight=sunlight,
        regrowth_rate=regrowth_rate,
        seed_rate=seed_rate,
        diffusion_rate=diffusion_rate,
        max_compounds=max_cids,
        food_element=food_elem,
        bio_cids=bio_cids_np,
        bio_mass=bio_mass_np,
    )
    obj.floor_stages = (("regrow", k_regrow), ("weather", k_weather),
                        ("biology", k_biology), ("snapshot", k_snapshot),
                        ("gather", k_gather)) if legacy else (
                            ("prepare", k_prepare), ("gather", k_gather))
    obj.kernel_launches_per_tick = len(obj.floor_stages)
    obj.harvest_func = _harvest
    obj.emit_func = _emit
    obj.harvest_bio_func = _harvest_bio
    # Host bridge refreshes newly interned rows without rebuilding kernels.
    obj.table_fields = dict(atom_counts=atom_counts_f, atom_sum=atom_sum_f,
                            tox=tox_f, decay=decay_f, mass=mass_f)

    return obj
