"""Tests for deterministic per-agent perception noise in MatterLayer.get_believed_properties."""
from __future__ import annotations

import numpy as np

from thermobox.contracts import PROP_DIM, WorldConfig
from thermobox.sim import Sim
from thermobox.world_matter import MatterLayer, _perception_noise_batch


def _make_sim(seed: int = 123) -> tuple[Sim, MatterLayer]:
    cfg = WorldConfig(n_agents=20, width=16, height=16, max_agents=50, seed=seed)
    sim = Sim(cfg)
    layer = MatterLayer(sim)
    return sim, layer


def test_deterministic_across_two_runs_same_seed():
    """Two independent runs with the same seed produce identical believed properties."""
    sim1, layer1 = _make_sim(seed=77)
    sim2, layer2 = _make_sim(seed=77)

    cids = [0, 1, 2, 3, 4]
    for i in range(5):
        for cid in cids:
            p1 = layer1.get_believed_properties(i, cid)
            p2 = layer2.get_believed_properties(i, cid)
            assert np.array_equal(p1, p2)

    # Also after advancing ticks
    sim1.tick = 12
    sim2.tick = 12
    for i in range(5):
        b1 = layer1.get_believed_properties_batch(i, cids)
        b2 = layer2.get_believed_properties_batch(i, cids)
        assert np.array_equal(b1, b2)


def test_agent_a_unaffected_by_prior_calls_from_agent_b():
    """Result for agent A is identical whether or not agent B queries properties first."""
    sim1, layer1 = _make_sim(seed=99)
    sim2, layer2 = _make_sim(seed=99)

    rng1_before = sim1.rng.bit_generator.state
    # Run 1: query agent 0 directly
    a_direct = layer1.get_believed_properties(0, 1)
    assert sim1.rng.bit_generator.state == rng1_before

    # Run 2: query agent 1, agent 2, agent 3 on various compounds first, then agent 0
    _ = layer2.get_believed_properties(1, 0)
    _ = layer2.get_believed_properties(2, 1)
    _ = layer2.get_believed_properties(3, 2)
    _ = layer2.get_believed_properties_batch(4, [0, 1, 2, 3])
    a_after_b = layer2.get_believed_properties(0, 1)

    assert np.array_equal(a_direct, a_after_b)


def test_uses_permanent_agent_id_not_slot_index():
    """Reusing a slot with a new permanent agent ID produces a different noise stream."""
    sim, layer = _make_sim(seed=42)
    cid = 1
    p_orig = layer.get_believed_properties(0, cid)

    # Simulate slot 0 being reused by a newly born agent with a new permanent ID
    sim.a["id"][0] = 999999
    p_reused = layer.get_believed_properties(0, cid)
    assert not np.array_equal(p_orig, p_reused)


def test_batch_matches_single_calls():
    """get_believed_properties_batch matches individual get_believed_properties calls."""
    sim, layer = _make_sim(seed=55)
    sim.tick = 7
    cids = [0, 1, 2, 3, 4]
    batch = layer.get_believed_properties_batch(2, cids)
    assert batch.shape == (len(cids), PROP_DIM)
    assert batch.dtype == np.float32
    for idx, cid in enumerate(cids):
        single = layer.get_believed_properties(2, cid)
        assert np.array_equal(batch[idx], single)


def test_perception_noise_distribution_std():
    """Perception noise has zero mean and standard deviation ~0.05."""
    cids = np.arange(1000, dtype=np.int64)
    noise = _perception_noise_batch(seed=1, agent_id=42, tick=5, cids=cids)
    assert noise.shape == (1000, PROP_DIM)
    assert np.all(np.isfinite(noise))
    assert abs(float(np.mean(noise))) < 0.005
    assert 0.045 < float(np.std(noise)) < 0.055
