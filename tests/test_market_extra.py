"""Comprehensive seeded extra tests for thermobox.market."""
import sys
from pathlib import Path
import numpy as np
import pytest

# Support isolated test runners and full repository layouts
import thermobox
for p in [Path(__file__).resolve().parents[1] / "thermobox",
          Path("C:/Users/ninja/Desktop/Thermobox/thermobox")]:
    if p.exists() and str(p) not in thermobox.__path__:
        thermobox.__path__.append(str(p))

from thermobox.chem import Chem
from thermobox.contracts import *
from thermobox import inventory as inv, knowledge
from thermobox.market import Market, Trade, most_traded_share, price_dispersion


def make_agents(n=2, seed=42):
    rng = np.random.default_rng(seed)
    a = alloc_agents(n)
    a["alive"][:] = True
    a["id"][:] = np.arange(n) + 1000
    a["energy"][:] = 15.0
    a["genome"][:] = 128
    a["x"][:] = 0
    a["y"][:] = 0
    return a, rng


def calc_agent_mass(a, i, chem):
    total = 0.0
    for cid, qty in inv.contents(a, i).items():
        total += float(qty) * chem.mass(int(cid))
    return total


def calc_subjective_total(market, a, i, chem):
    scale = market.saturation_scale
    return sum(market.utility(a, i, c, 0, chem) * scale * np.log1p(q / scale)
               for c, q in inv.contents(a, i).items())


def test_market_initialization_validation_and_defaults():
    chem = Chem(seed=101, n_elements=10)
    market = Market(chem=chem)
    assert market.chem is chem
    assert market.width == WorldConfig.width
    assert market.saturation_scale == 4.0
    assert market.tick == 0

    with pytest.raises(ValueError, match="width must be a positive integer"):
        Market(chem=chem, width=0)
    with pytest.raises(ValueError, match="width must be a positive integer"):
        Market(chem=chem, width=-4)
    with pytest.raises(ValueError, match="width must be a positive integer"):
        Market(chem=chem, width=3.5)

    with pytest.raises(ValueError, match="saturation_scale must be positive and finite"):
        Market(chem=chem, saturation_scale=0)
    with pytest.raises(ValueError, match="saturation_scale must be positive and finite"):
        Market(chem=chem, saturation_scale=-1.0)
    with pytest.raises(ValueError, match="saturation_scale must be positive and finite"):
        Market(chem=chem, saturation_scale=np.nan)
    with pytest.raises(ValueError, match="saturation_scale must be positive and finite"):
        Market(chem=chem, saturation_scale=np.inf)


def test_diminishing_marginal_utility_lowers_bid_with_quantity_held():
    chem = Chem(seed=202, n_elements=10)
    a, _ = make_agents(1, seed=202)
    market = Market(chem, width=10)

    # Marginal utility strictly diminishes with quantity held
    quantities = [0.0, 1.0, 2.0, 4.0, 8.0, 16.0, 32.0]
    utilities = [market.utility(a, 0, 0, q, chem) for q in quantities]
    for u1, u2 in zip(utilities[:-1], utilities[1:]):
        assert u1 > u2 > 0

    # Bid also strictly decreases as actual inventory quantity held grows
    bids = []
    for q in quantities:
        a["inv_cid"][0, :] = -1
        a["inv_qty"][0, :] = 0.0
        if q > 0:
            inv.add(a, 0, 0, q)
        bids.append(market.bid(a, 0, 0, chem=chem))

    for b1, b2 in zip(bids[:-1], bids[1:]):
        assert b1 > b2 > 0


def test_spread_grows_with_risk_aversion_and_narrows_with_risk_gene():
    chem = Chem(seed=303, n_elements=10)
    a, _ = make_agents(1, seed=303)
    market = Market(chem, width=10)

    # In market.py: risk = genome[G_RISK]/255, spread = 0.05 + 0.20 * (1 - risk)
    # Higher risk gene represents risk-seeking behavior, narrowing the spread.
    # Lower risk gene represents risk aversion, widening the spread.
    risk_gene_values = [0, 64, 128, 192, 255]
    spreads = []
    for r in risk_gene_values:
        a["genome"][0, G_RISK] = r
        spread = market.ask(a, 0, 0, chem=chem) - market.bid(a, 0, 0, chem=chem)
        spreads.append(spread)

    for s1, s2 in zip(spreads[:-1], spreads[1:]):
        assert s1 > s2 > 0

    # With seeded perturbations, bid remains strictly below ask
    rng = np.random.default_rng(404)
    for r in risk_gene_values:
        a["genome"][0, G_RISK] = r
        for _ in range(25):
            assert market.bid(a, 0, 0, chem=chem, rng=rng) < market.ask(a, 0, 0, chem=chem, rng=rng)


def test_no_negative_inventories_across_dense_barter():
    chem = Chem(seed=505, n_elements=10)
    rng = np.random.default_rng(505)
    n = 16
    a, _ = make_agents(n, seed=505)

    # Assign diverse goods
    for i in range(n):
        cids = rng.choice(5, size=2, replace=False)
        inv.add(a, i, int(cids[0]), float(rng.uniform(5.0, 20.0)))
        inv.add(a, i, int(cids[1]), float(rng.uniform(5.0, 20.0)))

    market = Market(chem, width=16)
    offerers = list(range(0, n, 2))
    acceptors = list(range(1, n, 2))

    for tick in range(20):
        market.clear_cell(a, offerers, acceptors, tick, rng, chem, knowledge)
        assert np.all(a["inv_qty"] >= 0.0)
        assert np.all(np.isfinite(a["inv_qty"]))
        for i in range(n):
            for slot in range(INV_SLOTS):
                if a["inv_cid"][i, slot] == -1:
                    assert a["inv_qty"][i, slot] == 0.0
                else:
                    assert a["inv_qty"][i, slot] > 0.0


def test_mass_conserved_by_every_single_trade():
    chem = Chem(seed=606, n_elements=10)
    rng = np.random.default_rng(606)
    a, _ = make_agents(2, seed=606)
    inv.add(a, 0, 0, 10.0, age=1.0)
    inv.add(a, 1, 1, 10.0, age=2.0)
    market = Market(chem, width=10)

    mass_i_before = calc_agent_mass(a, 0, chem)
    mass_j_before = calc_agent_mass(a, 1, chem)
    total_before = mass_i_before + mass_j_before

    trades = market.clear_cell(a, [0], [1], tick=1, rng=rng, chem=chem, know=knowledge)
    assert len(trades) == 1
    trade = trades[0]

    mass_i_after = calc_agent_mass(a, 0, chem)
    mass_j_after = calc_agent_mass(a, 1, chem)
    total_after = mass_i_after + mass_j_after

    # Total mass of the two trading parties is conserved
    assert np.isclose(total_before, total_after, rtol=1e-6, atol=1e-6)

    # In barter of pure elements, trade mass given equals trade mass received
    # across each good
    assert trade.a_cid == 0 and trade.b_cid == 1
    assert trade.a_qty > 0 and trade.b_qty > 0
    assert inv.total_qty(a, 0, 0) == pytest.approx(10.0 - trade.a_qty, rel=1e-5)
    assert inv.total_qty(a, 1, 0) == pytest.approx(trade.a_qty, rel=1e-5)
    assert inv.total_qty(a, 1, 1) == pytest.approx(10.0 - trade.b_qty, rel=1e-5)
    assert inv.total_qty(a, 0, 1) == pytest.approx(trade.b_qty, rel=1e-5)


def test_both_parties_gain_by_their_own_subjective_beliefs():
    chem = Chem(seed=707, n_elements=10)
    rng = np.random.default_rng(707)
    a, _ = make_agents(2, seed=707)
    inv.add(a, 0, 0, 10.0)
    inv.add(a, 1, 1, 10.0)

    # Agent 0 believes cid 1 is highly nutritious; Agent 1 believes cid 0 has high energy
    knowledge.mem_write(a, 0, K_PROP, 1, (P_NUTRITION, 15.0, 0.0), 1.0, 0)
    knowledge.mem_write(a, 1, K_PROP, 0, (P_ENERGY_YIELD, 15.0, 0.0), 1.0, 0)

    market = Market(chem, width=10)
    welfare_0_before = calc_subjective_total(market, a, 0, chem)
    welfare_1_before = calc_subjective_total(market, a, 1, chem)

    trades = market.clear_cell(a, [0], [1], tick=5, rng=rng, chem=chem, know=knowledge)
    assert len(trades) == 1

    welfare_0_after = calc_subjective_total(market, a, 0, chem)
    welfare_1_after = calc_subjective_total(market, a, 1, chem)

    # Both parties strictly gained according to their own subjective valuations
    assert welfare_0_after > welfare_0_before
    assert welfare_1_after > welfare_1_before


def test_no_global_price_two_cells_can_differ():
    chem = Chem(seed=808, n_elements=10)
    rng = np.random.default_rng(808)
    a, _ = make_agents(4, seed=808)

    # Pair in cell (1, 1)
    a["x"][:2] = 1
    a["y"][:2] = 1
    inv.add(a, 0, 0, 10.0)
    inv.add(a, 1, 1, 10.0)

    # Pair in cell (3, 3) with different relative supplies
    a["x"][2:] = 3
    a["y"][2:] = 3
    inv.add(a, 2, 0, 2.0)
    inv.add(a, 3, 1, 30.0)

    market = Market(chem, width=10)
    trades = market.clear_cell(a, [0, 2], [1, 3], tick=10, rng=rng, chem=chem, know=knowledge)
    assert len(trades) == 2

    # Separate barter exchange ratios in the two distinct cells
    ratio_cell_1 = trades[0].b_qty / trades[0].a_qty
    ratio_cell_3 = trades[1].b_qty / trades[1].a_qty
    assert not np.isclose(ratio_cell_1, ratio_cell_3, rtol=0.05)

    dispersion = price_dispersion(trades, by_cell=True)
    assert dispersion > 0.0


def test_deterministic_matching_per_seed():
    chem = Chem(seed=909, n_elements=10)
    orig_a, _ = make_agents(8, seed=909)
    for i in range(8):
        inv.add(orig_a, i, i % 2, 12.0)

    runs = []
    for _ in range(2):
        a_copy = {k: v.copy() for k, v in orig_a.items()}
        rng = np.random.default_rng(12345)
        market = Market(chem, rng=rng, width=10)
        tick_trades = []
        for tick in range(4):
            t = market.clear_cell(a_copy, [0, 2, 4, 6], [1, 3, 5, 7], tick, rng, chem, knowledge)
            tick_trades.append(t)
        runs.append((a_copy, tick_trades))

    a1, trades1 = runs[0]
    a2, trades2 = runs[1]
    assert trades1 == trades2
    for k in orig_a:
        np.testing.assert_array_equal(a1[k], a2[k])


def test_atomic_rollback_on_settlement_failure(monkeypatch):
    chem = Chem(seed=1010, n_elements=10)
    rng = np.random.default_rng(1010)
    a, _ = make_agents(2, seed=1010)
    inv.add(a, 0, 0, 10.0)
    inv.add(a, 1, 1, 10.0)

    before_state = {k: a[k].copy() for k in a}

    # Simulate inventory failure on second agent receiving item
    original_add = inv.add
    def broken_add(agents_dict, idx, cid, qty, age=0):
        if idx == 1:
            return 0.0
        return original_add(agents_dict, idx, cid, qty, age)

    monkeypatch.setattr(inv, "add", broken_add)
    market = Market(chem, width=10)
    trades = market.clear_cell(a, [0], [1], tick=1, rng=rng, chem=chem, know=knowledge)
    assert trades == []

    # State restored cleanly
    for k in ("inv_cid", "inv_qty", "inv_age"):
        np.testing.assert_array_equal(a[k], before_state[k])


def test_trust_reinforcement_after_successful_trades():
    chem = Chem(seed=1111, n_elements=10)
    rng = np.random.default_rng(1111)
    a, _ = make_agents(2, seed=1111)
    a["genome"][0, G_TRUST] = 100
    a["genome"][1, G_TRUST] = 100
    inv.add(a, 0, 0, 20.0)
    inv.add(a, 1, 1, 20.0)

    market = Market(chem, width=10)
    trades = market.clear_cell(a, [0], [1], tick=1, rng=rng, chem=chem, know=knowledge)
    assert len(trades) == 1

    found, val, conf = knowledge.mem_read(a, 0, K_TRUST, int(a["id"][1]), 1)
    assert found and conf == 1.0
    expected_trust = (100.0 / 255.0) + 0.05
    assert val[0] == pytest.approx(expected_trust, rel=1e-5)


def test_most_traded_share_and_price_dispersion_calculations():
    # Tie-breaking selects smallest cid
    trades = [
        Trade(tick=1, cell=0, a_id=1, b_id=2, a_cid=3, a_qty=5.0, b_cid=1, b_qty=5.0)
    ]
    cid, share = most_traded_share(trades)
    assert cid == 1
    assert share == pytest.approx(0.5)

    # Empty trades window
    assert most_traded_share([]) == (-1, 0.0)
    assert price_dispersion([]) == 0.0

    # Trade with invalid or self-barter ignored
    invalid_trades = [
        Trade(tick=1, cell=0, a_id=1, b_id=2, a_cid=1, a_qty=5.0, b_cid=1, b_qty=5.0),
        Trade(tick=1, cell=0, a_id=1, b_id=2, a_cid=0, a_qty=-2.0, b_cid=1, b_qty=5.0),
    ]
    assert price_dispersion(invalid_trades) == 0.0


def test_cross_cell_and_dead_agents_cannot_trade():
    chem = Chem(seed=1212, n_elements=10)
    rng = np.random.default_rng(1212)
    a, _ = make_agents(4, seed=1212)
    inv.add(a, 0, 0, 10.0)
    inv.add(a, 1, 1, 10.0)
    inv.add(a, 2, 0, 10.0)
    inv.add(a, 3, 1, 10.0)

    # Agent 0 and 1 are in different cells
    a["x"][0], a["y"][0] = 0, 0
    a["x"][1], a["y"][1] = 1, 0

    # Agent 2 and 3 are in the same cell, but agent 2 is dead
    a["x"][2:], a["y"][2:] = 2, 2
    a["alive"][2] = False

    market = Market(chem, width=10)
    trades = market.clear_cell(a, [0, 2], [1, 3], tick=1, rng=rng, chem=chem, know=knowledge)
    assert len(trades) == 0


def test_full_inventory_complete_swap_frees_and_occupies_slots():
    chem = Chem(seed=1313, n_elements=10)
    a, _ = make_agents(2, seed=1313)
    a["inv_qty"][:] = 1.0
    for cid in range(INV_SLOTS):
        a["inv_cid"][0, cid] = cid
        a["inv_cid"][1, cid] = cid

    # Agent 0 gives good 0 and receives good 1; both have full inventories
    knowledge.mem_write(a, 0, K_PROP, 1, (P_NUTRITION, 80.0, 0.0), 1.0, 0)
    knowledge.mem_write(a, 1, K_PROP, 0, (P_NUTRITION, 80.0, 0.0), 1.0, 0)

    class StaticRng:
        def uniform(self, low, high):
            return 0.0
        def permutation(self, n):
            return np.arange(n)
        def integers(self, n):
            return 0

    market = Market(chem, width=10)
    trades = market.clear_cell(a, [0], [1], tick=0, rng=StaticRng(), chem=chem, know=knowledge)
    assert len(trades) == 1
    trade = trades[0]
    assert trade.a_qty > 0 and trade.b_qty > 0
