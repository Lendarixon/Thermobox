"""Associative beliefs, local prediction, and shared knowledge.

Attention noise is a deterministic keyed normal perturbation: mem_write has no
RNG argument, so it never draws from or changes global random state. Exchange
uses only its caller's Generator. Repository upkeep is energy per live entry
per tick; entries expire after 1000 ticks without publication.
"""
from .contracts import *
from . import inventory as inv
import math
import os
from pathlib import Path

# Keep optional compiler artifacts local, including for play.py callers.
os.environ.setdefault("NUMBA_CACHE_DIR", str(Path(__file__).resolve().parents[1] / ".numba_cache"))
os.environ.setdefault("NUMBA_NUM_THREADS", "6")
try:
    from numba import njit
    _JIT_ENABLED = os.environ.get('NUMBA_DISABLE_JIT') != '1'
except ImportError:
    _JIT_ENABLED = False
    def njit(*args, **kwargs):
        return lambda function: function


@njit(cache=True)
def _best_slot(kinds, subjects, values, confidence, stamps, i, start,
               kind, subj, prop, tick, decay, check_prop):
    best, weight = -1, -1.0
    for slot in range(start, start + MEM_WAYS):
        if kinds[i, slot] != kind or subjects[i, slot] != subj:
            continue
        if check_prop and values[i, slot, 0] != prop:
            continue
        effective = confidence[i, slot] * math.exp(-decay * max(0, tick - stamps[i, slot]))
        if effective > weight:
            best, weight = slot, effective
    return best, weight


@njit(cache=True)
def _write_slot(kinds, subjects, values, confidence, stamps, sources, hops_array,
                i, start, kind, subj, value, conf, tick, src, hops):
    slot, _ = _best_slot(kinds, subjects, values, confidence, stamps, i, start,
                         kind, subj, value[0], tick, DEFAULT_DECAY, kind == K_PROP)
    if slot < 0 or kind == K_EPISODE:
        slot, lowest = start, float('inf')
        for candidate in range(start, start + MEM_WAYS):
            if kinds[i, candidate] == K_EMPTY:
                slot = candidate
                break
            effective = confidence[i, candidate] * math.exp(
                -DEFAULT_DECAY * max(0, tick - stamps[i, candidate]))
            if effective < lowest:
                slot, lowest = candidate, effective
    kinds[i, slot] = kind
    subjects[i, slot] = subj
    values[i, slot] = value
    confidence[i, slot] = conf
    stamps[i, slot] = tick
    sources[i, slot] = src
    hops_array[i, slot] = min(127, max(0, hops))
    return slot


DEFAULT_DECAY = 0.002
REPO_HORIZON = 1000


def _slots(kind, subj):
    start = (hash((int(subj), int(kind))) % MEM_SETS) * MEM_WAYS
    return np.arange(start, start + MEM_WAYS)


def _confidence(conf):
    conf = float(conf)
    if not np.isfinite(conf):
        raise ValueError("confidence must be finite")
    return min(1.0, max(0.0, conf))


def _value(val):
    value = np.asarray(val, dtype=np.float32)
    if value.shape != (3,) or not np.all(np.isfinite(value)):
        raise ValueError("val must be a finite three-vector")
    return value.copy()


def _effective(a, i, slots, tick, decay=DEFAULT_DECAY):
    age = np.maximum(0, int(tick) - a["m_stamp"][i, slots].astype(np.int64))
    return a["m_conf"][i, slots] * np.exp(-float(decay) * age)


def _matching(a, i, kind, subj, value=None):
    slots = _slots(kind, subj)
    match = (a["m_kind"][i, slots] == kind) & (a["m_subj"][i, slots] == subj)
    # Properties of one compound share a set, but are distinct beliefs.
    if kind == K_PROP and value is not None:
        match &= a["m_val"][i, slots, 0] == value[0]
    return slots[match]


def _keyed_normal(kind, subj, tick, src, hops, component):
    # Integer-only SplitMix64 mixing, then Box-Muller; independent of PYTHONHASHSEED.
    mask = (1 << 64) - 1
    key = 0x6A09E667F3BCC909
    for part in (kind, subj, tick, src, hops, component):
        key = (key + int(part) + 0x9E3779B97F4A7C15) & mask
        key = ((key ^ (key >> 30)) * 0xBF58476D1CE4E5B9) & mask
        key = ((key ^ (key >> 27)) * 0x94D049BB133111EB) & mask
        key ^= key >> 31
    u = ((key >> 32) + 0.5) / (1 << 32)
    v = ((key & 0xFFFFFFFF) + 0.5) / (1 << 32)
    return math.sqrt(-2.0 * math.log(u)) * math.cos(2.0 * math.pi * v)


@njit(cache=True)
def _normal64(kind, subj, tick, src, hops, component):
    key = np.uint64(0x6A09E667F3BCC909)
    for part in (kind, subj, tick, src, hops, component):
        key = key + np.uint64(part) + np.uint64(0x9E3779B97F4A7C15)
        key = (key ^ (key >> np.uint64(30))) * np.uint64(0xBF58476D1CE4E5B9)
        key = (key ^ (key >> np.uint64(27))) * np.uint64(0x94D049BB133111EB)
        key ^= key >> np.uint64(31)
    u = (float(key >> np.uint64(32)) + 0.5) / 4294967296.0
    v = (float(key & np.uint64(0xFFFFFFFF)) + 0.5) / 4294967296.0
    return math.sqrt(-2.0 * math.log(u)) * math.cos(2.0 * math.pi * v)


if not _JIT_ENABLED:
    # Python integers provide the reference wraparound when JIT is unavailable.
    _normal64 = _keyed_normal


@njit(cache=True)
def publication_slot(kinds, confidence, i):
    """Strongest occupied slot, with the same first-slot tie rule as argmax."""
    best = -1
    for slot in range(MEM_SLOTS):
        if kinds[i, slot] == K_EMPTY:
            continue
        if np.isnan(confidence[i, slot]):
            return slot
        if best < 0 or confidence[i, slot] > confidence[i, best]:
            best = slot
    return best


@njit(cache=True)
def _census_slot(mcids, stamps, cid):
    """First slot holding cid, else first empty slot, else oldest-stamp slot.

    Single pass with the same first-match/first-empty/first-minimum rules as
    flatnonzero/argmin. found is True on a cid match."""
    match, empty, oldest = -1, -1, 0
    best_stamp = stamps[0]
    for s in range(mcids.shape[0]):
        if mcids[s] == cid:
            match = s
            break
        if empty < 0 and mcids[s] < 0:
            empty = s
        if stamps[s] < best_stamp:
            best_stamp = stamps[s]
            oldest = s
    if match >= 0:
        return match, True
    if empty >= 0:
        return empty, False
    return oldest, False


@njit(cache=True)
def need_attention(memcap, energy, health, kind, prop, base_metab):
    """Allocate precision to present food/safety needs, retaining gene capacity.

    Only personal energy/health and the fact's category enter this allocation.
    Low energy sharpens food/place facts while coarsening unrelated properties.
    """
    hunger = min(1.0, max(0.0, (80 * base_metab - energy) / (80 * base_metab)))
    baseline = 0.5 + 0.4 * memcap
    relevant = (kind == K_PLACE or (kind == K_PROP and
                (prop == P_ENERGY_YIELD or prop == P_NUTRITION)))
    need = hunger if relevant else 0.0
    if kind == K_DANGER or (kind == K_PROP and
                           (prop == P_TOXICITY or prop == P_DEFENSE)):
        need = max(need, 1.0 - health)
    return min(1.0, baseline * (1.0 - 0.5 * hunger * (not relevant))
               + (1.0 - baseline) * need)


@njit(cache=True)
def _observe_places(kinds, subjects, values, confidence, stamps, sources, hops,
                    genome, energy, health, base_metab, indices, x, y,
                    width, height, bio, tick, rng):
    for row in range(len(indices)):
        i = indices[row]
        radius = int(math.floor(1 + 4 * float(genome[i, G_PERCEPT]) / 255 + 0.5))
        dx = int(rng.integers(-radius, radius + 1))
        dy = int(rng.integers(-(radius - abs(dx)), radius - abs(dx) + 1))
        cx, cy = int(x[i]) + dx, int(y[i]) + dy
        current = int(y[i]) * width + int(x[i])
        other = cy * width + cx if 0 <= cx < width and 0 <= cy < height else -1
        attention = need_attention(float(genome[i, G_MEMCAP]) / 255.0,
                                   energy[i], health[i], K_PLACE, -1, base_metab)
        for which in range(2):
            cell = current if which == 0 else other
            if cell < 0 or (which == 1 and cell == current):
                continue
            kind = 0 if bio[cell, 0] >= bio[cell, 1] else 1
            value = np.array([-1.0 - kind, float(bio[cell, kind]), 0.0], dtype=np.float32)
            perturbation = ((1.0 - attention) * 0.3 * abs(float(value[1]))
                            * _normal64(K_PLACE, cell, tick, -1, 0, 1))
            value[1] = value[1] + np.float32(perturbation)
            start = (hash((cell, K_PLACE)) % MEM_SETS) * MEM_WAYS
            _write_slot(kinds, subjects, values, confidence, stamps, sources, hops,
                        i, start, K_PLACE, cell, value, attention, tick, -1, 0)


@njit(cache=True)
def _exchange_kernel(kinds, subjects, values, confidence, stamps, sources, hops,
                     ids, i, j, tick, rng, trust, lie_prob):
    slots = np.empty(MEM_SLOTS, dtype=np.int64)
    weights = np.empty(MEM_SLOTS, dtype=np.float64)
    received_weights = np.empty(MEM_SLOTS, dtype=np.float64)
    fresh = np.empty(MEM_SLOTS, dtype=np.bool_)
    copied = np.empty((MEM_SLOTS, 3), dtype=np.float32)
    size = 0
    for slot in range(MEM_SLOTS):
        kind, subj = int(kinds[i, slot]), int(subjects[i, slot])
        if kind == K_EMPTY:
            continue
        effective = confidence[i, slot] * math.exp(-DEFAULT_DECAY * max(0, tick - stamps[i, slot]))
        received = effective * trust * 0.9 ** (int(hops[i, slot]) + 1)
        start = (hash((subj, kind)) % MEM_SETS) * MEM_WAYS
        best, prior = _best_slot(kinds, subjects, values, confidence, stamps,
                                j, start, kind, subj, values[i, slot, 0], tick,
                                DEFAULT_DECAY, kind == K_PROP)
        if received > (prior if best >= 0 else 0.0):
            slots[size], weights[size], received_weights[size] = slot, effective, received
            fresh[size] = best < 0
            copied[size] = values[i, slot]
            size += 1
    count = 0
    for _ in range(size):
        winner = -1
        for k in range(size):
            if slots[k] < 0:
                continue
            if (winner < 0 or fresh[k] > fresh[winner]
                    or (fresh[k] == fresh[winner] and weights[k] > weights[winner])
                    or (fresh[k] == fresh[winner] and weights[k] == weights[winner]
                        and slots[k] < slots[winner])):
                winner = k
        slot = slots[winner]
        slots[winner] = -1
        kind, subj = int(kinds[i, slot]), int(subjects[i, slot])
        value = copied[winner].copy()
        conf = received_weights[winner]
        start = (hash((subj, kind)) % MEM_SETS) * MEM_WAYS
        best, prior = _best_slot(kinds, subjects, values, confidence, stamps,
                                j, start, kind, subj, value[0], tick,
                                DEFAULT_DECAY, kind == K_PROP)
        if best >= 0 and prior >= conf:
            continue
        if rng.random() < lie_prob:
            if kind == K_PROP:
                value[1] *= 0.5 if rng.random() < 0.5 else 1.5
            elif kind == K_DANGER:
                value[0] = 1.0 - min(1.0, max(0.0, value[0]))
        if conf > 0:
            _write_slot(kinds, subjects, values, confidence, stamps, sources, hops,
                        j, start, kind, subj, value, min(1.0, conf), tick,
                        ids[i], int(hops[i, slot]) + 1)
            count += 1
        if count == 3:
            break
    return count


def mem_write(a, i, kind, subj, val, conf, tick, src=-1, hops=0, attn=1.0):
    """Upsert a belief; episodes append so a full set can be compressed.

    Confidence is multiplied by attention. Noise has sd
    (1-attn)*0.3*abs(value); categorical ids and padding stay exact. Repeated
    keys receive identical noise at the same tick. Zero attention writes nothing.
    """
    if kind not in range(1, N_KINDS):
        raise ValueError("unknown knowledge kind")
    value = _value(val)
    conf = _confidence(conf)
    attn = float(attn)
    if not np.isfinite(attn) or not 0 <= attn <= 1:
        raise ValueError("attention must be in [0, 1]")
    conf *= attn
    if conf <= 0:
        return -1
    components = {
        K_PROP: (1,), K_TRUST: (0,), K_DANGER: (0,),
        K_PLACE: (1,), K_RECIPE: (1,),
    }.get(kind, (0, 1, 2))
    for component in components if attn != 1.0 else ():
        value[component] += ((1.0 - attn) * 0.3 * abs(float(value[component]))
                             * _keyed_normal(kind, subj, tick, src, hops, component))
    start = (hash((int(subj), int(kind))) % MEM_SETS) * MEM_WAYS
    return _write_slot(a['m_kind'], a['m_subj'], a['m_val'], a['m_conf'], a['m_stamp'],
                       a['m_src'], a['m_hops'], int(i), start, int(kind), int(subj),
                       value, conf, int(tick), int(src), int(hops))


def mem_read(a, i, kind, subj, tick, decay=DEFAULT_DECAY):
    """Return the strongest matching belief, with lazy exponential decay.

    K_PROP can have several property indices for a subject; this API returns
    the strongest one. The returned value is a copy and reading never mutates.
    """
    if not np.isfinite(decay) or decay < 0:
        raise ValueError("decay must be finite and nonnegative")
    start = (hash((int(subj), int(kind))) % MEM_SETS) * MEM_WAYS
    best, confidence = _best_slot(a['m_kind'], a['m_subj'], a['m_val'], a['m_conf'],
                                 a['m_stamp'], int(i), start, int(kind), int(subj),
                                 0.0, int(tick), float(decay), False)
    if best < 0:
        return False, np.zeros(3, dtype=np.float32), 0.0
    return True, a["m_val"][i, best].copy(), float(confidence)


def compress(a, i, tick):
    """Merge homogeneous full episode sets into confidence-weighted classes.

    Existing class means take part with their current effective confidence.
    Independent support combines as 1-product(1-conf); the class is rehashed
    to its own set, so ordinary K_CLASS reads can find it.
    """
    merged = 0
    for start in range(0, MEM_SLOTS, MEM_WAYS):
        slots = np.arange(start, start + MEM_WAYS)
        if not np.all(a["m_kind"][i, slots] == K_EPISODE):
            continue
        subj = int(a["m_subj"][i, slots[0]])
        if not np.all(a["m_subj"][i, slots] == subj):
            continue
        existing = _matching(a, i, K_CLASS, subj)
        support = np.concatenate((slots, existing))
        weights = _effective(a, i, support, tick)
        values = a["m_val"][i, support].astype(np.float64)
        mean = np.average(values, axis=0, weights=weights) if weights.sum() > 0 else values.mean(axis=0)
        confidence = float(1.0 - np.prod(1.0 - weights))
        sources = a["m_src"][i, support]
        src = int(sources[0]) if np.all(sources == sources[0]) else -1
        hops = int(np.max(a["m_hops"][i, support]))
        a["m_kind"][i, slots] = K_EMPTY
        a["m_conf"][i, slots] = 0
        a["m_val"][i, slots] = 0
        a["m_src"][i, slots] = -1
        a["m_hops"][i, slots] = 0
        # Underflowed evidence still yields a readable class with negligible support.
        mem_write(a, i, K_CLASS, subj, mean, max(confidence, np.finfo(np.float32).tiny), tick, src, hops)
        merged += 1
    return merged


def l2_predict(a, i, feat):
    """Predict properties using the agent's eight-feature linear model."""
    feat = np.asarray(feat, dtype=np.float32)
    if feat.shape != (8,) or not np.all(np.isfinite(feat)):
        raise ValueError("feat must be a finite eight-vector")
    return np.asarray(a["l2_w"][i] @ feat + a["l2_b"][i], dtype=np.float32)


def l2_update(a, i, feat, true_props, lr, mask):
    """Masked squared-error SGD; return pre-update RMS surprise.

    Mask entries are weights in [0, 1]. Only observed properties contribute to
    surprise or updates. Learning rate is supplied by the caller (including genes).
    """
    prediction = l2_predict(a, i, feat)
    target = np.asarray(true_props, dtype=np.float32)
    weights = np.broadcast_to(np.asarray(mask, dtype=np.float32), (PROP_DIM,))
    if target.shape != (PROP_DIM,) or not np.all(np.isfinite(weights)) or np.any((weights < 0) | (weights > 1)):
        raise ValueError("invalid targets or mask")
    if not np.isfinite(lr) or lr < 0:
        raise ValueError("lr must be finite and nonnegative")
    observed = weights > 0
    if not np.any(observed):
        return 0.0
    if not np.all(np.isfinite(target[observed])):
        raise ValueError("observed targets must be finite")
    error = np.zeros(PROP_DIM, dtype=np.float32)
    error[observed] = target[observed] - prediction[observed]
    surprise = float(np.sqrt(np.sum(weights * error.astype(np.float64) ** 2) / weights.sum()))
    step = float(lr) * weights * error
    a["l2_w"][i] += np.outer(step, np.asarray(feat, dtype=np.float32))
    a["l2_b"][i] += step
    return surprise


def exchange(a, i, j, tick, rng, trust_ij, lie_prob_i):
    """Tell up to three useful beliefs; every transmission discounts by 0.9.

    A belief already h hops from its source arrives with confidence multiplied
    by trust_ij * 0.9**(h+1). Sender confidence is first decayed to tick.
    """
    trust = _confidence(trust_ij)
    lie_prob = _confidence(lie_prob_i)
    if i == j or trust == 0:
        return 0
    return _exchange_kernel(a['m_kind'], a['m_subj'], a['m_val'], a['m_conf'],
                            a['m_stamp'], a['m_src'], a['m_hops'], a['id'],
                            int(i), int(j), int(tick), rng, trust, lie_prob)


class Repo:
    """Bounded L3 repository with lazy confidence decay and publication expiry.

    query returns (found, value, effective_confidence), as mem_read does.
    upkeep_cost returns len(entries)*upkeep energy per tick, for the caller to
    charge contributors. Queries do not renew support. horizon can be adjusted
    by the settlement; the default is REPO_HORIZON ticks.
    """

    def __init__(self, capacity, upkeep):
        if int(capacity) != capacity or capacity < 0:
            raise ValueError("capacity must be a nonnegative integer")
        if not np.isfinite(upkeep) or upkeep < 0:
            raise ValueError("upkeep must be finite and nonnegative")
        self.capacity = int(capacity)
        self.upkeep = float(upkeep)
        self.horizon = REPO_HORIZON
        self.entries = {}

    def publish(self, kind, subj, val, conf, tick, contributor):
        if kind not in range(1, N_KINDS):
            raise ValueError("unknown knowledge kind")
        value, conf = _value(val), _confidence(conf)
        if self.capacity == 0 or conf == 0:
            return False
        self.decay_unsupported(tick)
        key = (int(kind), int(subj))
        if key not in self.entries and len(self.entries) >= self.capacity:
            victim = min(self.entries, key=lambda k: self._conf(self.entries[k], tick))
            del self.entries[victim]
        old = self.entries.get(key)
        contributors = set() if old is None else set(old["contributors"])
        contributors.add(int(contributor))
        self.entries[key] = dict(val=value, conf=conf, tick=int(tick), contributors=contributors)
        return True

    @staticmethod
    def _conf(entry, tick):
        return entry["conf"] * math.exp(-DEFAULT_DECAY * max(0, int(tick) - entry["tick"]))

    def query(self, kind, subj, tick):
        self.decay_unsupported(tick)
        entry = self.entries.get((int(kind), int(subj)))
        if entry is None:
            return False, np.zeros(3, dtype=np.float32), 0.0
        return True, entry["val"].copy(), self._conf(entry, tick)

    def upkeep_cost(self):
        return len(self.entries) * self.upkeep

    def decay_unsupported(self, tick):
        # Same-tick publications are fresh. Repeated local queries/publications
        # need only one expiry scan; a changed horizon still forces a rescan.
        stamp = (int(tick), self.horizon)
        if getattr(self, '_last_expiry', None) == stamp:
            return 0
        self._last_expiry = stamp
        expired = [key for key, entry in self.entries.items() if int(tick) - entry["tick"] > self.horizon]
        for key in expired:
            del self.entries[key]
        return len(expired)


def exchange_body(a, i, j, tick, trust):
    """Copy aligned, observed nutrient-route records within the existing limit.

    The body adapter uses the same lazy decay, trust discount and three-fact
    attention bound as ordinary telling. No structural or yield truth query.
    Original timestamps survive transmission, so gossip cannot renew evidence.
    """
    weights = a['body_m_conf'][i] * np.exp(-DEFAULT_DECAY * np.maximum(0, tick-a['body_m_stamp'][i]))
    slots = np.flatnonzero((a['body_m_cid'][i] >= 0) & (weights > 0))
    order = sorted(slots, key=lambda s: (-weights[s], int(s)))
    count = 0
    for s in order:
        cid = int(a['body_m_cid'][i,s])
        match = np.flatnonzero(a['body_m_cid'][j] == cid)
        received = weights[s] * trust * .9
        if match.size:
            dest = int(match[0])
            prior = float(a['body_m_conf'][j,dest]) * np.exp(-DEFAULT_DECAY * max(0,tick-int(a['body_m_stamp'][j,dest])))
            if received <= prior:
                continue
        else:
            empty = np.flatnonzero(a['body_m_cid'][j] < 0)
            dest = int(empty[0]) if empty.size else int(np.argmin(a['body_m_stamp'][j]))
        for key in ('body_m_cid','body_m_recipe','body_m_atoms','body_m_net','body_m_work','body_m_stamp'):
            a[key][j,dest] = a[key][i,s]
        a['body_m_conf'][j,dest] = a['body_m_conf'][i,s] * trust * .9
        count += 1
        if count == 3:
            break
    return count


def belief_accuracy(a, idx_array, chem, tick):
    """Mean clipped relative accuracy, using max(1, abs(truth)) as scale.

    Each K_PROP slot counts once; empty populations have accuracy zero. Bad
    property indices are ignored. Chemical truth is requested only for beliefs
    being assessed and never leaks into memory or the learned model.
    """
    indices = np.asarray(idx_array, dtype=np.intp).reshape(-1)
    rows, slots = np.nonzero(a['m_kind'][indices] == K_PROP)
    agents = indices[rows]
    values = a['m_val'][agents, slots].astype(np.float64)
    valid = (np.isfinite(values[:, 0]) & (values[:, 0] == np.floor(values[:, 0]))
             & (values[:, 0] >= 0) & (values[:, 0] < PROP_DIM))
    agents, slots, values = agents[valid], slots[valid], values[valid]
    subjects = a['m_subj'][agents, slots]
    unique, inverse = np.unique(subjects, return_inverse=True)
    if not len(unique):
        return 0.0
    truth = np.array([chem.properties(int(c)) for c in unique])[inverse, values[:, 0].astype(int)].astype(np.float64)
    finite = np.isfinite(truth) & np.isfinite(values[:, 1])
    scores = np.clip(1 - np.abs(values[finite, 1] - truth[finite]) / np.maximum(1, np.abs(truth[finite])), 0, 1)
    return float(np.mean(scores)) if scores.size else 0.0
