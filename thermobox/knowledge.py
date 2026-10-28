"""Associative beliefs, local prediction, and shared knowledge.

Attention noise is a deterministic keyed normal perturbation: mem_write has no
RNG argument, so it never draws from or changes global random state. Exchange
uses only its caller's Generator. Repository upkeep is energy per live entry
per tick; entries expire after 1000 ticks without publication.
"""
from .contracts import *
from . import inventory as inv
import math


DEFAULT_DECAY = 0.002
REPO_HORIZON = 1000


def _slots(kind, subj):
    start = (hash((int(subj), int(kind))) % MEM_SETS) * MEM_WAYS
    return np.arange(start, start + MEM_WAYS)


def _confidence(conf):
    conf = float(conf)
    if not np.isfinite(conf):
        raise ValueError("confidence must be finite")
    return float(np.clip(conf, 0.0, 1.0))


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
    for component in components:
        value[component] += ((1.0 - attn) * 0.3 * abs(float(value[component]))
                             * _keyed_normal(kind, subj, tick, src, hops, component))
    slots = _slots(kind, subj)
    match = _matching(a, i, kind, subj, value)
    if match.size and kind != K_EPISODE:
        slot = int(match[np.argmax(_effective(a, i, match, tick))])
    else:
        free = slots[a["m_kind"][i, slots] == K_EMPTY]
        slot = int(free[0] if free.size else slots[np.argmin(_effective(a, i, slots, tick))])
    a["m_kind"][i, slot] = kind
    a["m_subj"][i, slot] = subj
    a["m_val"][i, slot] = value
    a["m_conf"][i, slot] = conf
    a["m_stamp"][i, slot] = tick
    a["m_src"][i, slot] = src
    a["m_hops"][i, slot] = np.clip(hops, 0, 127)
    return slot


def mem_read(a, i, kind, subj, tick, decay=DEFAULT_DECAY):
    """Return the strongest matching belief, with lazy exponential decay.

    K_PROP can have several property indices for a subject; this API returns
    the strongest one. The returned value is a copy and reading never mutates.
    """
    if not np.isfinite(decay) or decay < 0:
        raise ValueError("decay must be finite and nonnegative")
    slots = _matching(a, i, kind, subj)
    if not slots.size:
        return False, np.zeros(3, dtype=np.float32), 0.0
    confidence = _effective(a, i, slots, tick, decay)
    best = int(np.argmax(confidence))
    return True, a["m_val"][i, slots[best]].copy(), float(confidence[best])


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
    slots = np.flatnonzero(a["m_kind"][i] != K_EMPTY)
    effective = _effective(a, i, slots, tick)
    candidates = []
    for slot, conf in zip(slots, effective):
        kind, subj = int(a["m_kind"][i, slot]), int(a["m_subj"][i, slot])
        value = a["m_val"][i, slot].copy()
        hops = int(a["m_hops"][i, slot])
        received = float(conf) * trust * 0.9 ** (hops + 1)
        matches = _matching(a, j, kind, subj, value)
        prior = float(np.max(_effective(a, j, matches, tick))) if matches.size else 0.0
        if received > prior:
            candidates.append((not bool(matches.size), float(conf), int(slot), received, value))
    candidates.sort(key=lambda item: (-item[0], -item[1], item[2]))
    count = 0
    for _, _, slot, conf, value in candidates:
        kind, subj = int(a["m_kind"][i, slot]), int(a["m_subj"][i, slot])
        # Earlier writes can fill or replace recipient slots during this exchange.
        matches = _matching(a, j, kind, subj, value)
        if matches.size and np.max(_effective(a, j, matches, tick)) >= conf:
            continue
        if rng.random() < lie_prob:
            if kind == K_PROP:
                value[1] *= 0.5 if rng.random() < 0.5 else 1.5
            elif kind == K_DANGER:
                value[0] = 1.0 - np.clip(value[0], 0.0, 1.0)
        written = mem_write(a, j, kind, subj, value, conf, tick,
                            src=int(a["id"][i]), hops=int(a["m_hops"][i, slot]) + 1)
        if written >= 0:
            count += 1
        if count == 3:
            break
    return count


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
        expired = [key for key, entry in self.entries.items() if int(tick) - entry["tick"] > self.horizon]
        for key in expired:
            del self.entries[key]
        return len(expired)


def belief_accuracy(a, idx_array, chem, tick):
    """Mean clipped relative accuracy, using max(1, abs(truth)) as scale.

    Each K_PROP slot counts once; empty populations have accuracy zero. Bad
    property indices are ignored. Chemical truth is requested only for beliefs
    being assessed and never leaks into memory or the learned model.
    """
    scores = []
    truth_cache = {}
    for i in np.asarray(idx_array, dtype=np.intp).reshape(-1):
        for slot in np.flatnonzero(a["m_kind"][i] == K_PROP):
            prop, belief, _ = a["m_val"][i, slot]
            if not np.isfinite(prop) or prop != int(prop) or not 0 <= prop < PROP_DIM:
                continue
            subj = int(a["m_subj"][i, slot])
            if subj not in truth_cache:
                truth_cache[subj] = np.asarray(chem.properties(subj))
            truth = float(truth_cache[subj][int(prop)])
            if np.isfinite(truth) and np.isfinite(belief):
                scores.append(float(np.clip(1.0 - abs(float(belief) - truth) / max(1.0, abs(truth)), 0, 1)))
    return float(np.mean(scores)) if scores else 0.0
