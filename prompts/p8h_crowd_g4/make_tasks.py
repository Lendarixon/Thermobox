"""Crowd group 4: numba version of body.processing_value core. Run: python make_tasks.py > tasks.json"""
import json
REF = r'''
import numpy as np
def ref(s, inputs, atoms, n, w, need, p, m, e, syn, g):
    s = s.copy(); need = need.copy()
    possible = ((inputs == 0) | (s > 0)).all(axis=1)
    inputs, atoms, n, w = inputs[possible], atoms[possible], n[possible], w[possible]
    k = len(n)
    spent, total = np.zeros(k, dtype=bool), 0.0
    if not k:
        return 0.0
    for delay in range(1, k + 1):
        q = np.divide(s, inputs, out=np.full(inputs.shape, np.inf), where=inputs > 0).min(axis=1)
        filling = (atoms > 0) & (need > 0)
        bp = np.divide(need, atoms, out=np.full(atoms.shape, np.inf), where=filling).min(axis=1)
        q = np.minimum(q, bp)
        unit_work = w + syn * ((atoms * filling) @ m)
        affordable = np.divide(e, unit_work, out=np.full(k, np.inf), where=unit_work > 0)
        q = np.minimum(q, affordable)
        kept = np.minimum(need, q[:, None] * atoms)
        assembly = syn * (kept @ m)
        scores = np.where(spent, 0, g ** delay * (q * n - assembly + kept @ p))
        j = int(np.argmax(scores))
        if scores[j] <= 0:
            break
        s = np.maximum(0, s - q[j] * inputs[j])
        need = np.maximum(0, need - kept[j])
        e = max(0, e + q[j] * n[j] - assembly[j])
        total += scores[j]
        spent[j] = True
    return float(total)
'''
PROMPT = r'''Write a Python module with a numba-compiled function `planner(s, inputs, atoms, n, w, need, p, m, e, syn, g)`
that returns EXACTLY the same float as the reference NumPy function below (relative difference <= 1e-9), using explicit
loops (no np.divide with where=, no fancy indexing, no matmul). Decorate it with `@numba.njit(cache=False)`
(`import numba`, `import numpy as np`). Arguments: s (float64[G]), inputs (float64[K,G]), atoms (float64[K,E]),
n (float64[K]), w (float64[K]), need (float64[E]), p (float64[E]), m (float64[E]), e, syn, g (floats). Do not modify
the input arrays (copy s and need first). Rules of the reference, step by step:
1. A row r is "possible" if for every column c: inputs[r,c] == 0 or s[c] > 0. Only possible rows take part (keep their
   original order). If there are none, return 0.0.
2. spent[r] = False for all possible rows; total = 0.0. For delay = 1, 2, ..., K (K = number of possible rows):
   a. For each possible row r: q = min over c with inputs[r,c] > 0 of s[c]/inputs[r,c] (inf if no such c).
      bp = min over x with atoms[r,x] > 0 and need[x] > 0 of need[x]/atoms[r,x] (inf if none); q = min(q, bp).
      unit_work = w[r] + syn * sum over x of (atoms[r,x] if (atoms[r,x] > 0 and need[x] > 0) else 0) * m[x].
      affordable = e / unit_work if unit_work > 0 else inf; q = min(q, affordable).
      kept[x] = min(need[x], q * atoms[r,x]) for every x. assembly = syn * sum_x kept[x]*m[x].
      score = 0.0 if spent[r] else g**delay * (q*n[r] - assembly + sum_x kept[x]*p[x]).
   b. j = the possible row with the largest score (first one on ties, in original order). If score_j <= 0: stop.
   c. s[c] = max(0, s[c] - q_j * inputs[j,c]); need[x] = max(0, need[x] - kept_j[x]);
      e = max(0, e + q_j*n[j] - assembly_j); total += score_j; spent[j] = True.
3. Return total.
Note: q can be inf only if a row has no positive input, which never happens in valid inputs (every row has at least
one positive input). Use only numpy and numba.
'''
TEST = REF + r'''
import numpy as np
from cand import planner

def case(rng, K, G, E):
    s = rng.uniform(0, 5, G) * (rng.random(G) > 0.2)
    inputs = rng.uniform(0, 3, (K, G)) * (rng.random((K, G)) > 0.5)
    for r in range(K):
        if not (inputs[r] > 0).any():
            inputs[r, rng.integers(G)] = rng.uniform(0.1, 2)
    atoms = rng.uniform(0, 4, (K, E)) * (rng.random((K, E)) > 0.4)
    n = rng.normal(0, 5, K); w = rng.uniform(0, 3, K)
    need = rng.uniform(0, 3, E) * (rng.random(E) > 0.3); p = rng.uniform(0, 6, E); m = rng.uniform(1, 30, E)
    return s, inputs, atoms, n, w, need, p, m, float(rng.uniform(0, 50)), float(rng.uniform(0, 0.5)), float(rng.uniform(0.5, 1.0))

def test_random_equal():
    rng = np.random.default_rng(7)
    for t in range(300):
        K, G, E = int(rng.integers(1, 7)), int(rng.integers(1, 6)), int(rng.integers(1, 10))
        args = case(rng, K, G, E)
        a = ref(*[x.copy() if hasattr(x, 'copy') else x for x in args])
        b = planner(*[x.copy() if hasattr(x, 'copy') else x for x in args])
        assert abs(a - b) <= 1e-9 * max(1.0, abs(a)), (t, a, b)

def test_inputs_not_modified():
    rng = np.random.default_rng(3)
    args = case(rng, 4, 3, 5)
    s0, need0 = args[0].copy(), args[5].copy()
    planner(*args)
    assert (args[0] == s0).all() and (args[5] == need0).all()

def test_no_possible_rows():
    s = np.zeros(2); inputs = np.array([[1.0, 0.0]]); atoms = np.ones((1, 3))
    assert planner(s, inputs, atoms, np.ones(1), np.zeros(1), np.ones(3), np.ones(3), np.ones(3), 10.0, 0.1, 0.9) == 0.0
'''
print(json.dumps(dict(tasks=[dict(name="planner", prompt=PROMPT + "\nReference:\n```python" + REF + "```\n", test=TEST,
                                  target="prompts/p8h_crowd_g4/out/planner.py")]), indent=1))
