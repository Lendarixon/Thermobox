"""Ecology acceptance tests against real graph chemistry."""
import numpy as np
import pytest

from thermobox.chem import Chem
from thermobox.contracts import CELL_WASTE_SLOTS, P_TOXICITY, WorldConfig
from thermobox.ecology import Ecology


def make(seed=7, width=4, height=3):
    cfg = WorldConfig(seed=seed, width=width, height=height, n_elements=8)
    chem = Chem(seed, cfg.n_elements)
    return Ecology(cfg, chem, np.random.default_rng(seed))


def element_totals(eco):
    totals = eco.stock.sum(axis=0, dtype=np.float64)
    for cell in range(eco.n_cells):
        for cid, qty in zip(eco.waste_cid[cell], eco.waste_qty[cell]):
            if cid >= 0:
                totals += np.bincount(eco.chem.graph(int(cid))[0],
                                      minlength=eco.n_elements) * float(qty)
        for kind, cid in enumerate(eco.bio_cids):
            totals += np.bincount(eco.chem.graph(int(cid))[0],
                                  minlength=eco.n_elements) * float(eco.bio[cell, kind])
    return totals


def test_layout_initial_stock_patches_and_rarity():
    eco = make(width=20, height=20)
    assert eco.stock.shape == eco.cap.shape == (400, 8)
    assert eco.bio.shape == (400, 2)
    assert eco.terrain.shape == (400,)
    assert eco.waste_cid.shape == eco.waste_qty.shape == (400, CELL_WASTE_SLOTS)
    assert eco.stock.dtype == eco.cap.dtype == eco.bio.dtype == eco.waste_qty.dtype == np.float32
    assert eco.waste_cid.dtype == np.int32
    assert eco.terrain.dtype == np.int8
    np.testing.assert_array_equal(eco.stock, 0.7 * eco.cap)
    assert np.all(eco.cap > 0)
    rare, common = np.argmin(eco.chem.elem_rarity), np.argmax(eco.chem.elem_rarity)
    assert eco.cap[:, rare].mean() < eco.cap[:, common].mean()
    patch = eco.cap[:, common].reshape(20, 20)
    local = np.mean(np.abs(patch[:, 1:] - patch[:, :-1]))
    distant = np.mean(np.abs(patch[:, 10:] - patch[:, :10]))
    assert local < distant


def test_mass_uses_element_and_compound_masses():
    eco = make(width=1, height=1)
    eco.stock.fill(0)
    eco.bio.fill(0)
    eco.stock[0, 2] = 3
    eco.bio[0] = [2, 4]
    eco.emit(0, int(eco.bio_cids[0]), 5)
    expected = 3 * eco.chem.mass(2) + 11 * eco.chem.mass(int(eco.bio_cids[0]))
    assert eco.total_mass() == pytest.approx(expected)


def test_harvest_and_emit_account_for_mass():
    eco = make()
    initial = eco.total_mass()
    qty = eco.harvest(0, 1, 1e6)
    assert qty > 0 and eco.stock[0, 1] == 0
    assert eco.harvest(0, 1, 10) == 0
    food = eco.harvest_bio(0, 0, 0.1)
    assert food == pytest.approx(0.1)
    assert eco.emit(0, 2, 3.5) == 3.5
    expected = initial - qty * eco.chem.mass(1) - food * eco.bio_mass[0] + 3.5 * eco.chem.mass(2)
    assert eco.total_mass() == pytest.approx(expected, rel=2e-7)
    assert eco.harvest_bio(0, 1, 1e6) > 0
    assert eco.harvest_bio(0, 1, 1) == 0


@pytest.mark.parametrize("amount", [-1, np.nan, np.inf])
def test_invalid_quantities_do_not_mutate(amount):
    eco = make()
    before = eco.total_mass()
    for action in (eco.harvest, eco.harvest_bio, eco.emit):
        with pytest.raises(ValueError):
            action(0, 0, amount)
    assert eco.total_mass() == before


def test_invalid_indices_and_configuration():
    eco = make()
    for action, args in ((eco.harvest, (-1, 0, 1)),
                         (eco.harvest, (0, 8, 1)),
                         (eco.harvest_bio, (0, 2, 1)),
                         (eco.emit, (0, -1, 1)),
                         (eco.toxicity, (eco.n_cells,))):
        with pytest.raises(ValueError):
            action(*args)
    with pytest.raises(ValueError):
        Ecology(WorldConfig(width=0, n_elements=8), eco.chem, np.random.default_rng(0))
    with pytest.raises(ValueError):
        Ecology(WorldConfig(n_elements=9), eco.chem, np.random.default_rng(0))


def test_full_slots_merge_without_losing_elements():
    eco = make(width=1, height=1)
    for cid, qty in enumerate([4, 1, 3, 2]):
        eco.emit(0, cid, qty)
    before = element_totals(eco)
    before[4] += 7
    eco.emit(0, 4, 7)
    np.testing.assert_allclose(element_totals(eco), before, rtol=2e-7)
    assert 1 not in eco.waste_cid[0]  # least-quantity, lowest-relevance slot
    assert 4 in eco.waste_cid[0]
    # A compound overflow also returns each constituent, never substitutes mass.
    food = int(eco.bio_cids[0])
    before = element_totals(eco)
    before += np.bincount(eco.chem.graph(food)[0], minlength=8) * 2
    eco.emit(0, food, 2)
    np.testing.assert_allclose(element_totals(eco), before, rtol=2e-7)
    eco.emit(0, food, 3)
    slot = np.flatnonzero(eco.waste_cid[0] == food)[0]
    assert eco.waste_qty[0, slot] == 5


def test_compound_slot_eviction_recycles_its_actual_atoms():
    eco = make(width=1, height=1)
    compounds = [eco.chem.intern((e, e), ((0, 1, 1),)) for e in range(5)]
    for cid, qty in zip(compounds, [4, 1, 3, 2]):
        eco.emit(0, cid, qty)
    before = element_totals(eco)
    before[4] += 10
    eco.emit(0, compounds[4], 5)
    assert compounds[1] not in eco.waste_cid[0]
    np.testing.assert_allclose(element_totals(eco), before, rtol=2e-7)


def test_liebig_limits_growth_and_seed_restores_empty_stock():
    rich, limited = make(width=1, height=1), make(width=1, height=1)
    dependent = 0
    limiter = int(limited.limiting_elements[dependent, 0])
    limited.stock[0, limiter] = 0
    initial = float(rich.stock[0, dependent])
    rich._regrow()
    limited._regrow()
    assert rich.stock[0, dependent] - initial > 100 * (limited.stock[0, dependent] - initial)
    assert limited.stock[0, limiter] > 0
    empty = make()
    empty.stock.fill(0)
    before = empty.total_mass()
    empty._regrow()
    assert np.all(empty.stock > 0)
    assert empty.total_mass() - before == pytest.approx(empty.influx_total, rel=1e-7)


@pytest.mark.parametrize("width,height", [(3, 3), (1, 4), (4, 1), (1, 1)])
def test_diffusion_conserves_and_has_no_wrap(width, height):
    eco = make(width=width, height=height)
    eco.emit(0, 0, 100)
    before = element_totals(eco)
    eco._diffuse()
    np.testing.assert_allclose(element_totals(eco), before, rtol=2e-7)
    neighbors = eco.neighbors[0]
    for cell in range(eco.n_cells):
        qty = eco.waste_qty[cell].sum()
        if cell == 0:
            assert qty == pytest.approx(88 if neighbors else 100)
        elif cell in neighbors:
            assert qty == pytest.approx(12 / len(neighbors))
        else:
            assert qty == 0


def test_diffusion_with_overflow_preserves_element_composition():
    eco = make()
    for cell in range(eco.n_cells):
        for slot in range(CELL_WASTE_SLOTS):
            eco.emit(cell, (cell + slot) % 8, slot + 0.5)
    before = element_totals(eco)
    for _ in range(10):
        eco._diffuse()
    np.testing.assert_allclose(element_totals(eco), before, rtol=1e-6)


def test_biology_transfers_nutrients_and_recycles_death():
    eco = make()
    eco.bio[:, 0] = 2
    eco.bio[:, 1] = 0
    before = element_totals(eco)
    nutrient = eco.stock[:, eco.food_element].copy()
    eco._biology()
    assert np.all(eco.bio[:, 0] > 2)
    assert np.all(eco.stock[:, eco.food_element] < nutrient)
    np.testing.assert_allclose(element_totals(eco), before, rtol=2e-7)
    eco.bio[:, 0] = 0
    eco.bio[:, 1] = 2
    before = element_totals(eco)
    eco._biology()
    assert np.all(eco.bio[:, 1] < 2)
    np.testing.assert_allclose(element_totals(eco), before, rtol=2e-7)


def test_real_ambient_chemistry_reacts_and_conserves_elements():
    eco = make(width=1, height=1)
    food = int(eco.bio_cids[0])
    eco.emit(0, food, 12)
    eco.sunlight = 1e6
    before = element_totals(eco)
    eco._react_waste()
    np.testing.assert_allclose(element_totals(eco), before, rtol=2e-7)
    assert any(c >= 0 and c != food for c in eco.waste_cid[0])


def test_ambient_reactions_share_one_sunlight_budget(monkeypatch):
    eco = make()
    for cell in range(eco.n_cells):
        eco.emit(cell, int(eco.bio_cids[0]), 10)
    eco.sunlight = 1000
    original = eco.chem.react
    accepted = []

    def record(reactants, rxn, energy_in, catalyst):
        assert energy_in == eco.sunlight
        result = original(reactants, rxn, energy_in, catalyst)
        if result.ok:
            accepted.append(result)
        return result

    monkeypatch.setattr(eco.chem, "react", record)
    initial = eco.total_mass()
    eco.step(0)
    assert len(accepted) == eco.n_cells
    assert eco.energy_in_total == eco.n_cells * eco.sunlight
    assert eco.total_mass() == pytest.approx(initial + eco.influx_total, rel=2e-7)


def test_toxicity_and_pollution_weight_quantities():
    eco = make()
    assert eco.toxicity(0) == eco.pollution_index() == 0
    eco.emit(0, 0, 2)
    eco.emit(0, 1, 6)
    load = 2 * eco.chem.properties(0)[P_TOXICITY] + 6 * eco.chem.properties(1)[P_TOXICITY]
    assert eco.toxicity(0) == pytest.approx(load / 8)
    assert eco.pollution_index() == pytest.approx(load / eco.n_cells)


def test_long_run_nonnegative_deterministic_and_accounted():
    left, right = make(), make()
    initial = left.total_mass()
    emitted, harvested = 0.0, 0.0
    for tick in range(120):
        cell, cid = tick % left.n_cells, tick % 8
        for eco in (left, right):
            eco.emit(cell, cid, 1.25)
        emitted += 1.25 * left.chem.mass(cid)
        for eco in (left, right):
            got = eco.harvest(cell, cid, 0.2)
            food = eco.harvest_bio(cell, tick % 2, 0.01)
            if eco is left:
                harvested += got * eco.chem.mass(cid) + food * eco.bio_mass[tick % 2]
            eco.step(tick)
        for name in ("stock", "cap", "bio", "waste_qty"):
            assert np.all(np.isfinite(getattr(left, name)))
            assert np.all(getattr(left, name) >= 0)
        assert left.total_mass() == pytest.approx(
            initial + emitted - harvested + left.influx_total, rel=2e-6)
    for name in ("stock", "cap", "bio", "waste_cid", "waste_qty", "terrain"):
        np.testing.assert_array_equal(getattr(left, name), getattr(right, name))
    assert left.energy_in_total == 120 * left.n_cells * left.sunlight
    assert left.influx_total == right.influx_total > 0


def _formation_eco(seed=1, width=4, height=3):
    from thermobox.sim import Sim
    cfg = WorldConfig(seed=seed, width=width, height=height, n_agents=0,
                      max_agents=12)
    sim = Sim(cfg, thermodynamics="formation")
    return sim, sim.eco


def test_formation_overflow_keeps_intact_material():
    sim, eco = _formation_eco()
    chem = eco.chem
    cids = [chem.intern((k % chem.n_elements, (k + 1) % chem.n_elements),
                        ((0, 1, 1),)) for k in range(5)]
    for c in cids[:4]:
        eco._store(0, c, 1.0)
    assert np.all(eco.waste_cid[0] >= 0)
    eco._store(0, cids[4], 2.0)
    assert (0, cids[4]) in eco.overflow
    assert eco.overflow[(0, cids[4])] == pytest.approx(2.0)
    # retry while full keeps it; freeing a slot recovers it
    eco._retry_overflow()
    assert (0, cids[4]) in eco.overflow
    slot = 0
    eco.waste_cid[0, slot] = -1
    eco.waste_qty[0, slot] = 0.0
    eco._retry_overflow()
    assert (0, cids[4]) not in eco.overflow
    assert int(cids[4]) in eco.waste_cid[0]
    assert eco.overflow_mass() == pytest.approx(0.0)


def test_formation_solar_budget_single_registration():
    sim, eco = _formation_eco()
    eco.open_solar_budget()
    before = eco.energy_in_total
    eco.open_solar_budget()
    assert eco.energy_in_total == before  # created exactly once
    paid = eco._pay_solar(0, 100.0)
    assert paid == pytest.approx(eco.sunlight)
    rem = eco.finalize_solar_budget()
    assert rem == pytest.approx((eco.n_cells - 1) * eco.sunlight)
    assert eco.finalize_solar_budget() == 0.0
