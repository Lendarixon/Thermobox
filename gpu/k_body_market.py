import taichi as ti
import numpy as np

from .k_body_candidate import (
    planner_val, col_of, BIG, R, P, I, GX,
    O_HEAD, O_NET, O_WORK, O_SS, O_NEED, S1W, J_CIDS, J_PROW, J_SPENT, J_PG, I1W,
)


@ti.kernel
def _market_kernel(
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
    params: ti.types.ndarray(dtype=ti.f64, ndim=2),
    inv_ids: ti.types.ndarray(dtype=ti.i32, ndim=2),
    inv_qty: ti.types.ndarray(dtype=ti.f64, ndim=2),
    mass: ti.types.ndarray(dtype=ti.f64, ndim=1),
    offsets: ti.types.ndarray(dtype=ti.i32, ndim=1),
    give: ti.types.ndarray(dtype=ti.i32, ndim=1),
    q: ti.types.ndarray(dtype=ti.f64, ndim=1),
    get: ti.types.ndarray(dtype=ti.i32, ndim=1),
    r: ti.types.ndarray(dtype=ti.f64, ndim=1),
    values: ti.types.ndarray(dtype=ti.f64, ndim=1),
    S1: ti.types.ndarray(dtype=ti.f64, ndim=2),
    PIN: ti.types.ndarray(dtype=ti.f64, ndim=3),
    I1: ti.types.ndarray(dtype=ti.i32, ndim=2),
    syn: ti.f64,
    cap: ti.f64,
    capfin: ti.i32,
):
    for i in range(counts.shape[0]):
        if offsets[i] == offsets[i + 1]:
            continue
        L: ti.i32 = deficit.shape[1]
        E: ti.i32 = co.shape[2]
        nr: ti.i32 = counts[i, 0]
        for c in range(nr):
            I1[i, J_CIDS + c] = ri[i, c, 0]
        for j in range(1, 64):
            if j >= nr:
                break
            k: ti.i32 = j
            while k > 0 and I1[i, J_CIDS + k] < I1[i, J_CIDS + k - 1]:
                t: ti.i32 = I1[i, J_CIDS + k]
                I1[i, J_CIDS + k] = I1[i, J_CIDS + k - 1]
                I1[i, J_CIDS + k - 1] = t
                k -= 1
        G: ti.i32 = 0
        for c in range(nr):
            if c == 0 or I1[i, J_CIDS + c] != I1[i, J_CIDS + c - 1]:
                I1[i, J_CIDS + G] = I1[i, J_CIDS + c]
                G += 1
        I1[i, J_PG] = G
        GE: ti.i32 = G + E
        for c in range(G):
            S1[i, O_HEAD + c] = 0.0
            for s in range(8):
                if inv_ids[i, s] == I1[i, J_CIDS + c]:
                    S1[i, O_HEAD + c] = inv_qty[i, s]
            for rr in range(nr):
                if ri[i, rr, 0] == I1[i, J_CIDS + c]:
                    PIN[i, rr, c] = rf[i, rr, 0]
        for rr in range(nr):
            for e in range(E):
                PIN[i, rr, G + e] = co[i, rr, e]
        for rr in range(nr):
            S1[i, O_NET + rr] = rf[i, rr, 1]
            S1[i, O_WORK + rr] = rf[i, rr, 2]
        for c in range(GE):
            if c < G:
                S1[i, O_SS + c] = S1[i, O_HEAD + c]
            else:
                S1[i, O_SS + c] = env[i, c - G]
        for e in range(L):
            S1[i, O_NEED + e] = deficit[i, e]
        before: ti.f64 = planner_val(S1, I1, PIN, atoms, prices, mass, i, GE, nr, E, L,
                                     params[i, 2], syn, params[i, 0], cap, capfin)
        for j in range(offsets[i], offsets[i + 1]):
            have: ti.f64 = 0.0
            for s in range(8):
                if inv_ids[i, s] == give[j]:
                    have = inv_qty[i, s]
            if have < q[j] or q[j] < 0.0 or r[j] < 0.0:
                continue
            for c in range(GE):
                if c < G:
                    S1[i, O_SS + c] = S1[i, O_HEAD + c]
                else:
                    S1[i, O_SS + c] = env[i, c - G]
            gcol: ti.i32 = col_of(I1, i, give[j])
            hcol: ti.i32 = col_of(I1, i, get[j])
            if gcol >= 0:
                vv: ti.f64 = S1[i, O_SS + gcol] - q[j]
                if vv < 0.0:
                    vv = 0.0
                S1[i, O_SS + gcol] = vv
            if hcol >= 0:
                S1[i, O_SS + hcol] += r[j]
            for e in range(L):
                S1[i, O_NEED + e] = deficit[i, e]
            values[j] = planner_val(S1, I1, PIN, atoms, prices, mass, i, GE, nr, E, L,
                                    params[i, 2], syn, params[i, 0], cap, capfin) - before


def market_batch(ri, rf, atoms, co, pi, pf, counts, deficit, prices, env, params,
                 inv_ids, inv_qty, mass, syn, cap, offsets, give, q, get, r):
    N = np.asarray(counts).shape[0]
    L = np.asarray(deficit).shape[1]
    E = np.asarray(co).shape[2]
    J = np.asarray(give).shape[0]
    ri32 = np.asarray(ri, dtype=np.int32).reshape(N, R, 3)
    rf64 = np.asarray(rf, dtype=np.float64).reshape(N, R, 6)
    at64 = np.asarray(atoms, dtype=np.float64).reshape(N, R, L)
    co64 = np.asarray(co, dtype=np.float64).reshape(N, R, E)
    pi32 = np.asarray(pi, dtype=np.int32).reshape(N, P, 3)
    pf64 = np.asarray(pf, dtype=np.float64).reshape(N, P, 3)
    counts32 = np.asarray(counts, dtype=np.int32).reshape(N, 3)
    def64 = np.asarray(deficit, dtype=np.float64).reshape(N, L)
    pr64 = np.asarray(prices, dtype=np.float64).reshape(N, L)
    env64 = np.asarray(env, dtype=np.float64).reshape(N, E)
    par64 = np.asarray(params, dtype=np.float64).reshape(N, 7)
    inv32 = np.asarray(inv_ids, dtype=np.int32).reshape(N, I)
    invq64 = np.asarray(inv_qty, dtype=np.float64).reshape(N, I)
    mass64 = np.asarray(mass, dtype=np.float64).reshape(L)
    off32 = np.asarray(offsets, dtype=np.int32).reshape(N + 1)
    give32 = np.asarray(give, dtype=np.int32).reshape(J)
    q64 = np.asarray(q, dtype=np.float64).reshape(J)
    get32 = np.asarray(get, dtype=np.int32).reshape(J)
    r64 = np.asarray(r, dtype=np.float64).reshape(J)
    values = np.full(J, -BIG, dtype=np.float64)
    S1 = np.zeros((N, S1W), dtype=np.float64)
    PIN = np.zeros((N, R, GX), dtype=np.float64)
    I1 = np.zeros((N, I1W), dtype=np.int32)
    fin = 1 if np.isfinite(cap) else 0
    cap_v = float(cap) if fin else 0.0
    _market_kernel(ri32, rf64, at64, co64, pi32, pf64, counts32, def64, pr64,
                   env64, par64, inv32, invq64, mass64, off32, give32, q64,
                   get32, r64, values, S1, PIN, I1, float(syn), cap_v, fin)
    values[values <= -BIG * 0.5] = -np.inf
    return values
