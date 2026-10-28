"""Social transmission of programs and cultural evolution dynamics.

Card V7: Pure numpy implementation of meme transmission, prestige & conformist biases,
delusion-like belief override, cost-benefit tracking with MotifLedger, meme classification,
ritual candidate identification, and population-level memetic metrics.
"""
from __future__ import annotations

import hashlib
import numpy as np
from dataclasses import dataclass, field
from typing import NamedTuple, Sequence, Any

# ---------------- SHARED CONTRACT OPCODES ----------------
try:
    from thermobox.programs.vm import OPS, OP_NAMES
except ImportError:
    OPS = {
        "NOP": 0,
        # Control
        "JMP": 1,
        "JZ": 2,
        "JNZ": 3,
        "LOOP": 4,
        "HALT": 5,
        # Arithmetic / Registers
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
    OP_NAMES = {v: k for k, v in OPS.items()}

SENSOR_OPS = {
    OPS.get("SENSE_SELF", 13),
    OPS.get("SENSE_CELL", 14),
    OPS.get("SENSE_NEIGH", 15),
    OPS.get("SENSE_AGENT", 16),
    OPS.get("SENSE_HELD", 17),
}

COND_BRANCH_OPS = {
    OPS.get("JZ", 2),
    OPS.get("JNZ", 3),
    OPS.get("LOOP", 4),
}

BRANCH_OPS = {
    OPS.get("JMP", 1),
    OPS.get("JZ", 2),
    OPS.get("JNZ", 3),
    OPS.get("LOOP", 4),
}


# ---------------- MOTIF UTILITIES & HASHING ----------------

def motif_hash(motif: np.ndarray) -> int:
    """Deterministic 64-bit signed integer hash for a contiguous motif array [K, 4]."""
    arr = np.ascontiguousarray(motif, dtype=np.int16)
    digest = hashlib.sha256(arr.tobytes()).digest()
    return int.from_bytes(digest[:8], byteorder="big", signed=True)


def extract_motifs(
    program: np.ndarray,
    length: int,
    min_len: int = 2,
    max_len: int = 6,
) -> list[tuple[int, int, np.ndarray]]:
    """
    Extract all contiguous motifs of length min_len..max_len from program[:length].
    Returns list of (start_idx, motif_length, motif_slice).
    """
    motifs: list[tuple[int, int, np.ndarray]] = []
    effective_max = min(max_len, int(length))
    for k in range(min_len, effective_max + 1):
        for s in range(int(length) - k + 1):
            motifs.append((s, k, np.array(program[s : s + k], dtype=np.int16, copy=True)))
    return motifs


def program_contains_motif(
    program: np.ndarray,
    length: int,
    motif: np.ndarray,
) -> bool:
    """Returns True if program[:length] contains the contiguous motif block."""
    k = len(motif)
    if length < k:
        return False
    motif_arr = np.asarray(motif, dtype=np.int16)
    for s in range(int(length) - k + 1):
        if np.array_equal(program[s : s + k], motif_arr):
            return True
    return False


def mutate_instruction(
    instruction: np.ndarray,
    rng: np.random.Generator,
) -> np.ndarray:
    """Applies a point mutation to one field of an instruction [op, a, b, c]."""
    mutated = np.array(instruction, dtype=np.int16, copy=True)
    field_idx = rng.integers(0, 4)
    if field_idx == 0:
        # Mutate opcode
        valid_ops = list(OPS.values())
        mutated[0] = valid_ops[rng.integers(0, len(valid_ops))]
    elif field_idx == 1:
        # Mutate register a (0..7)
        mutated[1] = rng.integers(0, 8)
    elif field_idx == 2:
        # Mutate small int / selector b (0..7)
        mutated[2] = rng.integers(0, 8)
    else:
        # Mutate target / property c (0..31)
        mutated[3] = rng.integers(0, 32)
    return mutated


# ---------------- BELIEF OVERRIDE & DELUSION ----------------

def sigmoid(x: np.ndarray | float) -> np.ndarray | float:
    """Numerically stable sigmoid function."""
    arr = np.asarray(x, dtype=np.float64)
    clipped = np.clip(arr, -60.0, 60.0)
    out = 1.0 / (1.0 + np.exp(-clipped))
    if np.ndim(x) == 0:
        return float(out)
    return out


def belief_override(
    sensed: np.ndarray | float,
    belief_value: np.ndarray | float,
    belief_conf: np.ndarray | float,
    gain: float = 10.0,
) -> np.ndarray | float:
    """
    Returns the value the program actually 'sees':
    seen = sensed * (1 - w) + belief_value * w
    with w = sigmoid(gain * (belief_conf - 0.5)).
    
    A high-confidence false belief overrides sensory input (delusion-like).
    """
    s = np.asarray(sensed, dtype=np.float64)
    b = np.asarray(belief_value, dtype=np.float64)
    c = np.asarray(belief_conf, dtype=np.float64)
    
    w = sigmoid(gain * (c - 0.5))
    seen = s * (1.0 - w) + b * w
    if np.ndim(sensed) == 0 and np.ndim(belief_value) == 0 and np.ndim(belief_conf) == 0:
        return float(seen)
    return seen


def delusion_index(
    sensed: np.ndarray | float,
    seen: np.ndarray | float,
) -> np.ndarray | float:
    """
    Quantifies delusion as the absolute divergence of perceived value from sensed reality:
    delusion = |seen - sensed|.
    """
    s = np.asarray(sensed, dtype=np.float64)
    v = np.asarray(seen, dtype=np.float64)
    diff = np.abs(v - s)
    if diff.ndim == 0:
        return float(diff)
    return diff


# ---------------- TRANSMISSION RESULT & LOGIC ----------------

class TransmitResult(NamedTuple):
    programs: np.ndarray
    lengths: np.ndarray
    costs: np.ndarray
    transfers: list[dict[str, Any]]


def transmit(
    programs: np.ndarray,
    lengths: np.ndarray,
    donors: np.ndarray | Sequence[int] | None,
    receivers: np.ndarray | Sequence[int] | None,
    prestige: np.ndarray | Sequence[float] | float,
    conformity: np.ndarray | Sequence[float] | float,
    fidelity: np.ndarray | Sequence[float] | float,
    rng: np.random.Generator | int | None = None,
    cost_per_transfer: float = 1.0,
    replace: bool | None = None,
) -> TransmitResult:
    """
    Spreads programs/motifs by social learning.
    
    Each receiver copies a contiguous 2..6 instruction motif from a donor chosen
    with probability ~ prestige^a (a from conformity trait) and the local frequency
    of the motif (conformist bias), with copy errors (point mutation rate from fidelity)
    and an energy cost charged to the receiver.
    
    Insertion position is random or replaces an existing block.
    Modifies programs and lengths in-place and returns TransmitResult(programs, lengths, costs, transfers).
    """
    if rng is None:
        gen = np.random.default_rng()
    elif isinstance(rng, (int, np.integer)):
        gen = np.random.default_rng(rng)
    else:
        gen = rng

    n_agents, max_len, _ = programs.shape
    costs = np.zeros(n_agents, dtype=np.float32)
    transfers: list[dict[str, Any]] = []

    # Normalise donors
    if donors is None:
        cand_donors = np.arange(n_agents)
    else:
        d_arr = np.asarray(donors)
        if d_arr.dtype == bool:
            cand_donors = np.where(d_arr)[0]
        else:
            cand_donors = d_arr.astype(np.int64)

    # Filter donors with valid motif length (length >= 2)
    cand_donors = np.array([d for d in cand_donors if lengths[d] >= 2], dtype=np.int64)
    if len(cand_donors) == 0:
        return TransmitResult(programs=programs, lengths=lengths, costs=costs, transfers=transfers)

    # Normalise receivers
    if receivers is None:
        cand_receivers = np.arange(n_agents)
    else:
        r_arr = np.asarray(receivers)
        if r_arr.dtype == bool:
            cand_receivers = np.where(r_arr)[0]
        else:
            cand_receivers = r_arr.astype(np.int64)

    if len(cand_receivers) == 0:
        return TransmitResult(programs=programs, lengths=lengths, costs=costs, transfers=transfers)

    # Normalise prestige array
    if np.ndim(prestige) == 0:
        p_arr = np.full(n_agents, float(prestige), dtype=np.float64)
    else:
        p_arr = np.asarray(prestige, dtype=np.float64)

    # Normalise conformity array (exponent a)
    if np.ndim(conformity) == 0:
        conf_arr = np.full(n_agents, float(conformity), dtype=np.float64)
    else:
        conf_arr = np.asarray(conformity, dtype=np.float64)

    # Normalise fidelity array
    if np.ndim(fidelity) == 0:
        fid_arr = np.full(n_agents, float(fidelity), dtype=np.float64)
    else:
        fid_arr = np.asarray(fidelity, dtype=np.float64)

    # Pre-extract all candidate motifs for all candidate donors
    donor_motifs: dict[int, list[tuple[int, int, np.ndarray, int]]] = {}
    motif_freq_counts: dict[int, int] = {}

    for d in cand_donors:
        m_list = extract_motifs(programs[d], lengths[d], min_len=2, max_len=6)
        annotated: list[tuple[int, int, np.ndarray, int]] = []
        for s, k, m_arr in m_list:
            h = motif_hash(m_arr)
            annotated.append((s, k, m_arr, h))
            motif_freq_counts[h] = motif_freq_counts.get(h, 0) + 1
        donor_motifs[int(d)] = annotated

    # Execute transmission for each receiver
    for r in cand_receivers:
        r_idx = int(r)
        a_r = conf_arr[r_idx]
        fid_r = fid_arr[r_idx]

        # Candidate donors for this receiver (prefer other agents if available)
        valid_donors = [d for d in cand_donors if d != r_idx and len(donor_motifs[d]) > 0]
        if not valid_donors:
            valid_donors = [d for d in cand_donors if len(donor_motifs[d]) > 0]
        if not valid_donors:
            continue

        # Compute joint sampling weights for (donor, motif) pairs
        # Probability ~ prestige^a * local_frequency(motif)
        pairs: list[tuple[int, tuple[int, int, np.ndarray, int]]] = []
        weights: list[float] = []

        for d in valid_donors:
            p_val = max(0.0, p_arr[d])
            if a_r == 0.0:
                p_bias = 1.0
            else:
                p_bias = (p_val ** a_r) if p_val > 0.0 else 0.0

            motifs_d = donor_motifs[d]
            for m_item in motifs_d:
                m_hash = m_item[3]
                freq = motif_freq_counts.get(m_hash, 1)
                weight = p_bias * float(freq)
                pairs.append((d, m_item))
                weights.append(weight)

        total_weight = sum(weights)
        if total_weight <= 0.0:
            probs = np.full(len(weights), 1.0 / len(weights))
        else:
            probs = np.array(weights, dtype=np.float64) / total_weight

        chosen_pair_idx = gen.choice(len(pairs), p=probs)
        chosen_donor, chosen_m = pairs[chosen_pair_idx]
        _, k_orig, raw_motif, h_orig = chosen_m

        # Copy errors based on fidelity (point mutation rate = 1 - fidelity)
        mutation_rate = max(0.0, 1.0 - fid_r)
        copied_motif = np.array(raw_motif, dtype=np.int16, copy=True)
        for i_inst in range(len(copied_motif)):
            if gen.random() < mutation_rate:
                copied_motif[i_inst] = mutate_instruction(copied_motif[i_inst], gen)

        k = len(copied_motif)
        curr_len = int(lengths[r_idx])

        # Insertion / replacement strategy
        do_replace = replace
        if do_replace is None:
            if curr_len + k > max_len:
                do_replace = True
            elif curr_len >= k and gen.random() < 0.5:
                do_replace = True
            else:
                do_replace = False

        if do_replace:
            # Replace an existing contiguous block
            start_pos = int(gen.integers(0, max(1, curr_len - k + 1)))
            programs[r_idx, start_pos : start_pos + k] = copied_motif
            new_len = max(curr_len, start_pos + k)
            lengths[r_idx] = min(max_len, new_len)
        else:
            # Insert at a random position, shifting subsequent instructions
            insert_pos = int(gen.integers(0, curr_len + 1))
            space_left = max_len - insert_pos
            k_insert = min(k, space_left)
            
            # Shift existing instructions right
            shift_source_end = min(curr_len, max_len - k_insert)
            shift_dest_start = insert_pos + k_insert
            shift_count = shift_source_end - insert_pos
            if shift_count > 0:
                programs[r_idx, shift_dest_start : shift_dest_start + shift_count] = programs[
                    r_idx, insert_pos : shift_source_end
                ]
            
            # Insert motif
            programs[r_idx, insert_pos : insert_pos + k_insert] = copied_motif[:k_insert]
            lengths[r_idx] = min(max_len, curr_len + k_insert)

        # Ensure unused tail is NOP (0)
        programs[r_idx, lengths[r_idx] :] = 0

        # Charge energy cost
        costs[r_idx] += float(cost_per_transfer)

        transfers.append({
            "receiver": r_idx,
            "donor": chosen_donor,
            "motif_hash": motif_hash(copied_motif),
            "original_hash": h_orig,
            "motif_len": k,
            "replaced": do_replace,
        })

    return TransmitResult(
        programs=programs,
        lengths=lengths,
        costs=costs,
        transfers=transfers,
    )


# ---------------- COST-BENEFIT TRACKING & MOTIF LEDGER ----------------

@dataclass
class MotifRecord:
    motif_hash: int
    motif: np.ndarray | None
    carrier_mask: np.ndarray | None
    prevalence_history: list[float] = field(default_factory=list)
    payoff_diff_history: list[float] = field(default_factory=list)
    mean_carrier_energy_history: list[float] = field(default_factory=list)
    mean_non_carrier_energy_history: list[float] = field(default_factory=list)
    mean_cost_history: list[float] = field(default_factory=list)
    transmission_count: int = 0

    @property
    def current_prevalence(self) -> float:
        return self.prevalence_history[-1] if self.prevalence_history else 0.0

    @property
    def payoff_diff(self) -> float:
        return self.payoff_diff_history[-1] if self.payoff_diff_history else 0.0

    @property
    def prevalence_growth(self) -> float:
        if len(self.prevalence_history) < 2:
            return 0.0
        return self.prevalence_history[-1] - self.prevalence_history[-2]


class MotifLedger:
    """
    Records per motif hash:
    - carriers (boolean mask or index array)
    - mean energy payoff of carriers vs non-carriers (from population arrays)
    - transmission count and prevalence trajectories over time.
    """

    def __init__(self) -> None:
        self.motifs: dict[int, MotifRecord] = {}

    def record_step(
        self,
        programs: np.ndarray,
        lengths: np.ndarray,
        energies: np.ndarray,
        transmissions: Sequence[dict[str, Any]] | dict[int, int] | None = None,
        costs: np.ndarray | None = None,
    ) -> None:
        """
        Scans population arrays and records prevalence, carrier vs non-carrier payoffs,
        and transmission increments for all present motifs.
        """
        n_agents, _, _ = programs.shape
        energies_arr = np.asarray(energies, dtype=np.float64)

        # Map motif_hash -> list of carrier agent indices and exemplar motif
        carriers_map: dict[int, list[int]] = {}
        exemplar_map: dict[int, np.ndarray] = {}

        for i in range(n_agents):
            m_list = extract_motifs(programs[i], lengths[i], min_len=2, max_len=6)
            seen_hashes = set()
            for _, _, m_arr in m_list:
                h = motif_hash(m_arr)
                if h not in seen_hashes:
                    seen_hashes.add(h)
                    carriers_map.setdefault(h, []).append(i)
                    if h not in exemplar_map:
                        exemplar_map[h] = m_arr

        # Process transmissions
        trans_counts: dict[int, int] = {}
        if transmissions is not None:
            if isinstance(transmissions, dict):
                trans_counts = transmissions
            else:
                for t in transmissions:
                    h = t.get("motif_hash")
                    if h is not None:
                        trans_counts[h] = trans_counts.get(h, 0) + 1

        all_known_hashes = set(self.motifs.keys()).union(carriers_map.keys())

        for h in all_known_hashes:
            rec = self.motifs.get(h)
            carrier_indices = carriers_map.get(h, [])
            c_mask = np.zeros(n_agents, dtype=bool)
            c_mask[carrier_indices] = True
            n_carriers = len(carrier_indices)
            prevalence = float(n_carriers) / float(n_agents)

            if n_carriers > 0:
                mean_carrier_e = float(np.mean(energies_arr[c_mask]))
                if n_carriers < n_agents:
                    mean_non_carrier_e = float(np.mean(energies_arr[~c_mask]))
                    p_diff = mean_carrier_e - mean_non_carrier_e
                else:
                    mean_non_carrier_e = mean_carrier_e
                    p_diff = 0.0
            else:
                mean_carrier_e = 0.0
                mean_non_carrier_e = float(np.mean(energies_arr)) if n_agents > 0 else 0.0
                p_diff = 0.0

            cost_val = 0.0
            if costs is not None and n_carriers > 0:
                cost_val = float(np.mean(costs[c_mask]))

            inc_trans = trans_counts.get(h, 0)

            if rec is None:
                rec = MotifRecord(
                    motif_hash=h,
                    motif=exemplar_map.get(h),
                    carrier_mask=c_mask,
                    prevalence_history=[prevalence],
                    payoff_diff_history=[p_diff],
                    mean_carrier_energy_history=[mean_carrier_e],
                    mean_non_carrier_energy_history=[mean_non_carrier_e],
                    mean_cost_history=[cost_val],
                    transmission_count=inc_trans,
                )
                self.motifs[h] = rec
            else:
                rec.carrier_mask = c_mask
                rec.prevalence_history.append(prevalence)
                rec.payoff_diff_history.append(p_diff)
                rec.mean_carrier_energy_history.append(mean_carrier_e)
                rec.mean_non_carrier_energy_history.append(mean_non_carrier_e)
                rec.mean_cost_history.append(cost_val)
                rec.transmission_count += inc_trans
                if rec.motif is None and h in exemplar_map:
                    rec.motif = exemplar_map[h]

    # Alias
    record = record_step

    def record_motif(
        self,
        motif_hash: int,
        carriers: np.ndarray | Sequence[int],
        payoff_diff: float,
        transmission_count: int = 0,
        motif: np.ndarray | None = None,
        prevalence: float | None = None,
        mean_cost: float = 0.0,
    ) -> None:
        """Directly record or update a specific motif."""
        c_arr = np.asarray(carriers)
        if prevalence is None:
            prevalence = float(np.mean(c_arr)) if c_arr.dtype == bool else (len(c_arr) / 100.0)

        rec = self.motifs.get(motif_hash)
        if rec is None:
            rec = MotifRecord(
                motif_hash=motif_hash,
                motif=motif,
                carrier_mask=c_arr if c_arr.dtype == bool else None,
                prevalence_history=[prevalence],
                payoff_diff_history=[payoff_diff],
                mean_cost_history=[mean_cost],
                transmission_count=transmission_count,
            )
            self.motifs[motif_hash] = rec
        else:
            rec.prevalence_history.append(prevalence)
            rec.payoff_diff_history.append(payoff_diff)
            rec.mean_cost_history.append(mean_cost)
            rec.transmission_count += transmission_count
            if motif is not None:
                rec.motif = motif


# ---------------- CLASSIFICATION & RITUAL CANDIDATES ----------------

def classify_motif(rec: MotifRecord, epsilon: float = 1e-5) -> str:
    """
    Classifies a motif as:
    - maladaptive-but-spreading: prevalence rising while payoff difference negative
    - parasitic: spreading and costing energy (net energy cost / negative payoff drain)
    - adaptive: payoff difference positive
    - neutral: payoff difference near zero and not spreading with cost
    """
    growth = rec.prevalence_growth
    diff = rec.payoff_diff
    trans = rec.transmission_count
    prev = rec.current_prevalence

    spreading = (growth > 0.0) or (trans > 0 and prev > 0.0)
    has_energy_cost = (len(rec.mean_cost_history) > 0 and rec.mean_cost_history[-1] > 0.0) or (diff < -epsilon)

    # 1. Maladaptive-but-spreading: prevalence rising while payoff difference negative
    if growth > 0.0 and diff < -epsilon:
        return "maladaptive-but-spreading"

    # 2. Parasitic: spreading and costing energy (sustained transmission drain or flat prevalence)
    if spreading and has_energy_cost and diff < -epsilon:
        return "parasitic"

    # 3. Adaptive: beneficial payoff difference
    if diff > epsilon:
        return "adaptive"

    # 4. Neutral
    return "neutral"


def classify(
    ledger: MotifLedger,
    motif_hash_key: int | None = None,
    epsilon: float = 1e-5,
) -> dict[int, str] | str:
    """
    Classify motifs in ledger into adaptive, neutral, maladaptive-but-spreading, or parasitic.
    If motif_hash_key is provided, returns the string class for that motif;
    otherwise returns dict mapping motif_hash -> class string.
    """
    if motif_hash_key is not None:
        rec = ledger.motifs.get(motif_hash_key)
        if rec is None:
            return "neutral"
        return classify_motif(rec, epsilon=epsilon)

    return {h: classify_motif(rec, epsilon=epsilon) for h, rec in ledger.motifs.items()}


def has_sensor_dependent_branch(motif: np.ndarray) -> bool:
    """
    Returns True if the motif contains any conditional branch whose condition register
    was written by a sensor instruction within the motif.
    """
    sensor_regs = set()
    for row in motif:
        op = int(row[0])
        a = int(row[1])
        if op in SENSOR_OPS:
            sensor_regs.add(a)
        elif op in COND_BRANCH_OPS:
            if a in sensor_regs:
                return True
    return False


def is_ritual_candidate(
    rec: MotifRecord,
    min_prevalence: float = 0.05,
    max_payoff_gain: float = 0.0,
) -> bool:
    """
    A ritual candidate is a frequent motif with no sensor-dependent branches and no energy gain.
    """
    if rec.current_prevalence < min_prevalence:
        return False
    if rec.payoff_diff > max_payoff_gain:
        return False
    if rec.motif is not None and has_sensor_dependent_branch(rec.motif):
        return False
    return True


def ritual_candidates(
    ledger: MotifLedger,
    min_prevalence: float = 0.05,
    max_payoff_gain: float = 0.0,
) -> list[int]:
    """
    Finds all frequent motifs in ledger with no sensor-dependent branches and no energy gain.
    Returns list of motif hashes.
    """
    candidates = []
    for h, rec in ledger.motifs.items():
        if is_ritual_candidate(rec, min_prevalence=min_prevalence, max_payoff_gain=max_payoff_gain):
            candidates.append(h)
    return candidates


# ---------------- METRICS ----------------

def correlation(
    prevalence_growth: np.ndarray | Sequence[float] | MotifLedger,
    payoff: np.ndarray | Sequence[float] | None = None,
) -> float:
    """
    Calculates Pearson correlation between prevalence growth and payoff difference.
    Accepts either (prevalence_growth, payoff) arrays or a MotifLedger instance.
    """
    if isinstance(prevalence_growth, MotifLedger):
        ledger = prevalence_growth
        growths = []
        payoffs = []
        for rec in ledger.motifs.values():
            growths.append(rec.prevalence_growth)
            payoffs.append(rec.payoff_diff)
        x = np.asarray(growths, dtype=np.float64)
        y = np.asarray(payoffs, dtype=np.float64)
    else:
        x = np.asarray(prevalence_growth, dtype=np.float64)
        y = np.asarray(payoff, dtype=np.float64)

    if len(x) < 2 or len(y) < 2:
        return 0.0

    std_x = np.std(x)
    std_y = np.std(y)
    if std_x < 1e-12 or std_y < 1e-12:
        return 0.0

    r = np.corrcoef(x, y)[0, 1]
    if np.isnan(r):
        return 0.0
    return float(r)


def share_of_prevalent_motifs_with_negative_payoff(
    ledger_or_prevalences: MotifLedger | np.ndarray | Sequence[float],
    payoffs: np.ndarray | Sequence[float] | None = None,
    min_prevalence: float = 0.05,
    negative_threshold: float = 0.0,
) -> float:
    """
    Computes the fraction of prevalent motifs (prevalence >= min_prevalence)
    that have a negative energy payoff difference (payoff_diff < negative_threshold).
    """
    if isinstance(ledger_or_prevalences, MotifLedger):
        ledger = ledger_or_prevalences
        prev_list = []
        pay_list = []
        for rec in ledger.motifs.values():
            prev_list.append(rec.current_prevalence)
            pay_list.append(rec.payoff_diff)
        prev_arr = np.asarray(prev_list, dtype=np.float64)
        pay_arr = np.asarray(pay_list, dtype=np.float64)
    else:
        prev_arr = np.asarray(ledger_or_prevalences, dtype=np.float64)
        pay_arr = np.asarray(payoffs, dtype=np.float64)

    prevalent_mask = prev_arr >= min_prevalence
    n_prevalent = int(np.sum(prevalent_mask))
    if n_prevalent == 0:
        return 0.0

    neg_mask = prevalent_mask & (pay_arr < negative_threshold)
    return float(np.sum(neg_mask) / n_prevalent)


# Alias
share_prevalent_negative_payoff = share_of_prevalent_motifs_with_negative_payoff


def conformity_driven_fixation_time(
    history_or_n_agents: Sequence[float] | np.ndarray | int,
    init_prevalence_or_threshold: float = 0.95,
    conformity: float = 1.5,
    rng: np.random.Generator | int | None = None,
    max_steps: int = 500,
    fixation_threshold: float = 0.95,
) -> int | None:
    """
    Calculates or simulates fixation time under conformist bias.
    
    If history is provided (array/sequence of floats):
        Returns the first time step where prevalence >= threshold, or None.
    If n_agents (int) is provided:
        Simulates conformist transmission until prevalence >= fixation_threshold.
    """
    if isinstance(history_or_n_agents, (list, tuple, np.ndarray)) and not isinstance(history_or_n_agents, int):
        hist = np.asarray(history_or_n_agents, dtype=np.float64)
        threshold = float(init_prevalence_or_threshold)
        idx = np.where(hist >= threshold)[0]
        if len(idx) > 0:
            return int(idx[0])
        return None

    # Simulation mode
    n_agents = int(history_or_n_agents)
    init_prev = float(init_prevalence_or_threshold)
    a = float(conformity)

    if rng is None:
        gen = np.random.default_rng()
    elif isinstance(rng, (int, np.integer)):
        gen = np.random.default_rng(rng)
    else:
        gen = rng

    n_carriers = int(round(init_prev * n_agents))
    state = np.zeros(n_agents, dtype=np.int32)
    state[:n_carriers] = 1
    gen.shuffle(state)

    for step in range(max_steps):
        prev = float(np.mean(state))
        if prev >= fixation_threshold:
            return step
        if prev <= 0.0:
            return None

        # Conformist bias frequency curve
        p1 = prev ** a
        p0 = (1.0 - prev) ** a
        sum_p = p1 + p0
        p_adopt = (p1 / sum_p) if sum_p > 0 else 0.5

        state = (gen.random(n_agents) < p_adopt).astype(np.int32)

    if float(np.mean(state)) >= fixation_threshold:
        return max_steps
    return None
