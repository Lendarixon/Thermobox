"""Numba core of body.processing_value (written by local Mellum 2.1 via emode local:mellum, 2 rounds,
accepted against the NumPy reference on 300 random cases, rel. error <= 1e-9; prompts/p8h_crowd_g4)."""
import numpy as np
import numba

@numba.njit(cache=True)
def planner(s, inputs, atoms, n, w, need, p, m, e, syn, g):
    # copy s and need
    s = s.copy()
    need = need.copy()
    G = s.shape[0] if hasattr(s, 'shape') else len(s)
    K = inputs.shape[0] if hasattr(inputs, 'shape') else len(inputs)
    E = need.shape[0] if hasattr(need, 'shape') else len(need)
    # find possible rows
    possible = []
    for r in range(K):
        ok = True
        for c in range(G):
            inp = inputs[r, c]
            if inp != 0:
                if s[c] <= 0:
                    ok = False
                    break
        if ok:
            possible.append(r)
    k = len(possible)
    if k == 0:
        return 0.0
    spent = [False] * k
    total = 0.0
    for delay in range(1, k + 1):
        best_idx = -1
        best_score = -float('inf')
        best_q = 0.0
        best_kept = None
        best_assembly = 0.0
        for i in range(k):
            r = possible[i]
            if spent[i]:
                continue
            # compute q1 = min over c where inputs[r,c] > 0 of s[c] / inputs[r,c]
            q = float('inf')
            for c in range(G):
                inp = inputs[r, c]
                if inp > 0:
                    val = s[c] / inp
                    if val < q:
                        q = val
            # compute bp = min over x where atoms[r,x] > 0 and need[x] > 0 of need[x] / atoms[r,x]
            bp = float('inf')
            for x in range(E):
                atom = atoms[r, x]
                if atom > 0 and need[x] > 0:
                    val = need[x] / atom
                    if val < bp:
                        bp = val
            if q > bp:
                q = bp
            # compute unit_work = w[r] + syn * sum over x of (atoms[r,x] if (atoms[r,x] > 0 and need[x] > 0) else 0) * m[x]
            unit_work = w[r]
            for x in range(E):
                atom = atoms[r, x]
                if atom > 0 and need[x] > 0:
                    unit_work += syn * atom * m[x]
            # affordable = e / unit_work if unit_work > 0 else inf
            if unit_work > 0:
                affordable = e / unit_work
                if affordable < q:
                    q = affordable
            # compute kept[x] = min(need[x], q * atoms[r,x])
            kept = [0.0] * E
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
            if spent[i]:
                score = 0.0
            else:
                sum_kept_p = 0.0
                for x in range(E):
                    sum_kept_p += kept[x] * p[x]
                score = (q * n[r] - assembly + sum_kept_p) * (g ** delay)
            if score > best_score:
                best_score = score
                best_idx = i
                best_q = q
                best_kept = kept
                best_assembly = assembly
        if best_idx == -1 or best_score <= 0:
            break
        # update s, need, e
        r_best = possible[best_idx]
        for c in range(G):
            inp = inputs[r_best, c]
            if inp > 0:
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
        if new_e > 0:
            e = new_e
        else:
            e = 0.0
        total += best_score
        spent[best_idx] = True
    return total
