import numpy as np
import pytest
from gpu import layout, k_know
from gpu.rng import ref_uniform
from gpu.verify_support import world
from thermobox import knowledge
from thermobox.contracts import K_PROP, MEM_SLOTS


@pytest.mark.parametrize('seed', [1, 13, 991])
def test_exchange_hop_saturation_and_competing_senders(seed):
    layout.init('cpu')
    cfg, chem, eco, st, a = world(n=9, seed=seed, width=1, height=1)
    a['id'][:] = [900, 400, 700, 100, 500, 300, 800, 200, 600]
    for i in range(9):
        knowledge.mem_write(a, i, K_PROP, i, [0, float(i + 1), 0], 1, 0, hops=127)
    st.upload_agents(a)
    # Stable cell bins make the counter RNG independent of a parallel scatter.
    st.cell_start.from_numpy(np.array([0, 9], np.int32))
    st.cell_agents.from_numpy(np.arange(9, dtype=np.int32))
    engine = k_know.build(st, cfg)
    engine.exchange(tick=1, seed=seed, trust=1, lie_prob=0)
    src = st.agents['m_src'].to_numpy()
    hops = st.agents['m_hops'].to_numpy()
    transmitted = src >= 0
    assert transmitted.any(), 'exchange must do actual work'
    assert (hops[transmitted] == 127).all()
    first = {key: st.agents[key].to_numpy() for key in ('m_kind', 'm_subj', 'm_val', 'm_src', 'm_hops')}
    st.upload_agents(a)
    engine.exchange(tick=1, seed=seed, trust=1, lie_prob=0)
    for key, value in first.items():
        np.testing.assert_array_equal(st.agents[key].to_numpy(), value)


def test_negative_subject_and_four_way_collision_reference():
    layout.init('cpu')
    cfg, chem, eco, st, a = world(n=1, width=1, height=1)
    engine = k_know.build(st, cfg)
    for tick, subject in enumerate([-1, -2, -2147483648, 2147483647] * 3):
        gpu_slot = engine.mem_write(0, K_PROP, subject, [0, tick, 0], .6, tick=tick)
        cpu_slot = knowledge.mem_write(a, 0, K_PROP, subject, [0, tick, 0], .6, tick)
        assert gpu_slot == cpu_slot and 0 <= gpu_slot < MEM_SLOTS
        np.testing.assert_array_equal(st.agents['m_subj'].to_numpy(), a['m_subj'])
        np.testing.assert_allclose(st.agents['m_conf'].to_numpy(), a['m_conf'], rtol=1e-6)


def test_slot_conflict_is_won_by_smallest_sender_id():
    layout.init('cpu')
    cfg, chem, eco, st, a = world(n=17, width=1, height=1, seed=13)
    a['id'][:] = np.arange(17, 0, -1) * 100
    # Every sender offers the same key, forcing claims on a single target slot.
    for i in range(17):
        knowledge.mem_write(a, i, K_PROP, 7, [0, i, 0], 1, 0)
    st.upload_agents(a)
    st.cell_start.from_numpy(np.array([0, 17], np.int32))
    st.cell_agents.from_numpy(np.arange(17, dtype=np.int32))
    # Received confidence must beat the receiver's own prior. Clear all but
    # one receiver and choose senders whose counter-RNG partner is that receiver.
    partners = (np.arange(17) + 1 + (ref_uniform(13, 1, np.arange(17), 42) * 16).astype(int)) % 17
    counts = np.bincount(partners, minlength=17)
    receiver = int(counts.argmax())
    assert counts[receiver] >= 2
    a['m_conf'][receiver] = 0
    st.upload_agents(a)
    engine = k_know.build(st, cfg)
    engine.exchange(tick=1, seed=13, trust=1, lie_prob=0)
    senders = np.flatnonzero(partners == receiver)
    slot = hash((7, K_PROP)) % 8 * 4
    assert st.agents['m_src'][receiver, slot] == a['id'][senders].min()
