import csv
import numpy as np
import pytest

from thermobox.contracts import *
from thermobox.chem import Chem
from thermobox import inventory as inv, knowledge as know
from thermobox.metrics import Metrics


class EcologyStub:
    def __init__(self):
        self.mass = 100.0
        self.influx_total = 7.0
        self.energy_in_total = 2.0
        self.efflux_total = 0.0
        self.energy_out_total = 0.0

    def total_mass(self):
        return self.mass

    def pollution_index(self):
        return .25


def fixture():
    a = alloc_agents(4)
    a["alive"][:3] = True
    a["id"][:] = [10, 20, 30, 40]
    a["energy"][:] = [0, 10, 20, 0]
    a["age_ticks"][:] = [3, 6, 9, 100]
    a["genome"][2] = 255
    return Metrics(WorldConfig(n_agents=3)), a, EcologyStub(), Chem(1, 8)


def test_synthetic_snapshot_all_keys_and_population_statistics():
    metrics, a, eco, chem = fixture()
    inv.add(a, 0, 0, 2)
    # Inventory in a dead row remains in the mass boundary until transferred.
    inv.add(a, 3, 1, 3)
    know.mem_write(a, 0, K_PROP, 0, (P_TOXICITY, chem.properties(0)[P_TOXICITY], 0), 1, 0)
    row = metrics.snapshot(0, a, eco, chem, [], {"births": 2, "deaths_total": 4, "deaths_violence": 1})
    assert set(row) == set(METRIC_KEYS)
    assert all(np.isfinite(x) for x in row.values())
    assert row["n_alive"] == 3
    assert row["mass_total"] == pytest.approx(100 + 2 * chem.mass(0) + 3 * chem.mass(1))
    assert row["mass_drift"] == row["energy_balance_err"] == 0
    assert row["gini_energy"] == pytest.approx(4 / 9)
    assert row["energy_total"] == 30
    assert row["gene_diversity"] == pytest.approx(2 / 9)
    assert row["mean_age"] == 6
    assert row["births"] == 2 and row["deaths_total"] == 4
    assert row["deaths_violence_frac"] == .25
    assert row["belief_accuracy"] == 1
    assert row["pollution_index"] == .25
    row["n_alive"] = 999
    assert metrics.history[0]["n_alive"] == 3


def test_mass_and_energy_drift_with_cumulative_flows():
    m, a, eco, chem = fixture()
    m.snapshot(5, a, eco, chem, [], [])
    eco.mass += 4
    eco.influx_total += 6
    eco.efflux_total += 2
    a["energy"][1] += 3
    eco.energy_in_total += 5
    eco.energy_out_total += 2
    row = m.snapshot(6, a, eco, chem, [], [])
    assert row["mass_drift"] == row["energy_balance_err"] == 0
    eco.mass += .75
    a["energy"][0] += 1.25
    row = m.snapshot(7, a, eco, chem, [], [])
    assert row["mass_drift"] == pytest.approx(.75)
    assert row["energy_balance_err"] == pytest.approx(1.25)


def test_pending_death_drop_and_emission_do_not_change_total_mass():
    m, a, eco, chem = fixture()
    inv.add(a, 0, 0, 2)
    before = m.snapshot(0, a, eco, chem, [], {})["mass_total"]
    inv.remove(a, 0, 0, 2)
    a["alive"][0] = False
    event = dict(outcome="repelled", att_dead=True, vic_dead=False, drop={0: 2})
    row = m.snapshot(1, a, eco, chem, [], [event])
    assert row["mass_total"] == before
    assert row["mass_drift"] == 0
    assert row["deaths_violence_frac"] == row["deaths_total"] == 1
    eco.mass += chem.mass(0) * 2
    row = m.snapshot(2, a, eco, chem, [], [dict(event, drop_emitted=True)])
    assert row["mass_total"] == before


def test_energy_includes_formation_energy_and_event_counter_overrides():
    m, a, eco, chem = fixture()
    cid = chem.intern((0, 1), ((0, 1, 1),))
    inv.add(a, 0, cid, 2)
    eco.waste_cid = np.array([[cid, -1]])
    eco.waste_qty = np.array([[3.0, 0]])
    row = m.snapshot(0, a, eco, chem, [], {"waste": {cid: 1}})
    assert row["energy_total"] == pytest.approx(30 + 6 * chem.formation_energy(cid))
    eco.mass += 4
    a["energy"][0] += 5
    row = m.snapshot(1, a, eco, chem, [], {"waste": {cid: 1}, "mass_influx_total": 11,
                                        "energy_in_total": 7})
    assert row["mass_drift"] == row["energy_balance_err"] == 0


def test_trade_share_and_price_cv_grouped_by_cell_and_pair():
    m, a, eco, chem = fixture()
    trades = [(0, 0, 10, 20, 0, 1, 1, 2),
              (0, 0, 20, 10, 1, 4, 0, 1),  # Same pair reversed: price four.
              (0, 1, 10, 30, 0, 1, 1, 20),
              (0, 0, 10, 30, 2, 1, 3, 50)]
    row = m.snapshot(0, a, eco, chem, trades, [])
    assert row["price_cv_cells"] == pytest.approx(17 / 23)
    assert row["most_traded_share"] == pytest.approx(50 / 80)


def test_novelty_first_creation_distinct_reachable_adoption_and_window():
    m, a, eco, chem = fixture()
    m.note_new_class(0, 3)
    m.note_new_class(0, 8)  # Must not reset first creation.
    m.note_adoption(0, 10, 5)
    m.note_adoption(0, 10, 6)  # Duplicate adoption does not advance threshold.
    m.note_adoption(0, 40, 4)  # Dead agent is unreachable.
    m.note_adoption(0, 20, 9)
    row = m.snapshot(6, a, eco, chem, [], [])
    assert row["new_classes_window"] == 1
    assert row["novelty_spread_ticks"] == 0
    row = m.snapshot(10, a, eco, chem, [], [])
    assert row["new_classes_window"] == 0
    assert row["novelty_spread_ticks"] == 6
    m.note_adoption(0, 30, 11)
    assert m.snapshot(11, a, eco, chem, [], [])["novelty_spread_ticks"] == 6


def test_novelty_observed_inventory_and_knowledge():
    m, a, eco, chem = fixture()
    m.note_new_class(0, 1)
    inv.add(a, 0, 0, 1)
    know.mem_write(a, 1, K_CLASS, 0, (1, 0, 0), 1, 2)
    assert m.snapshot(4, a, eco, chem, [], [])["novelty_spread_ticks"] == 3


def test_empty_population_reports_exports_and_tick_order(tmp_path):
    m, a, eco, chem = fixture()
    m.to_csv(tmp_path / "empty.csv")
    m.report_md(tmp_path / "empty.md")
    assert (tmp_path / "empty.csv").read_text("ascii").strip().split(",") == METRIC_KEYS
    a["alive"][:] = False
    row = m.snapshot(0, a, eco, chem, None, None)
    for key in ("n_alive", "gini_energy", "gene_diversity", "mean_age", "belief_accuracy",
                "deaths_violence_frac", "price_cv_cells", "most_traded_share"):
        assert row[key] == 0
    m.to_csv(tmp_path / "metrics.csv")
    m.report_md(tmp_path / "metrics.md")
    with (tmp_path / "metrics.csv").open(encoding="ascii", newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == 1 and int(rows[0]["tick"]) == 0
    report = (tmp_path / "metrics.md").read_text("ascii")
    assert all(key in report for key in METRIC_KEYS)
    for tick in (-1, 0):
        with pytest.raises(ValueError):
            m.snapshot(tick, a, eco, chem, [], [])
