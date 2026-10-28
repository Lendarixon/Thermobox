"""Comprehensive seeded tests for thermobox/knowledge.py.

Covers:
- 4-way set associativity and eviction of lowest effective confidence way
- Lazy exponential decay closed form and read-only non-mutating semantics
- Episode compression into confidence-weighted class beliefs
- Exchange hop discounting, trust scaling, and boundary conditions
- Statistical verification of lying distortion on K_PROP and K_DANGER
- L2 linear target learning, RMS surprise calculation, and lr scaling
- Repo capacity eviction, upkeep cost tracking, and unsupported decay horizon
"""
import math
import sys
import types
import numpy as np
import pytest


from thermobox.contracts import (
    alloc_agents, MEM_SLOTS, MEM_WAYS, MEM_SETS, K_EMPTY, K_EPISODE,
    K_CLASS, K_PROP, K_PLACE, K_TRUST, K_DANGER, K_PRICE, K_RECIPE,
    PROP_DIM,
)
from thermobox import knowledge as know
from thermobox.knowledge import DEFAULT_DECAY


def _subjects_for_set(kind, target_set=0, count=5):
    """Find deterministically hashed subject IDs that map to a specific cache set."""
    matches = []
    for s in range(50000):
        if hash((s, kind)) % MEM_SETS == target_set:
            matches.append(s)
            if len(matches) == count:
                break
    return matches


# ---------------------------------------------------------------------------
# 1. 4-way set associativity and eviction
# ---------------------------------------------------------------------------

def test_four_way_set_associativity_evicts_lowest_effective_conf():
    """Writing a 5th belief into a 4-way set evicts the way with the lowest decayed conf."""
    a = alloc_agents(1)
    target_set = 2
    subjects = _subjects_for_set(K_TRUST, target_set=target_set, count=5)
    base_slot = target_set * MEM_WAYS

    # Fill all 4 ways at tick 10 with ascending confidences
    confs = [0.35, 0.55, 0.75, 0.90]
    written_slots = []
    for k, subj in enumerate(subjects[:4]):
        s = know.mem_write(a, 0, K_TRUST, subj, [float(k), 0.0, 0.0], confs[k], 10)
        written_slots.append(s)

    assert sorted(written_slots) == list(range(base_slot, base_slot + MEM_WAYS))

    # At tick 100, write 5th subject. Lowest effective conf is subject 0 (0.35 * exp(-0.002*90))
    victim_slot = know.mem_write(a, 0, K_TRUST, subjects[4], [9.0, 0.0, 0.0], 0.80, 100)
    assert victim_slot == written_slots[0]

    # Subject 0 must be gone; subjects 1, 2, 3 and 4 must all be present
    found0, _, _ = know.mem_read(a, 0, K_TRUST, subjects[0], 100)
    assert not found0

    for k in range(1, 4):
        found, val, conf = know.mem_read(a, 0, K_TRUST, subjects[k], 100)
        assert found
        assert val[0] == pytest.approx(float(k))
        assert conf == pytest.approx(confs[k] * math.exp(-DEFAULT_DECAY * 90))

    found4, val4, conf4 = know.mem_read(a, 0, K_TRUST, subjects[4], 100)
    assert found4 and val4[0] == pytest.approx(9.0) and conf4 == pytest.approx(0.80)


def test_eviction_favors_newer_lower_initial_over_older_decayed_belief():
    """Eviction must evaluate conf * exp(-decay * age), not raw initial confidence."""
    a = alloc_agents(1)
    target_set = 3
    subjects = _subjects_for_set(K_PLACE, target_set=target_set, count=5)
    base_slot = target_set * MEM_WAYS

    # Slot 0 has high initial conf (0.95) but is written at tick 0
    know.mem_write(a, 0, K_PLACE, subjects[0], [-1.0, 100.0, 0.0], 0.95, 0)

    # Slots 1, 2, 3 have lower initial conf (0.60, 0.65, 0.70) but are written at tick 500
    for k in range(1, 4):
        know.mem_write(a, 0, K_PLACE, subjects[k], [-1.0, float(k), 0.0], 0.60 + 0.05 * (k - 1), 500)

    # At tick 600:
    # Slot 0 effective conf: 0.95 * exp(-0.002 * 600) = 0.95 * exp(-1.2) ~ 0.286
    # Slot 1 effective conf: 0.60 * exp(-0.002 * 100) = 0.60 * exp(-0.2) ~ 0.491
    # Slot 0 has the lowest effective conf despite starting with 0.95.
    replacement_slot = know.mem_write(a, 0, K_PLACE, subjects[4], [-1.0, 99.0, 0.0], 0.85, 600)
    assert replacement_slot == base_slot

    assert not know.mem_read(a, 0, K_PLACE, subjects[0], 600)[0]
    for k in range(1, 4):
        assert know.mem_read(a, 0, K_PLACE, subjects[k], 600)[0]
    assert know.mem_read(a, 0, K_PLACE, subjects[4], 600)[0]


def test_upsert_same_subject_and_kind_does_not_evict_other_ways():
    """Updating an existing belief in a full set must overwrite in place without evicting peers."""
    a = alloc_agents(1)
    target_set = 1
    subjects = _subjects_for_set(K_TRUST, target_set=target_set, count=4)
    base_slot = target_set * MEM_WAYS

    slots = [know.mem_write(a, 0, K_TRUST, subj, [float(i), 0.0, 0.0], 0.5 + 0.1 * i, 10)
             for i, subj in enumerate(subjects)]
    assert slots == list(range(base_slot, base_slot + MEM_WAYS))

    # Re-writing subject 1 with new value and conf should target its existing slot
    updated_slot = know.mem_write(a, 0, K_TRUST, subjects[1], [77.0, 0.0, 0.0], 0.95, 20)
    assert updated_slot == slots[1]

    # Verify all 4 subjects remain present
    for i, subj in enumerate(subjects):
        found, val, _ = know.mem_read(a, 0, K_TRUST, subj, 20)
        assert found
        expected_val = 77.0 if i == 1 else float(i)
        assert val[0] == pytest.approx(expected_val)


# ---------------------------------------------------------------------------
# 2. Lazy decay equals closed form and no global pass
# ---------------------------------------------------------------------------

def test_lazy_decay_closed_form_exact_across_multiple_future_ticks():
    """Confidence returned by mem_read must match the closed-form exponential decay."""
    a = alloc_agents(1)
    slot = know.mem_write(a, 0, K_PROP, 42, [2.0, 15.5, 0.0], 0.85, 50)
    assert a["m_stamp"][0, slot] == 50
    assert a["m_conf"][0, slot] == pytest.approx(0.85)

    for query_tick in [50, 75, 150, 300, 1000]:
        found, val, conf = know.mem_read(a, 0, K_PROP, 42, query_tick)
        assert found
        np.testing.assert_array_equal(val, [2.0, 15.5, 0.0])
        dt = max(0, query_tick - 50)
        expected_conf = 0.85 * math.exp(-DEFAULT_DECAY * dt)
        assert conf == pytest.approx(expected_conf, rel=1e-6)

    # Custom decay rate
    _, _, custom_conf = know.mem_read(a, 0, K_PROP, 42, 150, decay=0.01)
    assert custom_conf == pytest.approx(0.85 * math.exp(-0.01 * 100), rel=1e-6)


def test_lazy_decay_does_not_mutate_memory_arrays():
    """mem_read must be strictly read-only and never perform an in-place decay pass."""
    a = alloc_agents(2)
    know.mem_write(a, 0, K_TRUST, 10, [0.5, 0.0, 0.0], 0.9, 100)
    know.mem_write(a, 0, K_DANGER, 20, [0.8, 0.0, 0.0], 0.7, 120)

    snapshots = {k: a[k].copy() for k in a}

    # Execute reads across distant ticks
    for tick in [120, 500, 5000, 20000]:
        know.mem_read(a, 0, K_TRUST, 10, tick)
        know.mem_read(a, 0, K_DANGER, 20, tick)
        know.mem_read(a, 0, K_PRICE, 999, tick)

    # Agent arrays must be bitwise identical to the snapshot
    for k in a:
        np.testing.assert_array_equal(a[k], snapshots[k])


# ---------------------------------------------------------------------------
# 3. Compress merges episodes into class slot
# ---------------------------------------------------------------------------

def test_compress_merges_full_homogeneous_episode_set():
    """Full set of homogeneous episodes merges into confidence-weighted mean class."""
    a = alloc_agents(1)
    target_set = 0
    subj = _subjects_for_set(K_EPISODE, target_set=target_set, count=1)[0]

    values = [
        [1.0, 10.0, -2.0],
        [2.0, 14.0, -1.0],
        [3.0, 18.0, 0.0],
        [4.0, 22.0, 1.0],
    ]
    confs = [0.5, 0.6, 0.7, 0.8]
    stamps = [10, 20, 30, 40]
    for v, c, t in zip(values, confs, stamps):
        know.mem_write(a, 0, K_EPISODE, subj, v, c, t)

    assert np.count_nonzero(a["m_kind"][0] == K_EPISODE) == MEM_WAYS

    query_tick = 50
    weights = [c * math.exp(-DEFAULT_DECAY * (query_tick - t)) for c, t in zip(confs, stamps)]
    expected_mean = np.average(values, axis=0, weights=weights)
    expected_conf = 1.0 - math.prod(1.0 - w for w in weights)

    merged_count = know.compress(a, 0, query_tick)
    assert merged_count == 1

    # Episode slots must be empty
    assert np.count_nonzero(a["m_kind"][0] == K_EPISODE) == 0

    # K_CLASS slot must be readable and match expectations
    found, cls_val, cls_conf = know.mem_read(a, 0, K_CLASS, subj, query_tick)
    assert found
    np.testing.assert_allclose(cls_val, expected_mean, rtol=1e-5)
    assert cls_conf == pytest.approx(expected_conf, rel=1e-5)


def test_compress_combines_with_preexisting_class_belief():
    """Compression of new episodes incorporates existing K_CLASS confidence and values."""
    a = alloc_agents(1)
    target_set = 2
    subj = _subjects_for_set(K_EPISODE, target_set=target_set, count=1)[0]

    # Pre-existing class belief
    know.mem_write(a, 0, K_CLASS, subj, [100.0, 100.0, 100.0], 0.6, 0)

    # 4 new episodes at tick 100
    for _ in range(4):
        know.mem_write(a, 0, K_EPISODE, subj, [10.0, 10.0, 10.0], 0.5, 100)

    tick = 100
    w_existing = 0.6 * math.exp(-DEFAULT_DECAY * 100)
    w_episodes = [0.5] * 4
    all_weights = [0.5, 0.5, 0.5, 0.5, w_existing]
    expected_conf = 1.0 - (1.0 - w_existing) * ((1.0 - 0.5) ** 4)
    expected_mean = np.average([[10, 10, 10]] * 4 + [[100, 100, 100]], axis=0, weights=all_weights)

    assert know.compress(a, 0, tick) == 1
    found, cls_val, cls_conf = know.mem_read(a, 0, K_CLASS, subj, tick)
    assert found
    assert cls_conf == pytest.approx(expected_conf, rel=1e-5)
    np.testing.assert_allclose(cls_val, expected_mean, rtol=1e-5)


def test_compress_ignores_incomplete_or_mixed_sets():
    """Compress must return 0 and not modify sets that are incomplete or have mixed subjects."""
    a = alloc_agents(1)
    target_set = 4
    subjects = _subjects_for_set(K_EPISODE, target_set=target_set, count=2)

    # 3 episodes only (slot 4 remains K_EMPTY)
    for k in range(3):
        know.mem_write(a, 0, K_EPISODE, subjects[0], [float(k), 0, 0], 0.5, 10)

    before = {k: a[k].copy() for k in a}
    assert know.compress(a, 0, 10) == 0
    for k in a:
        np.testing.assert_array_equal(a[k], before[k])

    # Fill 4th slot with a different subject in the same set
    know.mem_write(a, 0, K_EPISODE, subjects[1], [9.0, 0, 0], 0.5, 10)
    assert know.compress(a, 0, 10) == 0
    assert np.count_nonzero(a["m_kind"][0] == K_EPISODE) == 4


# ---------------------------------------------------------------------------
# 4. Exchange discount per hop and trust
# ---------------------------------------------------------------------------

def test_exchange_discount_per_hop_and_trust_chain():
    """Multi-hop exchange discounts confidence by trust * 0.9^(hops+1) and increments hops."""
    a = alloc_agents(3)
    a["id"][:] = [1001, 2002, 3003]

    # Agent 0 creates a fresh observation at tick 0 (hops=0)
    slot0 = know.mem_write(a, 0, K_PROP, 5, [1.0, 25.0, 0.0], 1.0, 0, hops=0)
    assert a["m_hops"][0, slot0] == 0

    # Transfer A0 -> A1 at tick 50 with trust = 0.8
    # Discount: trust * 0.9^(0 + 1) = 0.8 * 0.9 = 0.72
    # Sender effective conf at tick 50: 1.0 * exp(-0.002 * 50) = exp(-0.1)
    rng = np.random.default_rng(101)
    exchanged = know.exchange(a, 0, 1, 50, rng, trust_ij=0.8, lie_prob_i=0.0)
    assert exchanged == 1

    found1, val1, conf1 = know.mem_read(a, 1, K_PROP, 5, 50)
    assert found1
    expected_conf1 = math.exp(-0.1) * 0.8 * 0.9
    assert conf1 == pytest.approx(expected_conf1, rel=1e-5)

    slot1 = np.flatnonzero(a["m_kind"][1] == K_PROP)[0]
    assert a["m_hops"][1, slot1] == 1
    assert a["m_src"][1, slot1] == 1001

    # Transfer A1 -> A2 at tick 100 with trust = 0.6
    # A1 decayed effective conf at tick 100: conf1 * exp(-0.002 * 50) = conf1 * exp(-0.1)
    # Discount: trust * 0.9^(1 + 1) = 0.6 * 0.81 = 0.486
    exchanged2 = know.exchange(a, 1, 2, 100, rng, trust_ij=0.6, lie_prob_i=0.0)
    assert exchanged2 == 1

    found2, val2, conf2 = know.mem_read(a, 2, K_PROP, 5, 100)
    assert found2
    expected_conf2 = (expected_conf1 * math.exp(-0.1)) * 0.6 * (0.9 ** 2)
    assert conf2 == pytest.approx(expected_conf2, rel=1e-5)

    slot2 = np.flatnonzero(a["m_kind"][2] == K_PROP)[0]
    assert a["m_hops"][2, slot2] == 2
    assert a["m_src"][2, slot2] == 2002


def test_exchange_zero_trust_and_self_exchange_noop():
    """Exchange with 0 trust or between same agent ID must return 0 and make no writes."""
    a = alloc_agents(2)
    a["id"][:] = [55, 66]
    know.mem_write(a, 0, K_TRUST, 1, [0.9, 0, 0], 0.8, 0)

    rng = np.random.default_rng(202)
    # Self-exchange
    assert know.exchange(a, 0, 0, 10, rng, 1.0, 0.0) == 0
    # Zero trust exchange
    assert know.exchange(a, 0, 1, 10, rng, 0.0, 0.0) == 0

    assert not np.any(a["m_kind"][1] != K_EMPTY)


# ---------------------------------------------------------------------------
# 5. Lying distorts values statistically with given probability
# ---------------------------------------------------------------------------

def test_lying_distorts_k_prop_with_specified_probability_statistically():
    """Lying on K_PROP alters value[1] by 0.5x or 1.5x with binomial frequency lie_prob."""
    n_trials = 1200
    lie_prob = 0.40
    rng = np.random.default_rng(42)

    lies = 0
    halves = 0
    one_and_halves = 0

    for _ in range(n_trials):
        a = alloc_agents(2)
        a["id"][:] = [1, 2]
        # value[0]=3 (property index), value[1]=20.0
        know.mem_write(a, 0, K_PROP, 10, [3.0, 20.0, 0.0], 1.0, 0)
        know.exchange(a, 0, 1, 0, rng, trust_ij=1.0, lie_prob_i=lie_prob)

        found, val, _ = know.mem_read(a, 1, K_PROP, 10, 0)
        assert found
        assert val[0] == 3.0  # Property index must never be corrupted

        v1 = val[1]
        if abs(v1 - 20.0) > 1e-3:
            lies += 1
            if abs(v1 - 10.0) < 1e-3:
                halves += 1
            elif abs(v1 - 30.0) < 1e-3:
                one_and_halves += 1
            else:
                pytest.fail(f"Unexpected distorted value: {v1}")

    # Standard error for n_trials=1200, p=0.4 is sqrt(0.4*0.6/1200) ~ 0.0141
    # 4 standard deviations is ~0.056 -> interval [0.344, 0.456]
    observed_p = lies / n_trials
    assert abs(observed_p - lie_prob) < 0.05

    # Check roughly equal split between 0.5x and 1.5x lies
    assert halves > 0 and one_and_halves > 0
    assert abs((halves / lies) - 0.5) < 0.10


def test_lying_distorts_k_danger_by_inversion_statistically():
    """Lying on K_DANGER inverts value[0] to 1.0 - value[0] with frequency lie_prob."""
    n_trials = 1000
    lie_prob = 0.65
    rng = np.random.default_rng(999)

    inverted_count = 0
    for _ in range(n_trials):
        a = alloc_agents(2)
        a["id"][:] = [10, 20]
        initial_danger = 0.25
        know.mem_write(a, 0, K_DANGER, 7, [initial_danger, 0.0, 0.0], 1.0, 0)
        know.exchange(a, 0, 1, 0, rng, trust_ij=1.0, lie_prob_i=lie_prob)

        found, val, _ = know.mem_read(a, 1, K_DANGER, 7, 0)
        assert found
        if abs(val[0] - 0.75) < 1e-4:
            inverted_count += 1
        else:
            assert abs(val[0] - 0.25) < 1e-4

    # SE = sqrt(0.65*0.35/1000) ~ 0.0151; 4 sigma ~ 0.06
    observed_p = inverted_count / n_trials
    assert abs(observed_p - lie_prob) < 0.055


# ---------------------------------------------------------------------------
# 6. L2 learns linear target and lr scales with surprise
# ---------------------------------------------------------------------------

def test_l2_learns_linear_target_on_unseen_features():
    """L2 SGD must converge to the true linear mapping on held-out test features."""
    rng = np.random.default_rng(1337)
    a = alloc_agents(1)

    true_w = rng.normal(0, 0.5, (PROP_DIM, 8)).astype(np.float32)
    true_b = rng.normal(0, 0.2, PROP_DIM).astype(np.float32)

    # Train for 900 steps
    mask = np.ones(PROP_DIM, dtype=np.float32)
    for _ in range(900):
        feat = rng.normal(size=8).astype(np.float32)
        target = true_w @ feat + true_b
        know.l2_update(a, 0, feat, target, lr=0.035, mask=mask)

    # Test on 40 unseen random samples
    errors = []
    for _ in range(40):
        test_feat = rng.normal(size=8).astype(np.float32)
        pred = know.l2_predict(a, 0, test_feat)
        expected = true_w @ test_feat + true_b
        errors.append(np.mean((pred - expected) ** 2))

    assert np.mean(errors) < 1e-5


def test_l2_surprise_rms_and_learning_rate_scaling():
    """RMS surprise scales with error, and parameter updates scale linearly with lr."""
    a = alloc_agents(3)
    feat = np.array([1, -1, 0.5, 0.5, -0.5, 2, -2, 1], dtype=np.float32)
    target = np.zeros(PROP_DIM, dtype=np.float32)
    target[0], target[1] = 6.0, 8.0

    mask = np.zeros(PROP_DIM, dtype=np.float32)
    mask[:2] = 1.0

    # Theoretical surprise: sqrt((6^2 + 8^2) / 2) = sqrt(50) ~ 7.0710678
    surprise1 = know.l2_update(a, 0, feat, target, lr=0.01, mask=mask)
    assert surprise1 == pytest.approx(math.sqrt(50.0), rel=1e-5)

    # Double the target values: surprise should exactly double
    target_double = target * 2.0
    surprise2 = know.l2_update(a, 1, feat, target_double, lr=0.01, mask=mask)
    assert surprise2 == pytest.approx(surprise1 * 2.0, rel=1e-5)

    # Agent 2 updated with 3x higher learning rate on identical error
    know.l2_update(a, 2, feat, target, lr=0.03, mask=mask)
    np.testing.assert_allclose(a["l2_w"][2], 3.0 * a["l2_w"][0], rtol=1e-5)
    np.testing.assert_allclose(a["l2_b"][2], 3.0 * a["l2_b"][0], rtol=1e-5)

    # Zero mask produces 0 surprise and 0 update
    w_before = a["l2_w"][0].copy()
    zero_surprise = know.l2_update(a, 0, feat, target, lr=0.05, mask=np.zeros(PROP_DIM))
    assert zero_surprise == 0.0
    np.testing.assert_array_equal(a["l2_w"][0], w_before)


# ---------------------------------------------------------------------------
# 7. Repo upkeep and decay_unsupported
# ---------------------------------------------------------------------------

def test_repo_upkeep_cost_and_capacity_eviction():
    """Repo upkeep cost tracks active entries, and capacity evicts lowest effective conf."""
    repo = know.Repo(capacity=3, upkeep=0.75)
    assert repo.upkeep_cost() == 0.0

    assert repo.publish(K_TRUST, 1, [1.0, 0, 0], 0.90, 0, contributor=101)
    assert repo.publish(K_TRUST, 2, [2.0, 0, 0], 0.40, 0, contributor=102)
    assert repo.publish(K_TRUST, 3, [3.0, 0, 0], 0.70, 0, contributor=103)

    assert repo.upkeep_cost() == pytest.approx(3 * 0.75)

    # At tick 200: all entries have decayed equally. Lowest is subject 2 (0.40)
    # Publishing subject 4 must evict subject 2
    assert repo.publish(K_TRUST, 4, [4.0, 0, 0], 0.85, 200, contributor=104)
    assert repo.upkeep_cost() == pytest.approx(3 * 0.75)

    assert not repo.query(K_TRUST, 2, 200)[0]
    assert repo.query(K_TRUST, 1, 200)[0]
    assert repo.query(K_TRUST, 3, 200)[0]
    assert repo.query(K_TRUST, 4, 200)[0]


def test_repo_decay_unsupported_horizon_boundary():
    """Entries expire strictly when tick - publication_tick > horizon."""
    repo = know.Repo(capacity=5, upkeep=1.5)
    repo.horizon = 500  # Custom horizon for test clarity

    repo.publish(K_PRICE, 10, [10.0, 0, 0], 1.0, tick=100, contributor=1)
    repo.publish(K_PRICE, 20, [20.0, 0, 0], 1.0, tick=200, contributor=2)
    assert repo.upkeep_cost() == pytest.approx(3.0)

    # At tick 600: tick - 100 = 500 <= horizon -> entry 10 is NOT expired
    assert repo.decay_unsupported(600) == 0
    assert repo.query(K_PRICE, 10, 600)[0]

    # At tick 601: tick - 100 = 501 > horizon -> entry 10 expires
    expired_count = repo.decay_unsupported(601)
    assert expired_count == 1
    assert not repo.query(K_PRICE, 10, 601)[0]
    assert repo.query(K_PRICE, 20, 601)[0]
    assert repo.upkeep_cost() == pytest.approx(1.5)

    # At tick 701: entry 20 expires
    assert repo.decay_unsupported(701) == 1
    assert repo.upkeep_cost() == 0.0
