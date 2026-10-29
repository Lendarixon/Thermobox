Write a Python module (standard library + numpy only) with ONE public function:

    def canonical_key(atoms: tuple[int, ...], bonds: tuple[tuple[int, int, int], ...]) -> tuple

atoms[i] is the element label of vertex i; bonds are undirected (i, j, order) with order in {1, 2, 3}; the graph is connected; up to 64 vertices.
Return a hashable canonical form: two inputs get the same key if and only if they are isomorphic as vertex-labelled, edge-labelled graphs (an isomorphism must preserve element labels and bond orders).

Requirements:
- Exact, not probabilistic: no hash collisions allowed between non-isomorphic graphs. A good approach: colour refinement (1-dimensional Weisfeiler-Leman with element labels as initial colours and bond orders in the neighbour multisets), then individualisation-refinement search over the cells of the coarsest non-discrete partition, keeping the lexicographically smallest relabelled edge list; prune with automorphisms found (orbit pruning) so highly symmetric graphs (rings of 48 atoms) stay fast.
- Return value: (tuple of element labels in canonical order, sorted tuple of (i, j, order) with i < j in canonical indices).
- It must be at least 3x faster than a straightforward implementation on graphs of 30-64 vertices: use integer colours, avoid re-sorting full neighbour lists in the inner loop, refine only cells that changed (queue of splitter cells).
- Tests that will be run: invariance under random vertex permutations and bond shuffles, distinct keys for non-isomorphic graphs (molecules from a chemistry engine and 40 random connected graphs of 30-64 vertices), bond order and labels distinguish graphs, a 48-vertex alternating ring under 2 s, and a speed comparison against a reference canonicaliser (must be >= 3x faster).
