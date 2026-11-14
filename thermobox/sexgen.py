"""Thermobox sex determination and social multiplier module.

Pure-numpy biological determination of sex and social expression multiplier,
without game roles.

Sex determination:
- sex locus: sex_chr uint8[N, 2] (XX/XY-like: alleles 0 or 1).
- female: count of 1 allele is 0 ([0, 0]).
- male: count of 1 allele >= 1 ([0, 1], [1, 0], [1, 1]).
"""
from __future__ import annotations
import numpy as np

# Sex constants
SEX_FEMALE: int = 0
SEX_MALE: int = 1

# Trait names
TRAIT_NAMES = ["strength", "risk", "investment", "metab", "fecund"]

# Social expression style dimensions (E=4)
STYLE_DIM: int = 4
STYLE_NAMES = ["risk_taking", "aggression_use", "caretaking", "cooperation"]

# Expression vector bounds
EXPR_MIN: float = 0.5
EXPR_MAX: float = 1.5

# Biological base multipliers per sex.
# Documented as arbitrary biological assumptions with moderate trait overlap (not dimorphic extremes).
BIO_BASE_TABLE = {
    SEX_FEMALE: {
        "investment": 1.5,     # parental investment cost x1.5 on gestation endowment
        "strength": 0.9,       # lower strength x0.9
        "risk": 0.9,           # lower risk x0.9
        "metab": 0.95,         # lower basal metabolism
        "fecund": 1.05,        # slightly higher reproductive investment
        # Style dimensions base multipliers
        "risk_taking": 0.9,
        "aggression_use": 0.9,
        "caretaking": 1.2,
        "cooperation": 1.1,
    },
    SEX_MALE: {
        "investment": 0.6,     # lower investment x0.6
        "strength": 1.1,       # higher strength x1.1
        "risk": 1.1,           # higher risk x1.1
        "metab": 1.05,         # higher basal metabolism
        "fecund": 0.95,        # reproductive capacity
        # Style dimensions base multipliers
        "risk_taking": 1.1,
        "aggression_use": 1.1,
        "caretaking": 0.8,
        "cooperation": 0.9,
    },
}

# Base style vectors for female and male: shape (4,)
BIO_STYLE_BASE = {
    SEX_FEMALE: np.array([0.9, 0.9, 1.2, 1.1], dtype=np.float32),
    SEX_MALE: np.array([1.1, 1.1, 0.8, 0.9], dtype=np.float32),
}


def determine_sex(sex_chr: np.ndarray) -> np.ndarray | int:
    """Determine biological sex from chromosome array.

    sex = (sum(sex_chr) >= 1) -> male (1) else female (0).
    Handles both single individual (2,) and population (N, 2).
    """
    arr = np.asarray(sex_chr)
    is_male = np.sum(arr, axis=-1) >= 1
    if arr.ndim == 1:
        return SEX_MALE if bool(is_male) else SEX_FEMALE
    return is_male.astype(np.uint8)


def is_male(sex_chr: np.ndarray) -> np.ndarray | bool:
    """Check if sex chromosome indicates male."""
    arr = np.asarray(sex_chr)
    res = np.sum(arr, axis=-1) >= 1
    return bool(res) if arr.ndim == 1 else res


def is_female(sex_chr: np.ndarray) -> np.ndarray | bool:
    """Check if sex chromosome indicates female."""
    arr = np.asarray(sex_chr)
    res = np.sum(arr, axis=-1) == 0
    return bool(res) if arr.ndim == 1 else res


def inherit_sex(
    mother_chr: np.ndarray,
    father_chr: np.ndarray,
    rng: np.random.Generator | np.random.RandomState | int | None = None,
) -> np.ndarray:
    """Inherit sex chromosomes by Mendelian segregation.

    Each parent passes one of their two alleles uniformly at random.
    Child receives one allele from mother and one from father.

    Parameters:
        mother_chr: uint8[2] or uint8[N, 2]
        father_chr: uint8[2] or uint8[N, 2]
        rng: optional random generator, RandomState, or integer seed for determinism.

    Returns:
        child_chr: uint8[2] or uint8[N, 2]
    """
    if rng is None:
        rng = np.random.default_rng()
    elif isinstance(rng, (int, np.integer)):
        rng = np.random.default_rng(rng)

    mother_chr = np.asarray(mother_chr, dtype=np.uint8)
    father_chr = np.asarray(father_chr, dtype=np.uint8)

    if mother_chr.ndim == 1 and father_chr.ndim == 1:
        if hasattr(rng, "integers"):
            m_idx = int(rng.integers(0, 2))
            f_idx = int(rng.integers(0, 2))
        else:
            m_idx = int(rng.randint(0, 2))
            f_idx = int(rng.randint(0, 2))
        return np.array([mother_chr[m_idx], father_chr[f_idx]], dtype=np.uint8)

    # Batch / vectorized inheritance
    m_shape = mother_chr.shape[:-1]
    f_shape = father_chr.shape[:-1]
    batch_shape = np.broadcast_shapes(m_shape, f_shape)

    if hasattr(rng, "integers"):
        m_choice = rng.integers(0, 2, size=batch_shape)
        f_choice = rng.integers(0, 2, size=batch_shape)
    else:
        m_choice = rng.randint(0, 2, size=batch_shape)
        f_choice = rng.randint(0, 2, size=batch_shape)

    m_exp = np.broadcast_to(mother_chr, batch_shape + (2,))
    f_exp = np.broadcast_to(father_chr, batch_shape + (2,))

    m_allele = np.take_along_axis(m_exp, np.expand_dims(m_choice, -1), axis=-1).squeeze(-1)
    f_allele = np.take_along_axis(f_exp, np.expand_dims(f_choice, -1), axis=-1).squeeze(-1)

    return np.stack([m_allele, f_allele], axis=-1).astype(np.uint8)


def sex_ratio(sex_chr: np.ndarray, alive: np.ndarray | None = None) -> float:
    """Compute the sex ratio (males / females) of the population.

    Parameters:
        sex_chr: uint8[N, 2] or uint8[2]
        alive: optional bool[N] mask of living agents

    Returns:
        float: male count / female count. For a 1:1 Mendelian ratio, this is ~1.0.
    """
    sex_chr = np.asarray(sex_chr)
    if sex_chr.ndim == 1:
        sex_chr = sex_chr[np.newaxis, :]
    if alive is not None:
        alive = np.asarray(alive, dtype=bool)
        sex_chr = sex_chr[alive]
    if len(sex_chr) == 0:
        return 0.0
    sexes = determine_sex(sex_chr)
    males = int(np.sum(sexes == SEX_MALE))
    females = len(sex_chr) - males
    if females == 0:
        return float("inf") if males > 0 else 0.0
    return float(males / females)


def male_fraction(sex_chr: np.ndarray, alive: np.ndarray | None = None) -> float:
    """Compute the proportion of males in population: males / total."""
    sex_chr = np.asarray(sex_chr)
    if sex_chr.ndim == 1:
        sex_chr = sex_chr[np.newaxis, :]
    if alive is not None:
        alive = np.asarray(alive, dtype=bool)
        sex_chr = sex_chr[alive]
    if len(sex_chr) == 0:
        return 0.0
    sexes = determine_sex(sex_chr)
    males = int(np.sum(sexes == SEX_MALE))
    return float(males / len(sex_chr))


def bio_base(
    sex: int | str | np.ndarray,
    trait_name: str,
) -> float | np.ndarray:
    """Get the biological base multiplier for a given sex and trait.

    Traits: strength, risk, investment, metab, fecund
    Also supports social style dimensions: risk_taking, aggression_use, caretaking, cooperation.

    Parameters:
        sex: int (0=female, 1=male), bool, str ('female', 'male'), or array thereof.
        trait_name: name of the trait.

    Returns:
        multiplier: float or np.ndarray of float32
    """
    trait = trait_name.lower().strip()
    f_val = BIO_BASE_TABLE[SEX_FEMALE].get(trait)
    m_val = BIO_BASE_TABLE[SEX_MALE].get(trait)
    if f_val is None or m_val is None:
        raise KeyError(f"Unknown trait: {trait_name}. Available: {list(BIO_BASE_TABLE[SEX_FEMALE].keys())}")

    if isinstance(sex, str):
        s = sex.lower().strip()
        sex_int = SEX_MALE if s in ("male", "m", "1") else SEX_FEMALE
        return float(m_val if sex_int == SEX_MALE else f_val)

    if isinstance(sex, (int, np.integer, bool)):
        return float(m_val if sex else f_val)

    arr = np.asarray(sex)
    if arr.ndim > 1 and arr.shape[-1] == 2:
        arr = determine_sex(arr)

    is_m = (arr == SEX_MALE) if arr.dtype != bool else arr
    return np.where(is_m, m_val, f_val).astype(np.float32)


def bio_base_style(sex: int | str | np.ndarray) -> np.ndarray:
    """Get base style multiplier vector (E=4) for a given sex."""
    if isinstance(sex, str):
        s = sex.lower().strip()
        sex_val = SEX_MALE if s in ("male", "m", "1") else SEX_FEMALE
        return BIO_STYLE_BASE[sex_val].copy()

    if isinstance(sex, (int, np.integer, bool)):
        sex_val = SEX_MALE if sex else SEX_FEMALE
        return BIO_STYLE_BASE[sex_val].copy()

    arr = np.asarray(sex)
    if arr.ndim > 1 and arr.shape[-1] == 2:
        arr = determine_sex(arr)
    is_m = (arr == SEX_MALE) if arr.dtype != bool else arr
    f_base = BIO_STYLE_BASE[SEX_FEMALE]
    m_base = BIO_STYLE_BASE[SEX_MALE]
    return np.where(np.expand_dims(is_m, -1), m_base, f_base).astype(np.float32)


def effective_style(
    base_sex_style: np.ndarray | int | str,
    expr: np.ndarray,
) -> np.ndarray:
    """Compute effective style: bio_base * expr.

    base_sex_style can be:
    - Precomputed multiplier array of shape (..., 4)
    - Sex identifier (int, str, or array of sexes)
    expr: expression vector in [0.5, 1.5] of shape (..., 4)
    """
    expr = np.asarray(expr, dtype=np.float32)
    if isinstance(base_sex_style, (int, np.integer, bool, str)):
        base = bio_base_style(base_sex_style)
    else:
        base_arr = np.asarray(base_sex_style, dtype=np.float32)
        if base_arr.shape[-1] != expr.shape[-1]:
            base = bio_base_style(base_arr)
        else:
            base = base_arr
    return (base * expr).astype(np.float32)


def norm_of_sex(
    expr: np.ndarray,
    sex_mask: np.ndarray | list | slice,
) -> np.ndarray:
    """Calculate mean expression of a sex in a context group.

    Parameters:
        expr: expression array [N, E]
        sex_mask: boolean mask [N] or integer indices of individuals of that sex

    Returns:
        norm: mean expression vector [E]
    """
    expr = np.asarray(expr, dtype=np.float32)
    selected = expr[sex_mask]
    if len(selected) == 0:
        return np.ones(expr.shape[-1], dtype=np.float32)
    if selected.ndim == 1:
        return selected.astype(np.float32)
    return np.mean(selected, axis=0, dtype=np.float32)


def deviation(
    expr_i: np.ndarray,
    norm_of_own_sex: np.ndarray,
) -> float | np.ndarray:
    """Normalized L2 distance between expression and normative expression.

    Deviation = ||expr_i - norm_of_own_sex||_2 / sqrt(E).
    Zero when expr_i matches norm_of_own_sex.
    """
    expr_i = np.asarray(expr_i, dtype=np.float32)
    norm = np.asarray(norm_of_own_sex, dtype=np.float32)
    diff = expr_i - norm
    dim = diff.shape[-1]
    norm_factor = np.sqrt(dim) if dim > 0 else 1.0
    l2 = np.linalg.norm(diff, axis=-1)
    normed = l2 / norm_factor
    if normed.ndim == 0:
        return float(normed)
    return normed.astype(np.float32)


def learn_expression(
    expr: np.ndarray,
    learner: int | np.ndarray,
    teacher: int | np.ndarray,
    prestige_weight: float | np.ndarray = 1.0,
    lr: float = 0.1,
) -> np.ndarray:
    """Social learning imitation step.

    Learner adjusts expression toward teacher's expression:
    delta = lr * prestige_weight * (expr[teacher] - expr[learner])
    Clamped to [EXPR_MIN, EXPR_MAX].

    Modifies expr in place and returns it.
    """
    if not expr.flags.writeable:
        expr = expr.copy()
    pw = np.asarray(prestige_weight, dtype=np.float32)
    lr_arr = np.asarray(lr, dtype=np.float32)

    target_shape = expr[learner].shape
    if pw.ndim > 0 and pw.ndim < len(target_shape):
        pw = np.expand_dims(pw, axis=-1)
    if lr_arr.ndim > 0 and lr_arr.ndim < len(target_shape):
        lr_arr = np.expand_dims(lr_arr, axis=-1)

    delta = lr_arr * pw * (expr[teacher] - expr[learner])
    expr[learner] = np.clip(expr[learner] + delta, EXPR_MIN, EXPR_MAX).astype(np.float32)
    return expr


def information_cost_multiplier(
    deviation: float | np.ndarray,
) -> float | np.ndarray:
    """Information cost multiplier based on deviation from social norm.

    Others' prediction error about the deviator grows with deviation.
    Multiplier is bounded in [1.0, 2.0] and monotonically increasing with deviation.
    """
    dev = np.asarray(deviation, dtype=np.float32)
    mult = np.clip(1.0 + dev, 1.0, 2.0)
    if mult.ndim == 0:
        return float(mult)
    return mult.astype(np.float32)


def attractiveness_bonus(
    deviation: float | np.ndarray,
    novelty_pref: float | np.ndarray,
) -> float | np.ndarray:
    """Attractiveness bonus based on deviation and observer's novelty preference.

    Formula: novelty_pref * deviation - (1 - novelty_pref) * 0.5 * deviation
    Bounded in [-1.0, 1.0].

    Sign depends on preference: positive for high novelty preference,
    negative for low novelty preference (conformity preference).
    """
    dev = np.asarray(deviation, dtype=np.float32)
    np_pref = np.asarray(novelty_pref, dtype=np.float32)
    bonus = np_pref * dev - (1.0 - np_pref) * 0.5 * dev
    bounded = np.clip(bonus, -1.0, 1.0)
    if bounded.ndim == 0:
        return float(bounded)
    return bounded.astype(np.float32)


def parental_investment_shares(sex_a: int, sex_b: int) -> tuple[float, float]:
    """Return normalized (share_a, share_b) summing to 1.0 from anisogamy investment weights.

    Derived directly from BIO_BASE_TABLE[sex]['investment'] (female 1.5, male 0.6 -> 5/7, 2/7).
    """
    w_a = float(bio_base(int(sex_a), "investment"))
    w_b = float(bio_base(int(sex_b), "investment"))
    total = w_a + w_b
    if total <= 0.0:
        return 0.5, 0.5
    return w_a / total, w_b / total
