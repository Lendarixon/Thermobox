import csv
from pathlib import Path
import sys
import types
import numpy as np
import pytest

# Ensure required stub modules exist in sys.modules for thermobox package imports
if "thermobox.inventory" not in sys.modules:
    inv_mod = types.ModuleType("thermobox.inventory")
    sys.modules["thermobox.inventory"] = inv_mod

if "thermobox.knowledge" not in sys.modules:
    know_mod = types.ModuleType("thermobox.knowledge")
    know_mod.DEFAULT_DECAY = 0.01
    know_mod.belief_accuracy = lambda a, alive, chem, tick: 1.0
    sys.modules["thermobox.knowledge"] = know_mod

from thermobox.contracts import (
    METRIC_KEYS,
    PROP_DIM,
    K_PROP,
    K_CLASS,
    K_RECIPE,
    WorldConfig,
    alloc_agents,
)
from thermobox.metrics import Metrics, _gini, _trade_metrics, EmergenceMetrics


class EcologyStub:
    def __init__(self, mass=100.0, influx=0.0, efflux=0.0, energy_in=0.0, energy_out=0.0):
        self.mass = float(mass)
        self.influx_total = float(influx)
        self.efflux_total = float(efflux)
        self.energy_in_total = float(energy_in)
        self.energy_out_total = float(energy_out)

    def total_mass(self):
        return self.mass

    def pollution_index(self):
        return 0.15


class ChemStub:
    def __init__(self, n_compounds=6, assembly_indices=None):
        self.n_compounds = n_compounds
        self._assembly = assembly_indices or {}

    def mass(self, cid):
        return 2.0 + float(cid)

    def formation_energy(self, cid):
        return 1.0 + float(cid)

    def assembly_index(self, cid):
        return self._assembly.get(int(cid), int(cid))

    def properties(self, cid):
        return np.ones(PROP_DIM, dtype=np.float32)

    def features(self, cid):
        return np.zeros(8, dtype=np.float32)


def make_agents(n, energy=10.0):
    a = alloc_agents(n)
    a["alive"][:] = True
    for i in range(n):
        a["id"][i] = (i + 1) * 10
    a["energy"][:] = energy
    a["age_ticks"][:] = 5
    return a


# 1. Gini equal energies is 0
def test_gini_equal_energies_is_zero():
    # Direct function test on varying sizes
    for n in (2, 5, 20, 100):
        values = np.full(n, 17.5, dtype=np.float64)
        assert _gini(values) == 0.0

    # Snapshot integration test
    m = Metrics(WorldConfig(n_agents=8))
    a = make_agents(8, energy=25.0)
    eco = EcologyStub()
    chem = ChemStub()
    row = m.snapshot(0, a, eco, chem, [], [])
    assert row["gini_energy"] == 0.0


# 2. Gini of one-owner is near 1
def test_gini_one_owner_is_near_one():
    # Direct formula for 1 owner among n is (n - 1) / n
    for n in (10, 50, 100, 1000):
        values = np.zeros(n, dtype=np.float64)
        values[0] = 500.0
        expected = (n - 1) / n
        assert _gini(values) == pytest.approx(expected, abs=1e-6)

    # Snapshot integration with 100 agents: 1 holds all energy -> gini = 0.99
    m = Metrics(WorldConfig(n_agents=100))
    a = make_agents(100, energy=0.0)
    a["energy"][0] = 1000.0
    eco = EcologyStub()
    chem = ChemStub()
    row = m.snapshot(0, a, eco, chem, [], [])
    assert row["gini_energy"] == pytest.approx(0.99, abs=1e-5)


# 3. Gini edge cases: empty, zero sum, negative values
def test_gini_edge_cases():
    assert _gini([]) == 0.0
    assert _gini(np.array([])) == 0.0
    assert _gini([0.0, 0.0, 0.0]) == 0.0
    assert _gini([10.0]) == 0.0
    # Negative values are clipped to 0
    assert _gini([-5.0, -10.0]) == 0.0


# 4. Price dispersion across cells and trade volume share
def test_trade_price_dispersion_by_cell():
    # Cell 0: 1 of cid 1 for 2 of cid 2 -> price cid 1 in terms of cid 2 is 2.0
    # Cell 1: 1 of cid 1 for 4 of cid 2 -> price cid 1 in terms of cid 2 is 4.0
    # Across cells, prices for pair (1, 2) are [2.0, 4.0]. Mean=3.0, std=1.0, cv=1/3.
    trades = [
        (0, 0, 10, 20, 1, 1.0, 2, 2.0),
        (0, 1, 30, 40, 1, 1.0, 2, 4.0),
    ]
    share, cv = _trade_metrics(trades)
    assert cv == pytest.approx(1.0 / 3.0)
    # Total volume: cid 1 = 2, cid 2 = 6, total = 8. Largest good share = 6/8 = 0.75
    assert share == pytest.approx(6.0 / 8.0)

    # Identical prices across cells yield zero price dispersion
    identical_trades = [
        (0, 0, 10, 20, 1, 2.0, 2, 6.0),
        (0, 1, 30, 40, 1, 1.0, 2, 3.0),
    ]
    _, cv_ident = _trade_metrics(identical_trades)
    assert cv_ident == 0.0

    # Trades in the same cell alone do not measure spatial dispersion (need >= 2 cells)
    single_cell_trades = [
        (0, 0, 10, 20, 1, 1.0, 2, 2.0),
        (0, 0, 30, 40, 1, 1.0, 2, 8.0),
    ]
    _, cv_single = _trade_metrics(single_cell_trades)
    assert cv_single == 0.0

    # Dict format and reversed trade pair orientation
    dict_trades = [
        {"cell": 0, "a_cid": 1, "a_qty": 1.0, "b_cid": 2, "b_qty": 2.0},
        {"cell": 1, "a_cid": 2, "a_qty": 4.0, "b_cid": 1, "b_qty": 1.0},
    ]
    share_dict, cv_dict = _trade_metrics(dict_trades)
    assert cv_dict == pytest.approx(1.0 / 3.0)
    assert share_dict == pytest.approx(6.0 / 8.0)


# 5. Novelty spread: note_new_class and note_adoption reaching threshold
def test_novelty_spread_threshold_and_averaging():
    m = Metrics(WorldConfig(n_agents=4))
    a = make_agents(4)  # ids: 10, 20, 30, 40. Alive: 4. Threshold: (4+1)//2 = 2
    eco = EcologyStub()
    chem = ChemStub()

    # Note new class at tick 5; duplicate note at tick 10 must not alter first creation
    m.note_new_class(1, 5)
    m.note_new_class(1, 10)

    # 1 adoption: below threshold
    m.note_adoption(1, 10, 6)
    row = m.snapshot(7, a, eco, chem, [], [])
    assert row["new_classes_window"] == 1
    assert row["novelty_spread_ticks"] == 0.0

    # 2nd adoption at tick 9: threshold reached (spread = 9 - 5 = 4)
    m.note_adoption(1, 20, 9)
    row = m.snapshot(10, a, eco, chem, [], [])
    assert row["new_classes_window"] == 0
    assert row["novelty_spread_ticks"] == 4.0

    # Further adoptions do not alter fixed crossing time for class 1
    m.note_adoption(1, 30, 11)
    row = m.snapshot(12, a, eco, chem, [], [])
    assert row["novelty_spread_ticks"] == 4.0

    # Introduce class 2 created at tick 8; adoptions by 2 agents at tick 14 and 16 (spread = 16 - 8 = 8)
    m.note_new_class(2, 8)
    m.note_adoption(2, 10, 14)
    m.note_adoption(2, 20, 16)
    row = m.snapshot(18, a, eco, chem, [], [])
    # Average of spread for class 1 (4) and class 2 (8) is 6.0
    assert row["novelty_spread_ticks"] == pytest.approx(6.0)


# 6. History CSV roundtrip
def test_history_csv_roundtrip(tmp_path):
    m = Metrics(WorldConfig(n_agents=3))
    a = make_agents(3, energy=15.0)
    eco = EcologyStub(mass=120.0)
    chem = ChemStub()

    # Create several distinct snapshots
    m.snapshot(0, a, eco, chem, [], {"births": 1, "deaths_total": 0})
    eco.mass += 5.0
    eco.influx_total += 5.0
    m.snapshot(5, a, eco, chem, [], {"births": 0, "deaths_total": 1, "deaths_violence": 1})
    m.snapshot(10, a, eco, chem, [], [])

    csv_path = tmp_path / "metrics_history.csv"
    m.to_csv(csv_path)

    with csv_path.open("r", encoding="ascii", newline="") as f:
        reader = csv.DictReader(f)
        assert reader.fieldnames == METRIC_KEYS
        rows = list(reader)

    assert len(rows) == len(m.history) == 3
    for hist_row, csv_row in zip(m.history, rows):
        for k in METRIC_KEYS:
            assert float(csv_row[k]) == pytest.approx(float(hist_row[k]))


# 7. report_md contains all METRIC_KEYS names
def test_report_md_contains_all_metric_keys(tmp_path):
    m = Metrics(WorldConfig(n_agents=3))
    a = make_agents(3)
    eco = EcologyStub()
    chem = ChemStub()

    m.snapshot(0, a, eco, chem, [], [])
    m.snapshot(4, a, eco, chem, [], [])

    report_path = tmp_path / "report.md"
    m.report_md(report_path)

    content = report_path.read_text(encoding="ascii")
    assert "# Thermobox metrics" in content
    assert "Snapshots: 2" in content
    assert "| Metric | Latest value |" in content

    for key in METRIC_KEYS:
        assert f"| {key} |" in content


# 8. mass_drift zero for static state across multiple snapshots
def test_mass_drift_zero_for_static_state():
    m = Metrics(WorldConfig(n_agents=4))
    a = make_agents(4, energy=30.0)
    a["inv_cid"][0, 0] = 0
    a["inv_qty"][0, 0] = 2.0
    eco = EcologyStub(mass=250.0, influx=10.0, efflux=2.0, energy_in=20.0, energy_out=5.0)
    chem = ChemStub()

    # Sequence of snapshots with completely static state
    for tick in (0, 1, 5, 20, 50, 100):
        row = m.snapshot(tick, a, eco, chem, [], [])
        assert row["mass_drift"] == 0.0
        assert row["energy_balance_err"] == 0.0


# 9. Assembly max metric across compounds
def test_assembly_max_metrics():
    m = Metrics(WorldConfig(n_agents=2))
    a = make_agents(2)
    eco = EcologyStub()
    # Chem with compound assembly indices: 0->1, 1->7, 2->4
    chem = ChemStub(n_compounds=3, assembly_indices={0: 1, 1: 7, 2: 4})
    row = m.snapshot(0, a, eco, chem, [], [])
    assert row["assembly_max"] == 7
    assert row["n_compounds"] == 3


# 10. Event accounting: births, combat deaths, and violent deaths fraction
def test_events_births_deaths_and_violence_accounting():
    m = Metrics(WorldConfig(n_agents=4))
    a = make_agents(4)
    eco = EcologyStub()
    chem = ChemStub()

    # Event list with 1 birth, 1 regular death, 1 violent death, and 1 combat pair (1 dead)
    events = [
        {"type": "birth"},
        {"type": "death", "cause": "old_age"},
        {"type": "death", "cause": "violence"},
        {"att_dead": True, "vic_dead": False},
    ]
    row = m.snapshot(0, a, eco, chem, [], events)
    assert row["births"] == 1
    assert row["deaths_total"] == 3
    # Violent deaths: 1 cause='violence' + 1 att_dead combat death = 2 out of 3
    assert row["deaths_violence_frac"] == pytest.approx(2.0 / 3.0)


# 11. Tick ordering validation
def test_snapshot_tick_must_increase():
    m = Metrics(WorldConfig(n_agents=2))
    a = make_agents(2)
    eco = EcologyStub()
    chem = ChemStub()

    m.snapshot(10, a, eco, chem, [], [])
    with pytest.raises(ValueError, match="snapshot ticks must increase"):
        m.snapshot(10, a, eco, chem, [], [])
    with pytest.raises(ValueError, match="snapshot ticks must increase"):
        m.snapshot(5, a, eco, chem, [], [])
