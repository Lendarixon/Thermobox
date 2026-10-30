"""Producer tests: derived food, mass/energy conservation, kinetics, determinism."""
import numpy as np
import pytest

from thermobox.chem import Chem
from thermobox.contracts import WorldConfig
from thermobox import producers
from thermobox.sim import Sim


def chem(seed=1):
    return Chem(seed, 9, max_atoms=None, physics=False, thermodynamics="formation",
                barrier="legacy", canonical="fast", elements="real")


def symbols(c):
    return list(c.element_symbols)


def test_food_winner_is_carbohydrate_not_inert_homodimer():
    for seed in (1, 2, 3, 4, 5):
        c = chem(seed)
        winner, edible, ranking = producers.search_food(c, 1.0)
        assert winner["name"] == "CH2O", [r["name"] for r in ranking]
        atoms = c.graph(winner["cid"])[0]
        morate = symbols(c)
        got = {morate[e] for e in atoms}
        assert got == {"C", "H", "O"}, got
        # Never the inert triple-bonded N2 or another homodimer.
        n2 = c.intern((morate.index("N"),) * 2, ((0, 1, 3),))
        assert winner["cid"] != n2
        assert len(atoms) > 2


def test_food_ranking_reports_full_table():
    c = chem(1)
    winner, edible, ranking = producers.search_food(c, 1.0)
    assert len(ranking) >= 8 and winner in edible
    for r in ranking:
        assert r["dH_form"] > 0  # uphill: sunlight pays
        assert r["dH_comb"] < 0  # downhill on oxidation
        assert r["yield_per_mass"] > 0
    # Reduced fuels hold more energy but their activation is unpayable;
    # the winner is the best yield whose activation fits the endowment.
    best = max(ranking, key=lambda r: r["yield_per_mass"])
    assert best["name"] == "C2H6O" and not best["affordable"]
    assert winner["yield_per_mass"] == max(r["yield_per_mass"] for r in edible)


def test_formation_stoichiometry_balances():
    c = chem(2)
    syms = symbols(c)
    iC, iH, iO, iN = (syms.index(s) for s in ("C", "H", "O", "N"))
    winner, _, _ = producers.search_food(c, 1.0)
    a, b, cc, k, d = winner["form_coeffs"]
    counts = np.bincount(c.graph(winner["cid"])[0], minlength=c.n_elements)
    left = np.zeros(c.n_elements)
    left[iC] += a
    left[iO] += 2 * a + b
    left[iH] += 2 * b
    left[iN] += 2 * cc
    right = k * counts.astype(float)
    right[iO] += 2 * d
    np.testing.assert_array_equal(left, right)
    assert d > 0  # oxygenic: O2 released


def test_combustion_route_in_engine_and_downhill():
    c = chem(1)
    winner, _, _ = producers.search_food(c, 1.0)
    o2 = int(c.ox_cid)
    assert c.graph(o2) == tuple(c.graph(producers.ensure_oxidant(c)))
    routes = [r for r in c.contact_routes(winner["cid"], o2) if o2 in r.consumes]
    assert routes
    assert min(float(r.dG) for r in routes) < 0
    assert float(c.operational_yield(winner["cid"])) > 0


def _body_sim(seed=1, n=4):
    return Sim(WorldConfig(seed=seed, width=12, height=12, n_agents=n, max_agents=40,
                           decider="energy", chem_elements="real", chem_canonical="fast",
                           n_elements=9, body_model="chnops_v1"),
               thermodynamics="formation")


def test_sim_wires_producers_and_oxygen():
    s = _body_sim()
    assert s.eco.producer_mode and s.eco.producer is not None
    syms = symbols(s.chem)
    assert s.chem.element_symbols[s.eco.food_element] == "C"
    assert s.chem.graph(int(s.chem.ox_cid))[0] == (syms.index("O"),) * 2
    assert s.food_cid == s.producer_food["cid"]
    assert float(s.eco.bio[:, 1].sum()) == 0.0  # grazers removed


def test_producer_step_conserves_elements_and_ledger():
    s = _body_sim()
    before = s._element_total().copy()
    heat0, export0 = s.energy_heat, s.eco._formation_export
    H0 = s._formation_H_total()
    s.eco.open_solar_budget()
    in0 = s.eco.energy_in_total
    producers.step(s.eco)
    np.testing.assert_allclose(s._element_total(), before, rtol=2e-7)
    # Ledger identity: paid solar == exported heat + stored H change.
    dH = s._formation_H_total() - H0
    paid = (in0 - s.eco.energy_in_total) + 0  # budget opened once above
    exported = (s.eco._formation_export - export0)
    budget_left = float(np.sum(s.eco._solar_budget))
    n = s.eco.n_cells
    assert in0 == pytest.approx(s.eco.energy_in_total)
    spent = n * float(s.eco.sunlight) - budget_left
    # Exact up to float32 store rounding of the committed biomass/stock.
    assert exported + dH == pytest.approx(spent, rel=1e-6)
    assert s.energy_heat == heat0
    rem = s.eco.finalize_solar_budget()
    assert rem == pytest.approx(budget_left)


def test_no_solar_no_growth_and_no_stock_no_growth():
    s = _body_sim()
    s.eco.open_solar_budget()
    s.eco._solar_budget[:] = 0.0
    b0 = s.eco.bio[:, 0].copy()
    producers.step(s.eco)
    # No solar: no cell fixes carbon (litter turnover may still move biomass).
    assert bool((np.asarray(s.eco.bio[:, 0]) <= b0 + 1e-6).all())
    assert float(np.sum(s.eco._solar_budget)) == 0.0
    s.eco.finalize_solar_budget()
    s.eco.open_solar_budget()
    s.eco.stock[:] = 0.0
    producers.step(s.eco)
    assert bool((np.asarray(s.eco.bio[:, 0]) <= b0 + 1e-6).all())
    s.eco.finalize_solar_budget()


def test_temperature_kinetics_same_arrhenius_form():
    from thermobox import planet_gen
    s = _body_sim()
    Ea = float(s.eco._producer_Ea)
    assert Ea == pytest.approx(producers.default_Ea())
    assert planet_gen.arrhenius_factor(np.array([1.1]), Ea)[0] > 1.0
    assert planet_gen.arrhenius_factor(np.array([0.9]), Ea)[0] < 1.0
    # Same world, different temperature fields: warmer spends more solar
    # on carbon fixation (litter turnover is temperature-free here).
    s.eco.open_solar_budget()
    s.eco._producer_T = np.full(s.eco.n_cells, 1.1)
    producers.step(s.eco)
    spent_hot = float(s.eco.sunlight) * s.eco.n_cells - float(np.sum(s.eco._solar_budget))
    s.eco.finalize_solar_budget()
    t = _body_sim()
    t.eco.open_solar_budget()
    t.eco._producer_T = np.full(t.eco.n_cells, 0.9)
    producers.step(t.eco)
    spent_cold = float(t.eco.sunlight) * t.eco.n_cells - float(np.sum(t.eco._solar_budget))
    t.eco.finalize_solar_budget()
    assert spent_hot > spent_cold > 0


def test_determinism():
    a = _body_sim()
    b = _body_sim()
    for _ in range(5):
        a.step()
        b.step()
    for key in ("stock", "bio", "waste_cid", "waste_qty"):
        np.testing.assert_array_equal(getattr(a.eco, key), getattr(b.eco, key))
    assert list(a.eco.overflow.items()) == list(b.eco.overflow.items())
    assert a.events == b.events


def test_force_fed_respiration_uses_oxygen_cycle():
    from thermobox import inventory as inv
    s = _body_sim(n=1)
    s.a["energy"][0] = 70.0
    cell = s._cell(0)
    q = float(s.eco.harvest_bio(cell, 0, 8.0))
    assert q > 0
    inv.add(s.a, 0, s.food_cid, q)
    e0 = float(s.a["energy"][0])
    got = s._consume(0, dict(cid=s.food_cid, qty=q))
    assert got == s.food_cid
    assert float(s.a["energy"][0]) > e0  # net positive work from the meal
    # CO2/H2O return to the cell as real compounds.
    names = set()
    for cid in np.unique(s.eco.waste_cid[cell]):
        if cid >= 0:
            atoms = s.chem.graph(int(cid))[0]
            names.add(tuple(sorted(s.chem.element_symbols[e] for e in atoms)))
    assert ("C", "O", "O") in names or ("H", "H", "O") in names
