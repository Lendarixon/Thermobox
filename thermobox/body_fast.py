"""Numba core of body.processing_value (written by local Mellum 2.1 via emode local:mellum, 2 rounds,
accepted against the NumPy reference in tests/test_body_fast.py, rel. error <= 1e-9; prompts/p8h_crowd_g4).

Typed-array form: identical greedy rule, float operation order and tie-breaking
as the reference (first row wins strict-greater comparisons); no Python lists.
"""
import numpy as np
import numba

@numba.njit(cache=True)
def planner(s, inputs, atoms, n, w, need, p, m, e, syn, g, e_cap=np.inf):
    # copy s and need
    s = s.copy()
    need = need.copy()
    G = s.shape[0]
    K = inputs.shape[0]
    E = need.shape[0]
    # find possible rows, in row order
    prow = np.empty(K, dtype=np.int64)
    pk = 0
    for r in range(K):
        ok = True
        for c in range(G):
            inp = inputs[r, c]
            if inp != 0.0:
                if s[c] <= 0.0:
                    ok = False
                    break
        if ok:
            prow[pk] = r
            pk += 1
    if pk == 0:
        return 0.0
    spent = np.zeros(pk, dtype=np.bool_)
    kept = np.empty(E, dtype=np.float64)
    best_kept = np.empty(E, dtype=np.float64)
    total = 0.0
    for delay in range(1, pk + 1):
        best_idx = -1
        best_score = -np.inf
        best_q = 0.0
        best_assembly = 0.0
        for i in range(pk):
            if spent[i]:
                continue
            r = prow[i]
            # compute q1 = min over c where inputs[r,c] > 0 of s[c] / inputs[r,c]
            q = np.inf
            for c in range(G):
                inp = inputs[r, c]
                if inp > 0.0:
                    val = s[c] / inp
                    if val < q:
                        q = val
            # compute bp = min over x where atoms[r,x] > 0 and need[x] > 0
            bp = np.inf
            for x in range(E):
                atom = atoms[r, x]
                if atom > 0.0 and need[x] > 0.0:
                    val = need[x] / atom
                    if val < bp:
                        bp = val
            if q > bp:
                q = bp
            # compute unit_work = w[r] + syn * sum over x of (atoms[r,x] if filling else 0) * m[x]
            unit_work = w[r]
            for x in range(E):
                atom = atoms[r, x]
                if atom > 0.0 and need[x] > 0.0:
                    unit_work += syn * atom * m[x]
            # affordable = e / unit_work if unit_work > 0 else inf
            if unit_work > 0.0:
                affordable = e / unit_work
                if affordable < q:
                    q = affordable
            # compute kept[x] = min(need[x], q * atoms[r,x])
            for x in range(E):
                val = q * atoms[r, x]
                if val < need[x]:
                    kept[x] = val
                else:
                    kept[x] = need[x]
            # assembly = syn * sum_x kept[x] * m[x]
            assembly = 0.0
            for x in range(E):
                assembly += kept[x] * m[x]
            assembly *= syn
            # score
            sum_kept_p = 0.0
            for x in range(E):
                sum_kept_p += kept[x] * p[x]
            # Free energy beyond what the body can store (e_cap) cannot be kept: it is worth nothing.
            gain = q * n[r]
            if gain > 0.0:
                headroom = e_cap - e
                if headroom < 0.0:
                    headroom = 0.0
                if gain > headroom:
                    gain = headroom
            score = (gain - assembly + sum_kept_p) * (g ** delay)
            if score > best_score:
                best_score = score
                best_idx = i
                best_q = q
                best_assembly = assembly
                for x in range(E):
                    best_kept[x] = kept[x]
        if best_idx == -1 or best_score <= 0.0:
            break
        # update s, need, e
        r_best = prow[best_idx]
        for c in range(G):
            inp = inputs[r_best, c]
            if inp > 0.0:
                val = best_q * inp
                if s[c] > val:
                    s[c] -= val
                else:
                    s[c] = 0.0
        for x in range(E):
            val = best_kept[x]
            if need[x] > val:
                need[x] -= val
            else:
                need[x] = 0.0
        new_e = e + best_q * n[r_best] - best_assembly
        if new_e > e_cap:
            new_e = e_cap
        if new_e > 0.0:
            e = new_e
        else:
            e = 0.0
        total += best_score
        spent[best_idx] = True
    return total
