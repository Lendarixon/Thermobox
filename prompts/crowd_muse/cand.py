"""Exact canonical key for vertex-labelled, edge-labelled graphs (stdlib only)."""

import sys as _sys

_sys.setrecursionlimit(100000)


def canonical_key(atoms, bonds):
    atoms = tuple(int(a) for a in atoms)
    n = len(atoms)
    if n == 0:
        return ((), ())
    if n == 1:
        return (atoms, ())
    nbrs = [[] for _ in range(n)]
    adj = [dict() for _ in range(n)]
    edges = []
    for b in bonds:
        i = int(b[0])
        j = int(b[1])
        o = int(b[2])
        edges.append((i, j, o))
        if j == i:
            nbrs[i].append((i, o))
            adj[i][i] = o
        else:
            nbrs[i].append((j, o))
            nbrs[j].append((i, o))
            adj[i][j] = o
            adj[j][i] = o
    lab = sorted(set(atoms))
    labmap = {v: k for k, v in enumerate(lab)}
    colors = [labmap[a] for a in atoms]

    def refine(col):
        while True:
            sigs = [None] * n
            for i in range(n):
                ci = col[i]
                nb = nbrs[i]
                m = len(nb)
                if m > 1:
                    lst = [(o, col[j]) for (j, o) in nb]
                    lst.sort()
                    sigs[i] = (ci, tuple(lst))
                elif m == 1:
                    j, o = nb[0]
                    sigs[i] = (ci, ((o, col[j]),))
                else:
                    sigs[i] = (ci, ())
            u = sorted(set(sigs))
            if len(u) == len(set(col)):
                tab = {s: k for k, s in enumerate(u)}
                return [tab[s] for s in sigs]
            tab = {s: k for k, s in enumerate(u)}
            col = [tab[s] for s in sigs]

    colors = refine(colors)

    best = [None]
    best_order = [None]
    gens = []
    path = []

    def search(col):
        col = refine(col)
        cells = {}
        for i, c in enumerate(col):
            cells.setdefault(c, []).append(i)
        if len(cells) == n:
            order = sorted(range(n), key=col.__getitem__)
            inv = [0] * n
            for ni, old in enumerate(order):
                inv[old] = ni
            el = [None] * len(edges)
            for k, (u, v, o) in enumerate(edges):
                a = inv[u]
                b = inv[v]
                if a > b:
                    a, b = b, a
                el[k] = (a, b, o)
            el.sort()
            form = (tuple(atoms[old] for old in order), tuple(el))
            if best[0] is None or form < best[0]:
                best[0] = form
                best_order[0] = tuple(order)
            elif form == best[0]:
                bo = best_order[0]
                g = [0] * n
                for k in range(n):
                    g[bo[k]] = order[k]
                gens.append(g)
            return
        cell = None
        ck = None
        for c, v in cells.items():
            if len(v) > 1:
                k = (len(v), c)
                if ck is None or k < ck:
                    ck = k
                    cell = v
        cellset = set(cell)
        parent = {v: v for v in cell}

        def find(a):
            p = parent
            while p[a] != a:
                p[a] = p[p[a]]
                a = p[a]
            return a

        for g in gens:
            ok = True
            for v in path:
                if g[v] != v:
                    ok = False
                    break
            if not ok:
                continue
            for v in cell:
                w = g[v]
                if w != v and w in cellset:
                    rv = find(v)
                    rw = find(w)
                    if rv != rw:
                        parent[rw] = rv
        seen = set()
        reps = []
        for v in cell:
            r = find(v)
            if r not in seen:
                seen.add(r)
                reps.append(v)
        tried = []
        m = max(col) + 1
        for v in reps:
            av = atoms[v]
            dup = False
            for u in tried:
                if atoms[u] != av:
                    continue
                du = adj[u]
                dv = adj[v]
                if len(du) != len(dv):
                    continue
                if du.get(u, 0) != dv.get(v, 0):
                    continue
                same = True
                for k2, o2 in dv.items():
                    if k2 == u or k2 == v:
                        continue
                    if du.get(k2, 0) != o2:
                        same = False
                        break
                if same:
                    dup = True
                    break
            if dup:
                continue
            tried.append(v)
            old = col[v]
            col[v] = m
            path.append(v)
            search(col)
            path.pop()
            col[v] = old

    search(colors)
    return best[0]
