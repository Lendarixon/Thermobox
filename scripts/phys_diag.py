"""Physics Layer Diagnostics (scripts/phys_diag.py).

Tracks per-250-tick:
- T field stats (mean, min, max, std)
- T_opt distribution of agents vs ambient T
- Causes of death
- Fuel/energy mean
- Body mass
- Heat budget & ledger conservation
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path
import numpy as np

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from thermobox.contracts import WorldConfig
from thermobox.sim import Sim


def run_diagnostics(ticks: int = 1000, n_agents: int = 1000, seed: int = 1, interval: int = 250):
    cfg = WorldConfig(
        seed=seed,
        n_agents=n_agents,
        max_agents=max(2000, n_agents * 2),
        physics=True,
    )
    sim = Sim(cfg)
    phys_layer = None
    for layer in getattr(sim, "layers", []):
        if getattr(layer, "name", "") == "physics":
            phys_layer = layer
            break

    print(f"=== PhysDiag: seed={seed}, agents={n_agents}, ticks={ticks}, interval={interval} ===")

    def print_stats(tick: int):
        alive_idx = np.flatnonzero(sim.a["alive"])
        n_alive = len(alive_idx)
        tf = phys_layer.thermal_field if phys_layer else None
        
        # 1. T field stats
        if tf is not None:
            t_mean = float(np.mean(tf.T))
            t_std = float(np.std(tf.T))
            t_min = float(np.min(tf.T))
            t_max = float(np.max(tf.T))
            t_field_str = f"T_field: mean={t_mean:.3f} std={t_std:.3f} [{t_min:.3f}, {t_max:.3f}]"
        else:
            t_field_str = "T_field: N/A"

        # 2. T_opt distribution of agents vs ambient T
        if phys_layer is not None and n_alive > 0:
            t_opt = phys_layer.physio["T_opt"][alive_idx]
            t_opt_mean = float(np.mean(t_opt))
            t_opt_std = float(np.std(t_opt))
            t_opt_min = float(np.min(t_opt))
            t_opt_max = float(np.max(t_opt))

            agent_cells = [phys_layer._cell(i) for i in alive_idx]
            agent_amb_T = [tf.T_at(c) for c in agent_cells]
            amb_mean = float(np.mean(agent_amb_T))
            amb_std = float(np.std(agent_amb_T))

            tb = phys_layer.body.T_body[alive_idx]
            tb_mean = float(np.mean(tb))
            tb_std = float(np.std(tb))

            t_opt_str = (f"T_opt: {t_opt_mean:.3f}+/-{t_opt_std:.3f} [{t_opt_min:.3f}, {t_opt_max:.3f}] | "
                         f"T_amb: {amb_mean:.3f}+/-{amb_std:.3f} | T_body: {tb_mean:.3f}+/-{tb_std:.3f}")
        else:
            t_opt_str = "T_opt: N/A (no living agents)"

        # 3. Causes of death
        if phys_layer is not None:
            causes = phys_layer.deaths_causes_total
            total_d = len(causes)
            if total_d > 0:
                from collections import Counter
                c_counts = Counter(causes)
                causes_str = "Deaths: " + ", ".join(f"{k}={v} ({100.0*v/total_d:.1f}%)" for k, v in c_counts.most_common())
            else:
                causes_str = "Deaths: none"
        else:
            causes_str = f"Deaths: {sim.deaths}"

        # 4. Fuel/energy mean
        if n_alive > 0:
            fuel_mean = float(np.mean(phys_layer.body.fuel[alive_idx])) if phys_layer else float(np.mean(sim.a["energy"][alive_idx]))
            energy_mean = float(np.mean(sim.a["energy"][alive_idx]))
            fuel_str = f"Fuel/Energy: fuel_mean={fuel_mean:.2f}, sim_energy_mean={energy_mean:.2f}"
        else:
            fuel_str = "Fuel/Energy: N/A"

        # 5. Body mass
        if phys_layer is not None and n_alive > 0:
            from thermobox.physics.body import body_mass
            bm = body_mass(phys_layer.body, alive_idx)
            bm_mean = float(np.mean(bm))
            bm_std = float(np.std(bm))
            bm_min = float(np.min(bm))
            bm_max = float(np.max(bm))
            integ_mean = float(np.mean(phys_layer.body.integrity[alive_idx]))
            dam_mean = float(np.mean(phys_layer.body.damage[alive_idx]))
            mass_str = f"BodyMass: {bm_mean:.2f}+/-{bm_std:.2f} [{bm_min:.2f}, {bm_max:.2f}] | integ={integ_mean:.3f} dam={dam_mean:.3f}"
        else:
            mass_str = "BodyMass: N/A"

        # 6. Heat budget & ledger
        ledger = sim.ledger()
        m_drift = ledger["mass_drift"]
        m_drift_abs = ledger["mass_drift_absolute"]
        e_err = ledger["energy_balance_err"]
        if phys_layer is not None:
            m = phys_layer.metrics()
            q_res = m.get("phys_heat_budget_residual", 0.0)
            budget_str = (f"Budget: heat_res={q_res:.2f} | ledger_e_err={e_err:.2f} | "
                          f"m_drift={m_drift:.4e} (abs={m_drift_abs:.2f})")
        else:
            budget_str = f"Budget: ledger_e_err={e_err:.2f} | m_drift={m_drift:.4e}"

        print(f"\n[Tick {tick:4d}] Alive: {n_alive:4d} | Births: {sim.births:4d} | Deaths: {sim.deaths:4d}")
        print(f"  {t_field_str}")
        print(f"  {t_opt_str}")
        print(f"  {causes_str}")
        print(f"  {fuel_str}")
        print(f"  {mass_str}")
        print(f"  {budget_str}")

    print_stats(0)
    for t in range(1, ticks + 1):
        sim.step()
        if t % interval == 0 or t == ticks:
            print_stats(t)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Physics diagnostics runner")
    parser.add_argument("--ticks", type=int, default=1000)
    parser.add_argument("--agents", type=int, default=1000)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--interval", type=int, default=250)
    args = parser.parse_args()
    run_diagnostics(ticks=args.ticks, n_agents=args.agents, seed=args.seed, interval=args.interval)
