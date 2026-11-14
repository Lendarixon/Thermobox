import taichi as ti
import numpy as np
import math

from .k_know import slot_start

BIG = 1e300
M = 32
I = 8
W = 4
L = 16
SEENW = 2 * (16 + 2) + 8 + 4

K_PLACE = 4
K_EMPTY = 0
DECAY = 0.002


@ti.func
def need_attention(memcap: ti.f64, energy: ti.f64, health: ti.f64,
                   base: ti.f64) -> ti.f64:
    cap: ti.f64 = 80.0 * base
    hunger: ti.f64 = (cap - energy) / cap
    if hunger < 0.0:
        hunger = 0.0
    if hunger > 1.0:
        hunger = 1.0
    baseline: ti.f64 = 0.5 + 0.4 * memcap
    # kind is always K_PLACE here, so relevant=1 and need=hunger; the danger
    # branch never fires. General form kept to mirror the reference.
    res: ti.f64 = baseline * (1.0 - 0.5 * hunger * 0.0) + (1.0 - baseline) * hunger
    if res > 1.0:
        res = 1.0
    return res


@ti.func
def census_slot(bc: ti.template(), bt: ti.template(), i: ti.i32,
                cid: ti.i32) -> ti.i32:
    match: ti.i32 = -1
    empty: ti.i32 = -1
    oldest: ti.i32 = 0
    best_stamp: ti.i32 = bt[i, 0]
    done: ti.i32 = 0
    for s in range(32):
        if done == 0:
            if bc[i, s] == cid:
                match = s
                done = 1
            else:
                if empty < 0 and bc[i, s] < 0:
                    empty = s
                if bt[i, s] < best_stamp:
                    best_stamp = bt[i, s]
                    oldest = s
    slot: ti.i32 = oldest
    found: ti.i32 = 0
    if match >= 0:
        slot = match
        found = 1
    elif empty >= 0:
        slot = empty
    return slot * 2 + found


@ti.kernel
def _observe_kernel(
    mk: ti.types.ndarray(dtype=ti.i32, ndim=2),
    ms: ti.types.ndarray(dtype=ti.i32, ndim=2),
    mv: ti.types.ndarray(dtype=ti.f64, ndim=3),
    mc: ti.types.ndarray(dtype=ti.f64, ndim=2),
    mt: ti.types.ndarray(dtype=ti.i32, ndim=2),
    src: ti.types.ndarray(dtype=ti.i32, ndim=2),
    hops: ti.types.ndarray(dtype=ti.i32, ndim=2),
    bc: ti.types.ndarray(dtype=ti.i32, ndim=2),
    br: ti.types.ndarray(dtype=ti.i32, ndim=2),
    ba: ti.types.ndarray(dtype=ti.f64, ndim=3),
    bn: ti.types.ndarray(dtype=ti.f64, ndim=2),
    bw: ti.types.ndarray(dtype=ti.f64, ndim=2),
    bf: ti.types.ndarray(dtype=ti.f64, ndim=2),
    bt: ti.types.ndarray(dtype=ti.i32, ndim=2),
    mdec: ti.types.ndarray(dtype=ti.f64, ndim=2),
    seen: ti.types.ndarray(dtype=ti.i32, ndim=2),
    subj: ti.types.ndarray(dtype=ti.i32, ndim=2),
    cid: ti.types.ndarray(dtype=ti.i32, ndim=2),
    qty: ti.types.ndarray(dtype=ti.f64, ndim=2),
    noise: ti.types.ndarray(dtype=ti.f64, ndim=2),
    count: ti.types.ndarray(dtype=ti.i32, ndim=1),
    inv_cid: ti.types.ndarray(dtype=ti.i32, ndim=2),
    waste_cid: ti.types.ndarray(dtype=ti.i32, ndim=2),
    waste_qty: ti.types.ndarray(dtype=ti.f64, ndim=2),
    atom_ids: ti.types.ndarray(dtype=ti.i32, ndim=1),
    atom_table: ti.types.ndarray(dtype=ti.f64, ndim=2),
    genome: ti.types.ndarray(dtype=ti.i32, ndim=2),
    energy: ti.types.ndarray(dtype=ti.f64, ndim=1),
    health: ti.types.ndarray(dtype=ti.f64, ndim=1),
    move: ti.types.ndarray(dtype=ti.f64, ndim=1),
    base: ti.f64,
    tick: ti.i32,
    E: ti.i32,
):
    for i in range(count.shape[0]):
        K: ti.i32 = subj.shape[1]
        LL: ti.i32 = ba.shape[2]
        attn: ti.f64 = need_attention(ti.cast(genome[i, 2], ti.f64) / 255.0,
                                      energy[i], health[i], base)
        nseen: ti.i32 = 0
        for s in range(48):
            seen[i, s] = -1
        nloop: ti.i32 = count[i] + 8 + 4
        for k in range(nloop):
            c: ti.i32 = -1
            if k < count[i]:
                c = cid[i, k]
                if attn > 0.0:
                    v0: ti.f32 = ti.cast(c, ti.f32)
                    v1: ti.f32 = ti.cast(qty[i, k], ti.f32)
                    v2: ti.f32 = ti.cast(move[i], ti.f32)
                    if attn != 1.0:
                        pert: ti.f64 = (1.0 - attn) * 0.3 * ti.cast(ti.abs(v1), ti.f64) * noise[i, k]
                        v1 = v1 + ti.cast(pert, ti.f32)
                    subject: ti.i32 = subj[i, k]
                    start: ti.i32 = slot_start(subject, K_PLACE)
                    best: ti.i32 = -1
                    weight: ti.f64 = -1.0
                    for s in range(start, start + 4):
                        if mk[i, s] == K_PLACE and ms[i, s] == subject:
                            eff: ti.f64 = mdec[i, s]
                            if eff > weight:
                                best = s
                                weight = eff
                    slot: ti.i32 = best
                    if slot < 0:
                        slot = start
                        lowest: ti.f64 = BIG
                        for s2 in range(start, start + 4):
                            if mk[i, s2] == K_EMPTY:
                                slot = s2
                                break
                            eff2: ti.f64 = mdec[i, s2]
                            if eff2 < lowest:
                                slot = s2
                                lowest = eff2
                    mk[i, slot] = K_PLACE
                    ms[i, slot] = subject
                    mv[i, slot, 0] = ti.cast(v0, ti.f64)
                    mv[i, slot, 1] = ti.cast(v1, ti.f64)
                    mv[i, slot, 2] = ti.cast(v2, ti.f64)
                    mc[i, slot] = ti.cast(ti.cast(attn, ti.f32), ti.f64)
                    mdec[i, slot] = ti.cast(ti.cast(attn, ti.f32), ti.f64)
                    mt[i, slot] = tick
                    src[i, slot] = -1
                    hops[i, slot] = 0
            elif k < count[i] + 8:
                c = inv_cid[i, k - count[i]]
            else:
                s3: ti.i32 = k - count[i] - 8
                if waste_qty[i, s3] > 0.0:
                    c = waste_cid[i, s3]
            if c < 0:
                continue
            dup: ti.i32 = 0
            for s in range(nseen):
                if seen[i, s] == c:
                    dup = 1
                    break
            if dup == 1:
                continue
            seen[i, nseen] = c
            nseen += 1
            packed: ti.i32 = census_slot(bc, bt, i, c)
            cslot: ti.i32 = packed // 2
            cfound: ti.i32 = packed - cslot * 2
            if cfound == 0:
                bn[i, cslot] = 0.0
                bw[i, cslot] = 0.0
                bf[i, cslot] = 0.0
                br[i, cslot] = -1
            bc[i, cslot] = c
            arow: ti.i32 = 0
            for u in range(atom_ids.shape[0]):
                if atom_ids[u] == c:
                    arow = u
                    break
            for e in range(LL):
                ba[i, cslot, e] = atom_table[arow, e]
            if c < E:
                bf[i, cslot] = 1.0
                bt[i, cslot] = tick


def observe_batch(mk, ms, mv, mc, mt, src, hops, bc, br, ba, bn, bw, bf, bt,
                  subj, cid, qty, noise, count, inv_cid, waste_cid, waste_qty,
                  atom_ids, atom_table, genome, energy, health, move, base, tick, E):
    N = np.asarray(count).shape[0]
    K = np.asarray(subj).shape[1]
    LL = np.asarray(ba).shape[2]
    U = np.asarray(atom_ids).shape[0]
    E = int(E)
    mk32 = np.asarray(mk, dtype=np.int32).reshape(N, M).copy()
    ms32 = np.asarray(ms, dtype=np.int32).reshape(N, M).copy()
    mv64 = np.asarray(mv, dtype=np.float64).reshape(N, M, 3).copy()
    mc64 = np.asarray(mc, dtype=np.float64).reshape(N, M).copy()
    mt32 = np.asarray(mt, dtype=np.int32).reshape(N, M).copy()
    src32 = np.asarray(src, dtype=np.int32).reshape(N, M).copy()
    hops32 = np.asarray(hops, dtype=np.int32).reshape(N, M).copy()
    bc32 = np.asarray(bc, dtype=np.int32).reshape(N, M).copy()
    br32 = np.asarray(br, dtype=np.int32).reshape(N, M).copy()
    ba64 = np.asarray(ba, dtype=np.float64).reshape(N, M, LL).copy()
    bn64 = np.asarray(bn, dtype=np.float64).reshape(N, M).copy()
    bw64 = np.asarray(bw, dtype=np.float64).reshape(N, M).copy()
    bf64 = np.asarray(bf, dtype=np.float64).reshape(N, M).copy()
    bt32 = np.asarray(bt, dtype=np.int32).reshape(N, M).copy()
    subj32 = np.asarray(subj, dtype=np.int32).reshape(N, K)
    cid32 = np.asarray(cid, dtype=np.int32).reshape(N, K)
    qty64 = np.asarray(qty, dtype=np.float64).reshape(N, K)
    noise64 = np.asarray(noise, dtype=np.float64).reshape(N, K)
    count32 = np.asarray(count, dtype=np.int32).reshape(N)
    inv32 = np.asarray(inv_cid, dtype=np.int32).reshape(N, I)
    wc32 = np.asarray(waste_cid, dtype=np.int32).reshape(N, W)
    wq64 = np.asarray(waste_qty, dtype=np.float64).reshape(N, W)
    aids32 = np.asarray(atom_ids, dtype=np.int32).reshape(U)
    atab64 = np.asarray(atom_table, dtype=np.float64).reshape(U, LL)
    gen32 = np.asarray(genome, dtype=np.int32).reshape(N, 16)
    en64 = np.asarray(energy, dtype=np.float64).reshape(N)
    he64 = np.asarray(health, dtype=np.float64).reshape(N)
    mo64 = np.asarray(move, dtype=np.float64).reshape(N)
    # Host-side decayed confidences, bit-identical to the numba helper path:
    # mc values are exact f32->f64 promotions; math.exp matches the CRT exp
    # that numba lowers math.exp to. No exp/log runs inside the kernel.
    tick_i = int(tick)
    age = np.maximum(tick_i - mt32.astype(np.int64), 0).astype(np.float64)
    flat_mc = mc64.reshape(-1)
    flat_age = age.reshape(-1)
    mdec = np.empty_like(flat_mc)
    for n in range(flat_mc.shape[0]):
        mdec[n] = flat_mc[n] * math.exp(-DECAY * flat_age[n])
    mdec = mdec.reshape(N, M)
    seen = np.full((N, SEENW), -1, dtype=np.int32)
    _observe_kernel(mk32, ms32, mv64, mc64, mt32, src32, hops32, bc32, br32,
                    ba64, bn64, bw64, bf64, bt32, mdec, seen, subj32, cid32,
                    qty64, noise64, count32, inv32, wc32, wq64, aids32, atab64,
                    gen32, en64, he64, mo64, float(base), tick_i, E)
    return (mk32.astype(np.int8), ms32.astype(np.int32), mv64.astype(np.float32),
            mc64.astype(np.float32), mt32.astype(np.int32), src32.astype(np.int64),
            hops32.astype(np.int8), bc32.astype(np.int32), br32.astype(np.int32),
            ba64.astype(np.float32), bn64.astype(np.float32), bw64.astype(np.float32),
            bf64.astype(np.float32), bt32.astype(np.int32))
