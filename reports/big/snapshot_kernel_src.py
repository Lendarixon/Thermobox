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
