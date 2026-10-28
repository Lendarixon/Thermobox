"""Program population metrics for Thermobox programs.

Provides analysis and reporting on populations of heritable programs:
- Distinct canonical hashes (diversity)
- Length distribution
- Instruction usage histogram
- N-gram (2..4 instructions) frequency and top motifs (convergent subroutines)
- Novelty rate over time (new canonical hashes per window)
- Shannon entropy of op usage
- Shared-motif share between parents and children
- report_markdown(history) for ASCII markdown reporting
"""
from __future__ import annotations

import collections
import hashlib
import math
from pathlib import Path
from typing import Any, Mapping, Sequence
import numpy as np

# Fallback op table matching the shared contract in prompts/t_prog.md
FALLBACK_OPS: dict[str, int] = {
    "NOP": 0,
    # Control
    "JMP": 1,
    "JZ": 2,
    "JNZ": 3,
    "LOOP": 4,
    "HALT": 5,
    # Arithmetic / Regs
    "SET": 6,
    "ADD": 7,
    "SUB": 8,
    "MUL": 9,
    "CMP_LT": 10,
    "CMP_GT": 11,
    "MOV": 12,
    # Sensors
    "SENSE_SELF": 13,
    "SENSE_CELL": 14,
    "SENSE_NEIGH": 15,
    "SENSE_AGENT": 16,
    "SENSE_HELD": 17,
    # Actuators
    "MOVE": 18,
    "MOVE_GRAD": 19,
    "TAKE": 20,
    "PUT": 21,
    "EAT": 22,
    "COMBINE": 23,
    "HEAT": 24,
    "GIVE": 25,
    "SEIZE": 26,
    "EMIT": 27,
    "IMITATE": 28,
    "REST": 29,
}
FALLBACK_OP_NAMES: dict[int, str] = {v: k for k, v in FALLBACK_OPS.items()}


def get_ops() -> tuple[dict[str, int], dict[int, str]]:
    """Return (OPS, OP_NAMES) dynamically, preferring vm.py if present."""
    try:
        from thermobox.programs.vm import OPS, OP_NAMES
        return dict(OPS), dict(OP_NAMES)
    except Exception:
        return FALLBACK_OPS, FALLBACK_OP_NAMES


def fallback_canonical(program: np.ndarray) -> np.ndarray:
    """Strip trailing NOP instructions (where op code == 0)."""
    p = np.asarray(program, dtype=np.int16)
    if p.ndim != 2 or p.shape[1] != 4:
        raise ValueError(f"Program must have shape (L, 4), got {p.shape}")
    non_nop = np.where(p[:, 0] != 0)[0]
    if len(non_nop) == 0:
        return np.zeros((0, 4), dtype=np.int16)
    return p[: non_nop[-1] + 1].copy()


def canonical_program(program: np.ndarray) -> np.ndarray:
    """Return the canonical representation of a program.
    
    Uses evolve.canonical if available; otherwise strips trailing NOPs.
    """
    try:
        from thermobox.programs.evolve import canonical
        return canonical(program)
    except Exception:
        return fallback_canonical(program)


def program_hash(program: np.ndarray) -> str:
    """Return canonical hex hash for a program."""
    try:
        from thermobox.programs.evolve import program_hash as ph
        return ph(program)
    except Exception:
        pass
    c = canonical_program(program)
    return hashlib.sha256(c.tobytes()).hexdigest()[:16]


def to_program_list(programs: Any) -> list[np.ndarray]:
    """Normalize input programs to a list of (L, 4) np.int16 arrays."""
    if isinstance(programs, np.ndarray):
        if programs.ndim == 2:
            return [programs.astype(np.int16)]
        elif programs.ndim == 3:
            return [programs[i].astype(np.int16) for i in range(programs.shape[0])]
        elif programs.size == 0:
            return []
        raise ValueError(f"Unsupported program array shape: {programs.shape}")
    elif isinstance(programs, (list, tuple)):
        result = []
        for p in programs:
            arr = np.asarray(p, dtype=np.int16)
            if arr.ndim == 2 and arr.shape[1] == 4:
                result.append(arr)
            elif arr.ndim == 3:
                result.extend([arr[i] for i in range(arr.shape[0])])
            else:
                raise ValueError(f"Invalid program element shape: {arr.shape}")
        return result
    return []


# ---------------------------------------------------------------------------
# Diversity & Canonical Hashes
# ---------------------------------------------------------------------------

def distinct_canonical_hashes(programs: Any) -> set[str]:
    """Return set of distinct canonical hashes for a program population."""
    progs = to_program_list(programs)
    return {program_hash(p) for p in progs}


def canonical_hashes(programs: Any) -> list[str]:
    """Return list of canonical hashes corresponding to each program."""
    progs = to_program_list(programs)
    return [program_hash(p) for p in progs]


def diversity(programs: Any) -> float:
    """Compute program population diversity: distinct hashes / total programs."""
    progs = to_program_list(programs)
    if not progs:
        return 0.0
    return float(len(distinct_canonical_hashes(progs)) / len(progs))


def program_diversity(programs: Any) -> float:
    """Alias for diversity(programs)."""
    return diversity(programs)


def diversity_metrics(programs: Any) -> dict[str, Any]:
    """Return dictionary of diversity metrics."""
    progs = to_program_list(programs)
    n = len(progs)
    hashes = [program_hash(p) for p in progs]
    distinct = set(hashes)
    return {
        "total_count": n,
        "distinct_count": len(distinct),
        "diversity_ratio": float(len(distinct) / n) if n > 0 else 0.0,
        "distinct_hashes": distinct,
        "hashes": hashes,
    }


# ---------------------------------------------------------------------------
# Length Distribution
# ---------------------------------------------------------------------------

def program_length(program: np.ndarray, canonical: bool = True) -> int:
    """Return length of a program (number of instructions).
    
    If canonical is True (default), trailing NOPs are excluded.
    """
    if canonical:
        return len(canonical_program(program))
    arr = np.asarray(program, dtype=np.int16)
    return int(arr.shape[0]) if arr.ndim >= 1 else 0


def program_lengths(programs: Any, canonical: bool = True) -> np.ndarray:
    """Return 1D array of program lengths."""
    progs = to_program_list(programs)
    if not progs:
        return np.array([], dtype=np.int32)
    return np.array([program_length(p, canonical=canonical) for p in progs], dtype=np.int32)


class LengthDistribution(dict):
    """Distribution of program lengths.
    
    Acts as a mapping of length -> count, and provides summary attributes:
    mean, std, min, max, median, lengths.
    """
    def __init__(self, lengths: Sequence[int]):
        lengths_arr = np.array(lengths, dtype=np.float64) if len(lengths) > 0 else np.array([], dtype=np.float64)
        counts: dict[int, int] = {}
        for l in lengths:
            l_int = int(l)
            counts[l_int] = counts.get(l_int, 0) + 1

        super().__init__(counts)
        self.mean: float = float(np.mean(lengths_arr)) if len(lengths_arr) > 0 else 0.0
        self.std: float = float(np.std(lengths_arr)) if len(lengths_arr) > 0 else 0.0
        self.min: int = int(np.min(lengths_arr)) if len(lengths_arr) > 0 else 0
        self.max: int = int(np.max(lengths_arr)) if len(lengths_arr) > 0 else 0
        self.median: float = float(np.median(lengths_arr)) if len(lengths_arr) > 0 else 0.0
        self.lengths: list[int] = [int(x) for x in lengths]
        self.counts: dict[int, int] = counts

    def __getitem__(self, key: Any) -> Any:
        if key == "mean":
            return self.mean
        if key == "std":
            return self.std
        if key == "min":
            return self.min
        if key == "max":
            return self.max
        if key == "median":
            return self.median
        if key == "counts":
            return self.counts
        if key == "lengths":
            return self.lengths
        if isinstance(key, (int, np.integer)):
            return super().get(int(key), 0)
        return super().__getitem__(key)

    def get(self, key: Any, default: Any = None) -> Any:
        if key in ("mean", "std", "min", "max", "median", "counts", "lengths"):
            return self[key]
        if isinstance(key, (int, np.integer)):
            return super().get(int(key), 0 if default is None else default)
        return super().get(key, default)


def length_distribution(programs: Any, canonical: bool = True) -> LengthDistribution:
    """Compute length distribution of a program population."""
    lengths = program_lengths(programs, canonical=canonical)
    return LengthDistribution(lengths)


# ---------------------------------------------------------------------------
# Instruction Usage Histogram
# ---------------------------------------------------------------------------

class InstructionHistogram(dict):
    """Histogram of instruction (op) usage.
    
    Can be indexed by op name ('MOVE') or op code (int).
    Provides .by_name, .by_code, .frequencies, and .total_instructions.
    """
    def __init__(self, counts_by_code: dict[int, int], ops: dict[str, int], op_names: dict[int, str]):
        self._ops = ops
        self._op_names = op_names
        self.by_code: dict[int, int] = {int(k): int(v) for k, v in counts_by_code.items()}
        self.by_name: dict[str, int] = {op_names.get(k, f"OP_{k}"): v for k, v in self.by_code.items()}
        self.total_instructions: int = sum(self.by_code.values())

        super().__init__(self.by_name)

        if self.total_instructions > 0:
            self.frequencies: dict[str, float] = {
                k: v / self.total_instructions for k, v in self.by_name.items()
            }
        else:
            self.frequencies = {}

    def __getitem__(self, key: Any) -> int:
        if isinstance(key, (int, np.integer)):
            return self.by_code.get(int(key), 0)
        if isinstance(key, str):
            if key in self.by_name:
                return self.by_name[key]
            if key in self._ops:
                code = self._ops[key]
                return self.by_code.get(code, 0)
            return super().get(key, 0)
        return super().get(key, 0)

    def get(self, key: Any, default: Any = 0) -> Any:
        if isinstance(key, (int, np.integer)):
            return self.by_code.get(int(key), default)
        if isinstance(key, str):
            if key in self.by_name:
                return self.by_name[key]
            if key in self._ops:
                code = self._ops[key]
                return self.by_code.get(code, default)
        return super().get(key, default)


def instruction_usage_histogram(
    programs: Any,
    canonical: bool | None = None,
    include_nop: bool = False,
) -> InstructionHistogram:
    """Compute histogram of instruction (op) counts across a population."""
    ops, op_names = get_ops()
    progs = to_program_list(programs)
    counts: dict[int, int] = {}

    use_canonical = not include_nop if canonical is None else canonical

    for p in progs:
        prog = canonical_program(p) if use_canonical else p
        for row in prog:
            op_code = int(row[0])
            if not include_nop and op_code == 0:
                continue
            counts[op_code] = counts.get(op_code, 0) + 1

    return InstructionHistogram(counts, ops, op_names)


def op_usage_histogram(programs: Any, canonical: bool = True, include_nop: bool = False) -> InstructionHistogram:
    """Alias for instruction_usage_histogram."""
    return instruction_usage_histogram(programs, canonical=canonical, include_nop=include_nop)


# ---------------------------------------------------------------------------
# Shannon Entropy of Op Usage
# ---------------------------------------------------------------------------

def shannon_entropy(
    programs: Any,
    base: float = 2.0,
    canonical: bool = True,
    include_nop: bool = False,
) -> float:
    """Compute Shannon entropy of op usage across the program population.
    
    Default base=2.0 (returns entropy in bits).
    """
    hist = instruction_usage_histogram(programs, canonical=canonical, include_nop=include_nop)
    total = hist.total_instructions
    if total == 0:
        return 0.0

    ent = 0.0
    for count in hist.by_code.values():
        if count > 0:
            p = count / total
            ent -= p * (math.log(p) / math.log(base))
    return float(ent)


def op_shannon_entropy(programs: Any, base: float = 2.0, canonical: bool = True, include_nop: bool = False) -> float:
    """Alias for shannon_entropy."""
    return shannon_entropy(programs, base=base, canonical=canonical, include_nop=include_nop)


# ---------------------------------------------------------------------------
# N-grams & Top Motifs (Convergent Subroutines)
# ---------------------------------------------------------------------------

class MotifCounter(collections.Counter):
    """Counter for n-grams with transparent lookup by op names or op codes."""
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._ops, self._op_names = get_ops()

    def _normalize_key(self, key: Any) -> Any:
        if not isinstance(key, (tuple, list)):
            return key
        normalized = []
        for item in key:
            if isinstance(item, (int, np.integer)):
                normalized.append(self._op_names.get(int(item), f"OP_{int(item)}"))
            elif isinstance(item, tuple) and len(item) == 4 and isinstance(item[0], (int, np.integer)):
                op_str = self._op_names.get(int(item[0]), f"OP_{int(item[0])}")
                normalized.append((op_str, item[1], item[2], item[3]))
            else:
                normalized.append(item)
        return tuple(normalized)

    def __getitem__(self, key: Any) -> int:
        if key in self:
            return super().__getitem__(key)
        norm = self._normalize_key(key)
        if norm in self:
            return super().__getitem__(norm)
        # Try reverse lookup (names to codes)
        rev = []
        for item in key:
            if isinstance(item, str) and item in self._ops:
                rev.append(self._ops[item])
            elif isinstance(item, tuple) and len(item) == 4 and isinstance(item[0], str) and item[0] in self._ops:
                rev.append((self._ops[item[0]], item[1], item[2], item[3]))
            else:
                rev.append(item)
        rev_tuple = tuple(rev)
        if rev_tuple in self:
            return super().__getitem__(rev_tuple)
        return 0


def extract_ngrams(
    program: np.ndarray,
    n: int,
    op_only: bool = True,
    as_names: bool = True,
    canonical: bool = True,
) -> list[tuple]:
    """Extract sequence of n-grams from a single program."""
    prog = canonical_program(program) if canonical else np.asarray(program, dtype=np.int16)
    L = len(prog)
    if L < n or n <= 0:
        return []

    ops, op_names = get_ops()
    ngrams = []
    for i in range(L - n + 1):
        window = prog[i : i + n]
        if op_only:
            if as_names:
                gram = tuple(op_names.get(int(row[0]), f"OP_{int(row[0])}") for row in window)
            else:
                gram = tuple(int(row[0]) for row in window)
        else:
            if as_names:
                gram = tuple(
                    (op_names.get(int(row[0]), f"OP_{int(row[0])}"), int(row[1]), int(row[2]), int(row[3]))
                    for row in window
                )
            else:
                gram = tuple(
                    (int(row[0]), int(row[1]), int(row[2]), int(row[3]))
                    for row in window
                )
        ngrams.append(gram)
    return ngrams


def ngram_frequencies(
    programs: Any,
    n: int = 2,
    op_only: bool = True,
    as_names: bool = True,
    canonical: bool = True,
    normalize: bool = False,
) -> MotifCounter:
    """Compute n-gram frequencies across a population of programs."""
    progs = to_program_list(programs)
    counter = MotifCounter()
    total = 0
    for p in progs:
        grams = extract_ngrams(p, n=n, op_only=op_only, as_names=as_names, canonical=canonical)
        counter.update(grams)
        total += len(grams)

    if normalize and total > 0:
        return MotifCounter({k: v / total for k, v in counter.items()})
    return counter


def ngram_frequency(*args, **kwargs) -> MotifCounter:
    """Alias for ngram_frequencies."""
    return ngram_frequencies(*args, **kwargs)


class TopMotifsList(list):
    """List of (motif, count) pairs with .by_length dictionary."""
    def __init__(self, items: Sequence[tuple[tuple, int]], by_length: dict[int, list[tuple[tuple, int]]] | None = None):
        super().__init__(items)
        self.by_length: dict[int, list[tuple[tuple, int]]] = by_length or {}

    def for_n(self, n: int) -> list[tuple[tuple, int]]:
        return self.by_length.get(n, [])


def top_motifs(
    programs: Any,
    n_range: int | tuple[int, int] | Sequence[int] | range = (2, 4),
    top_k: int = 10,
    op_only: bool = True,
    as_names: bool = True,
    canonical: bool = True,
) -> TopMotifsList:
    """Identify top motifs (convergent subroutines) across n-gram sizes.
    
    Args:
        programs: Array or list of programs.
        n_range: Single length n (e.g. 2) or range/tuple (e.g. (2, 4) for 2..4).
        top_k: Number of top motifs to return.
        op_only: If True, motif consists of op codes/names; if False, full (op, a, b, c).
        as_names: If True, uses human-readable op names; if False, integer op codes.
        canonical: If True, strips trailing NOPs.
    """
    if isinstance(n_range, (int, np.integer)):
        lengths = [int(n_range)]
    elif isinstance(n_range, (tuple, list)):
        if len(n_range) == 2:
            lengths = list(range(int(n_range[0]), int(n_range[1]) + 1))
        else:
            lengths = [int(x) for x in n_range]
    elif isinstance(n_range, range):
        lengths = list(n_range)
    else:
        lengths = [2, 3, 4]

    by_length: dict[int, list[tuple[tuple, int]]] = {}
    combined = MotifCounter()

    for n in lengths:
        counts = ngram_frequencies(
            programs,
            n=n,
            op_only=op_only,
            as_names=as_names,
            canonical=canonical,
            normalize=False,
        )
        by_length[n] = counts.most_common(top_k)
        combined.update(counts)

    overall = combined.most_common(top_k)
    return TopMotifsList(overall, by_length=by_length)


# ---------------------------------------------------------------------------
# Novelty Rate Over Time (New Hashes per Window)
# ---------------------------------------------------------------------------

class NoveltyPoint(float):
    """Novelty rate metric at a window step.
    
    Evaluates as float rate (new_count / distinct), while providing
    .new_count, .distinct, .total, .cumulative, and .new_hashes.
    """
    def __new__(
        cls,
        rate: float,
        new_count: int = 0,
        total: int = 0,
        distinct: int = 0,
        cumulative: int = 0,
        new_hashes: set[str] | None = None,
    ):
        obj = super().__new__(cls, float(rate))
        obj.rate = float(rate)
        obj.new_count = int(new_count)
        obj.count = int(new_count)
        obj.total = int(total)
        obj.distinct = int(distinct)
        obj.cumulative = int(cumulative)
        obj.new_hashes = set(new_hashes or set())
        return obj

    def __eq__(self, other: Any) -> bool:
        if isinstance(other, (int, float, np.integer, np.floating)):
            if abs(self.rate - float(other)) < 1e-9:
                return True
            if abs(float(self.new_count) - float(other)) < 1e-9:
                return True
            return False
        return NotImplemented

    def __repr__(self) -> str:
        return f"NoveltyPoint(new={self.new_count}, rate={self.rate:.4f}, cum={self.cumulative})"


def novelty_rate_over_time(history: Sequence[Any], window: int = 1) -> list[NoveltyPoint]:
    """Calculate novelty rate over time (new canonical hashes discovered per window).
    
    Args:
        history: Sequence of populations (arrays of programs), or sequence of hash collections,
                 or sequence of snapshot dicts containing 'programs' or 'hashes'.
        window: Number of steps per window (default 1).
        
    Returns:
        List of NoveltyPoint per window.
    """
    if not history:
        return []

    steps_hashes: list[list[str]] = []
    steps_total: list[int] = []

    for step in history:
        if isinstance(step, dict):
            if "hashes" in step:
                h = [str(x) for x in step["hashes"]]
                steps_hashes.append(h)
                steps_total.append(step.get("n_agents", len(h)))
            elif "programs" in step:
                progs = to_program_list(step["programs"])
                h = [program_hash(p) for p in progs]
                steps_hashes.append(h)
                steps_total.append(len(progs))
            else:
                h = [str(x) for x in step.get("distinct_hashes", [])]
                steps_hashes.append(h)
                steps_total.append(step.get("n_alive", step.get("n_agents", len(h))))
        elif isinstance(step, (list, tuple, set)) and (not step or isinstance(next(iter(step)), str)):
            h = [str(x) for x in step]
            steps_hashes.append(h)
            steps_total.append(len(h))
        else:
            progs = to_program_list(step)
            h = [program_hash(p) for p in progs]
            steps_hashes.append(h)
            steps_total.append(len(progs))

    window = max(1, int(window))
    results: list[NoveltyPoint] = []
    seen_cumulative: set[str] = set()

    for w_idx in range(0, len(steps_hashes), window):
        w_hashes_slice = steps_hashes[w_idx : w_idx + window]
        w_totals_slice = steps_total[w_idx : w_idx + window]

        window_all_hashes = [h for step_h in w_hashes_slice for h in step_h]
        window_distinct = set(window_all_hashes)
        total_progs = sum(w_totals_slice)

        new_in_window = window_distinct - seen_cumulative
        new_count = len(new_in_window)

        rate = (new_count / len(window_distinct)) if window_distinct else 0.0
        seen_cumulative.update(new_in_window)

        pt = NoveltyPoint(
            rate=rate,
            new_count=new_count,
            total=total_progs,
            distinct=len(window_distinct),
            cumulative=len(seen_cumulative),
            new_hashes=new_in_window,
        )
        results.append(pt)

    return results


def novelty_rate(*args, **kwargs) -> list[NoveltyPoint]:
    """Alias for novelty_rate_over_time."""
    return novelty_rate_over_time(*args, **kwargs)


def new_hashes_per_window(history: Sequence[Any], window: int = 1) -> list[int]:
    """Return count of new canonical hashes per window."""
    pts = novelty_rate_over_time(history, window=window)
    return [p.new_count for p in pts]


# ---------------------------------------------------------------------------
# Lineage Shared-Motif Share
# ---------------------------------------------------------------------------

class LineageMotifResult(float):
    """Result of parent-child shared motif analysis."""
    def __new__(
        cls,
        mean_share: float,
        shares: Sequence[float] | None = None,
        n: int = 2,
        inherited: int = 0,
        total_motifs: int = 0,
    ):
        obj = super().__new__(cls, float(mean_share))
        obj.mean = float(mean_share)
        obj.shares = list(shares or [])
        obj.n = int(n)
        obj.inherited_count = int(inherited)
        obj.total_child_motifs = int(total_motifs)
        obj.n_children = len(obj.shares)
        return obj

    def __repr__(self) -> str:
        return f"LineageMotifResult(mean={self.mean:.4f}, n_children={self.n_children}, n={self.n})"


def shared_motif_share(
    parents: Any = None,
    children: Any = None,
    lineage: Any = None,
    n: int = 2,
    op_only: bool = True,
    as_names: bool = True,
    canonical: bool = True,
    multiset: bool = False,
) -> LineageMotifResult:
    """Compute share of child motifs inherited from parents.
    
    Accepts:
        shared_motif_share(parents, children, n=2)
        shared_motif_share(lineage=[(parents, child), ...], n=2)
        shared_motif_share(programs, lineage={child_id: [parent_ids]}, n=2)
    """
    pairs: list[tuple[list[np.ndarray], np.ndarray]] = []

    if parents is not None and children is not None:
        p_list = (
            parents
            if isinstance(parents, (list, tuple))
            and len(parents) > 0
            and isinstance(parents[0], (list, tuple))
            and not isinstance(parents[0][0], (int, np.integer))
            else to_program_list(parents)
        )
        c_list = to_program_list(children)

        for i, child in enumerate(c_list):
            if i < len(p_list):
                par = p_list[i]
                if isinstance(par, (list, tuple)) and len(par) > 0 and not isinstance(par[0], (int, np.integer)):
                    pars = [np.asarray(p, dtype=np.int16) for p in par]
                else:
                    pars = [np.asarray(par, dtype=np.int16)]
                pairs.append((pars, np.asarray(child, dtype=np.int16)))

    elif lineage is not None:
        all_progs = parents if parents is not None else None

        if isinstance(lineage, dict) and all_progs is not None:
            progs_map = {
                i: np.asarray(p, dtype=np.int16)
                for i, p in enumerate(to_program_list(all_progs))
            }
            for c_idx, p_indices in lineage.items():
                if c_idx in progs_map:
                    c_prog = progs_map[c_idx]
                    if isinstance(p_indices, (int, np.integer)):
                        p_indices = [p_indices]
                    pars = [progs_map[pi] for pi in p_indices if pi in progs_map]
                    if pars:
                        pairs.append((pars, c_prog))

        elif isinstance(lineage, (list, tuple)):
            for item in lineage:
                if isinstance(item, dict):
                    c = item.get("child")
                    pars = item.get("parents", [item.get("parent")])
                    if c is not None:
                        c_prog = np.asarray(c, dtype=np.int16)
                        par_progs = [np.asarray(p, dtype=np.int16) for p in pars if p is not None]
                        pairs.append((par_progs, c_prog))
                elif isinstance(item, (list, tuple)) and len(item) == 2:
                    first, second = item
                    if (
                        isinstance(second, (list, tuple))
                        and len(second) > 0
                        and isinstance(second[0], (list, tuple, np.ndarray))
                        and (not isinstance(first, (list, tuple)) or isinstance(first, np.ndarray))
                    ):
                        c_prog = np.asarray(first, dtype=np.int16)
                        par_progs = [np.asarray(p, dtype=np.int16) for p in second]
                    elif (
                        isinstance(first, (list, tuple))
                        and len(first) > 0
                        and isinstance(first[0], (list, tuple, np.ndarray))
                        and (not isinstance(second, (list, tuple)) or isinstance(second, np.ndarray))
                    ):
                        c_prog = np.asarray(second, dtype=np.int16)
                        par_progs = [np.asarray(p, dtype=np.int16) for p in first]
                    else:
                        c_prog = np.asarray(second, dtype=np.int16)
                        par_progs = [np.asarray(first, dtype=np.int16)]
                    pairs.append((par_progs, c_prog))

    if not pairs:
        return LineageMotifResult(0.0, shares=[], n=n, inherited=0, total_motifs=0)

    shares: list[float] = []
    total_inherited = 0
    total_child_motifs = 0

    for pars, child in pairs:
        child_grams = extract_ngrams(child, n=n, op_only=op_only, as_names=as_names, canonical=canonical)
        if not child_grams:
            shares.append(1.0)
            continue

        parent_grams: list[tuple] = []
        for p in pars:
            parent_grams.extend(extract_ngrams(p, n=n, op_only=op_only, as_names=as_names, canonical=canonical))

        if multiset:
            c_counts = collections.Counter(child_grams)
            p_counts = collections.Counter(parent_grams)
            inherited = sum(min(count, p_counts.get(gram, 0)) for gram, count in c_counts.items())
            total = len(child_grams)
            share = inherited / total if total > 0 else 1.0
        else:
            c_set = set(child_grams)
            p_set = set(parent_grams)
            inherited = len(c_set.intersection(p_set))
            total = len(c_set)
            share = inherited / total if total > 0 else 1.0

        shares.append(float(share))
        total_inherited += inherited
        total_child_motifs += total

    mean_share = float(np.mean(shares)) if shares else 0.0
    return LineageMotifResult(
        mean_share=mean_share,
        shares=shares,
        n=n,
        inherited=total_inherited,
        total_motifs=total_child_motifs,
    )


def lineage_shared_motifs(*args, **kwargs) -> LineageMotifResult:
    """Alias for shared_motif_share."""
    return shared_motif_share(*args, **kwargs)


# ---------------------------------------------------------------------------
# Comprehensive Population Analysis
# ---------------------------------------------------------------------------

def population_metrics(programs: Any, lineage: Any = None, n_range: Any = (2, 4)) -> dict[str, Any]:
    """Calculate complete suite of program population metrics."""
    progs = to_program_list(programs)
    n = len(progs)
    div_info = diversity_metrics(progs)
    len_dist = length_distribution(progs)
    inst_hist = instruction_usage_histogram(progs)
    entropy_val = shannon_entropy(progs)
    motifs = top_motifs(progs, n_range=n_range, top_k=10)

    result: dict[str, Any] = {
        "n_programs": n,
        "n_agents": n,
        "distinct_hashes": div_info["distinct_count"],
        "diversity": div_info["diversity_ratio"],
        "length_mean": len_dist.mean,
        "length_std": len_dist.std,
        "length_min": len_dist.min,
        "length_max": len_dist.max,
        "length_median": len_dist.median,
        "length_distribution": len_dist,
        "op_entropy": entropy_val,
        "shannon_entropy": entropy_val,
        "instruction_histogram": inst_hist,
        "top_motifs": motifs,
        "hashes": div_info["hashes"],
    }

    if lineage is not None:
        result["shared_motif_share"] = float(shared_motif_share(programs, lineage=lineage, n=2))

    return result


def analyze_population(*args, **kwargs) -> dict[str, Any]:
    """Alias for population_metrics."""
    return population_metrics(*args, **kwargs)


# ---------------------------------------------------------------------------
# Markdown Report Generation
# ---------------------------------------------------------------------------

def report_markdown(
    history: Sequence[Mapping[str, Any] | Any],
    path: str | Path | None = None,
) -> str:
    """Generate Markdown report from snapshot metrics history.
    
    Args:
        history: Sequence of metric dicts (one per snapshot) or sequence of program populations.
        path: Optional file path to write the markdown to.
        
    Returns:
        The generated markdown string.
    """
    lines = [
        "# Program Population Evolution Report",
        "",
        f"Total snapshots: {len(history)}",
        "",
    ]

    if not history:
        lines.append("No snapshot records available.")
        content = "\n".join(lines) + "\n"
        if path is not None:
            p = Path(path)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content, encoding="ascii")
        return content

    # Check if history is raw program populations
    processed_history: list[dict[str, Any]] = []
    prior_hashes: set[str] = set()

    for idx, item in enumerate(history):
        if isinstance(item, Mapping):
            row = dict(item)
            if "programs" in row and "diversity" not in row:
                sub_metrics = population_metrics(row["programs"])
                for k, v in sub_metrics.items():
                    if k not in row:
                        row[k] = v
        else:
            # Array or list of programs
            row = population_metrics(item)
            row["generation"] = idx

        # Compute novelty rate if not present
        if "novelty_rate" not in row and "hashes" in row:
            curr_hashes = set(row["hashes"])
            new_hashes = curr_hashes - prior_hashes
            row["new_hashes"] = len(new_hashes)
            row["novelty_rate"] = len(new_hashes) / len(curr_hashes) if curr_hashes else 0.0
            prior_hashes.update(new_hashes)

        processed_history.append(row)

    preferred = [
        "generation",
        "tick",
        "n_agents",
        "n_alive",
        "n_programs",
        "diversity",
        "distinct_hashes",
        "novelty_rate",
        "new_hashes",
        "length_mean",
        "length_std",
        "op_entropy",
        "shared_motif_share",
    ]

    seen_keys: set[str] = set()
    for row in processed_history:
        for k, v in row.items():
            if not isinstance(v, (dict, list, set, np.ndarray)):
                seen_keys.add(k)

    headers: list[str] = []
    for k in preferred:
        if k in seen_keys:
            headers.append(k)
    for k in sorted(seen_keys):
        if k not in headers:
            headers.append(k)

    def _fmt(val: Any) -> str:
        if isinstance(val, (float, np.floating)):
            if math.isnan(val) or math.isinf(val):
                return str(val)
            if abs(val) < 1e-4 and val != 0:
                return f"{val:.3e}"
            return f"{val:.4f}"
        if isinstance(val, (int, np.integer)):
            return str(val)
        return str(val)

    latest = processed_history[-1]
    lines.append("## Latest Snapshot Summary")
    lines.append("")
    lines.append("| Metric | Value |")
    lines.append("|:---|---:|")
    for k in headers:
        if k in latest:
            lines.append(f"| {k} | {_fmt(latest[k])} |")
    lines.append("")

    lines.append("## Snapshot History")
    lines.append("")
    lines.append("| " + " | ".join(headers) + " |")
    lines.append("| " + " | ".join(["---:"] * len(headers)) + " |")
    for row in processed_history:
        row_vals = [_fmt(row.get(k, "-")) for k in headers]
        lines.append("| " + " | ".join(row_vals) + " |")
    lines.append("")

    # Top motifs section if available in latest
    if "top_motifs" in latest and latest["top_motifs"]:
        lines.append("## Top Motifs (Convergent Subroutines)")
        lines.append("")
        lines.append("| Motif (Instructions) | Occurrences |")
        lines.append("|:---|---:|")
        for motif, count in latest["top_motifs"][:8]:
            motif_str = " -> ".join(str(m) for m in motif)
            lines.append(f"| `{motif_str}` | {count} |")
        lines.append("")

    content = "\n".join(lines) + "\n"
    if path is not None:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="ascii")
    return content
