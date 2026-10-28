"""Unit tests for thermobox.physics.metrics on synthetic arrays."""
import math
import numpy as np
import pytest
from pathlib import Path

from thermobox.physics.metrics import (
    closure,
    ClosureResult,
    energy_budget,
    EnergyBudgetResult,
    temperature_stats,
    StatsDict,
    thermal_stress_deaths_share,
    body_mass_distribution,
    DistributionStats,
    integrity_mean,
    damage_mean,
    reproduction_rate_per_capita,
    report_markdown,
)
from scripts import physics_probe


def test_closure_exact_conservation():
    m0 = 100.0
    influx = 25.0
    efflux = 15.0
    m1 = m0 + influx - efflux  # 110.0

    res = closure(m0, m1, influx, efflux)

    # Behaves as float
    assert abs(res) < 1e-12
    assert float(res) == pytest.approx(0.0)

    # Behaves as tuple / unpacking
    residual, rel_residual = res
    assert residual == pytest.approx(0.0)
    assert rel_residual == pytest.approx(0.0)

    # Attributes and dict access
    assert res.residual == pytest.approx(0.0)
    assert res.relative_residual == pytest.approx(0.0)
    assert res["residual"] == pytest.approx(0.0)
    assert res["relative_residual"] == pytest.approx(0.0)
    assert len(res) == 2
    assert res.get("residual") == pytest.approx(0.0)


def test_closure_imbalance():
    m0 = 200.0
    influx = 0.0
    efflux = 0.0
    m1 = 180.0  # Lost 20.0 mass units

    res = closure(m0, m1, influx, efflux)
    assert res.residual == pytest.approx(-20.0)
    assert res.relative_residual == pytest.approx(-20.0 / 200.0)

    # Mass creation
    m1_gain = 250.0
    res_gain = closure(m0, m1_gain, influx, efflux)
    assert res_gain.residual == pytest.approx(50.0)
    assert res_gain.relative_residual == pytest.approx(50.0 / 200.0)


def test_closure_zero_denominator():
    # When expected mass is 0.0, denominator should be clamped to 1.0 (no division by zero)
    res = closure(0.0, 0.0, 0.0, 0.0)
    assert res.residual == 0.0
    assert res.relative_residual == 0.0

    res2 = closure(0.0, 5.0, 0.0, 0.0)
    assert res2.residual == 5.0
    assert res2.relative_residual == 5.0


def test_energy_budget_balanced():
    fuel_total = 40.0
    heat_total_cells = 60.0  # stored = 100.0
    solar_in = 150.0
    radiated_out = 70.0
    chem_released = 20.0  # net_in = 150 - 70 + 20 = 100.0

    eb = energy_budget(fuel_total, heat_total_cells, solar_in, radiated_out, chem_released)

    # Tuple unpacking
    res, rel = eb
    assert res == pytest.approx(0.0)
    assert rel == pytest.approx(0.0)

    # Attributes and indexing
    assert eb.residual == pytest.approx(0.0)
    assert eb.relative_residual == pytest.approx(0.0)
    assert eb["residual"] == pytest.approx(0.0)
    assert eb["relative_residual"] == pytest.approx(0.0)
    assert eb.get("residual") == pytest.approx(0.0)
    assert eb.to_dict()["residual"] == pytest.approx(0.0)


def test_energy_budget_imbalances():
    # Stored 120 vs net in 100 -> residual +20
    eb_excess = energy_budget(60.0, 60.0, 100.0, 20.0, 20.0)
    assert eb_excess.residual == pytest.approx(20.0)
    assert eb_excess.relative_residual == pytest.approx(20.0 / 120.0)

    # Stored 80 vs net in 100 -> residual -20
    eb_deficit = energy_budget(40.0, 40.0, 100.0, 20.0, 20.0)
    assert eb_deficit.residual == pytest.approx(-20.0)
    assert eb_deficit.relative_residual == pytest.approx(-20.0 / 100.0)

    # Zero scale edge case
    eb_zero = energy_budget(0.0, 0.0, 0.0, 0.0, 0.0)
    assert eb_zero.residual == 0.0
    assert eb_zero.relative_residual == 0.0


def test_temperature_stats_synthetic_1d():
    rng = np.random.default_rng(42)
    T = rng.normal(loc=300.0, scale=15.0, size=500)

    stats = temperature_stats(T)
    assert isinstance(stats, StatsDict)
    assert stats.mean == pytest.approx(float(np.mean(T)))
    assert stats.std == pytest.approx(float(np.std(T)))
    assert stats.min == pytest.approx(float(np.min(T)))
    assert stats.max == pytest.approx(float(np.max(T)))
    assert stats.median == pytest.approx(float(np.median(T)))
    assert stats.p10 == pytest.approx(float(np.percentile(T, 10)))
    assert stats.p90 == pytest.approx(float(np.percentile(T, 90)))

    # Dictionary access
    assert stats["mean"] == stats.mean
    assert stats["p10"] == stats.p10


def test_temperature_stats_synthetic_2d():
    # 2D cell grid
    grid = np.arange(100, dtype=np.float64).reshape((10, 10))
    stats = temperature_stats(grid)
    assert stats.min == 0.0
    assert stats.max == 99.0
    assert stats.mean == pytest.approx(49.5)


def test_temperature_stats_empty():
    stats = temperature_stats([])
    assert stats.mean == 0.0
    assert stats.std == 0.0
    assert stats.min == 0.0
    assert stats.max == 0.0


def test_thermal_stress_deaths_share():
    # Sequence of strings
    causes = ["thermal_stress", "starve", "thermal_stress", "violence"]
    assert thermal_stress_deaths_share(causes) == pytest.approx(0.5)

    # Case insensitivity and variations
    mixed = ["Thermal_Stress", "temp_stress", "heat", "cold", "starvation"]
    assert thermal_stress_deaths_share(mixed) == pytest.approx(4.0 / 5.0)

    # Dict of counts
    counts = {"thermal_stress": 3, "starve": 7}
    assert thermal_stress_deaths_share(counts) == pytest.approx(0.3)

    # List of event dicts
    event_list = [
        {"cause": "thermal_stress"},
        {"cause": "starvation"},
        {"cause": "thermal"},
    ]
    assert thermal_stress_deaths_share(event_list) == pytest.approx(2.0 / 3.0)

    # No thermal causes
    non_thermal = ["starve", "age", "violence"]
    assert thermal_stress_deaths_share(non_thermal) == 0.0

    # Empty inputs
    assert thermal_stress_deaths_share([]) == 0.0
    assert thermal_stress_deaths_share({}) == 0.0
    assert thermal_stress_deaths_share(None) == 0.0
    assert thermal_stress_deaths_share({"starve": 0}) == 0.0


def test_body_mass_distribution_1d():
    masses = np.array([10.0, 20.0, 30.0, 40.0, 50.0, 60.0, 70.0, 80.0, 90.0, 100.0])
    dist = body_mass_distribution(masses)

    assert isinstance(dist, DistributionStats)
    assert dist.mean == pytest.approx(55.0)
    assert dist.p10 == pytest.approx(float(np.percentile(masses, 10)))
    assert dist.p90 == pytest.approx(float(np.percentile(masses, 90)))

    # Unpacking
    m, p10, p90 = dist
    assert m == dist.mean
    assert p10 == dist.p10
    assert p90 == dist.p90

    # Dict access
    assert dist["mean"] == dist.mean
    assert dist["p10"] == dist.p10
    assert dist.get("p90") == dist.p90


def test_body_mass_distribution_2d_body_el():
    # N=4 agents, E=3 elements: row sum gives agent masses [6, 15, 24, 33]
    body_el = np.array([
        [1.0, 2.0, 3.0],
        [4.0, 5.0, 6.0],
        [7.0, 8.0, 9.0],
        [10.0, 11.0, 12.0],
    ])
    dist = body_mass_distribution(body_el)
    masses = np.array([6.0, 15.0, 24.0, 33.0])
    assert dist.mean == pytest.approx(float(np.mean(masses)))
    assert dist.p10 == pytest.approx(float(np.percentile(masses, 10)))
    assert dist.p90 == pytest.approx(float(np.percentile(masses, 90)))


def test_body_mass_distribution_empty():
    dist = body_mass_distribution([])
    assert dist.mean == 0.0
    assert dist.p10 == 0.0
    assert dist.p90 == 0.0


def test_integrity_and_damage_mean():
    integrity = np.array([1.0, 0.8, 0.6, 0.4])
    assert integrity_mean(integrity) == pytest.approx(0.7)
    assert integrity_mean([]) == 0.0

    damage = np.array([0.0, 0.1, 0.2, 0.3])
    assert damage_mean(damage) == pytest.approx(0.15)
    assert damage_mean([]) == 0.0


def test_reproduction_rate_per_capita():
    assert reproduction_rate_per_capita(15, 100) == pytest.approx(0.15)
    assert reproduction_rate_per_capita(0, 100) == 0.0
    assert reproduction_rate_per_capita(10, 0) == 0.0
    assert reproduction_rate_per_capita(10, -5) == 0.0


def test_report_markdown_formatting(tmp_path):
    history = [
        {
            "tick": 250,
            "n_alive": 190,
            "mass_drift": 0.0001,
            "T_mean": 298.5,
            "mass_mean": 45.2,
            "integrity_mean": 0.95,
            "damage_mean": 0.02,
            "thermal_deaths_share": 0.05,
            "reproduction_rate_per_capita": 0.08,
        },
        {
            "tick": 500,
            "n_alive": 210,
            "mass_drift": -0.0002,
            "T_mean": 301.2,
            "mass_mean": 47.1,
            "integrity_mean": 0.92,
            "damage_mean": 0.04,
            "thermal_deaths_share": 0.10,
            "reproduction_rate_per_capita": 0.12,
        },
    ]

    out_file = tmp_path / "probe_test.md"
    md = report_markdown(history, path=out_file)

    assert "# Physics Layer Probe Report" in md
    assert "Total snapshots: 2" in md
    assert "## Latest Snapshot Summary" in md
    assert "## Snapshot History" in md
    assert "tick" in md
    assert "250" in md
    assert "500" in md
    assert out_file.exists()
    file_content = out_file.read_text(encoding="ascii")
    assert file_content == md


def test_report_markdown_empty(tmp_path):
    out_file = tmp_path / "empty_report.md"
    md = report_markdown([], path=out_file)
    assert "Total snapshots: 0" in md
    assert "No snapshot records available." in md
    assert out_file.exists()


def test_physics_probe_fails_when_flag_missing(monkeypatch):
    # Card F requirement: builds Sim with cfg.physics=True
    # (WorldConfig will get the flag later; until then it must fail with a clear message if the flag is missing)
    monkeypatch.setattr(physics_probe, "check_physics_flag_supported", lambda: False)
    with pytest.raises(RuntimeError) as excinfo:
        physics_probe.run_probe(seed=1, ticks=10, agents=10)
    assert "missing the 'physics' flag" in str(excinfo.value)


def test_collect_snapshot_synthetic_sim():
    # Test collect_snapshot on a synthetic mock Sim object
    class MockSim:
        def __init__(self):
            self.a = {
                "alive": np.array([True, True, False, True]),
                "body_el": np.array([
                    [10.0, 5.0],
                    [20.0, 10.0],
                    [0.0, 0.0],
                    [15.0, 5.0],
                ]),
                "integrity": np.array([1.0, 0.8, 0.0, 0.9]),
                "damage": np.array([0.0, 0.2, 1.0, 0.1]),
                "T_body": np.array([300.0, 305.0, 0.0, 295.0]),
            }
            self.births = 3
            self.deaths = 1
            self._window_births = 3
            self._window_deaths = 1
            self._window_causes = ["thermal_stress"]
            self.layers = []

        def ledger(self):
            return {"mass_total": 65.0, "mass_drift": 0.0, "energy_balance_err": 0.0}

    mock_sim = MockSim()
    snap = physics_probe.collect_snapshot(mock_sim, tick=250)

    assert snap["tick"] == 250
    assert snap["n_alive"] == 3
    assert snap["mass_mean"] == pytest.approx((15.0 + 30.0 + 20.0) / 3.0)
    assert snap["integrity_mean"] == pytest.approx((1.0 + 0.8 + 0.9) / 3.0)
    assert snap["damage_mean"] == pytest.approx((0.0 + 0.2 + 0.1) / 3.0)
    assert snap["T_mean"] == pytest.approx((300.0 + 305.0 + 295.0) / 3.0)
    assert snap["thermal_deaths_share"] == 1.0
    assert snap["reproduction_rate_per_capita"] == pytest.approx(3.0 / 3.0)
    assert snap["mass_total"] == 65.0
    assert snap["mass_drift"] == 0.0
