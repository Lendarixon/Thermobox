import sys; sys.path.insert(0, r'C:\Users\ninja\Desktop\Thermobox'); sys.path.insert(0, r'C:\Users\ninja\Desktop\Thermobox\scripts')
from collections import Counter
import numpy as np
from ambient_from_stability import planet_routes
for seed in (1, 2, 3):
    sim, present, barriers, L = planet_routes(seed)
    ch = sim.chem
    def btypes(c):
        atoms, bonds = ch.graph(c)
        return Counter((min(atoms[i], atoms[j]), max(atoms[i], atoms[j]), o) for i, j, o in bonds)
    def e(t):
        a, b, o = t
        d = float(ch.elem_eneg[a]) - float(ch.elem_eneg[b])
        return -(o * (0.08 * np.sqrt(float(ch.elem_mass[a]) * float(ch.elem_mass[b])) - 1.6 - 0.6 * d * d))
    cnt = Counter()
    for c in present:
        for p in present:
            for r in ch.exchange_reactions(c, p):
                if c not in r.consumes or r.barrier > 1e-12: continue
                R = Counter(); P = Counter()
                for x, q in r.consumes.items():
                    for t, n in btypes(x).items(): R[t] += n * q
                for x, q in r.produces.items():
                    for t, n in btypes(x).items(): P[t] += n * q
                diff = (R - P) + (P - R)
                if not diff: cnt['equal_multisets'] += 1
                elif min(e(t) for t in diff) <= 0: cnt['nonpositive_bond'] += 1
                else: cnt['other'] += 1
    bonds_all = Counter()
    for c in present:
        for t in btypes(c): bonds_all['nonpos' if e(t) <= 0 else 'pos'] += 1
    print(seed, dict(cnt), 'bond types in planet compounds:', dict(bonds_all))
