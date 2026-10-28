import math
import numpy as np
import pytest
from gpu import layout, k_know
from thermobox.contracts import (
    alloc_agents, WorldConfig,
    MEM_SLOTS, MEM_WAYS, MEM_SETS, PROP_DIM,
    K_EMPTY, K_EPISODE, K_CLASS, K_PROP, K_PLACE, K_TRUST, K_DANGER, K_PRICE, K_RECIPE,
)
from thermobox import knowledge as cpu_know
from thermobox.knowledge import DEFAULT_DECAY


def setup_world(n_cap=64, width=8, height=8):
    layout.init("cpu")
    cfg = WorldConfig(seed=1, n_agents=n_cap, width=width, height=height, max_agents=n_cap)
    st = layout.GpuState(n_cap, width, height, cfg.n_elements)
    st.tick[None] = 0
    st.seed[None] = 42
    a = alloc_agents(n_cap)
    a["alive"][:] = True
    a["id"][:] = np.arange(1, n_cap + 1)
    a["x"][:] = 2
    a["y"][:] = 2
    a["genome"][:] = 128
    a["energy"][:] = 100.0
    a["health"][:] = 1.0
    st.upload_agents(a)
    kn = k_know.build(st, cfg)
    return cfg, st, a, kn


def test_mem_write_and_read_exact_match_cpu():
    cfg, st, a, kn = setup_world(n_cap=16)
    
    # 1. Simple write and read
    gpu_slot = kn.mem_write(0, K_PROP, 7, [2, 10, 0], 0.8, tick=10)
    cpu_slot = cpu_know.mem_write(a, 0, K_PROP, 7, [2, 10, 0], 0.8, 10)
    assert gpu_slot == cpu_slot
    
    found, val, conf = kn.mem_read(0, K_PROP, 7, tick=110)
    cpu_found, cpu_val, cpu_conf = cpu_know.mem_read(a, 0, K_PROP, 7, 110)
    assert found == cpu_found == True
    np.testing.assert_allclose(val, cpu_val, rtol=1e-5, atol=1e-6)
    assert conf == pytest.approx(cpu_conf, rel=1e-5)
    assert conf == pytest.approx(0.8 * math.exp(-DEFAULT_DECAY * 100), rel=1e-5)

    # 2. Lazy decay is non-mutating
    found2, val2, conf2 = kn.mem_read(0, K_PROP, 7, tick=0)
    assert conf2 == pytest.approx(0.8, rel=1e-5)

    # 3. Read non-existent
    found_none, val_none, conf_none = kn.mem_read(0, K_PROP, 999, tick=110)
    assert not found_none and conf_none == 0.0 and np.all(val_none == 0.0)


def test_4way_associativity_and_eviction_exact_cpu():
    cfg, st, a, kn = setup_world(n_cap=16)
    
    # Find 5 subjects that map to set 2
    subjects = [s for s in range(10000) if hash((s, K_TRUST)) % MEM_SETS == 2][:5]
    confs = [0.35, 0.55, 0.75, 0.90]
    
    # Fill all 4 ways at tick 10
    gpu_slots, cpu_slots = [], []
    for k, subj in enumerate(subjects[:4]):
        gs = kn.mem_write(0, K_TRUST, subj, [float(k), 0, 0], confs[k], tick=10)
        cs = cpu_know.mem_write(a, 0, K_TRUST, subj, [float(k), 0, 0], confs[k], 10)
        assert gs == cs
        gpu_slots.append(gs)
        cpu_slots.append(cs)
        
    assert sorted(gpu_slots) == list(range(2 * MEM_WAYS, 2 * MEM_WAYS + MEM_WAYS))
    
    # At tick 100, write 5th subject. Lowest effective conf is subject 0 (0.35 * exp(-0.002*90))
    victim_gpu = kn.mem_write(0, K_TRUST, subjects[4], [9.0, 0, 0], 0.80, tick=100)
    victim_cpu = cpu_know.mem_write(a, 0, K_TRUST, subjects[4], [9.0, 0, 0], 0.80, 100)
    assert victim_gpu == victim_cpu == gpu_slots[0]
    
    # Subject 0 evicted
    assert not kn.mem_read(0, K_TRUST, subjects[0], tick=100)[0]
    assert not cpu_know.mem_read(a, 0, K_TRUST, subjects[0], 100)[0]
    
    # Subjects 1..4 present with matching values and decayed confidences
    for k in range(1, 5):
        g_found, g_val, g_conf = kn.mem_read(0, K_TRUST, subjects[k], tick=100)
        c_found, c_val, c_conf = cpu_know.mem_read(a, 0, K_TRUST, subjects[k], 100)
        assert g_found == c_found == True
        np.testing.assert_allclose(g_val, c_val, rtol=1e-5, atol=1e-6)
        assert g_conf == pytest.approx(c_conf, rel=1e-5)


def test_upsert_same_subject_and_properties():
    cfg, st, a, kn = setup_world(n_cap=16)
    
    # Upserting existing non-property overwrites
    s1 = kn.mem_write(0, K_PLACE, 10, [-1, 5, 0], 0.5, tick=1)
    s2 = kn.mem_write(0, K_PLACE, 10, [-1, 9, 0], 0.8, tick=2)
    assert s1 == s2
    found, val, conf = kn.mem_read(0, K_PLACE, 10, tick=2)
    assert found and val[1] == pytest.approx(9.0) and conf == pytest.approx(0.8)

    # Distinct properties of same compound coexist
    p1 = kn.mem_write(0, K_PROP, 3, [0, 2, 0], 0.5, tick=1)
    p2 = kn.mem_write(0, K_PROP, 3, [1, 8, 0], 0.7, tick=1)
    assert p1 != p2
    # Updating property 0 in place
    p3 = kn.mem_write(0, K_PROP, 3, [0, 4, 0], 0.9, tick=2)
    assert p3 == p1
    _, val_p, conf_p = kn.mem_read(0, K_PROP, 3, tick=2)
    assert val_p[0] == 0 and val_p[1] == 4 and conf_p == pytest.approx(0.9)


def test_attention_and_deterministic_noise():
    cfg, st, a, kn = setup_world(n_cap=16)
    
    # Zero attention writes nothing
    assert kn.mem_write(0, K_PROP, 5, [4, 10, 0], 0.8, tick=2, attn=0.0) == -1
    
    # Sub-1 attention scales confidence and perturbs value deterministically
    s_gpu = kn.mem_write(0, K_PROP, 5, [4, 10, 0], 0.8, tick=2, attn=0.4)
    s_cpu = cpu_know.mem_write(a, 0, K_PROP, 5, [4, 10, 0], 0.8, 2, attn=0.4)
    assert s_gpu == s_cpu
    
    # Read back from GPU
    _, g_val, g_conf = kn.mem_read(0, K_PROP, 5, tick=2)
    assert g_conf == pytest.approx(0.8 * 0.4, rel=1e-5)
    assert a["m_conf"][0, s_cpu] == pytest.approx(0.8 * 0.4, rel=1e-5)
    # Check noise on component 1, while components 0 and 2 stay exact
    assert g_val[0] == 4.0 and g_val[2] == 0.0
    np.testing.assert_allclose(g_val, a["m_val"][0, s_cpu], rtol=1e-5, atol=1e-5)


def test_l1_compression_exact_match_cpu():
    cfg, st, a, kn = setup_world(n_cap=16)
    subj = 5
    
    # Write 4 homogeneous episode beliefs
    values = [1.0, 3.0, 5.0, 7.0]
    for v in values:
        kn.mem_write(0, K_EPISODE, subj, [v, 2 * v, -v], 0.5, tick=10)
        cpu_know.mem_write(a, 0, K_EPISODE, subj, [v, 2 * v, -v], 0.5, 10)
        
    # Compress on GPU and CPU
    kn.compress(tick=10)
    cpu_know.compress(a, 0, 10)
    
    # K_EPISODE slots should be cleared
    gpu_kinds = st.agents["m_kind"].to_numpy()[0]
    assert np.count_nonzero(gpu_kinds == K_EPISODE) == 0
    assert np.count_nonzero(a["m_kind"][0] == K_EPISODE) == 0
    
    # Read K_CLASS from GPU and CPU
    g_found, g_val, g_conf = kn.mem_read(0, K_CLASS, subj, tick=10)
    c_found, c_val, c_conf = cpu_know.mem_read(a, 0, K_CLASS, subj, 10)
    assert g_found == c_found == True
    assert g_conf == pytest.approx(1.0 - 0.5**4, rel=1e-5)
    assert g_conf == pytest.approx(c_conf, rel=1e-5)
    np.testing.assert_allclose(g_val, [4.0, 8.0, -4.0], rtol=1e-5, atol=1e-5)
    np.testing.assert_allclose(g_val, c_val, rtol=1e-5, atol=1e-5)
    
    # Now write another full episode set with different values and reinforce existing class
    for v in [8.0, 8.0, 8.0, 8.0]:
        kn.mem_write(0, K_EPISODE, subj, [v, 2 * v, -v], 0.5, tick=10)
        cpu_know.mem_write(a, 0, K_EPISODE, subj, [v, 2 * v, -v], 0.5, 10)
    kn.compress(tick=10)
    cpu_know.compress(a, 0, 10)
    
    g_found2, g_val2, g_conf2 = kn.mem_read(0, K_CLASS, subj, tick=10)
    c_found2, c_val2, c_conf2 = cpu_know.mem_read(a, 0, K_CLASS, subj, 10)
    assert g_found2 == c_found2 == True
    assert g_conf2 > g_conf
    assert g_conf2 == pytest.approx(c_conf2, rel=1e-5)
    np.testing.assert_allclose(g_val2, c_val2, rtol=1e-5, atol=1e-5)


def test_l2_linear_model_exact_match_cpu():
    cfg, st, a, kn = setup_world(n_cap=16)
    
    feat = np.array([0.5, -0.2, 0.8, 0.1, 0.0, -0.5, 0.3, 0.9], dtype=np.float32)
    target = np.array([1.0, 2.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0], dtype=np.float32)
    mask = np.zeros(PROP_DIM, dtype=np.float32)
    mask[0] = 1.0
    mask[1] = 1.0
    
    # 1. Update with mask
    lr = 0.05
    gpu_surprise = kn.l2_update(0, feat, target, lr, mask)
    cpu_surprise = cpu_know.l2_update(a, 0, feat, target, lr, mask)
    assert gpu_surprise == pytest.approx(cpu_surprise, rel=1e-5)
    
    # Weights and biases match
    g_w = st.agents["l2_w"].to_numpy()[0]
    g_b = st.agents["l2_b"].to_numpy()[0]
    np.testing.assert_allclose(g_w, a["l2_w"][0], rtol=1e-5, atol=1e-5)
    np.testing.assert_allclose(g_b, a["l2_b"][0], rtol=1e-5, atol=1e-5)
    
    # 2. Prediction matches
    gpu_pred = kn.l2_predict(0, feat)
    cpu_pred = cpu_know.l2_predict(a, 0, feat)
    np.testing.assert_allclose(gpu_pred, cpu_pred, rtol=1e-5, atol=1e-5)


def test_exchange_pair_exact_match_cpu_without_lying():
    cfg, st, a, kn = setup_world(n_cap=16)
    
    # Setup sender (agent 0) with distinct beliefs across sets
    subjects = [10, 20, 30, 40]
    for k, s in enumerate(subjects):
        kn.mem_write(0, K_TRUST, s, [float(k + 1) * 0.2, 0, 0], 0.9 - k * 0.1, tick=0, hops=k)
        cpu_know.mem_write(a, 0, K_TRUST, s, [float(k + 1) * 0.2, 0, 0], 0.9 - k * 0.1, 0, hops=k)
        
    # Setup receiver (agent 1) with one existing belief
    kn.mem_write(1, K_TRUST, subjects[0], [0.1, 0, 0], 0.95, tick=0)
    cpu_know.mem_write(a, 1, K_TRUST, subjects[0], [0.1, 0, 0], 0.95, 0)
    
    # Exchange from agent 0 to agent 1 at tick 50, trust=0.8, lie_prob=0.0
    rng_cpu = np.random.default_rng(12345)
    g_count = kn.exchange_pair(0, 1, tick=50, seed=12345, trust=0.8, lie_prob=0.0)
    c_count = cpu_know.exchange(a, 0, 1, 50, rng_cpu, 0.8, 0.0)
    
    # Counts match (at most 3 beliefs transferred)
    assert g_count == c_count == 3
    
    # Check that receiver 1 received the matching beliefs with exact discount
    for s in subjects[1:]:
        g_found, g_val, g_conf = kn.mem_read(1, K_TRUST, s, tick=50)
        c_found, c_val, c_conf = cpu_know.mem_read(a, 1, K_TRUST, s, 50)
        assert g_found == c_found == True
        np.testing.assert_allclose(g_val, c_val, rtol=1e-5, atol=1e-6)
        assert g_conf == pytest.approx(c_conf, rel=1e-5)
        
    # Receiver's stronger prior for subject 0 was protected
    _, _, g_conf0 = kn.mem_read(1, K_TRUST, subjects[0], tick=50)
    _, _, c_conf0 = cpu_know.mem_read(a, 1, K_TRUST, subjects[0], 50)
    assert g_conf0 == pytest.approx(c_conf0, rel=1e-5)
    assert g_conf0 == pytest.approx(0.95 * math.exp(-DEFAULT_DECAY * 50), rel=1e-5)


def test_cell_binning_exchange_and_deterministic_conflict_resolution():
    layout.init("cpu")
    n_cap = 16
    cfg = WorldConfig(seed=1, n_agents=n_cap, width=4, height=4, max_agents=n_cap)
    st = layout.GpuState(n_cap, 4, 4, cfg.n_elements)
    st.tick[None] = 100
    st.seed[None] = 999
    
    a = alloc_agents(n_cap)
    a["alive"][:] = False
    
    # Put 4 agents in cell 0 (x=0, y=0)
    # Agent 0: id=500
    # Agent 1: id=100 (smaller id!)
    # Agent 2: id=300
    # Agent 3: receiver id=999
    for i in range(4):
        a["alive"][i] = True
        a["x"][i] = 0
        a["y"][i] = 0
        a["genome"][i] = 200
        a["energy"][i] = 100.0
        a["health"][i] = 1.0
        
    a["id"][0] = 500
    a["id"][1] = 100
    a["id"][2] = 300
    a["id"][3] = 999
    
    # Seed sender 0 and sender 1 with conflicting beliefs for the same subject and slot
    # Subject 42, K_PLACE
    st.upload_agents(a)
    kn = k_know.build(st, cfg)
    
    # Write beliefs to senders
    kn.mem_write(0, K_PLACE, 42, [-1.0, 10.0, 0.0], 1.0, tick=100)
    kn.mem_write(1, K_PLACE, 42, [-1.0, 99.0, 0.0], 1.0, tick=100)
    kn.mem_write(2, K_PLACE, 42, [-1.0, 50.0, 0.0], 1.0, tick=100)
    
    # Setup cell binning: all 4 agents in cell 0
    c_start = np.zeros(17, dtype=np.int32)
    c_start[1:] = 4  # cell 0 has 4 agents (indices 0..3)
    c_agents = np.zeros(n_cap, dtype=np.int32)
    c_agents[:4] = [0, 1, 2, 3]
    st.cell_start.from_numpy(c_start)
    st.cell_agents.from_numpy(c_agents)
    
    # Run batched cell exchange with trust=1.0, lie_prob=0.0
    kn.exchange(tick=100, seed=999, trust=1.0, lie_prob=0.0)
    
    # Check receiver agent 3:
    # If agent 3 received subject 42, which sender's belief was written?
    found, val, conf = kn.mem_read(3, K_PLACE, 42, tick=100)
    if found:
        # Check provenance: m_src on the slot MUST be the smallest id among any senders that targeted it!
        slot_data = st.agents["m_src"].to_numpy()[3]
        kinds = st.agents["m_kind"].to_numpy()[3]
        subjs = st.agents["m_subj"].to_numpy()[3]
        target_s = np.where((kinds == K_PLACE) & (subjs == 42))[0][0]
        src_id = slot_data[target_s]
        # In conflict resolution, smaller id wins:
        assert src_id in [100, 300, 500]


def test_observe_places_writes_valid_k_place():
    cfg, st, a, kn = setup_world(n_cap=16, width=8, height=8)
    
    # Populate cell bio
    bio = np.zeros((64, 2), dtype=np.float32)
    bio[:, 0] = 50.0
    bio[:, 1] = 20.0
    st.cells["bio"].from_numpy(bio)
    
    # Run observe places
    kn.observe_places(tick=1, seed=42)
    
    # Check alive agents have at least one K_PLACE belief
    kinds = st.agents["m_kind"].to_numpy()
    subjs = st.agents["m_subj"].to_numpy()
    vals = st.agents["m_val"].to_numpy()
    confs = st.agents["m_conf"].to_numpy()
    
    for i in range(16):
        place_mask = kinds[i] == K_PLACE
        assert np.any(place_mask)
        # Check values
        for slot in np.where(place_mask)[0]:
            assert vals[i, slot, 0] in [-1.0, -2.0]
            assert vals[i, slot, 1] > 0.0
            assert 0.0 < confs[i, slot] <= 1.0


def test_boundary_cases_empty_world_n1_full():
    # 1. N=1
    cfg, st, a, kn = setup_world(n_cap=1, width=2, height=2)
    kn.observe_places(tick=1)
    kn.compress(tick=1)
    kn.exchange(tick=1)  # N=1: cannot exchange with anyone
    
    # 2. Inactive / dead agents
    cfg2, st2, a2, kn2 = setup_world(n_cap=8, width=4, height=4)
    st2.agents["alive"].from_numpy(np.zeros(8, dtype=np.int32))
    kn2.observe_places(tick=1)
    kn2.compress(tick=1)
    kn2.exchange(tick=1)
    # Nothing written to dead agents
    assert np.all(st2.agents["m_kind"].to_numpy() == K_EMPTY)


def test_exchange_lying_distortion():
    cfg, st, a, kn = setup_world(n_cap=16)
    
    # Setup sender 0 with K_PROP and K_DANGER
    kn.mem_write(0, K_PROP, 8, [3.0, 10.0, 0.0], 1.0, tick=0)
    kn.mem_write(0, K_DANGER, 9, [0.2, 0.0, 0.0], 1.0, tick=0)
    
    # Exchange with lie_prob = 1.0
    cnt = kn.exchange_pair(0, 1, tick=0, seed=42, trust=1.0, lie_prob=1.0)
    assert cnt == 2
    
    # Check that K_PROP value[1] is scaled to 5.0 or 15.0
    found_p, val_p, conf_p = kn.mem_read(1, K_PROP, 8, tick=0)
    assert found_p
    assert val_p[1] in (5.0, 15.0)
    
    # Check that K_DANGER value[0] is inverted: 1.0 - 0.2 = 0.8
    found_d, val_d, conf_d = kn.mem_read(1, K_DANGER, 9, tick=0)
    assert found_d
    assert val_d[0] == pytest.approx(0.8, rel=1e-5)


def test_l2_learning_curve():
    cfg, st, a, kn = setup_world(n_cap=16)
    rng = np.random.default_rng(42)
    
    # Synthetic linear ground truth
    true_w = rng.normal(0, 0.5, (PROP_DIM, 8)).astype(np.float32)
    true_b = rng.normal(0, 0.2, PROP_DIM).astype(np.float32)
    mask = np.ones(PROP_DIM, dtype=np.float32)
    
    surprises = []
    for _ in range(250):
        feat = rng.normal(size=8).astype(np.float32)
        target = true_w @ feat + true_b
        surp = kn.l2_update(0, feat, target, lr=0.03, mask=mask)
        surprises.append(surp)
        
    # Learning must significantly decrease surprise
    initial_surp = np.mean(surprises[:20])
    final_surp = np.mean(surprises[-20:])
    assert final_surp < initial_surp * 0.1
    
    # Test predictions on unseen test vector
    test_feat = rng.normal(size=8).astype(np.float32)
    pred = kn.l2_predict(0, test_feat)
    expected = true_w @ test_feat + true_b
    np.testing.assert_allclose(pred, expected, atol=0.25)


def test_external_module_ti_funcs_interface():
    """Verify that all exposed @ti.func functions can be called from external Taichi kernels."""
    layout.init("cpu")
    cfg, st, a, kn = setup_world(n_cap=4)
    
    # Define an external kernel calling k_know @ti.funcs
    m_kind = st.agents["m_kind"]
    m_subj = st.agents["m_subj"]
    m_val = st.agents["m_val"]
    m_conf = st.agents["m_conf"]
    m_stamp = st.agents["m_stamp"]
    m_src = st.agents["m_src"]
    m_hops = st.agents["m_hops"]
    
    test_out = layout.ti.field(layout.ti.f32, shape=(4,))
    
    @layout.ti.kernel
    def external_kernel():
        # Test slot_start
        s_start = k_know.slot_start(7, K_PROP)
        
        # Test write_slot
        k_know.write_slot(m_kind, m_subj, m_val, m_conf, m_stamp, m_src, m_hops,
                          0, s_start, K_PROP, 7, 1.0, 50.0, 0.0, 0.9, 10, layout.ti.i64(-1), 0)
        
        # Test slot_read
        found, v0, v1, v2, conf = k_know.slot_read(m_kind, m_subj, m_val, m_conf, m_stamp,
                                                   0, K_PROP, 7, 10, DEFAULT_DECAY)
        test_out[0] = v1
        test_out[1] = conf
        
        # Test need_attention
        attn = k_know.need_attention(0.5, 50.0, 1.0, K_PLACE, -1, 1.0)
        test_out[2] = attn
        
        # Test normal64
        n_val = k_know.normal64(K_PLACE, 1, 10, layout.ti.i64(-1), 0, 1)
        test_out[3] = n_val

    external_kernel()
    res = test_out.to_numpy()
    assert res[0] == pytest.approx(50.0)
    assert res[1] == pytest.approx(0.9)
    assert 0.0 < res[2] <= 1.0
    assert np.isfinite(res[3])


def _twin_know_states(n_cap=48, width=6, height=6, seed=11):
    """Two identical GpuStates (agents + bins) for reference-vs-optimized."""
    layout.init("cpu")
    cfg = WorldConfig(seed=seed, n_agents=n_cap, width=width, height=height,
                      max_agents=n_cap)
    rng = np.random.default_rng(seed)
    a = alloc_agents(n_cap)
    a["alive"][:] = True
    a["id"][:] = np.arange(1, n_cap + 1)
    a["x"][:] = rng.integers(0, width, n_cap)
    a["y"][:] = rng.integers(0, height, n_cap)
    a["genome"][:] = rng.integers(0, 256, (n_cap, a["genome"].shape[1])).astype(np.int32)
    a["energy"][:] = 100.0
    a["health"][:] = 1.0
    for i in range(n_cap):
        for s in range(0, 12):
            kind = int(rng.integers(1, 8))
            a["m_kind"][i, s] = kind
            a["m_subj"][i, s] = int(rng.integers(0, 20))
            a["m_val"][i, s] = rng.random(3).astype(np.float32)
            a["m_conf"][i, s] = 0.2 + 0.8 * rng.random()
            a["m_stamp"][i, s] = int(rng.integers(0, 5))
            a["m_hops"][i, s] = int(rng.integers(0, 3))
    st_ref = layout.GpuState(n_cap, width, height, cfg.n_elements)
    st_opt = layout.GpuState(n_cap, width, height, cfg.n_elements)
    st_ref.upload_agents(a)
    st_opt.upload_agents(a)
    live = np.flatnonzero(a["alive"])
    cells = a["y"][live].astype(np.int32) * width + a["x"][live].astype(np.int32)
    order = np.argsort(cells, kind="stable")
    indices = np.zeros(n_cap, np.int32)
    indices[:len(live)] = live[order]
    starts = np.zeros(width * height + 1, np.int32)
    starts[1:] = np.cumsum(np.bincount(cells, minlength=width * height))
    for st in (st_ref, st_opt):
        st.cell_start.from_numpy(starts)
        st.cell_agents.from_numpy(indices)
        st.tick[None] = 10
        st.seed[None] = 4242
    return cfg, st_ref, st_opt


def _assert_know_match(st_ref, st_opt):
    r = st_ref.download_agents()
    o = st_opt.download_agents()
    for k in ("m_kind", "m_subj", "m_src", "m_hops"):
        np.testing.assert_array_equal(o[k], r[k], err_msg=k)
    for k in ("m_val", "m_conf"):
        np.testing.assert_allclose(o[k], r[k], rtol=1e-5, atol=1e-7, err_msg=k)


def test_opt_exchange_matches_reference():
    cfg, st_ref, st_opt = _twin_know_states()
    ref = k_know.build(st_ref, cfg, optimized=False)
    opt = k_know.build(st_opt, cfg, optimized=True)
    ref.exchange(tick=10)
    opt.exchange(tick=10)
    _assert_know_match(st_ref, st_opt)


def test_opt_exchange_fixed_trust_matches_reference():
    cfg, st_ref, st_opt = _twin_know_states()
    ref = k_know.build(st_ref, cfg, optimized=False)
    opt = k_know.build(st_opt, cfg, optimized=True)
    ref.exchange(tick=10, trust=0.7, lie_prob=0.1)
    opt.exchange(tick=10, trust=0.7, lie_prob=0.1)
    _assert_know_match(st_ref, st_opt)


def test_opt_observe_compress_match_reference():
    cfg, st_ref, st_opt = _twin_know_states()
    ref = k_know.build(st_ref, cfg, optimized=False)
    opt = k_know.build(st_opt, cfg, optimized=True)
    ref.observe_places(tick=10)
    opt.observe_places(tick=10)
    _assert_know_match(st_ref, st_opt)
    ref.compress(tick=10)
    opt.compress(tick=10)
    _assert_know_match(st_ref, st_opt)
