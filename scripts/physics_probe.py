"""Physics probe: runs simulation with cfg.physics=True and tracks physics metrics."""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import Any
import numpy as np

# Ensure repository root is on sys.path
REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from thermobox.contracts import WorldConfig
from thermobox.sim import Sim
from thermobox.physics.metrics import (
    closure,
    energy_budget,
    temperature_stats,
    thermal_stress_deaths_share,
    body_mass_distribution,
    integrity_mean,
    damage_mean,
    reproduction_rate_per_capita,
    report_markdown,
)


def check_physics_flag_supported() -> bool:
    """Check if WorldConfig supports the 'physics' flag."""
    fields = getattr(WorldConfig, "__dataclass_fields__", {})
    return "physics" in fields or hasattr(WorldConfig, "physics")


def collect_snapshot(sim: Sim, tick: int) -> dict[str, Any]:
    """Collect physics and population metrics from a Sim instance."""
    row: dict[str, Any] = {"tick": int(tick)}
    a = getattr(sim, "a", None)
    n_alive = 0
    if a is not None and "alive" in a:
        alive_idx = np.where(a["alive"])[0]
        n_alive = len(alive_idx)
        row["n_alive"] = n_alive

        # Body mass distribution
        if "body_el" in a:
            b_masses = a["body_el"][alive_idx]
            dist = body_mass_distribution(b_masses)
            row["mass_mean"] = dist.mean
            row["mass_p10"] = dist.p10
            row["mass_p90"] = dist.p90

        # Integrity & damage
        if "integrity" in a:
            row["integrity_mean"] = integrity_mean(a["integrity"][alive_idx])
        if "damage" in a:
            row["damage_mean"] = damage_mean(a["damage"][alive_idx])

        # Body temperature
        if "T_body" in a:
            t_stats = temperature_stats(a["T_body"][alive_idx])
            row["T_mean"] = t_stats.mean
            row["T_std"] = t_stats.std
    else:
        row["n_alive"] = 0

    # Cell temperature from layers if present
    for layer in getattr(sim, "layers", []):
        body_state = getattr(layer, "body", None)
        if body_state is not None and a is not None:
            living = np.flatnonzero(a["alive"])
            dist = body_mass_distribution(body_state["body_el"][living])
            row["mass_mean"], row["mass_p10"], row["mass_p90"] = dist
            row["integrity_mean"] = integrity_mean(body_state["integrity"][living])
            row["damage_mean"] = damage_mean(body_state["damage"][living])
        if hasattr(layer, "thermal_field"):
            tf = getattr(layer, "thermal_field")
            if hasattr(tf, "T"):
                t_stats = temperature_stats(tf.T)
                row["T_cell_mean"] = t_stats.mean
                row["T_cell_std"] = t_stats.std
        if hasattr(layer, "metrics"):
            m = layer.metrics()
            if isinstance(m, dict):
                for k, v in m.items():
                    if k not in row:
                        row[k] = v

    # Reproduction & deaths
    births = getattr(sim, "_window_births", getattr(sim, "births", 0))
    deaths = getattr(sim, "_window_deaths", getattr(sim, "deaths", 0))
    row["births"] = births
    row["deaths"] = deaths
    row["reproduction_rate_per_capita"] = reproduction_rate_per_capita(births, n_alive)

    causes = getattr(sim, "_window_causes", [])
    row["thermal_deaths_share"] = thermal_stress_deaths_share(causes)

    # Ledger mass/energy closure
    if hasattr(sim, "ledger"):
        ld = sim.ledger()
        row["mass_total"] = ld.get("mass_total", 0.0)
        row["mass_drift"] = ld.get("mass_drift", 0.0)
        row["energy_balance_err"] = ld.get("energy_balance_err", 0.0)

    return row


def run_probe(seed: int = 1, ticks: int = 1000, agents: int = 200) -> list[dict[str, Any]]:
    """Build Sim with cfg.physics=True and run simulation, logging metrics every 250 ticks.

    Fails with a clear message if WorldConfig is missing the 'physics' flag.
    """
    if not check_physics_flag_supported():
        msg = (
            "WorldConfig is missing the 'physics' flag (cfg.physics=True is required for physics_probe). "
            "The physics flag has not yet been added to thermobox.contracts.WorldConfig."
        )
        raise RuntimeError(msg)

    # WorldConfig supports physics
    cfg = WorldConfig(seed=seed, n_agents=agents)
    cfg.physics = True  # type: ignore[attr-defined]

    sim = Sim(cfg)
    if (not getattr(sim.chem, "physics", False)
            or not any(getattr(layer, "name", None) == "physics" for layer in sim.layers)):
        raise RuntimeError("Physics flag exists but Sim did not activate physical chemistry and PhysicsLayer")
    reports_dir = Path("reports")
    reports_dir.mkdir(parents=True, exist_ok=True)
    report_file = reports_dir / f"physics_probe_{seed}.md"

    history: list[dict[str, Any]] = []
    print(f"Starting physics probe: seed={seed}, ticks={ticks}, agents={agents}")

    for tick in range(1, ticks + 1):
        sim.step()
        if tick % 250 == 0 or tick == ticks:
            snap = collect_snapshot(sim, tick)
            history.append(snap)
            report_markdown(history, path=report_file)
            print(
                f"[Tick {tick:5d}/{ticks}] alive={snap.get('n_alive', 0):4d} "
                f"mass_drift={snap.get('mass_drift', 0.0):+.4e} "
                f"repro_rate={snap.get('reproduction_rate_per_capita', 0.0):.4f}"
            )

    print(f"Physics probe completed. Report written to {report_file}")
    return history


def main() -> None:
    parser = argparse.ArgumentParser(description="Physics probe runner")
    parser.add_argument("pos_args", nargs="*", type=int, help="Optional positional: seed ticks agents")
    parser.add_argument("--seed", type=int, default=None, help="Random seed (default 1)")
    parser.add_argument("--ticks", type=int, default=None, help="Number of ticks (default 1000)")
    parser.add_argument("--agents", type=int, default=None, help="Initial agent count (default 200)")

    args = parser.parse_args()

    seed = 1
    ticks = 1000
    agents = 200

    pos = args.pos_args or []
    if len(pos) >= 1:
        seed = pos[0]
    if len(pos) >= 2:
        ticks = pos[1]
    if len(pos) >= 3:
        agents = pos[2]

    if args.seed is not None:
        seed = args.seed
    if args.ticks is not None:
        ticks = args.ticks
    if args.agents is not None:
        agents = args.agents

    try:
        run_probe(seed=seed, ticks=ticks, agents=agents)
    except RuntimeError as err:
        print(f"ERROR: {err}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
