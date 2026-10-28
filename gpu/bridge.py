"""Bounded deferred chemistry. Only sync() crosses the host/device boundary.

Requests describe an agent identity and up to two carried compound selectors.
They are revalidated against CURRENT cargo/energy when the host services them.
No inventory or energy is reserved while a request waits. Overflow is counted,
not overwritten. This deliberately makes chemistry cadence depend on sync_every.
"""
import numpy as np
import taichi as ti

from thermobox.contracts import A_REACT, A_EXPLORE, INV_SLOTS


class ChemistryBridge:
    def __init__(self, sim, per_tick=64, capacity=4096):
        if per_tick < 1 or capacity < 1:
            raise ValueError("chemistry queue limits must be positive")
        self.sim, self.st, self.chem = sim, sim.st, sim.chem
        self.per_tick, self.capacity = int(per_tick), int(capacity)
        self.requests = ti.field(ti.i32, shape=(capacity, 6))
        self.count = ti.field(ti.i32, shape=())
        self.dropped = ti.field(ti.i32, shape=())
        self.applied = 0
        self.stale = 0
        self.serviced = 0
        st, requests = self.st, self.requests
        count, dropped = self.count, self.dropped
        period = sim.decide_period
        n, tile = st.n_cap, 256
        tiles = (n + tile - 1) // tile
        tile_count = ti.field(ti.i32, shape=(tiles,))
        offsets = ti.field(ti.i32, shape=(tiles + 1,))
        base = ti.field(ti.i32, shape=())
        allowed = ti.field(ti.i32, shape=())
        ints = ti.field(ti.i32, shape=(capacity, INV_SLOTS + 2))
        floats = ti.field(ti.f32, shape=(capacity, 1 + 2 * INV_SLOTS))
        a = st.agents
        limit = self.per_tick

        @ti.func
        def eligible(i, tick):
            act = a['last_action'][i]
            return (a['alive'][i] != 0 and (tick + a['id'][i]) % period == 0
                    and (act == A_REACT or act == A_EXPLORE))

        @ti.kernel
        def k_count(tick: ti.i32):
            for t in range(tiles):
                hits = 0
                for i in range(t * tile, ti.min(n, (t + 1) * tile)):
                    if eligible(i, tick):
                        hits += 1
                tile_count[t] = hits

        @ti.kernel
        def k_prefix():
            base[None] = count[None]
            offsets[0] = 0
            ti.loop_config(serialize=True)
            for t in range(tiles):
                offsets[t + 1] = offsets[t] + tile_count[t]
            total = offsets[tiles]
            allowed[None] = ti.min(total, ti.min(limit, capacity - base[None]))
            count[None] += allowed[None]
            dropped[None] += total - allowed[None]

        @ti.kernel
        def k_collect(tick: ti.i32):
            for t in range(tiles):
                rank = offsets[t]
                for i in range(t * tile, ti.min(n, (t + 1) * tile)):
                    if eligible(i, tick):
                        if rank < allowed[None]:
                            q = base[None] + rank
                            requests[q, 0] = i
                            requests[q, 1] = a['id'][i]
                            requests[q, 2] = tick
                            requests[q, 3] = a['last_action'][i]
                            first, second = -1, -1
                            for s in range(INV_SLOTS):
                                if a['inv_cid'][i, s] >= 0 and a['inv_qty'][i, s] > 0.05:
                                    if first < 0:
                                        first = a['inv_cid'][i, s]
                                    elif second < 0 and a['inv_cid'][i, s] != first:
                                        second = a['inv_cid'][i, s]
                            requests[q, 4] = first
                            requests[q, 5] = second
                        rank += 1

        @ti.kernel
        def k_pack():
            for q in range(count[None]):
                i = requests[q, 0]
                ints[q, 0] = a['id'][i]
                ints[q, 1] = a['alive'][i]
                floats[q, 0] = a['energy'][i]
                for s in range(INV_SLOTS):
                    ints[q, s + 2] = a['inv_cid'][i, s]
                    floats[q, s + 1] = a['inv_qty'][i, s]
                    floats[q, s + 1 + INV_SLOTS] = a['inv_age'][i, s]

        @ti.kernel
        def k_apply(number: ti.i32, heat: ti.f32):
            for q in range(number):
                i = requests[q, 0]
                if a['alive'][i] != 0 and a['id'][i] == ints[q, 0]:
                    a['energy'][i] = floats[q, 0]
                    for s in range(INV_SLOTS):
                        a['inv_cid'][i, s] = ints[q, s + 2]
                        a['inv_qty'][i, s] = floats[q, s + 1]
                        a['inv_age'][i, s] = floats[q, s + 1 + INV_SLOTS]
            st.scalars[0] += heat
            count[None] = 0

        self._count, self._prefix, self._collect = k_count, k_prefix, k_collect
        self._pack, self._apply = k_pack, k_apply
        self._ints, self._floats = ints, floats

    def collect(self, tick):
        self._count(int(tick))
        self._prefix()
        self._collect(int(tick))

    def _reaction(self, row, request):
        """Host transaction. Reject unrepresentable products before any payment."""
        cids, qty, ages, energy = row
        cargo = {}
        for c, q in zip(cids, qty):
            if c >= 0 and q > 0:
                cargo[int(c)] = cargo.get(int(c), 0.0) + float(q)
        selectors = sorted({int(c) for c in request[4:6] if c >= 0 and cargo.get(int(c), 0) > .05})
        if not selectors:
            return None
        seed = np.random.SeedSequence([self.sim.cfg.seed & 0xffffffff,
                                     int(request[1]), int(request[2])])
        rng = np.random.default_rng(seed)
        candidates = self.chem.candidate_reactions(selectors, rng)
        if self.chem.n_compounds > self.sim.tables.max_compounds:
            raise ValueError("chemistry exceeded max_compounds; increase cfg.gpu_max_compounds")
        feasible = [r for r in candidates if all(cargo.get(c, 0) > .05 for c in r.consumes)]
        # Structural preference without using the reaction's hidden energy truth.
        rng.shuffle(feasible)
        feasible.sort(key=lambda r: max(len(self.chem.graph(c)[0]) for c in r.produces), reverse=True)
        for rxn in feasible:
            extent = min(1.0, *(cargo.get(c, 0) / q for c, q in rxn.consumes.items()))
            if extent <= .05:
                continue
            delta = extent * (sum(self.chem.exergy_value(c) * q for c, q in rxn.produces.items())
                              - sum(self.chem.exergy_value(c) * q for c, q in rxn.consumes.items()))
            explore_cost = .5 * self.sim.cfg.base_metab if request[3] == A_EXPLORE else 0.0
            work = max(0.0, rxn.barrier * extent, rxn.dG * extent, delta) + explore_cost
            if energy < work:
                continue
            result = self.chem.react({c: q / extent for c, q in cargo.items()}, rxn, work / extent)
            if not result.ok:
                continue
            after = dict(cargo)
            for c, q in result.consumed.items():
                after[c] -= q * extent
            for c, q in result.produced.items():
                after[c] = after.get(c, 0.0) + q * extent
            after = {c: q for c, q in after.items() if q > 1e-9}
            if len(after) > INV_SLOTS:
                continue
            old_mass = sum(self.chem.mass(c) * q for c, q in cargo.items())
            new_mass = sum(self.chem.mass(c) * q for c, q in after.items())
            if not np.isclose(old_mass, new_mass, rtol=1e-9, atol=1e-7):
                raise ArithmeticError("reaction failed mass conservation")
            out_c = np.full(INV_SLOTS, -1, np.int32)
            out_q = np.zeros(INV_SLOTS, np.float32)
            out_a = np.zeros(INV_SLOTS, np.float32)
            for s, (c, q) in enumerate(sorted(after.items())):
                out_c[s], out_q[s] = c, q
                old = np.flatnonzero(cids == c)
                if len(old):
                    out_a[s] = ages[old[0]]
            # Chem's signed formation convention differs from usable exergy.
            # Keep products as fuel and dissipate work minus stored exergy gain,
            # exactly as the CPU Sim adapter does (no double-credit of released).
            new_chemical = sum(self.chem.exergy_value(int(c)) * float(q)
                               for c, q in zip(out_c, out_q) if c >= 0)
            old_chemical = sum(self.chem.exergy_value(c) * q for c, q in cargo.items())
            # Pay the actual f32 product gain as well as ideal graph work.
            # Rounding the energy store upward could otherwise underpay a
            # small endothermic rewrite by one energy-store ULP.
            required = max(work, new_chemical - old_chemical, 0.0)
            if required > energy:
                continue
            target = max(0.0, energy - required)
            new_energy = np.float32(target)
            if float(new_energy) > target:
                new_energy = np.nextafter(new_energy, np.float32(0.0))
            heat = energy - float(new_energy) + old_chemical - new_chemical
            if heat < -1e-5:
                raise ArithmeticError("reaction created unaccounted exergy")
            return (out_c, out_q, out_a, float(new_energy)), max(0.0, heat)
        return None

    def sync(self):
        number = int(self.count[None])
        if not number:
            return 0
        self._pack()
        req = self.requests.to_numpy()
        ints, floats = self._ints.to_numpy(), self._floats.to_numpy()
        current, changed = {}, {}
        heat, successes = 0.0, 0
        for q in range(number):
            row, ident = map(int, req[q, :2])
            if ints[q, 1] == 0 or ints[q, 0] != ident:
                self.stale += 1
                continue
            if row not in current:
                current[row] = (ints[q, 2:].copy(), floats[q, 1:9].copy(),
                                floats[q, 9:17].copy(), float(floats[q, 0]))
            result = self._reaction(current[row], req[q])
            if result is not None:
                current[row], loss = result
                changed[row] = (ident, current[row])
                successes += 1
                heat += loss
        # Table updates precede any publication of new compound IDs to agents.
        self.sim.refresh_tables()
        for q, (row, (ident, value)) in enumerate(changed.items()):
            cids, qty, ages, energy = value
            req[q, 0] = row
            ints[q, 0] = ident
            ints[q, 2:] = cids
            floats[q, 0] = energy
            floats[q, 1:9], floats[q, 9:17] = qty, ages
        if changed:
            self.requests.from_numpy(req)
            self._ints.from_numpy(ints)
            self._floats.from_numpy(floats)
        self._apply(len(changed), heat)
        self.applied += successes
        self.serviced += number
        return successes
