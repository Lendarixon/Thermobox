"""Isolated tests for the four knowledge layers."""
import math
import numpy as np
import pytest

from thermobox.contracts import (
    alloc_agents, MEM_SETS, MEM_WAYS, K_EMPTY, K_EPISODE, K_CLASS, K_PROP,
    K_PLACE, K_TRUST, K_DANGER, K_PRICE, K_RECIPE, PROP_DIM,
)
from thermobox import knowledge as know


def subjects_in_set(kind, target=0, count=5):
    return [s for s in range(10000) if hash((s, kind)) % MEM_SETS == target][:count]


def test_lazy_decay_is_read_only_and_returns_copy():
    a = alloc_agents(1)
    slot = know.mem_write(a, 0, K_PROP, 7, [2, 10, 0], 0.8, 10)
    before = {k: v.copy() for k, v in a.items()}
    found, value, conf = know.mem_read(a, 0, K_PROP, 7, 110)
    assert found and value.dtype == np.float32 and value.shape == (3,)
    assert conf == pytest.approx(0.8 * math.exp(-0.2))
    value[:] = -99
    for key in a:
        np.testing.assert_array_equal(a[key], before[key])
    assert know.mem_read(a, 0, K_PROP, 7, 0)[2] == pytest.approx(0.8)
    assert know.mem_read(a, 0, K_PROP, 7, 110, decay=0)[2] == pytest.approx(0.8)
    assert a["m_stamp"][0, slot] == 10
    found, value, conf = know.mem_read(a, 0, K_PROP, 999, 110)
    assert not found and conf == 0 and not value.any()


def test_associativity_and_eviction_use_decayed_confidence():
    a = alloc_agents(1)
    subjects = subjects_in_set(K_TRUST)
    slots = []
    for k, subj in enumerate(subjects[:4]):
        slots.append(know.mem_write(a, 0, K_TRUST, subj, [k, 0, 0], 0.9 if k == 0 else 0.3 + k * 0.1, 0 if k == 0 else 1000))
    assert slots == list(range(MEM_WAYS))
    replacement = know.mem_write(a, 0, K_TRUST, subjects[4], [0.5, 0, 0], 0.7, 1000)
    assert replacement == slots[0]
    assert not know.mem_read(a, 0, K_TRUST, subjects[0], 1000)[0]
    for subj in subjects[1:]:
        assert know.mem_read(a, 0, K_TRUST, subj, 1000)[0]
    other = subjects_in_set(K_TRUST, target=1, count=1)[0]
    assert know.mem_write(a, 0, K_TRUST, other, [1, 0, 0], 1, 1000) == MEM_WAYS


def test_upsert_and_distinct_properties():
    a = alloc_agents(1)
    first = know.mem_write(a, 0, K_PROP, 3, [0, 2, 0], 0.5, 1)
    second = know.mem_write(a, 0, K_PROP, 3, [1, 8, 0], 0.7, 1)
    assert first != second
    assert know.mem_write(a, 0, K_PROP, 3, [0, 4, 0], 0.9, 2) == first
    np.testing.assert_array_equal(know.mem_read(a, 0, K_PROP, 3, 2)[1], [0, 4, 0])
    assert np.count_nonzero(a["m_kind"] == K_PROP) == 2


@pytest.mark.parametrize("kind,val,exact", [
    (K_PROP, [4, 10, 0], [0, 2]), (K_PLACE, [3, 10, 0], [0, 2]),
    (K_RECIPE, [9, -10, 0], [0, 2]), (K_TRUST, [0.5, 0, 0], [1, 2]),
])
def test_attention_preserves_semantics_and_is_deterministic(kind, val, exact):
    a, b = alloc_agents(1), alloc_agents(1)
    s = know.mem_write(a, 0, kind, 5, val, 0.8, 2, attn=0.4)
    t = know.mem_write(b, 0, kind, 5, val, 0.8, 2, attn=0.4)
    assert s == t and a["m_conf"][0, s] == pytest.approx(0.32)
    np.testing.assert_array_equal(a["m_val"], b["m_val"])
    np.testing.assert_array_equal(a["m_val"][0, s, exact], np.array(val)[exact])
    assert not np.array_equal(a["m_val"][0, s], val)
    assert know.mem_write(a, 0, kind, 6, val, 1, 2, attn=0) == -1
    t = know.mem_write(b, 0, kind, 6, val, 0.8, 2)
    np.testing.assert_array_equal(b["m_val"][0, t], val)


def test_attention_noise_has_specified_scale():
    a = alloc_agents(1)
    errors = []
    for tick in range(2000):
        slot = know.mem_write(a, 0, K_PROP, 1, [2, 10, 0], 1, tick, attn=0.5)
        errors.append(float(a["m_val"][0, slot, 1]) - 10)
    assert np.std(errors) == pytest.approx(1.5, rel=0.06)
    assert abs(np.mean(errors)) < 0.1


def test_compression_rehashes_and_reinforces_existing_class():
    a = alloc_agents(1)
    subj = 5
    for v in [1, 3, 5, 7]:
        know.mem_write(a, 0, K_EPISODE, subj, [v, 2*v, -v], 0.5, 10)
    assert np.count_nonzero(a["m_kind"] == K_EPISODE) == MEM_WAYS
    assert know.compress(a, 0, 10) == 1
    found, value, conf = know.mem_read(a, 0, K_CLASS, subj, 10)
    assert found and conf == pytest.approx(1 - 0.5**4)
    np.testing.assert_allclose(value, [4, 8, -4])
    assert not np.any(a["m_kind"] == K_EPISODE)
    for v in [8, 8, 8, 8]:
        know.mem_write(a, 0, K_EPISODE, subj, [v, 2*v, -v], 0.5, 10)
    assert know.compress(a, 0, 10) == 1
    _, value, new_conf = know.mem_read(a, 0, K_CLASS, subj, 10)
    assert 4 < value[0] <= 8 and new_conf > conf
    assert np.count_nonzero(a["m_kind"] == K_CLASS) == 1
    assert know.compress(a, 0, 10) == 0


def test_compress_leaves_partial_and_mixed_subject_sets_unchanged():
    a = alloc_agents(1)
    subjects = subjects_in_set(K_EPISODE)
    for k in range(4):
        know.mem_write(a, 0, K_EPISODE, subjects[k % 2], [k, 0, 0], 0.5, 1)
    before = {key: val.copy() for key, val in a.items()}
    assert know.compress(a, 0, 1) == 0
    for key in a:
        np.testing.assert_array_equal(a[key], before[key])


def test_exchange_decay_hops_provenance_and_copy():
    a = alloc_agents(3)
    a["id"][:] = [101, 202, 303]
    slot = know.mem_write(a, 0, K_PROP, 2, [1, 8, 0], 0.8, 0, hops=2)
    source = a["m_val"][0, slot].copy()
    assert know.exchange(a, 0, 1, 100, np.random.default_rng(3), 0.7, 0) == 1
    found, value, conf = know.mem_read(a, 1, K_PROP, 2, 100)
    assert found and conf == pytest.approx(0.8 * math.exp(-0.2) * 0.7 * 0.9**3)
    target = np.flatnonzero(a["m_kind"][1] == K_PROP)[0]
    assert a["m_src"][1, target] == 101 and a["m_hops"][1, target] == 3
    np.testing.assert_array_equal(value, source)
    assert know.exchange(a, 1, 2, 100, np.random.default_rng(3), 1, 0) == 1
    assert know.mem_read(a, 2, K_PROP, 2, 100)[2] == pytest.approx(conf * 0.9**4)
    assert know.exchange(a, 0, 1, 100, np.random.default_rng(3), 0, 0) == 0
    assert know.exchange(a, 0, 0, 100, np.random.default_rng(3), 1, 0) == 0


def test_exchange_lies_are_seeded_and_do_not_mutate_sender():
    def run():
        a = alloc_agents(2)
        know.mem_write(a, 0, K_PROP, 8, [3, 10, 0], 1, 0)
        know.mem_write(a, 0, K_DANGER, 9, [0.2, 0, 0], 1, 0)
        before = a["m_val"][0].copy()
        assert know.exchange(a, 0, 1, 0, np.random.default_rng(42), 1, 1) == 2
        np.testing.assert_array_equal(a["m_val"][0], before)
        assert know.mem_read(a, 1, K_PROP, 8, 0)[1][1] in (5, 15)
        assert know.mem_read(a, 1, K_DANGER, 9, 0)[1][0] == pytest.approx(0.8)
        return a
    a, b = run(), run()
    for key in a:
        np.testing.assert_array_equal(a[key], b[key])


def test_exchange_caps_at_three_prefers_missing_and_protects_stronger():
    a = alloc_agents(2)
    subjects = [subjects_in_set(K_TRUST, target=k, count=1)[0] for k in range(5)]
    for k, subj in enumerate(subjects):
        know.mem_write(a, 0, K_TRUST, subj, [0.8, 0, 0], 1 - k*0.1, 0)
    know.mem_write(a, 1, K_TRUST, subjects[0], [0.1, 0, 0], 1, 0)
    know.mem_write(a, 1, K_TRUST, subjects[1], [0.1, 0, 0], 0.1, 0)
    assert know.exchange(a, 0, 1, 0, np.random.default_rng(7), 1, 0) == 3
    for subj in subjects[2:]:
        assert know.mem_read(a, 1, K_TRUST, subj, 0)[0]
    assert know.mem_read(a, 1, K_TRUST, subjects[0], 0)[2] == 1
    assert know.mem_read(a, 1, K_TRUST, subjects[1], 0)[2] == pytest.approx(0.1)


def test_l2_learns_linear_targets_on_unseen_features():
    rng = np.random.default_rng(7)
    a = alloc_agents(1)
    true_w = rng.normal(0, 0.4, (PROP_DIM, 8))
    true_b = rng.normal(0, 0.2, PROP_DIM)
    surprise = []
    for step in range(1200):
        feat = rng.normal(size=8).astype(np.float32)
        target = true_w @ feat + true_b
        surprise.append(know.l2_update(a, 0, feat, target, 0.03, np.ones(PROP_DIM)))
    assert np.mean(surprise[-50:]) < np.mean(surprise[:50]) * 0.001
    for _ in range(30):
        feat = rng.normal(size=8).astype(np.float32)
        prediction = know.l2_predict(a, 0, feat)
        assert prediction.dtype == np.float32 and prediction.shape == (PROP_DIM,)
        np.testing.assert_allclose(prediction, true_w @ feat + true_b, atol=1e-5)


def test_l2_mask_surprise_and_caller_learning_rate():
    a = alloc_agents(2)
    feat = np.ones(8, dtype=np.float32)
    target = np.full(PROP_DIM, np.nan)
    target[0], target[1] = 3, 4
    mask = np.zeros(PROP_DIM)
    mask[:2] = 1
    assert know.l2_update(a, 0, feat, target, 0.01, mask) == pytest.approx(math.sqrt(12.5))
    know.l2_update(a, 1, feat, target, 0.02, mask)
    np.testing.assert_allclose(a["l2_w"][1], 2*a["l2_w"][0])
    assert not np.any(a["l2_w"][:, 2:]) and not np.any(a["l2_b"][:, 2:])
    before = a["l2_w"].copy()
    assert know.l2_update(a, 0, feat, np.full(PROP_DIM, np.nan), 1, np.zeros(PROP_DIM)) == 0
    np.testing.assert_array_equal(a["l2_w"], before)


def test_repository_capacity_decay_upkeep_and_support():
    repo = know.Repo(2, 0.25)
    assert repo.upkeep_cost() == 0
    assert repo.publish(K_TRUST, 1, [0.5, 0, 0], 0.9, 0, 11)
    assert repo.publish(K_TRUST, 2, [0.6, 0, 0], 0.4, 900, 12)
    assert repo.upkeep_cost() == 0.5
    assert repo.query(K_TRUST, 1, 900)[2] == pytest.approx(0.9*math.exp(-1.8))
    repo.publish(K_TRUST, 3, [0.7, 0, 0], 0.7, 900, 13)
    assert not repo.query(K_TRUST, 1, 900)[0]
    value = repo.query(K_TRUST, 2, 900)[1]
    value[:] = 99
    assert repo.query(K_TRUST, 2, 900)[1][0] == pytest.approx(0.6)
    repo.publish(K_TRUST, 2, [0.8, 0, 0], 0.8, 1000, 14)
    assert repo.entries[(K_TRUST, 2)]["contributors"] == {12, 14}
    assert repo.decay_unsupported(1901) == 1
    assert repo.query(K_TRUST, 2, 2000)[0]
    assert not repo.query(K_TRUST, 2, 2001)[0]
    assert repo.upkeep_cost() == 0
    assert not know.Repo(0, 1).publish(K_TRUST, 1, [1, 0, 0], 1, 0, 0)


def test_repository_reading_does_not_renew_support():
    repo = know.Repo(1, 0.1)
    repo.publish(K_PRICE, 3, [1, 2, 3], 1, 5, 1)
    for tick in [100, 500, 1005]:
        assert repo.query(K_PRICE, 3, tick)[0]
    assert not repo.query(K_PRICE, 3, 1006)[0]


class FakeChem:
    def properties(self, cid):
        result = np.zeros(PROP_DIM, dtype=np.float32)
        result[0] = 10 * cid
        return result


def test_belief_accuracy_uses_only_property_slots_and_selected_agents():
    a = alloc_agents(2)
    assert know.belief_accuracy(a, [0], FakeChem(), 0) == 0
    know.mem_write(a, 0, K_PROP, 1, [0, 10, 0], 1, 0)
    know.mem_write(a, 0, K_PROP, 2, [0, 10, 0], 1, 0)
    know.mem_write(a, 0, K_DANGER, 3, [999, 0, 0], 1, 0)
    know.mem_write(a, 1, K_PROP, 1, [0, -100, 0], 1, 0)
    assert know.belief_accuracy(a, [0], FakeChem(), 100) == pytest.approx(0.75)
    assert know.belief_accuracy(a, [1], FakeChem(), 100) == 0
    know.mem_write(a, 1, K_PROP, 0, [1, 0.25, 0], 1, 0)
    assert know.belief_accuracy(a, [1], FakeChem(), 100) == pytest.approx(0.375)
    assert know.belief_accuracy(a, [], FakeChem(), 0) == 0


@pytest.mark.parametrize("kwargs", [dict(attn=-0.1), dict(attn=1.1), dict(conf=np.nan)])
def test_invalid_memory_inputs(kwargs):
    a = alloc_agents(1)
    args = dict(conf=1, tick=0)
    args.update(kwargs)
    with pytest.raises(ValueError):
        know.mem_write(a, 0, K_TRUST, 1, [1, 0, 0], **args)
