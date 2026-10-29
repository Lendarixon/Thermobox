import numpy as np

def canonical_key(atoms, bonds):
    n = len(atoms)
    # Build adjacency list with bond orders
    adj = [[] for _ in range(n)]
    for u, v, o in bonds:
        adj[u].append((v, o))
        adj[v].append((u, o))
    # Initial colours = atoms
    colours = np.array(atoms, dtype=np.int32)
    
    def refine(colours):
        sigs = []
        for i in range(n):
            neigh = []
            for nb, o in adj[i]:
                neigh.append((colours[nb], o))
            neigh.sort()
            sigs.append((colours[i], tuple(neigh)))
        uniq = {}
        new_colours = np.empty(n, dtype=np.int32)
        for i, sig in enumerate(sigs):
            if sig not in uniq:
                uniq[sig] = len(uniq)
            new_colours[i] = uniq[sig]
        return new_colours, len(uniq)
    
    colours, num_colours = refine(colours)
    
    # Individualise vertices with smallest signature until all colours unique
    for _ in range(n):
        if num_colours == n:
            break
        # Find vertex with lexicographically smallest signature
        sigs = []
        for i in range(n):
            neigh = []
            for nb, o in adj[i]:
                neigh.append((colours[nb], o))
            neigh.sort()
            sigs.append((colours[i], tuple(neigh)))
        min_idx = 0
        min_sig = sigs[0]
        for i in range(1, n):
            if sigs[i] < min_sig:
                min_sig = sigs[i]
                min_idx = i
        # Individualise: give it a new unique colour
        new_colour = np.max(colours) + 1
        colours[min_idx] = new_colour
        colours, num_colours = refine(colours)
    
    # Now colours should be unique
    perm = np.argsort(colours)
    inv = np.empty(n, dtype=int)
    for i, old in enumerate(perm):
        inv[old] = i
    canon_atoms = np.empty(n, dtype=int)
    for old in range(n):
        canon_atoms[inv[old]] = atoms[old]
    canon_edges = []
    for u, v, o in bonds:
        cu = inv[u]
        cv = inv[v]
        if cu > cv:
            cu, cv = cv, cu
        canon_edges.append((cu, cv, o))
    canon_edges = tuple(sorted(canon_edges))
    return (tuple(canon_atoms.tolist()), canon_edges)
