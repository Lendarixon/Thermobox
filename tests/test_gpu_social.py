"""Tests for GPU social interactions (Taichi): barter, seizure, and spoilage.

Rules from gpu/TASKS.md:
- Taichi CPU backend only (layout.init("cpu")), NEVER Vulkan.
- Strict mass conservation, defender advantage statistics, no negative inventories,
  each victim at most one attacker per tick.
"""
import numpy as np
import pytest

from gpu import layout, k_social
from thermobox.contracts import (
    alloc_agents, WorldConfig, PROP_DIM, INV_SLOTS,
    A_OFFER, A_ACCEPT, A_SEIZE, A_REST,
    G_CARRY,
    K_PRICE, K_TRUST,
    P_STABILITY
)
from thermobox.chem import Chem
from thermobox.ecology import Ecology
from thermobox import knowledge


def total_system_mass(st, chem):
    """Total mass in agent inventories + cell waste + cell stock."""
    agents = st.download_agents()
    cells = st.download_cells()
    m = 0.0
    for i in range(st.n_cap):
        for s in range(INV_SLOTS):
            cid = int(agents["inv_cid"][i, s])
            qty = float(agents["inv_qty"][i, s])
            if cid >= 0 and qty > 0.0:
                m += float(chem.mass(cid)) * qty
    waste_cids = cells["waste_cid"]
    waste_qtys = cells["waste_qty"]
    for c in range(st.n_cells):
        for s in range(waste_cids.shape[1]):
            cid = int(waste_cids[c, s])
            qty = float(waste_qtys[c, s])
            if cid >= 0 and qty > 0.0:
                m += float(chem.mass(cid)) * qty
    stock = cells["stock"]
    for c in range(st.n_cells):
        for elem in range(stock.shape[1]):
            qty = float(stock[c, elem])
            if qty > 0.0:
                m += float(chem.elem_mass[elem]) * qty
    return m


def test_spoil_mass_conservation_and_decay_law():
    layout.init("cpu")
    cfg = WorldConfig(seed=42, n_agents=4, width=4, height=4, n_elements=10)
    chem = Chem(11, cfg.n_elements)
    eco = Ecology(cfg, chem, np.random.default_rng(42))
    st = layout.GpuState(4, 4, 4, cfg.n_elements)

    a = alloc_agents(4)
    a["alive"][:] = True
    a["id"][:] = np.arange(4) + 100
    a["genome"][:] = 128
    a["x"][:] = [0, 1, 2, 3]
    a["y"][:] = [0, 1, 2, 3]

    for i in range(4):
        a["inv_cid"][i, 0] = i
        a["inv_qty"][i, 0] = 10.0 + i * 2.0
        a["inv_age"][i, 0] = 1.0

    st.upload_agents(a)
    st.upload_cells(eco)
    soc = k_social.build(st, cfg, chem=chem)

    before_mass = total_system_mass(st, chem)
    soc.spoil(dt=5.0)
    after_mass = total_system_mass(st, chem)

    # 1. Strict mass conservation including emitted waste
    assert np.isclose(after_mass, before_mass, rtol=1e-5, atol=1e-5)

    # 2. Check decay law for each agent
    downloaded = st.download_agents()
    for i in range(4):
        cid = i
        init_q = 10.0 + i * 2.0
        stab = max(0.0, float(chem.properties(cid)[P_STABILITY]))
        expected_remaining = init_q * np.exp(-0.01 * 5.0 / (0.1 + stab))
        actual_remaining = downloaded["inv_qty"][i, 0]
        assert np.isclose(actual_remaining, expected_remaining, rtol=1e-4)
        assert downloaded["inv_age"][i, 0] == pytest.approx(6.0)

    # 3. No negative inventories
    assert np.all(downloaded["inv_qty"] >= 0.0)

    # 4. Complete decay on huge dt clears inventory cleanly
    soc.spoil(dt=1e8)
    final_agents = st.download_agents()
    assert np.all(final_agents["inv_cid"] == -1)
    assert np.all(final_agents["inv_qty"] == 0.0)
    assert np.all(final_agents["inv_age"] == 0.0)
    final_mass = total_system_mass(st, chem)
    assert np.isclose(final_mass, before_mass, rtol=1e-5, atol=1e-5)


def test_seize_mass_conservation_and_carry_cap():
    layout.init("cpu")
    cfg = WorldConfig(seed=7, n_agents=2, width=4, height=4, n_elements=10)
    chem = Chem(15, cfg.n_elements)
    eco = Ecology(cfg, chem, np.random.default_rng(7))

    st = layout.GpuState(2, 4, 4, cfg.n_elements)
    soc = k_social.build(st, cfg, chem=chem)

    for trial in range(30):
        a = alloc_agents(2)
        a["alive"][:] = True
        a["id"][:] = [200, 201]
        a["x"][:] = 1
        a["y"][:] = 1
        a["energy"][:] = [50.0, 50.0]
        a["health"][:] = [0.05, 0.05]  # Low health so fatal outcomes occur and test death drops
        a["genome"][:] = 128
        a["genome"][0, G_CARRY] = 0   # Capacity exactly 4.0

        # Attacker has some items
        a["inv_cid"][0, 0] = 0
        a["inv_qty"][0, 0] = 2.0
        a["inv_age"][0, 0] = 1.0

        # Victim has items
        a["inv_cid"][1, 0] = 1
        a["inv_qty"][1, 0] = 8.0
        a["inv_age"][1, 0] = 3.0

        st.upload_agents(a)
        st.upload_cells(eco)

        before_mass = total_system_mass(st, chem)
        soc.seize(att=0, vic=1, tick=trial)
        after_mass = total_system_mass(st, chem)

        # 1. Mass is conserved across loot transfers and death drops
        assert np.isclose(after_mass, before_mass, rtol=1e-5, atol=1e-5)

        res_a = st.download_agents()
        # 2. No negative inventories
        assert np.all(res_a["inv_qty"] >= 0.0)

        # 3. Attacker load respects carry capacity (4.0) if still alive
        if res_a["alive"][0]:
            assert res_a["inv_qty"][0].sum() <= 4.0001


def test_defender_advantage_statistics():
    layout.init("cpu")
    K = 1000  # 1000 independent pairs evaluated in parallel across 1000 cells
    W, H = 32, 32
    cfg = WorldConfig(seed=99, n_agents=2 * K, width=W, height=H, n_elements=10)
    chem = Chem(3, cfg.n_elements)
    eco = Ecology(cfg, chem, np.random.default_rng(99))

    st = layout.GpuState(2 * K, W, H, cfg.n_elements)
    soc = k_social.build(st, cfg, chem=chem)

    a = alloc_agents(2 * K)
    a["alive"][:] = True
    a["energy"][:] = 100.0
    a["health"][:] = 1.0
    a["genome"][:] = 128

    for k in range(K):
        cell_x = k % W
        cell_y = k // W
        # Attacker
        att = 2 * k
        a["id"][att] = 10000 + att
        a["x"][att] = cell_x
        a["y"][att] = cell_y
        a["last_action"][att] = A_SEIZE
        # Victim
        vic = 2 * k + 1
        a["id"][vic] = 10000 + vic
        a["x"][vic] = cell_x
        a["y"][vic] = cell_y
        a["last_action"][vic] = A_REST

    st.upload_agents(a)
    st.upload_cells(eco)
    soc.bin_cells()

    soc.seize(tick=42)
    res = st.download_agents()

    wins = 0
    for k in range(K):
        att = 2 * k
        vic = 2 * k + 1
        # Attacker energy cost always charged
        assert res["energy"][att] < 100.0
        # Victim remembers attacker
        assert res["attacked_by"][vic] == a["id"][att]
        if (1.0 - res["health"][vic]) > 0.06 or res["alive"][vic] == 0:
            wins += 1

    win_rate = wins / K
    # Defender advantage (1.3 factor and detection) ensures attacker win rate is well below 50%
    assert 0.30 < win_rate < 0.49


def test_each_victim_at_most_one_attacker_per_tick():
    layout.init("cpu")
    N = 11  # 10 attackers, 1 victim
    cfg = WorldConfig(seed=123, n_agents=N, width=4, height=4, n_elements=10)
    chem = Chem(5, cfg.n_elements)
    eco = Ecology(cfg, chem, np.random.default_rng(123))

    st = layout.GpuState(N, 4, 4, cfg.n_elements)
    a = alloc_agents(N)
    a["alive"][:] = True
    a["id"][:] = np.arange(N) + 500
    a["x"][:] = 2
    a["y"][:] = 2
    a["energy"][:] = 50.0
    a["health"][:] = 1.0
    a["genome"][:] = 128

    # Agent 0 is the victim with loot
    a["inv_cid"][0, 0] = 0
    a["inv_qty"][0, 0] = 20.0
    a["last_action"][0] = A_REST

    # Agents 1..10 are attackers
    for i in range(1, N):
        a["last_action"][i] = A_SEIZE

    st.upload_agents(a)
    st.upload_cells(eco)
    soc = k_social.build(st, cfg, chem=chem)
    soc.bin_cells()

    soc.seize_targeted(n_att=N - 1, vic=0, tick=1)

    res = st.download_agents()
    # Victim was attacked by exactly one attacker
    attacker_id = res["attacked_by"][0]
    assert attacker_id >= 500

    # Count how many attackers actually executed the attack (energy charged < 50.0)
    attackers_charged = sum(res["energy"][i] < 50.0 for i in range(1, N))
    assert attackers_charged == 1
    assert soc.victim_claimed.to_numpy()[0] == 10


def test_barter_mass_conservation_and_mutual_gain():
    layout.init("cpu")
    cfg = WorldConfig(seed=17, n_agents=2, width=8, height=8, n_elements=10)
    chem = Chem(17, cfg.n_elements)
    eco = Ecology(cfg, chem, np.random.default_rng(17))

    st = layout.GpuState(2, 8, 8, cfg.n_elements)
    a = alloc_agents(2)
    a["alive"][:] = True
    a["id"][:] = [100, 101]
    a["energy"][:] = 10.0
    a["genome"][:] = 128
    a["x"][:] = 2
    a["y"][:] = 3
    a["last_action"][0] = A_OFFER
    a["last_action"][1] = A_ACCEPT

    # Agent 0 has 16 units of good 0
    a["inv_cid"][0, 0] = 0
    a["inv_qty"][0, 0] = 16.0
    a["inv_age"][0, 0] = 3.0

    # Agent 1 has 16 units of good 1
    a["inv_cid"][1, 0] = 1
    a["inv_qty"][1, 0] = 16.0
    a["inv_age"][1, 0] = 7.0

    st.upload_agents(a)
    st.upload_cells(eco)
    soc = k_social.build(st, cfg, chem=chem)
    soc.bin_cells()

    before_mass_0 = float(a["inv_qty"][0, 0]) * chem.mass(0)
    before_mass_1 = float(a["inv_qty"][1, 0]) * chem.mass(1)
    before_total_mass = before_mass_0 + before_mass_1

    soc.market(tick=23)

    res = st.download_agents()
    trade_count = st.counters.to_numpy()[4]
    assert trade_count >= 1

    # 1. Mass of each individual compound is conserved
    after_qty_0_p0 = res["inv_qty"][0, res["inv_cid"][0] == 0].sum()
    after_qty_0_p1 = res["inv_qty"][1, res["inv_cid"][1] == 0].sum()
    assert np.isclose(after_qty_0_p0 + after_qty_0_p1, 16.0, rtol=1e-5)

    after_qty_1_p0 = res["inv_qty"][0, res["inv_cid"][0] == 1].sum()
    after_qty_1_p1 = res["inv_qty"][1, res["inv_cid"][1] == 1].sum()
    assert np.isclose(after_qty_1_p0 + after_qty_1_p1, 16.0, rtol=1e-5)

    # 2. Total mass conserved
    after_total_mass = (after_qty_0_p0 + after_qty_0_p1) * chem.mass(0) + (after_qty_1_p0 + after_qty_1_p1) * chem.mass(1)
    assert np.isclose(after_total_mass, before_total_mass, rtol=1e-5)

    # 3. No negative inventories
    assert np.all(res["inv_qty"] >= 0.0)

    # 4. K_PRICE belief written for both
    found_0, val_0, conf_0 = knowledge.mem_read(res, 0, K_PRICE, 0, 23)
    assert found_0 and conf_0 == 1.0
    assert val_0[0] == 1  # received good 1

    found_1, val_1, conf_1 = knowledge.mem_read(res, 1, K_PRICE, 1, 23)
    assert found_1 and conf_1 == 1.0
    assert val_1[0] == 0  # received good 0

    # 5. K_TRUST updated for both
    found_t0, val_t0, _ = knowledge.mem_read(res, 0, K_TRUST, 101, 23)
    assert found_t0 and val_t0[0] > 128 / 255.0


def test_edge_cases():
    layout.init("cpu")
    cfg = WorldConfig(seed=1, n_agents=1, width=2, height=2, n_elements=10)
    chem = Chem(1, cfg.n_elements)
    eco = Ecology(cfg, chem, np.random.default_rng(1))

    # Boundary case 1: N=1 (single agent in world)
    st = layout.GpuState(1, 2, 2, cfg.n_elements)
    soc = k_social.build(st, cfg, chem=chem)
    a = alloc_agents(1)
    a["alive"][:] = True
    a["id"][:] = 999
    a["energy"][:] = 50.0
    a["last_action"][:] = A_SEIZE
    st.upload_agents(a)
    st.upload_cells(eco)

    soc.step()  # Runs full cycle

    res = st.download_agents()
    assert res["alive"][0]  # Cannot attack itself, cannot trade with itself
    assert res["energy"][0] == 50.0

    # Boundary case 2: Exhausted attacker
    st2 = layout.GpuState(2, 2, 2, cfg.n_elements)
    soc2 = k_social.build(st2, cfg, chem=chem)
    a2 = alloc_agents(2)
    a2["alive"][:] = True
    a2["id"][:] = [1, 2]
    a2["health"][:] = 1.0
    a2["energy"][:] = [0.1, 50.0]  # Attacker has 0.1 energy (< nominal cost ~0.55)
    st2.upload_agents(a2)

    soc2.seize(att=0, vic=1, tick=0)
    res2 = st2.download_agents()
    assert res2["energy"][0] == 0.0  # Paid available energy to 0
    assert res2["health"][1] == 1.0  # Victim undamaged


def _twin_social_states(n=48, width=6, height=6, seed=7):
    """Two identical GpuStates for reference-vs-optimized comparison."""
    from thermobox.contracts import N_GENES
    layout.init("cpu")
    cfg = WorldConfig(seed=seed, n_agents=n, width=width, height=height, n_elements=10)
    chem = Chem(11, cfg.n_elements)
    eco = Ecology(cfg, chem, np.random.default_rng(seed))
    rng = np.random.default_rng(seed)
    a = alloc_agents(n)
    a["alive"][:] = True
    a["id"][:] = np.arange(n) + 1
    a["x"][:] = rng.integers(0, width, n)
    a["y"][:] = rng.integers(0, height, n)
    a["genome"][:] = rng.integers(0, 256, (n, N_GENES)).astype(np.int32)
    a["energy"][:] = 20.0 + rng.random(n) * 30.0
    a["health"][:] = 0.5 + rng.random(n) * 0.5
    acts = np.array([A_OFFER, A_ACCEPT, A_SEIZE, A_REST])
    a["last_action"][:] = acts[rng.integers(0, 4, n)]
    for i in range(n):
        a["inv_cid"][i, 0] = int(rng.integers(0, chem.n_compounds))
        a["inv_qty"][i, 0] = 1.0 + rng.random() * 4.0
        a["inv_cid"][i, 1] = int(rng.integers(0, chem.n_compounds))
        a["inv_qty"][i, 1] = 0.5 + rng.random() * 2.0
        a["inv_age"][i, :2] = rng.random(2)
    st_ref = layout.GpuState(n, width, height, cfg.n_elements)
    st_opt = layout.GpuState(n, width, height, cfg.n_elements)
    st_ref.upload_agents(a)
    st_opt.upload_agents(a)
    st_ref.upload_cells(eco)
    st_opt.upload_cells(eco)
    return cfg, chem, st_ref, st_opt


def _assert_states_match(st_ref, st_opt, float_rtol=1e-5, float_atol=1e-7):
    r = st_ref.download_agents()
    o = st_opt.download_agents()
    assert r.keys() == o.keys()
    for k, v in r.items():
        if np.issubdtype(np.asarray(v).dtype, np.integer):
            np.testing.assert_array_equal(o[k], v, err_msg=k)
        else:
            np.testing.assert_allclose(o[k], v, rtol=float_rtol, atol=float_atol, err_msg=k)
    rc = st_ref.download_cells()
    oc = st_opt.download_cells()
    for k, v in rc.items():
        if np.issubdtype(np.asarray(v).dtype, np.integer):
            np.testing.assert_array_equal(oc[k], v, err_msg="cell:" + k)
        else:
            np.testing.assert_allclose(oc[k], v, rtol=float_rtol, atol=float_atol,
                                       err_msg="cell:" + k)
    np.testing.assert_array_equal(st_opt.counters.to_numpy(), st_ref.counters.to_numpy())
    np.testing.assert_allclose(st_opt.scalars.to_numpy(), st_ref.scalars.to_numpy(),
                               rtol=1e-4, atol=1e-4)


def test_opt_spoil_matches_reference_exact_decay():
    cfg, chem, st_ref, st_opt = _twin_social_states()
    ref = k_social.build(st_ref, cfg, chem=chem, optimized=False)
    opt = k_social.build(st_opt, cfg, chem=chem, optimized=True)
    for dt in (5.0, 0.37):
        ref.spoil(dt=dt)
        opt.spoil(dt=dt)
        _assert_states_match(st_ref, st_opt)
    # Masked path (LUT vs per-slot exp) on a subset
    idx = np.arange(0, st_ref.n_cap, 3)
    ref.spoil(idx=idx, dt=0.37)
    opt.spoil(idx=idx, dt=0.37)
    _assert_states_match(st_ref, st_opt)


def test_opt_full_step_matches_reference():
    cfg, chem, st_ref, st_opt = _twin_social_states()
    ref = k_social.build(st_ref, cfg, chem=chem, optimized=False)
    opt = k_social.build(st_opt, cfg, chem=chem, optimized=True)
    for t in (3, 4):
        st_ref.tick[None] = t
        st_opt.tick[None] = t
        st_ref.seed[None] = 99
        st_opt.seed[None] = 99
        ref.step(tick=t)
        opt.step(tick=t)
        _assert_states_match(st_ref, st_opt)
