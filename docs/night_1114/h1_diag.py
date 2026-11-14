"""Diagnostic script for H1: inspect |dp/dx|, rho, |a|, speed_eq on reference world."""
from __future__ import annotations

import numpy as np

from thermobox import climate as C
from thermobox.chem import Chem
from thermobox.godot_bridge import WorldSession
from thermobox.presets import preset_args
from thermobox.terrain import generate_planet, planet_for


def main() -> None:
    ref = preset_args("reference")
    seed = int(ref["seed"])
    session = WorldSession.create(**ref, with_player=False)
    sim = session.sim
    w, h = int(sim.cfg.width), int(sim.cfg.height)
    n_elem = int(sim.cfg.n_elements)

    t = generate_planet(w, h, n_elem, rng=seed)
    p = planet_for(seed, w, h, t["elevation"], t["water"], t["river"], t["coast"])
    st = C.from_planet(p, water=t["water"], seed=seed)

    chem = Chem(
        seed,
        n_elem,
        max_atoms=None,
        thermodynamics="formation",
        barrier="bonds",
        canonical="fast",
        elements="real",
    )

    dt_s = 3600.0
    dx_m = float(np.sqrt(st.cell_area_m2))
    cfl_cap = dx_m / dt_s
    g = float(p["params"]["gravity_m_s2"])

    base_insol = np.asarray(p["insol"], dtype=np.float64).reshape(-1)
    lon_phase = np.tile(np.linspace(0.0, 2.0 * np.pi, w, endpoint=False), h)

    for tick in range(2):
        diurnal = np.maximum(0.0, np.cos(2.0 * np.pi * tick / 24.0 + lon_phase)) * np.pi
        insol = base_insol * diurnal
        C.step_climate(
            st,
            {"water": t["water"]},
            chem,
            p,
            tick,
            dt_s=dt_s,
            cell_edge_m=dx_m,
            seed=seed,
            insol_factor=insol,
            events=[],
        )

    edge = np.sqrt(st.cell_area_m2)
    radius_m = float(p["params"]["radius_m"])
    dx_grad = 2.0 * np.pi * radius_m / max(w, 1)
    dy_grad = np.pi * radius_m / max(h, 1)
    p_weight = st.surface_pressure_Pa(g, st.cell_area_m2)
    rho = p_weight * C.M_DRY_AIR / (C.R_GAS * np.maximum(st.T_air_K, 1.0))
    t_ref = float(np.mean(st.T_air_K))
    p_therm = -(rho * g * C.Z_REF) * (st.T_air_K - t_ref) / np.maximum(st.T_air_K, 1.0)
    p_tot = p_weight + p_therm
    pad = np.pad(p_tot.reshape(h, w), 1, mode="edge")
    dpdx = (pad[1:-1, 2:] - pad[1:-1, :-2]) / (2.0 * dx_grad)
    dpdy = (pad[2:, 1:-1] - pad[:-2, 1:-1]) / (2.0 * dy_grad)
    dp_grad = np.hypot(dpdx, dpdy).reshape(-1)
    ax = -dpdx.reshape(-1) / np.maximum(rho, 1e-6)
    ay = -dpdy.reshape(-1) / np.maximum(rho, 1e-6)
    a_mag = np.hypot(ax, ay)
    speed_eq = np.sqrt(np.maximum(a_mag, 0.0) * C.Z_REF / C.CH_NEUTRAL)
    speed_cur = np.hypot(st.u_wind, st.v_wind)

    pcts = [0, 5, 25, 50, 75, 95, 100]
    print(f"dx_m={dx_m:.1f} m, dt_s={dt_s:.1f} s, cfl_cap={cfl_cap:.4f} m/s, g={g:.4f} m/s^2")
    print(f"T_air_K: min={st.T_air_K.min():.2f}, mean={st.T_air_K.mean():.2f}, max={st.T_air_K.max():.2f}")
    print(f"p_weight (Pa): min={p_weight.min():.2f}, max={p_weight.max():.2f}")
    print(f"p_therm (Pa): min={p_therm.min():.2f}, max={p_therm.max():.2f}")
    for name, arr in [
        ("|dp/dx| (Pa/m)", dp_grad),
        ("rho (kg/m^3)", rho),
        ("|a| (m/s^2)", a_mag),
        ("speed_eq (m/s)", speed_eq),
        ("speed_cur (m/s)", speed_cur),
    ]:
        vals = np.percentile(arr, pcts)
        s = ", ".join(f"p{k}={v:.4e}" for k, v in zip(pcts, vals))
        print(f"{name}: {s}")
    at_cap = 100.0 * float(np.mean(speed_cur >= cfl_cap * (1.0 - 1e-6)))
    print(f"at_CFL_cap={at_cap:.2f}%")


if __name__ == "__main__":
    main()
