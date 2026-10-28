"""GPU (Taichi) port of thermobox/world_pool.py — lump table per cell + T_cell.

Contract: Taichi CPU backend only for development/tests. All pool constants
live in ONE host-uploaded parameter table (params_f32 / params_i32); kernels
never inline them. Host-side chemistry (fire reaction search, new compound
properties) stays on the host exactly like gpu/bridge.py: product/property
rows are uploaded BEFORE new ids are published (n_fuel published last).

Per-cell ownership: every kernel is one thread per cell (or per agent for
damage); a thread only writes its own cell's lump row, T and waste/stock
contribution. Cross-cell writes never happen (eviction mineralises to the
OWN cell's eco stock instead of the CPU neighbour move — documented in
POOL_GPU_NOTES.md). Atomics touch only global scalar counters.

step_device(tick): 5 kernel launches, no host download.
"""

import numpy as np
import taichi as ti

from thermobox.contracts import CELL_WASTE_SLOTS
from gpu import rng as crank

# Counter-RNG stream for the Arrhenius fire draw (one draw per hot cell).
STREAM_FIRE = 900

# Parameter table layout (host-uploaded, single source of truth).
# params_f32 indices:
P_IGNITION_T, P_TOLERABLE_T, P_HEAT_CAP, P_COOLING, P_DIFFUSION, \
    P_DUST_FLOOR, P_BURN_CAP, P_OX_PER_TICK, P_T_AMBIENT = range(9)
# params_i32 indices:
I_K, I_OX_CID, I_N_FUEL = range(3)

MAX_FUELS = 16
MAX_PRODUCTS = 2  # ash lump + (gas goes to atm_mass)


def _retention_rate_barrier(chem, cid):
    """Mirror of Ecology.weathering_retention law parameters (host side)."""
    from thermobox.contracts import P_STABILITY
    if int(cid) < chem.n_elements:
        import math
        return float(-math.log(0.98)), 0.1
    stab = max(0.0, float(chem.properties(int(cid))[P_STABILITY]))
    return float(0.0002 + 0.0004 / (0.1 + stab)), float(stab)


class PoolEngine:
    def __init__(self, st, cfg, K, max_compounds, E, width,
                 pool_cid, pool_qty, Tcell, Tnext, ignited,
                 params_f32, params_i32,
                 mass_f, stab_f, rate_f, barrier_f, atom_counts_f,
                 fuel_cid_f, fuel_barrier_f, fuel_heat_f, fuel_cons_f,
                 fuel_ash_f, fuel_ash_qty_f, fuel_gas_mass_f,
                 cnt_evictions, cnt_evicted_mass, cnt_fire_events,
                 cnt_burned_mass, cnt_ignitions, cnt_no_fuel,
                 cnt_below_barrier, cnt_mineralized, atm_mass,
                 kernels, launches):
        self.st = st
        self.cfg = cfg
        self.K = int(K)
        self.max_compounds = int(max_compounds)
        self.n_cells = st.n_cells
        self.pool_cid = pool_cid
        self.pool_qty = pool_qty
        self.Tcell = Tcell
        self._kernels = kernels
        self.kernel_launches_per_tick = int(launches)
        self._f = dict(
            Tnext=Tnext, ignited=ignited, params_f32=params_f32,
            params_i32=params_i32, mass=mass_f, stab=stab_f, rate=rate_f,
            barrier=barrier_f, atoms=atom_counts_f, fuel_cid=fuel_cid_f,
            fuel_barrier=fuel_barrier_f, fuel_heat=fuel_heat_f,
            fuel_cons=fuel_cons_f, fuel_ash=fuel_ash_f,
            fuel_ash_qty=fuel_ash_qty_f, fuel_gas_mass=fuel_gas_mass_f,
            evictions=cnt_evictions, evicted_mass=cnt_evicted_mass,
            fire_events=cnt_fire_events, burned_mass=cnt_burned_mass,
            ignitions=cnt_ignitions, no_fuel=cnt_no_fuel,
            below_barrier=cnt_below_barrier, mineralized=cnt_mineralized,
            atm=atm_mass,
        )
        self._chem = None

    # ---- host entry points (explicit sync, outside step_device) ----
    def take(self, cell, cid, qty):
        k = self._kernels["take"]
        k(int(cell), int(cid), float(qty))
        return float(self._kernels["ret"][None])

    def put(self, cell, cid, qty):
        k = self._kernels["put"]
        k(int(cell), int(cid), float(qty))
        return float(self._kernels["ret"][None])

    def step_device(self, tick):
        """5 launches, no host reads/downloads."""
        kk = self._kernels
        kk["weather_absorb"](int(tick))
        kk["fire"](int(tick))
        kk["diffuse"]()
        kk["commit"]()
        kk["damage"]()

    def upload_tables(self, chem):
        """Refresh mass/stab/rate/barrier/atom rows (host sync path)."""
        from thermobox.contracts import P_STABILITY
        n = int(chem.n_compounds)
        if n > self.max_compounds:
            raise ValueError("chemistry exceeded max_compounds")
        mass = self._f["mass"].to_numpy()
        stab = self._f["stab"].to_numpy()
        rate = self._f["rate"].to_numpy()
        barrier = self._f["barrier"].to_numpy()
        atoms = self._f["atoms"].to_numpy()
        for cid in range(n):
            mass[cid] = np.float32(chem.mass(cid))
            try:
                stab[cid] = np.float32(
                    max(0.0, float(chem.properties(cid)[P_STABILITY])))
            except Exception:
                stab[cid] = np.float32(0.0)
            r, b = _retention_rate_barrier(chem, cid)
            rate[cid] = np.float32(r)
            barrier[cid] = np.float32(b)
            atoms[cid, :] = np.bincount(
                chem.graph(cid)[0], minlength=self.st.n_elements).astype(
                np.float32)
        self._f["mass"].from_numpy(mass)
        self._f["stab"].from_numpy(stab)
        self._f["rate"].from_numpy(rate)
        self._f["barrier"].from_numpy(barrier)
        self._f["atoms"].from_numpy(atoms)

    def upload_fire_table(self, rows):
        """Publish precomputed fuel rows. Count published LAST (bridge rule)."""
        fc = self._f["fuel_cid"].to_numpy()
        fb = self._f["fuel_barrier"].to_numpy()
        fh = self._f["fuel_heat"].to_numpy()
        fn = self._f["fuel_cons"].to_numpy()
        fa = self._f["fuel_ash"].to_numpy()
        faq = self._f["fuel_ash_qty"].to_numpy()
        fg = self._f["fuel_gas_mass"].to_numpy()
        n = min(len(rows), MAX_FUELS)
        for i, r in enumerate(rows[:n]):
            fc[i] = np.int32(r["fuel"])
            fb[i] = np.float32(r["barrier"])
            fh[i] = np.float32(r["heat_per"])
            fn[i] = np.float32(r.get("consume", 1.0))
            fa[i] = np.int32(r.get("ash", -1))
            faq[i] = np.float32(r.get("ash_qty", 0.0))
            fg[i] = np.float32(r.get("gas_mass", 0.0))
        self._f["fuel_cid"].from_numpy(fc)
        self._f["fuel_barrier"].from_numpy(fb)
        self._f["fuel_heat"].from_numpy(fh)
        self._f["fuel_cons"].from_numpy(fn)
        self._f["fuel_ash"].from_numpy(fa)
        self._f["fuel_ash_qty"].from_numpy(faq)
        self._f["fuel_gas_mass"].from_numpy(fg)
        # Publish count last so device never reads half-uploaded rows.
        self._f["params_i32"][I_N_FUEL] = np.int32(n)

    def sync_new_compounds(self, chem, trials=64, seed=0):
        """One host sync path: refresh property rows, then probe fire rows
        for unseen cids (bounded), mirroring PoolLayer._probe_fire_cid."""
        self.upload_tables(chem)
        self._chem = chem
        known = {int(v) for v in self._f["fuel_cid"].to_numpy()
                [:int(self._f["params_i32"][I_N_FUEL])]}
        ox = int(self._f["params_i32"][I_OX_CID])
        n_elements = chem.n_elements
        rng = np.random.default_rng(int(seed))
        rows = []
        cands = [c for c in range(n_elements, int(chem.n_compounds))
                 if c != ox and c not in known]
        for cid in cands[:8]:
            rows.extend(discover_fire_rows(
                chem, [cid], ox, rng, trials=trials))
            if len(rows) + len(known) >= MAX_FUELS:
                break
        if rows:
            cur = int(self._f["params_i32"][I_N_FUEL])
            keep = []
            for i in range(cur):
                keep.append(dict(
                    fuel=int(self._f["fuel_cid"][i]),
                    barrier=float(self._f["fuel_barrier"][i]),
                    heat_per=float(self._f["fuel_heat"][i]),
                    consume=float(self._f["fuel_cons"][i]),
                    ash=int(self._f["fuel_ash"][i]),
                    ash_qty=float(self._f["fuel_ash_qty"][i]),
                    gas_mass=float(self._f["fuel_gas_mass"][i])))
            self.upload_fire_table(keep + rows)
        return len(rows)

    def metrics(self):
        """Explicit-sync host reduction for ledger/snapshot (not in step)."""
        cid = self.pool_cid.to_numpy()
        qty = self.pool_qty.to_numpy().astype(np.float64)
        T = self.Tcell.to_numpy().astype(np.float64)
        mass = self._f["mass"].to_numpy().astype(np.float64)
        lumps = int(np.sum((cid >= 0) & (qty > 0)))
        m = 0.0
        valid = (cid >= 0) & (qty > 0)
        for c in np.unique(cid[valid]):
            m += float(mass[int(c)]) * float(
                qty[valid & (cid == c)].sum())
        f = self._f
        return dict(pool_lumps=lumps,
                    pool_lumps_per_cell=lumps / max(1, self.n_cells),
                    pool_mass=float(m + float(f["atm"][None])),
                    pool_atm_mass=float(f["atm"][None]),
                    pool_fire_events=int(f["fire_events"][None]),
                    pool_burned_mass=float(f["burned_mass"][None]),
                    pool_ignitions=int(f["ignitions"][None]),
                    pool_evictions=int(f["evictions"][None]),
                    pool_evicted_mass=float(f["evicted_mass"][None]),
                    pool_mineralized_mass=float(f["mineralized"][None]),
                    pool_fire_no_fuel=int(f["no_fuel"][None]),
                    pool_fire_below_barrier=int(f["below_barrier"][None]),
                    pool_max_T=float(T.max()) if T.size else 1.0,
                    pool_mean_T=float(T.mean()) if T.size else 1.0)


def discover_fire_rows(chem, fuel_cids, ox_cid, rng, trials=64):
    """Host-side search: exothermic fuel+oxidiser reactions -> device rows.

    Linearises one unit reaction via chem.react so the device can apply it
    with a counter-RNG Arrhenius draw. chem.react stays host-side.
    """
    rows = []
    cids = [int(c) for c in list(fuel_cids) + [int(ox_cid)]]
    for _ in range(int(trials)):
        try:
            cands = chem.candidate_reactions(cids, rng)
        except Exception:
            continue
        for rxn in cands:
            if int(ox_cid) not in rxn.consumes or rxn.dG >= -0.05:
                continue
            for fuel in rxn.consumes:
                if fuel == int(ox_cid) or fuel not in fuel_cids:
                    continue
                if fuel < chem.n_elements:
                    continue
                cons = {c: float(q) for c, q in rxn.consumes.items()}
                avail = dict(cons)
                avail[int(ox_cid)] = max(
                    avail.get(int(ox_cid), 0.0), float(cons[int(ox_cid)]))
                try:
                    res = chem.react(
                        {c: q for c, q in avail.items()},
                        rxn, float(rxn.barrier))
                except Exception:
                    continue
                if not res.ok:
                    continue
                heat = max(0.0, float(res.heat) - float(rxn.barrier))
                ash, ash_qty = -1, 0.0
                for c, q in res.produced.items():
                    atoms, _ = chem.graph(int(c))
                    if len(atoms) > 2 and ash < 0:
                        ash, ash_qty = int(c), float(q)
                cons_fuel = float(rxn.consumes[fuel])
                gas = (float(chem.mass(int(fuel))) * cons_fuel
                       - (float(chem.mass(ash)) * ash_qty if ash >= 0 else 0.0))
                rows.append(dict(fuel=int(fuel),
                                 barrier=float(rxn.barrier),
                                 heat_per=max(0.0, heat / max(1e-9, cons_fuel)),
                                 consume=cons_fuel, ash=ash,
                                 ash_qty=ash_qty / max(1e-9, cons_fuel),
                                 gas_mass=max(0.0, gas / max(1e-9, cons_fuel))))
                break
        if rows:
            break
    # best (lowest barrier) row per fuel
    best = {}
    for r in rows:
        if (r["fuel"] not in best
                or r["barrier"] < best[r["fuel"]]["barrier"]):
            best[r["fuel"]] = r
    return list(best.values())


def build(st, cfg, K=8, ignition_T=1.6, tolerable_T=2.0, heat_cap=6.0,
          cooling_rate=0.05, diffusion_rate=0.10, dust_floor=0.05,
          burn_cap=2.0, ox_per_tick=3.0, t_ambient=1.0, ox_cid=0,
          chem=None, max_compounds=4096, seed=1):
    """Build the pool engine. All constants -> params table (host-uploaded)."""
    K = int(K)
    if K < 2:
        raise ValueError("K must be >= 2")
    C, E = st.n_cells, st.n_elements
    width, height = int(st.width), int(st.height)
    max_compounds = int(max_compounds)
    if chem is not None and int(chem.n_compounds) > max_compounds:
        raise ValueError("chemistry exceeded max_compounds")

    pool_cid = ti.field(ti.i32, shape=(C, K))
    pool_qty = ti.field(ti.f32, shape=(C, K))
    Tcell = ti.field(ti.f32, shape=(C,))
    Tnext = ti.field(ti.f32, shape=(C,))
    ignited = ti.field(ti.i32, shape=(C,))
    pool_cid.fill(-1)

    params_f32 = ti.field(ti.f32, shape=(9,))
    params_i32 = ti.field(ti.i32, shape=(3,))
    params_f32.from_numpy(np.asarray(
        [ignition_T, tolerable_T, heat_cap, cooling_rate, diffusion_rate,
         dust_floor, burn_cap, ox_per_tick, t_ambient], dtype=np.float32))
    params_i32.from_numpy(np.asarray([K, ox_cid, 0], dtype=np.int32))

    mass_f = ti.field(ti.f32, shape=(max_compounds,))
    stab_f = ti.field(ti.f32, shape=(max_compounds,))
    rate_f = ti.field(ti.f32, shape=(max_compounds,))
    barrier_f = ti.field(ti.f32, shape=(max_compounds,))
    atom_counts_f = ti.field(ti.f32, shape=(max_compounds, E))
    if chem is not None:
        m = np.zeros(max_compounds, np.float32)
        s = np.zeros(max_compounds, np.float32)
        r = np.zeros(max_compounds, np.float32)
        b = np.zeros(max_compounds, np.float32)
        ac = np.zeros((max_compounds, E), np.float32)
        for cid in range(int(chem.n_compounds)):
            m[cid] = np.float32(chem.mass(cid))
            rr, bb = _retention_rate_barrier(chem, cid)
            r[cid], b[cid] = np.float32(rr), np.float32(bb)
            try:
                from thermobox.contracts import P_STABILITY
                s[cid] = np.float32(max(
                    0.0, float(chem.properties(cid)[P_STABILITY])))
            except Exception:
                pass
            ac[cid, :] = np.bincount(
                chem.graph(cid)[0], minlength=E).astype(np.float32)
        mass_f.from_numpy(m)
        stab_f.from_numpy(s)
        rate_f.from_numpy(r)
        barrier_f.from_numpy(b)
        atom_counts_f.from_numpy(ac)

    fuel_cid_f = ti.field(ti.i32, shape=(MAX_FUELS,))
    fuel_barrier_f = ti.field(ti.f32, shape=(MAX_FUELS,))
    fuel_heat_f = ti.field(ti.f32, shape=(MAX_FUELS,))
    fuel_cons_f = ti.field(ti.f32, shape=(MAX_FUELS,))
    fuel_ash_f = ti.field(ti.i32, shape=(MAX_FUELS,))
    fuel_ash_qty_f = ti.field(ti.f32, shape=(MAX_FUELS,))
    fuel_gas_mass_f = ti.field(ti.f32, shape=(MAX_FUELS,))
    fuel_cid_f.fill(-1)
    fuel_ash_f.fill(-1)

    cnt_evictions = ti.field(ti.i32, shape=())
    cnt_evicted_mass = ti.field(ti.f32, shape=())
    cnt_fire_events = ti.field(ti.i32, shape=())
    cnt_burned_mass = ti.field(ti.f32, shape=())
    cnt_ignitions = ti.field(ti.i32, shape=())
    cnt_no_fuel = ti.field(ti.i32, shape=())
    cnt_below_barrier = ti.field(ti.i32, shape=())
    cnt_mineralized = ti.field(ti.f32, shape=())
    atm_mass = ti.field(ti.f32, shape=())
    ret_val = ti.field(ti.f32, shape=())

    stock_f = st.cells["stock"]
    waste_cid_f = st.cells["waste_cid"]
    waste_qty_f = st.cells["waste_qty"]
    seed_i = int(seed)

    @ti.func
    def retention(cid, T):
        rr = rate_f[cid]
        bb = barrier_f[cid]
        factor = 0.0
        if T > 0.0:
            arg = bb * (1.0 - 1.0 / ti.max(T, 1e-12))
            arg = ti.min(8.0, ti.max(-80.0, arg))
            factor = ti.exp(arg)
        return ti.exp(-rr * factor)

    @ti.func
    def evict_score(cid, qty):
        return mass_f[cid] * qty * (stab_f[cid] + 0.05)

    @ti.func
    def mineralize(cell, cid, qty):
        if qty > 0.0 and 0 <= cid < max_compounds:
            for e in range(E):
                stock_f[cell, e] += atom_counts_f[cid, e] * qty
            ti.atomic_add(cnt_mineralized[None],
                          mass_f[cid] * qty)

    @ti.func
    def put_inline(cell, cid, qty):
        if qty > 0.0 and 0 <= cell < C and 0 <= cid < max_compounds:
            done = False
            for s in range(K):
                if pool_cid[cell, s] == cid:
                    pool_qty[cell, s] += qty
                    done = True
                    break
            if not done:
                for s in range(K):
                    if pool_cid[cell, s] < 0 or pool_qty[cell, s] <= 0.0:
                        pool_cid[cell, s] = cid
                        pool_qty[cell, s] = qty
                        done = True
                        break
            if not done:
                victim = 0
                best = evict_score(pool_cid[cell, 0],
                                   pool_qty[cell, 0])
                for s in range(1, K):
                    sc = evict_score(pool_cid[cell, s],
                                     pool_qty[cell, s])
                    if sc < best:
                        best = sc
                        victim = s
                vcid = pool_cid[cell, victim]
                vqty = pool_qty[cell, victim]
                # No cross-cell move (would race): mineralise to own
                # cell's eco stock; mass conserved, counted.
                mineralize(cell, vcid, vqty)
                ti.atomic_add(cnt_evictions[None], 1)
                ti.atomic_add(cnt_evicted_mass[None],
                              mass_f[vcid] * vqty)
                pool_cid[cell, victim] = cid
                pool_qty[cell, victim] = qty

    @ti.func
    def take_inline(cell, cid, qty):
        got = 0.0
        if 0 <= cell < C and qty > 0.0:
            for s in range(K):
                if pool_cid[cell, s] == cid:
                    cur = pool_qty[cell, s]
                    got = ti.min(qty, cur)
                    rem = cur - got
                    if rem <= 1e-9:
                        pool_qty[cell, s] = 0.0
                        pool_cid[cell, s] = -1
                    else:
                        pool_qty[cell, s] = rem
                    break
        return got

    @ti.kernel
    def k_take(cell: ti.i32, cid: ti.i32, qty: ti.f32):
        ret_val[None] = take_inline(cell, cid, qty)

    @ti.kernel
    def k_put(cell: ti.i32, cid: ti.i32, qty: ti.f32):
        before = 0.0
        for s in range(K):
            if pool_cid[cell, s] == cid:
                before += pool_qty[cell, s]
        put_inline(cell, cid, qty)
        after = 0.0
        for s in range(K):
            if pool_cid[cell, s] == cid:
                after += pool_qty[cell, s]
        ret_val[None] = after - before

    @ti.kernel
    def k_weather_absorb(tick: ti.i32):
        for cell in range(C):
            T = Tcell[cell]
            # (a) weathering: lumps dissolve to their atoms in eco stock.
            for s in range(K):
                cid = pool_cid[cell, s]
                q = pool_qty[cell, s]
                if cid >= 0 and q > 0.0:
                    new_q = q * retention(cid, T)
                    lost = q - new_q
                    pool_qty[cell, s] = new_q
                    mineralize(cell, cid, lost)
                    if new_q <= 1e-9:
                        pool_qty[cell, s] = 0.0
                        pool_cid[cell, s] = -1
            # (b) absorption of waste-store matter at the same law.
            for w in range(CELL_WASTE_SLOTS):
                cid = waste_cid_f[cell, w]
                q = waste_qty_f[cell, w]
                if cid >= 0 and q > 0.0:
                    move = q * (1.0 - retention(cid, T))
                    if move > 1e-9:
                        if move < params_f32[P_DUST_FLOOR]:
                            present = False
                            for s in range(K):
                                if pool_cid[cell, s] == cid:
                                    present = True
                                    break
                            if not present:
                                continue
                        take = ti.min(move, q)
                        waste_qty_f[cell, w] = q - take
                        if q - take <= 0.0:
                            waste_cid_f[cell, w] = -1
                            waste_qty_f[cell, w] = 0.0
                        put_inline(cell, cid, take)

    @ti.kernel
    def k_fire(tick: ti.i32):
        ign_T = params_f32[P_IGNITION_T]
        for cell in range(C):
            T = Tcell[cell]
            if T >= ign_T:
                nf = params_i32[I_N_FUEL]
                found_fuel = False
                burned = False
                no_fuel_row = True
                for f in range(MAX_FUELS):
                    if f >= nf:
                        break
                    fuel = fuel_cid_f[f]
                    if fuel < 0:
                        continue
                    have = 0.0
                    for s in range(K):
                        if pool_cid[cell, s] == fuel:
                            have += pool_qty[cell, s]
                    if have <= 0.0:
                        continue
                    no_fuel_row = False
                    found_fuel = True
                    bar = fuel_barrier_f[f]
                    if T < ti.max(bar, ign_T):
                        continue
                    arg = ti.min(80.0, ti.max(-80.0, -bar / ti.max(T, 1e-12)))
                    rate = ti.exp(arg)
                    u = crank.uniform(seed_i, tick, ti.cast(cell, ti.i32),
                                      STREAM_FIRE + f)
                    if u >= rate:
                        continue
                    cons = fuel_cons_f[f]
                    extent = ti.min(params_f32[P_BURN_CAP],
                                    have / ti.max(cons, 1e-9))
                    extent = ti.min(extent, params_f32[P_OX_PER_TICK])
                    if extent <= 1e-6:
                        continue
                    take_inline(cell, fuel,
                                extent * cons)
                    ash = fuel_ash_f[f]
                    if ash >= 0:
                        put_inline(cell, ash,
                                   extent * fuel_ash_qty_f[f])
                    ti.atomic_add(atm_mass[None],
                                  extent * fuel_gas_mass_f[f])
                    net = extent * fuel_heat_f[f]
                    Tcell[cell] = T + net / params_f32[P_HEAT_CAP]
                    ti.atomic_add(cnt_fire_events[None], 1)
                    ti.atomic_add(cnt_burned_mass[None],
                                  extent * cons * mass_f[fuel])
                    if ignited[cell] == 0:
                        ignited[cell] = 1
                        ti.atomic_add(cnt_ignitions[None], 1)
                    burned = True
                    break
                if not burned:
                    if not found_fuel and no_fuel_row:
                        ti.atomic_add(cnt_no_fuel[None], 1)
                    elif not found_fuel or True:
                        # fuel present but below barrier, or draw missed
                        if found_fuel:
                            ti.atomic_add(cnt_below_barrier[None], 1)
                        elif no_fuel_row:
                            pass

    @ti.kernel
    def k_diffuse():
        w = width
        for cell in range(C):
            y = cell // w
            x = cell - y * w
            total = 0.0
            deg = 0
            if x > 0:
                total += Tcell[cell - 1]
                deg += 1
            if x + 1 < w:
                total += Tcell[cell + 1]
                deg += 1
            if y > 0:
                total += Tcell[cell - w]
                deg += 1
            if y * w + w + x < C and y + 1 < height:
                total += Tcell[cell + w]
                deg += 1
            mean_nb = Tcell[cell]
            if deg > 0:
                mean_nb = total / ti.cast(deg, ti.f32)
            v = Tcell[cell]
            v = v + params_f32[P_DIFFUSION] * (mean_nb - v)
            v = v + params_f32[P_COOLING] * (params_f32[P_T_AMBIENT] - v)
            Tnext[cell] = v

    @ti.kernel
    def k_commit():
        for cell in range(C):
            Tcell[cell] = Tnext[cell]

    @ti.kernel
    def k_damage():
        tol = params_f32[P_TOLERABLE_T]
        w = width
        for i in range(st.n_cap):
            if st.agents["alive"][i] != 0:
                cell = (st.agents["y"][i] * w + st.agents["x"][i])
                if 0 <= cell < C:
                    excess = Tcell[cell] - tol
                    if excess > 0.0:
                        h = st.agents["health"][i] - 0.02 * excess
                        st.agents["health"][i] = ti.max(0.0, h)

    kernels = dict(weather_absorb=k_weather_absorb, fire=k_fire,
                   diffuse=k_diffuse, commit=k_commit, damage=k_damage,
                   take=k_take, put=k_put, ret=ret_val)
    eng = PoolEngine(st, cfg, K, max_compounds, E, width,
                     pool_cid, pool_qty, Tcell, Tnext, ignited,
                     params_f32, params_i32,
                     mass_f, stab_f, rate_f, barrier_f, atom_counts_f,
                     fuel_cid_f, fuel_barrier_f, fuel_heat_f, fuel_cons_f,
                     fuel_ash_f, fuel_ash_qty_f, fuel_gas_mass_f,
                     cnt_evictions, cnt_evicted_mass, cnt_fire_events,
                     cnt_burned_mass, cnt_ignitions, cnt_no_fuel,
                     cnt_below_barrier, cnt_mineralized, atm_mass,
                     kernels, 5)
    eng._chem = chem
    return eng
