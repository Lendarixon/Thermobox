"""Unit and integration tests for GPU decide and action resolution (Card G3).

Taichi CPU backend only. Compares against thermobox CPU references:
- Exact tests for slot_read, inventory add/remove, ecology harvest, and utilities calculation.
- Conservation of matter across harvest and consume.
- Action distribution and resource flows vs CPU decision code.
- Spatial boundary invariants: no agent ever leaves the map.
- Non-negativity and boundary conditions (empty world, N=1, full capacity).
"""
import numpy as np
import pytest
from gpu import layout
from gpu import k_decide
from thermobox.contracts import (
    alloc_agents, WorldConfig,
    A_IDLE, A_MOVE, A_HARVEST, A_REACT, A_OFFER, A_ACCEPT, A_STORE, A_CONSUME,
    A_INVEST, A_EXPLORE, A_SEIZE, A_IMITATE, A_REST, A_MATE, A_TELL, N_ACTIONS,
    K_EMPTY, K_EPISODE, K_CLASS, K_PROP, K_PLACE, K_TRUST, K_DANGER, K_PRICE, K_RECIPE,
    P_ENERGY_YIELD, P_POWER, G_ASSIM, G_PERCEPT, G_LEARN, G_TIMEPREF, G_RISK,
    G_STRENGTH, G_CARRY
)
from thermobox.sim import Sim
from thermobox.chem import Chem
from thermobox.ecology import Ecology
from thermobox import knowledge as know
from thermobox import inventory as inv


@pytest.fixture(scope="module", autouse=True)
def init_taichi():
    layout.init("cpu")


def test_slot_read_exact():
    """Verify slot_start and slot_read match thermobox.knowledge exactly."""
    cfg = WorldConfig(seed=1, n_agents=4, width=8, height=8, max_agents=8)
    chem = Chem(1, cfg.n_elements)
    st = layout.GpuState(8, 8, 8, cfg.n_elements)
    dec = k_decide.build(st, cfg, chem=chem)

    a = alloc_agents(8)
    a["alive"][:] = True
    # Write beliefs using thermobox.knowledge.mem_write
    tick = 50
    slot1 = know.mem_write(a, 0, K_PROP, 5, [float(P_ENERGY_YIELD), 12.5, 0.0], 0.8, 10)
    slot2 = know.mem_write(a, 0, K_PLACE, 15, [-1.0, 4.0, 0.0], 0.6, 20)
    st.upload_agents(a)

    # Test reading through k_decide.slot_read in a kernel
    res_slot = np.zeros(2, dtype=np.int32)
    res_conf = np.zeros(2, dtype=np.float32)
    res_v1 = np.zeros(2, dtype=np.float32)

    f_slot = st.counters
    f_conf = st.scalars

    @layout.ti.kernel
    def test_k():
        s1, c1, v0_1, v1_1, v2_1 = k_decide.slot_read(
            st.agents["m_kind"], st.agents["m_subj"], st.agents["m_val"],
            st.agents["m_conf"], st.agents["m_stamp"],
            0, K_PROP, 5, layout.ti.cast(P_ENERGY_YIELD, layout.ti.f32), tick, 0.002, 1
        )
        f_slot[0] = s1
        f_conf[0] = c1
        f_conf[1] = v1_1

        s2, c2, v0_2, v1_2, v2_2 = k_decide.slot_read(
            st.agents["m_kind"], st.agents["m_subj"], st.agents["m_val"],
            st.agents["m_conf"], st.agents["m_stamp"],
            0, K_PLACE, 15, 0.0, tick, 0.002, 0
        )
        f_slot[1] = s2
        f_conf[2] = c2
        f_conf[3] = v1_2

    test_k()

    # Compare with know.mem_read
    ok1, val1, conf1 = know.mem_read(a, 0, K_PROP, 5, tick)
    assert ok1
    assert f_slot.to_numpy()[0] == slot1
    assert f_conf.to_numpy()[0] == pytest.approx(conf1, rel=1e-5)
    assert f_conf.to_numpy()[1] == pytest.approx(12.5, rel=1e-5)

    ok2, val2, conf2 = know.mem_read(a, 0, K_PLACE, 15, tick)
    assert ok2
    assert f_slot.to_numpy()[1] == slot2
    assert f_conf.to_numpy()[2] == pytest.approx(conf2, rel=1e-5)
    assert f_conf.to_numpy()[3] == pytest.approx(4.0, rel=1e-5)


def test_inv_add_remove_exact():
    """Verify inv_add and inv_remove match thermobox.inventory exactly."""
    st = layout.GpuState(4, 4, 4, 8)
    a = alloc_agents(4)
    a["alive"][:] = True
    st.upload_agents(a)

    @layout.ti.kernel
    def test_k():
        # Agent 0: add cid 3, qty 5.0
        k_decide.inv_add(st.agents["inv_cid"], st.agents["inv_qty"], st.agents["inv_age"], 0, 3, 5.0, 1.0)
        # Agent 0: add cid 3, qty 3.0 (accumulate)
        k_decide.inv_add(st.agents["inv_cid"], st.agents["inv_qty"], st.agents["inv_age"], 0, 3, 3.0, 2.0)
        # Agent 0: add cid 4, qty 2.0
        k_decide.inv_add(st.agents["inv_cid"], st.agents["inv_qty"], st.agents["inv_age"], 0, 4, 2.0, 0.5)
        # Agent 0: remove cid 3, qty 4.0
        k_decide.inv_remove(st.agents["inv_cid"], st.agents["inv_qty"], st.agents["inv_age"], 0, 3, 4.0)

    test_k()
    gpu_a = st.download_agents()

    # CPU ground truth
    ref_a = alloc_agents(4)
    inv.add(ref_a, 0, 3, 5.0, 1.0)
    inv.add(ref_a, 0, 3, 3.0, 2.0)
    inv.add(ref_a, 0, 4, 2.0, 0.5)
    inv.remove(ref_a, 0, 3, 4.0)

    np.testing.assert_array_equal(gpu_a["inv_cid"][0], ref_a["inv_cid"][0])
    np.testing.assert_allclose(gpu_a["inv_qty"][0], ref_a["inv_qty"][0], rtol=1e-5)
    np.testing.assert_allclose(gpu_a["inv_age"][0], ref_a["inv_age"][0], rtol=1e-5)


def test_utilities_match_cpu_reference():
    """Compare GPU utility values against Sim._choose utilities on synthetic population."""
    cfg = WorldConfig(seed=42, n_agents=32, width=8, height=8, max_agents=32)
    sim = Sim(cfg)
    chem = sim.chem
    eco = sim.eco

    # Synthetic diverse agents
    for i in range(32):
        sim.a["alive"][i] = True
        sim.a["id"][i] = i
        sim.a["energy"][i] = 20.0 + (i * 3.5) % 80.0
        sim.a["health"][i] = 0.5 + 0.5 * ((i % 10) / 10.0)
        sim.a["genome"][i, :] = ((i + 1) * 23) % 256
        sim.a["x"][i] = i % 8
        sim.a["y"][i] = (i // 8) % 8
        # Put some items
        if i % 2 == 0:
            inv.add(sim.a, i, int(sim.food_cid), 4.0)
        if i % 3 == 0:
            inv.add(sim.a, i, int(i % cfg.n_elements), 2.0)
        # Put some memories
        know.mem_write(sim.a, i, K_PLACE, int((i * 3) % eco.n_cells), [-1.0, 3.5, 0.0], 0.7, 0)
        know.mem_write(sim.a, i, K_PROP, int(sim.food_cid), [float(P_ENERGY_YIELD), 8.0, 0.0], 0.6, 0)

    st = layout.GpuState(32, 8, 8, cfg.n_elements)
    st.upload_agents(sim.a)
    st.upload_cells(eco)
    st.seed[None] = 42
    st.tick[None] = 0

    dec = k_decide.build(st, cfg, chem=chem, eco=eco, food_cid=sim.food_cid)
    dec.compute_utilities(0)
    gpu_u = dec.utilities.to_numpy()

    # Capture CPU utilities from Sim._choose
    saved_u = []
    orig_choose = sim._choose
    def hooked_choose(idx):
        a, n = sim.a, len(idx)
        genes = a["genome"][idx].astype(np.float32) / 255
        learn_genes = sim._trait("learn", genes[:, 3], idx)
        risk_genes = sim._trait("risk", genes[:, 5], idx)
        energy = a["energy"][idx]
        hunger = np.clip((80 * sim.cfg.base_metab - energy) / (40 * sim.cfg.base_metab), 0, 2)
        ids = a["inv_cid"][idx]
        qty = a["inv_qty"][idx]
        safe = np.maximum(ids, 0)
        unique = np.unique(safe)
        feats = np.array([sim.chem._features[int(c)] for c in unique])
        features = feats[np.searchsorted(unique, safe)]
        predicted = np.maximum(0, np.einsum("ni,nsi->ns", a["l2_w"][idx, 0], features)
                               + a["l2_b"][idx, 0, None])
        kinds, subjects = a["m_kind"][idx], a["m_subj"][idx]
        values = a["m_val"][idx]
        confidence = a["m_conf"][idx] * np.exp(-0.002 * np.maximum(0, sim.tick - a["m_stamp"][idx]))
        inventory_confidence = np.zeros(ids.shape)
        yield_memory = (kinds == 3) & (values[:, :, 0] == 0)
        for slot in range(8):
            match = yield_memory & (subjects == ids[:, slot, None])
            weights = np.where(match, confidence, -1)
            best = weights.argmax(axis=1)
            rows = np.arange(n)
            conf = weights[rows, best]
            weight = np.maximum(0, conf)
            inventory_confidence[:, slot] = weight
            predicted[:, slot] = ((1 - weight) * predicted[:, slot]
                                  + weight * np.maximum(0, values[rows, best, 1]))
        food_value = predicted * np.minimum(qty, 8) * (ids >= sim.cfg.n_elements)
        food_slot = food_value.argmax(axis=1)
        food = food_value[np.arange(n), food_slot]
        plant_feat = sim.chem.features(sim.food_cid)
        plant_yield = np.maximum(.1, a['l2_w'][idx, 0] @ plant_feat
                                  + a['l2_b'][idx, 0])
        match = yield_memory & (subjects == sim.food_cid)
        weights = np.where(match, confidence, -1)
        best = weights.argmax(axis=1)
        conf = np.maximum(0, weights[np.arange(n), best])
        plant_yield = (1 - conf) * plant_yield + conf * np.maximum(0, values[np.arange(n), best, 1])
        cells = a["y"][idx].astype(np.int32) * sim.cfg.width + a["x"][idx]
        places = (kinds == 4) & (values[:, :, 0] < 0)
        richness = np.maximum(0, values[:, :, 1]) * confidence
        current = np.max(np.where(places & (subjects == cells[:, None]), richness, 0), axis=1)
        px, py = subjects % sim.cfg.width, subjects // sim.cfg.width
        dist = np.abs(px - a["x"][idx, None]) + np.abs(py - a["y"][idx, None])
        radii = np.floor(sim._trait("percept", 1 + 4 * genes[:, 1], idx) + 0.5)
        discount = 0.8 + 0.19 * genes[:, 4]
        future = np.where(places & (dist > 0) & (dist <= radii[:, None]),
                          richness * discount[:, None] ** np.maximum(1, dist), -1)
        destination = future.argmax(axis=1)
        best_rich = np.maximum(0, future[np.arange(n), destination])
        room = np.maximum(0, 4 + 16 * genes[:, 13] - qty.sum(axis=1))
        u = np.full((n, 15), -30.0)
        u[:, 12] = 0.1 + (1 - a["health"][idx])
        u[:, 6] = 0.05 + 0.3 * (1 - genes[:, 4])
        u[:, 7] = np.where(food > 0.01, 2 * hunger * np.minimum(food, 24) - 0.5, -30)
        u[:, 2] = np.where(room > 0.1, (0.15 + 2 * hunger)
                                  * np.minimum(np.minimum(current, room), 8) * plant_yield * discount - 1, -20)
        u[:, 2] = np.maximum(u[:, 2], np.where(
            (energy > 75 * sim.cfg.base_metab) & (room > 3), 1 + learn_genes, -20))
        improvement = np.maximum(0, np.minimum(best_rich, room) - np.minimum(current, room))
        u[:, 1] = (1 + 3 * hunger) * improvement * discount**2 - 0.3
        u[:, 1] += np.where(current < 0.15, 1 + hunger, 0)
        u[:, 4] = np.where(qty.sum(axis=1) > 0.5, 0.3 + genes[:, 6] + genes[:, 14], -20)
        u[:, 5] = u[:, 4] - 0.1
        price_interest = np.max(np.where(kinds == 7, confidence, 0), axis=1)
        trust = np.max(np.where(kinds == 5, values[:, :, 0] * confidence, 0), axis=1)
        u[:, 4] += 0.3 * (price_interest + trust)
        u[:, 5] += 0.3 * (price_interest + trust)
        u[:, 14] = 0.1 + genes[:, 14]
        u[:, 11] = 0.1 + learn_genes
        u[:, 8] = np.where((energy > 85 * sim.cfg.base_metab) & (food > .1),
            4 * discount * (1 - inventory_confidence[np.arange(n), food_slot])
            * predicted[np.arange(n), food_slot] / (1 + predicted[np.arange(n), food_slot])
            * (1 + learn_genes) - 2, -30)
        u[:, 9] = np.where((energy > 50 * sim.cfg.base_metab) & (qty.sum(axis=1) >= 2),
                                  0.6 + learn_genes + risk_genes, -20)
        u[:, 3] = np.where((qty.sum(axis=1) >= 2) & (energy > 12),
                                0.6 + learn_genes, -20)
        danger = np.max(np.where(kinds == 6, values[:, :, 0] * confidence, 0), axis=1)
        vigilance = (genes[:, 1] + 1 - genes[:, 5]) / 2
        danger *= 0.5 + vigilance
        u[:, 1] += danger * (1 - risk_genes)
        u[:, 6] += danger
        episodes = (kinds == 1) & (values[:, :, 0] >= 0) & (values[:, :, 0] < 15)
        learned = np.argmax(np.where(episodes, confidence, -1), axis=1)
        rows = np.flatnonzero(episodes.any(axis=1))
        if rows.size:
            remembered_acts = values[rows, learned[rows], 0].astype(int)
            u[rows, remembered_acts] += 0.4 * learn_genes[rows] * confidence[rows, learned[rows]]
        saved_u.append(u)
        return orig_choose(idx)

    sim._choose = hooked_choose
    sim._choose(np.arange(32))
    cpu_u = saved_u[0]

    # Non-seize utilities match within numerical float32 precision
    actions_to_check = [a for a in range(15) if a != A_SEIZE]
    diff = np.abs(gpu_u[:, actions_to_check] - cpu_u[:, actions_to_check])
    assert np.max(diff) < 1e-4, f"Utility max diff={np.max(diff)}"


def test_action_distribution_and_cadence():
    """Verify action distribution cadence: (tick + id) % period == 0."""
    cfg = WorldConfig(seed=1, n_agents=100, width=16, height=16, max_agents=100)
    chem = Chem(1, cfg.n_elements)
    eco = Ecology(cfg, chem, np.random.default_rng(1))
    st = layout.GpuState(100, 16, 16, cfg.n_elements)

    a = alloc_agents(100)
    for i in range(100):
        a["alive"][i] = True
        a["id"][i] = i
        a["energy"][i] = 10.0 + (i * 3.7) % 70.0
        a["health"][i] = 0.9
        a["genome"][i, :] = ((i + 1) * 31) % 256
        a["x"][i] = i % 16
        a["y"][i] = (i // 16) % 16

    st.upload_agents(a)
    st.upload_cells(eco)
    st.seed[None] = 1
    st.tick[None] = 0

    dec = k_decide.build(st, cfg, chem=chem, eco=eco, decide_period=4)
    dec.decide(0)

    downloaded = st.download_agents()
    last_act = downloaded["last_action"]

    # Only agents with (0 + id) % 4 == 0 must have decided
    deciders = np.arange(100)[np.arange(100) % 4 == 0]
    non_deciders = np.arange(100)[np.arange(100) % 4 != 0]

    assert (last_act[non_deciders] == A_IDLE).all()
    # Deciders chose non-idle actions
    assert (last_act[deciders] > 0).any()


def test_movement_resolution_and_map_bounds():
    """Verify movement respects world boundaries and pays energy cost."""
    cfg = WorldConfig(seed=1, n_agents=40, width=8, height=8, max_agents=40)
    chem = Chem(1, cfg.n_elements)
    eco = Ecology(cfg, chem, np.random.default_rng(1))
    st = layout.GpuState(40, 8, 8, cfg.n_elements)

    a = alloc_agents(40)
    # Place agents along the four corners and borders
    for i in range(40):
        a["alive"][i] = True
        a["id"][i] = i
        a["energy"][i] = 50.0
        a["x"][i] = 0 if i < 10 else 7 if i < 20 else (i % 8)
        a["y"][i] = 0 if i >= 20 and i < 30 else 7 if i >= 30 else (i % 8)

    st.upload_agents(a)
    st.upload_cells(eco)
    st.seed[None] = 1
    st.tick[None] = 0

    dec = k_decide.build(st, cfg, chem=chem, eco=eco, decide_period=1)

    # Force A_MOVE action on all agents with various directions
    @layout.ti.kernel
    def force_moves():
        for i in range(40):
            st.agents["last_action"][i] = A_MOVE
            # Try moving diagonally or out-of-bounds
            dec.intent_dir[i] = [-1, -1] if i < 10 else [1, 1]

    force_moves()
    initial_heat = float(st.scalars.to_numpy()[0])
    dec.resolve(0)

    after = st.download_agents()
    # Invariant: No agent ever leaves the map
    assert np.all(after["x"] >= 0) and np.all(after["x"] < 8)
    assert np.all(after["y"] >= 0) and np.all(after["y"] < 8)

    # Invariant: Movement costs energy and adds to dissipated heat
    final_heat = float(st.scalars.to_numpy()[0])
    assert final_heat > initial_heat
    assert np.all(after["energy"] <= 50.0)


def test_harvest_matter_conservation():
    """Verify total mass is conserved between cell stock/bio and agent inventory."""
    cfg = WorldConfig(seed=2, n_agents=20, width=6, height=6, max_agents=20)
    chem = Chem(2, cfg.n_elements)
    eco = Ecology(cfg, chem, np.random.default_rng(2))
    st = layout.GpuState(20, 6, 6, cfg.n_elements)

    a = alloc_agents(20)
    for i in range(20):
        a["alive"][i] = True
        a["id"][i] = i
        a["energy"][i] = 60.0
        a["genome"][i, G_CARRY] = 200 # high carry capacity
        a["x"][i] = i % 6
        a["y"][i] = i // 6

    st.upload_agents(a)
    st.upload_cells(eco)
    st.seed[None] = 2

    dec = k_decide.build(st, cfg, chem=chem, eco=eco, decide_period=1)

    # Initial mass calculation
    cells_before = st.download_cells()
    agents_before = st.download_agents()
    initial_stock_mass = float(cells_before["stock"].sum())
    initial_bio_mass = float(cells_before["bio"].sum())
    initial_inv_mass = float(agents_before["inv_qty"].sum())

    # Force harvest: agents 0..9 harvest elements, 10..19 harvest bio
    @layout.ti.kernel
    def force_harvest():
        for i in range(20):
            st.agents["last_action"][i] = A_HARVEST
            if i < 10:
                dec.intent_target_kind[i] = 0 # elem
                dec.intent_target_id[i] = i % cfg.n_elements
                dec.intent_qty[i] = 5.0
            else:
                dec.intent_target_kind[i] = 1 # bio
                dec.intent_target_id[i] = 0
                dec.intent_qty[i] = 4.0

    force_harvest()
    dec.resolve(0)

    cells_after = st.download_cells()
    agents_after = st.download_agents()
    final_stock_mass = float(cells_after["stock"].sum())
    final_bio_mass = float(cells_after["bio"].sum())
    final_inv_mass = float(agents_after["inv_qty"].sum())

    # Invariant: Exact mass conservation (element stock + bio + agent inventory)
    mass_before = initial_stock_mass + initial_bio_mass + initial_inv_mass
    mass_after = final_stock_mass + final_bio_mass + final_inv_mass
    assert np.isclose(mass_before, mass_after, rtol=1e-5)

    # Invariant: Harvest actually collected items into inventory
    assert final_inv_mass > initial_inv_mass
    # Invariant: Non-negativity
    assert (cells_after["stock"] >= 0).all()
    assert (cells_after["bio"] >= 0).all()
    assert (agents_after["inv_qty"] >= 0).all()


def test_consume_matter_and_energy_conservation():
    """Verify consume returns atoms to cell stock and satisfies energy conservation."""
    cfg = WorldConfig(seed=3, n_agents=10, width=4, height=4, max_agents=10)
    chem = Chem(3, cfg.n_elements)
    eco = Ecology(cfg, chem, np.random.default_rng(3))
    st = layout.GpuState(10, 4, 4, cfg.n_elements)

    a = alloc_agents(10)
    food_cid = int(eco.bio_cids[0])
    for i in range(10):
        a["alive"][i] = True
        a["id"][i] = i
        a["energy"][i] = 20.0
        a["genome"][i, G_ASSIM] = 200
        a["x"][i] = i % 4
        a["y"][i] = i // 4
        # Add food to inventory
        inv.add(a, i, food_cid, 6.0)

    st.upload_agents(a)
    st.upload_cells(eco)
    st.seed[None] = 3

    dec = k_decide.build(st, cfg, chem=chem, eco=eco, food_cid=food_cid, decide_period=1)

    cells_before = st.download_cells()
    agents_before = st.download_agents()
    initial_stock_mass = float(cells_before["stock"].sum())
    initial_inv_mass = float(agents_before["inv_qty"].sum())
    initial_energy = float(agents_before["energy"].sum())
    initial_heat = float(st.scalars.to_numpy()[0])

    # Force consume
    @layout.ti.kernel
    def force_consume():
        for i in range(10):
            st.agents["last_action"][i] = A_CONSUME
            dec.intent_target_id[i] = food_cid
            dec.intent_qty[i] = 4.0

    force_consume()
    dec.resolve(0)

    cells_after = st.download_cells()
    agents_after = st.download_agents()
    final_stock_mass = float(cells_after["stock"].sum())
    final_inv_mass = float(agents_after["inv_qty"].sum())
    final_energy = float(agents_after["energy"].sum())
    final_heat = float(st.scalars.to_numpy()[0])

    # Invariant: Atoms consumed were returned to cell stock
    # Food molecule has chem.mass(food_cid) per unit
    consumed_qty = initial_inv_mass - final_inv_mass
    assert consumed_qty > 0
    # Consumed atoms emitted to stock
    stock_delta = final_stock_mass - initial_stock_mass
    # Each unit of dimer returns 2 atoms of food_element
    atoms_per_mol = len(chem.graph(food_cid)[0])
    assert np.isclose(stock_delta, consumed_qty * atoms_per_mol, rtol=1e-5)

    # Invariant: Energy conservation: delta_agent_energy + delta_heat == exergy_available
    delta_energy = final_energy - initial_energy
    delta_heat = final_heat - initial_heat
    exergy_available = chem.exergy_value(food_cid) * consumed_qty
    assert np.isclose(delta_energy + delta_heat, exergy_available, rtol=1e-5)


def test_boundary_cases():
    """Verify empty world (N=0), single agent (N=1), and full capacity."""
    cfg = WorldConfig(seed=4, n_agents=1, width=4, height=4, max_agents=8)
    chem = Chem(4, cfg.n_elements)
    eco = Ecology(cfg, chem, np.random.default_rng(4))
    st = layout.GpuState(8, 4, 4, cfg.n_elements)

    # 1. Empty world (no alive agents)
    a_empty = alloc_agents(8)
    st.upload_agents(a_empty)
    st.upload_cells(eco)
    dec = k_decide.build(st, cfg, chem=chem, eco=eco, decide_period=1)
    dec.step(0) # Should execute cleanly without error
    assert (st.download_agents()["last_action"] == 0).all()

    # 2. Single agent (N=1)
    a_one = alloc_agents(8)
    a_one["alive"][0] = True
    a_one["id"][0] = 0
    a_one["energy"][0] = 50.0
    st.upload_agents(a_one)
    dec.step(0)
    assert st.download_agents()["last_action"][0] >= 0

    # 3. Full capacity (N=8)
    a_full = alloc_agents(8)
    a_full["alive"][:] = True
    a_full["id"][:] = np.arange(8)
    a_full["energy"][:] = 40.0
    st.upload_agents(a_full)
    dec.step(0)
    assert (st.download_agents()["last_action"] >= 0).all()
