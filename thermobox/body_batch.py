"""Array-only CPU body decider. Reference: decide_energy.choose_body.

No random draws occur in kernels. The small Python scatter loop interleaves
integers(4) and normal(means, sigma) exactly as the reference does.
"""
import time
from types import FunctionType
import numpy as np
from numba import njit, prange
from .contracts import (MEM_SLOTS, INV_SLOTS, CELL_WASTE_SLOTS, K_PLACE,
                        K_RECIPE, G_TIMEPREF, G_CARRY, A_IDLE, A_MOVE,
                        A_CONSUME, A_HARVEST, A_OFFER, A_ACCEPT)
from .knowledge import DEFAULT_DECAY
from . import genetics
from .body_fast import planner

ROUTES = 2 * MEM_SLOTS
PLACES = MEM_SLOTS
CANDIDATES = 1 + ROUTES + INV_SLOTS + PLACES + CELL_WASTE_SLOTS + 1 + 1
_GENOMES = np.repeat(np.arange(256, dtype=np.uint8)[:, None], 16, axis=1)
_TIME = np.array([genetics.trait(g, G_TIMEPREF) for g in _GENOMES])
_CARRY = np.array([genetics.trait(g, G_CARRY) for g in _GENOMES])


@njit(cache=True)
def dot(a, b):
    value = 0.
    for e in range(len(a)):
        value += a[e] * b[e]
    return value


@njit(cache=True)
def environment_at(cell, pi, pf, np_, E):
    out = np.zeros(E)
    for p in range(np_):
        if pi[p, 0] == cell and pi[p, 1] >= 2:
            out[pi[p, 1] - 2] = pf[p, 0]
    return out


@njit(cache=True, parallel=True)
def snapshot_kernel(body, birth, x, y, mk, ms, mv, mc, bc, br, ba, bn, bw, bf,
                    recipe_cid, recipe_n, recipe_atoms, recipe_co, mass,
                    params, width, height, E, syn):
    params = params.copy()
    N, L = body.shape
    ri = np.full((N, ROUTES, 3), -1, np.int64)  # cid, kind, recipe
    rf = np.zeros((N, ROUTES, 6))  # n, net, work, confidence, deficit cap, meal cap
    atoms = np.zeros((N, ROUTES, L))
    co = np.zeros((N, ROUTES, E))
    pi = np.zeros((N, PLACES, 3), np.int64)  # cell, resource, cid
    pf = np.zeros((N, PLACES, 3))  # amount, confidence, distance
    counts = np.zeros((N, 3), np.int64)  # routes, places, limiting element
    deficit = np.maximum(2 * birth - body, 0.)
    prices = np.zeros((N, L))
    env = np.zeros((N, E))
    for i in prange(N):
        phi, limiting = np.inf, -1
        for e in range(L):
            if birth[i, e] > 0 and body[i, e] / birth[i, e] < phi:
                phi, limiting = body[i, e] / birth[i, e], e
        params[i, 1] = min(1., phi)
        counts[i, 2] = limiting
        np_ = 0
        for s in range(MEM_SLOTS):
            if mk[i, s] != K_PLACE:
                continue
            cell, resource = ms[i, s] // (E + 2), ms[i, s] % (E + 2)
            if not 0 <= cell < width * height:
                continue
            pi[i, np_, 0], pi[i, np_, 1], pi[i, np_, 2] = cell, resource, int(mv[i, s, 0])
            pf[i, np_, 0] = max(0., float(mv[i, s, 1])) * mc[i, s]
            pf[i, np_, 1] = mc[i, s]
            pf[i, np_, 2] = abs(cell % width - x[i]) + abs(cell // width - y[i])
            np_ += 1
        nr = 0
        witnessed = np.zeros(len(recipe_cid), np.bool_)
        for s in range(MEM_SLOTS):
            cid, rid, conf = bc[i, s], br[i, s], bf[i, s]
            if cid < 0:
                continue
            if conf > 0 and 0 <= rid < len(recipe_cid) and recipe_cid[rid] == cid:
                ri[i, nr] = np.array((cid, 2, rid), np.int64)
                rf[i, nr, :4] = np.array((recipe_n[rid], float(bn[i, s])*recipe_n[rid]*conf,
                                 max(0., float(bw[i, s])*recipe_n[rid]), conf))
                atoms[i, nr] = recipe_atoms[rid]
                co[i, nr] = recipe_co[rid]
                witnessed[rid] = True
            elif rid >= 0:
                continue
            elif cid < E:
                ri[i, nr] = np.array((cid, 0, -1), np.int64)
                rf[i, nr, :4] = np.array((1., 0., 0., 1.))
                atoms[i, nr, cid] = 1.
            elif conf > 0:
                ri[i, nr] = np.array((cid, 1, -1), np.int64)
                rf[i, nr, :4] = np.array((1., float(bn[i, s])*conf, float(bw[i, s]), conf))
                atoms[i, nr] = ba[i, s]
            else:
                continue
            nr += 1
        for s in range(MEM_SLOTS):
            if mk[i, s] != K_RECIPE:
                continue
            raw = float(mv[i, s, 0])
            if not np.isfinite(raw) or raw != np.floor(raw) or not 0 <= raw < len(recipe_cid):
                continue
            rid = int(raw)
            if witnessed[rid] or mc[i, s] <= 0:
                continue
            ri[i, nr] = np.array((recipe_cid[rid], 2, rid), np.int64)
            rf[i, nr, :4] = np.array((recipe_n[rid], float(mv[i, s, 1])*mc[i, s],
                             max(0., float(mv[i, s, 2])), mc[i, s]))
            atoms[i, nr], co[i, nr] = recipe_atoms[rid], recipe_co[rid]
            nr += 1
        # Stable insertion sort by reference (kind, cid-or-recipe), ties keep slots.
        for j in range(1, nr):
            k = j
            while k > 0:
                kind, pkind = ri[i, k, 1], ri[i, k-1, 1]
                key = ri[i, k, 2] if kind == 2 else ri[i, k, 0]
                pkey = ri[i, k-1, 2] if pkind == 2 else ri[i, k-1, 0]
                if kind > pkind or (kind == pkind and key >= pkey):
                    break
                tmpi, tmpf = ri[i, k].copy(), rf[i, k].copy()
                tmpa, tmpc = atoms[i, k].copy(), co[i, k].copy()
                ri[i, k], rf[i, k] = ri[i, k-1], rf[i, k-1]
                atoms[i, k], co[i, k] = atoms[i, k-1], co[i, k-1]
                ri[i, k-1], rf[i, k-1] = tmpi, tmpf
                atoms[i, k-1], co[i, k-1] = tmpa, tmpc
                k -= 1
        for r in range(nr):
            cap = -1.
            for e in range(L):
                if atoms[i, r, e] > 0 and deficit[i, e] > 0:
                    cap = max(cap, deficit[i, e] / atoms[i, r, e])
            rf[i, r, 4], rf[i, r, 5] = cap, 8. / rf[i, r, 0]
        best = np.full(L, np.inf)
        for p in range(np_):
            remembered = environment_at(pi[i, p, 0], pi[i], pf[i], np_, E)
            for r in range(nr):
                if pi[i, p, 2] != ri[i, r, 0] or pf[i, p, 0] <= 0:
                    continue
                q = min(pf[i, p, 0] / rf[i, r, 0], rf[i, r, 5])
                if rf[i, r, 4] >= 0:
                    q = min(q, rf[i, r, 4])
                for e in range(E):
                    if co[i, r, e] > 0:
                        q = min(q, remembered[e] / co[i, r, e])
                if q <= 0:
                    continue
                kept = np.minimum(deficit[i], q * atoms[i, r]) * rf[i, r, 3]
                assembly = syn * dot(kept, mass)
                cost = max(0., pf[i, p, 2] * params[i, 5]
                           + params[i, 3] * params[i, 6] * (pf[i, p, 2] + 2)
                           + assembly - q * rf[i, r, 1])
                for e in range(L):
                    if kept[e] > 0:
                        best[e] = min(best[e], cost / kept[e])
        for e in range(L):
            if best[e] < np.inf:
                prices[i, e] = best[e]
        counts[i, 0], counts[i, 1] = nr, np_
        env[i] = environment_at(int(y[i])*width + int(x[i]), pi[i], pf[i], np_, E)
    return ri, rf, atoms, co, pi, pf, counts, deficit, prices, env, params


@njit(cache=True)
def portfolio_arrays(ri, rf, atoms, co, nr, ids, qty):
    cids = np.unique(ri[:nr, 0])
    G, E = len(cids), co.shape[1]
    inputs = np.zeros((nr, G + E))
    head = np.zeros(G)
    for c in range(G):
        for s in range(len(ids)):
            if ids[s] == cids[c]:
                head[c] = qty[s]  # inventory.contents: last duplicate wins
        for r in range(nr):
            if ri[r, 0] == cids[c]:
                inputs[r, c] = rf[r, 0]
    inputs[:, G:] = co[:nr]
    return cids, inputs, head


@njit(cache=True)
def stock_with(head, env, col=-1, delta=0.):
    stock = np.empty(len(head) + len(env))
    stock[:len(head)], stock[len(head):] = head, env
    if col >= 0:
        stock[col] += delta
    return stock


@njit(cache=True)
def column(cids, cid):
    for c in range(len(cids)):
        if cids[c] == cid:
            return c
    return -1


@njit(cache=True, parallel=True)
def candidate_kernel(ri, rf, atoms, co, pi, pf, counts, deficit, prices, env,
                     params, birth, mass, syn, energy_cap, inv_ids, inv_qty,
                     waste_ids, waste_qty, mate_offsets, mate_ids, mate_cid,
                     mate_qty, base, width, x, y):
    N, L = deficit.shape
    means = np.zeros((N, CANDIDATES))
    sigmas = np.zeros((N, CANDIDATES))
    # act, cid/resource, route-kind, recipe/dy, dx/target; quantities kept f64.
    ai = np.zeros((N, CANDIDATES, 5), np.int64)
    aq = np.zeros((N, CANDIDATES, 2))
    nc = np.zeros(N, np.int64)
    has_trade = np.zeros(N, np.bool_)
    for i in prange(N):
        nr, np_ = counts[i, 0], counts[i, 1]
        gamma, phi, energy, room, move = params[i, 0], params[i, 1], params[i, 2], params[i, 4], params[i, 5]
        cids, inputs, head = portfolio_arrays(ri[i], rf[i], atoms[i], co[i], nr, inv_ids[i], inv_qty[i])
        net, work = rf[i, :nr, 1].copy(), rf[i, :nr, 2].copy()
        delivered = atoms[i, :nr]
        before = planner(stock_with(head, env[i]), inputs, delivered, net, work,
                         deficit[i], prices[i], mass, energy, syn, gamma, energy_cap)
        n = 1
        ai[i, 0, 0], sigmas[i, 0] = A_IDLE, base
        delivers = np.zeros((CANDIDATES, L))
        delays = np.full(CANDIDATES, -1, np.int64)
        for r in range(nr):
            col = column(cids, ri[i, r, 0])
            have = head[col]
            if have <= 0:
                continue
            q = min(have, 8.) / rf[i, r, 0]
            for e in range(co.shape[2]):
                if co[i, r, e] > 0:
                    q = min(q, env[i, e] / co[i, r, e])
            if rf[i, r, 4] >= 0:
                q = min(q, rf[i, r, 4])
            kept = np.minimum(deficit[i], q * atoms[i, r])
            cost = q * rf[i, r, 2] + syn * dot(kept, mass)
            if cost > energy and cost > 0:
                q *= energy / cost
                kept = np.minimum(deficit[i], q * atoms[i, r])
            if q <= 0:
                continue
            gain = q * rf[i, r, 1] - syn * dot(kept, mass)
            stored_gain = gain
            if stored_gain > 0.:
                headroom = max(0., energy_cap - energy)
                if stored_gain > headroom:
                    stored_gain = headroom
            immediate = stored_gain + dot(prices[i], np.minimum(kept, deficit[i]))
            next_e = max(0., energy + gain)
            if next_e > energy_cap:
                next_e = energy_cap
            after = planner(stock_with(head, np.maximum(0., env[i] - q*co[i, r]), col, -q*rf[i, r, 0]),
                            inputs, delivered, net, work, np.maximum(0., deficit[i] - kept),
                            prices[i], mass, next_e, syn, gamma, energy_cap)
            means[i, n], sigmas[i, n] = immediate + gamma*(after-before), base*(1-rf[i, r, 3])
            ai[i, n, :4] = np.array((A_CONSUME, ri[i, r, 0], ri[i, r, 1], ri[i, r, 2]), np.int64)
            aq[i, n, 0], delivers[n], delays[n] = q*rf[i, r, 0], kept, 0
            n += 1
        # Sorted dict keys, last slot wins, including zero quantities.
        own_cids = np.unique(inv_ids[i])
        for cid in own_cids:
            if cid < 0 or column(cids, cid) >= 0:
                continue
            q = 0.
            for s in range(inv_ids.shape[1]):
                if inv_ids[i, s] == cid:
                    q = inv_qty[i, s]
            ai[i, n, :2] = np.array((A_CONSUME, cid), np.int64)
            aq[i, n, 0], sigmas[i, n] = min(q, 8.), base
            ai[i, n, 2] = -1
            n += 1
        bases = np.zeros(PLACES)
        envs = np.zeros((PLACES, co.shape[2]))
        for p in range(np_):
            prev = -1
            for k in range(p):
                if pi[i, k, 0] == pi[i, p, 0]:
                    prev = k
                    break
            if prev >= 0:
                bases[p], envs[p] = bases[prev], envs[prev]
            else:
                envs[p] = environment_at(pi[i, p, 0], pi[i], pf[i], np_, co.shape[2])
                bases[p] = planner(stock_with(head, envs[p]), inputs, delivered, net, work,
                                   deficit[i], prices[i], mass, energy, syn, gamma, energy_cap)
        for p in range(np_):
            q = min(pf[i, p, 0], room, 8.)
            if q <= 0:
                continue
            cell, resource, cid = pi[i, p]
            gain = planner(stock_with(head, envs[p], column(cids, cid), q*phi), inputs, delivered,
                           net, work, deficit[i], prices[i], mass, energy, syn, gamma, energy_cap) - bases[p]
            distance = int(pf[i, p, 2])
            if distance == 0:
                ai[i, n, :3] = np.array((A_HARVEST, resource, 0), np.int64)
                aq[i, n, 0] = q
                means[i, n] = gamma * gain
                if resource >= 2:
                    delivers[n, resource-2], delays[n] = min(q*phi, deficit[i, resource-2]), 1
            else:
                dx, dy = int(np.sign(cell % width-x[i])), int(np.sign(cell // width-y[i]))
                if dx and dy:
                    dy = 0
                ai[i, n, 0], ai[i, n, 3], ai[i, n, 4] = A_MOVE, dy, dx
                means[i, n] = gamma ** (distance+1) * gain - distance * move
            sigmas[i, n] = base*(1-pf[i, p, 1])
            n += 1
        for s in range(waste_ids.shape[1]):
            cid, amount = waste_ids[i, s], waste_qty[i, s]
            if cid < 0:
                continue
            q = min(amount, room, 8.)
            if q > 0:
                gain = planner(stock_with(head, env[i], column(cids, cid), q*phi), inputs, delivered,
                               net, work, deficit[i], prices[i], mass, energy, syn, gamma, energy_cap)
                means[i, n], sigmas[i, n] = gamma*(gain-before), base
                ai[i, n, :3] = np.array((A_HARVEST, cid, 1), np.int64)
                aq[i, n, 0] = q
                n += 1
        useful = np.zeros(len(cids), np.bool_)
        for r in range(nr):
            col = column(cids, ri[i, r, 0])
            if rf[i, r, 1] > 0:
                useful[col] = True
            for e in range(L):
                if atoms[i, r, e] > 0 and deficit[i, e] > 0 and prices[i, e] > 0:
                    useful[col] = True
        best, bg, bh, bj, bq, bqty = 0., -1, -1, -1, 0., 0.
        for j in range(mate_offsets[i], mate_offsets[i+1]):
            for g in own_cids:
                if g < 0:
                    continue
                qh = 0.
                for s in range(inv_ids.shape[1]):
                    if inv_ids[i, s] == g:
                        qh = inv_qty[i, s]
                gcol = column(cids, g)
                for s in range(INV_SLOTS):
                    h, sh = mate_cid[j, s], mate_qty[j, s]
                    hcol = column(cids, h)
                    if h < 0 or h == g or hcol < 0 or not useful[hcol]:
                        continue
                    for fq in (.25, .5, 1.):
                        q = fq * min(qh, 8.)
                        if qh < q:
                            continue
                        for fr in (.25, .5, 1.):
                            r = fr * min(sh, 8.)
                            if r-q > room:
                                continue
                            stock = stock_with(head, env[i])
                            if gcol >= 0:
                                stock[gcol] -= q
                            stock[hcol] += r
                            surplus = planner(stock, inputs, delivered, net, work, deficit[i], prices[i],
                                              mass, energy, syn, gamma, energy_cap) - before
                            if surplus > best:
                                best, bg, bh, bj, bq, bqty = surplus, g, h, mate_ids[j], q, r
        if best > 0:
            means[i, n], ai[i, n, 4] = best, bj
            ai[i, n, :3] = np.array((A_OFFER, bg, bh), np.int64)
            aq[i, n] = np.array((bq, bqty))
            has_trade[i] = True
            n += 1
        # Exploration's direction is drawn later in Python in original RNG order.
        means[i, n], sigmas[i, n], ai[i, n, 0] = -move, base, A_MOVE
        n += 1
        if phi < 1 and gamma < 1:
            per_phi = max(0., np.max(means[i, :n])) / max(phi, 1e-9)
            horizon = gamma / (1-gamma)
            for k in range(n):
                if delays[k] < 0:
                    continue
                new_phi = 1.
                for e in range(L):
                    if birth[i, e] > 0:
                        b = max(0., 2*birth[i, e]-deficit[i, e])
                        new_phi = min(new_phi, (b+delivers[k, e])/birth[i, e])
                d_phi = new_phi - phi
                if d_phi > 0:
                    means[i, k] += gamma ** delays[k] * d_phi * per_phi * horizon
        nc[i] = n
    return means, sigmas, ai, aq, nc, has_trade


# Numba's disk key omits parallel flags: distinct Python names are essential.
def serial_variant(kernel):
    source = kernel.py_func
    f = FunctionType(source.__code__, source.__globals__, source.__name__ + '_serial')
    f.__qualname__, f.__module__ = f.__name__, source.__module__
    return njit(cache=True)(f)


snapshot_serial = serial_variant(snapshot_kernel)
candidate_serial = serial_variant(candidate_kernel)


def prepare(sim, idx):
    """Gather own physiology/beliefs only. NumPy exp preserves reference libm bits."""
    a, cfg = sim.a, sim.cfg
    idx = np.asarray(idx, dtype=np.int64)
    N, E = len(idx), cfg.n_elements
    rows = {k: a[k][idx] for k in ('body', 'body_birth', 'x', 'y', 'm_kind', 'm_subj', 'm_val',
            'body_m_cid', 'body_m_recipe', 'body_m_atoms', 'body_m_net', 'body_m_work', 'inv_cid', 'inv_qty')}
    rows = {k: v.astype(np.int64 if v.dtype.kind in 'iu' else np.float64) for k, v in rows.items()}
    mc = a['m_conf'][idx].astype(np.float64) * np.exp(-DEFAULT_DECAY * np.maximum(
        sim.tick-a['m_stamp'][idx].astype(np.int64), 0).astype(np.float64))
    bf = a['body_m_conf'][idx].astype(np.float64) * np.exp(-DEFAULT_DECAY * np.maximum(
        sim.tick-a['body_m_stamp'][idx].astype(np.int64), 0).astype(np.float64))
    # Exact byte-trait maps, including float32 inventory sum and fallback gene cost.
    params = np.zeros((N, 7))
    params[:, 0] = _TIME[a['genome'][idx, G_TIMEPREF]]
    params[:, 2] = a['energy'][idx]
    params[:, 3] = sim.body_step_work[idx]
    for k in np.flatnonzero(params[:, 3] <= 0):
        i = idx[k]
        params[k, 3] = (cfg.base_metab *
            (.7 + .6 * float(a['genome'][i, 10])/255) + float(genetics.gene_cost(a['genome'][i:i+1])[0]))
    params[:, 4] = np.maximum(0., _CARRY[a['genome'][idx, G_CARRY]]
                              - a['inv_qty'][idx].sum(axis=1).astype(np.float64))
    params[:, 5], params[:, 6] = sim.body_move_work[idx], sim.decide_period
    recipes = getattr(sim, 'body_recipes', [])
    L = len(sim.body_mass)
    rc = np.array([r['cid'] for r in recipes], np.int64)
    rn = np.array([r['n'] for r in recipes], np.float64)
    ra = np.array([r['atoms'] for r in recipes], np.float64).reshape((-1, L))
    re = np.array([r['co'][:E] for r in recipes], np.float64).reshape((-1, E))
    kernel = snapshot_kernel if N >= 256 else snapshot_serial
    snapshots = kernel(rows['body'], rows['body_birth'], rows['x'], rows['y'], rows['m_kind'],
        rows['m_subj'], rows['m_val'], mc, rows['body_m_cid'], rows['body_m_recipe'], rows['body_m_atoms'],
        rows['body_m_net'], rows['body_m_work'], bf, rc, rn, ra, re, sim.body_mass,
        params, cfg.width, cfg.height, E, sim.body_k_syn)
    return rows, snapshots


class BatchSnapshots(dict):
    """Lazy market adapter: retain arrays; build Python views only when requested."""
    def __init__(self, previous=()):
        super().__init__(previous)
        self.locations = {}

    def add(self, sim, idx, rows, snapshots):
        meta = (sim.cfg.n_elements, sim.body_mass, sim.body_k_syn,
                float(getattr(sim, 'body_energy_cap', np.inf)))
        data = (meta, rows, snapshots)
        self.locations.update((int(i), (data, row)) for row, i in enumerate(idx))
        for i in idx:
            self.pop(int(i), None)

    def __contains__(self, key):
        return super().__contains__(key) or key in self.locations

    def __getitem__(self, key):
        if super().__contains__(key):
            return super().__getitem__(key)
        from .decide_energy import BodySnapshot
        (meta, rows, data), row = self.locations[key]
        ri, rf, atoms, co, pi, pf, counts, deficit, prices, env, params = data
        nr = counts[row, 0]
        snap = BodySnapshot.__new__(BodySnapshot)
        snap.i, snap.E = key, meta[0]
        snap.gamma, snap.phi, snap.energy, snap.demand, snap.room, snap.move_work, period = params[row]
        snap.period, snap.limiting = int(period), int(counts[row, 2])
        snap.mass, snap.k_syn, snap.energy_cap = meta[1:]
        snap.deficit, snap.prices, snap.environment = deficit[row], prices[row], env[row]
        cids, snap.consumes, _ = portfolio_arrays(ri[row], rf[row], atoms[row], co[row], nr,
                                                 rows['inv_cid'][row], rows['inv_qty'][row])
        snap.cids = cids.tolist()
        snap.columns = {c: k for k, c in enumerate(snap.cids)}
        snap.delivered = atoms[row, :nr]
        snap.net, snap.upfront = rf[row, :nr, 1], rf[row, :nr, 2]
        snap.cache = {}
        super().__setitem__(key, snap)
        return snap


def prepare_market(sim, members):
    """Freeze missing/dirty portfolios once after moves, harvest and reactions."""
    cache = getattr(sim, '_decide_snaps', None)
    if not isinstance(cache, BatchSnapshots):
        cache = sim._decide_snaps = BatchSnapshots(cache or {})
    dirty = getattr(sim, '_snap_dirty', set())
    idx = np.asarray(members, np.int64)
    sim._body_market_surplus = {}
    if len(idx):
        rows, snapshots = prepare(sim, idx)
        cache.add(sim, idx, rows, snapshots)
        dirty.difference_update(idx.tolist())
        from .decide_energy import inv
        a = sim.a
        groups, jobs = {}, [[] for _ in idx]
        rowmap = {int(i): row for row, i in enumerate(idx)}
        for i in idx:
            cell = int(a['y'][i])*sim.cfg.width+int(a['x'][i])
            groups.setdefault(cell, []).append(int(i))
        for p in idx:
            p = int(p)
            d = sim._offers.get(p, {})
            if d.get('act') not in (A_OFFER, A_ACCEPT) or 'give_cid' not in d:
                continue
            g, h, q, r = int(d['give_cid']), int(d['want_cid']), float(d['give_qty']), float(d['want_qty'])
            if not (0 <= g < sim.chem.n_compounds and 0 <= h < sim.chem.n_compounds
                    and g != h and q > 0 and r > 0 and np.isfinite(q+r)):
                continue
            if float(inv.total_qty(a, p, g)) < q:
                continue
            jobs[rowmap[p]].append(((p, p), g, q, h, r))
            cell = int(a['y'][p])*sim.cfg.width+int(a['x'][p])
            for j in groups[cell]:
                if j != p and float(inv.total_qty(a, j, h)) >= r:
                    jobs[rowmap[j]].append(((p, j), h, r, g, q))
        offsets = np.r_[0, np.cumsum([len(j) for j in jobs])].astype(np.int64)
        flat = [job for agent_jobs in jobs for job in agent_jobs]
        if flat:
            give = np.array([j[1] for j in flat], np.int64)
            q = np.array([j[2] for j in flat])
            get = np.array([j[3] for j in flat], np.int64)
            r = np.array([j[4] for j in flat])
            kernel = market_kernel if len(idx) >= 256 else market_serial
            values = kernel(*snapshots, rows['inv_cid'], rows['inv_qty'], sim.body_mass,
                            sim.body_k_syn, float(getattr(sim, 'body_energy_cap', np.inf)),
                            offsets, give, q, get, r)
            sim._body_market_surplus = {job[0]: float(v) for job, v in zip(flat, values)}


@njit(cache=True, parallel=True)
def market_kernel(ri, rf, atoms, co, pi, pf, counts, deficit, prices, env, params,
                  inv_ids, inv_qty, mass, syn, cap, offsets, give, q, get, r):
    values = np.full(len(give), -np.inf)
    for i in prange(len(counts)):
        if offsets[i] == offsets[i+1]:
            continue
        nr = counts[i, 0]
        cids, inputs, head = portfolio_arrays(ri[i], rf[i], atoms[i], co[i], nr, inv_ids[i], inv_qty[i])
        net, work = rf[i, :nr, 1].copy(), rf[i, :nr, 2].copy()
        before = planner(stock_with(head, env[i]), inputs, atoms[i, :nr], net, work,
                         deficit[i], prices[i], mass, params[i, 2], syn, params[i, 0], cap)
        for j in range(offsets[i], offsets[i+1]):
            have = 0.
            for s in range(inv_ids.shape[1]):
                if inv_ids[i, s] == give[j]:
                    have = inv_qty[i, s]
            if have < q[j] or q[j] < 0 or r[j] < 0:
                continue
            stock = stock_with(head, env[i])
            gcol, hcol = column(cids, give[j]), column(cids, get[j])
            if gcol >= 0:
                stock[gcol] = max(0., stock[gcol]-q[j])
            if hcol >= 0:
                stock[hcol] += r[j]
            values[j] = planner(stock, inputs, atoms[i, :nr], net, work, deficit[i], prices[i],
                                mass, params[i, 2], syn, params[i, 0], cap) - before
    return values


market_serial = serial_variant(market_kernel)


@njit(cache=True, parallel=True)
def sense_partners_kernel(idx, cells, has_cargo, alive, ids, member_order, cell_offsets,
                          cargo_ids, cargo_qty):
    A, N = len(alive), len(idx)
    ci = np.full((A, INV_SLOTS), -1, np.int64)
    cq = np.zeros((A, INV_SLOTS))
    lengths = np.zeros(A, np.int64)
    for j in prange(A):
        n = 0
        for s in range(INV_SLOTS):
            c, q = cargo_ids[j, s], float(cargo_qty[j, s])
            if c < 0 or q <= 0:
                continue
            k = 0
            while k < n and ci[j, k] != c:
                k += 1
            if k == n:
                ci[j, n] = c
                n += 1
            cq[j, k] += q
        for s in range(1, n):
            k = s
            while k > 0 and ci[j, k] < ci[j, k-1]:
                c, q = ci[j, k], cq[j, k]
                ci[j, k], cq[j, k] = ci[j, k-1], cq[j, k-1]
                ci[j, k-1], cq[j, k-1] = c, q
                k -= 1
        lengths[j] = n
    counts = np.zeros(N, np.int64)
    for row in prange(N):
        if not has_cargo[row]:
            continue
        cell = cells[row]
        for k in range(cell_offsets[cell], cell_offsets[cell+1]):
            j = member_order[k]
            if alive[j] != idx[row] and lengths[j]:
                counts[row] += 1
    offsets = np.zeros(N+1, np.int64)
    for row in range(N):
        offsets[row+1] = offsets[row]+counts[row]
    H = offsets[N]
    mi, mq, mids = np.full((H, INV_SLOTS), -1, np.int64), np.zeros((H, INV_SLOTS)), np.zeros(H, np.int64)
    for row in prange(N):
        out = offsets[row]
        if not has_cargo[row]:
            continue
        cell = cells[row]
        for k in range(cell_offsets[cell], cell_offsets[cell+1]):
            j = member_order[k]
            if alive[j] != idx[row] and lengths[j]:
                mi[out], mq[out], mids[out] = ci[j], cq[j], ids[j]
                out += 1
    return offsets, mids, mi, mq


sense_partners_serial = serial_variant(sense_partners_kernel)


def choose_body_batch(sim, idx):
    from .decide_energy import _sense_trade_partners
    started = time.perf_counter()
    idx = np.asarray(idx, dtype=np.int64)
    if not len(idx):
        return {}
    rows, snapshots = prepare(sim, idx)
    a, E = sim.a, sim.cfg.n_elements
    has_cargo = np.any(rows['inv_cid'] >= 0, axis=1)
    alive = np.flatnonzero(a['alive'])
    cells = a['y'][alive].astype(int)*sim.cfg.width + a['x'][alive]
    order = np.argsort(cells, kind='stable')
    cell_offsets = np.r_[0, np.cumsum(np.bincount(cells, minlength=sim.cfg.width*sim.cfg.height))].astype(np.int64)
    cargo_ids, cargo_qty = _sense_trade_partners(a, None, members=alive, packed=True)
    kernel = sense_partners_kernel if len(idx) >= 256 else sense_partners_serial
    offsets, mids, mi, mq = kernel(idx, rows['y']*sim.cfg.width+rows['x'], has_cargo,
        alive, a['id'][alive], order, cell_offsets, cargo_ids, cargo_qty)
    encounters = np.diff(offsets)
    wi = np.full((len(idx), CELL_WASTE_SLOTS), -1, np.int64)
    wq = np.zeros(wi.shape)
    for row, i in enumerate(idx):
        sensed = getattr(sim, 'body_seen_waste', {}).get(int(i), (0, []))
        if sensed[0] == sim.tick:
            for s, (cid, qty) in enumerate(sensed[1]):
                wi[row, s], wq[row, s] = cid, qty
    kernel = candidate_kernel if len(idx) >= 256 else candidate_serial
    result = kernel(*snapshots, rows['body_birth'], sim.body_mass, sim.body_k_syn,
        float(getattr(sim, 'body_energy_cap', np.inf)), rows['inv_cid'], rows['inv_qty'], wi, wq,
        offsets, mids, mi, mq, float(sim.cfg.base_metab),
        sim.cfg.width, rows['x'], rows['y'])
    means, sigmas, ai, aq, nc, trades = result
    cache = getattr(sim, '_decide_snaps', None)
    if cache is not None:
        if not isinstance(cache, BatchSnapshots):
            cache = sim._decide_snaps = BatchSnapshots(cache)
        cache.add(sim, idx, rows, snapshots)
    actions = {}
    for row, i in enumerate(idx):
        if encounters[row]:
            sim.body_encounters += encounters[row]
            if not trades[row]:
                key = 'no_positive_own_offer'
                sim.body_rejections[key] = sim.body_rejections.get(key, 0)+1
        elif has_cargo[row]:
            key = 'no_sensed_partner_cargo'
            sim.body_rejections[key] = sim.body_rejections.get(key, 0)+1
        direction = ((1, 0), (-1, 0), (0, 1), (0, -1))[int(sim.rng.integers(4))]
        n = int(nc[row])
        ai[row, n-1, 3], ai[row, n-1, 4] = direction[1], direction[0]
        winner = int(np.argmax(sim.rng.normal(means[row, :n], sigmas[row, :n])))
        act, cid, kind, rid, target = map(int, ai[row, winner])
        qty, want = map(float, aq[row, winner])
        d = dict(act=act)
        if act == A_MOVE:
            d['dir'] = (target, rid)
        elif act == A_CONSUME:
            d.update(cid=cid, qty=qty)
            if kind == 2:
                d['body_recipe'] = rid
            elif kind >= 0:
                d['route'] = 'nutrient'
        elif act == A_HARVEST:
            d.update(target=('waste', cid) if kind else (('bio', cid) if cid < 2 else ('elem', cid-2)), qty=qty)
        elif act == A_OFFER:
            d.update(give_cid=cid, give_qty=qty, want_cid=kind, want_qty=want, target_id=target)
        actions[int(i)] = d
    seconds = time.perf_counter()-started
    sim.decisions_total += len(idx)
    sim.decision_seconds += seconds
    sim.body_decision_times.append(seconds/len(idx))
    return actions
