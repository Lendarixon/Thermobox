"""Information-transfer primitive: channels, lexicons, and transmission."""
from __future__ import annotations
from dataclasses import dataclass
import numpy as np


@dataclass
class ChannelSpec:
    medium: str
    range: int
    bandwidth: int
    alphabet: int
    noise: float
    persistence: float
    emit_cost: float
    attend_cost: float


class Lexicons:
    """Agent communication lexicons: production patterns and perceptual associations."""

    def __init__(
        self,
        n_agents: int,
        n_meanings: int,
        alphabet: int,
        symbols: int,
        rng: np.random.Generator | int | None = None,
    ) -> None:
        self.n_agents = int(n_agents)
        self.n_meanings = int(n_meanings)
        self.alphabet = int(alphabet)
        self.symbols = int(symbols)

        if rng is None or isinstance(rng, (int, np.integer)):
            gen = np.random.default_rng(rng)
        else:
            gen = rng

        # production[N, M, symbols] int
        self._production = gen.integers(
            0, self.alphabet, size=(self.n_agents, self.n_meanings, self.symbols), dtype=np.int32
        )

        # assoc[N, M, alphabet] float: baseline noise + boost for agent's own production symbols
        self._assoc = gen.uniform(
            0.05, 0.2, size=(self.n_agents, self.n_meanings, self.alphabet)
        ).astype(np.float32)

        for i in range(self.n_agents):
            for m in range(self.n_meanings):
                for idx, s in enumerate(self._production[i, m]):
                    self._assoc[i, m, s] += float(gen.uniform(0.8, 1.0) / (idx + 1))

    @property
    def production(self) -> np.ndarray:
        return self._production

    @production.setter
    def production(self, val: np.ndarray) -> None:
        self._production = val

    @property
    def assoc(self) -> np.ndarray:
        return self._assoc

    @assoc.setter
    def assoc(self, val: np.ndarray) -> None:
        self._assoc = val


def encode(
    lex: Lexicons,
    speaker: int,
    meaning: int,
    rng: np.random.Generator | int | None = None,
) -> np.ndarray:
    """Encode meaning into a pattern using speaker's production table."""
    return lex.production[speaker, meaning].copy()


def transmit(
    pattern: np.ndarray | list[int],
    distance: float | int,
    crowding: float | int,
    spec: ChannelSpec,
    rng: np.random.Generator | int | None = None,
) -> np.ndarray:
    """Transmit pattern through medium, returning corrupted pattern due to noise and attenuation."""
    if rng is None or isinstance(rng, (int, np.integer)):
        gen = np.random.default_rng(rng)
    else:
        gen = rng

    pat = np.asarray(pattern, dtype=np.int32).copy()
    if pat.size == 0:
        return pat

    if spec.bandwidth > 0 and pat.size > spec.bandwidth:
        pat = pat[:spec.bandwidth]

    # Effective error probability calculation
    if spec.range > 0 and distance > spec.range:
        err_prob = 1.0
    else:
        dist_factor = (float(distance) / float(spec.range)) if spec.range > 0 else 0.0
        dist_factor = min(1.0, max(0.0, dist_factor))
        crowd_factor = min(1.0, max(0.0, float(crowding) * 0.1))
        base_noise = float(np.clip(spec.noise, 0.0, 1.0))
        err_prob = min(1.0, base_noise + (1.0 - base_noise) * (0.5 * dist_factor + 0.5 * crowd_factor))

    if err_prob <= 0.0:
        return pat

    corrupted = pat.copy()
    mask = gen.random(size=corrupted.shape) < err_prob
    if np.any(mask):
        if spec.alphabet > 1:
            shift = gen.integers(1, spec.alphabet, size=np.count_nonzero(mask), dtype=np.int32)
            corrupted[mask] = (corrupted[mask] + shift) % spec.alphabet
        else:
            corrupted[mask] = 0
    return corrupted


def decode(
    lex: Lexicons,
    listener: int,
    pattern: np.ndarray | list[int],
) -> tuple[int, float]:
    """Decode pattern into (meaning, confidence) via listener's own assoc."""
    pat = np.asarray(pattern, dtype=np.int32)
    if pat.size == 0 or lex.n_meanings == 0:
        return (0, 0.0)

    valid_symbols = pat[(pat >= 0) & (pat < lex.alphabet)]
    if valid_symbols.size == 0:
        return (0, 0.0)

    listener_assoc = lex.assoc[listener]
    scores = np.sum(listener_assoc[:, valid_symbols], axis=-1)
    best_meaning = int(np.argmax(scores))

    pos_scores = np.maximum(0.0, scores)
    total = float(np.sum(pos_scores))
    if total > 0.0:
        confidence = float(pos_scores[best_meaning] / total)
    else:
        confidence = float(1.0 / lex.n_meanings)

    return (best_meaning, confidence)


def learn_from_outcome(
    lex: Lexicons,
    listener: int,
    pattern: np.ndarray | list[int],
    meaning_decoded: int,
    reward: float,
    lr: float,
) -> None:
    """Update listener's associations based on task reward."""
    pat = np.asarray(pattern, dtype=np.int32)
    delta = float(lr * reward)
    if pat.size == 0:
        return
    for s in np.unique(pat):
        if 0 <= s < lex.alphabet:
            lex.assoc[listener, meaning_decoded, s] = max(
                0.0, float(lex.assoc[listener, meaning_decoded, s] + delta)
            )


def learn_ostensive(
    lex: Lexicons,
    listener: int,
    pattern: np.ndarray | list[int],
    referent_meaning: int,
    lr: float,
) -> None:
    """Update listener's associations given known referent meaning."""
    pat = np.asarray(pattern, dtype=np.int32)
    lr = float(lr)
    if pat.size == 0 or lr <= 0.0 or lex.n_meanings == 0:
        return
    valid_symbols = pat[(pat >= 0) & (pat < lex.alphabet)]
    if valid_symbols.size == 0:
        return

    decay = min(1.0, lr * 0.4)
    lex.assoc[listener, referent_meaning, :] *= (1.0 - decay)
    for idx, s in enumerate(valid_symbols):
        lex.assoc[listener, referent_meaning, s] += float(lr / (idx + 1))

    k = min(len(valid_symbols), lex.symbols)
    lex.production[listener, referent_meaning, :k] = valid_symbols[:k]


def imitate_convention(
    lex: Lexicons,
    learner: int,
    teacher: int,
    meaning: int,
    weight: float,
) -> None:
    """Imitate teacher's convention for meaning with given weight in [0, 1]."""
    w = float(np.clip(weight, 0.0, 1.0))
    if w >= 1.0:
        lex.assoc[learner, meaning] = lex.assoc[teacher, meaning].copy()
        lex.production[learner, meaning] = lex.production[teacher, meaning].copy()
    else:
        lex.assoc[learner, meaning] = (1.0 - w) * lex.assoc[learner, meaning] + w * lex.assoc[teacher, meaning]
        if w >= 0.25:
            lex.production[learner, meaning] = lex.production[teacher, meaning].copy()


def costs(pattern: np.ndarray | list[int], spec: ChannelSpec) -> tuple[float, float]:
    """Compute (emit, attend) energy costs for a pattern transmission."""
    pat = np.asarray(pattern)
    n = max(1, pat.size)
    emit = float(spec.emit_cost * n)
    attend = float(spec.attend_cost * n)
    return (emit, attend)


def success_rate(
    hits: int | float | np.ndarray | list,
    total: int | float | None = None,
) -> float:
    """Compute communication success rate in [0, 1]."""
    if total is None:
        arr = np.asarray(hits)
        if arr.size == 0:
            return 0.0
        return float(np.mean(arr))
    if total <= 0:
        return 0.0
    h = float(np.sum(hits)) if hasattr(hits, "__iter__") else float(hits)
    return float(np.clip(h / float(total), 0.0, 1.0))


def association_agreement(lex: Lexicons, idx_a: int, idx_b: int) -> float:
    """Compute agreement between two agents' associations in [0, 1]."""
    if lex.n_meanings == 0:
        return 1.0
    top_a = np.argmax(lex.assoc[idx_a], axis=-1)
    top_b = np.argmax(lex.assoc[idx_b], axis=-1)
    return float(np.mean(top_a == top_b))


def mutual_information_estimate(
    speaker_labels: np.ndarray | list,
    listener_labels: np.ndarray | list,
) -> float:
    """Mutual information in bits with Miller-Madow bias correction."""
    x = np.asarray(speaker_labels)
    y = np.asarray(listener_labels)
    n = len(x)
    if n == 0 or len(y) != n:
        return 0.0

    _, x_inv = np.unique(x, return_inverse=True)
    _, y_inv = np.unique(y, return_inverse=True)
    k_x = int(np.max(x_inv)) + 1
    k_y = int(np.max(y_inv)) + 1

    joint = x_inv * k_y + y_inv
    _, joint_counts = np.unique(joint, return_counts=True)
    k_xy = len(joint_counts)

    p_x = np.bincount(x_inv) / n
    p_y = np.bincount(y_inv) / n
    p_xy = joint_counts / n

    p_x = p_x[p_x > 0]
    p_y = p_y[p_y > 0]
    p_xy = p_xy[p_xy > 0]

    h_x = -float(np.sum(p_x * np.log2(p_x)))
    h_y = -float(np.sum(p_y * np.log2(p_y)))
    h_xy = -float(np.sum(p_xy * np.log2(p_xy)))

    mi_plugin = max(0.0, h_x + h_y - h_xy)
    correction = (k_x + k_y - k_xy - 1) / (2.0 * n * np.log(2.0))
    return float(max(0.0, mi_plugin + correction))


def distinct_patterns_per_meaning(lex: Lexicons, idx: int) -> float:
    """Ratio of distinct patterns to total meanings for agent idx."""
    if lex.n_meanings == 0:
        return 0.0
    unique_patterns = np.unique(lex.production[idx], axis=0)
    return float(len(unique_patterns) / lex.n_meanings)
