"""Pure graph helpers for the general bond-exchange operator.

Partner exchange ``(a--b) + (c--d) -> (a--c) + (b--d)`` or ``(a--d) + (b--c)``.

No element/cid is special-cased. No properties/exergy calls. Deterministic.
"""
from __future__ import annotations


def _components(n, edges):
    """Connected components of an undirected graph with n vertices.

    edges: iterable of (i, j). Returns sorted list of sorted vertex lists,
    ordered by minimum vertex for determinism.
    """
    adj = [[] for _ in range(n)]
    for i, j in edges:
        adj[i].append(j)
        adj[j].append(i)
    unseen = set(range(n))
    parts = []
    while unseen:
        start = min(unseen)
        unseen.remove(start)
        stack = [start]
        part = []
        while stack:
            v = stack.pop()
            part.append(v)
            for w in adj[v]:
                if w in unseen:
                    unseen.remove(w)
                    stack.append(w)
        parts.append(sorted(part))
    parts.sort(key=lambda p: p[0] if p else 0)
    return parts


def iter_exchange_products(atoms_a, bonds_a, atoms_b, bonds_b,
                           elem_valence, max_atoms=None, with_bonds=False):
    """Yield product groups for the bond-exchange operator.

    Each yielded item is a list of ``(atoms, bonds)`` tuples, one per
    connected component, with remapped vertex indices and bonds in sorted
    (min, max, order) form.

    - Uses disjoint vertex indices even when the two reactants are the same
      compound (caller duplicates the graph; consumes then has coefficient 2).
    - Cuts one bond in each reactant (any order allowed) and reconnects the
      four endpoints in both cross pairings with single bonds.
    - At most 32 bond pairs (one bond from each side), taken first in
      canonical tuple order, are enumerated.
    - Valence is checked structurally (used order <= valence); invalid
      pairings are skipped. Connectivity/interning is the caller's job.
    - Deterministic: pairs sorted, pairings in fixed order.
    - with_bonds=False (default): yield ``group`` (legacy call signature).
      with_bonds=True: yield ``(group, four)`` where ``four`` is the tuple
      of the 4 involved bond types ``(cutA, cutB, new1, new2)``, each as
      ``(elem_lo, elem_hi, order)`` (new bonds have order 1).
    """
    atoms_a = tuple(map(int, atoms_a))
    atoms_b = tuple(map(int, atoms_b))
    ba = sorted(tuple(map(int, v)) for v in (tuple(b) for b in bonds_a))
    bb = sorted(tuple(map(int, v)) for v in (tuple(b) for b in bonds_b))
    if not ba or not bb:
        return
    na = len(atoms_a)
    nb = len(atoms_b)
    atoms_all = atoms_a + atoms_b
    val = list(map(int, list(elem_valence)))
    pairs = [(x, y) for x in ba for y in bb]
    pairs.sort()
    if len(pairs) > 32:
        pairs = pairs[:32]
    for (a1, a2, _oa), (b1, b2, _ob) in pairs:
        sb1, sb2 = b1 + na, b2 + na
        ea1, ea2 = atoms_all[a1], atoms_all[a2]
        eb1, eb2 = atoms_all[sb1], atoms_all[sb2]
        t_cut_a = (min(ea1, ea2), max(ea1, ea2), int(_oa))
        t_cut_b = (min(eb1, eb2), max(eb1, eb2), int(_ob))
        for pairing in (0, 1):
            if pairing == 0:
                new_bonds = ((a1, sb1, 1), (a2, sb2, 1))
                four = (t_cut_a, t_cut_b,
                        (min(ea1, eb1), max(ea1, eb1), 1),
                        (min(ea2, eb2), max(ea2, eb2), 1))
            else:
                new_bonds = ((a1, sb2, 1), (a2, sb1, 1))
                four = (t_cut_a, t_cut_b,
                        (min(ea1, eb2), max(ea1, eb2), 1),
                        (min(ea2, eb1), max(ea2, eb1), 1))
            # collect remaining bonds (shifted B indices), dropping cut bonds
            rem = []
            for (i, j, o) in ba:
                if (i, j, _oa) == (a1, a2, _oa):
                    continue
                rem.append((i, j, o))
            for (i, j, o) in bb:
                if (i, j, _ob) == (b1, b2, _ob):
                    continue
                rem.append((i + na, j + na, o))
            # duplicate-bond check: new bond must not already exist
            existing = set()
            for (i, j, _o) in rem:
                existing.add((min(i, j), max(i, j)))
            dup = False
            for (i, j, _o) in new_bonds:
                if i == j or (min(i, j), max(i, j)) in existing:
                    dup = True
                    break
            if dup:
                continue
            all_bonds = rem + list(new_bonds)
            # valence check
            used = [0] * (na + nb)
            for (i, j, o) in all_bonds:
                used[i] += o
                used[j] += o
            ok = True
            for v_idx, e in enumerate(atoms_all):
                if used[v_idx] > val[e]:
                    ok = False
                    break
            if not ok:
                continue
            edges = [(min(i, j), max(i, j)) for (i, j, _o) in all_bonds]
            parts = _components(na + nb, edges)
            group = []
            for part in parts:
                remap = {old: new for new, old in enumerate(part)}
                sub_atoms = tuple(atoms_all[u] for u in part)
                sub_bonds = tuple(sorted(
                    (min(remap[u], remap[v]), max(remap[u], remap[v]), o)
                    for (u, v, o) in all_bonds if u in remap and v in remap
                ))
                if max_atoms is not None and len(sub_atoms) > int(max_atoms):
                    ok = False
                    break
                group.append((sub_atoms, sub_bonds))
            if not ok:
                continue
            # deterministic component order
            group.sort(key=lambda t: (t[0], t[1]))
            if with_bonds:
                yield group, four
            else:
                yield group
