"""Market acceptance tests against real chemistry and knowledge APIs."""
import numpy as np
import pytest

from thermobox.chem import Chem
from thermobox.contracts import *
from thermobox import inventory as inv, knowledge
from thermobox.market import Market, Trade, most_traded_share, price_dispersion


def agents(n=2):
    a = alloc_agents(n)
    a["alive"][:] = True
    a["id"][:] = np.arange(n) + 100
    a["energy"][:] = 10
    a["genome"][:] = 128
    return a


def setup_pair():
    chem = Chem(seed=17, n_elements=10)
    a = agents()
    inv.add(a, 0, 0, 16, age=3)
    inv.add(a, 1, 1, 16, age=7)
    return a, chem, Market(chem, width=12)


def totals(a, chem):
    count = np.zeros(chem.n_compounds, dtype=np.float64)
    atoms = np.zeros(chem.n_elements, dtype=np.float64)
    for i in range(len(a["id"])):
        for cid, qty in inv.contents(a, i).items():
            count[cid] += qty
            for element in chem.graph(cid)[0]:
                atoms[element] += qty
    return count, atoms, sum(q * chem.mass(c) for c, q in enumerate(count))


def subjective_total(market, a, i, chem):
    scale = market.saturation_scale
    return sum(market.utility(a, i, c, 0, chem) * scale * np.log1p(q / scale)
               for c, q in inv.contents(a, i).items())


def test_utility_diminishes_with_quantity_and_element_satiation():
    a, chem, market = setup_pair()
    u0 = market.utility(a, 0, 0, 0, chem)
    assert u0 > 0
    assert market.utility(a, 0, 0, 4, chem) == pytest.approx(u0 / 2)
    a["sat"][0, 0] = 3
    assert market.utility(a, 0, 0, 0, chem) == pytest.approx(u0 / 4)


def test_beliefs_override_l2_and_truth_is_never_used(monkeypatch):
    a, chem, market = setup_pair()
    cid = chem.intern((0, 1), ((0, 1, 1),))
    a["l2_b"][0, P_NUTRITION] = 2
    before = market.utility(a, 0, cid, 0, chem)
    knowledge.mem_write(a, 0, K_PROP, cid, (P_NUTRITION, 8, 0), 1, 0)
    monkeypatch.setattr(chem, "properties", lambda cid: pytest.fail("truth leaked"))
    monkeypatch.setattr(chem, "exergy_value", lambda cid: pytest.fail("truth leaked"))
    assert market.utility(a, 0, cid, 0, chem) == pytest.approx(before + 6)
    a["l2_b"][0, P_ENERGY_YIELD] = 2
    a["energy"][0] = 0
    hungry = market.utility(a, 0, cid, 0, chem)
    a["energy"][0] = 100
    assert market.utility(a, 0, cid, 0, chem) < hungry


@pytest.mark.parametrize("risk", [0, 128, 255])
@pytest.mark.parametrize("timepref", [0, 255])
def test_quotes_have_positive_spread_with_noise(risk, timepref):
    a, chem, market = setup_pair()
    a["genome"][0, G_RISK] = risk
    a["genome"][0, G_TIMEPREF] = timepref
    rng = np.random.default_rng(91)
    for _ in range(30):
        assert 0 < market.bid(a, 0, 0, rng=rng) < market.ask(a, 0, 0, rng=rng)


def test_risk_narrows_spread_and_time_preference_changes_bid():
    a, chem, market = setup_pair()
    a["genome"][0, G_RISK] = 0
    cautious = market.ask(a, 0, 0) - market.bid(a, 0, 0)
    a["genome"][0, G_RISK] = 255
    assert market.ask(a, 0, 0) - market.bid(a, 0, 0) < cautious
    a["genome"][0, G_TIMEPREF] = 0
    impatient = market.bid(a, 0, 0)
    a["genome"][0, G_TIMEPREF] = 255
    assert market.bid(a, 0, 0) > impatient


def test_successful_trade_gains_conserves_and_remembers():
    a, chem, market = setup_pair()
    a["x"][:] = 2
    a["y"][:] = 3
    before = totals(a, chem)
    welfare = [subjective_total(market, a, i, chem) for i in range(2)]
    energy = a["energy"].copy()
    trades = market.clear_cell(a, [0], [1], 23, np.random.default_rng(8), chem, knowledge)
    assert len(trades) == 1
    trade = trades[0]
    assert trade[:4] == (23, 38, 100, 101)
    assert trade.a_cid == 0 and trade.b_cid == 1
    for old, new in zip(before, totals(a, chem)):
        np.testing.assert_allclose(new, old, rtol=2e-7, atol=1e-7)
    np.testing.assert_array_equal(a["energy"], energy)
    assert np.all(a["inv_qty"] >= 0)
    for i, j, given, received, ratio in ((0, 1, 0, 1, trade.b_qty / trade.a_qty),
                                        (1, 0, 1, 0, trade.a_qty / trade.b_qty)):
        assert subjective_total(market, a, i, chem) > welfare[i]
        found, value, conf = knowledge.mem_read(a, i, K_PRICE, given, 23)
        assert found and conf == 1
        np.testing.assert_allclose(value, [received, ratio, 0])
        found, value, conf = knowledge.mem_read(a, i, K_TRUST, int(a["id"][j]), 23)
        assert found and value[0] > 128 / 255
        slot = np.flatnonzero(a["inv_cid"][i] == received)[0]
        assert a["inv_age"][i, slot] == (7 if i == 0 else 3)


def test_subjective_disagreement_creates_trade_without_truth():
    a, chem, market = setup_pair()
    a["inv_qty"][a["inv_cid"] >= 0] = 1
    # Neither has a quantity advantage; each believes the other's good valuable.
    knowledge.mem_write(a, 0, K_PROP, 1, (P_NUTRITION, 9, 0), 1, 0)
    knowledge.mem_write(a, 1, K_PROP, 0, (P_NUTRITION, 9, 0), 1, 0)
    before = [subjective_total(market, a, i, chem) for i in range(2)]
    assert market.clear_cell(a, [0], [1], 0, np.random.default_rng(2), chem, knowledge)
    assert all(subjective_total(market, a, i, chem) > before[i] for i in range(2))


def test_no_mutual_gain_no_trade_or_memory_write():
    a, chem, market = setup_pair()
    a["inv_qty"][a["inv_cid"] >= 0] = 0.01
    before = {key: value.copy() for key, value in a.items()}
    assert market.clear_cell(a, [0], [1], 0, np.random.default_rng(2), chem, knowledge) == []
    for key in a:
        np.testing.assert_array_equal(a[key], before[key])


def test_full_inventories_reject_partial_swap_and_restore_ages():
    a, chem, market = setup_pair()
    for cid in range(2, 9):
        inv.add(a, 0, cid, 0.01, age=cid)
        inv.add(a, 1, cid, 0.01, age=cid + 1)
    before = {k: a[k].copy() for k in ("inv_cid", "inv_qty", "inv_age")}
    # This partial donation cannot free an inventory slot for the incoming good.
    bases = {c: market.utility(a, 0, c, 0, chem) for c in range(9)}
    assert not market._swap(a, 0, 1, 0, 1, 1, 1, bases, bases)
    for key in before:
        np.testing.assert_array_equal(a[key], before[key])


def test_second_recipient_failure_rolls_back_both_inventories(monkeypatch):
    a, chem, market = setup_pair()
    before = {key: value.copy() for key, value in a.items()}
    add = inv.add
    calls = []

    def fail_second(a, i, cid, qty, age=0):
        calls.append(i)
        return 0.0 if i == 1 else add(a, i, cid, qty, age)

    monkeypatch.setattr(inv, "add", fail_second)
    assert market.clear_cell(a, [0], [1], 0, np.random.default_rng(8), chem, knowledge) == []
    assert calls[:2] == [0, 1]
    for key in before:
        np.testing.assert_array_equal(a[key], before[key])


def test_full_inventories_can_swap_entire_outgoing_stacks():
    a, chem, market = setup_pair()
    a["inv_qty"][a["inv_cid"] >= 0] = 1
    for cid in range(2, 9):
        inv.add(a, 0, cid, 1)
        inv.add(a, 1, cid, 1)
    knowledge.mem_write(a, 0, K_PROP, 1, (P_NUTRITION, 100, 0), 1, 0)
    knowledge.mem_write(a, 1, K_PROP, 0, (P_NUTRITION, 100, 0), 1, 0)
    # Symmetric deterministic quotes produce exactly equal full-stack swaps.
    class NoNoise:
        def uniform(self, low, high):
            return 0.0
        def permutation(self, n):
            return np.arange(n)
        def integers(self, n):
            return 0
    trades = market.clear_cell(a, [0], [1], 0, NoNoise(), chem, knowledge)
    assert len(trades) == 1
    assert trades[0].a_qty == trades[0].b_qty == 1
    assert inv.total_qty(a, 0, 0) == inv.total_qty(a, 1, 1) == 0
    assert inv.total_qty(a, 0, 1) == inv.total_qty(a, 1, 0) == 1


def test_local_matching_excludes_dead_self_duplicates_and_cross_cell():
    chem = Chem(17, 10)
    a = agents(6)
    for i in range(6):
        inv.add(a, i, i % 2, 16)
    a["alive"][5] = False
    a["x"][3] = 7
    market = Market(chem)
    trades = market.clear_cell(a, [0, 0, 2, 4, 5], [0, 1, 1, 3, 5], 0,
                               np.random.default_rng(9), chem, knowledge)
    participants = [p for t in trades for p in (t.a_id, t.b_id)]
    assert len(participants) == len(set(participants))
    assert 103 not in participants and 105 not in participants
    assert len(trades) == 1


def test_repeated_random_barter_conserves_compounds_atoms_and_mass():
    chem = Chem(19, 10)
    compound = chem.intern((0, 1), ((0, 1, 1),))
    a = agents(12)
    rng = np.random.default_rng(74)
    for i in range(12):
        for cid in rng.choice([0, 1, 2, 3, compound], 3, replace=False):
            inv.add(a, i, int(cid), float(rng.uniform(1, 20)))
        a["l2_b"][i] = chem.properties(int(rng.integers(chem.n_compounds)))
    before = totals(a, chem)
    market = Market(chem)
    count = 0
    for tick in range(100):
        welfare = [subjective_total(market, a, i, chem) for i in range(12)]
        trades = market.clear_cell(a, list(range(0, 12, 2)), list(range(1, 12, 2)),
                                   tick, rng, chem, knowledge)
        count += len(trades)
        for trade in trades:
            for agent_id in (trade.a_id, trade.b_id):
                i = agent_id - 100
                assert subjective_total(market, a, i, chem) > welfare[i]
        assert np.all(np.isfinite(a["inv_qty"])) and np.all(a["inv_qty"] >= 0)
    assert count > 10
    for old, new in zip(before, totals(a, chem)):
        np.testing.assert_allclose(new, old, rtol=2e-6, atol=2e-6)


def test_seeded_matching_quotes_and_memory_are_deterministic():
    chem = Chem(17, 10)
    original = agents(8)
    for i in range(8):
        inv.add(original, i, i % 2, 16)
    copies = [{k: v.copy() for k, v in original.items()} for _ in range(2)]
    logs = []
    for a in copies:
        rng = np.random.default_rng(42)
        market = Market(chem, rng=rng)
        logs.append([market.clear_cell(a, [0, 2, 4, 6], [1, 3, 5, 7], tick,
                                        rng, chem, knowledge) for tick in range(6)])
    assert logs[0] == logs[1] and logs[0][0]
    for key in original:
        np.testing.assert_array_equal(copies[0][key], copies[1][key])


def test_metrics_normalize_orientation_pairs_and_cell_prices():
    trades = [Trade(0, 0, 1, 2, 0, 2, 1, 4),
              Trade(0, 0, 2, 1, 1, 4, 0, 2),
              Trade(0, 1, 1, 2, 0, 2, 1, 8)]
    assert most_traded_share(trades) == (1, pytest.approx(16 / 22))
    assert price_dispersion(trades) == pytest.approx(1 / 3)
    assert price_dispersion(trades, by_cell=False) == pytest.approx(np.std([2, 2, 4]) / np.mean([2, 2, 4]))
    # A distinct barter pair has its own ordinal price scale.
    trades.append(Trade(0, 0, 1, 2, 2, 1, 3, 1000))
    assert Market.price_dispersion(trades) == pytest.approx(1 / 6)
    assert Market.most_traded_share([]) == (-1, 0.0)
    assert price_dispersion([]) == 0
    assert most_traded_share([Trade(0, 0, 1, 2, 2, 1, 1, 1)]) == (1, 0.5)


@pytest.mark.parametrize("quantity", [-1, np.nan, np.inf])
def test_invalid_quantity_rejected(quantity):
    a, chem, market = setup_pair()
    with pytest.raises(ValueError):
        market.utility(a, 0, 0, quantity, chem)
