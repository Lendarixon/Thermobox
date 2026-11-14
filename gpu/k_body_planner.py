import taichi as ti
import numpy as np

BIG = 1e300

@ti.kernel
def _planner_kernel(
    S: ti.types.ndarray(dtype=ti.f64, ndim=2),
    IN: ti.types.ndarray(dtype=ti.f64, ndim=3),
    AT: ti.types.ndarray(dtype=ti.f64, ndim=3),
    N: ti.types.ndarray(dtype=ti.f64, ndim=2),
    W: ti.types.ndarray(dtype=ti.f64, ndim=2),
    NEED: ti.types.ndarray(dtype=ti.f64, ndim=2),
    P: ti.types.ndarray(dtype=ti.f64, ndim=2),
    m: ti.types.ndarray(dtype=ti.f64, ndim=1),
    EN: ti.types.ndarray(dtype=ti.f64, ndim=1),
    syn: ti.f64,
    G: ti.types.ndarray(dtype=ti.f64, ndim=1),
    KC: ti.types.ndarray(dtype=ti.i32, ndim=1),
    GC: ti.types.ndarray(dtype=ti.i32, ndim=1),
    e_cap: ti.f64,
    cap_finite: ti.i32,
    s: ti.types.ndarray(dtype=ti.f64, ndim=2),
    need: ti.types.ndarray(dtype=ti.f64, ndim=2),
    prow: ti.types.ndarray(dtype=ti.i32, ndim=2),
    spent: ti.types.ndarray(dtype=ti.i32, ndim=2),
    kept: ti.types.ndarray(dtype=ti.f64, ndim=2),
    best_kept: ti.types.ndarray(dtype=ti.f64, ndim=2),
    out: ti.types.ndarray(dtype=ti.f64, ndim=1)
):
    for b in range(S.shape[0]):
        K = KC[b]
        Gc = GC[b]
        if K == 0 or Gc == 0:
            out[b] = 0.0
            continue
        # reset spent rows for this problem
        for i in range(K):
            spent[b, i] = 0
        E = m.shape[0]
        e_val = EN[b]
        total = 0.0
        # find possible rows, in row order
        pk = 0
        for r in range(K):
            ok = True
            for c in range(Gc):
                inp = IN[b, r, c]
                if inp > 0.0:
                    if s[b, c] <= 0.0:
                        ok = False
                        break
            if ok:
                prow[b, pk] = r
                pk += 1
        if pk == 0:
            out[b] = 0.0
            continue
        # main loop over delay
        g_pow = ti.cast(1.0, ti.f64)
        for delay in range(1, pk + 1):
            g_pow *= G[b]  # running product: GLSL Pow has no 64-bit form on Vulkan
            best_idx = -1
            best_score = -BIG
            best_q = 0.0
            best_assembly = 0.0
            for i in range(pk):
                if spent[b, i]:
                    continue
                r = prow[b, i]
                # compute q = min over c where inputs[r,c] > 0 of s[c] / inputs[r,c]
                q = BIG
                for c in range(Gc):
                    inp = IN[b, r, c]
                    if inp > 0.0:
                        val = s[b, c] / inp
                        if val < q:
                            q = val
                # compute bp = min over x where atoms[r,x] > 0 and need[x] > 0 of need[x] / atoms[r,x]
                bp = BIG
                for x in range(E):
                    atom = AT[b, r, x]
                    if atom > 0.0 and need[b, x] > 0.0:
                        val = need[b, x] / atom
                        if val < bp:
                            bp = val
                if q > bp:
                    q = bp
                # compute unit_work = w[r] + syn * sum over x of (atoms[r,x] if filling else 0) * m[x]
                unit_work = W[b, r]
                for x in range(E):
                    atom = AT[b, r, x]
                    if atom > 0.0 and need[b, x] > 0.0:
                        unit_work += syn * atom * m[x]
                # affordable = e / unit_work if unit_work > 0 else inf
                if unit_work > 0.0:
                    affordable = e_val / unit_work
                    if affordable < q:
                        q = affordable
                # compute kept[x] = min(need[x], q * atoms[r,x])
                for x in range(E):
                    val = q * AT[b, r, x]
                    if val < need[b, x]:
                        kept[b, x] = val
                    else:
                        kept[b, x] = need[b, x]
                # assembly = syn * sum_x kept[x] * m[x]
                assembly = 0.0
                for x in range(E):
                    assembly += kept[b, x] * m[x]
                assembly *= syn
                # sum_kept_p = sum_x kept[x] * p[x]
                sum_kept_p = 0.0
                for x in range(E):
                    sum_kept_p += kept[b, x] * P[b, x]
                # gain = q * n[r]
                gain = q * N[b, r]
                if gain > 0.0:
                    if cap_finite:
                        headroom = e_cap - e_val
                        if headroom < 0.0:
                            headroom = 0.0
                        if gain > headroom:
                            gain = headroom
                # score = (gain - assembly + sum_kept_p) * (g ** delay)
                score = (gain - assembly + sum_kept_p) * g_pow
                if score > best_score:
                    best_score = score
                    best_idx = i
                    best_q = q
                    best_assembly = assembly
                    for x in range(E):
                        best_kept[b, x] = kept[b, x]
            if best_idx == -1 or best_score <= 0.0:
                break
            # update s, need, e
            r_best = prow[b, best_idx]
            for c in range(Gc):
                inp = IN[b, r_best, c]
                if inp > 0.0:
                    val = best_q * inp
                    if s[b, c] > val:
                        s[b, c] -= val
                    else:
                        s[b, c] = 0.0
            for x in range(E):
                val = best_kept[b, x]
                if need[b, x] > val:
                    need[b, x] -= val
                else:
                    need[b, x] = 0.0
            new_e = e_val + best_q * N[b, r_best] - best_assembly
            if cap_finite:
                if new_e > e_cap:
                    new_e = e_cap
            if new_e > 0.0:
                e_val = new_e
            else:
                e_val = 0.0
            total += best_score
            spent[b, best_idx] = 1
        out[b] = total

def planner_batch(S, IN, AT, N, W, NEED, P, m, EN, syn, G, KC, GC, e_cap=np.inf):
    B = S.shape[0]
    KMAX = IN.shape[1]
    E = m.shape[0]
    # create working arrays
    s = np.array(S, dtype=np.float64)
    need = np.array(NEED, dtype=np.float64)
    prow = np.zeros((B, KMAX), dtype=np.int32)
    spent = np.zeros((B, KMAX), dtype=np.int32)
    kept = np.zeros((B, E), dtype=np.float64)
    best_kept = np.zeros((B, E), dtype=np.float64)
    out = np.zeros(B, dtype=np.float64)
    fin = 1 if np.isfinite(e_cap) else 0
    e_cap_val = float(e_cap) if fin else 0.0
    # call kernel
    _planner_kernel(
        S, IN, AT, N, W, NEED, P, m, EN, syn,
        G, KC, GC, e_cap_val, fin,
        s, need, prow, spent, kept, best_kept, out
    )
    return out
