import taichi as ti
import numpy as np

BIG = 1e300
R = 64
P = 32
I = 8
W = 4
C = 111

O_HEAD = 0
O_NET = 64
O_WORK = 128
O_SS = 192
O_NEED = 272
O_KEPT = 288
O_BKEPT = 304
S1W = 320

J_CIDS = 0
J_PROW = 64
J_SPENT = 128
J_USE = 192
J_OWNC = 256
J_DELAY = 264
J_PG = 375
J_OWNN = 376
I1W = 377

GX = 80


@ti.func
def col_of(I1: ti.template(), i: ti.i32, cid: ti.i32) -> ti.i32:
    found: ti.i32 = -1
    for c in range(I1[i, J_PG]):
        if I1[i, J_CIDS + c] == cid:
            found = c
            break
    return found


@ti.func
def planner_val(S1: ti.template(), I1: ti.template(), PIN: ti.template(),
                AT: ti.template(), PR: ti.template(), MA: ti.template(),
                i: ti.i32, Gc: ti.i32, K: ti.i32, E: ti.i32, L: ti.i32,
                energy: ti.f64, syn: ti.f64, gamma: ti.f64,
                ecap: ti.f64, capfin: ti.i32) -> ti.f64:
    pk: ti.i32 = 0
    for r in range(K):
        ok: ti.i32 = 1
        for c in range(Gc):
            inp: ti.f64 = PIN[i, r, c]
            if inp != 0.0 and S1[i, O_SS + c] <= 0.0:
                ok = 0
                break
        if ok == 1:
            I1[i, J_PROW + pk] = r
            pk += 1
    ans: ti.f64 = 0.0
    if pk > 0:
        for t in range(pk):
            I1[i, J_SPENT + t] = 0
        e_val: ti.f64 = energy
        total: ti.f64 = 0.0
        g_pow: ti.f64 = 1.0
        done: ti.i32 = 0
        for delay in range(1, pk + 1):
            if done == 1:
                break
            g_pow *= gamma
            best_idx: ti.i32 = -1
            best_score: ti.f64 = -BIG
            best_q: ti.f64 = 0.0
            best_assembly: ti.f64 = 0.0
            for ii in range(pk):
                if I1[i, J_SPENT + ii] == 1:
                    continue
                r: ti.i32 = I1[i, J_PROW + ii]
                q: ti.f64 = BIG
                for c in range(Gc):
                    inp2: ti.f64 = PIN[i, r, c]
                    if inp2 > 0.0:
                        v: ti.f64 = S1[i, O_SS + c] / inp2
                        if v < q:
                            q = v
                bp: ti.f64 = BIG
                for x in range(E):
                    a: ti.f64 = AT[i, r, x]
                    if a > 0.0 and S1[i, O_NEED + x] > 0.0:
                        v2: ti.f64 = S1[i, O_NEED + x] / a
                        if v2 < bp:
                            bp = v2
                if q > bp:
                    q = bp
                uw: ti.f64 = S1[i, O_WORK + r]
                for x in range(E):
                    a2: ti.f64 = AT[i, r, x]
                    if a2 > 0.0 and S1[i, O_NEED + x] > 0.0:
                        uw += syn * a2 * MA[x]
                if uw > 0.0:
                    aff: ti.f64 = e_val / uw
                    if aff < q:
                        q = aff
                for x in range(E):
                    v3: ti.f64 = q * AT[i, r, x]
                    if v3 < S1[i, O_NEED + x]:
                        S1[i, O_KEPT + x] = v3
                    else:
                        S1[i, O_KEPT + x] = S1[i, O_NEED + x]
                asm: ti.f64 = 0.0
                for x in range(E):
                    asm += S1[i, O_KEPT + x] * MA[x]
                asm *= syn
                skp: ti.f64 = 0.0
                for x in range(E):
                    skp += S1[i, O_KEPT + x] * PR[i, x]
                gn: ti.f64 = q * S1[i, O_NET + r]
                if gn > 0.0 and capfin == 1:
                    hr: ti.f64 = ecap - e_val
                    if hr < 0.0:
                        hr = 0.0
                    if gn > hr:
                        gn = hr
                score: ti.f64 = (gn - asm + skp) * g_pow
                if score > best_score:
                    best_score = score
                    best_idx = ii
                    best_q = q
                    best_assembly = asm
                    for x in range(E):
                        S1[i, O_BKEPT + x] = S1[i, O_KEPT + x]
            if best_idx == -1 or best_score <= 0.0:
                done = 1
            else:
                rb: ti.i32 = I1[i, J_PROW + best_idx]
                for c in range(Gc):
                    inp3: ti.f64 = PIN[i, rb, c]
                    if inp3 > 0.0:
                        v4: ti.f64 = best_q * inp3
                        if S1[i, O_SS + c] > v4:
                            S1[i, O_SS + c] -= v4
                        else:
                            S1[i, O_SS + c] = 0.0
                for x in range(E):
                    v5: ti.f64 = S1[i, O_BKEPT + x]
                    if S1[i, O_NEED + x] > v5:
                        S1[i, O_NEED + x] -= v5
                    else:
                        S1[i, O_NEED + x] = 0.0
                new_e: ti.f64 = e_val + best_q * S1[i, O_NET + rb] - best_assembly
                if capfin == 1 and new_e > ecap:
                    new_e = ecap
                if new_e > 0.0:
                    e_val = new_e
                else:
                    e_val = 0.0
                total += best_score
                I1[i, J_SPENT + best_idx] = 1
        ans = total
    return ans


@ti.kernel
def _candidate_kernel(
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
    birth: ti.types.ndarray(dtype=ti.f64, ndim=2),
    mass: ti.types.ndarray(dtype=ti.f64, ndim=1),
    inv_ids: ti.types.ndarray(dtype=ti.i32, ndim=2),
    inv_qty: ti.types.ndarray(dtype=ti.f64, ndim=2),
    waste_ids: ti.types.ndarray(dtype=ti.i32, ndim=2),
    waste_qty: ti.types.ndarray(dtype=ti.f64, ndim=2),
    mate_offsets: ti.types.ndarray(dtype=ti.i32, ndim=1),
    mate_ids: ti.types.ndarray(dtype=ti.i32, ndim=1),
    mate_cid: ti.types.ndarray(dtype=ti.i32, ndim=2),
    mate_qty: ti.types.ndarray(dtype=ti.f64, ndim=2),
    x: ti.types.ndarray(dtype=ti.i32, ndim=1),
    y: ti.types.ndarray(dtype=ti.i32, ndim=1),
    means: ti.types.ndarray(dtype=ti.f64, ndim=2),
    sigmas: ti.types.ndarray(dtype=ti.f64, ndim=2),
    ai: ti.types.ndarray(dtype=ti.i32, ndim=3),
    aq: ti.types.ndarray(dtype=ti.f64, ndim=3),
    nc: ti.types.ndarray(dtype=ti.i32, ndim=1),
    has_trade: ti.types.ndarray(dtype=ti.i32, ndim=1),
    S1: ti.types.ndarray(dtype=ti.f64, ndim=2),
    PIN: ti.types.ndarray(dtype=ti.f64, ndim=3),
    I1: ti.types.ndarray(dtype=ti.i32, ndim=2),
    DELIV: ti.types.ndarray(dtype=ti.f64, ndim=3),
    syn: ti.f64,
    ecap: ti.f64,
    capfin: ti.i32,
    base: ti.f64,
    width: ti.i32,
):
    for i in range(counts.shape[0]):
        L: ti.i32 = deficit.shape[1]
        E: ti.i32 = co.shape[2]
        nr: ti.i32 = counts[i, 0]
        np_: ti.i32 = counts[i, 1]
        gamma: ti.f64 = params[i, 0]
        phi: ti.f64 = params[i, 1]
        energy: ti.f64 = params[i, 2]
        room: ti.f64 = params[i, 4]
        move: ti.f64 = params[i, 5]
        for c in range(64):
            I1[i, J_CIDS + c] = 0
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
        for c in range(G):
            S1[i, O_HEAD + c] = 0.0
            for s in range(8):
                if inv_ids[i, s] == I1[i, J_CIDS + c]:
                    S1[i, O_HEAD + c] = inv_qty[i, s]
            for r in range(nr):
                if ri[i, r, 0] == I1[i, J_CIDS + c]:
                    PIN[i, r, c] = rf[i, r, 0]
        for r in range(nr):
            for e in range(E):
                PIN[i, r, G + e] = co[i, r, e]
        for r in range(nr):
            S1[i, O_NET + r] = rf[i, r, 1]
            S1[i, O_WORK + r] = rf[i, r, 2]
        for u in range(8):
            I1[i, J_OWNC + u] = inv_ids[i, u]
        for j in range(1, 8):
            k2: ti.i32 = j
            while k2 > 0 and I1[i, J_OWNC + k2] < I1[i, J_OWNC + k2 - 1]:
                t2: ti.i32 = I1[i, J_OWNC + k2]
                I1[i, J_OWNC + k2] = I1[i, J_OWNC + k2 - 1]
                I1[i, J_OWNC + k2 - 1] = t2
                k2 -= 1
        ownn: ti.i32 = 0
        for u in range(8):
            if u == 0 or I1[i, J_OWNC + u] != I1[i, J_OWNC + u - 1]:
                I1[i, J_OWNC + ownn] = I1[i, J_OWNC + u]
                ownn += 1
        I1[i, J_OWNN] = ownn
        for c in range(64):
            I1[i, J_USE + c] = 0
        for r in range(nr):
            col: ti.i32 = col_of(I1, i, ri[i, r, 0])
            if rf[i, r, 1] > 0.0:
                I1[i, J_USE + col] = 1
            for e in range(L):
                if atoms[i, r, e] > 0.0 and deficit[i, e] > 0.0 and prices[i, e] > 0.0:
                    I1[i, J_USE + col] = 1
        for c in range(111):
            I1[i, J_DELAY + c] = -1
        GE: ti.i32 = G + E
        for c in range(GE):
            if c < G:
                S1[i, O_SS + c] = S1[i, O_HEAD + c]
            else:
                S1[i, O_SS + c] = env[i, c - G]
        for e in range(L):
            S1[i, O_NEED + e] = deficit[i, e]
        before: ti.f64 = planner_val(S1, I1, PIN, atoms, prices, mass, i, GE, nr, E, L,
                                     energy, syn, gamma, ecap, capfin)
        n: ti.i32 = 1
        ai[i, 0, 0] = 0
        sigmas[i, 0] = base
        for r in range(nr):
            col2: ti.i32 = col_of(I1, i, ri[i, r, 0])
            have: ti.f64 = S1[i, O_HEAD + col2]
            if have <= 0.0:
                continue
            hv: ti.f64 = have
            if hv > 8.0:
                hv = 8.0
            q: ti.f64 = hv / rf[i, r, 0]
            for e in range(E):
                if co[i, r, e] > 0.0:
                    v: ti.f64 = env[i, e] / co[i, r, e]
                    if v < q:
                        q = v
            if rf[i, r, 4] >= 0.0 and rf[i, r, 4] < q:
                q = rf[i, r, 4]
            cost: ti.f64 = 0.0
            for e in range(L):
                kept: ti.f64 = q * atoms[i, r, e]
                if kept > deficit[i, e]:
                    kept = deficit[i, e]
                cost += kept * mass[e]
            cost = q * rf[i, r, 2] + syn * cost
            if cost > energy and cost > 0.0:
                q *= energy / cost
                cost = 0.0
                for e in range(L):
                    kept2: ti.f64 = q * atoms[i, r, e]
                    if kept2 > deficit[i, e]:
                        kept2 = deficit[i, e]
                    cost += kept2 * mass[e]
                cost = q * rf[i, r, 2] + syn * cost
            if q <= 0.0:
                continue
            gain: ti.f64 = 0.0
            imm2: ti.f64 = 0.0
            for e in range(L):
                kept3: ti.f64 = q * atoms[i, r, e]
                if kept3 > deficit[i, e]:
                    kept3 = deficit[i, e]
                gain += kept3 * mass[e]
                mk_: ti.f64 = kept3
                if mk_ > deficit[i, e]:
                    mk_ = deficit[i, e]
                imm2 += prices[i, e] * mk_
            gain = q * rf[i, r, 1] - syn * gain
            stored_gain: ti.f64 = gain
            if stored_gain > 0.0 and capfin == 1:
                hr: ti.f64 = ecap - energy
                if hr < 0.0:
                    hr = 0.0
                if stored_gain > hr:
                    stored_gain = hr
            immediate: ti.f64 = stored_gain + imm2
            for c in range(GE):
                if c < G:
                    S1[i, O_SS + c] = S1[i, O_HEAD + c]
                else:
                    ev: ti.f64 = env[i, c - G] - q * co[i, r, c - G]
                    if ev < 0.0:
                        ev = 0.0
                    S1[i, O_SS + c] = ev
            S1[i, O_SS + col2] += -q * rf[i, r, 0]
            for e in range(L):
                nd: ti.f64 = deficit[i, e] - (q * atoms[i, r, e] if q * atoms[i, r, e] < deficit[i, e] else deficit[i, e])
                if nd < 0.0:
                    nd = 0.0
                S1[i, O_NEED + e] = nd
            eg: ti.f64 = energy + gain
            if capfin == 1 and eg > ecap:
                eg = ecap
            if eg < 0.0:
                eg = 0.0
            after: ti.f64 = planner_val(S1, I1, PIN, atoms, prices, mass, i, GE, nr, E, L,
                                        eg, syn, gamma, ecap, capfin)
            means[i, n] = immediate + gamma * (after - before)
            sigmas[i, n] = base * (1.0 - rf[i, r, 3])
            ai[i, n, 0] = 7
            ai[i, n, 1] = ri[i, r, 0]
            ai[i, n, 2] = ri[i, r, 1]
            ai[i, n, 3] = ri[i, r, 2]
            aq[i, n, 0] = q * rf[i, r, 0]
            for e in range(L):
                kept4: ti.f64 = q * atoms[i, r, e]
                if kept4 > deficit[i, e]:
                    kept4 = deficit[i, e]
                DELIV[i, n, e] = kept4
            I1[i, J_DELAY + n] = 0
            n += 1
        for u in range(ownn):
            cid: ti.i32 = I1[i, J_OWNC + u]
            if cid < 0 or col_of(I1, i, cid) >= 0:
                continue
            qq: ti.f64 = 0.0
            for s in range(8):
                if inv_ids[i, s] == cid:
                    qq = inv_qty[i, s]
            ai[i, n, 0] = 7
            ai[i, n, 1] = cid
            aqv: ti.f64 = qq
            if aqv > 8.0:
                aqv = 8.0
            aq[i, n, 0] = aqv
            sigmas[i, n] = base
            ai[i, n, 2] = -1
            n += 1
        for pp in range(np_):
            cellp: ti.i32 = pi[i, pp, 0]
            for e in range(E):
                S1[i, O_SS + G + e] = 0.0
            for kk in range(np_):
                if pi[i, kk, 0] == cellp and pi[i, kk, 1] >= 2:
                    S1[i, O_SS + G + pi[i, kk, 1] - 2] = pf[i, kk, 0]
            for c in range(G):
                S1[i, O_SS + c] = S1[i, O_HEAD + c]
            for e in range(L):
                S1[i, O_NEED + e] = deficit[i, e]
            basep: ti.f64 = planner_val(S1, I1, PIN, atoms, prices, mass, i, GE, nr, E, L,
                                        energy, syn, gamma, ecap, capfin)
            qq2: ti.f64 = pf[i, pp, 0]
            if qq2 > room:
                qq2 = room
            if qq2 > 8.0:
                qq2 = 8.0
            if qq2 <= 0.0:
                continue
            cell: ti.i32 = pi[i, pp, 0]
            resource: ti.i32 = pi[i, pp, 1]
            cidp: ti.i32 = pi[i, pp, 2]
            colp: ti.i32 = col_of(I1, i, cidp)
            for c in range(G):
                S1[i, O_SS + c] = S1[i, O_HEAD + c]
            for e in range(E):
                S1[i, O_SS + G + e] = 0.0
            for kk2 in range(np_):
                if pi[i, kk2, 0] == cellp and pi[i, kk2, 1] >= 2:
                    S1[i, O_SS + G + pi[i, kk2, 1] - 2] = pf[i, kk2, 0]
            if colp >= 0:
                S1[i, O_SS + colp] += qq2 * phi
            for e in range(L):
                S1[i, O_NEED + e] = deficit[i, e]
            gnew: ti.f64 = planner_val(S1, I1, PIN, atoms, prices, mass, i, GE, nr, E, L,
                                       energy, syn, gamma, ecap, capfin)
            gndiff: ti.f64 = gnew - basep
            distance: ti.i32 = ti.cast(pf[i, pp, 2], ti.i32)
            if distance == 0:
                ai[i, n, 0] = 2
                ai[i, n, 1] = resource
                ai[i, n, 2] = 0
                aq[i, n, 0] = qq2
                means[i, n] = gamma * gndiff
                if resource >= 2:
                    vv: ti.f64 = qq2 * phi
                    if vv > deficit[i, resource - 2]:
                        vv = deficit[i, resource - 2]
                    DELIV[i, n, resource - 2] = vv
                    I1[i, J_DELAY + n] = 1
            else:
                dx0: ti.i32 = cell % width - x[i]
                dy0: ti.i32 = cell // width - y[i]
                dx: ti.i32 = 0
                dy: ti.i32 = 0
                if dx0 > 0:
                    dx = 1
                elif dx0 < 0:
                    dx = -1
                if dy0 > 0:
                    dy = 1
                elif dy0 < 0:
                    dy = -1
                if dx != 0 and dy != 0:
                    dy = 0
                ai[i, n, 0] = 1
                ai[i, n, 3] = dy
                ai[i, n, 4] = dx
                gp: ti.f64 = 1.0
                for t in range(distance + 1):
                    gp *= gamma
                means[i, n] = gp * gndiff - ti.cast(distance, ti.f64) * move
            sigmas[i, n] = base * (1.0 - pf[i, pp, 1])
            n += 1
        for s in range(4):
            cidw: ti.i32 = waste_ids[i, s]
            amount: ti.f64 = waste_qty[i, s]
            if cidw < 0:
                continue
            qw: ti.f64 = amount
            if qw > room:
                qw = room
            if qw > 8.0:
                qw = 8.0
            if qw > 0.0:
                colw: ti.i32 = col_of(I1, i, cidw)
                for c in range(G):
                    S1[i, O_SS + c] = S1[i, O_HEAD + c]
                for e in range(E):
                    S1[i, O_SS + G + e] = env[i, e]
                if colw >= 0:
                    S1[i, O_SS + colw] += qw * phi
                for e in range(L):
                    S1[i, O_NEED + e] = deficit[i, e]
                gw: ti.f64 = planner_val(S1, I1, PIN, atoms, prices, mass, i, GE, nr, E, L,
                                         energy, syn, gamma, ecap, capfin)
                means[i, n] = gamma * (gw - before)
                sigmas[i, n] = base
                ai[i, n, 0] = 2
                ai[i, n, 1] = cidw
                ai[i, n, 2] = 1
                aq[i, n, 0] = qw
                n += 1
        best: ti.f64 = 0.0
        bg: ti.i32 = -1
        bh: ti.i32 = -1
        bj: ti.i32 = -1
        bq: ti.f64 = 0.0
        bqty: ti.f64 = 0.0
        for j in range(mate_offsets[i], mate_offsets[i + 1]):
            for u in range(ownn):
                g: ti.i32 = I1[i, J_OWNC + u]
                if g < 0:
                    continue
                qh: ti.f64 = 0.0
                for s in range(8):
                    if inv_ids[i, s] == g:
                        qh = inv_qty[i, s]
                gcol: ti.i32 = col_of(I1, i, g)
                for s in range(8):
                    h: ti.i32 = mate_cid[j, s]
                    sh: ti.f64 = mate_qty[j, s]
                    hcol: ti.i32 = col_of(I1, i, h)
                    if h < 0 or h == g or hcol < 0 or I1[i, J_USE + hcol] == 0:
                        continue
                    for ft in range(3):
                        fq: ti.f64 = 0.25
                        if ft == 1:
                            fq = 0.5
                        elif ft == 2:
                            fq = 1.0
                        mh: ti.f64 = qh
                        if mh > 8.0:
                            mh = 8.0
                        qq3: ti.f64 = fq * mh
                        if qh < qq3:
                            continue
                        for fr in range(3):
                            frr: ti.f64 = 0.25
                            if fr == 1:
                                frr = 0.5
                            elif fr == 2:
                                frr = 1.0
                            ms_: ti.f64 = sh
                            if ms_ > 8.0:
                                ms_ = 8.0
                            rr: ti.f64 = frr * ms_
                            if rr - qq3 > room:
                                continue
                            for c in range(G):
                                S1[i, O_SS + c] = S1[i, O_HEAD + c]
                            for e in range(E):
                                S1[i, O_SS + G + e] = env[i, e]
                            if gcol >= 0:
                                S1[i, O_SS + gcol] -= qq3
                            S1[i, O_SS + hcol] += rr
                            for e in range(L):
                                S1[i, O_NEED + e] = deficit[i, e]
                            sv: ti.f64 = planner_val(S1, I1, PIN, atoms, prices, mass, i, GE, nr, E, L,
                                                     energy, syn, gamma, ecap, capfin) - before
                            if sv > best:
                                best = sv
                                bg = g
                                bh = h
                                bj = mate_ids[j]
                                bq = qq3
                                bqty = rr
        if best > 0.0:
            means[i, n] = best
            ai[i, n, 4] = bj
            ai[i, n, 0] = 4
            ai[i, n, 1] = bg
            ai[i, n, 2] = bh
            aq[i, n, 0] = bq
            aq[i, n, 1] = bqty
            has_trade[i] = 1
            n += 1
        means[i, n] = -move
        sigmas[i, n] = base
        ai[i, n, 0] = 1
        n += 1
        if phi < 1.0 and gamma < 1.0:
            mx: ti.f64 = 0.0
            for k in range(n):
                if means[i, k] > mx:
                    mx = means[i, k]
            per_phi: ti.f64 = mx / phi if phi > 1e-9 else mx / 1e-9
            if per_phi < 0.0:
                per_phi = 0.0
            horizon: ti.f64 = gamma / (1.0 - gamma)
            for k in range(n):
                if I1[i, J_DELAY + k] < 0:
                    continue
                new_phi: ti.f64 = 1.0
                for e in range(L):
                    if birth[i, e] > 0.0:
                        bb: ti.f64 = 2.0 * birth[i, e] - deficit[i, e]
                        if bb < 0.0:
                            bb = 0.0
                        vv2: ti.f64 = (bb + DELIV[i, k, e]) / birth[i, e]
                        if vv2 < new_phi:
                            new_phi = vv2
                d_phi: ti.f64 = new_phi - phi
                if d_phi > 0.0:
                    gd: ti.f64 = 1.0
                    if I1[i, J_DELAY + k] == 1:
                        gd = gamma
                    means[i, k] += gd * d_phi * per_phi * horizon
        nc[i] = n


def candidate_batch(ri, rf, atoms, co, pi, pf, counts, deficit, prices, env,
                    params, birth, mass, syn, energy_cap, inv_ids, inv_qty,
                    waste_ids, waste_qty, mate_offsets, mate_ids, mate_cid,
                    mate_qty, base, width, x, y):
    N = np.asarray(counts).shape[0]
    L = np.asarray(deficit).shape[1]
    E = np.asarray(co).shape[2]
    H = np.asarray(mate_ids).shape[0]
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
    birth64 = np.asarray(birth, dtype=np.float64).reshape(N, L)
    mass64 = np.asarray(mass, dtype=np.float64).reshape(L)
    inv32 = np.asarray(inv_ids, dtype=np.int32).reshape(N, I)
    invq64 = np.asarray(inv_qty, dtype=np.float64).reshape(N, I)
    wi32 = np.asarray(waste_ids, dtype=np.int32).reshape(N, W)
    wq64 = np.asarray(waste_qty, dtype=np.float64).reshape(N, W)
    mo32 = np.asarray(mate_offsets, dtype=np.int32).reshape(N + 1)
    mi32 = np.asarray(mate_ids, dtype=np.int32).reshape(H)
    mc32 = np.asarray(mate_cid, dtype=np.int32).reshape(H, I)
    mq64 = np.asarray(mate_qty, dtype=np.float64).reshape(H, I)
    x32 = np.asarray(x, dtype=np.int32).reshape(N)
    y32 = np.asarray(y, dtype=np.int32).reshape(N)
    means = np.zeros((N, C), dtype=np.float64)
    sigmas = np.zeros((N, C), dtype=np.float64)
    ai = np.zeros((N, C, 5), dtype=np.int32)
    aq = np.zeros((N, C, 2), dtype=np.float64)
    nc = np.zeros(N, dtype=np.int32)
    has_trade = np.zeros(N, dtype=np.int32)
    S1 = np.zeros((N, S1W), dtype=np.float64)
    PIN = np.zeros((N, R, GX), dtype=np.float64)
    I1 = np.zeros((N, I1W), dtype=np.int32)
    DELIV = np.zeros((N, C, L), dtype=np.float64)
    fin = 1 if np.isfinite(energy_cap) else 0
    ecap_v = float(energy_cap) if fin else 0.0
    _candidate_kernel(ri32, rf64, at64, co64, pi32, pf64, counts32, def64, pr64,
                      env64, par64, birth64, mass64, inv32, invq64, wi32, wq64,
                      mo32, mi32, mc32, mq64, x32, y32, means, sigmas, ai, aq,
                      nc, has_trade, S1, PIN, I1, DELIV, float(syn), ecap_v,
                      fin, float(base), int(width))
    return (means, sigmas, ai.astype(np.int64), aq, nc.astype(np.int64),
            has_trade.astype(bool))
