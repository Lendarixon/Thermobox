import pytest

from thermobox.contracts import WorldConfig, A_CONSUME
from thermobox.market import Trade
from thermobox.sim import Sim
from thermobox import inventory as inv


def test_spatial_prices_persist_across_sparse_snapshot_windows(tmp_path):
    sim = Sim(WorldConfig(seed=8, n_agents=0, max_agents=8, width=8, height=8))
    sim.tick = 24
    sim.trades_window.append(Trade(24, 0, 1, 2, 0, 1., 1, 2.))
    first = sim._snapshot()
    assert first['price_cv_pairs'] == 0
    sim.tick = 48
    # Reversed row and unequal lots: another cell's volume-weighted ratio=4.
    sim.trades_window.extend([Trade(48, 1, 3, 4, 1, 2., 0, 1.),
                              Trade(48, 1, 3, 4, 0, 3., 1, 14.),
                              Trade(48, 2, 3, 4, 2, 1., 3, 99.)])
    row = sim._snapshot()
    assert row['price_cv_cells'] == pytest.approx(1 / 3)
    assert row['price_cv_cells_recent'] == 0
    assert row['price_cv_pairs'] == 1
    assert row['price_observed_pair_cells'] == 3
    sim.tick = 72
    assert sim._snapshot()['price_cv_cells'] == pytest.approx(1 / 3)
    sim.metrics.report_md(tmp_path / 'report.md')
    report = (tmp_path / 'report.md').read_text()
    assert 'cumulative volume-weighted' in report
    assert 'mass_drift_absolute' in report


def test_leader_identity_role_and_actual_direct_consumption(tmp_path):
    sim = Sim(WorldConfig(seed=8, n_agents=0, max_agents=8, width=8, height=8))
    player = sim.add_player()
    sim.exchange_audit.resales = {2: 3.}
    sim.tick = 1
    row = sim._snapshot()
    assert row['most_traded_good_role'] == 'element'
    assert 'cid=2' in row['most_traded_good']
    assert not row['most_traded_good_consumed_directly']
    food = sim.food_cid
    inv.add(sim.a, player, food, 2.)
    sim._consume(player, {'act': A_CONSUME, 'cid': food, 'qty': 1.})
    sim.exchange_audit.resales = {food: 3.}
    sim.tick = 2
    row = sim._snapshot()
    assert row['most_traded_good_role'] == 'staple food'
    assert row['most_traded_good_consumed_directly']
    assert row['most_traded_good_consumed_units'] == pytest.approx(1.)
    sim.metrics.report_md(tmp_path / 'report.md')
    assert 'staple food cid=' in (tmp_path / 'report.md').read_text()
