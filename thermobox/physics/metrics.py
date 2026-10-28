"""Metrics and diagnostic tools for the Thermobox physics layer."""
from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence
import numpy as np


class ClosureResult(float):
    """Result of mass closure calculation.

    Behaves as a float (absolute residual), a 2-tuple (residual, relative_residual),
    and an object with .residual / .relative_residual attributes and dict key access.
    """
    residual: float
    relative_residual: float

    def __new__(cls, residual: float, relative_residual: float):
        r = float(residual)
        rel = float(relative_residual)
        obj = super().__new__(cls, r)
        obj.residual = r
        obj.relative_residual = rel
        return obj

    def __iter__(self):
        yield self.residual
        yield self.relative_residual

    def __getitem__(self, item: int | str) -> float:
        if item == 0 or item == "residual":
            return self.residual
        if item == 1 or item == "relative_residual":
            return self.relative_residual
        raise KeyError(item)

    def __len__(self) -> int:
        return 2

    def get(self, key: str, default: Any = None) -> Any:
        if key == "residual":
            return self.residual
        if key == "relative_residual":
            return self.relative_residual
        return default

    def to_dict(self) -> dict[str, float]:
        return {"residual": self.residual, "relative_residual": self.relative_residual}

    def __repr__(self) -> str:
        return f"ClosureResult(residual={self.residual:.6e}, relative_residual={self.relative_residual:.6e})"


def closure(
    total_mass_before: float,
    total_mass_after: float,
    influx: float,
    efflux: float,
) -> ClosureResult:
    """Compute mass conservation closure over an interval.

    Args:
        total_mass_before: Total system mass at start of interval.
        total_mass_after: Total system mass at end of interval.
        influx: Total mass entered into the system during interval.
        efflux: Total mass exited from the system during interval.

    Returns:
        ClosureResult containing absolute residual (after - expected) and relative residual.
    """
    expected = float(total_mass_before) + float(influx) - float(efflux)
    residual = float(total_mass_after) - expected
    denom = max(1.0, abs(expected))
    relative_residual = residual / denom
    return ClosureResult(residual, relative_residual)


class EnergyBudgetResult(tuple):
    """Result of energy budget calculation.

    Behaves as a 2-tuple (residual, relative_residual), with .residual and
    .relative_residual attributes and dict key access.
    """
    residual: float
    relative_residual: float

    def __new__(cls, residual: float, relative_residual: float):
        r = float(residual)
        rel = float(relative_residual)
        obj = super().__new__(cls, (r, rel))
        obj.residual = r
        obj.relative_residual = rel
        return obj

    def __getitem__(self, item: int | str) -> float:
        if item == "residual":
            return self.residual
        if item == "relative_residual":
            return self.relative_residual
        return super().__getitem__(item)

    def get(self, key: str, default: Any = None) -> Any:
        if key == "residual":
            return self.residual
        if key == "relative_residual":
            return self.relative_residual
        return default

    def to_dict(self) -> dict[str, float]:
        return {"residual": self.residual, "relative_residual": self.relative_residual}

    def __repr__(self) -> str:
        return f"EnergyBudgetResult(residual={self.residual:.6e}, relative_residual={self.relative_residual:.6e})"


def energy_budget(
    fuel_total: float,
    heat_total_cells: float,
    solar_in: float,
    radiated_out: float,
    chem_released: float,
    *,
    initial_energy: float = 0.0,
    work_out: float = 0.0,
) -> EnergyBudgetResult:
    """Compute energy budget conservation residual and relative residual.

    Args:
        fuel_total: Total chemical energy stored in living agents (fuel).
        heat_total_cells: Total thermal heat currently in cells.
        solar_in: Cumulative or interval solar flux absorbed.
        radiated_out: Cumulative or interval radiative heat lost to space.
        chem_released: Chemical input from sources outside the stored-energy boundary.
            Fuel burned inside this boundary is an internal transfer, not input.
        initial_energy: Stored energy at the start of the accounting interval.
        work_out: Energy exported as useful work across the boundary.
        heat_total_cells must include body sensible heat when bodies exchange heat.

    Returns:
        EnergyBudgetResult (residual, relative_residual).
    """
    stored = float(fuel_total) + float(heat_total_cells)
    net_in = (float(initial_energy) + float(solar_in) - float(radiated_out)
              + float(chem_released) - float(work_out))
    residual = stored - net_in
    scale = max(1.0, abs(net_in), abs(stored))
    relative_residual = residual / scale
    return EnergyBudgetResult(residual, relative_residual)


class StatsDict(dict):
    """Dictionary supporting attribute access for summary statistics."""
    def __getattr__(self, name: str) -> Any:
        try:
            return self[name]
        except KeyError:
            raise AttributeError(f"'StatsDict' has no attribute '{name}'")

    def __setattr__(self, name: str, value: Any) -> None:
        self[name] = value


def temperature_stats(T: Any) -> StatsDict:
    """Compute summary statistics for a temperature field or array.

    Args:
        T: Array or sequence of temperatures.

    Returns:
        StatsDict with mean, std, min, max, median, p10, p90.
    """
    arr = np.asarray(T, dtype=np.float64)
    if arr.size == 0:
        return StatsDict(
            mean=0.0,
            std=0.0,
            min=0.0,
            max=0.0,
            median=0.0,
            p10=0.0,
            p90=0.0,
        )
    return StatsDict(
        mean=float(np.mean(arr)),
        std=float(np.std(arr)),
        min=float(np.min(arr)),
        max=float(np.max(arr)),
        median=float(np.median(arr)),
        p10=float(np.percentile(arr, 10)),
        p90=float(np.percentile(arr, 90)),
    )


def _is_thermal_cause(cause: Any) -> bool:
    """Check if death cause name indicates thermal stress."""
    if not isinstance(cause, str):
        cause = str(cause)
    c = cause.lower().strip()
    return "thermal" in c or "temp" in c or c in ("heat", "cold")


def thermal_stress_deaths_share(causes: Any) -> float:
    """Compute the fraction of deaths caused by thermal stress.

    Args:
        causes: Sequence of cause strings, dict of {cause: count},
                or sequence of event dicts with a 'cause' key.

    Returns:
        Float share in [0.0, 1.0]. Returns 0.0 if there are no deaths.
    """
    if causes is None or len(causes) == 0:
        return 0.0

    if isinstance(causes, Mapping):
        total = sum(causes.values())
        if total <= 0:
            return 0.0
        thermal = sum(count for k, count in causes.items() if _is_thermal_cause(k))
        return float(thermal / total)

    total = 0
    thermal = 0
    for item in causes:
        total += 1
        cause_str = item.get("cause", "") if isinstance(item, Mapping) else str(item)
        if _is_thermal_cause(cause_str):
            thermal += 1

    if total == 0:
        return 0.0
    return float(thermal / total)


class DistributionStats(tuple):
    """3-tuple of (mean, p10, p90) supporting attribute and dict access."""
    mean: float
    p10: float
    p90: float

    def __new__(cls, mean: float, p10: float, p90: float):
        m = float(mean)
        a = float(p10)
        b = float(p90)
        obj = super().__new__(cls, (m, a, b))
        obj.mean = m
        obj.p10 = a
        obj.p90 = b
        return obj

    def __getitem__(self, item: int | str) -> float:
        if item == "mean":
            return self.mean
        if item == "p10":
            return self.p10
        if item == "p90":
            return self.p90
        return super().__getitem__(item)

    def get(self, key: str, default: Any = None) -> Any:
        if key == "mean":
            return self.mean
        if key == "p10":
            return self.p10
        if key == "p90":
            return self.p90
        return default

    def to_dict(self) -> dict[str, float]:
        return {"mean": self.mean, "p10": self.p10, "p90": self.p90}

    def __repr__(self) -> str:
        return f"DistributionStats(mean={self.mean:.4f}, p10={self.p10:.4f}, p90={self.p90:.4f})"


def body_mass_distribution(masses: Any) -> DistributionStats:
    """Compute distribution statistics (mean, p10, p90) for agent body masses.

    Args:
        masses: 1D array of body masses, or 2D array of body element masses [N, E].

    Returns:
        DistributionStats tuple (mean, p10, p90).
    """
    arr = np.asarray(masses, dtype=np.float64)
    if arr.size == 0:
        return DistributionStats(0.0, 0.0, 0.0)
    if arr.ndim == 2:
        arr = np.sum(arr, axis=-1)
    elif arr.ndim > 2:
        arr = arr.reshape(-1)
    if arr.size == 0:
        return DistributionStats(0.0, 0.0, 0.0)

    mean_val = float(np.mean(arr))
    p10_val = float(np.percentile(arr, 10))
    p90_val = float(np.percentile(arr, 90))
    return DistributionStats(mean_val, p10_val, p90_val)


body_mass_stats = body_mass_distribution


def integrity_mean(integrity: Any) -> float:
    """Compute mean structural integrity across alive agents (0..1).

    Args:
        integrity: Array or sequence of agent integrity values.

    Returns:
        Mean integrity float in 0..1 (0.0 if empty).
    """
    arr = np.asarray(integrity, dtype=np.float64)
    if arr.size == 0:
        return 0.0
    return float(np.mean(arr))


mean_integrity = integrity_mean


def damage_mean(damage: Any) -> float:
    """Compute mean accumulated damage across alive agents.

    Args:
        damage: Array or sequence of agent damage values.

    Returns:
        Mean damage float (0.0 if empty).
    """
    arr = np.asarray(damage, dtype=np.float64)
    if arr.size == 0:
        return 0.0
    return float(np.mean(arr))


mean_damage = damage_mean


def reproduction_rate_per_capita(births: float | int, population: float | int) -> float:
    """Compute per-capita reproduction rate (births / population).

    Args:
        births: Number of births in window.
        population: Current living population count.

    Returns:
        Per-capita rate float (0.0 if population <= 0).
    """
    pop = float(population)
    if pop <= 0.0:
        return 0.0
    return float(births) / pop


reproduction_rate = reproduction_rate_per_capita


def report_markdown(history: Sequence[Mapping[str, Any]], path: str | Path | None = None) -> str:
    """Generate Markdown report table from snapshot metrics history.

    Args:
        history: Sequence of metric dicts, one per snapshot.
        path: Optional file path to write the markdown to.

    Returns:
        The generated markdown string.
    """
    lines = [
        "# Physics Layer Probe Report",
        "",
        f"Total snapshots: {len(history)}",
        "",
    ]
    if not history:
        lines.append("No snapshot records available.")
        content = "\n".join(lines) + "\n"
        if path is not None:
            p = Path(path)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content, encoding="ascii")
        return content

    preferred = [
        "tick", "n_alive", "mass_drift", "mass_closure_err",
        "energy_residual", "energy_budget_err",
        "T_mean", "T_std", "mass_mean", "mass_p10", "mass_p90",
        "integrity_mean", "damage_mean", "thermal_deaths_share",
        "reproduction_rate_per_capita", "repro_rate", "births", "deaths",
    ]
    all_keys = []
    seen = set()
    for row in history:
        for k in row.keys():
            if k not in seen:
                seen.add(k)
    for k in preferred:
        if k in seen:
            all_keys.append(k)
    for k in sorted(seen):
        if k not in all_keys:
            all_keys.append(k)

    def _fmt(val: Any) -> str:
        if isinstance(val, (float, np.floating)):
            if math.isnan(val) or math.isinf(val):
                return str(val)
            if abs(val) < 1e-4 and val != 0:
                return f"{val:.3e}"
            return f"{val:.4f}"
        if isinstance(val, (int, np.integer)):
            return str(val)
        return str(val)

    latest = history[-1]
    lines.append("## Latest Snapshot Summary")
    lines.append("")
    lines.append("| Metric | Value |")
    lines.append("|:---|---:|")
    for k in all_keys:
        if k in latest:
            lines.append(f"| {k} | {_fmt(latest[k])} |")
    lines.append("")

    lines.append("## Snapshot History")
    lines.append("")
    headers = all_keys
    lines.append("| " + " | ".join(headers) + " |")
    lines.append("| " + " | ".join(["---:"] * len(headers)) + " |")
    for row in history:
        row_vals = [_fmt(row.get(k, "-")) for k in headers]
        lines.append("| " + " | ".join(row_vals) + " |")
    lines.append("")

    content = "\n".join(lines) + "\n"
    if path is not None:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="ascii")
    return content
