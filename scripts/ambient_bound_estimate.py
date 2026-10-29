import sys; sys.path.insert(0, r'C:\Users\ninja\Desktop\Thermobox'); sys.path.insert(0, r'C:\Users\ninja\Desktop\Thermobox\scripts')
import numpy as np
from ambient_from_stability import planet_routes, derive, median_tau
for seed in (1, 2, 3):
    sim, present, _, L = planet_routes(seed)
    ch = sim.chem
    def e(a, b, o):
        d = float(ch.elem_eneg[a]) - float(ch.elem_eneg[b])
        return -(o * (0.08 * np.sqrt(float(ch.elem_mass[a]) * float(ch.elem_mass[b])) - 1.6 - 0.6 * d * d))
    def bound(c):
        atoms, bonds = ch.graph(c)
        return all(e(atoms[i], atoms[j], o) > 0 for i, j, o in bonds)
    ok = [c for c in present if bound(c)]
    barriers = {}
    for c in ok:
        eas = []
        for p in ok:
            for r in ch.exchange_reactions(c, p):
                if c in r.consumes and all(bound(x) for x in r.produces):
                    eas.append(max(0.0, float(r.barrier)))
        barriers[c] = eas
    allea = np.array([x for v in barriers.values() for x in v]) if barriers else np.zeros(1)
    mins = [min(v) for v in barriers.values() if v]
    T = derive(barriers, L)
    print(seed, 'bound compounds', len(ok), 'of', len(present), 'routes', allea.size, 'zero frac', round(float(np.mean(allea <= 1e-12)), 4),
          'Ea_min pct', np.round(np.percentile(mins, [5, 25, 50, 75, 95]), 3).tolist() if mins else None,
          'no-route compounds', sum(1 for v in barriers.values() if not v), 'T_ambient', round(T, 4), flush=True)
