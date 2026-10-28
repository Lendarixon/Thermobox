"""Tests for thermobox/programs/memes.py (Card V7)."""
from __future__ import annotations

import numpy as np
import pytest

from thermobox.programs.memes import (
    OPS,
    SENSOR_OPS,
    motif_hash,
    extract_motifs,
    program_contains_motif,
    belief_override,
    delusion_index,
    transmit,
    TransmitResult,
    MotifRecord,
    MotifLedger,
    classify,
    classify_motif,
    ritual_candidates,
    is_ritual_candidate,
    has_sensor_dependent_branch,
    correlation,
    share_of_prevalent_motifs_with_negative_payoff,
    share_prevalent_negative_payoff,
    conformity_driven_fixation_time,
)


def _make_dummy_program(n: int, max_len: int = 16, default_op: int = 6) -> np.ndarray:
    """Helper to construct dummy programs array [N, max_len, 4]."""
    progs = np.zeros((n, max_len, 4), dtype=np.int16)
    for i in range(n):
        for j in range(8):
            progs[i, j] = [default_op, j % 8, (j + 1) % 8, 0]
    return progs


def test_belief_override_low_and_high_confidence():
    """
    Card V7: belief_override: low confidence leaves senses unchanged, high confidence overrides.
    """
    sensed = 100.0
    belief_val = 10.0
    gain = 12.0

    # Low confidence (conf = 0.05 < 0.5): should remain close to sensed
    seen_low = belief_override(sensed, belief_val, belief_conf=0.05, gain=gain)
    assert abs(seen_low - sensed) < 1.0
    d_low = delusion_index(sensed, seen_low)
    assert d_low < 1.0

    # High confidence (conf = 0.95 > 0.5): should be overridden by belief
    seen_high = belief_override(sensed, belief_val, belief_conf=0.95, gain=gain)
    assert abs(seen_high - belief_val) < 1.0
    d_high = delusion_index(sensed, seen_high)
    assert d_high > 80.0

    # Vectorised belief override
    s_arr = np.array([100.0, 100.0])
    b_arr = np.array([0.0, 0.0])
    c_arr = np.array([0.01, 0.99])
    seen_arr = belief_override(s_arr, b_arr, c_arr, gain=15.0)
    assert isinstance(seen_arr, np.ndarray)
    assert abs(seen_arr[0] - 100.0) < 1.0
    assert abs(seen_arr[1] - 0.0) < 1.0


def test_delusion_index():
    """Card V7: expose delusion_index(sensed, seen)."""
    # Scalar
    assert delusion_index(10.0, 10.0) == 0.0
    assert delusion_index(10.0, 15.0) == 5.0
    assert delusion_index(20.0, 5.0) == 15.0

    # Vector
    s = np.array([10.0, 20.0, 30.0])
    v = np.array([12.0, 15.0, 30.0])
    d = delusion_index(s, v)
    np.testing.assert_allclose(d, [2.0, 5.0, 0.0])


def test_maladaptive_meme_spreads_under_prestige():
    """
    Card V7: a costly but highly prestigious motif spreads under strong prestige bias
    and is classified maladaptive-but-spreading.
    """
    n_agents = 50
    max_len = 16
    programs = _make_dummy_program(n_agents, max_len=max_len)
    lengths = np.full(n_agents, 8, dtype=np.int32)

    # Costly motif M* (e.g., HEAT + EMIT + REST)
    costly_motif = np.array([
        [OPS["HEAT"], 0, 1, 0],
        [OPS["EMIT"], 2, 0, 0],
        [OPS["REST"], 0, 0, 0],
    ], dtype=np.int16)
    m_hash = motif_hash(costly_motif)

    # Seed 3 prestigious donors (agents 0, 1, 2)
    n_donors = 3
    for d in range(n_donors):
        programs[d, :3] = costly_motif

    # Prestige: donors have prestige 10.0, others have 0.1
    prestige = np.full(n_agents, 0.1, dtype=np.float64)
    prestige[:n_donors] = 10.0

    # Energy: carriers have lower energy (costly meme) than non-carriers
    energies = np.full(n_agents, 50.0, dtype=np.float64)
    energies[:n_donors] = 15.0  # carriers pay severe energetic cost

    ledger = MotifLedger()
    # Step 0: record baseline
    ledger.record_step(programs, lengths, energies)
    initial_prev = ledger.motifs[m_hash].current_prevalence
    assert initial_prev == pytest.approx(n_donors / n_agents)

    # Transmission with strong prestige bias (conformity exponent a = 2.5) and high fidelity (1.0)
    receivers = np.arange(n_donors, n_agents)
    donors = np.arange(n_agents)
    res = transmit(
        programs=programs,
        lengths=lengths,
        donors=donors,
        receivers=receivers,
        prestige=prestige,
        conformity=2.5,
        fidelity=1.0,
        rng=42,
    )

    # Update energies: newly infected carriers also pay the energetic cost
    for i in range(n_agents):
        if program_contains_motif(programs[i], lengths[i], costly_motif):
            energies[i] = 15.0

    # Step 1: record after transmission
    ledger.record_step(programs, lengths, energies, transmissions=res.transfers)

    rec = ledger.motifs[m_hash]
    # Prevalence should have grown significantly
    assert rec.current_prevalence > initial_prev
    assert rec.prevalence_growth > 0.0
    # Payoff difference must be negative
    assert rec.payoff_diff < 0.0

    # Classification check: MUST be classified 'maladaptive-but-spreading'
    classification = classify(ledger, m_hash)
    assert classification == "maladaptive-but-spreading"

    all_classes = classify(ledger)
    assert all_classes[m_hash] == "maladaptive-but-spreading"


def test_costly_meme_fails_under_zero_prestige():
    """
    Card V7: the same motif does not persist / spread when prestige bias is zero.
    """
    n_agents = 50
    max_len = 16
    programs = _make_dummy_program(n_agents, max_len=max_len)
    lengths = np.full(n_agents, 8, dtype=np.int32)

    costly_motif = np.array([
        [OPS["HEAT"], 0, 1, 0],
        [OPS["EMIT"], 2, 0, 0],
        [OPS["REST"], 0, 0, 0],
    ], dtype=np.int16)
    m_hash = motif_hash(costly_motif)

    n_donors = 3
    for d in range(n_donors):
        programs[d, :3] = costly_motif

    # Even with high prestige nominal numbers, zero prestige bias means exponent a = 0.0
    prestige = np.full(n_agents, 0.1, dtype=np.float64)
    prestige[:n_donors] = 10.0

    energies = np.full(n_agents, 50.0, dtype=np.float64)
    energies[:n_donors] = 15.0

    receivers = np.arange(n_donors, n_agents)
    donors = np.arange(n_agents)

    # Transmit with conformity = 0.0 (no prestige bias)
    transmit(
        programs=programs,
        lengths=lengths,
        donors=donors,
        receivers=receivers,
        prestige=prestige,
        conformity=0.0,
        fidelity=1.0,
        rng=42,
    )

    # Count how many agents carry costly_motif
    carriers_count = sum(
        1 for i in range(n_agents) if program_contains_motif(programs[i], lengths[i], costly_motif)
    )
    # Under zero prestige bias, the costly motif does not dominate the population (remains small)
    prevalence = carriers_count / n_agents
    assert prevalence < 0.30


def test_determinism():
    """Card V7: determinism with seeded RNG."""
    n_agents = 20
    max_len = 16

    p1 = _make_dummy_program(n_agents, max_len=max_len)
    l1 = np.full(n_agents, 8, dtype=np.int32)
    prest = np.linspace(0.1, 5.0, n_agents)

    p2 = p1.copy()
    l2 = l1.copy()

    res1 = transmit(p1, l1, None, None, prest, conformity=1.5, fidelity=0.9, rng=999)
    res2 = transmit(p2, l2, None, None, prest, conformity=1.5, fidelity=0.9, rng=999)

    np.testing.assert_array_equal(res1.programs, res2.programs)
    np.testing.assert_array_equal(res1.lengths, res2.lengths)
    np.testing.assert_allclose(res1.costs, res2.costs)
    assert res1.transfers == res2.transfers


def test_motif_ledger_classifications():
    """Tests all four classifications: adaptive, neutral, maladaptive-but-spreading, parasitic."""
    ledger = MotifLedger()

    # 1. Adaptive: positive payoff difference
    ledger.record_motif(motif_hash=101, carriers=[0, 1, 2], payoff_diff=12.5, prevalence=0.3)
    assert classify(ledger, 101) == "adaptive"

    # 2. Neutral: payoff diff near zero
    ledger.record_motif(motif_hash=102, carriers=[0, 1], payoff_diff=0.0, prevalence=0.2)
    assert classify(ledger, 102) == "neutral"

    # 3. Maladaptive-but-spreading: prevalence rising and negative payoff
    ledger.record_motif(motif_hash=103, carriers=[0], payoff_diff=-8.0, prevalence=0.1)
    # second step with higher prevalence
    ledger.record_motif(motif_hash=103, carriers=[0, 1, 2, 3], payoff_diff=-7.5, prevalence=0.4)
    assert classify(ledger, 103) == "maladaptive-but-spreading"

    # 4. Parasitic: spreading with transmission count / turnover and net energy cost, but flat prevalence
    ledger.record_motif(
        motif_hash=104,
        carriers=[0, 1, 2],
        payoff_diff=-5.0,
        transmission_count=10,
        prevalence=0.3,
        mean_cost=2.0,
    )
    # second step with same prevalence (not rising)
    ledger.record_motif(
        motif_hash=104,
        carriers=[0, 1, 2],
        payoff_diff=-5.0,
        transmission_count=15,
        prevalence=0.3,
        mean_cost=2.0,
    )
    assert classify(ledger, 104) == "parasitic"


def test_ritual_candidates():
    """
    Card V7: ritual_candidates = motifs with no sensor-dependent branches and no energy gain
    that are frequent.
    """
    # Motif A: fixed actions, no sensor ops, no branches -> valid ritual candidate
    motif_ritual = np.array([
        [OPS["ADD"], 0, 1, 0],
        [OPS["EMIT"], 0, 0, 0],
        [OPS["REST"], 0, 0, 0],
    ], dtype=np.int16)
    h_ritual = motif_hash(motif_ritual)

    # Motif B: sensor-dependent branch (SENSE_SELF into r[0], then JZ r[0]) -> NOT a ritual
    motif_sensor_branch = np.array([
        [OPS["SENSE_SELF"], 0, 0, 0],
        [OPS["JZ"], 0, 0, 5],
        [OPS["MOVE"], 1, 0, 0],
    ], dtype=np.int16)
    h_sensor_branch = motif_hash(motif_sensor_branch)
    assert has_sensor_dependent_branch(motif_sensor_branch) is True

    # Motif C: fixed action, but gives positive energy gain -> NOT a ritual
    motif_useful = np.array([
        [OPS["EAT"], 0, 0, 0],
        [OPS["REST"], 0, 0, 0],
    ], dtype=np.int16)
    h_useful = motif_hash(motif_useful)

    ledger = MotifLedger()
    ledger.record_motif(h_ritual, carriers=[0, 1, 2], payoff_diff=0.0, prevalence=0.4, motif=motif_ritual)
    ledger.record_motif(h_sensor_branch, carriers=[0, 1], payoff_diff=0.0, prevalence=0.3, motif=motif_sensor_branch)
    ledger.record_motif(h_useful, carriers=[0, 1, 2, 3], payoff_diff=15.0, prevalence=0.5, motif=motif_useful)

    # Low prevalence candidate
    motif_rare = np.array([[OPS["NOP"], 0, 0, 0], [OPS["REST"], 0, 0, 0]], dtype=np.int16)
    h_rare = motif_hash(motif_rare)
    ledger.record_motif(h_rare, carriers=[0], payoff_diff=0.0, prevalence=0.01, motif=motif_rare)

    candidates = ritual_candidates(ledger, min_prevalence=0.10)
    assert h_ritual in candidates
    assert h_sensor_branch not in candidates
    assert h_useful not in candidates
    assert h_rare not in candidates


def test_metrics():
    """Card V7: correlation(prevalence growth, payoff), share of prevalent motifs with negative payoff, conformity-driven fixation time."""
    # 1. Correlation
    growths = np.array([0.1, 0.2, -0.05, 0.15])
    payoffs = np.array([10.0, 20.0, -5.0, 15.0])
    r = correlation(growths, payoffs)
    assert r > 0.95

    growths_neg = np.array([0.2, 0.4, 0.6])
    payoffs_neg = np.array([-2.0, -4.0, -6.0])
    r_neg = correlation(growths_neg, payoffs_neg)
    assert r_neg < -0.95

    # 2. Share of prevalent motifs with negative payoff
    ledger = MotifLedger()
    # 2 prevalent with negative payoff
    ledger.record_motif(1, carriers=[0], payoff_diff=-5.0, prevalence=0.2)
    ledger.record_motif(2, carriers=[0], payoff_diff=-2.0, prevalence=0.3)
    # 1 prevalent with positive payoff
    ledger.record_motif(3, carriers=[0], payoff_diff=10.0, prevalence=0.4)
    # 1 rare with negative payoff (prevalence < 0.1)
    ledger.record_motif(4, carriers=[0], payoff_diff=-10.0, prevalence=0.02)

    share = share_of_prevalent_motifs_with_negative_payoff(ledger, min_prevalence=0.1)
    # 2 out of 3 prevalent motifs have negative payoff
    assert share == pytest.approx(2.0 / 3.0)
    assert share_prevalent_negative_payoff(ledger, min_prevalence=0.1) == pytest.approx(2.0 / 3.0)

    # 3. Conformity-driven fixation time
    # Mode A: from history array
    history = [0.1, 0.2, 0.5, 0.85, 0.96, 1.0]
    t_fix = conformity_driven_fixation_time(history, init_prevalence_or_threshold=0.95)
    assert t_fix == 4

    # Mode B: simulation mode
    t_sim = conformity_driven_fixation_time(
        history_or_n_agents=50,
        init_prevalence_or_threshold=0.7,
        conformity=2.0,
        rng=42,
        max_steps=50,
        fixation_threshold=0.95,
    )
    assert t_sim is not None
    assert 0 <= t_sim <= 50


def test_transmit_fidelity_mutation():
    """Card V7: fidelity parameter controls point mutation copy errors."""
    n_agents = 10
    programs = _make_dummy_program(n_agents, max_len=16)
    lengths = np.full(n_agents, 8, dtype=np.int32)
    prest = np.ones(n_agents)

    # Perfect fidelity (1.0) -> exact copy of donor's motif
    donor_motif = np.array([[OPS["HEAT"], 1, 2, 3], [OPS["COMBINE"], 4, 5, 6]], dtype=np.int16)
    programs[0, :2] = donor_motif
    lengths[0] = 2  # Donor only has this single length-2 motif

    res_perf = transmit(
        programs.copy(),
        lengths.copy(),
        donors=[0],
        receivers=[1],
        prestige=prest,
        conformity=1.0,
        fidelity=1.0,
        rng=42,
    )
    assert program_contains_motif(res_perf.programs[1], res_perf.lengths[1], donor_motif)
    assert res_perf.transfers[0]["motif_hash"] == res_perf.transfers[0]["original_hash"]

    # Low fidelity (0.0) -> mutation occurs with high probability
    res_mut = transmit(
        programs.copy(),
        lengths.copy(),
        donors=[0],
        receivers=[1],
        prestige=prest,
        conformity=1.0,
        fidelity=0.0,
        rng=42,
    )
    assert len(res_mut.transfers) == 1
    # Costs charged
    assert res_mut.costs[1] > 0.0


def test_transmit_edge_cases_and_bounds():
    """Verify edge cases: boolean masks, replacement vs insertion, length capping at max_len."""
    n_agents = 5
    max_len = 8
    programs = _make_dummy_program(n_agents, max_len=max_len)
    lengths = np.full(n_agents, 7, dtype=np.int32)
    prestige = np.array([1.0, 2.0, 3.0, 4.0, 5.0])

    # Empty donors -> no transfer, costs zero
    res_empty = transmit(
        programs.copy(),
        lengths.copy(),
        donors=[],
        receivers=[0, 1],
        prestige=prestige,
        conformity=1.0,
        fidelity=1.0,
    )
    assert len(res_empty.transfers) == 0
    assert np.all(res_empty.costs == 0.0)

    # Boolean masks for donors and receivers
    d_mask = np.array([True, False, False, False, False])
    r_mask = np.array([False, True, True, False, False])
    res_mask = transmit(
        programs.copy(),
        lengths.copy(),
        donors=d_mask,
        receivers=r_mask,
        prestige=prestige,
        conformity=1.0,
        fidelity=1.0,
        replace=False,  # Force insert
        rng=10,
    )
    assert len(res_mask.transfers) == 2
    # Verify length was capped at max_len (8)
    assert np.all(res_mask.lengths <= max_len)

    # Force replace
    res_rep = transmit(
        programs.copy(),
        lengths.copy(),
        donors=d_mask,
        receivers=r_mask,
        prestige=prestige,
        conformity=1.0,
        fidelity=1.0,
        replace=True,  # Force replace
        rng=10,
    )
    assert len(res_rep.transfers) == 2
    assert np.all(res_rep.lengths <= max_len)


def test_ledger_edge_cases_and_methods():
    """Tests ledger with 100% prevalence, direct correlation on ledger, and empty conditions."""
    n_agents = 4
    programs = np.zeros((n_agents, 8, 4), dtype=np.int16)
    # Give all agents the exact same 2 instructions
    for i in range(n_agents):
        programs[i, 0] = [OPS["MOVE"], 1, 0, 0]
        programs[i, 1] = [OPS["REST"], 0, 0, 0]
    lengths = np.full(n_agents, 2, dtype=np.int32)
    energies = np.array([10.0, 20.0, 30.0, 40.0])

    ledger = MotifLedger()
    ledger.record_step(programs, lengths, energies)

    # All agents carry this motif -> prevalence 1.0, payoff diff 0.0
    m_arr = np.array([[OPS["MOVE"], 1, 0, 0], [OPS["REST"], 0, 0, 0]], dtype=np.int16)
    h = motif_hash(m_arr)
    assert h in ledger.motifs
    assert ledger.motifs[h].current_prevalence == 1.0
    assert ledger.motifs[h].payoff_diff == 0.0

    # Test correlation on ledger directly
    corr_val = correlation(ledger)
    assert isinstance(corr_val, float)

    # Fixation time when trait never fixates
    t_none = conformity_driven_fixation_time([0.1, 0.2, 0.3], init_prevalence_or_threshold=0.9)
    assert t_none is None

