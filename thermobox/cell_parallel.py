"""Ordered cell transactions. Only the task cursor is shared by workers.

No fastmath, random global state, Python callbacks, or world reductions in JIT.
All Python effects are replayed in ascending cell order after the barrier.
"""
import ctypes
from pathlib import Path
import numpy as np
from llvmlite import ir, binding
from numba import njit, prange, get_num_threads, types
from numba.core import cgutils
from numba.extending import intrinsic
from .body_batch import (prepare, portfolio_arrays, stock_with, column,
                         serial_variant, _CARRY)
from .body_fast import planner
from .contracts import A_OFFER, A_ACCEPT, A_CONSUME, A_INVEST, A_REST, A_STORE, G_CARRY

MARKET = 0x4D41524B
INTAKE = 0x494E544B

# Numba's np.dot needs scipy, which is absent in the supplied environment.
# Bind the SAME ILP64 OpenBLAS dot that NumPy @ uses, without scipy or a
# Python/GIL callback. Register on every import so disk caches remain relocatable.
_blas_path = next((Path(np.__file__).parent.parent/'numpy.libs').glob('*openblas*.dll'), None)
if _blas_path is None:
    raise ImportError('cell_parallel requires the supplied NumPy ILP64 OpenBLAS runtime')
_blas = ctypes.CDLL(str(_blas_path))
binding.add_symbol('thermobox_cell_ddot64', ctypes.cast(_blas.scipy_cblas_ddot64_, ctypes.c_void_p).value)


@intrinsic
def _numpy_dot(typingctx, a, b):
    assert a.dtype == b.dtype == types.float64 and a.ndim == b.ndim == 1
    sig = types.float64(a, b)
    def codegen(context, builder, signature, args):
        aa = cgutils.create_struct_proxy(signature.args[0])(context, builder, value=args[0])
        bb = cgutils.create_struct_proxy(signature.args[1])(context, builder, value=args[1])
        i64, ptr = ir.IntType(64), ir.DoubleType().as_pointer()
        fn = cgutils.get_or_insert_function(builder.module,
            ir.FunctionType(ir.DoubleType(), [i64, ptr, i64, ptr, i64]), 'thermobox_cell_ddot64')
        one = ir.Constant(i64, 1)
        return builder.call(fn, [builder.extract_value(aa.shape, 0), aa.data, one, bb.data, one])
    return sig, codegen


def cell_rng(seed, tick, phase, cell):
    return np.random.default_rng(np.random.SeedSequence([seed, tick, phase, cell]))


@intrinsic
def _claim(typingctx, array):
    """Atomic fetch-add for a CPU scheduling cursor, never a physics value."""
    sig = types.int64(array)
    def codegen(context, builder, signature, args):
        ary = cgutils.create_struct_proxy(signature.args[0])(context, builder, value=args[0])
        return builder.atomic_rmw('add', ary.data, ir.Constant(ir.IntType(64), 1), 'monotonic')
    return sig, codegen


def layout(sim, groups):
    """Cell CSR, original within-cell order; descending quadratic work priority."""
    cells = np.array(sorted(groups), np.int64)
    lengths = np.array([len(groups[int(c)]) for c in cells], np.int64)
    offsets = np.r_[0, np.cumsum(lengths)].astype(np.int64)
    idx = np.array([i for c in cells for i in groups[int(c)]], np.int64)
    priority = np.argsort(-lengths * lengths, kind='stable').astype(np.int64)
    return cells, offsets, idx, priority


@njit(cache=True)
def _total(ids, qty, cid):
    # np.sum of the masked float32 row: NumPy's eight-item pairwise case.
    values = np.empty(len(ids), qty.dtype)
    n = 0
    for s in range(len(ids)):
        if ids[s] == cid:
            values[n] = qty[s]
            n += 1
    if n == 8:
        return np.float64(((values[0]+values[1])+(values[2]+values[3])) +
                     ((values[4]+values[5])+(values[6]+values[7])))
    total = np.float32(0.)
    for s in range(n):
        total = np.float32(total + values[s])
    return np.float64(total)


@njit(cache=True)
def _remove(ids, qty, age, cid, amount):
    for s in range(len(ids)):
        if ids[s] == cid:
            q = min(amount, np.float64(qty[s]))
            # NumPy 2 weak scalar promotion, just like inventory.remove.
            qty[s] = qty[s] - np.float32(q)
            if qty[s] <= 1e-9:
                ids[s], qty[s], age[s] = -1, 0., 0.
            return q
    return 0.


@njit(cache=True)
def _add(ids, qty, age, cid, amount, old_age):
    if amount <= 0:
        return 0.
    for s in range(len(ids)):
        if ids[s] == cid:
            q0 = qty[s]
            age[s] = (age[s]*q0 + np.float32(old_age*amount)) / (q0+np.float32(amount))
            qty[s] = q0 + np.float32(amount)
            return amount
    for s in range(len(ids)):
        if ids[s] < 0:
            ids[s], qty[s], age[s] = cid, amount, old_age
            return amount
    return 0.


@njit(cache=True)
def _contents(ids, qty):
    # Dict insertion order, last duplicate wins (not total_qty's sum).
    cs, qs = np.empty(len(ids), np.int64), np.zeros(len(ids))
    n = 0
    for s in range(len(ids)):
        c = ids[s]
        if c < 0:
            continue
        k = 0
        while k < n and cs[k] != c:
            k += 1
        if k == n:
            cs[n] = c
            n += 1
        qs[k] = np.float64(qty[s])
    return cs[:n], qs[:n]


@njit(cache=True)
def _combined(ids, qty, p, j):
    cs, qs = np.empty(2*ids.shape[1], np.int64), np.zeros(2*ids.shape[1])
    n = 0
    for agent in (p, j):
        ac, aq = _contents(ids[agent], qty[agent])
        for s in range(len(ac)):
            k = 0
            while k < n and cs[k] != ac[s]:
                k += 1
            if k == n:
                cs[n] = ac[s]
                n += 1
            qs[k] += aq[s]
    return cs[:n], qs[:n]


@njit(cache=True)
def _settle(ids, qty, age, p, j, g, q, h, r):
    before_c, before_q = _combined(ids, qty, p, j)
    pair = np.array([p, j])
    saved_c, saved_q, saved_a = ids[pair].copy(), qty[pair].copy(), age[pair].copy()
    ag, ah = 0., 0.
    for s in range(ids.shape[1]):
        if ids[p, s] == g:
            ag = np.float64(age[p, s])
            break
    for s in range(ids.shape[1]):
        if ids[j, s] == h:
            ah = np.float64(age[j, s])
            break
    gp, gj = 0., 0.
    while gp < q:
        rm = _remove(ids[p], qty[p], age[p], g, q-gp)
        if rm <= 0:
            break
        gp += rm
    while gj < r:
        rm = _remove(ids[j], qty[j], age[j], h, r-gj)
        if rm <= 0:
            break
        gj += rm
    ok = gp >= q and gj >= r
    if ok:
        ok = _add(ids[p], qty[p], age[p], h, gj, ah) == gj
    if ok:
        ok = _add(ids[j], qty[j], age[j], g, gp, ag) == gp
    if ok:
        after_c, after_q = _combined(ids, qty, p, j)
        ok = len(before_c) == len(after_c)
        for k in range(len(before_c)):
            found = False
            for z in range(len(after_c)):
                if before_c[k] == after_c[z]:
                    found = abs(before_q[k]-after_q[z]) <= 1e-9 + 2e-7*abs(after_q[z])
                    break
            ok = ok and found
    if not ok:
        for k, agent in enumerate((p, j)):
            ids[agent], qty[agent], age[agent] = saved_c[k], saved_q[k], saved_a[k]
    return ok, gp, gj


@njit(cache=True)
def _exchange(row, g, q, h, r, data, ids, qty, mass, syn, cap):
    ri, rf, atoms, co, pi, pf, counts, deficit, prices, env, params = data
    nr = counts[row, 0]
    have = 0.
    for s in range(ids.shape[1]):
        if ids[row, s] == g:
            have = np.float64(qty[row, s])
    if have < q or q < 0 or r < 0:
        return -np.inf
    cids, inputs, head = portfolio_arrays(ri[row], rf[row], atoms[row], co[row], nr, ids[row], qty[row])
    net, work = rf[row, :nr, 1].copy(), rf[row, :nr, 2].copy()
    before = planner(stock_with(head, env[row]), inputs, atoms[row, :nr], net, work,
                     deficit[row], prices[row], mass, params[row, 2], syn, params[row, 0], cap)
    stock = stock_with(head, env[row])
    gc, hc = column(cids, g), column(cids, h)
    if gc >= 0:
        stock[gc] = max(0., stock[gc]-q)
    if hc >= 0:
        stock[hc] += r
    return planner(stock, inputs, atoms[row, :nr], net, work, deficit[row], prices[row], mass,
                   params[row, 2], syn, params[row, 0], cap) - before


@njit(cache=True)
def market_cells_one(c, offsets, priority, workers, proposers, poff, offers, amounts, agent_ids, carry, ncomp, data, ids, qty, age, mass, syn, cap, logoff, log_i, log_f, used):
    for pk in range(poff[c], poff[c+1]):
        p = proposers[pk]
        if used[p]:
            continue
        g, h, target = offers[p]
        q, r = amounts[p]
        if not (0 <= g < ncomp and 0 <= h < ncomp and g != h and
                q > 0 and r > 0 and np.isfinite(q+r)) or _total(ids[p], qty[p], g) < q:
            continue
        out = logoff[pk]
        sp = 0.
        evaluated = False
        # Preferred target(s) first, then all others; stable member order.
        for preferred in range(2):
            for j in range(offsets[c], offsets[c+1]):
                if (j == p or used[j] or (agent_ids[j] == target) != (preferred == 0)
                        or _total(ids[j], qty[j], h) < r):
                    continue
                if not evaluated:
                    sp = _exchange(p, g, q, h, r, data, ids, qty, mass, syn, cap)
                    evaluated = True
                sj = _exchange(j, h, r, g, q, data, ids, qty, mass, syn, cap)
                log_i[out, 0:2] = p, j
                log_f[out, 0:2] = sp, sj
                log_i[out, 2] = 1 if sp <= 0 else 2
                if sp > 0 and sj > 0:
                    _, pq = _contents(ids[p], qty[p])
                    _, jq = _contents(ids[j], qty[j])
                    psum, jsum = 0., 0.
                    for value in pq:
                        psum += value
                    for value in jq:
                        jsum += value
                    if psum-q+r > carry[p] or jsum-r+q > carry[j]:
                        log_i[out, 2] = 3
                    else:
                        ok, gp, gj = _settle(ids, qty, age, p, j, g, q, h, r)
                        log_i[out, 2] = 4 if ok else 5
                        log_f[out, 2:4] = gp, gj
                        if ok:
                            used[p], used[j] = True, True
                out += 1
                if used[p]:
                    break
            if used[p]:
                break


@njit(cache=True, parallel=True)
def market_cells(offsets, priority, workers, proposers, poff, offers, amounts, agent_ids, carry, ncomp, data, ids, qty, age, mass, syn, cap, logoff, log_i, log_f):
    cursor = np.zeros(1, np.int64)
    used = np.zeros(len(ids), np.bool_)
    for worker in prange(workers):
        while True:
            task = _claim(cursor)
            if task >= len(priority):
                break
            c = priority[task]
            market_cells_one(c, offsets, priority, workers, proposers, poff, offers, amounts, agent_ids, carry, ncomp, data, ids, qty, age, mass, syn, cap, logoff, log_i, log_f, used)


market_cells_serial = serial_variant(market_cells)


def clear_market(sim, occupants):
    """Array-only clearing, then deterministic Python event/trade replay."""
    groups = {c: m for c, m in occupants.items() if any(i in sim._offers for i in m)}
    cells, offsets, idx, priority = layout(sim, groups)
    if not len(idx):
        return
    rows, data = prepare(sim, idx)
    ids = sim.a['inv_cid'][idx].copy()
    qty = sim.a['inv_qty'][idx].copy()
    age = sim.a['inv_age'][idx].copy()
    offers = np.full((len(idx), 3), -1, np.int64)
    amounts = np.zeros((len(idx), 2))
    proposers, poff, sizes = [], [0], []
    for k, cell in enumerate(cells):
        ps = []
        for row in range(offsets[k], offsets[k+1]):
            d = sim._offers.get(int(idx[row]), {})
            if d.get('act') in (A_OFFER, A_ACCEPT) and 'give_cid' in d:
                target = d.get('target_id')
                if not isinstance(target, (int, np.integer, float, np.floating)) or not np.isfinite(target):
                    target = -1
                elif target != int(target):
                    target = -1
                offers[row] = int(d['give_cid']), int(d['want_cid']), target
                amounts[row] = float(d['give_qty']), float(d['want_qty'])
                ps.append(row)
        order = cell_rng(sim.cfg.seed, sim.tick, MARKET, int(cell)).permutation(len(ps))
        proposers.extend(ps[j] for j in order)
        sizes.extend([offsets[k+1]-offsets[k]] * len(ps))
        poff.append(len(proposers))
    logoff = np.r_[0, np.cumsum(sizes)].astype(np.int64)
    log_i = np.full((int(logoff[-1]), 3), -1, np.int64)
    log_f = np.zeros((len(log_i), 4))
    kernel = market_cells_serial if getattr(sim, 'cell_parallel_serial', False) else market_cells
    kernel(offsets, priority, get_num_threads(), np.array(proposers, np.int64), np.array(poff, np.int64),
           offers, amounts, sim.a['id'][idx], _CARRY[sim.a['genome'][idx, G_CARRY]], sim.chem.n_compounds,
           data, ids, qty, age, sim.body_mass, sim.body_k_syn, float(getattr(sim, 'body_energy_cap', np.inf)),
           logoff, log_i, log_f)
    for field, value in [('inv_cid', ids), ('inv_qty', qty), ('inv_age', age)]:
        sim.a[field][idx] = value
    from .market import Trade
    counts, deficit, prices = data[6:9]
    row_cell = np.repeat(cells, np.diff(offsets))
    for out in np.flatnonzero(log_i[:, 2] >= 0):
        ints, floats = log_i[out], log_f[out]
        p, j, status = map(int, ints)
        i, partner = int(idx[p]), int(idx[j])
        g, h = map(int, offers[p, :2])
        q, r = map(float, amounts[p])
        sp, sj, gp, gj = map(float, floats)
        if status in (1, 2):
            reason = 'proposer_nonpositive' if status == 1 else 'partner_nonpositive'
            sim.body_rejections[reason] = sim.body_rejections.get(reason, 0)+1
            sim._event('body_trade_rejected', i, dict(partner=int(sim.a['id'][partner]), reason=reason,
                       surplus=[sp, sj], q=q, r=r, cids=[g, h]))
        elif status == 3:
            sim.body_rejections['trade_capacity'] = sim.body_rejections.get('trade_capacity', 0)+1
        elif status == 4:
            trade = Trade(int(sim.tick), int(row_cell[p]), int(sim.a['id'][i]),
                          int(sim.a['id'][partner]), g, gp, h, gj)
            record = dict(tick=int(sim.tick), ids=[trade.a_id, trade.b_id], cids=[g, h], quantities=[q, r],
                          surplus=[sp, sj], limiting=[int(counts[p, 2]), int(counts[j, 2])],
                          prices=[prices[p].tolist(), prices[j].tolist()],
                          incoming_deficit_atoms=[float(deficit[p, h]) if h < sim.cfg.n_elements else 0.,
                                                  float(deficit[j, g]) if g < sim.cfg.n_elements else 0.])
            sim.body_trade_log.append(record)
            sim._event('body_trade', i, record)
            sim.trades_window.append(trade)
            sim.trades_total += 1
            sim.exchange_audit.trade(trade)


@njit(cache=True)
def _meal(b, birth, energy, requested, have, stock, route, atoms, co, mass, syn, event):
    n, work, released, heat, dh = route
    if energy < work*event:
        return 0., b.copy(), energy, 0.
    cap = min(requested, have)/n
    for e in range(len(stock)):
        if co[e] > 0:
            cap = min(cap, stock[e]/co[e])
    b = b.copy()
    extent, heat_total = 0., 0.
    while extent < cap:
        q = min(1., cap-extent)
        need = np.maximum(2*birth-b, 0.)
        cuts = np.empty(len(b)+2)
        cuts[0], cuts[1] = 0., q
        nc = 2
        for e in range(len(b)):
            if need[e] > 0 and atoms[e] > 0:
                cut = need[e]/atoms[e]
                if 0 < cut < q:
                    cuts[nc] = cut
                    nc += 1
        cuts = np.sort(cuts[:nc])
        affordable = 0.
        for k in range(nc-1):
            left, right = cuts[k], cuts[k+1]
            if left == right:
                continue
            active = (need > atoms*left) & (atoms > 0)
            slope = work + syn*_numpy_dot(atoms*active, mass)
            at_left = work*left + syn*_numpy_dot(np.minimum(need, atoms*left), mass)
            if energy < at_left:
                break
            affordable = right if slope == 0 else min(right, left+(energy-at_left)/slope)
            if affordable < right:
                break
        q = min(q, affordable)
        if q <= np.finfo(np.float64).eps:
            break
        kept = np.minimum(np.maximum(2*birth-b, 0.), q*atoms)
        assembly = syn*_numpy_dot(kept, mass)
        energy += q*released-q*work-assembly
        b += kept
        heat_total += q*heat+assembly
        extent += q
        if q < 1 and extent < cap and energy <= 0:
            break
    return extent, b, energy, heat_total


@njit(cache=True)
def intake_cells_one(k, cells, offsets, priority, workers, cids, requests, roff, route_ids, routes, atoms, co, moff, mcid, mqty, overflow_offsets, overflow, ids, qty, age, body, birth, energy, stock, waste_cid, waste_qty, mass, syn, event, energy_cap, physical, result_i, result_f, retained):
    cell = cells[k]
    for i in range(offsets[k], offsets[k+1]):
        cid = cids[i]
        if cid < 0 or requests[i] <= 0 or not np.isfinite(requests[i]):
            continue
        have = _total(ids[i], qty[i], cid)
        if have <= 0:
            continue
        selected = -1
        free = np.float64(energy[i])
        for rr in range(roff[i], roff[i+1]):
            rid = route_ids[rr]
            extent, b, e, ht = _meal(body[i], birth[i], free, requests[i], have,
                                   stock[cell], routes[rid], atoms[rid], co[rid], mass, syn, event)
            if extent > np.finfo(np.float64).eps:
                selected = rid
                break
        if selected < 0:
            result_i[i] = -2
            continue
        if e > energy_cap:
            ht += e-energy_cap
            e = energy_cap
        saved_c, saved_q, saved_a = ids[i].copy(), qty[i].copy(), age[i].copy()
        removed = _remove(ids[i], qty[i], age[i], cid, routes[selected, 0]*extent)
        wanted = routes[selected, 0]*extent
        old_stock = stock[cell].copy()
        co_stock = old_stock.astype(np.float64)-extent*co[selected, :stock.shape[1]]
        ok = abs(removed-wanted) <= 1e-12+2e-7*abs(wanted)
        for elem in range(stock.shape[1]):
            tolerance = 32*np.finfo(np.float64).eps*max(1., abs(old_stock[elem]))
            if co_stock[elem] < -tolerance:
                ok = False
        if not ok:
            ids[i], qty[i], age[i] = saved_c, saved_q, saved_a
            continue
        # Two distinct stock assignments preserve storage rounding.
        for elem in range(stock.shape[1]):
            stock[cell, elem] = max(0., co_stock[elem])
        kept = b-body[i]
        for elem in range(stock.shape[1]):
            surplus = max(0., extent*atoms[selected, elem]-kept[elem])
            stock[cell, elem] = np.float64(stock[cell, elem])+surplus
        for m in range(moff[selected], moff[selected+1]):
            c, amount = mcid[m], extent*mqty[m]
            if amount == 0:
                continue
            slot = -1
            for s in range(waste_cid.shape[1]):
                if waste_cid[cell, s] == c:
                    slot = s
                    break
            if slot >= 0:
                waste_qty[cell, slot] = np.float64(waste_qty[cell, slot]) + (amount if physical else np.float64(np.float32(amount)))
            else:
                for s in range(waste_cid.shape[1]):
                    if waste_cid[cell, s] < 0 or waste_qty[cell, s] <= 0:
                        slot = s
                        break
                if slot >= 0:
                    waste_cid[cell, slot] = c
                    waste_qty[cell, slot] = amount if physical else np.float64(np.float32(amount))
                else:
                    overflow[overflow_offsets[i]+m-moff[selected]] = amount
        body[i], energy[i] = b, e
        retained[i] = kept
        result_i[i] = selected
        result_f[i] = extent, free, ht+e-np.float64(energy[i]), removed


@njit(cache=True, parallel=True)
def intake_cells(cells, offsets, priority, workers, cids, requests, roff, route_ids, routes, atoms, co, moff, mcid, mqty, overflow_offsets, overflow, ids, qty, age, body, birth, energy, stock, waste_cid, waste_qty, mass, syn, event, energy_cap, physical, result_i, result_f, retained):
    cursor = np.zeros(1, np.int64)
    for worker in prange(workers):
        while True:
            task = _claim(cursor)
            if task >= len(priority):
                break
            k = priority[task]
            intake_cells_one(k, cells, offsets, priority, workers, cids, requests, roff, route_ids, routes, atoms, co, moff, mcid, mqty, overflow_offsets, overflow, ids, qty, age, body, birth, energy, stock, waste_cid, waste_qty, mass, syn, event, energy_cap, physical, result_i, result_f, retained)


intake_cells_serial = serial_variant(intake_cells)


def consume_body(sim, actions):
    """Physical body intake; merge records and other consumption-phase actions."""
    a, E = sim.a, sim.cfg.n_elements
    groups, all_actions = {}, {}
    for i, d in actions.items():
        if not a['alive'][i]:
            continue
        cell = sim._cell(i)
        all_actions.setdefault(cell, []).append((i, d))
        if d['act'] == A_CONSUME:
            groups.setdefault(cell, []).append(i)
    cells, offsets, idx, priority = layout(sim, groups)
    routes, route_lookup, route_ids, roff = [], {}, [], [0]
    cids, requests, osizes = [], [], []
    # Chemistry can discover new categorical compounds. Do this once, serially,
    # in the same fixed cell/action order as effect replay.
    for i in idx:
        d = actions[int(i)]
        cid, request = d.get('cid', sim.food_cid), float(d.get('qty', 8))
        valid = (isinstance(cid, (int, np.integer)) and 0 <= cid < sim.chem.n_compounds
                 and np.isfinite(request) and request > 0)
        rs = []
        if valid and _total(a['inv_cid'][i], a['inv_qty'][i], int(cid)) > 0:
            rs = sim._body_routes(int(cid))
            if d.get('route') == 'nutrient':
                rs = [r for r in rs if r['nutrient']]
            elif 'body_recipe' in d:
                rs = [r for r in rs if r['key'] == sim.body_recipes[int(d['body_recipe'])]['key']]
            else:
                rs = sorted(rs, key=lambda r: (-r['net']/r['n'], r['key']))
        cids.append(int(cid) if valid else -1)
        requests.append(request)
        for route in rs:
            key = (int(cid), route['key'])
            if key not in route_lookup:
                route_lookup[key] = len(routes)
                routes.append(route)
            route_ids.append(route_lookup[key])
        roff.append(len(route_ids))
        osizes.append(max((len(r['molecular']) for r in rs), default=0))
    moff, mcid, mqty = [0], [], []
    for route in routes:
        for c, q in route['molecular'].items():
            mcid.append(c)
            mqty.append(q)
        moff.append(len(mcid))
    ov_off = np.r_[0, np.cumsum(osizes)].astype(np.int64)
    overflow = np.zeros(int(ov_off[-1]))
    ri, rf, kept = np.full(len(idx), -1, np.int64), np.zeros((len(idx), 4)), np.zeros((len(idx), a['body'].shape[1]))
    if len(idx):
        fields = ('inv_cid', 'inv_qty', 'inv_age', 'body', 'body_birth', 'energy')
        rows = [a[k][idx].copy() for k in fields]
        rt = np.array([[r[k] for k in ('n', 'work', 'released', 'heat', 'dh')] for r in routes]).reshape(-1, 5)
        atoms = np.array([r['atoms'] for r in routes]).reshape(-1, a['body'].shape[1])
        co = np.array([r['co'] for r in routes]).reshape(-1, a['body'].shape[1])
        kernel = intake_cells_serial if getattr(sim, 'cell_parallel_serial', False) else intake_cells
        kernel(cells, offsets, priority, get_num_threads(), np.array(cids, np.int64), np.array(requests),
               np.array(roff, np.int64), np.array(route_ids, np.int64), rt, atoms, co,
               np.array(moff, np.int64), np.array(mcid, np.int64), np.array(mqty), ov_off, overflow,
               *rows, sim.eco.stock, sim.eco.waste_cid, sim.eco.waste_qty, sim.body_mass, sim.body_k_syn,
               float(getattr(sim.eco, 'reaction_event_parcels', 1.)), float(getattr(sim, 'body_energy_cap', np.inf)),
               bool(getattr(sim.eco, 'physical_units', False)), ri, rf, kept)
        for key, value in zip(fields, rows):
            if key != 'body_birth':
                a[key][idx] = value
    rowmap = {int(i): row for row, i in enumerate(idx)}
    for cell in sorted(all_actions):
        observations = []
        for i, d in all_actions[cell]:
            if d['act'] == A_CONSUME:
                row = rowmap[i]
                rid = int(ri[row])
                if rid == -2:
                    key = 'intake_supply_or_work'
                    sim.body_rejections[key] = sim.body_rejections.get(key, 0)+1
                if rid < 0:
                    continue
                route, cid = routes[rid], int(cids[row])
                extent, free, heat, removed = map(float, rf[row])
                for m, c in enumerate(route['molecular']):
                    amount = float(overflow[ov_off[row]+m])
                    if amount:
                        key = (cell, int(c))
                        sim.eco.overflow[key] = float(sim.eco.overflow.get(key, 0.))+amount
                sim.energy_heat += heat
                sim.exchange_audit.discard(int(a['id'][i]), cid, removed)
                if not hasattr(sim, '_consumed_by_good'):
                    sim._consumed_by_good = {}
                sim._consumed_by_good[cid] = sim._consumed_by_good.get(cid, 0.)+removed
                sim._record_body_intake(i, cid, route, free)
                sim._body_refresh(np.array([i]))
                sim._event('body_intake', i, dict(cid=cid, extent=extent,
                           route='nutrient' if route['nutrient'] else 'energy',
                           net_energy=float(a['energy'][i])-free, retained=kept[row].tolist()))
                observations.append((i, cid))
            elif d['act'] == A_INVEST:
                sim._learn_props(observations)
                observations = []
                sim._invest(i, d)
            elif d['act'] in (A_REST, A_STORE):
                a['health'][i] = min(1, float(a['health'][i])+0.003)
        sim._learn_props(observations)
