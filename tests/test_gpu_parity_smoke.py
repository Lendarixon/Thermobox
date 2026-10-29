"""Smoke for scripts/gpu_parity.py on the Taichi CPU backend (slow-safe)."""
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.gpu_parity import SUMMARY_METRICS, run_parity


def _finite(x):
    if isinstance(x, dict):
        return all(_finite(v) for v in x.values())
    if isinstance(x, (list, tuple)):
        return all(_finite(v) for v in x)
    if isinstance(x, (int, float)):
        return math.isfinite(float(x))
    if x is None:
        return True
    return True


def test_gpu_parity_smoke(tmp_path):
    result = run_parity([1], n=200, ticks=20, every=10)
    assert result["backend"] == "cpu"
    assert len(result["seeds"]) == 1
    entry = result["seeds"][0]
    for key in ("seed", "ticks_sampled", "cpu", "gpu", "summary", "ks"):
        assert key in entry
    assert len(entry["cpu"]) == len(entry["gpu"]) == 3  # t=0,10,20
    for side in ("cpu", "gpu"):
        for row in entry[side]:
            for key in ("tick", "alive", "births", "deaths", "deaths_violence",
                        "deaths_by_cause", "mean_energy", "median_energy", "gini_energy",
                        "mass_total", "mean_inv_mass", "action_shares_current"):
                assert key in row, (side, key)
            assert row["alive"] > 0
    assert _finite(entry["cpu"]) and _finite(entry["gpu"]) and _finite(entry["summary"])
    for m in SUMMARY_METRICS:
        s = entry["summary"][m]
        for key in ("cpu", "gpu", "max_abs_gap", "max_rel_gap", "cpu_final", "gpu_final"):
            assert key in s
        assert math.isfinite(s["max_abs_gap"]) and math.isfinite(s["max_rel_gap"])
    assert math.isfinite(entry["ks"]["statistic"]) and 0.0 <= entry["ks"]["statistic"] <= 1.0
    dest = tmp_path / "parity.json"
    dest.write_text(json.dumps(result, indent=2), encoding="utf-8")
    assert json.loads(dest.read_text(encoding="utf-8"))["seeds"][0]["cpu"][-1]["alive"] > 0
