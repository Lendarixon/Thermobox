"""Climate demonstration on the reference world (thermobox/presets.py, seed 1).

Runs 100 hourly ticks (with a 24-tick diurnal insolation cycle) on the
reference 32x32 planet and prints quantitative climate metrics:
- diurnal temperature cycle (T_air_K min/mean/max, drift)
- wind field (median, max, fraction at the CFL cap dx/dt)
- precipitation (total/max mm, wet cells)
- lightning flashes (count, energy J, max CAPE)
- fire (burning cells, fuel burned mol, heat released J)

Run:
    PYTHONPATH=C:/Users/ninja/Desktop/Thermobox ./venv/Scripts/python.exe scripts/climate_demo.py
"""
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

    # Generate matching terrain and planet fields for the reference seed.
    t = generate_planet(w, h, n_elem, rng=seed)
    p = planet_for(seed, w, h, t["elevation"], t["water"], t["river"], t["coast"])
    st = C.from_planet(p, water=t["water"], seed=seed)

    # Real-element chemistry for fire (fuel + O2 -> CO2 + H2O).
    chem = Chem(seed, n_elem, max_atoms=None, thermodynamics="formation",
                barrier="bonds", canonical="fast", elements="real")
    syms = chem.element_symbols
    iC, iH, iO = (syms.index(s) for s in ("C", "H", "O"))
    fuel_cid = chem.intern(
        (iC, iO, iC, iH, iH, iH, iH, iH, iH),
        ((0, 1, 1), (1, 2, 1), (0, 3, 1), (0, 4, 1), (0, 5, 1),
         (2, 6, 1), (2, 7, 1), (2, 8, 1)),
    )
    # Land cells carry combustible producer biomass; ocean cells carry none.
    land = ~np.asarray(t["water"], dtype=bool).reshape(-1)
    fuel_mol = np.where(land, 1.0e5, 0.0)

    dt_s = 3600.0
    dx_m = float(np.sqrt(st.cell_area_m2))
    cfl_cap = dx_m / dt_s

    n_ticks = 100
    t_means = []
    t_day1 = []
    wind_medians = []
    wind_maxes = []
    cfl_fracs = []
    precip_totals = []
    precip_maxes = []
    flash_count = 0
    flash_energy_total = 0.0
    cape_max = 0.0
    fire_cells_seen = set()
    burned_mol_total = 0.0
    fire_heat_total = 0.0

    base_insol = np.asarray(p["insol"], dtype=np.float64).reshape(-1)
    lon_phase = np.tile(np.linspace(0.0, 2.0 * np.pi, w, endpoint=False), h)

    for tick in range(n_ticks):
        # 24-hour diurnal modulation preserving the global mean insolation.
        diurnal = np.maximum(0.0, np.cos(2.0 * np.pi * tick / 24.0 + lon_phase)) * np.pi
        insol = base_insol * diurnal
        events = []
        C.step_climate(
            st,
            {"water": t["water"]},
            chem,
            p,
            tick,
            dt_s=dt_s,
            cell_edge_m=dx_m,
            seed=seed,
            fuel_mol=fuel_mol,
            fuel_cid=fuel_cid,
            ox_name="O2",
            insol_factor=insol,
            events=events,
        )
        # Deduct burned fuel from the land reservoir.
        fuel_mol = np.maximum(fuel_mol - st.fire, 0.0)

        t_mean = float(st.T_air_K.mean())
        t_means.append(t_mean)
        if tick < 24:
            t_day1.append(t_mean)

        speed = np.hypot(st.u_wind, st.v_wind)
        wind_medians.append(float(np.median(speed)))
        wind_maxes.append(float(speed.max()))
        cfl_fracs.append(float(np.mean(speed >= cfl_cap * (1.0 - 1e-6))))

        precip_totals.append(float(st.precip_kg.sum()))
        precip_maxes.append(float(st.precip_kg.max()))

        cape = C.cape_field(st, p, st.cell_area_m2)
        cape_max = max(cape_max, float(cape.max()))

        for ev in events:
            if ev["type"] == "lightning":
                flash_count += 1
                flash_energy_total += float(ev["energy_J"])
            elif ev["type"] == "fire":
                fire_cells_seen.add(int(ev["cell"]))

        burned_mol_total += float(st.fire.sum())
        fire_heat_total += float(st.fire_heat_J.sum())

    drift_100 = t_means[-1] - t_means[0]
    drift_last24 = t_means[-1] - t_means[-25] if len(t_means) >= 25 else drift_100

    print(f"=== Climate Demo: preset='reference' seed={seed} ({w}x{h}={st.n_cells} cells, {n_ticks} ticks) ===")
    print(f"Temperature (K): init={t_means[0]:.2f}, end={t_means[-1]:.2f}, "
          f"day1_min={min(t_day1):.2f}, day1_max={max(t_day1):.2f}, "
          f"drift_100={drift_100:+.3f} K, drift_last24={drift_last24:+.3f} K")
    print(f"Wind (m/s): CFL_cap={cfl_cap:.4f}, median={np.mean(wind_medians):.4f}, "
          f"max={max(wind_maxes):.4f}, at_CFL_cap={100.0 * np.mean(cfl_fracs):.2f}%")
    print(f"Precipitation (mm/tick): mean_grid_sum={np.mean(precip_totals):.4f}, "
          f"max_cell={max(precip_maxes):.4f}")
    print(f"Lightning: flashes={flash_count}, total_energy={flash_energy_total:.3e} J, "
          f"max_CAPE={cape_max:.1f} J/kg")
    print(f"Fire: burned_cells={len(fire_cells_seen)}/{int(land.sum())} land cells, "
          f"burned_mass={burned_mol_total:.3e} mol, heat={fire_heat_total:.3e} J")


if __name__ == "__main__":
    main()
