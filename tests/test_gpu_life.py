import numpy as np
import pytest
from gpu import layout, k_life
from thermobox.contracts import (
    alloc_agents,
    WorldConfig,
    G_METAB,
    G_FECUND,
    G_LONGEV,
    G_TOXRES,
    N_GENES,
    CELL_WASTE_SLOTS,
)
from thermobox import genetics


@pytest.fixture(scope="module")
def taichi_cpu():
    layout.init("cpu")


def test_trait_and_gene_cost_exactness(taichi_cpu):
    """Verify constant tables match thermobox.genetics exactly."""
    rng = np.random.default_rng(42)
    genomes = rng.integers(0, 256, size=(100, N_GENES), dtype=np.uint8)

    # Test all 16 traits on each genome
    for g in range(N_GENES):
        for i in range(100):
            ref = genetics.trait(genomes[i], g)
            got = k_life.trait(genomes[i], g)
            assert np.isclose(ref, got, rtol=1e-5, atol=1e-6)

    # Test gene cost
    ref_cost = genetics.gene_cost(genomes)
    got_cost = k_life.gene_cost(genomes)
    assert np.allclose(ref_cost, got_cost, rtol=1e-5, atol=1e-6)


def test_bin_agents_valid_permutation(taichi_cpu):
    """Verify bin_agents produces a valid CSR permutation matching agent cells."""
    width, height = 8, 8
    n_cap = 200
    cfg = WorldConfig(seed=1, width=width, height=height, max_agents=n_cap)
    st = layout.GpuState(n_cap, width, height, cfg.n_elements)

    a = alloc_agents(n_cap)
    # Scatter 80 alive agents across cells
    alive_indices = np.random.default_rng(123).choice(n_cap, size=80, replace=False)
    a["alive"][alive_indices] = True
    rng = np.random.default_rng(456)
    xs = rng.integers(0, width, size=n_cap, dtype=np.int16)
    ys = rng.integers(0, height, size=n_cap, dtype=np.int16)
    a["x"] = xs
    a["y"] = ys
    st.upload_agents(a)

    life = k_life.build(st, cfg)
    life.bin_agents()

    c_start = st.cell_start.to_numpy()
    c_agents = st.cell_agents.to_numpy()
    n_cells = width * height

    # 1. Monotone non-decreasing and bounds
    assert c_start[0] == 0
    assert c_start[n_cells] == len(alive_indices)
    assert np.all(np.diff(c_start) >= 0)
    assert st.counters[0] == len(alive_indices)

    # 2. Valid permutation of alive agents: exactly one copy of each alive agent
    binned_agents = c_agents[: len(alive_indices)]
    assert len(set(binned_agents)) == len(alive_indices)
    assert set(binned_agents) == set(alive_indices)

    # 3. Every agent is placed in its correct cell bucket
    for c in range(n_cells):
        start, end = c_start[c], c_start[c + 1]
        for idx in range(start, end):
            ag = c_agents[idx]
            expected_cell = ys[ag] * width + xs[ag]
            assert expected_cell == c


def test_bin_agents_boundary_cases(taichi_cpu):
    """Test bin_agents with empty world, N=1, and full capacity."""
    width, height = 4, 4
    n_cap = 16
    cfg = WorldConfig(seed=1, width=width, height=height, max_agents=n_cap)
    st = layout.GpuState(n_cap, width, height, cfg.n_elements)
    life = k_life.build(st, cfg)

    # Case A: Empty world (0 alive)
    a = alloc_agents(n_cap)
    st.upload_agents(a)
    life.bin_agents()
    assert (st.cell_start.to_numpy() == 0).all()
    assert st.counters[0] == 0

    # Case B: N = 1 agent at cell (x=2, y=3)
    a["alive"][5] = True
    a["x"][5] = 2
    a["y"][5] = 3
    target_cell = 3 * width + 2
    st.upload_agents(a)
    life.bin_agents()
    c_start = st.cell_start.to_numpy()
    assert c_start[width * height] == 1
    assert c_start[target_cell + 1] - c_start[target_cell] == 1
    assert st.cell_agents[0] == 5
    assert st.counters[0] == 1

    # Case C: Full capacity (all slots alive)
    a["alive"][:] = True
    a["x"][:] = 1
    a["y"][:] = 1
    st.upload_agents(a)
    life.bin_agents()
    c_start = st.cell_start.to_numpy()
    assert c_start[width * height] == n_cap
    assert set(st.cell_agents.to_numpy()[:n_cap]) == set(range(n_cap))


def test_energy_conservation_across_births(taichi_cpu):
    """Verify energy conservation across births: parent loss == child gain + dissipated heat."""
    width, height = 4, 4
    n_cap = 20
    cfg = WorldConfig(seed=10, width=width, height=height, max_agents=n_cap, base_metab=1.0)
    st = layout.GpuState(n_cap, width, height, cfg.n_elements)

    a = alloc_agents(n_cap)
    # Put 5 fertile parents in cell (1, 1)
    for i in range(5):
        a["alive"][i] = True
        a["id"][i] = i + 1
        a["health"][i] = 1.0
        a["x"][i] = 1
        a["y"][i] = 1
        a["energy"][i] = 100.0  # high energy
        a["age_ticks"][i] = 200  # mature
        a["genome"][i, G_FECUND] = 255  # maximum fecundity

    st.upload_agents(a)
    st.seed[None] = 999
    st.scalars[0] = 0.0  # heat dissipated
    st.counters[1] = 0  # births

    life = k_life.build(st, cfg)
    life.bin_agents()

    energy_before = float(st.agents["energy"].to_numpy().sum())
    heat_before = float(st.scalars[0])

    # Run births until at least one birth occurs
    for tick in range(1, 100):
        life.births(tick)
        if int(st.counters[1]) > 0:
            break

    energy_after = float(st.agents["energy"].to_numpy().sum())
    heat_after = float(st.scalars[0])
    births_count = int(st.counters[1])

    assert births_count > 0, "At least one birth should occur with max fecundity and 100 energy"

    # For each birth:
    # Parent loses CHILD_ENDOWMENT + BIRTH_COST = 24 + 2 = 26
    # Child gains CHILD_ENDOWMENT = 24
    # Heat increases by BIRTH_COST = 2
    # Total energy before == Total energy after + Heat dissipated
    delta_energy = energy_before - energy_after
    delta_heat = heat_after - heat_before

    assert np.isclose(delta_heat, births_count * genetics.BIRTH_COST * cfg.base_metab, rtol=1e-4)
    assert np.isclose(delta_energy, delta_heat, rtol=1e-4)
    assert np.isclose(energy_before + heat_before, energy_after + heat_after, rtol=1e-4)


def test_free_list_never_double_allocates(taichi_cpu):
    """Verify device free-list never double-allocates even when birth demand exceeds free slots."""
    width, height = 4, 4
    n_cap = 10
    cfg = WorldConfig(seed=20, width=width, height=height, max_agents=n_cap, base_metab=1.0)
    st = layout.GpuState(n_cap, width, height, cfg.n_elements)

    a = alloc_agents(n_cap)
    # Fill 7 slots with parents, leaving only 3 free slots (7, 8, 9)
    for i in range(7):
        a["alive"][i] = True
        a["id"][i] = i + 1
        a["health"][i] = 1.0
        a["x"][i] = 0
        a["y"][i] = 0
        a["energy"][i] = 120.0
        a["age_ticks"][i] = 500
        a["genome"][i, G_FECUND] = 255

    st.upload_agents(a)
    st.seed[None] = 42
    st.counters[1] = 0

    life = k_life.build(st, cfg)
    assert life.free_count() == 3

    life.bin_agents()
    life.births(1)

    alive_now = np.flatnonzero(st.agents["alive"].to_numpy() != 0)
    # Number of alive agents cannot exceed capacity (10)
    assert len(alive_now) <= 10
    # Every alive agent index is unique (no duplicate slot allocation)
    assert len(set(alive_now)) == len(alive_now)
    assert life.free_count() >= 0

    # Born children must have distinct IDs
    child_ids = [int(st.agents["id"][idx]) for idx in alive_now if idx >= 7]
    assert len(set(child_ids)) == len(child_ids)


def test_genome_statistics_crossover_and_mutation(taichi_cpu):
    """Verify genome crossover has ~50% bit distribution and mutation rates match CPU genetics."""
    n_trials = 2000
    g_zero = np.zeros(N_GENES, dtype=np.uint8)
    g_ones = np.full(N_GENES, 0xFF, dtype=np.uint8)

    # 1. Test crossover distribution
    co_result = k_life.crossover_batch(g_zero, g_ones, n_trials, seed=123, tick=1)
    co_bits = np.unpackbits(co_result)
    bit_mean = float(co_bits.mean())
    # Expected fair coin per bit ~0.50
    assert 0.48 < bit_mean < 0.52, f"Crossover bit mean expected ~0.5, got {bit_mean:.4f}"

    # 2. Test asexual mutation rate (0.008)
    asex_result = k_life.mutate_batch(g_zero, genetics.ASEXUAL_MUTATION_RATE, n_trials, seed=456, tick=1)
    asex_bits = np.unpackbits(asex_result)
    asex_rate = float(asex_bits.mean())
    # Expected rate 0.008: in 2000*16*8 = 256,000 bits, ~2048 flips
    assert 0.0065 < asex_rate < 0.0095, f"Asexual mutation rate expected ~0.008, got {asex_rate:.5f}"

    # 3. Test sexual mutation rate (0.004)
    sex_result = k_life.mutate_batch(g_zero, genetics.MUTATION_RATE, n_trials, seed=789, tick=1)
    sex_bits = np.unpackbits(sex_result)
    sex_rate = float(sex_bits.mean())
    # Expected rate 0.004: in 256,000 bits, ~1024 flips
    assert 0.0030 < sex_rate < 0.0050, f"Sexual mutation rate expected ~0.004, got {sex_rate:.5f}"


def test_birth_knowledge_inheritance_in_simulation(taichi_cpu):
    """Verify births in simulation inherit ~30% knowledge with conf*0.6 and hops+1."""
    width, height = 4, 4
    n_cap = 200
    cfg = WorldConfig(seed=888, width=width, height=height, max_agents=n_cap)
    st = layout.GpuState(n_cap, width, height, cfg.n_elements)

    a = alloc_agents(n_cap)
    # Populate 50 fertile parents in cell (0, 0)
    for i in range(50):
        a["alive"][i] = True
        a["id"][i] = i + 1
        a["energy"][i] = 200.0
        a["health"][i] = 1.0
        a["age_ticks"][i] = 500
        a["genome"][i, G_FECUND] = 255
        # Fill all 32 knowledge slots with conf=1.0, hops=0
        for s in range(32):
            a["m_kind"][i, s] = 1
            a["m_subj"][i, s] = s
            a["m_conf"][i, s] = 1.0
            a["m_hops"][i, s] = 0

    st.upload_agents(a)
    st.seed[None] = 555
    st.counters[1] = 0

    life = k_life.build(st, cfg)
    life.bin_agents()

    # Run several ticks to produce births
    for tick in range(1, 15):
        life.births(tick)

    births_count = int(st.counters[1])
    assert births_count > 0, "Expected multiple births from 50 fertile parents"

    alive = st.agents["alive"].to_numpy()
    m_conf = st.agents["m_conf"].to_numpy()
    m_hops = st.agents["m_hops"].to_numpy()
    m_kind = st.agents["m_kind"].to_numpy()

    # Inspect children (slots 50 to n_cap-1)
    inherited_counts = []
    for idx in range(50, n_cap):
        if alive[idx]:
            # Count inherited slots
            slots = np.flatnonzero(m_kind[idx] != 0)
            inherited_counts.append(len(slots))
            for s in slots:
                assert np.isclose(m_conf[idx, s], 0.6, rtol=1e-4), "Inherited conf must be 0.6"
                assert m_hops[idx, s] == 1, "Inherited hops must be original + 1"

    mean_inherited = np.mean(inherited_counts)
    # ~30% of 32 slots is ~9.6 slots
    assert 6.0 <= mean_inherited <= 13.0, f"Expected ~30% inheritance (~9.6 slots), got {mean_inherited:.2f}"


def test_metabolism_and_senescence_death(taichi_cpu):
    """Verify metabolism deducts energy, dissipates heat, and senescence kills old agents."""
    width, height = 4, 4
    n_cap = 10
    cfg = WorldConfig(seed=55, width=width, height=height, max_agents=n_cap, base_metab=1.0)
    st = layout.GpuState(n_cap, width, height, cfg.n_elements)

    a = alloc_agents(n_cap)
    # Agent 0: healthy young adult
    a["alive"][0] = True
    a["id"][0] = 1
    a["energy"][0] = 50.0
    a["health"][0] = 1.0
    a["age_ticks"][0] = 10
    a["genome"][0, G_METAB] = 128  # trait ~ 1.0
    a["sat"][0, :] = 1.0

    # Agent 1: near-death from extreme old age
    a["alive"][1] = True
    a["id"][1] = 2
    a["energy"][1] = 10.0
    a["health"][1] = 1.0
    a["age_ticks"][1] = 100000  # age >> lifespan
    a["inv_cid"][1, 0] = 0
    a["inv_qty"][1, 0] = 5.0

    st.upload_agents(a)
    st.scalars[0] = 0.0  # heat
    st.scalars[1] = 0.0  # mass emitted
    st.counters[2] = 0  # deaths

    life = k_life.build(st, cfg)
    life.metabolism(1)

    alive = st.agents["alive"].to_numpy()
    energy = st.agents["energy"].to_numpy()
    sat = st.agents["sat"].to_numpy()
    heat = float(st.scalars[0])
    deaths = int(st.counters[2])

    # Agent 0 stayed alive, paid metabolism cost, sat reduced by 0.99
    assert alive[0] == 1
    assert 0 < energy[0] < 50.0
    assert np.isclose(sat[0, 0], 0.99, rtol=1e-5)
    assert heat > 0.0

    # Agent 1 died from senescence
    assert alive[1] == 0
    assert deaths >= 1
    # Dropped inventory was emitted
    assert float(st.scalars[1]) >= 5.0
    # Slot 1 is now on the free list
    assert 1 in life.free_list.to_numpy()[: life.free_count()]
