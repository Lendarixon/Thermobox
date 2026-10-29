from collections import defaultdict

def canonical_key(atoms, bonds):
    """
    Compute a canonical key for a chemical graph using color refinement (Weisfeiler-Lehman)
    with individualization-refinement.

    Parameters:
    atoms : list of hashable atom identifiers (e.g., element symbols or integers)
    bonds : list of tuples (i, j) representing undirected edges

    Returns:
    tuple : A canonical tuple of integers representing the graph isomorphism-invariant coloring.
    """
    n = len(atoms)
    # Build adjacency list
    adj = [[] for _ in range(n)]
    for u, v, o in bonds:
        adj[u].append((v, o))
        adj[v].append((u, o))

    # Initial coloring based on atom types
    atom_to_int = {}
    colors = []
    for a in atoms:
        if a not in atom_to_int:
            atom_to_int[a] = len(atom_to_int)
        colors.append(atom_to_int[a])

    # Weisfeiler-Lehman iterations
    max_iters = 10
    for _ in range(max_iters):
        new_colors = [0] * n
        color_map = {}
        next_color = 0
        for i in range(n):
            neighbor_colors = sorted([colors[j] for j in adj[i]])
            key = (colors[i], tuple(neighbor_colors))
            if key not in color_map:
                color_map[key] = next_color
                next_color += 1
            new_colors[i] = color_map[key]
        colors = new_colors
        # Stop if all colors are unique
        if len(set(colors)) == n:
            break

    # Individualization-refinement: if any color class has more than one node,
    # individualize the first node in that class by giving it a unique negative color.
    classes = defaultdict(list)
    for i, c in enumerate(colors):
        classes[c].append(i)

    individualized = False
    for cls in classes.values():
        if len(cls) > 1:
            node = cls[0]  # pick the first node in the class
            colors[node] = -len(classes) - 1  # unique negative color
            individualized = True
            break

    if individualized:
        # Refine once more after individualization
        new_colors = [0] * n
        color_map = {}
        next_color = 0
        for i in range(n):
            neighbor_colors = sorted([colors[j] for j in adj[i]])
            key = (colors[i], tuple(neighbor_colors))
            if key not in color_map:
                color_map[key] = next_color
                next_color += 1
            new_colors[i] = color_map[key]
        colors = new_colors

    # Produce canonical key: sort nodes by color, then by index, and return tuple of colors
    sorted_nodes = sorted([(colors[i], i) for i in range(n)])
    canonical = tuple(color for color, idx in sorted_nodes)
    return canonical
