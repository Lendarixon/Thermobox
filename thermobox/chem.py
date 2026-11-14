"""Deterministic graph chemistry with a trainable smooth property model."""
from __future__ import annotations

from collections import Counter
from hashlib import blake2b
from numbers import Integral
from math import isfinite

import numpy as np

from .contracts import *
from . import inventory as inv
from .objects import Obj


def _free_sites_list(chem, cid):
    atoms, bonds = chem._graphs[chem._cid(cid)]
    import numpy as np
    used = [0] * len(atoms)
    for i, j, order in bonds:
        used[i] += order
        used[j] += order
    free = [i for i in range(len(atoms))
            if used[i] < int(chem.elem_valence[atoms[i]])]
    if not free:
        free = sorted({u for i, j, order in bonds if order > 1
                       for u in (i, j)})
    return free


class Chem(ChemAPI):
    FOLD_USES = 8
    FOLD_STABILITY = 0.6
    # No catalog ceiling: the element table is the only fixed set; compounds are
    # whatever valence-valid graphs reactions actually produce (canonical key =
    # same molecule, same id, same properties). Measured seed 1 small, 300 ticks:
    # 4537 compounds, same tick time and mass drift as the former 256 cap.
    MAX_COMPOUNDS = None

    def __init__(self, seed: int, n_elements: int, max_atoms=MAX_ATOMS, physics: bool = False, thermodynamics: str = "legacy", barrier: str = "legacy", canonical: str = "legacy", elements: str = "random", max_compounds=None):
        if elements not in ("random", "real"):
            raise ValueError("elements must be random or real")
        self.elements_mode = elements
        if thermodynamics not in ("legacy", "formation"):
            raise ValueError("thermodynamics must be legacy or formation")
        if barrier not in ("legacy", "bonds"):
            raise ValueError("barrier must be legacy or bonds")
        self.barrier = barrier
        if canonical not in ("legacy", "fast"):
            raise ValueError("canonical must be legacy or fast")
        # "fast": thermobox.canon_fast (exact, ~6x faster on large graphs); atom order of
        # interned graphs differs from legacy, so it is opt-in (legacy hash unchanged).
        self.canonical = canonical
        self.thermodynamics = thermodynamics
        if not isinstance(n_elements, Integral) or not MIN_ELEMENTS <= n_elements <= MAX_ELEMENTS:
            raise ValueError("n_elements must be in 8..16")
        self.n_elements = int(n_elements)
        if max_atoms is not None and (not isinstance(max_atoms, Integral) or max_atoms < 1):
            raise ValueError("max_atoms must be positive")
        self.max_atoms = None if max_atoms is None else int(max_atoms)
        self.max_compounds = None if max_compounds is None else int(max_compounds)
        self.physics = bool(physics)
        self._temperature = 1.0
        rng = np.random.default_rng(seed)
        if elements == "real":
            if physics:
                raise ValueError("real elements requires physics=False")
            if int(n_elements) != 9:
                raise ValueError("real elements requires n_elements == 9")
            import json as _json
            from pathlib import Path as _Path
            _data = _json.loads((_Path(__file__).resolve().parent / "data" / "real_elements.json").read_text(encoding="utf-8"))
            self._real_RT = float(_data["RT_kJ_per_mol"])
            _tab = _data["elements"]
            _bonds = _data["bonds_kJ_per_mol"]
            _bmap = {}
            for _k, _v in _bonds.items():
                _pair, _ord = _k.rsplit(" ", 1)
                _sa, _sb = _pair.split("-")
                _bmap[(tuple(sorted((_sa, _sb))), int(_ord))] = float(_v)
            self._real_bonds = _bmap
            _perm = np.random.default_rng(seed).permutation(int(n_elements))
            self.element_symbols = [str(_tab[int(j)]["symbol"]) for j in _perm]
            self.elements = None
            self.elem_mass = np.array([float(_tab[int(j)]["mass"]) for j in _perm], dtype=np.float32)
            self.elem_valence = np.array([int(_tab[int(j)]["valence"]) for j in _perm], dtype=np.int8)
            self.elem_eneg = np.array([float(_tab[int(j)]["eneg"]) for j in _perm], dtype=np.float32)
            self.elem_rarity = rng.uniform(0.05, 1.0, int(n_elements)).astype(np.float32)
            self.prop_params = {
                "W1": rng.normal(0, 0.6, (8, 16)).astype(np.float32),
                "b1": np.zeros(16, dtype=np.float32),
                "W2": rng.normal(0, 0.5, (16, PROP_DIM)).astype(np.float32),
                "b2": np.zeros(PROP_DIM, dtype=np.float32),
            }
        elif self.physics:
            from .physics.elements import generate_elements
            self.element_symbols = None
            self.elements = generate_elements(self.n_elements, seed)
            (self.elem_mass, self.elem_valence, self.elem_eneg, self.elem_rarity) = (
                self.elements.as_chem_arrays()
            )
            self.prop_params = {
                "W1": rng.normal(0, 0.6, (8, 16)).astype(np.float32),
                "b1": np.zeros(16, dtype=np.float32),
                "W2": rng.normal(0, 0.5, (16, PROP_DIM)).astype(np.float32),
                "b2": np.zeros(PROP_DIM, dtype=np.float32),
            }
        else:
            self.elements = None
            self.element_symbols = None
            self.elem_mass = rng.integers(1, 31, n_elements).astype(np.float32)
            self.elem_valence = rng.integers(1, 5, n_elements).astype(np.int8)
            self.elem_eneg = rng.uniform(0.5, 4.0, n_elements).astype(np.float32)
            self.elem_rarity = rng.uniform(0.05, 1.0, n_elements).astype(np.float32)
            self.prop_params = {
                "W1": rng.normal(0, 0.6, (8, 16)).astype(np.float32),
                "b1": np.zeros(16, dtype=np.float32),
                "W2": rng.normal(0, 0.5, (16, PROP_DIM)).astype(np.float32),
                "b2": np.zeros(PROP_DIM, dtype=np.float32),
            }
        self._graphs, self._masses, self._energies, self._features = [], [], [], []
        self._bond_multisets = []
        self._interned = {}
        self._input_cache = {}
        self._assembly = {}
        self._uses = {}
        self._folded = {}
        for e in range(n_elements):
            self.intern((e,), ())

    def _real_bond_e(self, a, b, order):
        sa = self.element_symbols[int(a)]
        sb = self.element_symbols[int(b)]
        key = (tuple(sorted((sa, sb))), int(order))
        v = self._real_bonds.get(key)
        if v is None:
            raise ValueError("bond absent from real table")
        return float(v) / float(self._real_RT)

    @property
    def temperature(self) -> float:
        return self._temperature

    @temperature.setter
    def temperature(self, value: float):
        if getattr(self, "physics", False) and (not np.isfinite(value) or value <= 0.0):
            raise ValueError("physics temperature must be finite and positive")
        self._temperature = float(value)

    @property
    def n_compounds(self):
        return len(self._graphs)

    def _cid(self, cid):
        if (type(cid) is not int and not isinstance(cid, Integral)) or not 0 <= cid < len(self._graphs):
            raise ValueError("unknown compound id")
        return int(cid)

    def _validate(self, atoms, bonds):
        atoms = tuple(atoms)
        limit = getattr(self, 'max_atoms', MAX_ATOMS)
        if len(atoms) < 1 or (limit is not None and len(atoms) > limit):
            raise ValueError("invalid atom count")
        if any(not isinstance(e, Integral) or not 0 <= e < self.n_elements for e in atoms):
            raise ValueError("unknown element")
        atoms = tuple(map(int, atoms))
        adj = np.zeros((len(atoms), len(atoms)), dtype=np.int8)
        for bond in bonds:
            if len(bond) != 3 or any(not isinstance(v, Integral) for v in bond):
                raise ValueError("bonds must be integer triples")
            i, j, order = map(int, bond)
            if not (0 <= i < len(atoms) and 0 <= j < len(atoms)) or i == j:
                raise ValueError("invalid bond endpoints")
            if not 1 <= order <= 3 or adj[i, j]:
                raise ValueError("invalid or duplicate bond")
            adj[i, j] = adj[j, i] = order
        if np.any(adj.sum(axis=1) > self.elem_valence[list(atoms)]):
            raise ValueError("valence exceeded")
        if getattr(self, "elements_mode", "random") == "real":
            for bond in bonds:
                i, j, order = map(int, bond)
                self._real_bond_e(atoms[i], atoms[j], order)
        if len(self._components(adj)) != 1:
            raise ValueError("compound must be connected")
        return atoms, adj

    @staticmethod
    def _components(adj):
        unseen, parts = set(range(len(adj))), []
        while unseen:
            todo, part = [min(unseen)], []
            unseen.remove(todo[0])
            while todo:
                i = todo.pop()
                part.append(i)
                for j in np.flatnonzero(adj[i]):
                    j = int(j)
                    if j in unseen:
                        unseen.remove(j)
                        todo.append(j)
            parts.append(sorted(part))
        return parts

    @staticmethod
    def _canonical(atoms, adj):
        """WL refinement followed by exact individualization/canonical search.

        True twin branches are equivalent by an explicit transposition and may
        be pruned. WL collisions are resolved by the full canonical graph.
        """
        n = len(atoms)

        def refine(colors):
            while True:
                signatures = [(colors[i], tuple(sorted((int(adj[i, j]), colors[j])
                              for j in range(n) if adj[i, j]))) for i in range(n)]
                ids = {s: k for k, s in enumerate(sorted(set(signatures)))}
                new = tuple(ids[s] for s in signatures)
                if len(set(new)) == len(set(colors)):
                    return new
                colors = new

        initial = refine(tuple(atoms))
        wl = (tuple(sorted((initial[i], atoms[i]) for i in range(n))),
              tuple(sorted((min(initial[i], initial[j]), max(initial[i], initial[j]),
                            int(adj[i, j])) for i in range(n) for j in range(i + 1, n)
                           if adj[i, j])))
        digest = blake2b(repr(wl).encode("ascii"), digest_size=16).digest()

        def search(colors):
            colors = refine(colors)
            cells = {}
            for i, color in enumerate(colors):
                cells.setdefault(color, []).append(i)
            ambiguous = [v for v in cells.values() if len(v) > 1]
            if not ambiguous:
                order = sorted(range(n), key=lambda i: colors[i])
                return (tuple(atoms[i] for i in order),
                        tuple((i, j, int(adj[order[i], order[j]]))
                              for i in range(n) for j in range(i + 1, n)
                              if adj[order[i], order[j]]))
            cell = min(ambiguous, key=lambda v: (len(v), colors[v[0]]))
            best, tried = None, []
            for i in cell:
                if any(all(adj[i, k] == adj[j, k] for k in range(n) if k not in (i, j))
                       for j in tried):
                    continue
                tried.append(i)
                branch = list(colors)
                branch[i] = max(colors) + 1
                form = search(tuple(branch))
                if best is None or form < best:
                    best = form
            return best

        return digest, search(initial)

    def intern(self, atoms: tuple, bonds: tuple, *, _create: bool = True) -> int:
        # Cache exact validated inputs, not just canonical graphs. Include the
        # public valence table, and restrict hits to integer tuples so invalid
        # float ids cannot alias a previously validated integer graph.
        atoms, bonds = tuple(atoms), tuple(tuple(b) for b in bonds)
        cacheable = (all(isinstance(e, Integral) for e in atoms)
                     and all(len(b) == 3 and all(isinstance(v, Integral) for v in b) for b in bonds))
        cache_key = (atoms, bonds, self.elem_valence.tobytes(), getattr(self, 'max_atoms', MAX_ATOMS))
        cache = getattr(self, '_input_cache', None)
        if cache is None:
            cache = self._input_cache = {}
        if cacheable and cache_key in cache:
            return cache[cache_key]
        atoms, adj = self._validate(atoms, bonds)
        if getattr(self, "canonical", "legacy") == "fast":
            from .canon_fast import canonical_key
            iu, ju = np.nonzero(np.triu(adj))
            key = ("fast", canonical_key(atoms, tuple((int(i), int(j), int(adj[i, j])) for i, j in zip(iu, ju))))
        else:
            key = self._canonical(atoms, adj)
        if key in self._interned:
            cid = self._interned[key]
            if cacheable:
                if len(cache) >= 65536:
                    cache.clear()
                cache[cache_key] = cid
            return cid
        if not _create:
            raise ValueError("compound catalog limit reached")
        atoms, bonds = key[1]
        cid = self.n_compounds
        self._interned[key] = cid
        self._graphs.append((atoms, bonds))
        self._masses.append(float(sum(float(self.elem_mass[e]) for e in atoms)))
        self._energies.append(self._energy(atoms, bonds))
        self._features.append(self._make_features(atoms, bonds))
        ms = Counter()
        for i, j, order in bonds:
            a, b = int(atoms[i]), int(atoms[j])
            ms[(min(a, b), max(a, b), int(order))] += 1
        self._bond_multisets.append(ms)
        if cacheable:
            if len(cache) >= 65536:
                cache.clear()
            cache[cache_key] = cid
        return cid

    def _intern_candidate(self, atoms: tuple, bonds: tuple) -> int:
        """Intern a candidate reaction product unless the catalog cap is reached."""
        cap = getattr(self, "max_compounds", self.MAX_COMPOUNDS)
        create = (cap is None or self.n_compounds < cap)
        return self.intern(atoms, bonds, _create=create)

    def graph(self, cid: int) -> tuple:
        return self._graphs[self._cid(cid)]

    def mass(self, cid: int) -> float:
        return self._masses[self._cid(cid)]

    def _energy(self, atoms, bonds):
        if len(atoms) == 1:
            return 0.0
        if getattr(self, "physics", False):
            from .physics.props import bond_energy
            return float(-bond_energy(self.elements, atoms, bonds))
        if getattr(self, "elements_mode", "random") == "real":
            return float(-sum(self._real_bond_e(a, b, order) for i, j, order in bonds for a, b in [(atoms[i], atoms[j])]))
        energy = 0.0
        for i, j, order in bonds:
            a, b = atoms[i], atoms[j]
            delta = float(self.elem_eneg[a]) - float(self.elem_eneg[b])
            energy += order * (0.08 * np.sqrt(float(self.elem_mass[a]) *
                                              float(self.elem_mass[b])) - 1.6 - 0.6 * delta**2)
        return float(energy - 0.18 * len(atoms) * np.log(len(atoms)))

    def formation_energy(self, cid: int) -> float:
        """Fixed energy: sum_b order*(.08*sqrt(m_i*m_j)-1.6-.6*(en_i-en_j)^2)
        minus the atom entropy term .18*n*log(n). Single elements have zero.
        Model training never changes these energies.
        """
        return self._energies[self._cid(cid)]

    def exergy_value(self, cid):
        """Available consumption exergy in the simulation's -formation convention."""
        if getattr(self, "thermodynamics", "legacy") == "formation":
            try:
                return float(self.operational_yield(int(cid)))
            except Exception:
                return 0.0
        return max(0.0, -self.formation_energy(cid))

    def _make_features(self, atoms, bonds):
        n = len(atoms)
        en = self.elem_eneg[list(atoms)].astype(np.float64)
        used = np.zeros(n)
        for i, j, order in bonds:
            used[i] += order
            used[j] += order
        polarity = np.mean([abs(en[i] - en[j]) / 4.0 for i, j, _ in bonds]) if bonds else 0
        return np.array([n / MAX_ATOMS, en.mean() / 4, en.var() / 4,
                         self.elem_mass[list(atoms)].mean() / 30,
                         len(bonds) / (MAX_ATOMS * MAX_VALENCE / 2),
                         (len(bonds) - n + 1) / MAX_ATOMS,
                         np.mean(used / self.elem_valence[list(atoms)]), polarity], dtype=np.float32)

    def features(self, cid: int) -> np.ndarray:
        return self._features[self._cid(cid)].copy()

    @staticmethod
    def _sigmoid(x):
        return 1.0 / (1.0 + np.exp(-np.clip(x, -60, 60)))

    def _forward(self, x, cids):
        p = self.prop_params
        hidden = np.tanh(x @ p["W1"] + p["b1"])
        raw = self._sigmoid(hidden @ p["W2"] + p["b2"])
        props = raw.copy()
        energy = np.array([self.exergy_value(c) for c in cids], dtype=np.float32)
        props[:, P_ENERGY_YIELD] = energy
        props[:, P_THRESHOLD] = 0.05 + 0.9 * raw[:, P_THRESHOLD]
        props[:, P_RETENTION] = 0.98 * raw[:, P_RETENTION]
        hard, dense = raw[:, P_HARDNESS], raw[:, P_DENSITY]
        props[:, P_POWER] = hard * (0.25 + 0.5 * dense) + 0.25 * energy / (1 + energy)
        props[:, P_DEFENSE] = hard * (0.4 + 0.6 * dense)
        return hidden, raw, props

    def properties(self, cid: int) -> np.ndarray:
        cid = self._cid(cid)
        if getattr(self, "physics", False):
            # Keep exact temperatures: rounding introduces artificial plateaus
            # in otherwise monotonic physical laws.
            t_key = float(self.temperature)
            cache_key = (cid, t_key)
            cache = getattr(self, "_phys_prop_cache", None)
            if cache is None:
                cache = self._phys_prop_cache = {}
            if cache_key not in cache:
                from .physics.props import derive_properties
                atoms, bonds = self.graph(cid)
                props = derive_properties(
                    self.elements,
                    atoms,
                    bonds,
                    T=t_key,
                    energy_yield=self.exergy_value(cid),
                )
                if len(cache) >= 65536:
                    cache.clear()
                cache[cache_key] = props.astype(np.float32)
            return cache[cache_key].copy()

        # Return independent arrays as before, but do not rerun the unchanged
        # network for every root, toxin exposure and decay calculation. Include
        # public parameter bytes so both fit and direct parameter edits work.
        signature = tuple((k,v.tobytes()) for k,v in self.prop_params.items())
        if signature != getattr(self,'_property_signature',None):
            self._property_signature = signature
            self._property_cache = {}
        if cid not in self._property_cache:
            self._property_cache[cid] = self._forward(self.features(cid)[None,:],[cid])[2][0].astype(np.float32)
        return self._property_cache[cid].copy()

    def materials(self, cid: int) -> dict[str, float]:
        """Return cached SI physical material properties for compound `cid`."""
        from .materials import material_properties
        return dict(material_properties(self, self._cid(cid)))

    def fit(self, cids, targets, lr, steps):
        """Full-batch gradient descent; energy is fixed and combat heads derived.

        Inconsistent targets for those constrained heads cannot be fit exactly.
        """
        cids = [self._cid(c) for c in cids]
        target = np.asarray(targets, dtype=np.float32)
        if not cids or target.shape != (len(cids), PROP_DIM) or not np.all(np.isfinite(target)):
            raise ValueError("targets must be finite [n, PROP_DIM]")
        if not np.isfinite(lr) or lr < 0 or not isinstance(steps, Integral) or steps < 0:
            raise ValueError("invalid training parameters")
        x = np.stack([self.features(c) for c in cids])
        p = self.prop_params
        for _ in range(steps):
            hidden, raw, props = self._forward(x, cids)
            grad = 2 * (props - target) / (len(cids) * PROP_DIM)
            dr = grad.copy()
            dr[:, P_ENERGY_YIELD] = 0
            dr[:, P_POWER] = dr[:, P_DEFENSE] = 0
            dr[:, P_THRESHOLD] *= 0.9
            dr[:, P_RETENTION] *= 0.98
            dr[:, P_HARDNESS] += (grad[:, P_POWER] * (0.25 + 0.5 * raw[:, P_DENSITY])
                                        + grad[:, P_DEFENSE] * (0.4 + 0.6 * raw[:, P_DENSITY]))
            dr[:, P_DENSITY] += (grad[:, P_POWER] * 0.5 + grad[:, P_DEFENSE] * 0.6) * raw[:, P_HARDNESS]
            dz = dr * raw * (1 - raw)
            dh = (dz @ p["W2"].T) * (1 - hidden**2)
            dw2, db2 = hidden.T @ dz, dz.sum(axis=0)
            dw1, db1 = x.T @ dh, dh.sum(axis=0)
            for name, gradient in (("W1", dw1), ("b1", db1), ("W2", dw2), ("b2", db2)):
                p[name] -= lr * gradient

    def threshold_gate(self, cid, x):
        props = self.properties(cid)
        sharp = 4.0 + 12.0 * float(props[P_HARDNESS])
        return self._sigmoid((np.asarray(x) - float(props[P_THRESHOLD])) * sharp)

    def retained_state(self, cid, prev, x):
        """Leaky hold: retention*previous + (1-retention)*threshold_gate(input)."""
        hold = float(self.properties(cid)[P_RETENTION])
        return hold * np.asarray(prev) + (1 - hold) * self.threshold_gate(cid, x)

    def _bond_e_type(self, typ):
        a, b, order = int(typ[0]), int(typ[1]), int(typ[2])
        if getattr(self, "elements_mode", "random") == "real":
            return float(self._real_bond_e(a, b, order))
        if getattr(self, "physics", False):
            si = float(self.elements.bond_scale[a])
            sj = float(self.elements.bond_scale[b])
            eni = float(self.elements.eneg[a])
            enj = float(self.elements.eneg[b])
            return float(float(order) * np.sqrt(si * sj) * (1.0 + 0.5 * abs(eni - enj)))
        ma = float(self.elem_mass[a])
        mb = float(self.elem_mass[b])
        delta = float(self.elem_eneg[a]) - float(self.elem_eneg[b])
        return float(float(order) * (1.6 + 0.6 * delta * delta - 0.08 * np.sqrt(ma * mb)))

    def _changed_bond_w(self, consumes, produces):
        """K2 type-difference barrier term with K2b equal-multiset fallback.

        Changed set = symmetric difference of bond-TYPE multisets between
        the reactant and product sides; w = min per-bond e over it.
        If the multisets are equal (K2 gave w = 0), use
        w = max(0, min e over the reactants' bonds) instead (some bond must
        break to rearrange); 0.0 only when the reactants carry no bonds
        (single atoms). Detailed balance holds (equal multisets both ways).

        Fallback operators (involved bonds not known, same molecule count):
        bond-order rewrites and any other 1->1 / N->N non-exchange reaction,
        including no-op identity reactions. Pure joins/splits (molecule
        count changes) and exchanges with known cut/formed bonds do NOT
        come here (handled in _reaction / exchange_reactions).
        """
        store = getattr(self, "_bond_multisets", None)
        def _ms(cid):
            if store is not None:
                return store[self._cid(cid)]
            atoms, bonds = self._graphs[self._cid(cid)]
            ms = Counter()
            for i, j, order in bonds:
                x, y = int(atoms[i]), int(atoms[j])
                ms[(min(x, y), max(x, y), int(order))] += 1
            return ms
        r = Counter()
        for cid, q in consumes.items():
            ms = _ms(cid)
            for t, c in ms.items():
                r[t] += c * int(q)
        p = Counter()
        for cid, q in produces.items():
            ms = _ms(cid)
            for t, c in ms.items():
                p[t] += c * int(q)
        changed = set((r - p).keys()) | set((p - r).keys())
        if not changed:
            if not r:
                return 0.0
            return float(max(0.0, min(self._bond_e_type(t) for t in r)))
        return float(min(self._bond_e_type(t) for t in changed))

    def _reaction(self, consumes, products, catalysts, T: float | None = None, _w=None):
        """Barrier modes: legacy formula; bonds mode E_TS = max(H_R,H_P)+w.

        bonds-mode w selection (K2b):
        - _w given (exchange operator, 4 cut/formed bond types): w = max(0,_w).
        - pure association/dissociation (molecule count changes: joins in
          contact_routes/candidate_reactions, splits, atom decomposition):
          w = 0 (TS is the separated fragments), barrier = max(0, dH).
        - otherwise (rewrites, other same-count reactions): K2
          type-difference rule via _changed_bond_w (with equal-multiset
          fallback). Reaction stores no bond types; the exchange path
          computes w inside exchange_reactions.
        """
        produces = dict(Counter(products))
        # Thermodynamics of interned graphs never change during property fit.
        # Cache scalars only: callers still receive independent mutable maps.
        cache = getattr(self, '_thermo_cache', None)
        if cache is None:
            cache = self._thermo_cache = {}
        is_phys = getattr(self, "physics", False)
        temp = float(self.temperature if T is None else T) if is_phys else None
        mode = getattr(self, "barrier", "legacy")
        key = (tuple(produces.items()), tuple(consumes.items()), mode) if not is_phys else (tuple(produces.items()), tuple(consumes.items()), temp, mode)
        if mode == "bonds" and _w is not None:
            key = key + ("W", float(_w))
        value = cache.get(key)
        if value is None:
            dh = (sum(self.formation_energy(c) * q for c, q in produces.items())
                  - sum(self.formation_energy(c) * q for c, q in consumes.items()))
            n = sum(len(self.graph(c)[0]) * q for c, q in consumes.items())
            if mode == "bonds":
                if is_phys:
                    from .physics.thermo import entropy_change, gibbs
                    n_before = sum(consumes.values())
                    n_after = sum(produces.values())
                    dS = entropy_change(n_before, n_after, n)
                    dg = float(gibbs(dh, dS, temp))
                else:
                    dg = float(dh)
                h_r = sum(self.formation_energy(c) * q for c, q in consumes.items())
                h_p = sum(self.formation_energy(c) * q for c, q in produces.items())
                if _w is not None:
                    w = float(max(0.0, float(_w)))
                elif sum(consumes.values()) != sum(produces.values()):
                    w = 0.0
                else:
                    w = float(self._changed_bond_w(dict(consumes), dict(produces)))
                barrier = float(max(h_r, h_p) + w - h_r)
            elif is_phys:
                from .physics.thermo import entropy_change, gibbs
                n_before = sum(consumes.values())
                n_after = sum(produces.values())
                dS = entropy_change(n_before, n_after, n)
                dg = float(gibbs(dh, dS, temp))
                barrier = 0.1 + 0.15 * np.sqrt(n) + 0.25 * abs(dg)
            else:
                dg = float(dh)
                barrier = 0.1 + 0.15 * np.sqrt(n) + 0.25 * abs(dg)
            value = (float(dg), float(barrier))
            if len(cache) >= 65536:
                cache.clear()
            cache[key] = value
        dg, barrier = value
        return Reaction(dict(consumes), produces, float(dg), float(barrier), tuple(catalysts))

    def rate_factor(self, rxn, T: float | None = None) -> float:
        """Arrhenius reaction rate factor k = exp(-Ea / (K_B * T)) from barrier."""
        if not getattr(self, "physics", False):
            return 1.0
        from .physics.thermo import arrhenius
        temp = float(self.temperature if T is None else T)
        return float(arrhenius(rxn.barrier, temp))

    def object(self, value):
        """Expose compounds, reactions and folded primitives through Obj views.

        A primitive represents reuse of an existing good, so its inputs and
        outputs are the same physical cid. It cannot synthesize free material.
        Reaction properties are the quantity-weighted output properties;
        energy_cost is the uncatalyzed minimum accepted by react.
        """
        if isinstance(value, Reaction):
            outputs = tuple(sorted(value.produces.items()))
            props = sum(self.properties(c) * q for c, q in outputs) / sum(q for _, q in outputs)
            return Obj(tuple(sorted(value.consumes.items())), outputs,
                       tuple(map(float, props)), max(0.0, value.dG,
                       value.barrier if value.dG < 0 else 0.0), 1.0, 'reaction')
        cid = self._cid(value)
        if cid in getattr(self, '_folded', {}):
            return self._folded[cid]
        props = tuple(map(float, self.properties(cid)))
        return Obj(tuple(sorted(Counter(self.graph(cid)[0]).items())), ((cid, 1),),
                   props, max(0.0, self.formation_energy(cid)),
                   props[P_STABILITY], 'compound:%d' % cid, cid)

    def _record_use(self, cid):
        """Fold only demonstrated uses, never merely proposed candidates."""
        if not hasattr(self, '_uses'):  # checkpoints predating scale folding
            self._uses, self._folded = {}, {}
        if cid < self.n_elements or cid in self._folded:
            return
        count = self._uses.get(cid, 0) + 1
        self._uses[cid] = count
        if count >= self.FOLD_USES:
            props = tuple(map(float, self.properties(cid)))
            if props[P_STABILITY] >= self.FOLD_STABILITY:
                self._folded[cid] = Obj(((cid, 1),), ((cid, 1),), props, 0.0,
                    props[P_STABILITY], 'primitive:%d' % cid, cid)

    def exchange_reactions(self, a, b) -> list:
        """General bond-exchange reactions for compounds a and b.

        Enumerates every bond pair (one bond from each side, first 32 in
        canonical tuple order for larger compounds) and both cross
        reconnections with single bonds, using disjoint vertex indices even
        when a == b (consumes then has coefficient 2). Components are
        validated via intern; no-ops rejected; deduplicated by sorted
        stoichiometric maps keeping the LOWEST barrier (fastest bond-pair
        path). Bonds mode w = max(0, min e over the 4 cut/formed bond
        types); the 4 types are computed inside this method (not stored on
        the Reaction). No energy filtering. Deterministic.
        Bounded cache (<=4096 entries, deterministic clear-on-limit);
        cache key includes the barrier mode (and physics temperature).
        """
        from collections import Counter as _Counter
        from .chem_contact import iter_exchange_products
        a = self._cid(a)
        b = self._cid(b)
        _mode = getattr(self, "barrier", "legacy")
        _pt = float(self.temperature) if getattr(self, "physics", False) else None
        key = (min(a, b), max(a, b), self.elem_valence.tobytes(),
               getattr(self, "max_atoms", MAX_ATOMS), _mode, _pt)
        cache = getattr(self, "_exchange_cache", None)
        if cache is None:
            cache = self._exchange_cache = {}
        if key in cache:
            return [Reaction(dict(r.consumes), dict(r.produces), float(r.dG),
                                 float(r.barrier), tuple(r.catalysts))
                    for r in cache[key]]
        atoms_a, bonds_a = self._graphs[a]
        atoms_b, bonds_b = self._graphs[b]
        consumes = dict(_Counter((a, b)))
        consumes_key = tuple(sorted(consumes.items()))
        best = {}
        if bonds_a and bonds_b:
            for group, four in iter_exchange_products(
                    atoms_a, bonds_a, atoms_b, bonds_b,
                    self.elem_valence, getattr(self, "max_atoms", MAX_ATOMS),
                    with_bonds=True):
                try:
                    p_cids = [self._intern_candidate(pa, pb) for pa, pb in group]
                except ValueError:
                    continue
                produces = dict(_Counter(p_cids))
                prod_key = tuple(sorted(produces.items()))
                if prod_key == consumes_key:
                    continue
                ck = (consumes_key, prod_key)
                if _mode == "bonds":
                    w_ex = max(0.0, float(min(self._bond_e_type(t) for t in four)))
                    rxn = self._reaction(dict(consumes), list(p_cids), (), _w=w_ex)
                else:
                    rxn = self._reaction(dict(consumes), list(p_cids), ())
                prev = best.get(ck)
                if prev is None or float(rxn.barrier) < float(prev.barrier):
                    best[ck] = rxn
        results = sorted(best.values(), key=lambda r: (tuple(sorted(r.consumes.items())),
                                    tuple(sorted(r.produces.items()))))
        if len(cache) >= 4096:
            cache.clear()
        cache[key] = [Reaction(dict(r.consumes), dict(r.produces), float(r.dG),
                               float(r.barrier), tuple(r.catalysts))
                      for r in results]
        return [Reaction(dict(r.consumes), dict(r.produces), float(r.dG),
                         float(r.barrier), tuple(r.catalysts))
                for r in results]

    def contact_routes(self, cid, ox=None):
        """Union of direct exchanges, single-join contacts and atom decomposition.

        Disallows routes needing any other material cid. Includes only
        reactions whose net stoichiometry changes cid and, for atmospheric
        routes, consumes ox; decomposition may omit ox.
        """
        from collections import Counter as _Counter
        cid = self._cid(cid)
        if ox is None:
            ox = getattr(self, "ox_cid", None)
        try:
            ox = int(ox) if ox is not None else None
        except Exception:
            ox = None
        key = (cid, ox, self.elem_valence.tobytes(), getattr(self, "barrier", "legacy"),
               float(self.temperature) if getattr(self, "physics", False) else None)
        cache = getattr(self, "_contact_cache", None)
        if cache is None:
            cache = self._contact_cache = {}
        if key in cache:
            return [Reaction(dict(r.consumes), dict(r.produces), float(r.dG),
                             float(r.barrier), tuple(r.catalysts))
                    for r in cache[key]]
        out = []
        seen = {}

        def _keep(rxn):
            try:
                cc = dict(rxn.consumes)
                if cid not in cc:
                    return
                net_changes = (dict(_Counter(rxn.produces)) !=
                               {k: v for k, v in cc.items()}) or True
                # net stoichiometry must change cid presence/quantity
                prod_q = dict(_Counter(rxn.produces)).get(cid, 0)
                if prod_q == cc.get(cid, 0) and set(rxn.produces) == set(cc):
                    # identical sides handled below by key check
                    pass
                ck = (tuple(sorted(cc.items())),
                      tuple(sorted(dict(_Counter(rxn.produces)).items())))
                prev = seen.get(ck)
                if prev is None:
                    seen[ck] = len(out)
                    out.append(rxn)
                elif float(rxn.barrier) < float(out[prev].barrier):
                    out[prev] = rxn
            except Exception:
                return

        # direct exchanges with ox (and self-exchange via exchange_reactions)
        if ox is not None and ox != cid:
            try:
                for rxn in self.exchange_reactions(cid, ox):
                    if ox not in rxn.consumes:
                        continue
                    ck = (tuple(sorted(rxn.consumes.items())),
                          tuple(sorted(rxn.produces.items())))
                    if ck[0] == ck[1]:
                        continue
                    _keep(rxn)
            except Exception:
                pass
        # deterministic single-join contacts with ox (first 32 canonical pairs)
        if ox is not None and ox != cid:
            try:
                aa, ab = self._graphs[cid]
                ba, bb = self._graphs[ox]
                from .chem_contact import _components  # noqa (validation reuse)
                fa = _free_sites_list(self, cid)
                fb = _free_sites_list(self, ox)
                pairs = [(i, j) for i in fa for j in fb]
                pairs.sort()
                for (i, j) in pairs[:32]:
                    try:
                        limit = getattr(self, "max_atoms", MAX_ATOMS)
                        if limit is not None and len(aa) + len(ba) > limit:
                            break
                        prod = self._intern_candidate(
                            aa + ba,
                            ab + tuple((u + len(aa), v + len(aa), o) for u, v, o in bb)
                            + ((i, j + len(aa), 1),))
                    except ValueError:
                        continue
                    rxn = self._reaction({cid: 1, ox: 1}, [prod], ())
                    ck = (tuple(sorted(rxn.consumes.items())),
                          tuple(sorted(rxn.produces.items())))
                    if ck[0] == ck[1]:
                        continue
                    _keep(rxn)
            except Exception:
                pass
        # Complete aerobic oxidation of C/H organics by the designated
        # dioxygen oxidant (see _aerobic_oxidation): the multi-step
        # respiration net, under the same reaction law as every other route.
        if ox is not None and ox != cid:
            try:
                for rxn in self._aerobic_oxidation(cid, ox):
                    _keep(rxn)
            except Exception:
                pass
        # full atom decomposition of cid
        try:
            atoms, _b = self._graphs[cid]
            if len(atoms) > 1:
                elems = list(atoms)
                rxn = self._reaction({cid: 1}, list(elems), ())
                ck = (tuple(sorted(rxn.consumes.items())),
                      tuple(sorted(rxn.produces.items())))
                if ck[0] != ck[1]:
                    _keep(rxn)
        except Exception:
            pass
        out.sort(key=lambda r: (tuple(sorted(r.consumes.items())),
                                tuple(sorted(r.produces.items()))))
        if len(cache) >= 4096:
            cache.clear()
        cache[key] = [Reaction(dict(r.consumes), dict(r.produces), float(r.dG),
                               float(r.barrier), tuple(r.catalysts)) for r in out]
        return [Reaction(dict(r.consumes), dict(r.produces), float(r.dG),
                         float(r.barrier), tuple(r.catalysts)) for r in out]

    def _aerobic_oxidation(self, cid, ox):
        """Complete oxidation of C/H(/N/O) organics by designated dioxygen.

        Generates k food + q O2 -> kC CO2 + kH H2O + kN N2 with small-integer
        balance (k in 1, 2, 4, 8), through the same _reaction law (same dG
        and barrier formulas) as every other route. Active only when the
        world's designated oxidant (ox_cid) is the O=O dioxygen molecule --
        i.e. a producer-oxygenated atmosphere -- and the compound holds the
        life element with H (optionally O/N, nothing else). Single-bond
        rarity oxidants and the random-element mode keep the elementary move
        set exactly as before. Symbols are resolved from the data tables.
        """
        from collections import Counter as _Counter
        cid = self._cid(cid)
        if getattr(self, "elements_mode", "random") != "real":
            return []
        syms = list(getattr(self, "element_symbols", None) or [])
        if not all(s in syms for s in ("C", "H", "O", "N")):
            return []
        iC, iH, iO, iN = (syms.index(s) for s in ("C", "H", "O", "N"))
        try:
            o2 = self.intern((iO, iO), ((0, 1, 2),))
        except ValueError:
            return []
        if ox is None or int(ox) != int(o2) or int(cid) == int(o2):
            return []
        atoms = [int(e) for e in self._graphs[cid][0]]
        elems = set(atoms)
        if iC not in elems or iH not in elems:
            return []
        if any(e not in (iC, iH, iO, iN) for e in elems):
            return []
        cnt = _Counter(atoms)
        nC, nH, nN, nO = (cnt.get(e, 0) for e in (iC, iH, iN, iO))
        try:
            co2 = self.intern((iC, iO, iO), ((0, 1, 2), (0, 2, 2)))
            h2o = self.intern((iO, iH, iH), ((0, 1, 1), (0, 2, 1)))
            n2 = self.intern((iN, iN), ((0, 1, 3),))
        except ValueError:
            return []
        for k in (1, 2, 4, 8):
            if (k * nH) % 2 or (k * nN) % 2:
                continue
            kC, kH, kN = k * nC, k * nH // 2, k * nN // 2
            rest = 2 * kC + kH - k * nO
            if rest % 2 or rest // 2 <= 0:
                continue
            return [self._reaction({cid: k, int(o2): rest // 2},
                                   [co2] * kC + [h2o] * kH + [n2] * kN, ())]
        return []

    def operational_yield(self, cid):
        """Formation-mode operational yield: max downhill drop per molecule."""
        cid = int(cid)
        ox = getattr(self, "ox_cid", None)
        best = 0.0
        try:
            for rxn in self.contact_routes(cid, ox):
                n = int(rxn.consumes.get(cid, 0))
                if n <= 0:
                    continue
                drop = -float(rxn.dG) / n
                if drop > best:
                    best = drop
        except Exception:
            return 0.0
        return max(0.0, float(best))

    def candidate_reactions(self, cids: list, rng, *, join_trials=8, expand_folded=False, exchange=False) -> list:
        _cid, _graphs = self._cid, self._graphs
        known = sorted({_cid(c.cid if isinstance(c, Obj) else c) for c in cids})
        if not known:
            return []
        folded = getattr(self, '_folded', {}) if not expand_folded else {}
        pool = sorted(set(known).union(e for c in known if c not in folded for e in _graphs[c][0]))
        self.last_search = dict(primitive_blocks=sum(c in folded for c in known),
                               pool_size=len(pool), internal_bonds=0)
        last_search = self.last_search
        selected = [pool[int(k)] for k in rng.permutation(len(pool))[:8]]
        catalysts = (pool[int(rng.integers(len(pool)))],)
        valence = self.elem_valence
        valence_key = valence.tobytes()
        if (getattr(self, '_candidate_valence', None) != valence_key
                or getattr(self, '_addition_version', 0) != 1):
            self._candidate_valence = valence_key
            self._addition_version = 1
            self._free_cache, self._join_cache, self._split_cache, self._rewrite_cache = {}, {}, {}, {}
        # Reuse deterministic graph work only. Every random draw and candidate
        # ordering below remains owned by the caller's Generator.
        _join_cache, _split_cache, _rewrite_cache = self._join_cache, self._split_cache, self._rewrite_cache
        for cache in (_join_cache, _split_cache, _rewrite_cache):
            if len(cache) >= 65536:
                cache.clear()
        _free_cache = self._free_cache
        _reaction, _intern = self._reaction, self._intern_candidate
        _components = self._components
        max_atoms = getattr(self, 'max_atoms', MAX_ATOMS)

        def free_sites(cid, atoms, bonds):
            if cid not in _free_cache:
                used = np.zeros(len(atoms), int)
                for i, j, order in bonds:
                    used[i] += order
                    used[j] += order
                free = np.flatnonzero(used < valence[list(atoms)])
                if not free.size:
                    # Addition across an unsaturated bond trades one bond
                    # order for an intermolecular bond. Lower only order>1,
                    # so the original molecule remains connected. The new
                    # graph's actual formation energy funds this route.
                    free = np.array(sorted({u for i, j, order in bonds if order > 1
                                            for u in (i, j)}), dtype=np.int64)
                _free_cache[cid] = free
            return _free_cache[cid]

        def opened(atoms, bonds, site):
            used = sum(order for i, j, order in bonds if site in (i, j))
            if used < valence[atoms[site]]:
                return bonds
            for k, (i, j, order) in enumerate(bonds):
                if order > 1 and site in (i, j):
                    return bonds[:k] + ((i, j, order - 1),) + bonds[k + 1:]
            return bonds

        reactions = []
        for _ in range(join_trials):
            # Contact involves supplied compounds, not fictitious free atoms
            # extracted from their graphs. Fragmentation supplies free atoms.
            a, b = (known[int(rng.integers(len(known)))] for _ in range(2))
            aa, ab = _graphs[a]
            ba, bb = _graphs[b]
            if max_atoms is not None and len(aa) + len(ba) > max_atoms:
                continue
            free_a, free_b = free_sites(a, aa, ab), free_sites(b, ba, bb)
            if free_a.size and free_b.size:
                i, j = int(free_a[int(rng.integers(len(free_a)))]), int(free_b[int(rng.integers(len(free_b)))])
                key = (a, b, i, j)
                if key not in _join_cache:
                    bonds = opened(aa, ab, i) + tuple((u + len(aa), v + len(aa), o)
                                                     for u, v, o in opened(ba, bb, j))
                    try:
                        _join_cache[key] = _intern(aa + ba, bonds + ((i, j + len(aa), 1),))
                    except ValueError:
                        # The new bond does not exist in this chemistry (real-element table): no product.
                        _join_cache[key] = -1
                product = _join_cache[key]
                if product < 0:
                    continue
                reactions.append(_reaction(dict(Counter((a, b))), [product], catalysts))
        for cid in selected:
            # Stable, repeatedly used units are opaque at this search scale.
            # Joining still uses their physical ports/graphs. Explicit expanded
            # search can reopen a primitive for internal chemistry.
            if cid in folded:
                continue
            atoms, bonds = _graphs[cid]
            if not bonds:
                continue
            last_search['internal_bonds'] += len(bonds)
            index = int(rng.integers(len(bonds)))
            i, j, order = bonds[index]
            remaining = bonds[:index] + bonds[index + 1:]
            key = (cid, index)
            if key not in _split_cache:
                adj = np.zeros((len(atoms), len(atoms)), dtype=np.int8)
                for u, v, o in remaining:
                    adj[u, v] = adj[v, u] = o
                products = []
                try:
                    for part in _components(adj):
                        remap = {old: new for new, old in enumerate(part)}
                        products.append(_intern(tuple(atoms[u] for u in part),
                                        tuple((remap[u], remap[v], o) for u, v, o in remaining
                                              if u in remap and v in remap)))
                except ValueError:
                    products = None
                _split_cache[key] = products
            products = _split_cache[key]
            if products is None:
                continue
            reactions.append(_reaction({cid: 1}, products, catalysts))
            # Bond-order rewrites conserve every element, including on rings.
            for new_order in (order - 1, order + 1):
                if not 1 <= new_order <= 3:
                    continue
                key = (cid, index, new_order)
                if key not in _rewrite_cache:
                    try:
                        product = _intern(atoms, remaining + ((i, j, new_order),))
                    except ValueError:
                        product = -1
                    _rewrite_cache[key] = product
                product = _rewrite_cache[key]
                if product < 0:
                    continue
                reactions.append(_reaction({cid: 1}, [product], catalysts))
        if exchange and known:
            for _ in range(4):
                ea = known[int(rng.integers(len(known)))]
                eb = known[int(rng.integers(len(known)))]
                try:
                    reactions.extend(self.exchange_reactions(ea, eb))
                except Exception:
                    continue
        unique = {}
        for rxn in reactions:
            key = (tuple(sorted(rxn.consumes.items())), tuple(sorted(rxn.produces.items())))
            prev = unique.get(key)
            if prev is None or float(rxn.barrier) < float(prev.barrier):
                unique[key] = rxn
        return list(unique.values())

    def _counts(self, side):
        if not side:
            raise ValueError("empty reaction side")
        checked = []
        for cid, qty in side.items():
            if not isinstance(qty, Integral) or qty <= 0:
                raise ValueError("reaction counts must be positive integers")
            checked.append((self._cid(cid), int(qty)))
        # Interned graphs never change. Reuse exact stoichiometry, but validate
        # types/ids/counts on every call so float keys cannot alias valid inputs.
        cache = getattr(self, '_count_cache', None)
        if cache is None:
            cache = self._count_cache = {}
        key = tuple(checked)
        if key in cache:
            return cache[key].copy()
        counts = np.zeros(self.n_elements, dtype=np.int64)
        for cid, qty in checked:
            for e in self._graphs[cid][0]:
                counts[e] += qty
        if len(cache) >= 65536:
            cache.clear()
        cache[key] = counts.copy()
        return counts

    def react(self, reactants: dict, rxn, energy_in: float, catalyst: int | None = None, T: float | None = None) -> ReactionResult:
        """Validate before executing; input inventories are never mutated.

        Product formation energies account for stored energy. Thus
        released + heat = energy_in + E(reactants) - E(products).
        Exothermic reactions dissipate the paid barrier plus 30% of -dG.
        Forced endothermic reactions dissipate up to the barrier from surplus.
        """
        failed = ReactionResult(False, {}, {}, 0.0, 0.0)
        if not np.isfinite(energy_in) or energy_in < 0:
            return failed
        try:
            if not np.array_equal(self._counts(rxn.consumes), self._counts(rxn.produces)):
                return failed
            if any(not np.isfinite(reactants.get(c, 0)) or reactants.get(c, 0) < q
                   for c, q in rxn.consumes.items()):
                return failed
            dh = (sum(self.formation_energy(c) * q for c, q in rxn.produces.items())
                  - sum(self.formation_energy(c) * q for c, q in rxn.consumes.items()))
            if not isfinite(rxn.barrier) or rxn.barrier < 0:
                return failed
            barrier = float(rxn.barrier)
            if catalyst is not None and catalyst in rxn.catalysts:
                self._cid(catalyst)
                barrier *= 0.5
            is_phys = getattr(self, "physics", False)
            if not is_phys:
                dg = dh
                # Scalar form of the same asymmetric NumPy tolerance. Avoid the
                # array-dispatch cost on every physical reaction validation.
                if (not isfinite(rxn.dG) or not isfinite(dg)
                        or abs(dg - rxn.dG) > 1e-12 + 1e-12 * abs(rxn.dG)):
                    return failed
            else:
                if not isfinite(rxn.dG) or not isfinite(dh):
                    return failed
                from .physics.thermo import entropy_change, gibbs
                n_before = sum(rxn.consumes.values())
                n_after = sum(rxn.produces.values())
                n_atoms = sum(len(self.graph(c)[0]) * q for c, q in rxn.consumes.items())
                dS = entropy_change(n_before, n_after, n_atoms)
                temp = float(self.temperature if T is None else T)
                if not isfinite(temp) or temp <= 1e-12:
                    return failed
                dg_curr = float(gibbs(dh, dS, temp))
                dg_default = float(gibbs(dh, dS, self.temperature))
                tol = 1e-5 + 1e-5 * max(abs(rxn.dG), abs(dg_curr))
                if not (abs(dg_curr - rxn.dG) <= tol or abs(dg_default - rxn.dG) <= tol):
                    return failed
        except (ValueError, TypeError, OverflowError):
            return failed
        delta_e = dh
        if delta_e < 0:
            if energy_in < barrier:
                return failed
            heat = barrier + 0.3 * (-delta_e)
        else:
            if energy_in < delta_e:
                return failed
            heat = min(barrier, energy_in - delta_e)
        released = max(0.0, float(energy_in - delta_e - heat))
        for cid in set(rxn.consumes).union(rxn.produces):
            self._record_use(cid)
        return ReactionResult(True, dict(rxn.produces), dict(rxn.consumes), released, float(heat))

    def explore_random(self, cids, rng):
        reactions = self.candidate_reactions(cids, rng)
        return reactions[int(rng.integers(len(reactions)))] if reactions else None

    def assembly_index(self, cid, *, folded=False) -> int:
        """Approximate reusable-fragment joining count, rather than an optimum.

        Recursively bisect a spanning tree at its most balanced edge and count
        distinct nonsingleton induced subgraphs. Identical fragments are built
        once and reused. Ring closures during a join have no additional cost.
        folded=True counts additional joins above the current primitive scale.
        The default and reported assembly_max retain the original atom scale.
        """
        cid = self._cid(cid)
        if not folded and cid in self._assembly:
            return self._assembly[cid]
        atoms, bonds = self.graph(cid)
        adj = np.zeros((len(atoms), len(atoms)), dtype=np.int8)
        for i, j, order in bonds:
            adj[i, j] = adj[j, i] = order
        built = set()

        def build(vertices):
            if len(vertices) <= 1:
                return
            local = adj[np.ix_(vertices, vertices)]
            key = self._canonical(tuple(atoms[i] for i in vertices), local)
            if folded and self._interned.get(key) in getattr(self, '_folded', {}):
                return
            if key in built:
                return
            parent, order = {0: None}, [0]
            for i in order:
                for j in np.flatnonzero(local[i]):
                    j = int(j)
                    if j not in parent:
                        parent[j] = i
                        order.append(j)
            descendants = {i: {i} for i in order}
            for i in reversed(order[1:]):
                descendants[parent[i]].update(descendants[i])
            left = min((descendants[i] for i in order[1:]),
                       key=lambda s: (abs(len(vertices) - 2 * len(s)), tuple(sorted(s))))
            build([v for i, v in enumerate(vertices) if i in left])
            build([v for i, v in enumerate(vertices) if i not in left])
            built.add(key)

        build(list(range(len(atoms))))
        if not folded:
            self._assembly[cid] = len(built)
        return len(built)
