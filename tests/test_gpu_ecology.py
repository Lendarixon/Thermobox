"""Unit and acceptance tests for Taichi GPU Ecology (Card G1).

Hard rules:
- Taichi CPU backend only (layout.init("cpu"))
- Verification against thermobox/ecology.py CPU reference
- Mass conservation, no negative values, boundary cases
- 200 ticks comparison vs CPU Ecology within 1e-4 relative tolerance
"""
import numpy as np
import pytest
import taichi as ti

from gpu import layout, k_ecology
from thermobox.chem import Chem
from thermobox.contracts import CELL_WASTE_SLOTS, P_TOXICITY, WorldConfig
from thermobox.ecology import Ecology


def setup_module():
    layout.init("cpu")


def make_eco_and_gpu(seed=42, width=4, height=3, n_elements=8):
    cfg = WorldConfig(seed=seed, width=width, height=height, n_elements=n_elements)
    chem = Chem(seed, cfg.n_elements)
    rng = np.random.default_rng(seed)
    eco = Ecology(cfg, chem, rng)

    st = layout.GpuState(n_cap=100, width=width, height=height, n_elements=n_elements)
    st.upload_cells(eco)

    gpu_eco = k_ecology.build(st, cfg, chem=chem, eco=eco)
    return eco, gpu_eco, st, chem, cfg


def element_totals(st, chem, cfg, bio_cids):
    """Sum total atoms of each element across stock, waste, and biomass in GpuState."""
    stock = st.cells["stock"].to_numpy()
    bio = st.cells["bio"].to_numpy()
    cids = st.cells["waste_cid"].to_numpy()
    qtys = st.cells["waste_qty"].to_numpy()

    totals = stock.sum(axis=0, dtype=np.float64)
    for c in range(st.n_cells):
        for cid, qty in zip(cids[c], qtys[c]):
            if cid >= 0 and qty > 0:
                totals += np.bincount(chem.graph(int(cid))[0], minlength=cfg.n_elements) * float(qty)
        for kind, cid in enumerate(bio_cids):
            totals += np.bincount(chem.graph(int(cid))[0], minlength=cfg.n_elements) * float(bio[c, kind])
    return totals


def test_harvest_and_limits():
    eco, gpu, st, chem, cfg = make_eco_and_gpu(seed=101, width=2, height=2)

    initial_stock = float(st.cells["stock"].to_numpy()[0, 1])
    assert initial_stock > 0

    # Harvest partial amount
    taken = gpu.harvest(0, 1, 1.0)
    assert taken == pytest.approx(min(1.0, initial_stock))
    assert st.cells["stock"].to_numpy()[0, 1] == pytest.approx(initial_stock - taken)

    # Harvest vastly more than remaining
    rem = float(st.cells["stock"].to_numpy()[0, 1])
    taken2 = gpu.harvest(0, 1, rem + 1e6)
    assert taken2 == pytest.approx(rem)
    assert st.cells["stock"].to_numpy()[0, 1] == 0.0

    # Subsequent harvest gives 0.0
    assert gpu.harvest(0, 1, 10.0) == 0.0

    # Bio harvest
    initial_bio = float(st.cells["bio"].to_numpy()[0, 0])
    taken_bio = gpu.harvest_bio(0, 0, 0.05)
    assert taken_bio == pytest.approx(min(0.05, initial_bio))
    assert st.cells["bio"].to_numpy()[0, 0] == pytest.approx(initial_bio - taken_bio)

    # Bio harvest over-request
    rem_bio = float(st.cells["bio"].to_numpy()[0, 0])
    taken_bio2 = gpu.harvest_bio(0, 0, rem_bio + 100.0)
    assert taken_bio2 == pytest.approx(rem_bio)
    assert st.cells["bio"].to_numpy()[0, 0] == 0.0
    assert gpu.harvest_bio(0, 0, 1.0) == 0.0

    # Invalid arguments
    with pytest.raises(ValueError):
        gpu.harvest(-1, 0, 1.0)
    with pytest.raises(ValueError):
        gpu.harvest(0, cfg.n_elements, 1.0)
    with pytest.raises(ValueError):
        gpu.harvest(0, 0, -1.0)
    with pytest.raises(ValueError):
        gpu.harvest_bio(0, 2, 1.0)


def test_atomic_concurrent_harvest():
    eco, gpu, st, chem, cfg = make_eco_and_gpu(seed=102, width=2, height=2)

    # Set stock in cell 0, element 0 to 100.0
    st.cells["stock"].to_numpy()
    stock_arr = np.zeros((4, 8), dtype=np.float32)
    stock_arr[0, 0] = 100.0
    st.cells["stock"].from_numpy(stock_arr)

    harvested_out = ti.field(ti.f32, shape=(100,))

    @ti.kernel
    def run_concurrent_harvests():
        for i in range(100):
            # 100 threads each trying to harvest 1.5 units from cell 0, elem 0
            harvested_out[i] = k_ecology.harvest(0, 0, 1.5)

    run_concurrent_harvests()

    got = harvested_out.to_numpy()
    total_harvested = got.sum()
    rem_stock = float(st.cells["stock"].to_numpy()[0, 0])

    assert rem_stock >= 0.0
    assert total_harvested == pytest.approx(100.0)
    assert rem_stock == pytest.approx(0.0)
    assert np.all(got >= 0.0)


def test_emit_and_eviction_mineralization():
    eco, gpu, st, chem, cfg = make_eco_and_gpu(seed=103, width=1, height=1)

    # Initial state clean
    st.cells["waste_cid"].from_numpy(np.full((1, CELL_WASTE_SLOTS), -1, dtype=np.int32))
    st.cells["waste_qty"].from_numpy(np.zeros((1, CELL_WASTE_SLOTS), dtype=np.float32))

    # Emit 4 different elements
    for cid, qty in enumerate([4.0, 1.0, 3.0, 2.0]):
        gpu.emit(0, cid, qty)

    cids = st.cells["waste_cid"].to_numpy()[0]
    qtys = st.cells["waste_qty"].to_numpy()[0]
    for cid in range(4):
        assert cid in cids
        slot = np.flatnonzero(cids == cid)[0]
        assert qtys[slot] == pytest.approx([4.0, 1.0, 3.0, 2.0][cid])

    # Now all 4 slots are full. Emitting a new element (cid=4) must evict lowest relevance.
    # Lowest quantity among elements is cid 1 (qty=1.0).
    before_totals = element_totals(st, chem, cfg, gpu.bio_cids)
    before_totals[4] += 7.0

    gpu.emit(0, 4, 7.0)

    after_totals = element_totals(st, chem, cfg, gpu.bio_cids)
    np.testing.assert_allclose(after_totals, before_totals, rtol=1e-5)

    cids_after = st.cells["waste_cid"].to_numpy()[0]
    assert 1 not in cids_after
    assert 4 in cids_after

    # Compound overflow also mineralizes its actual atoms into stock
    food = int(gpu.bio_cids[0])
    before_totals = element_totals(st, chem, cfg, gpu.bio_cids)
    food_atoms = np.bincount(chem.graph(food)[0], minlength=cfg.n_elements) * 5.0
    before_totals += food_atoms

    gpu.emit(0, food, 5.0)
    after_totals = element_totals(st, chem, cfg, gpu.bio_cids)
    np.testing.assert_allclose(after_totals, before_totals, rtol=1e-5)


@pytest.mark.parametrize("width,height", [(3, 3), (1, 4), (4, 1), (1, 1)])
def test_diffusion_no_wrap_and_conserves_waste(width, height):
    eco, gpu, st, chem, cfg = make_eco_and_gpu(seed=104, width=width, height=height)

    # Clear waste
    st.cells["waste_cid"].from_numpy(np.full((st.n_cells, CELL_WASTE_SLOTS), -1, dtype=np.int32))
    st.cells["waste_qty"].from_numpy(np.zeros((st.n_cells, CELL_WASTE_SLOTS), dtype=np.float32))

    gpu.emit(0, 0, 100.0)
    before_totals = element_totals(st, chem, cfg, gpu.bio_cids)

    gpu.diffuse()

    after_totals = element_totals(st, chem, cfg, gpu.bio_cids)
    np.testing.assert_allclose(after_totals, before_totals, rtol=1e-6)

    # Check non-wrapping neighbor distribution from cell 0
    y0, x0 = divmod(0, width)
    nbr_count = 0
    if x0 > 0: nbr_count += 1
    if x0 + 1 < width: nbr_count += 1
    if y0 > 0: nbr_count += 1
    if y0 + 1 < height: nbr_count += 1

    qtys = st.cells["waste_qty"].to_numpy().sum(axis=1)
    if nbr_count == 0:
        assert qtys[0] == pytest.approx(100.0)
    else:
        # Rate is 0.12, so cell 0 retains 88%, neighbors share 12%
        assert qtys[0] == pytest.approx(88.0, rel=1e-4)
        for c in range(1, st.n_cells):
            cy, cx = divmod(c, width)
            is_nbr = (abs(cx - x0) + abs(cy - y0) == 1)
            if is_nbr:
                assert qtys[c] == pytest.approx(12.0 / nbr_count, rel=1e-4)
            else:
                assert qtys[c] == 0.0


def test_toxicity_and_pollution_index():
    eco, gpu, st, chem, cfg = make_eco_and_gpu(seed=105, width=2, height=2)

    st.cells["waste_cid"].from_numpy(np.full((st.n_cells, CELL_WASTE_SLOTS), -1, dtype=np.int32))
    st.cells["waste_qty"].from_numpy(np.zeros((st.n_cells, CELL_WASTE_SLOTS), dtype=np.float32))

    assert gpu.toxicity(0) == 0.0
    assert gpu.pollution_index() == 0.0

    gpu.emit(0, 0, 2.0)
    gpu.emit(0, 1, 6.0)

    tox0 = chem.properties(0)[P_TOXICITY]
    tox1 = chem.properties(1)[P_TOXICITY]
    expected_cell0 = (2.0 * tox0 + 6.0 * tox1) / 8.0
    expected_poll = (2.0 * tox0 + 6.0 * tox1) / st.n_cells

    assert gpu.toxicity(0) == pytest.approx(expected_cell0, rel=1e-5)
    assert gpu.pollution_index() == pytest.approx(expected_poll, rel=1e-5)


def test_waste_to_host():
    eco, gpu, st, chem, cfg = make_eco_and_gpu(seed=106, width=4, height=4)

    # Empty world gives empty result
    st.cells["waste_cid"].from_numpy(np.full((st.n_cells, CELL_WASTE_SLOTS), -1, dtype=np.int32))
    st.cells["waste_qty"].from_numpy(np.zeros((st.n_cells, CELL_WASTE_SLOTS), dtype=np.float32))
    assert len(gpu.waste_to_host(10, 0.05)) == 0

    # Add waste to cells 3, 7, 12
    gpu.emit(3, 0, 0.1)
    gpu.emit(7, 1, 0.02)  # below 0.05 threshold
    gpu.emit(12, 2, 1.5)

    cells = gpu.waste_to_host(max_rows=10, threshold=0.05)
    assert set(cells) == {3, 12}

    # Test max_rows cap
    capped = gpu.waste_to_host(max_rows=1, threshold=0.05)
    assert len(capped) == 1
    assert capped[0] in {3, 12}


def test_regrowth_liebig_and_seed_influx():
    eco, gpu_lim, st_lim, chem, cfg = make_eco_and_gpu(seed=107, width=1, height=1)
    eco, gpu_rich, st_rich, chem, cfg = make_eco_and_gpu(seed=107, width=1, height=1)

    elem = 0
    cap0 = float(st_lim.cells["cap"].to_numpy()[0, elem])

    # Case 1: Liebig limiting controls growth
    stock_lim = st_lim.cells["stock"].to_numpy()
    stock_lim[0, elem] = 0.5 * cap0
    stock_lim[0, 1] = 0.0  # Limiter 1 is 0
    stock_lim[0, 2] = float(st_lim.cells["cap"].to_numpy()[0, 2])
    st_lim.cells["stock"].from_numpy(stock_lim)

    stock_rich = st_rich.cells["stock"].to_numpy()
    stock_rich[0, elem] = 0.5 * cap0
    stock_rich[0, 1] = float(st_rich.cells["cap"].to_numpy()[0, 1])
    stock_rich[0, 2] = float(st_rich.cells["cap"].to_numpy()[0, 2])
    st_rich.cells["stock"].from_numpy(stock_rich)

    initial_lim = float(st_lim.cells["stock"].to_numpy()[0, elem])
    initial_rich = float(st_rich.cells["stock"].to_numpy()[0, elem])

    gpu_lim.regrow()
    gpu_rich.regrow()

    growth_lim = float(st_lim.cells["stock"].to_numpy()[0, elem]) - initial_lim
    growth_rich = float(st_rich.cells["stock"].to_numpy()[0, elem]) - initial_rich
    assert growth_rich > 100 * growth_lim

    # Case 2: On empty stock, regrowth equals seed_rate * cap exactly without float cancellation
    st_empty = st_lim
    stock_empty = st_empty.cells["stock"].to_numpy()
    stock_empty.fill(0.0)
    st_empty.cells["stock"].from_numpy(stock_empty)
    gpu_lim.influx_total = 0.0

    gpu_lim.regrow()
    stock_after = st_empty.cells["stock"].to_numpy()
    assert np.all(stock_after > 0.0)
    expected_seed_elem0 = 1e-6 * cap0
    assert float(stock_after[0, elem]) == pytest.approx(expected_seed_elem0, rel=1e-5)
    assert gpu_lim.influx_total > 0.0


def test_biology_lotka_volterra_conservation():
    eco, gpu, st, chem, cfg = make_eco_and_gpu(seed=108, width=2, height=2)

    food_elem = gpu.food_element
    before_totals = element_totals(st, chem, cfg, gpu.bio_cids)

    # Run biology multiple steps
    for _ in range(20):
        gpu.biology()

    after_totals = element_totals(st, chem, cfg, gpu.bio_cids)
    np.testing.assert_allclose(after_totals, before_totals, rtol=1e-5)


def test_200_ticks_vs_cpu_ecology():
    """Exact comparison of 200 ticks against CPU Ecology on the same initial arrays."""
    seed = 42
    width, height, n_elements = 6, 6, 8
    cfg = WorldConfig(seed=seed, width=width, height=height, n_elements=n_elements)
    chem = Chem(seed, n_elements)
    rng = np.random.default_rng(seed)

    eco = Ecology(cfg, chem, rng)
    # CPU step has waste reactions; as per Card G1:
    # "waste reactions are NOT on GPU (host callback later...)"
    # With clean initial arrays waste reactions do not trigger, so both step paths match.
    st = layout.GpuState(n_cap=100, width=width, height=height, n_elements=n_elements)
    st.upload_cells(eco)
    gpu = k_ecology.build(st, cfg, chem=chem, eco=eco)

    for tick in range(200):
        eco.step(tick)
        gpu.step(tick)

    stock_gpu = st.cells["stock"].to_numpy()
    bio_gpu = st.cells["bio"].to_numpy()
    waste_qty_gpu = st.cells["waste_qty"].to_numpy()

    # Invariants: strictly non-negative
    assert np.all(stock_gpu >= 0.0)
    assert np.all(bio_gpu >= 0.0)
    assert np.all(waste_qty_gpu >= 0.0)

    # Relative difference check against CPU reference: stock within 1e-4
    rel_stock = np.max(np.abs(stock_gpu - eco.stock) / np.maximum(1e-6, eco.stock))
    rel_bio = np.max(np.abs(bio_gpu - eco.bio) / np.maximum(1e-6, eco.bio))
    rel_influx = abs(gpu.influx_total - eco.influx_total) / eco.influx_total

    assert rel_stock < 1e-4, f"Stock relative diff {rel_stock} exceeded 1e-4"
    assert rel_bio < 1e-4, f"Bio relative diff {rel_bio} exceeded 1e-4"
    assert rel_influx < 1e-4, f"Influx relative diff {rel_influx} exceeded 1e-4"


def test_boundary_cases_n1_and_empty():
    # N=1 (1x1 world)
    eco1, gpu1, st1, chem1, cfg1 = make_eco_and_gpu(seed=109, width=1, height=1)
    for tick in range(10):
        gpu1.step(tick)
    assert np.all(st1.cells["stock"].to_numpy() >= 0.0)
    assert np.all(st1.cells["bio"].to_numpy() >= 0.0)

    # Empty world (stock=0, bio=0)
    eco_e, gpu_e, st_e, chem_e, cfg_e = make_eco_and_gpu(seed=110, width=2, height=2)
    eco_e.stock.fill(0.0)
    eco_e.bio.fill(0.0)
    st_e.cells["stock"].from_numpy(np.zeros((4, 8), dtype=np.float32))
    st_e.cells["bio"].from_numpy(np.zeros((4, 2), dtype=np.float32))
    st_e.cells["waste_qty"].from_numpy(np.zeros((4, CELL_WASTE_SLOTS), dtype=np.float32))
    st_e.cells["waste_cid"].from_numpy(np.full((4, CELL_WASTE_SLOTS), -1, dtype=np.int32))

    for tick in range(10):
        eco_e.step(tick)
        gpu_e.step(tick)

    # Invariants: matches CPU reference and all values non-negative
    stock_e = st_e.cells["stock"].to_numpy()
    bio_e = st_e.cells["bio"].to_numpy()
    assert np.all(stock_e >= 0.0)
    assert np.all(bio_e >= 0.0)
    np.testing.assert_allclose(stock_e, eco_e.stock, rtol=1e-5)
    np.testing.assert_allclose(bio_e, eco_e.bio, rtol=1e-5)
    # Plant biomass has recolonized using mineral influx
    assert np.all(bio_e[:, 0] > 0.0)
