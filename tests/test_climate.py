"""W14 climate: conservation, equilibrium, lightning, fire, determinism.

Run: PYTHONPATH=<repo> venv/Scripts/python.exe -m pytest -q tests/test_climate.py
"""
import numpy as np
import pytest

from thermobox import climate as C
from thermobox.chem import Chem
from thermobox.terrain import generate_planet, planet_for
from thermobox import planet_gen


@pytest.fixture(scope="module")
def world():
    t = generate_planet(16, 16, 9, rng=1001)
    p = planet_for(1001, 16, 16, t["elevation"], t["water"], t["river"], t["coast"])
    return t, p


@pytest.fixture(scope="module")
def chem():
    c = Chem(1, 9, max_atoms=None, thermodynamics="formation",
             barrier="bonds", canonical="fast", elements="real")
    return c


def _state(world, seed=1):
    t, p = world
    return C.from_planet(p, water=t["water"], seed=seed)


# ---------------------------------------------------------------------------
# Gas columns
# ---------------------------------------------------------------------------
def test_column_mass_matches_hydrostatic_initialisation(world):
    """n_i = p_i A /(M_i g): the column mass is the declared atmosphere."""
    t, p = world
    st = _state(world)
    g = p["params"]["gravity_m_s2"]
    area = st.cell_area_m2
    for name, pa in p["atmosphere"]["species_Pa"].items():
        n = st.gas_mol[0, st.index(name)]
        expect = pa * area / (st.molar_mass[name] * g)
        assert n == pytest.approx(expect, rel=1e-9)
    # Surface pressure from the column weight reproduces the declared pressure.
    ps = st.surface_pressure_Pa(g, area)[0]
    assert ps == pytest.approx(p["atmosphere"]["pressure_Pa"], rel=1e-6)


def test_gas_mass_is_conserved_over_a_step(world):
    """Advection + diffusion + water cycle never create or destroy gas mass."""
    t, p = world
    st = _state(world)
    before = st.gas_mass_kg()
    for tick in range(5):
        C.step_climate(st, {"water": t["water"]}, None, p, tick)
    after = st.gas_mass_kg()
    assert after == pytest.approx(before, rel=1e-9)


def test_advection_is_conservative_and_never_negative(world):
    t, p = world
    st = _state(world)
    st.u_wind = np.full(st.n_cells, 0.3)
    st.v_wind = np.full(st.n_cells, -0.2)
    total = st.gas_mol.sum()
    C.advect_gases(st, 3600.0, 1000.0)
    assert st.gas_mol.sum() == pytest.approx(total, rel=1e-12)
    assert (st.gas_mol >= 0).all()


def test_diffusion_is_conservative(world):
    t, p = world
    st = _state(world)
    total = st.gas_mol.sum()
    C.diffuse_gases(st, 3600.0, 1000.0)
    assert st.gas_mol.sum() == pytest.approx(total, rel=1e-12)


def test_wind_is_zero_without_a_pressure_gradient(world):
    t, p = world
    st = _state(world)
    st.T_air_K[:] = 290.0
    st.u_wind[:] = 0.0
    st.v_wind[:] = 0.0
    C.update_wind(st, p["params"]["gravity_m_s2"], 3600.0)
    assert np.allclose(st.u_wind, 0.0, atol=1e-9)
    assert np.allclose(st.v_wind, 0.0, atol=1e-9)


def test_wind_respects_the_cfl_bound(world):
    t, p = world
    st = _state(world)
    C.update_wind(st, p["params"]["gravity_m_s2"], 3600.0)
    speed = np.hypot(st.u_wind, st.v_wind)
    assert speed.max() <= np.sqrt(st.cell_area_m2) / 3600.0 + 1e-9


# ---------------------------------------------------------------------------
# Thermodynamics
# ---------------------------------------------------------------------------
def test_clausius_clapeyron_matches_reference_points():
    """Buck (1981): 611 Pa at 273.16 K, 2339 Pa at 293.15 K, 101325 at 373.15."""
    assert C.saturation_vapour_pressure_Pa(273.16) == pytest.approx(611.21, rel=0.01)
    assert C.saturation_vapour_pressure_Pa(293.15) == pytest.approx(2339.0, rel=0.01)
    assert C.saturation_vapour_pressure_Pa(373.15) == pytest.approx(101325.0, rel=0.05)


def test_moist_lapse_is_below_dry_lapse():
    gamma_m = C.moist_lapse_K_per_m(300.0, 90000.0)
    gamma_d = C.dry_lapse_K_per_m(9.80665)
    assert 0.0 < gamma_m < gamma_d


def test_cape_is_zero_for_a_stable_column():
    """A parcel with no dew-point deficit and a wet-adiabatic environment has
    no buoyancy: CAPE must be exactly zero, never negative."""
    assert C.cape_J_kg(280.0, 279.9, 6.5e-3, 9.80665, 101325.0, 8000.0) >= 0.0
    # A dry parcel in a weakly stratified column is stable and gives no CAPE.
    assert C.cape_J_kg(280.0, 260.0, 2.0e-3, 9.80665, 101325.0, 8000.0) == 0.0


def test_cape_is_positive_for_a_warm_humid_parcel():
    cape = C.cape_J_kg(305.0, 300.0, 6.5e-3, 9.80665, 101325.0, 8000.0)
    assert cape > 0.0


# ---------------------------------------------------------------------------
# Lightning
# ---------------------------------------------------------------------------
def test_no_lightning_without_cape(world):
    t, p = world
    st = _state(world)
    events = []
    cape = np.zeros(st.n_cells)
    precip = np.full(st.n_cells, 1e-3)
    energy = C.lightning(st, cape, precip, 3600.0, st.cell_area_m2, 1, 0, events)
    assert energy.sum() == 0.0
    assert not [e for e in events if e["type"] == "lightning"]


def test_no_lightning_without_precipitation(world):
    t, p = world
    st = _state(world)
    events = []
    cape = np.full(st.n_cells, 3000.0)
    precip = np.zeros(st.n_cells)
    energy = C.lightning(st, cape, precip, 3600.0, st.cell_area_m2, 1, 0, events)
    assert energy.sum() == 0.0


def test_lightning_energy_and_determinism(world):
    t, p = world
    st = _state(world)
    cape = np.full(st.n_cells, 5000.0)
    precip = np.full(st.n_cells, 1.0)   # 1 kg/m^2 per tick: a heavy storm
    e1 = C.lightning(st, cape, precip, 3600.0, st.cell_area_m2, 7, 3, [])
    e2 = C.lightning(st, cape, precip, 3600.0, st.cell_area_m2, 7, 3, [])
    assert np.array_equal(e1, e2)
    assert ((e1 == 0.0) | (e1 == C.FLASH_ENERGY_J)).all()
    # A different tick draws a different set of cells.
    e3 = C.lightning(st, cape, precip, 3600.0, st.cell_area_m2, 7, 4, [])
    assert not np.array_equal(e1, e3)
    # The expectation is Romps' flash rate times the tick: with a huge CAPE
    # and a heavy precipitation rate at least one cell must flash.
    assert e1.sum() > 0.0


# ---------------------------------------------------------------------------
# Fire
# ---------------------------------------------------------------------------
def _fuel(chem):
    """The producer food compound of a real-element world (C/H/O/N).

    Built by the engine's own interning, so the graph is whatever the real
    bond table allows: a C-O-C chain with hydrogens on every free valence.
    """
    syms = chem.element_symbols
    iC, iH, iO = (syms.index(s) for s in ("C", "H", "O"))
    # CH3-O-CH3 (dimethyl ether): C-O-C with three H on each carbon.
    atoms = (iC, iO, iC, iH, iH, iH, iH, iH, iH)
    bonds = ((0, 1, 1), (1, 2, 1), (0, 3, 1), (0, 4, 1), (0, 5, 1),
             (2, 6, 1), (2, 7, 1), (2, 8, 1))
    return chem.intern(atoms, bonds)


def _ox(chem):
    return chem.intern((chem.element_symbols.index("O"),) * 2, ((0, 1, 2),))


def test_fire_route_has_a_positive_activation_energy(chem):
    ox = chem.intern((chem.element_symbols.index("O"),) * 2, ((0, 1, 2),))
    fuel = _fuel(chem)
    route = C.fire_route(chem, fuel, ox)
    assert route is not None
    assert route["Ea_J_mol"] > 0.0
    assert route["dH_J_mol"] < 0.0          # exothermic
    assert route["stoich"]["ox"] > 0.0      # needs the oxidiser


def test_fire_does_not_start_without_oxidiser(world, chem):
    t, p = world
    st = _state(world)
    st.T_air_K[:] = 900.0                   # hot enough for any activation
    ox_i = st.index("O2")
    st.gas_mol[:, ox_i] = 0.0               # no O2 in the column
    fuel = _fuel(chem)
    ox = chem.intern((chem.element_symbols.index("O"),) * 2, ((0, 1, 2),))
    burn, heat = C.ignite_and_burn(st, np.full(st.n_cells, 1e6), chem, p, "O2",
                                   fuel, 3600.0, st.cell_area_m2, [], 0, 1)
    assert burn.sum() == 0.0
    assert heat.sum() == 0.0


def test_fire_does_not_start_below_activation_temperature(world, chem):
    t, p = world
    st = _state(world)
    st.T_air_K[:] = 200.0
    fuel = _fuel(chem)
    ox = chem.intern((chem.element_symbols.index("O"),) * 2, ((0, 1, 2),))
    burn, heat = C.ignite_and_burn(st, np.full(st.n_cells, 1e6), chem, p, "O2",
                                   fuel, 3600.0, st.cell_area_m2, [], 0, 1)
    assert burn.sum() == 0.0


def test_fire_consumes_fuel_and_oxygen_and_releases_heat(world, chem):
    t, p = world
    st = _state(world)
    fuel = _fuel(chem)
    ox = _ox(chem)
    route = C.fire_route(chem, fuel, ox)
    # Ignition temperature: the Arrhenius factor must be non-negligible, i.e.
    # the cell is at or above the activation temperature Ea/R.
    st.T_air_K[:] = route["Ea_J_mol"] / C.R_GAS
    ox_i = st.index("O2")
    o2_before = st.gas_mol[:, ox_i].copy()
    burn, heat = C.ignite_and_burn(st, np.full(st.n_cells, 1e6), chem, p, "O2",
                                   fuel, 3600.0, st.cell_area_m2, [], 0, 1)
    assert burn.sum() > 0.0
    assert (heat >= 0.0).all()
    assert (st.gas_mol[:, ox_i] <= o2_before + 1e-9).all()
    assert (st.gas_mol[:, ox_i] < o2_before).any()


def test_fire_stops_when_fuel_runs_out(world, chem):
    t, p = world
    st = _state(world)
    st.T_air_K[:] = 1200.0
    fuel = _fuel(chem)
    ox = chem.intern((chem.element_symbols.index("O"),) * 2, ((0, 1, 2),))
    burn, _ = C.ignite_and_burn(st, np.zeros(st.n_cells), chem, p, "O2",
                                fuel, 3600.0, st.cell_area_m2, [], 0, 1)
    assert burn.sum() == 0.0


def test_fire_is_deterministic(world, chem):
    t, p = world
    fuel = _fuel(chem)
    ox = chem.intern((chem.element_symbols.index("O"),) * 2, ((0, 1, 2),))
    out = []
    for _ in range(2):
        st = _state(world)
        st.T_air_K[:] = 1200.0
        out.append(C.ignite_and_burn(st, np.full(st.n_cells, 1e6), chem, p, "O2",
                                     fuel, 3600.0, st.cell_area_m2, [], 0, 1)[0])
    assert np.array_equal(out[0], out[1])


def test_lightning_ignites_fuel_at_ambient_temperature(world, chem):
    t, p = world
    fuel = _fuel(chem)
    st = _state(world)
    st.T_air_K[:] = 285.0
    flash_cell = 7
    st.flash_energy_J[flash_cell] = 1.0e9
    fuel_arr = np.full(st.n_cells, 1.0e6)
    burn, heat = C.ignite_and_burn(st, fuel_arr, chem, p, "O2",
                                   fuel, 3600.0, st.cell_area_m2, [], 0, 1)
    assert burn[flash_cell] > 0.0
    assert heat[flash_cell] > 0.0
    other = np.ones(st.n_cells, dtype=bool)
    other[flash_cell] = False
    assert np.all(burn[other] == 0.0)
    assert np.all(heat[other] == 0.0)
    # Self-sustaining parcel continues burning on the next tick without another flash.
    if st.fire[flash_cell] > 0.0:
        assert st.fire_T_K[flash_cell] > 285.0
        st.flash_energy_J[:] = 0.0
        fuel_arr[flash_cell] -= burn[flash_cell]
        burn2, heat2 = C.ignite_and_burn(st, fuel_arr, chem, p, "O2",
                                         fuel, 3600.0, st.cell_area_m2, [], 1, 1)
        assert burn2[flash_cell] > 0.0
        assert heat2[flash_cell] > 0.0

    # Without O2, lightning does not burn fuel.
    st_no_ox = _state(world)
    st_no_ox.T_air_K[:] = 285.0
    st_no_ox.gas_mol[:, st_no_ox.index("O2")] = 0.0
    st_no_ox.flash_energy_J[flash_cell] = 1.0e9
    burn_no_ox, heat_no_ox = C.ignite_and_burn(
        st_no_ox, np.full(st_no_ox.n_cells, 1.0e6), chem, p, "O2",
        fuel, 3600.0, st_no_ox.cell_area_m2, [], 0, 1
    )
    assert burn_no_ox.sum() == 0.0
    assert heat_no_ox.sum() == 0.0


# ---------------------------------------------------------------------------
# Equilibrium and determinism of the whole step
# ---------------------------------------------------------------------------
def test_temperature_does_not_run_away_over_2000_steps(world):
    """Without life the climate must settle, not diverge.

    The check is the *rate of change*: after the initial transient the global
    mean temperature must stop drifting (the radiative-convective balance is
    reached), and no cell may leave a physically possible range.
    """
    t, p = world
    st = _state(world)
    history = []
    for tick in range(2000):
        C.step_climate(st, {"water": t["water"]}, None, p, tick)
        if tick % 100 == 0:
            history.append(float(st.T_air_K.mean()))
    assert np.isfinite(st.T_air_K).all()
    assert st.T_air_K.min() > 150.0
    assert st.T_air_K.max() < 400.0
    # The last 500 ticks drift by less than 1 K per 100 ticks: the balance
    # has been reached, the run has not run away.
    late = history[-5:]
    drift = max(abs(b - a) for a, b in zip(late, late[1:]))
    assert drift < 1.0, "mean temperature still drifting %.2f K/100 ticks" % drift
    # And the settled mean is within a plausible range of the planet's own
    # radiative temperature (the greenhouse is not a runaway).
    assert 200.0 < st.T_air_K.mean() < 340.0


def test_step_is_deterministic(world):
    t, p = world
    a = _state(world)
    b = _state(world)
    for tick in range(3):
        C.step_climate(a, {"water": t["water"]}, None, p, tick)
        C.step_climate(b, {"water": t["water"]}, None, p, tick)
    assert np.array_equal(a.T_air_K, b.T_air_K)
    assert np.array_equal(a.gas_mol, b.gas_mol)
    assert np.array_equal(a.q_cloud, b.q_cloud)
    assert np.array_equal(a.precip_kg, b.precip_kg)


# ---------------------------------------------------------------------------
# Cloud water & Kessler autoconversion (H21)
# ---------------------------------------------------------------------------
def test_condense_supersaturation_forms_cloud_and_kessler_precip(world):
    t, p = world
    st = _state(world)
    g = p["params"]["gravity_m_s2"]
    area = st.cell_area_m2
    dry_kg = st.dry_air_mol() * C.M_DRY_AIR
    p_surf = st.surface_pressure_Pa(g, area)
    es = np.minimum(C.saturation_vapour_pressure_Pa(st.T_air_K), 0.99 * p_surf)
    q_sat = C.EPSILON * es / np.maximum(p_surf - es, 1.0)

    # Small supersaturation (< q_c0 in the cloud layer): forms cloud, no Kessler autoconversion yet.
    st.q_vap = q_sat.copy()
    layer_air_kg = C._cloud_layer_air_kg_m2(st, g, area) * area
    dq_small = 0.25 * C.KESSLER_AUTOCONV_THRESH * (layer_air_kg / dry_kg)
    st.q_vap = q_sat + dq_small
    st.q_cloud[:] = 0.0
    water_before = st.q_vap * dry_kg + st.q_cloud * area
    net_cond, precip = C.condense(st, 3600.0, area, g)
    water_after = st.q_vap * dry_kg + st.q_cloud * area + precip
    assert np.all(st.q_cloud > 0.0)
    assert np.allclose(precip, 0.0)
    assert np.allclose(net_cond, dq_small * dry_kg)
    assert np.allclose(water_after, water_before, rtol=1e-12)

    # Large supersaturation (> q_c0 in the cloud layer): forms cloud AND triggers Kessler precip.
    dq_large = 2.0 * C.KESSLER_AUTOCONV_THRESH * (layer_air_kg / dry_kg)
    st.q_vap = q_sat + dq_large
    st.q_cloud[:] = 0.0
    water_before = st.q_vap * dry_kg + st.q_cloud * area
    net_cond, precip = C.condense(st, 3600.0, area, g)
    water_after = st.q_vap * dry_kg + st.q_cloud * area + precip
    assert np.all(st.q_cloud > 0.0)
    assert np.all(precip > 0.0)
    assert np.allclose(water_after, water_before, rtol=1e-12)


def test_kessler_layer_depth_keeps_lwp_realistic():
    """H22: 40 steps on reference-like world (seed=1) keep LWP < 2 kg/m^2 and precipitate when q_c > 0.5 g/kg."""
    t = generate_planet(16, 16, 9, rng=1)
    p = planet_for(1, 16, 16, t["elevation"], t["water"], t["river"], t["coast"])
    st = C.from_planet(p, water=t["water"], seed=1)
    g = float(p["params"]["gravity_m_s2"])
    area = st.cell_area_m2
    dry_per_m2 = st.dry_air_mol() * C.M_DRY_AIR / area
    layer_air = C._cloud_layer_air_kg_m2(st, g, area)
    assert np.all(layer_air > 0.0)
    assert np.any(layer_air < dry_per_m2)

    total_precip = 0.0
    for tick in range(40):
        C.step_climate(st, {"water": t["water"]}, None, p, tick)
        total_precip += float(st.precip_kg.sum())
    max_lwp = float(st.q_cloud.max())
    assert 0.0 < max_lwp < 2.0
    assert total_precip > 0.0


def test_cloud_evaporates_in_subsaturated_air_and_conserves_mass(world):
    t, p = world
    st = _state(world)
    g = p["params"]["gravity_m_s2"]
    area = st.cell_area_m2
    dry_kg = st.dry_air_mol() * C.M_DRY_AIR
    p_surf = st.surface_pressure_Pa(g, area)
    es = np.minimum(C.saturation_vapour_pressure_Pa(st.T_air_K), 0.99 * p_surf)
    q_sat = C.EPSILON * es / np.maximum(p_surf - es, 1.0)

    # Subsaturated air with pre-existing cloud below q_c0: cloud evaporates into vapour.
    st.q_vap = np.maximum(0.5 * q_sat, 0.0)
    cloud_init_kg = 0.1 * C.KESSLER_AUTOCONV_THRESH * dry_kg
    st.q_cloud = cloud_init_kg / area
    water_before = st.q_vap * dry_kg + st.q_cloud * area

    net_cond, precip = C.condense(st, 3600.0, area, g)
    water_after = st.q_vap * dry_kg + st.q_cloud * area + precip
    assert np.all(net_cond < 0.0)
    assert np.all(st.q_cloud < cloud_init_kg / area)
    assert np.allclose(precip, 0.0)
    assert np.allclose(water_after, water_before, rtol=1e-12)


def test_cloud_water_advection_is_conservative_and_non_negative(world):
    t, p = world
    st = _state(world)
    st.u_wind = np.full(st.n_cells, 0.25)
    st.v_wind = np.full(st.n_cells, -0.15)
    st.q_cloud[:] = 0.0
    st.q_cloud[0] = 2.0
    st.q_cloud[st.width + 1] = 1.5
    cloud_before = st.q_cloud.sum()
    C.advect_gases(st, 3600.0, 1000.0)
    assert st.q_cloud.sum() == pytest.approx(cloud_before, rel=1e-12)
    assert (st.q_cloud >= 0.0).all()
    assert st.q_cloud[1] > 0.0  # advected eastward


def test_water_cycle_step_conserves_total_water(world):
    t, p = world
    st = _state(world)
    g = p["params"]["gravity_m_s2"]
    area = st.cell_area_m2
    dry_kg = st.dry_air_mol() * C.M_DRY_AIR
    total_before = (st.water_available + st.q_vap * dry_kg + st.q_cloud * area).sum()
    C.evaporate(st, 3600.0, area)
    _, precip_kg = C.condense(st, 3600.0, area, g)
    total_after = (st.water_available + st.q_vap * dry_kg + st.q_cloud * area + precip_kg).sum()
    assert total_after == pytest.approx(total_before, rel=1e-12)


def test_hot_mass_in_cell_reports_the_fire_heat(world):
    t, p = world
    st = _state(world)
    st.fire_heat_J[5] = 1234.0
    assert C.hot_mass_in_cell(st, 5 % st.width, 5 // st.width) == 1234.0
    with pytest.raises(IndexError):
        C.hot_mass_in_cell(st, -1, 0)


def test_climate_overlay_shape(world):
    t, p = world
    st = _state(world)
    ov = C.climate_overlay(st, p)
    h, w = st.height, st.width
    for key in ("precip_mm", "u_wind", "v_wind", "T_air_K", "q_cloud",
                "fire_heat_J", "flash_energy_J", "gas_total_mol"):
        assert np.asarray(ov[key]).shape == (h, w)
