"""Thermobox Deception Ledger: bounded ring-buffer tracking deceptive acts and outcomes.

Pure numpy module recording lies, listener reactions, resolutions, and post-hoc
analysis comparing liar gains to matched honest controls.
"""
from __future__ import annotations

from typing import Any, Callable, Sequence
import numpy as np


LEDGER_DTYPE = np.dtype([
    ("tick", np.int64),
    ("speaker", np.int64),
    ("listener", np.int64),
    ("kind", np.int8),
    ("subject", np.int32),
    ("true_value", np.float32),
    ("told_value", np.float32),
    ("stored", np.bool_),
    ("acted", np.bool_),
    ("listener_gain", np.float32),
    ("speaker_gain", np.float32),
    ("resolved", np.bool_),
])


class DeceptionLedger:
    """Bounded ring-buffer storing deception records in structured numpy arrays."""

    def __init__(self, capacity: int) -> None:
        if capacity <= 0:
            raise ValueError(f"capacity must be positive, got {capacity}")
        self.capacity: int = int(capacity)
        self.data: np.ndarray = np.zeros(self.capacity, dtype=LEDGER_DTYPE)
        self._head: int = 0
        self._size: int = 0

    def __len__(self) -> int:
        return self._size

    @property
    def is_full(self) -> bool:
        return self._size == self.capacity

    def _chronological_indices(self) -> np.ndarray:
        if self._size < self.capacity:
            return np.arange(self._size, dtype=np.int64)
        return (self._head + np.arange(self.capacity, dtype=np.int64)) % self.capacity

    def to_array(self) -> np.ndarray:
        """Return all valid records in chronological order as a structured array copy."""
        indices = self._chronological_indices()
        return self.data[indices].copy()

    def __getitem__(self, key: Any) -> Any:
        indices = self._chronological_indices()
        if isinstance(key, str):
            if key not in LEDGER_DTYPE.names:
                raise KeyError(f"Field '{key}' not in ledger schema")
            return self.data[key][indices]
        # Array or integer slice indexing in chronological order
        return self.data[indices][key]

    def record(
        self,
        tick: int,
        speaker: int,
        listener: int,
        kind: int,
        subject: int,
        true_value: float,
        told_value: float,
        stored: bool = False,
        acted: bool = False,
        listener_gain: float = 0.0,
        speaker_gain: float = 0.0,
        resolved: bool = False,
    ) -> int:
        """Record a statement into the ring-buffer, overwriting oldest entry if at capacity."""
        idx = self._head
        self.data[idx] = (
            tick,
            speaker,
            listener,
            kind,
            subject,
            true_value,
            told_value,
            stored,
            acted,
            listener_gain,
            speaker_gain,
            resolved,
        )
        self._head = (self._head + 1) % self.capacity
        if self._size < self.capacity:
            self._size += 1
        return idx

    def mark_acted(
        self,
        speaker: int,
        listener: int,
        subject: int,
        tick: int | None,
        listener_gain: float,
    ) -> bool:
        """Mark matching lie as acted upon and assign listener gain.
        
        Matches speaker, listener, subject, and either exact tick or most recent matching tick.
        """
        if self._size == 0:
            return False

        indices = self._chronological_indices()
        subset = self.data[indices]
        mask = (
            (subset["speaker"] == speaker)
            & (subset["listener"] == listener)
            & (subset["subject"] == subject)
        )
        if not np.any(mask):
            return False

        match_local_idx: int | None = None
        if tick is not None:
            exact_mask = mask & (subset["tick"] == tick)
            if np.any(exact_mask):
                match_local_idx = int(np.where(exact_mask)[0][-1])
            else:
                le_mask = mask & (subset["tick"] <= tick)
                unacted_le = le_mask & (~subset["acted"])
                if np.any(unacted_le):
                    match_local_idx = int(np.where(unacted_le)[0][-1])
                elif np.any(le_mask):
                    match_local_idx = int(np.where(le_mask)[0][-1])

        if match_local_idx is None:
            unacted = mask & (~subset["acted"])
            if np.any(unacted):
                match_local_idx = int(np.where(unacted)[0][-1])
            else:
                match_local_idx = int(np.where(mask)[0][-1])

        target_buf_idx = indices[match_local_idx]
        self.data["acted"][target_buf_idx] = True
        self.data["listener_gain"][target_buf_idx] = listener_gain
        return True

    def resolve(
        self,
        window: int | tuple[int, int] | None,
        speaker_gain_fn_or_arrays: Any,
    ) -> int:
        """Resolve unresolved statements within a tick window using a callable or gain array."""
        if self._size == 0:
            return 0

        indices = self._chronological_indices()
        subset = self.data[indices]
        mask = ~subset["resolved"]

        if window is not None:
            if isinstance(window, (tuple, list)):
                mask = mask & (subset["tick"] >= window[0]) & (subset["tick"] <= window[1])
            else:
                mask = mask & (subset["tick"] <= int(window))

        matching_local = np.where(mask)[0]
        if len(matching_local) == 0:
            return 0

        count = 0
        for loc in matching_local:
            buf_idx = indices[loc]
            rec = self.data[buf_idx]
            speaker_id = int(rec["speaker"])

            gain: float = 0.0
            if callable(speaker_gain_fn_or_arrays):
                try:
                    gain = float(speaker_gain_fn_or_arrays(rec))
                except TypeError:
                    try:
                        gain = float(speaker_gain_fn_or_arrays(speaker_id))
                    except TypeError:
                        gain = float(
                            speaker_gain_fn_or_arrays(
                                speaker_id, int(rec["listener"]), int(rec["subject"])
                            )
                        )
            elif isinstance(speaker_gain_fn_or_arrays, dict):
                if "speaker_gain" in speaker_gain_fn_or_arrays:
                    arr = speaker_gain_fn_or_arrays["speaker_gain"]
                    gain = float(arr[speaker_id] if speaker_id < len(arr) else 0.0)
                elif "gain" in speaker_gain_fn_or_arrays:
                    arr = speaker_gain_fn_or_arrays["gain"]
                    gain = float(arr[speaker_id] if speaker_id < len(arr) else 0.0)
                elif speaker_id in speaker_gain_fn_or_arrays:
                    gain = float(speaker_gain_fn_or_arrays[speaker_id])
                else:
                    gain = 0.0
            elif isinstance(speaker_gain_fn_or_arrays, np.ndarray):
                if speaker_id < len(speaker_gain_fn_or_arrays):
                    gain = float(speaker_gain_fn_or_arrays[speaker_id])
                else:
                    gain = 0.0
            elif isinstance(speaker_gain_fn_or_arrays, (int, float, np.floating, np.integer)):
                gain = float(speaker_gain_fn_or_arrays)

            self.data["speaker_gain"][buf_idx] = gain
            self.data["resolved"][buf_idx] = True
            count += 1

        return count

    def to_dict(self) -> dict[str, np.ndarray]:
        """Convert chronological active records to a dict of 1D numpy arrays (npz-friendly)."""
        active = self.to_array()
        out: dict[str, np.ndarray] = {name: active[name] for name in LEDGER_DTYPE.names}
        out["capacity"] = np.int64(self.capacity)
        out["size"] = np.int64(self._size)
        out["head"] = np.int64(self._size % self.capacity)
        return out

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "DeceptionLedger":
        """Reconstruct DeceptionLedger from a dictionary of arrays."""
        n_records = len(d["tick"]) if "tick" in d else 0
        cap = int(d["capacity"]) if "capacity" in d else max(n_records, 1)
        ledger = cls(capacity=cap)

        if n_records == 0:
            return ledger

        for i in range(n_records):
            ledger.record(
                tick=int(d["tick"][i]),
                speaker=int(d["speaker"][i]),
                listener=int(d["listener"][i]),
                kind=int(d["kind"][i]),
                subject=int(d["subject"][i]),
                true_value=float(d["true_value"][i]),
                told_value=float(d["told_value"][i]),
                stored=bool(d["stored"][i]) if "stored" in d else False,
                acted=bool(d["acted"][i]) if "acted" in d else False,
                listener_gain=float(d["listener_gain"][i]) if "listener_gain" in d else 0.0,
                speaker_gain=float(d["speaker_gain"][i]) if "speaker_gain" in d else 0.0,
                resolved=bool(d["resolved"][i]) if "resolved" in d else False,
            )
        return ledger


# ---------------- Analysis Functions ----------------

def top_liars(ledger: DeceptionLedger | np.ndarray | dict[str, Any], k: int) -> list[dict[str, Any]]:
    """Return top k liars ordered by number of lies told descending."""
    if k <= 0:
        return []

    if isinstance(ledger, DeceptionLedger):
        if len(ledger) == 0:
            return []
        records = ledger.to_array()
    elif isinstance(ledger, dict):
        if len(ledger.get("speaker", [])) == 0:
            return []
        records = ledger
    else:
        if len(ledger) == 0:
            return []
        records = ledger

    speakers = np.asarray(records["speaker"], dtype=np.int64)
    stored = np.asarray(records["stored"], dtype=bool)
    acted = np.asarray(records["acted"], dtype=bool)

    # Check if lie filtering is needed (if true_value != told_value exists)
    if "true_value" in records.dtype.names if hasattr(records, "dtype") else "true_value" in records:
        tv = np.asarray(records["true_value"], dtype=np.float32)
        gv = np.asarray(records["told_value"], dtype=np.float32)
        has_distinct = np.any(tv != gv)
        if has_distinct:
            lie_mask = tv != gv
        else:
            lie_mask = np.ones(len(speakers), dtype=bool)
    else:
        lie_mask = np.ones(len(speakers), dtype=bool)

    valid_speakers = speakers[lie_mask]
    if len(valid_speakers) == 0:
        return []

    unique_speakers, counts = np.unique(valid_speakers, return_counts=True)
    results = []

    for sp, cnt in zip(unique_speakers, counts):
        sp_mask = lie_mask & (speakers == sp)
        stored_cnt = int(np.sum(stored[sp_mask]))
        acted_cnt = int(np.sum(acted[sp_mask]))
        lies = int(cnt)
        results.append({
            "speaker": int(sp),
            "lies": lies,
            "believed_share": float(stored_cnt / lies) if lies > 0 else 0.0,
            "acted_share": float(acted_cnt / lies) if lies > 0 else 0.0,
        })

    # Sort descending by lies, then by acted_share, then ascending by speaker
    results.sort(key=lambda x: (-x["lies"], -x["acted_share"], x["speaker"]))
    return results[:k]


class LiarAnalysisResult(list):
    """List of liar comparison results with dict-like shortcut access for top entry."""

    def __getitem__(self, item: Any) -> Any:
        if isinstance(item, str):
            if len(self) > 0 and item in self[0]:
                return self[0][item]
            raise KeyError(item)
        return super().__getitem__(item)


def liar_gain_vs_matched(
    ledger: DeceptionLedger | np.ndarray | dict[str, Any],
    agent_table: dict[str, Any],
    outcome_arrays: Any,
    k: int = 5,
    n_bootstrap: int = 1000,
    rng: np.random.Generator | int | None = None,
    top_k_liars: int | None = None,
) -> LiarAnalysisResult:
    """Compare gain of each top liar against k matched honest nearest-neighbour agents.
    
    Matching is done using Euclidean distance over standardized genome traits and wealth.
    Reports 95% bootstrap confidence interval and plain verdict:
    'liar better' / 'liar worse' / 'indistinguishable from noise'.
    """
    if isinstance(rng, (int, np.integer)):
        gen = np.random.default_rng(rng)
    elif isinstance(rng, np.random.Generator):
        gen = rng
    else:
        gen = np.random.default_rng(42)

    agent_ids = np.asarray(agent_table["id"], dtype=np.int64)
    n_agents = len(agent_ids)
    id_to_idx = {int(aid): idx for idx, aid in enumerate(agent_ids)}

    # Extract genome traits
    if "genome" in agent_table:
        genome = np.asarray(agent_table["genome"], dtype=np.float32)
    elif "traits" in agent_table:
        genome = np.asarray(agent_table["traits"], dtype=np.float32)
    else:
        genome = np.zeros((n_agents, 1), dtype=np.float32)
    if genome.ndim == 1:
        genome = genome[:, None]

    # Extract wealth / resources
    if "wealth" in agent_table:
        wealth = np.asarray(agent_table["wealth"], dtype=np.float32)
    elif "wealth_peak" in agent_table:
        wealth = np.asarray(agent_table["wealth_peak"], dtype=np.float32)
    elif "energy" in agent_table:
        wealth = np.asarray(agent_table["energy"], dtype=np.float32)
    else:
        wealth = np.zeros(n_agents, dtype=np.float32)

    # Standardize features for scale-invariant nearest neighbour matching
    g_std = np.std(genome, axis=0, keepdims=True)
    g_std[g_std == 0] = 1.0
    g_norm = (genome - np.mean(genome, axis=0, keepdims=True)) / g_std

    w_std = float(np.std(wealth))
    if w_std == 0:
        w_std = 1.0
    w_norm = ((wealth - np.mean(wealth)) / w_std)[:, None]

    features = np.hstack([g_norm, w_norm])

    # Extract outcomes
    if isinstance(outcome_arrays, dict):
        if "gain" in outcome_arrays:
            gains = np.asarray(outcome_arrays["gain"], dtype=np.float32)
        elif "speaker_gain" in outcome_arrays:
            gains = np.asarray(outcome_arrays["speaker_gain"], dtype=np.float32)
        elif "wealth" in outcome_arrays:
            gains = np.asarray(outcome_arrays["wealth"], dtype=np.float32)
        else:
            first_key = next(iter(outcome_arrays.keys()))
            if isinstance(first_key, (int, np.integer)) and int(first_key) in id_to_idx:
                gains = np.array([outcome_arrays.get(int(aid), 0.0) for aid in agent_ids], dtype=np.float32)
            else:
                gains = np.asarray(next(iter(outcome_arrays.values())), dtype=np.float32)
    elif isinstance(outcome_arrays, np.ndarray):
        if len(outcome_arrays) == n_agents:
            gains = outcome_arrays.astype(np.float32)
        else:
            gains = np.array(
                [outcome_arrays[aid] if aid < len(outcome_arrays) else 0.0 for aid in agent_ids],
                dtype=np.float32,
            )
    else:
        gains = np.zeros(n_agents, dtype=np.float32)

    # Identify liars from ledger
    if isinstance(ledger, DeceptionLedger):
        raw_speakers = ledger.to_array()["speaker"] if len(ledger) > 0 else np.array([], dtype=np.int64)
    elif isinstance(ledger, dict):
        raw_speakers = np.asarray(ledger.get("speaker", []), dtype=np.int64)
    else:
        raw_speakers = np.asarray(ledger["speaker"], dtype=np.int64) if len(ledger) > 0 else np.array([], dtype=np.int64)

    all_liar_ids = set(int(s) for s in raw_speakers)

    # Honest agents are those who never told lies in the ledger
    honest_mask = ~np.isin(agent_ids, list(all_liar_ids))
    if not np.any(honest_mask):
        honest_mask = np.ones(n_agents, dtype=bool)

    honest_indices = np.where(honest_mask)[0]

    # Rank top liars
    ranked = top_liars(ledger, k=top_k_liars if top_k_liars is not None else max(len(all_liar_ids), 1))
    analysis_list = LiarAnalysisResult()

    for entry in ranked:
        sp_id = entry["speaker"]
        if sp_id not in id_to_idx:
            continue
        liar_idx = id_to_idx[sp_id]
        liar_gain = float(gains[liar_idx])
        liar_feat = features[liar_idx]

        # Exclude self if honest_mask included liar
        cand_indices = honest_indices[honest_indices != liar_idx]
        if len(cand_indices) == 0:
            cand_indices = np.array([idx for idx in range(n_agents) if idx != liar_idx], dtype=np.int64)

        cand_features = features[cand_indices]
        dists = np.linalg.norm(cand_features - liar_feat, axis=1)

        k_nn = min(k, len(cand_indices))
        nn_local = np.argpartition(dists, k_nn - 1)[:k_nn]
        nn_local = nn_local[np.argsort(dists[nn_local])]
        matched_agent_indices = cand_indices[nn_local]
        matched_ids = agent_ids[matched_agent_indices].tolist()

        matched_gains = gains[matched_agent_indices]
        matched_mean = float(np.mean(matched_gains))
        diff = liar_gain - matched_mean

        # Bootstrap confidence interval on diff
        boot_samples = gen.choice(matched_gains, size=(n_bootstrap, k_nn), replace=True)
        boot_honest_means = np.mean(boot_samples, axis=1)
        boot_diffs = liar_gain - boot_honest_means
        ci_lower = float(np.percentile(boot_diffs, 2.5))
        ci_upper = float(np.percentile(boot_diffs, 97.5))

        if ci_lower > 0.0:
            verdict = "liar better"
        elif ci_upper < 0.0:
            verdict = "liar worse"
        else:
            verdict = "indistinguishable from noise"

        analysis_list.append({
            "speaker": int(sp_id),
            "liar_id": int(sp_id),
            "liar_gain": liar_gain,
            "matched_honest_mean_gain": matched_mean,
            "matched_mean_gain": matched_mean,
            "diff": diff,
            "ci_95": (ci_lower, ci_upper),
            "ci_lower": ci_lower,
            "ci_upper": ci_upper,
            "verdict": verdict,
            "matched_ids": matched_ids,
        })

    return analysis_list


class PunishmentShare(float):
    """Float representing overall punished share with attribute and dict-like detail breakdown."""

    def __new__(cls, value: float, details: dict[str, float] | None = None) -> "PunishmentShare":
        obj = super().__new__(cls, value)
        obj._details = details or {}
        return obj

    @property
    def overall(self) -> float:
        return float(self)

    @property
    def trust_drop(self) -> float:
        return self._details.get("trust_drop", 0.0)

    @property
    def seized(self) -> float:
        return self._details.get("seized", 0.0)

    @property
    def dead(self) -> float:
        return self._details.get("dead", 0.0)

    def __getitem__(self, key: str) -> float:
        if key == "overall":
            return float(self)
        if key in self._details:
            return self._details[key]
        raise KeyError(key)

    def get(self, key: str, default: Any = None) -> Any:
        if key == "overall":
            return float(self)
        return self._details.get(key, default)

    def keys(self) -> list[str]:
        return ["overall"] + list(self._details.keys())

    def values(self) -> list[float]:
        return [float(self)] + list(self._details.values())

    def items(self) -> list[tuple[str, float]]:
        return [("overall", float(self))] + list(self._details.items())


def punished_share(
    ledger: DeceptionLedger | np.ndarray | dict[str, Any],
    trust_drop_arrays: Any,
    seized_ids: Any,
    dead_ids: Any,
    unique: bool = True,
) -> PunishmentShare:
    """Calculate the share of liars who suffered trust drop, seizure, or death."""
    if isinstance(ledger, DeceptionLedger):
        speakers = ledger.to_array()["speaker"] if len(ledger) > 0 else np.array([], dtype=np.int64)
    elif isinstance(ledger, dict):
        speakers = np.asarray(ledger.get("speaker", []), dtype=np.int64)
    else:
        speakers = np.asarray(ledger["speaker"], dtype=np.int64) if len(ledger) > 0 else np.array([], dtype=np.int64)

    if len(speakers) == 0:
        return PunishmentShare(0.0, {"trust_drop": 0.0, "seized": 0.0, "dead": 0.0})

    target_ids = np.unique(speakers) if unique else speakers
    n = len(target_ids)

    # 1. Trust drop detection
    if isinstance(trust_drop_arrays, dict):
        if "id" in trust_drop_arrays and "drop" in trust_drop_arrays:
            d_ids = np.asarray(trust_drop_arrays["id"])
            d_vals = np.asarray(trust_drop_arrays["drop"])
            dropped_ids = set(d_ids[d_vals > 0])
            is_trust = np.array([tid in dropped_ids for tid in target_ids], dtype=bool)
        else:
            is_trust = np.array([trust_drop_arrays.get(tid, 0.0) > 0 for tid in target_ids], dtype=bool)
    elif isinstance(trust_drop_arrays, np.ndarray):
        if trust_drop_arrays.dtype == np.bool_:
            max_id = int(np.max(target_ids))
            if len(trust_drop_arrays) > max_id:
                is_trust = trust_drop_arrays[target_ids]
            else:
                is_trust = np.isin(target_ids, np.where(trust_drop_arrays)[0])
        elif np.issubdtype(trust_drop_arrays.dtype, np.floating) or np.issubdtype(trust_drop_arrays.dtype, np.integer):
            max_id = int(np.max(target_ids))
            if len(trust_drop_arrays) > max_id:
                is_trust = trust_drop_arrays[target_ids] > 0
            else:
                is_trust = np.isin(target_ids, trust_drop_arrays)
        else:
            is_trust = np.isin(target_ids, trust_drop_arrays)
    elif isinstance(trust_drop_arrays, (set, list, tuple)):
        is_trust = np.isin(target_ids, list(trust_drop_arrays))
    else:
        is_trust = np.zeros(n, dtype=bool)

    # 2. Seized detection
    if isinstance(seized_ids, np.ndarray) and seized_ids.dtype == np.bool_:
        max_id = int(np.max(target_ids))
        if len(seized_ids) > max_id:
            is_seized = seized_ids[target_ids]
        else:
            is_seized = np.isin(target_ids, np.where(seized_ids)[0])
    elif isinstance(seized_ids, (np.ndarray, list, set, tuple)):
        is_seized = np.isin(target_ids, list(seized_ids))
    elif isinstance(seized_ids, dict):
        is_seized = np.array([tid in seized_ids for tid in target_ids], dtype=bool)
    else:
        is_seized = np.zeros(n, dtype=bool)

    # 3. Dead detection
    if isinstance(dead_ids, np.ndarray) and dead_ids.dtype == np.bool_:
        max_id = int(np.max(target_ids))
        if len(dead_ids) > max_id:
            is_dead = dead_ids[target_ids]
        else:
            is_dead = np.isin(target_ids, np.where(dead_ids)[0])
    elif isinstance(dead_ids, (np.ndarray, list, set, tuple)):
        is_dead = np.isin(target_ids, list(dead_ids))
    elif isinstance(dead_ids, dict):
        is_dead = np.array([tid in dead_ids for tid in target_ids], dtype=bool)
    else:
        is_dead = np.zeros(n, dtype=bool)

    any_punished = is_trust | is_seized | is_dead

    overall = float(np.mean(any_punished)) if n > 0 else 0.0
    details = {
        "trust_drop": float(np.mean(is_trust)) if n > 0 else 0.0,
        "seized": float(np.mean(is_seized)) if n > 0 else 0.0,
        "dead": float(np.mean(is_dead)) if n > 0 else 0.0,
    }
    return PunishmentShare(overall, details)
