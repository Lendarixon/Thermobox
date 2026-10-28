"""Additional unit, invariant, and property tests for thermobox/ecology.py."""
import numpy as np
import pytest

from thermobox.chem import Chem
from thermobox.contracts import CELL_WASTE_SLOTS, P_STABILITY, P_TOXICITY, WorldConfig
from thermobox.ecology import Ecology


def make_eco(seed=42, width=4, height=3, n_elements=8):
    cfg = WorldConfig(seed=seed, width=width, height=height, n_elements=n_elements)
    chem = Chem(seed, cfg.n_elements)
    rng = np.random.default_rng(seed)
    return Ecology(cfg, chem, rng)


def element_totals(eco):
    """Sum total atoms of each element across stock, waste, and biomass."""
    totals = eco.stock.sum(axis=0, dtype=np.float64)
    for cell in range(eco.n_cells):
        for cid, qty in zip(eco.waste_cid[cell], eco.waste_qty[cell]):
            if cid >= 0 and qty > 0:
                totals += np.bincount(eco.chem.graph(int(cid))[0],
                                      minlength=eco.n_elements) * float(qty)
        for kind, cid in enumerate(eco.bio_cids):
            totals += np.bincount(eco.chem.graph(int(cid))[0],
                                  minlength=eco.n_elements) * float(eco.bio[cell, kind])
    return totals


def test_stock_never_negative_under_extreme_harvest_and_steps():
    """Stock and biomass must never become negative even under excessive harvesting and stepping."""
    eco = make_eco(seed=101, width=3, height=3)
    assert np.all(eco.stock >= 0.0)
    assert np.all(eco.bio >= 0.0)

    # Harvest vastly more than available in every cell
    for cell in range(eco.n_cells):
        for elem in range(eco.n_elements):
            available = float(eco.stock[cell, elem])
            taken = eco.harvest(cell, elem, available + 1e8)
            assert taken == pytest.approx(available)
            assert eco.stock[cell, elem] == 0.0
            # Subsequent harvest returns 0
            assert eco.harvest(cell, elem, 100.0) == 0.0

        for kind in (0, 1):
            bio_avail = float(eco.bio[cell, kind])
            bio_taken = eco.harvest_bio(cell, kind, bio_avail * 10 + 50.0)
            assert bio_taken == pytest.approx(bio_avail)
            assert eco.bio[cell, kind] == 0.0
            assert eco.harvest_bio(cell, kind, 10.0) == 0.0

    assert np.all(eco.stock >= 0.0)
    assert np.all(eco.bio >= 0.0)

    # Interleave steps and aggressive harvests over 25 steps
    for tick in range(25):
        eco.step(tick)
        assert np.all(eco.stock >= 0.0)
        assert np.all(eco.bio >= 0.0)
        c = tick % eco.n_cells
        e = tick % eco.n_elements
        eco.harvest(c, e, 1e7)
        eco.harvest_bio(c, tick % 2, 1e7)
        assert np.all(eco.stock >= 0.0)
        assert np.all(eco.bio >= 0.0)


def test_liebig_limiting_law_strictly_controls_regrowth():
    """Element regrowth rate must be strictly controlled by the minimum ratio of limiting elements."""
    eco_rich = make_eco(seed=202, width=1, height=1)
    eco_lim = make_eco(seed=202, width=1, height=1)
    elem = 0
    lim0 = int(eco_lim.limiting_elements[elem, 0])
    lim1 = int(eco_lim.limiting_elements[elem, 1])

    # Case 1: When limiting elements are at 0, limit is 0 so growth is strictly seed_rate
    eco_lim.stock[0, elem] = 0.5 * eco_lim.cap[0, elem]
    eco_lim.stock[0, lim0] = 0.0
    eco_lim.stock[0, lim1] = eco_lim.cap[0, lim1]

    eco_rich.stock[0, elem] = 0.5 * eco_rich.cap[0, elem]
    eco_rich.stock[0, lim0] = eco_rich.cap[0, lim0]
    eco_rich.stock[0, lim1] = eco_rich.cap[0, lim1]

    initial_lim = float(eco_lim.stock[0, elem])
    initial_rich = float(eco_rich.stock[0, elem])

    eco_lim._regrow()
    eco_rich._regrow()

    growth_lim = float(eco_lim.stock[0, elem]) - initial_lim
    growth_rich = float(eco_rich.stock[0, elem]) - initial_rich

    assert growth_rich > 100 * growth_lim

    # Case 2: On empty stock, ratio and limit are 0, so regrowth equals seed_rate * cap exactly
    eco_empty = make_eco(seed=202, width=1, height=1)
    eco_empty.stock.fill(0)
    eco_empty._regrow()
    expected_seed_stock = (eco_empty.seed_rate * eco_empty.cap[0]).astype(np.float32)
    np.testing.assert_allclose(eco_empty.stock[0], expected_seed_stock, rtol=1e-5)


def test_waste_diffusion_conserves_mass_across_topologies():
    """Waste diffusion must strictly conserve total mass and elemental atoms across various topologies."""
    for (w, h) in [(1, 1), (1, 6), (6, 1), (3, 3), (2, 5)]:
        eco = make_eco(seed=303 + w * 10 + h, width=w, height=h)
        # Emit multiple compounds and elements to create non-trivial distributions
        for cell in range(eco.n_cells):
            eco.emit(cell, cell % eco.n_elements, (cell + 1) * 2.5)
            food_cid = int(eco.bio_cids[0])
            eco.emit(cell, food_cid, (cell + 1) * 1.5)

        atoms_before = element_totals(eco)
        mass_before = eco.total_mass()

        for _ in range(15):
            eco._diffuse()

        atoms_after = element_totals(eco)
        mass_after = eco.total_mass()

        np.testing.assert_allclose(atoms_after, atoms_before, rtol=1e-6)
        assert mass_after == pytest.approx(mass_before, rel=1e-6)


def test_emit_and_harvest_counters_and_mass_accounting():
    """Emit and harvest return exact quantities and track total mass conservation exactly."""
    eco = make_eco(seed=404, width=3, height=3)
    initial_mass = eco.total_mass()
    net_emitted_mass = 0.0
    net_harvested_mass = 0.0

    # Emit various substances
    food_cid = int(eco.bio_cids[0])
    for c in range(eco.n_cells):
        cid = c % eco.n_elements
        qty = 4.25
        returned_qty = eco.emit(c, cid, qty)
        assert returned_qty == pytest.approx(qty)
        net_emitted_mass += qty * eco.chem.mass(cid)

        # Emit compound
        ret_compound = eco.emit(c, food_cid, 1.75)
        assert ret_compound == pytest.approx(1.75)
        net_emitted_mass += 1.75 * eco.chem.mass(food_cid)

    # Harvest from stock and bio
    for c in range(eco.n_cells):
        elem = (c + 1) % eco.n_elements
        req = 1.5
        taken = eco.harvest(c, elem, req)
        net_harvested_mass += taken * eco.chem.mass(elem)

        bio_taken = eco.harvest_bio(c, 0, 0.05)
        net_harvested_mass += bio_taken * eco.bio_mass[0]

    expected_mass = initial_mass + net_emitted_mass - net_harvested_mass
    assert eco.total_mass() == pytest.approx(expected_mass, rel=2e-6)


def test_cell_toxicity_weighted_average_and_empty_cell():
    """Cell toxicity must be quantity-weighted average of waste toxicities, and 0 for empty cell."""
    eco = make_eco(seed=505, width=2, height=2)
    # Initially all waste slots are empty
    for c in range(eco.n_cells):
        assert eco.toxicity(c) == 0.0

    # Find compounds/elements with known properties
    tox0 = float(eco.chem.properties(0)[P_TOXICITY])
    tox1 = float(eco.chem.properties(1)[P_TOXICITY])

    # Emit only substance 0
    eco.emit(0, 0, 5.0)
    assert eco.toxicity(0) == pytest.approx(tox0)

    # Emit substance 1 to blend
    eco.emit(0, 1, 15.0)
    expected_tox = (5.0 * tox0 + 15.0 * tox1) / (5.0 + 15.0)
    assert eco.toxicity(0) == pytest.approx(expected_tox)

    # Other cells remain empty
    assert eco.toxicity(1) == 0.0
    assert eco.toxicity(2) == 0.0


def test_pollution_index_monotone_in_emitted_toxic_waste():
    """Pollution index must strictly increase monotonically when emitting waste with positive toxicity."""
    eco = make_eco(seed=606, width=3, height=3)
    # Find an element or compound with positive toxicity
    tox_cids = [c for c in range(eco.chem.n_compounds) if eco.chem.properties(c)[P_TOXICITY] > 0.05]
    if not tox_cids:
        c = eco.chem.intern((0, 1), ((0, 1, 1),))
        tox_cids = [c]

    cid = tox_cids[0]
    tox_val = float(eco.chem.properties(cid)[P_TOXICITY])
    assert tox_val > 0

    amounts = [0.5, 1.0, 2.0, 4.0, 8.0]
    prev_pi = eco.pollution_index()

    for amt in amounts:
        eco.emit(0, cid, amt)
        curr_pi = eco.pollution_index()
        # Monotone strictly increasing
        assert curr_pi > prev_pi
        # Expected increment is amt * tox_val / n_cells
        expected_increment = (amt * tox_val) / eco.n_cells
        assert (curr_pi - prev_pi) == pytest.approx(expected_increment, rel=1e-5)
        prev_pi = curr_pi


def test_determinism_and_divergence_across_seeds():
    """Identical seeds and operations must yield bitwise identical states, differing seeds must diverge."""
    eco1 = make_eco(seed=707, width=4, height=4)
    eco2 = make_eco(seed=707, width=4, height=4)
    eco_diff = make_eco(seed=708, width=4, height=4)

    # Initial states identical
    np.testing.assert_array_equal(eco1.stock, eco2.stock)
    np.testing.assert_array_equal(eco1.bio, eco2.bio)
    assert not np.array_equal(eco1.stock, eco_diff.stock)

    # Step both through 50 ticks with identical operations
    food_cid = int(eco1.bio_cids[0])
    for tick in range(50):
        cell = tick % eco1.n_cells
        elem = tick % eco1.n_elements
        eco1.emit(cell, food_cid, 0.5)
        eco2.emit(cell, food_cid, 0.5)
        eco1.harvest(cell, elem, 0.1)
        eco2.harvest(cell, elem, 0.1)
        eco1.step(tick)
        eco2.step(tick)

    # Must be bitwise identical across all fields
    np.testing.assert_array_equal(eco1.stock, eco2.stock)
    np.testing.assert_array_equal(eco1.bio, eco2.bio)
    np.testing.assert_array_equal(eco1.waste_cid, eco2.waste_cid)
    np.testing.assert_array_equal(eco1.waste_qty, eco2.waste_qty)
    assert eco1.influx_total == eco2.influx_total
    assert eco1.energy_in_total == eco2.energy_in_total


def test_step_stability_and_mass_conservation_over_500_ticks():
    """Long 500-tick run maintains finite, non-negative states and exact mass conservation."""
    eco = make_eco(seed=808, width=3, height=3)
    initial_mass = eco.total_mass()
    emitted_mass = 0.0
    harvested_mass = 0.0
    food_cid = int(eco.bio_cids[0])

    for tick in range(500):
        # Periodic disturbance (emissions and harvesting)
        if tick % 5 == 0:
            c = tick % eco.n_cells
            e = tick % eco.n_elements
            eco.emit(c, food_cid, 0.8)
            emitted_mass += 0.8 * eco.chem.mass(food_cid)

            got = eco.harvest(c, e, 0.3)
            harvested_mass += got * eco.chem.mass(e)

            food_got = eco.harvest_bio(c, 0, 0.02)
            harvested_mass += food_got * eco.bio_mass[0]

        eco.step(tick)

        # Invariant checks every 50 ticks and at the end
        if (tick + 1) % 50 == 0 or tick == 499:
            assert np.all(np.isfinite(eco.stock))
            assert np.all(eco.stock >= 0.0)
            assert np.all(np.isfinite(eco.bio))
            assert np.all(eco.bio >= 0.0)
            assert np.all(np.isfinite(eco.waste_qty))
            assert np.all(eco.waste_qty >= 0.0)

            expected_mass = initial_mass + emitted_mass - harvested_mass + eco.influx_total
            assert eco.total_mass() == pytest.approx(expected_mass, rel=5e-6)

    assert eco.energy_in_total == pytest.approx(500 * eco.n_cells * eco.sunlight)
    assert eco.influx_total > 0.0


def test_reflecting_boundary_no_wrap():
    """Waste diffusion must reflect off grid boundaries and never wrap toroidally."""
    w, h = 5, 5
    eco = make_eco(seed=909, width=w, height=h)
    top_left = 0
    top_right = w - 1
    bottom_left = (h - 1) * w
    bottom_right = w * h - 1

    eco.emit(top_left, 0, 100.0)

    # Neighbors of (0, 0) should be only (1, 0) and (0, 1) -> cells 1 and w
    expected_neighbors = (1, w)
    assert set(eco.neighbors[top_left]) == set(expected_neighbors)

    eco._diffuse()

    # Waste in corner decreased by local_rate
    rate = eco.diffusion_rate
    assert eco.waste_qty[top_left].sum() == pytest.approx(100.0 * (1.0 - rate))

    # Neighbors received equal share
    for n in expected_neighbors:
        assert eco.waste_qty[n].sum() == pytest.approx(100.0 * rate / len(expected_neighbors))

    # All opposite boundary cells must remain strictly empty (no wrapping)
    assert eco.waste_qty[top_right].sum() == 0.0
    assert eco.waste_qty[bottom_left].sum() == 0.0
    assert eco.waste_qty[bottom_right].sum() == 0.0


def test_waste_slot_eviction_prefers_elements_over_compounds():
    """Slot eviction policy must evict elements before compounds, and smallest quantity within a class."""
    eco = make_eco(seed=1010, width=1, height=1)
    # Create two compounds
    comp_a = eco.chem.intern((0, 1), ((0, 1, 1),))
    comp_b = eco.chem.intern((2, 3), ((0, 1, 1),))
    elem_c = 4
    elem_d = 5

    # Fill 4 slots: comp_a (qty 1.0), comp_b (qty 5.0), elem_c (qty 2.0), elem_d (qty 0.5)
    eco.emit(0, comp_a, 1.0)
    eco.emit(0, comp_b, 5.0)
    eco.emit(0, elem_c, 2.0)
    eco.emit(0, elem_d, 0.5)

    stock_elem_d_before = float(eco.stock[0, elem_d])
    # Emit a new compound: comp_x. Slot eviction must evict elem_d (element with smallest qty)
    comp_x = eco.chem.intern((0, 2), ((0, 1, 1),))
    eco.emit(0, comp_x, 3.0)

    assert elem_d not in eco.waste_cid[0]
    # elem_d was mineralized back to stock
    assert float(eco.stock[0, elem_d]) == pytest.approx(stock_elem_d_before + 0.5)
    # comp_a was NOT evicted despite qty 1.0 > 0.5, because compounds have higher relevance than elements
    assert comp_a in eco.waste_cid[0]

    # Next emission should evict the remaining element (elem_c) before compounds
    stock_elem_c_before = float(eco.stock[0, elem_c])
    comp_y = eco.chem.intern((1, 3), ((0, 1, 1),))
    eco.emit(0, comp_y, 4.0)

    assert elem_c not in eco.waste_cid[0]
    assert float(eco.stock[0, elem_c]) == pytest.approx(stock_elem_c_before + 2.0)

    # Next emission: only compounds left in slots (comp_a qty 1.0, comp_b qty 5.0, comp_x qty 3.0, comp_y qty 4.0)
    # Smaller compound (comp_a, qty 1.0) must now be evicted
    eco.emit(0, elem_d, 1.0)
    assert comp_a not in eco.waste_cid[0]


def test_weathering_recycles_compounds_to_mineral_stock():
    """Weathering in step() returns decomposed compound atoms into stock while conserving mass."""
    eco = make_eco(seed=1111, width=1, height=1)
    cid = eco.chem.intern((0, 1, 1), ((0, 1, 1), (1, 2, 1)))
    eco.emit(0, cid, 10.0)

    # Disable ambient reactions, regrowth, and biology to isolate weathering dynamics
    eco.sunlight = 0.0
    eco.regrowth_rate = 0.0
    eco.seed_rate = 0.0
    eco.bio.fill(0)

    stock_before = eco.stock[0].copy()
    eco.step(0)

    slot = np.flatnonzero(eco.waste_cid[0] == cid)[0]
    qty_after = float(eco.waste_qty[0, slot])
    assert qty_after < 10.0  # decomposed by weathering

    lost_qty = 10.0 - qty_after
    constituent_atoms = np.bincount(eco.chem.graph(cid)[0], minlength=eco.n_elements)
    expected_gain = (constituent_atoms * lost_qty).astype(np.float32)

    # Stock gained exact atoms of decomposed compound
    np.testing.assert_allclose(eco.stock[0] - stock_before, expected_gain, rtol=1e-5, atol=1e-6)
