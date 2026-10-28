"""Numpy/CPU float32 reference for gpu/k_pool.py — same per-tick math.

Covers the ported subset only: tabled lumps, weathering/absorption at the
shared retention law, scored eviction (mineralise-to-own-cell variant),
linearised fire rows with the same counter-RNG draw, T diffusion+cooling,
health damage hook, and the same counters. Host chemistry search is out of
scope here (see k_pool.discover_fire_rows).
"""
import numpy as np

from gpu.rng import ref_uniform

STREAM_FIRE = 900


class RefPool:
    def __init__(self, n_cells, E, width, K=8, ignition_T=1.6,
                 tolerable_T=2.0, heat_cap=6.0, cooling_rate=0.05,
                 diffusion_rate=0.10, dust_floor=0.05, burn_cap=2.0,
                 ox_per_tick=3.0, t_ambient=1.0, ox_cid=0, seed=1,
                 width_height=None, n_waste_slots=4):
        self.C, self.E, self.W = n_cells, E, width
        self.H = int(width_height) if width_height else n_cells // width
        self.K = int(K)
        self.ignition_T = np.float32(ignition_T)
        self.tolerable_T = np.float32(tolerable_T)
        self.heat_cap = np.float32(heat_cap)
        self.cooling_rate = np.float32(cooling_rate)
        self.diffusion_rate = np.float32(diffusion_rate)
        self.dust_floor = np.float32(dust_floor)
        self.burn_cap = np.float32(burn_cap)
        self.ox_per_tick = np.float32(ox_per_tick)
        self.t_ambient = np.float32(t_ambient)
        self.ox_cid = int(ox_cid)
        self.seed = int(seed)
        self.pool_cid = np.full((n_cells, K), -1, dtype=np.int32)
        self.pool_qty = np.zeros((n_cells, K), dtype=np.float32)
        self.T = np.full(n_cells, np.float32(t_ambient), dtype=np.float32)
        self.atm_mass = np.float32(0.0)
        # host property tables (float32)
        self.mass = {}
        self.stab = {}
        self.rate = {}
        self.barrier = {}
        self.atoms = {}
        self.fire_rows = []  # dicts: fuel/barrier/heat_per/consume/ash/...
        self.evictions = 0
        self.evicted_mass = 0.0
        self.fire_events = 0
        self.burned_mass = 0.0
        self.ignitions = 0
        self._ignited = np.zeros(n_cells, dtype=bool)
        self.no_fuel = 0
        self.below_barrier = 0
        self.mineralized = 0.0
        # eco stock mirror for mass accounting (device writes there)
        self.stock_add = np.zeros((n_cells, E), dtype=np.float64)

    # ---- tables ----
    def set_compound(self, cid, mass, stab, rate, barrier, counts):
        self.mass[int(cid)] = np.float32(mass)
        self.stab[int(cid)] = np.float32(stab)
        self.rate[int(cid)] = np.float32(rate)
        self.barrier[int(cid)] = np.float32(barrier)
        self.atoms[int(cid)] = np.asarray(counts, dtype=np.float32)

    def _ret(self, cid, T):
        r = float(self.rate[int(cid)])
        b = float(self.barrier[int(cid)])
        T = float(T)
        if T <= 0:
            return np.float32(0.0)
        arg = np.clip(b * (1.0 - 1.0 / max(T, 1e-12)), -80.0, 8.0)
        return np.float32(np.exp(-r * np.exp(arg)).astype(np.float64))

    def _score(self, cid, qty):
        return (float(self.mass[int(cid)]) * float(qty)
                * (float(self.stab[int(cid)]) + 0.05))

    def _mineralize(self, cell, cid, qty):
        if qty > 0:
            self.stock_add[cell] += (
                self.atoms[int(cid)] * np.float32(qty)).astype(np.float64)
            self.mineralized += float(self.mass[int(cid)]) * float(qty)

    def put(self, cell, cid, qty):
        cell, cid = int(cell), int(cid)
        qty = np.float32(qty)
        if qty <= 0:
            return np.float32(0.0)
        row = self.pool_cid[cell]
        m = (row == cid)
        if np.any(m):
            self.pool_qty[cell, m] += qty
            return qty
        empty = (row < 0) | (self.pool_qty[cell] <= 0)
        if np.any(empty):
            s = int(np.flatnonzero(empty)[0])
            self.pool_cid[cell, s] = cid
            self.pool_qty[cell, s] = qty
            return qty
        scores = np.array([self._score(c, q) for c, q in
                           zip(row, self.pool_qty[cell])])
        v = int(np.argmin(scores))
        vc, vq = int(row[v]), float(self.pool_qty[cell, v])
        self._mineralize(cell, vc, np.float32(vq))
        self.evictions += 1
        self.evicted_mass += float(self.mass[vc]) * vq
        self.pool_cid[cell, v] = cid
        self.pool_qty[cell, v] = qty
        return qty

    def take(self, cell, cid, qty):
        cell, cid = int(cell), int(cid)
        for s in range(self.K):
            if self.pool_cid[cell, s] == cid:
                cur = float(self.pool_qty[cell, s])
                got = min(float(qty), cur)
                if cur - got <= 1e-9:
                    self.pool_qty[cell, s] = np.float32(0.0)
                    self.pool_cid[cell, s] = -1
                else:
                    self.pool_qty[cell, s] = np.float32(cur - got)
                return np.float32(got)
        return np.float32(0.0)

    def step(self, tick, waste_cid=None, waste_qty=None):
        # (a) weathering
        for cell in range(self.C):
            T = self.T[cell]
            for s in range(self.K):
                cid = int(self.pool_cid[cell, s])
                q = self.pool_qty[cell, s]
                if cid >= 0 and q > 0:
                    new_q = np.float32(float(q) * float(self._ret(cid, T)))
                    self.pool_qty[cell, s] = new_q
                    self._mineralize(cell, cid, np.float32(float(q) - float(new_q)))
                    if new_q <= 1e-9:
                        self.pool_qty[cell, s] = np.float32(0.0)
                        self.pool_cid[cell, s] = -1
            # (b) absorption
            if waste_cid is not None:
                for w in range(waste_cid.shape[1]):
                    cid = int(waste_cid[cell, w])
                    q = float(waste_qty[cell, w])
                    if cid >= 0 and q > 0:
                        move = q * (1.0 - float(self._ret(cid, self.T[cell])))
                        if move > 1e-9:
                            if (np.float32(move) < self.dust_floor
                                    and not np.any(self.pool_cid[cell] == cid)):
                                continue
                            take = min(move, q)
                            waste_qty[cell, w] = np.float32(q - take)
                            if q - take <= 0:
                                waste_cid[cell, w] = -1
                                waste_qty[cell, w] = np.float32(0.0)
                            self.put(cell, cid, np.float32(take))
        # (c) fire
        for cell in range(self.C):
            T = float(self.T[cell])
            if T >= float(self.ignition_T):
                found = False
                burned = False
                any_fuel = False
                for f, row in enumerate(self.fire_rows):
                    fuel = int(row["fuel"])
                    have = float(self.pool_qty[cell][self.pool_cid[cell] == fuel].sum())
                    if have <= 0:
                        continue
                    any_fuel = True
                    found = True
                    bar = float(row["barrier"])
                    if T < max(bar, float(self.ignition_T)):
                        continue
                    rate = float(np.exp(np.clip(-bar / max(T, 1e-12), -80.0, 80.0)))
                    u = float(ref_uniform(self.seed, tick, cell, STREAM_FIRE + f))
                    if u >= rate:
                        continue
                    cons = float(row.get("consume", 1.0))
                    extent = min(float(self.burn_cap), have / max(cons, 1e-9))
                    extent = min(extent, float(self.ox_per_tick))
                    if extent <= 1e-6:
                        continue
                    self.take(cell, fuel, np.float32(extent * cons))
                    if int(row.get("ash", -1)) >= 0:
                        self.put(cell, int(row["ash"]),
                                 np.float32(extent * float(row.get("ash_qty", 0.0))))
                    self.atm_mass = np.float32(
                        float(self.atm_mass) + extent * float(row.get("gas_mass", 0.0)))
                    net = extent * float(row["heat_per"])
                    self.T[cell] = np.float32(T + net / float(self.heat_cap))
                    self.fire_events += 1
                    self.burned_mass += extent * cons * float(self.mass[fuel])
                    if not self._ignited[cell]:
                        self._ignited[cell] = True
                        self.ignitions += 1
                    burned = True
                    break
                if not burned:
                    if not any_fuel and not found:
                        self.no_fuel += 1
                    elif found:
                        self.below_barrier += 1
        # (d) diffusion + cooling (gather)
        Tn = self.T.copy()
        T2 = self.T.reshape(self.H, self.W).astype(np.float64)
        Tn2 = T2.copy()
        lap = np.zeros_like(T2)
        deg = np.zeros_like(T2)
        lap[:, 1:] += T2[:, :-1]
        lap[:, :-1] += T2[:, 1:]
        deg[:, 1:] += 1
        deg[:, :-1] += 1
        lap[1:, :] += T2[:-1, :]
        lap[:-1, :] += T2[1:, :]
        deg[1:, :] += 1
        deg[:-1, :] += 1
        mean_nb = np.divide(lap, np.maximum(deg, 1), out=T2.copy(), where=deg > 0)
        Tn2 += float(self.diffusion_rate) * (mean_nb - Tn2)
        Tn2 += float(self.cooling_rate) * (float(self.t_ambient) - Tn2)
        self.T = Tn2.reshape(-1).astype(np.float32)

    def damage(self, alive, health, xs, ys):
        for i in np.flatnonzero(alive):
            cell = int(ys[i]) * self.W + int(xs[i])
            excess = float(self.T[cell]) - float(self.tolerable_T)
            if excess > 0:
                health[i] = max(0.0, float(health[i]) - 0.02 * excess)
