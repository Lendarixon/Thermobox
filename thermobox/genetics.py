"""Byte genomes, costly traits, and conservative reproduction.

All random choices use the caller's numpy Generator. Lifespan is a reference
age, not a hard death deadline; age_hazard supplies a soft per-tick hazard.
"""
from .contracts import *
from . import inventory as inv


TRAIT_RANGES = np.array([
    (0.5, 1.5), (1, 5), (0.4, 1.0), (0.2, 2.0),
    (0.80, 0.99), (0, 1), (0, 1), (0, 1),
    (0.5, 2.0), (0.5, 2.0), (0.7, 1.3), (1, 3),
    (0, 1), (4, 20), (0, 1), (0.6, 1.6),
], dtype=np.float64)

# Capability genes cost more than preference genes. Costs are energy/tick in
# default base_metab=1 units; the caller may scale by cfg.base_metab.
_COST_WEIGHTS = np.array([
    2.0, 1.5, 1.5, 2.0, 0.4, 0.3, 0.3, 0.4,
    2.0, 1.5, 1.0, 1.8, 1.5, 1.5, 0.5, 1.8,
], dtype=np.float64)
_COST_SCALE = 0.08 / (np.mean((np.arange(256) / 255.0) ** 2.5) * _COST_WEIGHTS.sum())
MUTATION_RATE = 0.004
ASEXUAL_MUTATION_RATE = 0.008
CHILD_ENDOWMENT = 24.0
BIRTH_COST = 2.0
REPRO_RESERVE = 5.0
KNOWLEDGE_FRACTION = 0.3


def gene(a, i, g):
    """Return one byte gene normalized to [0, 1]."""
    return float(a["genome"][i, g]) / 255.0


def trait(genome_row, g):
    """Linearly map a byte to its range; perception rounds to nearest cell."""
    lo, hi = TRAIT_RANGES[g]
    value = lo + (hi - lo) * float(genome_row[g]) / 255.0
    return int(np.floor(value + 0.5)) if g == G_PERCEPT else float(value)


def vigilance(genome_rows):
    """Derived watchfulness in [0, 1]; perceptiveness and caution share its cost.

    Accepts a single genome or a batch, without adding another heritable byte.
    """
    rows = np.asarray(genome_rows)
    if rows.ndim == 1:
        return (int(rows[G_PERCEPT]) + 255 - int(rows[G_RISK])) / 510.0
    return (rows[..., G_PERCEPT].astype(np.float64)
            + 255.0 - rows[..., G_RISK].astype(np.float64)) / 510.0


def gene_cost(genome_rows):
    """Convex sum c[g]*(byte/255)**2.5, returned as float32[N].

    Uniform random bytes average 0.08 energy/tick (8% of default metabolism).
    A midpoint genome costs about 0.05; all-max costs about 0.28. This
    penalizes redundant capabilities even when their ecological benefit caps.
    """
    rows = np.asarray(genome_rows)
    if rows.ndim != 2 or rows.shape[1] != N_GENES:
        raise ValueError("genome_rows must have shape [N, N_GENES]")
    normalized = rows.astype(np.float64) / 255.0
    return np.asarray((normalized ** 2.5 @ _COST_WEIGHTS) * _COST_SCALE,
                      dtype=np.float32)


def crossover(g1, g2, rng):
    """Return a new genome with independent fair parental choice per bit."""
    g1, g2 = np.asarray(g1, dtype=np.uint8), np.asarray(g2, dtype=np.uint8)
    if g1.shape != (N_GENES,) or g2.shape != (N_GENES,):
        raise ValueError("parents must be N_GENES byte vectors")
    mask = rng.integers(0, 256, size=N_GENES, dtype=np.uint8)
    return (g1 & mask) | (g2 & np.bitwise_not(mask))


def mutate(g, rng, p=MUTATION_RATE):
    """Return a copy, independently flipping every bit with probability p."""
    if not np.isfinite(p) or not 0 <= p <= 1:
        raise ValueError("mutation probability must be in [0, 1]")
    genome = np.asarray(g, dtype=np.uint8)
    if genome.shape != (N_GENES,):
        raise ValueError("genome must be an N_GENES byte vector")
    flips = rng.random((N_GENES, GENE_BITS)) < p
    mask = np.packbits(flips, axis=1, bitorder="little")[:, 0]
    return genome ^ mask


def reproduce(a, i, j_or_none, child, rng, tick, cfg):
    """Create a child in an inactive, energy-free, inventory-free slot.

    Parent i alone pays (CHILD_ENDOWMENT+BIRTH_COST)*base_metab; the optional
    living partner donates genes and half the L2 model. Energy must exceed
    that payment plus REPRO_RESERVE*base_metab/fecundity. Birth cost is heat
    for the caller's accounting. No inventory is created, moved, or erased.

    Randomly inherit 30% of i's occupied slots (stochastic rounding), keeping
    their associative positions and original timestamps, conf*0.6, hops+1.
    Transmission source becomes i's id. L2 is the parental mean times 0.5.
    Refused births leave both arrays and the RNG unchanged.
    """
    n = len(a["alive"])
    j = j_or_none
    indices = (i, child) if j is None else (i, j, child)
    if any(not isinstance(k, (int, np.integer)) or not 0 <= k < n for k in indices):
        return False
    if child == i or (j is not None and (j == i or child == j)):
        return False
    if not a["alive"][i] or a["alive"][child] or (j is not None and not a["alive"][j]):
        return False
    if (a["energy"][child] != 0 or np.any(a["inv_qty"][child] != 0)):
        return False
    base = float(cfg.base_metab)
    if not np.isfinite(base) or base <= 0 or cfg.width <= 0 or cfg.height <= 0:
        raise ValueError("positive metabolism and world dimensions required")
    endowment, cost = CHILD_ENDOWMENT * base, BIRTH_COST * base
    threshold = endowment + cost + REPRO_RESERVE * base / trait(a["genome"][i], G_FECUND)
    energy = float(a["energy"][i])
    if not np.isfinite(energy) or energy <= threshold or a["health"][i] <= 0:
        return False
    x, y = int(a["x"][i]), int(a["y"][i])
    if not 0 <= x < cfg.width or not 0 <= y < cfg.height:
        return False
    new_id = int(np.max(a["id"])) + 1
    if new_id > np.iinfo(a["id"].dtype).max:
        return False

    genome = (mutate(a["genome"][i], rng, ASEXUAL_MUTATION_RATE) if j is None
              else mutate(crossover(a["genome"][i], a["genome"][j], rng), rng))
    slots = np.flatnonzero((a["m_kind"][i] != K_EMPTY) & (a["m_conf"][i] > 0))
    expected = KNOWLEDGE_FRACTION * len(slots)
    count = int(np.floor(expected)) + int(rng.random() < expected % 1)
    inherited = rng.choice(slots, size=count, replace=False)
    # Sample only real neighboring cells: no wrapping across world edges.
    neighbors = [(u, v) for u, v in ((x, y), (x-1, y), (x+1, y), (x, y-1), (x, y+1))
                 if 0 <= u < cfg.width and 0 <= v < cfg.height]
    x, y = neighbors[int(rng.integers(len(neighbors)))]

    # Reset every contract-owned field, including stale state in recycled slots.
    for key in AGENT_FIELDS:
        a[key][child] = 0
    for key in ("inv_cid", "parent", "attacked_by", "m_src"):
        a[key][child] = -1
    a["alive"][child] = True
    a["id"][child], a["parent"][child] = new_id, a["id"][i]
    a["born"][child] = tick
    a["x"][child], a["y"][child] = x, y
    a["health"][child] = 1.0
    a["genome"][child] = genome
    a["energy"][child] = endowment
    a["energy"][i] = energy - endowment - cost
    a["wealth_peak"][child] = a["energy"][child]
    for key in ("m_kind", "m_subj", "m_val", "m_stamp"):
        a[key][child, inherited] = a[key][i, inherited]
    a["m_conf"][child, inherited] = a["m_conf"][i, inherited] * 0.6
    a["m_hops"][child, inherited] = np.minimum(
        a["m_hops"][i, inherited].astype(np.int16) + 1, 127)
    a["m_src"][child, inherited] = a["id"][i]
    for key in ("l2_w", "l2_b"):
        a[key][child] = (0.5 * a[key][i] if j is None
                         else 0.25 * a[key][i] + 0.25 * a[key][j])
    return True


def lifespan_ticks(genome_row, cfg):
    """Reference age in ticks: 50 days times the longevity trait."""
    return float(cfg.ticks_per_day * 50 * trait(genome_row, G_LONGEV))


def reproduce_body(a, i, j, child, rng, tick, cfg, profiles, mass, work_for):
    """Preview inheritance on a cloned RNG, then commit an atom/energy split.

    Uses the legacy bit mutation, neighboring-cell birth and memory inheritance
    rules. No endowment, sat inheritance, fecundity gate or birth heat applies.
    work_for(genome, x, y, energy) quotes the next mandatory metabolic demand.
    """
    import copy
    from .body import birth_composition, split_body
    if (not a['alive'][i] or a['health'][i] <= 0 or a['alive'][child] or child == i
            or a['energy'][child] != 0 or np.any(a['inv_qty'][child] != 0)
            or (a['body'][i] < 2 * a['body_birth'][i]).any()):
        return False
    preview = copy.deepcopy(rng)
    genome = (mutate(a['genome'][i], preview, ASEXUAL_MUTATION_RATE) if j is None
              else mutate(crossover(a['genome'][i], a['genome'][j], preview), preview))
    locus = int(a['body_gene'][i])
    if j is not None:
        mask = int(preview.integers(256))
        locus = (locus & mask) | (int(a['body_gene'][j]) & (255 ^ mask))
    flips = preview.random(GENE_BITS) < (ASEXUAL_MUTATION_RATE if j is None else MUTATION_RATE)
    locus ^= int(np.packbits(flips, bitorder='little')[0])
    birth = birth_composition(locus, profiles)
    slots = np.flatnonzero((a['m_kind'][i] != K_EMPTY) & (a['m_conf'][i] > 0))
    expected = KNOWLEDGE_FRACTION * len(slots)
    count = int(np.floor(expected)) + int(preview.random() < expected % 1)
    inherited = preview.choice(slots, size=count, replace=False)
    records = np.flatnonzero(a['body_m_cid'][i] >= 0)
    expected = KNOWLEDGE_FRACTION * len(records)
    count = int(np.floor(expected)) + int(preview.random() < expected % 1)
    body_inherited = preview.choice(records, size=count, replace=False)
    px, py = int(a['x'][i]), int(a['y'][i])
    neighbors = [(x, y) for x, y in ((px, py), (px-1, py), (px+1, py), (px, py-1), (px, py+1))
                 if 0 <= x < cfg.width and 0 <= y < cfg.height]
    x, y = neighbors[int(preview.integers(len(neighbors)))]
    half_energy = float(a['energy'][i]) / 2
    work = (work_for(a['genome'][i], px, py, half_energy), work_for(genome, x, y, half_energy))
    split = split_body(a['body'][i], a['body_birth'][i], birth, float(a['energy'][i]), work, mass)
    if split is None:
        return False
    new_id = int(a['id'].max()) + 1
    for key in (*AGENT_FIELDS, *BODY_FIELDS):
        a[key][child] = 0
    for key in ('inv_cid', 'parent', 'attacked_by', 'm_src', 'body_m_cid', 'body_m_recipe'):
        a[key][child] = -1
    a['alive'][child] = True
    a['id'][child], a['parent'][child], a['born'][child] = new_id, a['id'][i], tick
    a['x'][child], a['y'][child], a['health'][child] = x, y, 1
    a['genome'][child], a['body_gene'][child], a['body_birth'][child] = genome, locus, birth
    a['body'][i], a['body'][child], a['energy'][i], a['energy'][child] = split
    a['wealth_peak'][child] = a['energy'][child]
    for key in ('m_kind', 'm_subj', 'm_val', 'm_stamp'):
        a[key][child, inherited] = a[key][i, inherited]
    a['m_conf'][child, inherited] = a['m_conf'][i, inherited] * 0.6
    a['m_hops'][child, inherited] = np.minimum(a['m_hops'][i, inherited].astype(np.int16) + 1, 127)
    a['m_src'][child, inherited] = a['id'][i]
    for key in BODY_FIELDS:
        if key.startswith('body_m_'):
            a[key][child, body_inherited] = a[key][i, body_inherited]
    a['body_m_conf'][child, body_inherited] *= 0.6
    for key in ('l2_w', 'l2_b'):
        a[key][child] = 0.5 * a[key][i] if j is None else 0.25 * (a[key][i] + a[key][j])
    rng.bit_generator.state = preview.bit_generator.state
    return True


def reproduce_body_sexual(a, i, j, child, rng, tick, cfg, profiles, mass, work_for,
                          share_i=0.5, share_j=0.5):
    """Two-parent sexual reproduction in body mode with exact mass and energy conservation.

    Parents i and j contribute child_birth atoms and child_energy in proportions
    (share_i, share_j) derived from sexgen anisogamy investment weights, while
    retaining at least their own body_birth and next-tick mandatory work.
    """
    import copy
    from .body import birth_composition
    if (j is None or j == i or child == i or child == j
            or not a['alive'][i] or not a['alive'][j]
            or a['health'][i] <= 0 or a['health'][j] <= 0
            or a['alive'][child] or a['energy'][child] != 0
            or np.any(a['inv_qty'][child] != 0)):
        return False
    s_tot = float(share_i) + float(share_j)
    if s_tot <= 0.0:
        return False
    s_i = float(share_i) / s_tot
    s_j = 1.0 - s_i

    preview = copy.deepcopy(rng)
    genome = mutate(crossover(a['genome'][i], a['genome'][j], preview), preview)
    mask = int(preview.integers(256))
    locus = (int(a['body_gene'][i]) & mask) | (int(a['body_gene'][j]) & (255 ^ mask))
    flips = preview.random(GENE_BITS) < MUTATION_RATE
    locus ^= int(np.packbits(flips, bitorder='little')[0])
    birth = birth_composition(locus, profiles)

    contrib_body_i = s_i * birth
    contrib_body_j = birth - contrib_body_i
    if ((a['body'][i] < a['body_birth'][i] + contrib_body_i).any()
            or (a['body'][j] < a['body_birth'][j] + contrib_body_j).any()):
        return False

    slots = np.flatnonzero((a['m_kind'][i] != K_EMPTY) & (a['m_conf'][i] > 0))
    expected = KNOWLEDGE_FRACTION * len(slots)
    count = int(np.floor(expected)) + int(preview.random() < expected % 1)
    inherited = preview.choice(slots, size=count, replace=False)
    records = np.flatnonzero(a['body_m_cid'][i] >= 0)
    expected = KNOWLEDGE_FRACTION * len(records)
    count = int(np.floor(expected)) + int(preview.random() < expected % 1)
    body_inherited = preview.choice(records, size=count, replace=False)

    px, py = int(a['x'][i]), int(a['y'][i])
    neighbors = [(nx, ny) for nx, ny in ((px, py), (px-1, py), (px+1, py), (px, py-1), (px, py+1))
                 if 0 <= nx < cfg.width and 0 <= ny < cfg.height]
    x, y = neighbors[int(preview.integers(len(neighbors)))]

    e_i, e_j = float(a['energy'][i]), float(a['energy'][j])
    jx, jy = int(a['x'][j]), int(a['y'][j])
    work_i = work_for(a['genome'][i], px, py, e_i)
    work_j = work_for(a['genome'][j], jx, jy, e_j)
    max_e_i = max(0.0, e_i - work_i)
    max_e_j = max(0.0, e_j - work_j)
    cap_i = max_e_i / s_i if s_i > 0.0 else np.inf
    cap_j = max_e_j / s_j if s_j > 0.0 else np.inf
    child_e = min(cap_i, cap_j, 0.5 * (s_i * e_i + s_j * e_j))
    if not np.isfinite(child_e) or child_e <= 0.0:
        return False
    contrib_e_i = s_i * child_e
    contrib_e_j = child_e - contrib_e_i
    if (e_i - contrib_e_i < work_for(a['genome'][i], px, py, e_i - contrib_e_i)
            or e_j - contrib_e_j < work_for(a['genome'][j], jx, jy, e_j - contrib_e_j)
            or child_e < work_for(genome, x, y, child_e)):
        return False

    new_id = int(a['id'].max()) + 1
    for key in (*AGENT_FIELDS, *BODY_FIELDS):
        a[key][child] = 0
    for key in ('inv_cid', 'parent', 'attacked_by', 'm_src', 'body_m_cid', 'body_m_recipe'):
        a[key][child] = -1
    a['alive'][child] = True
    a['id'][child], a['parent'][child], a['born'][child] = new_id, a['id'][i], tick
    a['x'][child], a['y'][child], a['health'][child] = x, y, 1
    a['genome'][child], a['body_gene'][child], a['body_birth'][child] = genome, locus, birth
    a['body'][i] = a['body'][i] - contrib_body_i
    a['body'][j] = a['body'][j] - contrib_body_j
    a['body'][child] = contrib_body_i + contrib_body_j
    a['energy'][i] = e_i - contrib_e_i
    a['energy'][j] = e_j - contrib_e_j
    a['energy'][child] = contrib_e_i + contrib_e_j
    a['wealth_peak'][child] = a['energy'][child]
    for key in ('m_kind', 'm_subj', 'm_val', 'm_stamp'):
        a[key][child, inherited] = a[key][i, inherited]
    a['m_conf'][child, inherited] = a['m_conf'][i, inherited] * 0.6
    a['m_hops'][child, inherited] = np.minimum(a['m_hops'][i, inherited].astype(np.int16) + 1, 127)
    a['m_src'][child, inherited] = a['id'][i]
    for key in BODY_FIELDS:
        if key.startswith('body_m_'):
            a[key][child, body_inherited] = a[key][i, body_inherited]
    a['body_m_conf'][child, body_inherited] *= 0.6
    for key in ('l2_w', 'l2_b'):
        a[key][child] = 0.25 * (a[key][i] + a[key][j])
    rng.bit_generator.state = preview.bit_generator.state
    return True


def kin_r(pedigree, id_a: int, id_b: int, depth: int = 3) -> float:
    """Wright's coefficient of relatedness r(id_a, id_b) up to `depth` generations.

    `pedigree` maps agent_id -> (parent1_id, parent2_id) with -1 for unknown.
    Returns 1.0 for self, 0.5 for parent-child or full siblings, 0.25 for
    half-siblings or grandparent-grandchild, 0.125 for first cousins, etc.
    """
    a_id, b_id = int(id_a), int(id_b)
    if a_id < 0 or b_id < 0:
        return 0.0
    if a_id == b_id:
        return 1.0

    def _paths(start_id: int):
        out = []
        queue = [[start_id]]
        while queue:
            path = queue.pop(0)
            out.append(path)
            if len(path) - 1 < depth:
                p1, p2 = pedigree.get(path[-1], (-1, -1))
                for p in (p1, p2):
                    if p >= 0 and p not in path:
                        queue.append(path + [p])
        return out

    paths_a = _paths(a_id)
    paths_b = _paths(b_id)
    r_sum = 0.0
    for pa in paths_a:
        sa = set(pa[:-1])
        for pb in paths_b:
            if pa[-1] == pb[-1] and not (sa & set(pb[:-1])):
                d = (len(pa) - 1) + (len(pb) - 1)
                if d > 0:
                    r_sum += 0.5 ** d
    return float(min(1.0, max(0.0, r_sum)))


def age_hazard(genome_row, age_ticks, cfg):
    """Soft senescence probability per tick, to be sampled by the caller.

    A Weibull survival curve exp(-(age/lifespan)**6) gives little juvenile
    mortality and increasing risk near the reference lifespan, without a cliff.
    """
    lifespan = lifespan_ticks(genome_row, cfg)
    if not np.isfinite(lifespan) or lifespan <= 0:
        raise ValueError("lifespan must be positive")
    age = max(0.0, float(age_ticks))
    # Stable difference ((age+1)**6-age**6), capped before overflow.
    x, step = min(age / lifespan, 1e6), min(1.0 / lifespan, 1e6)
    delta = sum(coefficient * x**k * step**(6-k)
                for k, coefficient in enumerate((1, 6, 15, 20, 15, 6)))
    return float(-np.expm1(-delta))


def gene_diversity(a, alive_idx):
    """Mean byte variance / (255**2/4), so balanced endpoints give one."""
    rows = np.asarray(a["genome"][alive_idx], dtype=np.float64)
    if rows.size == 0 or len(rows) < 2:
        return 0.0
    return float(np.clip(4.0 * np.var(rows / 255.0, axis=0).mean(), 0, 1))
