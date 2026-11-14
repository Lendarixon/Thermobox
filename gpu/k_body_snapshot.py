import taichi as ti
import numpy as np

BIG = 1e300
R = 64
P = 32
M = 32


@ti.kernel
def _snapshot_kernel(
    body: ti.types.ndarray(dtype=ti.f64, ndim=2),
    birth: ti.types.ndarray(dtype=ti.f64, ndim=2),
    x: ti.types.ndarray(dtype=ti.i32, ndim=1),
    y: ti.types.ndarray(dtype=ti.i32, ndim=1),
    mk: ti.types.ndarray(dtype=ti.i32, ndim=2),
    ms: ti.types.ndarray(dtype=ti.i32, ndim=2),
    mv: ti.types.ndarray(dtype=ti.f64, ndim=3),
    mc: ti.types.ndarray(dtype=ti.f64, ndim=2),
    bc: ti.types.ndarray(dtype=ti.i32, ndim=2),
    br: ti.types.ndarray(dtype=ti.i32, ndim=2),
    ba: ti.types.ndarray(dtype=ti.f64, ndim=3),
    bn: ti.types.ndarray(dtype=ti.f64, ndim=2),
    bw: ti.types.ndarray(dtype=ti.f64, ndim=2),
    bf: ti.types.ndarray(dtype=ti.f64, ndim=2),
    rc: ti.types.ndarray(dtype=ti.i32, ndim=1),
    rn: ti.types.ndarray(dtype=ti.f64, ndim=1),
    ra: ti.types.ndarray(dtype=ti.f64, ndim=2),
    re: ti.types.ndarray(dtype=ti.f64, ndim=2),
    mass: ti.types.ndarray(dtype=ti.f64, ndim=1),
    pout: ti.types.ndarray(dtype=ti.f64, ndim=2),
    ri: ti.types.ndarray(dtype=ti.i32, ndim=3),
    rf: ti.types.ndarray(dtype=ti.f64, ndim=3),
    atoms: ti.types.ndarray(dtype=ti.f64, ndim=3),
    co: ti.types.ndarray(dtype=ti.f64, ndim=3),
    pi: ti.types.ndarray(dtype=ti.i32, ndim=3),
    pf: ti.types.ndarray(dtype=ti.f64, ndim=3),
    counts: ti.types.ndarray(dtype=ti.i32, ndim=2),
    deficit: ti.types.ndarray(dtype=ti.f64, ndim=2),
    prices: ti.types.ndarray(dtype=ti.f64, ndim=2),
    env: ti.types.ndarray(dtype=ti.f64, ndim=2),
    rem: ti.types.ndarray(dtype=ti.f64, ndim=2),
    wit: ti.types.ndarray(dtype=ti.i32, ndim=2),
    width: ti.i32,
    height: ti.i32,
    E: ti.i32,
    syn: ti.f64,
):
    for i in range(body.shape[0]):
        L: ti.i32 = body.shape[1]
        T: ti.i32 = rc.shape[0]
        phi: ti.f64 = BIG
        limiting: ti.i32 = -1
        for e in range(L):
            deficit[i, e] = 2.0 * birth[i, e] - body[i, e]
            if deficit[i, e] < 0.0:
                deficit[i, e] = 0.0
        for e in range(L):
            if birth[i, e] > 0.0:
                v: ti.f64 = body[i, e] / birth[i, e]
                if v < phi:
                    phi = v
                    limiting = e
        if phi < 1.0:
            pout[i, 1] = phi
        else:
            pout[i, 1] = 1.0
        counts[i, 2] = limiting
        np_: ti.i32 = 0
        for s in range(32):
            if mk[i, s] != 4:
                continue
            cell: ti.i32 = ms[i, s] // (E + 2)
            resource: ti.i32 = ms[i, s] % (E + 2)
            if cell < 0 or cell >= width * height:
                continue
            pi[i, np_, 0] = cell
            pi[i, np_, 1] = resource
            pi[i, np_, 2] = ti.cast(mv[i, s, 0], ti.i32)
            amt: ti.f64 = mv[i, s, 1]
            if amt < 0.0:
                amt = 0.0
            pf[i, np_, 0] = amt * mc[i, s]
            pf[i, np_, 1] = mc[i, s]
            cx: ti.i32 = cell % width
            cy: ti.i32 = cell // width
            dx: ti.i32 = cx - x[i]
            if dx < 0:
                dx = -dx
            dy: ti.i32 = cy - y[i]
            if dy < 0:
                dy = -dy
            pf[i, np_, 2] = ti.cast(dx + dy, ti.f64)
            np_ += 1
        nr: ti.i32 = 0
        witn: ti.i32 = 0
        for s in range(32):
            cid: ti.i32 = bc[i, s]
            rid: ti.i32 = br[i, s]
            conf: ti.f64 = bf[i, s]
            if cid < 0:
                continue
            if conf > 0.0 and rid >= 0 and rid < T and rc[rid] == cid:
                ri[i, nr, 0] = cid
                ri[i, nr, 1] = 2
                ri[i, nr, 2] = rid
                rf[i, nr, 0] = rn[rid]
                rf[i, nr, 1] = bn[i, s] * rn[rid] * conf
                wv: ti.f64 = bw[i, s] * rn[rid]
                if wv < 0.0:
                    wv = 0.0
                rf[i, nr, 2] = wv
                rf[i, nr, 3] = conf
                for e in range(L):
                    atoms[i, nr, e] = ra[rid, e]
                for e in range(E):
                    co[i, nr, e] = re[rid, e]
                wit[i, witn] = rid
                witn += 1
                nr += 1
            elif rid >= 0:
                continue
            elif cid < E:
                ri[i, nr, 0] = cid
                ri[i, nr, 1] = 0
                ri[i, nr, 2] = -1
                rf[i, nr, 0] = 1.0
                rf[i, nr, 1] = 0.0
                rf[i, nr, 2] = 0.0
                rf[i, nr, 3] = 1.0
                atoms[i, nr, cid] = 1.0
                nr += 1
            elif conf > 0.0:
                ri[i, nr, 0] = cid
                ri[i, nr, 1] = 1
                ri[i, nr, 2] = -1
                rf[i, nr, 0] = 1.0
                rf[i, nr, 1] = bn[i, s] * conf
                rf[i, nr, 2] = bw[i, s]
                rf[i, nr, 3] = conf
                for e in range(L):
                    atoms[i, nr, e] = ba[i, s, e]
                nr += 1
        for s in range(32):
            if mk[i, s] != 8:
                continue
            raw: ti.f64 = mv[i, s, 0]
            if raw != raw:
                continue
            if raw <= -BIG or raw >= BIG:
                continue
            fl: ti.f64 = ti.floor(raw)
            if raw != fl:
                continue
            if raw < 0.0:
                continue
            if raw >= ti.cast(T, ti.f64):
                continue
            rid2: ti.i32 = ti.cast(raw, ti.i32)
            seen: ti.i32 = 0
            for k in range(witn):
                if wit[i, k] == rid2:
                    seen = 1
            if seen == 1:
                continue
            if mc[i, s] <= 0.0:
                continue
            ri[i, nr, 0] = rc[rid2]
            ri[i, nr, 1] = 2
            ri[i, nr, 2] = rid2
            rf[i, nr, 0] = rn[rid2]
            rf[i, nr, 1] = mv[i, s, 1] * mc[i, s]
            wv2: ti.f64 = mv[i, s, 2]
            if wv2 < 0.0:
                wv2 = 0.0
            rf[i, nr, 2] = wv2
            rf[i, nr, 3] = mc[i, s]
            for e in range(L):
                atoms[i, nr, e] = ra[rid2, e]
            for e in range(E):
                co[i, nr, e] = re[rid2, e]
            nr += 1
        for j in range(1, 64):
            if j >= nr:
                break
            k: ti.i32 = j
            while k > 0:
                kind: ti.i32 = ri[i, k, 1]
                pkind: ti.i32 = ri[i, k - 1, 1]
                key: ti.i32 = ri[i, k, 2] if kind == 2 else ri[i, k, 0]
                pkey: ti.i32 = ri[i, k - 1, 2] if pkind == 2 else ri[i, k - 1, 0]
                if kind > pkind or (kind == pkind and key >= pkey):
                    break
                t0: ti.i32 = ri[i, k, 0]
                t1: ti.i32 = ri[i, k, 1]
                t2: ti.i32 = ri[i, k, 2]
                ri[i, k, 0] = ri[i, k - 1, 0]
                ri[i, k, 1] = ri[i, k - 1, 1]
                ri[i, k, 2] = ri[i, k - 1, 2]
                ri[i, k - 1, 0] = t0
                ri[i, k - 1, 1] = t1
                ri[i, k - 1, 2] = t2
                for c in range(6):
                    tf: ti.f64 = rf[i, k, c]
                    rf[i, k, c] = rf[i, k - 1, c]
                    rf[i, k - 1, c] = tf
                for e in range(L):
                    ta: ti.f64 = atoms[i, k, e]
                    atoms[i, k, e] = atoms[i, k - 1, e]
                    atoms[i, k - 1, e] = ta
                for e in range(E):
                    tc: ti.f64 = co[i, k, e]
                    co[i, k, e] = co[i, k - 1, e]
                    co[i, k - 1, e] = tc
                k -= 1
        for r in range(nr):
            cap: ti.f64 = -1.0
            for e in range(L):
                if atoms[i, r, e] > 0.0 and deficit[i, e] > 0.0:
                    v2: ti.f64 = deficit[i, e] / atoms[i, r, e]
                    if v2 > cap:
                        cap = v2
            rf[i, r, 4] = cap
            rf[i, r, 5] = 8.0 / rf[i, r, 0]
        for e in range(L):
            prices[i, e] = BIG
        for pp in range(np_):
            cellp: ti.i32 = pi[i, pp, 0]
            for e in range(E):
                rem[i, e] = 0.0
            for kk in range(np_):
                if pi[i, kk, 0] == cellp and pi[i, kk, 1] >= 2:
                    rem[i, pi[i, kk, 1] - 2] = pf[i, kk, 0]
            for r in range(nr):
                if pi[i, pp, 2] != ri[i, r, 0]:
                    continue
                if pf[i, pp, 0] <= 0.0:
                    continue
                q: ti.f64 = pf[i, pp, 0] / rf[i, r, 0]
                if rf[i, r, 5] < q:
                    q = rf[i, r, 5]
                if rf[i, r, 4] >= 0.0 and rf[i, r, 4] < q:
                    q = rf[i, r, 4]
                for e in range(E):
                    if co[i, r, e] > 0.0:
                        v3: ti.f64 = rem[i, e] / co[i, r, e]
                        if v3 < q:
                            q = v3
                if q <= 0.0:
                    continue
                conf3: ti.f64 = rf[i, r, 3]
                assembly: ti.f64 = 0.0
                for e in range(L):
                    ae: ti.f64 = atoms[i, r, e]
                    kept: ti.f64 = deficit[i, e]
                    qv: ti.f64 = q * ae
                    if qv < kept:
                        kept = qv
                    kept *= conf3
                    assembly += kept * mass[e]
                assembly *= syn
                dist: ti.f64 = pf[i, pp, 2]
                cost: ti.f64 = dist * pout[i, 5] + pout[i, 3] * pout[i, 6] * (dist + 2.0) + assembly - q * rf[i, r, 1]
                if cost < 0.0:
                    cost = 0.0
                for e in range(L):
                    ae2: ti.f64 = atoms[i, r, e]
                    kept2: ti.f64 = deficit[i, e]
                    qv2: ti.f64 = q * ae2
                    if qv2 < kept2:
                        kept2 = qv2
                    kept2 *= conf3
                    if kept2 > 0.0:
                        v4: ti.f64 = cost / kept2
                        if v4 < prices[i, e]:
                            prices[i, e] = v4
        for e in range(L):
            if prices[i, e] >= BIG * 0.5:
                prices[i, e] = 0.0
        counts[i, 0] = nr
        counts[i, 1] = np_
        cell0: ti.i32 = y[i] * width + x[i]
        for e in range(E):
            env[i, e] = 0.0
        for kk2 in range(np_):
            if pi[i, kk2, 0] == cell0 and pi[i, kk2, 1] >= 2:
                env[i, pi[i, kk2, 1] - 2] = pf[i, kk2, 0]


def snapshot_batch(body, birth, x, y, mk, ms, mv, mc, bc, br, ba, bn, bw, bf,
                   recipe_cid, recipe_n, recipe_atoms, recipe_co, mass,
                   params, width, height, E, syn):
    body = np.asarray(body, dtype=np.float64)
    birth = np.asarray(birth, dtype=np.float64)
    N, L = body.shape
    E = int(E)
    x32 = np.asarray(x, dtype=np.int32).reshape(N)
    y32 = np.asarray(y, dtype=np.int32).reshape(N)
    mk32 = np.asarray(mk, dtype=np.int32).reshape(N, M)
    ms32 = np.asarray(ms, dtype=np.int32).reshape(N, M)
    mv64 = np.asarray(mv, dtype=np.float64).reshape(N, M, 3)
    mc64 = np.asarray(mc, dtype=np.float64).reshape(N, M)
    bc32 = np.asarray(bc, dtype=np.int32).reshape(N, M)
    br32 = np.asarray(br, dtype=np.int32).reshape(N, M)
    ba64 = np.asarray(ba, dtype=np.float64).reshape(N, M, L)
    bn64 = np.asarray(bn, dtype=np.float64).reshape(N, M)
    bw64 = np.asarray(bw, dtype=np.float64).reshape(N, M)
    bf64 = np.asarray(bf, dtype=np.float64).reshape(N, M)
    rc32 = np.asarray(recipe_cid, dtype=np.int32).reshape(-1)
    rn64 = np.asarray(recipe_n, dtype=np.float64).reshape(-1)
    ra64 = np.asarray(recipe_atoms, dtype=np.float64).reshape(rc32.shape[0], L)
    re64 = np.asarray(recipe_co, dtype=np.float64).reshape(rc32.shape[0], E)
    mass64 = np.asarray(mass, dtype=np.float64).reshape(L)
    pout = np.asarray(params, dtype=np.float64).reshape(N, 7).copy()
    ri = np.full((N, R, 3), -1, dtype=np.int32)
    rf = np.zeros((N, R, 6), dtype=np.float64)
    atoms = np.zeros((N, R, L), dtype=np.float64)
    co = np.zeros((N, R, E), dtype=np.float64)
    pi = np.zeros((N, P, 3), dtype=np.int32)
    pf = np.zeros((N, P, 3), dtype=np.float64)
    counts = np.zeros((N, 3), dtype=np.int32)
    deficit = np.zeros((N, L), dtype=np.float64)
    prices = np.zeros((N, L), dtype=np.float64)
    env = np.zeros((N, E), dtype=np.float64)
    rem = np.zeros((N, max(E, 1)), dtype=np.float64)
    wit = np.zeros((N, R), dtype=np.int32)
    _snapshot_kernel(body, birth, x32, y32, mk32, ms32, mv64, mc64, bc32, br32,
                     ba64, bn64, bw64, bf64, rc32, rn64, ra64, re64, mass64,
                     pout, ri, rf, atoms, co, pi, pf, counts, deficit, prices,
                     env, rem, wit, int(width), int(height), int(E), float(syn))
    return (ri.astype(np.int64), rf, atoms, co, pi.astype(np.int64),
            pf, counts.astype(np.int64), deficit, prices, env, pout)
