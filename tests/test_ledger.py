"""Tests for thermobox.ledger: DeceptionLedger and liar analysis functions."""
from __future__ import annotations

import os
import tempfile
import numpy as np
import pytest

from thermobox.ledger import (
    DeceptionLedger,
    top_liars,
    liar_gain_vs_matched,
    punished_share,
    LEDGER_DTYPE,
)


def test_ring_overwrite():
    """Verify that DeceptionLedger enforces capacity and overwrites oldest entries."""
    capacity = 5
    ledger = DeceptionLedger(capacity=capacity)
    assert len(ledger) == 0
    assert not ledger.is_full

    # Record 8 items: 0..7
    for i in range(8):
        ledger.record(
            tick=i * 10,
            speaker=100 + i,
            listener=200 + i,
            kind=1,
            subject=i,
            true_value=float(i),
            told_value=float(i + 1),
        )

    # Should be capped at capacity 5
    assert len(ledger) == 5
    assert ledger.is_full

    # Active records in chronological order should be ticks 30, 40, 50, 60, 70
    ticks = ledger["tick"]
    expected_ticks = np.array([30, 40, 50, 60, 70], dtype=np.int64)
    np.testing.assert_array_equal(ticks, expected_ticks)

    speakers = ledger["speaker"]
    expected_speakers = np.array([103, 104, 105, 106, 107], dtype=np.int64)
    np.testing.assert_array_equal(speakers, expected_speakers)

    # Check to_array() returns structured array copy
    arr = ledger.to_array()
    assert isinstance(arr, np.ndarray)
    assert arr.dtype == LEDGER_DTYPE
    assert len(arr) == 5
    np.testing.assert_array_equal(arr["tick"], expected_ticks)


def test_round_trip():
    """Verify to_dict and from_dict serialize and restore cleanly with np.savez/load."""
    ledger = DeceptionLedger(capacity=10)

    # Record entries before and after wrap
    for i in range(7):
        ledger.record(
            tick=i,
            speaker=10 + (i % 3),
            listener=20,
            kind=2,
            subject=100 + i,
            true_value=float(i),
            told_value=float(i * 2),
            stored=(i % 2 == 0),
            acted=(i % 3 == 0),
            listener_gain=float(i * 1.5),
            speaker_gain=float(i * 3.0),
            resolved=True,
        )

    d = ledger.to_dict()
    assert "capacity" in d
    assert "tick" in d
    assert len(d["tick"]) == 7

    # Test round trip via disk using np.savez / np.load
    with tempfile.TemporaryDirectory() as tmpdir:
        npz_path = os.path.join(tmpdir, "test_ledger.npz")
        np.savez(npz_path, **d)

        with np.load(npz_path) as loaded:
            restored = DeceptionLedger.from_dict(dict(loaded))

    assert len(restored) == len(ledger)
    assert restored.capacity == ledger.capacity

    for name in LEDGER_DTYPE.names:
        np.testing.assert_array_equal(
            restored[name],
            ledger[name],
            err_msg=f"Mismatch on field {name}",
        )


def test_round_trip_wrapped():
    """Verify round trip works accurately when the ring buffer has wrapped around."""
    cap = 4
    ledger = DeceptionLedger(capacity=cap)
    for i in range(7):
        ledger.record(
            tick=i * 5,
            speaker=10 + i,
            listener=20,
            kind=1,
            subject=i,
            true_value=float(i),
            told_value=float(i + 10),
            stored=True,
            acted=False,
        )

    assert len(ledger) == 4
    d = ledger.to_dict()
    restored = DeceptionLedger.from_dict(d)
    assert len(restored) == 4
    np.testing.assert_array_equal(restored["tick"], np.array([15, 20, 25, 30]))
    np.testing.assert_array_equal(restored["speaker"], np.array([13, 14, 15, 16]))


def test_top_liars_ordering():
    """Verify ranking by lie count, tie breaking, and accurate shares."""
    ledger = DeceptionLedger(capacity=50)

    # Speaker 1: 5 lies, 4 stored, 2 acted
    for _ in range(5):
        ledger.record(
            tick=1, speaker=1, listener=10, kind=0, subject=0,
            true_value=1.0, told_value=2.0, stored=True, acted=False
        )
    # Mark 2 acted for speaker 1
    ledger.data["acted"][:2] = True
    # One was not stored
    ledger.data["stored"][4] = False

    # Speaker 2: 8 lies, 2 stored, 4 acted
    for _ in range(8):
        ledger.record(
            tick=2, speaker=2, listener=10, kind=0, subject=0,
            true_value=1.0, told_value=3.0, stored=False, acted=True
        )
    # 2 stored for speaker 2
    ledger.data["stored"][5:7] = True
    # 4 acted for speaker 2 (set 4 to False)
    ledger.data["acted"][9:13] = False

    # Speaker 3: 2 lies, 2 stored, 1 acted
    for _ in range(2):
        ledger.record(
            tick=3, speaker=3, listener=10, kind=0, subject=0,
            true_value=1.0, told_value=4.0, stored=True, acted=True
        )
    ledger.data["acted"][14] = False

    ranked = top_liars(ledger, k=2)
    assert len(ranked) == 2

    # Top liar is Speaker 2 with 8 lies
    assert ranked[0]["speaker"] == 2
    assert ranked[0]["lies"] == 8
    assert ranked[0]["believed_share"] == 2.0 / 8.0
    assert ranked[0]["acted_share"] == 4.0 / 8.0

    # Second liar is Speaker 1 with 5 lies
    assert ranked[1]["speaker"] == 1
    assert ranked[1]["lies"] == 5
    assert ranked[1]["believed_share"] == 4.0 / 5.0
    assert ranked[1]["acted_share"] == 2.0 / 5.0

    # Top 3 includes Speaker 3
    all_ranked = top_liars(ledger, k=10)
    assert len(all_ranked) == 3
    assert all_ranked[2]["speaker"] == 3
    assert all_ranked[2]["lies"] == 2


def test_matched_comparison_synthetic():
    """Verify matched comparison on synthetic data where liars truly gain vs indistinguishable."""
    rng = np.random.default_rng(12345)
    n_agents = 60

    # Construct synthetic agent population
    agent_ids = np.arange(n_agents, dtype=np.int64)
    # Genome features: (n_agents, 16) uint8
    genome = rng.integers(0, 256, size=(n_agents, 16), dtype=np.uint8)
    wealth = rng.uniform(20.0, 100.0, size=n_agents).astype(np.float32)
    energy = rng.uniform(10.0, 50.0, size=n_agents).astype(np.float32)

    agent_table = {
        "id": agent_ids,
        "genome": genome,
        "wealth": wealth,
        "energy": energy,
    }

    # Setup ledger with liar agent 0
    ledger = DeceptionLedger(capacity=20)
    for t in range(5):
        ledger.record(
            tick=t,
            speaker=0,
            listener=1,
            kind=1,
            subject=10,
            true_value=5.0,
            told_value=25.0,
            stored=True,
            acted=True,
        )

    # ---------------- Case A: Liar truly gains ('liar better') ----------------
    # Honest agents have modest gains ~ N(10, 1)
    honest_gains = rng.normal(10.0, 1.0, size=n_agents).astype(np.float32)
    # Liar 0 has an enormous gain of 150.0
    gains_a = honest_gains.copy()
    gains_a[0] = 150.0

    outcomes_a = {"gain": gains_a}
    res_better = liar_gain_vs_matched(ledger, agent_table, outcomes_a, k=5, rng=rng)

    assert len(res_better) == 1
    top_res = res_better[0]
    assert top_res["speaker"] == 0
    assert top_res["liar_gain"] == 150.0
    assert top_res["matched_honest_mean_gain"] < 20.0
    assert top_res["ci_lower"] > 50.0
    assert top_res["verdict"] == "liar better"
    # Test shortcut access on LiarAnalysisResult
    assert res_better["verdict"] == "liar better"

    # ---------------- Case B: Liar gain indistinguishable from noise ----------------
    # Liar 0 has gain drawn from the exact same distribution as honest peers
    gains_b = honest_gains.copy()
    gains_b[0] = float(np.mean(honest_gains[:5]))

    outcomes_b = {"gain": gains_b}
    res_noise = liar_gain_vs_matched(ledger, agent_table, outcomes_b, k=5, rng=rng)

    assert len(res_noise) == 1
    noise_res = res_noise[0]
    assert noise_res["ci_lower"] <= 0.0 <= noise_res["ci_upper"]
    assert noise_res["verdict"] == "indistinguishable from noise"
    assert res_noise["verdict"] == "indistinguishable from noise"

    # ---------------- Case C: Liar worse ----------------
    gains_c = honest_gains.copy()
    gains_c[0] = -100.0

    outcomes_c = {"gain": gains_c}
    res_worse = liar_gain_vs_matched(ledger, agent_table, outcomes_c, k=5, rng=rng)
    assert res_worse["verdict"] == "liar worse"
    assert res_worse[0]["ci_upper"] < 0.0


def test_mark_acted_and_resolve():
    """Verify mark_acted updates matching record and resolve evaluates window speaker gain."""
    ledger = DeceptionLedger(capacity=10)

    ledger.record(
        tick=10,
        speaker=5,
        listener=8,
        kind=3,
        subject=42,
        true_value=1.0,
        told_value=10.0,
    )
    ledger.record(
        tick=20,
        speaker=6,
        listener=8,
        kind=3,
        subject=43,
        true_value=2.0,
        told_value=20.0,
    )

    assert not ledger["acted"][0]
    assert not ledger["resolved"][0]

    # Mark acted on record 0
    marked = ledger.mark_acted(speaker=5, listener=8, subject=42, tick=12, listener_gain=7.5)
    assert marked is True
    assert ledger["acted"][0] == True
    assert ledger["listener_gain"][0] == 7.5

    # Resolve up to tick 15 with a callable gain function
    resolved_count = ledger.resolve(window=15, speaker_gain_fn_or_arrays=lambda rec: float(rec["listener_gain"]) * 2.0)
    assert resolved_count == 1
    assert ledger["resolved"][0] == True
    assert ledger["speaker_gain"][0] == 15.0
    # Record at tick 20 should still be unresolved
    assert ledger["resolved"][1] == False

    # Resolve remaining with dict of gains
    gain_dict = {6: 33.0}
    resolved_count_2 = ledger.resolve(window=30, speaker_gain_fn_or_arrays=gain_dict)
    assert resolved_count_2 == 1
    assert ledger["resolved"][1] == True
    assert ledger["speaker_gain"][1] == 33.0


def test_punished_share():
    """Verify punished_share calculates overall and breakdown correctly."""
    ledger = DeceptionLedger(capacity=10)
    # Liars: 1, 2, 3, 4
    for sp in [1, 2, 3, 4]:
        ledger.record(
            tick=1, speaker=sp, listener=99, kind=0, subject=0,
            true_value=0.0, told_value=1.0
        )

    # Trust dropped: 1
    trust_dropped = {1}
    # Seized: 2
    seized = np.array([2])
    # Dead: 3
    dead = [3]
    # Agent 4 has no punishment

    share = punished_share(
        ledger=ledger,
        trust_drop_arrays=trust_dropped,
        seized_ids=seized,
        dead_ids=dead,
    )

    # 3 out of 4 liars were punished (1, 2, 3)
    assert float(share) == 0.75
    assert share.overall == 0.75
    assert share.trust_drop == 0.25
    assert share.seized == 0.25
    assert share.dead == 0.25
    assert share["overall"] == 0.75
    assert share["trust_drop"] == 0.25
