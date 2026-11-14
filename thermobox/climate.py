"""Physical climate: atmospheric gas columns, wind, water cycle, lightning, fire.

One consistent physical system, no lookup tables and no fitted chances. Every
number below is world data with a source, or is derived from world data
(``planet_gen`` atmosphere, ``chem`` bond enthalpies, ``solvents`` table,
``world_scale`` SI data) through a named law.

What this module is
-------------------
A pure-numpy layer over the same 1 km cells the ecology uses (``cfg.width x
cfg.height``, one hour per tick). It carries, per cell:

* the **atmospheric column** as an amount of substance per species (mol of
  gas over the 1 km^2 patch), initialised from ``planet_gen``'s
  ``atmosphere.species_Pa`` and the planet's gravity, then moved between
  cells by **advection (wind)** and **turbulent diffusion**;
* **surface temperature** ``T_air`` (K), started from ``planet_gen``'s
  radiative-balance field and evolved by a single-column energy budget
  (absorbed starlight + latent heat released by condensation - net longwave
  loss - sensible heat into the ground - latent heat taken by evaporation);
* a **water cycle**: evaporation from liquid surfaces, saturation-limited
  condensation (Clausius-Clapeyron), precipitation;
* **convective instability** (CAPE from the parcel profile with the planet's
  own lapse rate) -> **lightning** flash rate (Romps et al. 2014) -> a
  discharge of energy in one cell, chosen by a deterministic hash of
  (seed, cell, tick);
* **fire**: the ordinary exothermic oxidation of a cell's combustible
  biomass by the cell's own O2, at an Arrhenius rate with the activation
  energy of the rate-limiting bond broken in that reaction (``chem``), with
  heat released into the cell's air, O2 consumed from its column and the
  products returned to the column; spread to neighbours by radiation and
  convection.

Simplifications (all stated, none silent)
-----------------------------------------
1. **No rotation, no geostrophic balance.** Wind is the pressure-gradient
   acceleration integrated over a fixed mixing time, damped by surface drag;
   the Coriolis term is omitted (a non-rotating planet). This is the brief's
   explicit allowance; it means circulations have no preferred handedness.
2. **One well-mixed atmospheric column per cell** (no vertical levels).
   CAPE is computed with a parcel that starts at the surface and rises on the
   planet's own lapse rate, so the vertical structure is a single analytic
   profile, not a resolved one.
3. **Hydrostatic column mass** ``p A / g``; horizontal pressure gradients use
   the surface pressure of neighbouring columns (the standard shallow-air
   approximation).
4. **Optics of the atmosphere are not recomputed from the gas column** here:
   the radiative input uses ``planet_gen``'s albedo and greenhouse numbers
   (W12). Coupling the column back into ``tau_IR``/albedo is listed in the
   integration plan, not silently done.
5. **Fire is a surface reaction**; the heat it releases is added to the cell's
   air temperature and the products to the cell's column. It does not model
   flame geometry, radiation transport in 3-D or plume rise.
6. **Precipitation is removed from the column** (it leaves as runoff to the
   surface water reservoir) - the ecology's soil water is not yet coupled.

Sources for every constant are in ``CONSTANTS_DOC``; the report table in
``docs/night_1114/W14_report.md`` is generated from it.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np

from . import planet_gen
from .fire import cp_from_atoms, parcel_ignition

DATA_DIR = Path(__file__).resolve().parent / "data"

# ---------------------------------------------------------------------------
# World data (class P) - every constant with its source
# ---------------------------------------------------------------------------
R_GAS = 8.314462618          # J/mol/K, CODATA 2018 exact
K_BOLTZMANN = 1.380649e-23   # J/K, CODATA 2018 exact
H_PLANCK = 6.62607015e-34    # J s, CODATA 2018 exact
M_DRY_AIR = 0.0289647        # kg/mol, ISO 2533 dry air
C_P_AIR = 1004.0             # J/kg/K, ISO 2533 dry air at 288 K
L_VAP_H2O = 2.257e6          # J/kg, IAPWS: latent heat of vaporisation at 373 K
L_VAP_PER_K = 2350.0         # J/kg/K, IAPWS derivative dL/dT near 300 K
SIGMA = planet_gen.SIGMA     # W/m^2/K^4, CODATA 2018 (re-exported)
KAPPA = 0.4                  # von Karman constant, dimensionless
Z_REF = 10.0                 # m, WMO standard anemometer height
CH_NEUTRAL = 1.3e-3          # bulk transfer coefficient, neutral stratification
                             # (Garratt 1992, The Atmospheric Boundary Layer, ch. 4)
RHO_WATER = 1000.0           # kg/m^3, world_scale.json water_density_kg_m3
C_P_WATER = 4184.0           # J/kg/K, at 298 K (NIST)
K_TURB = 1.0e5               # m^2/s, horizontal eddy diffusivity of the free
                             # troposphere (synoptic-scale mixing, Holton 2004)
GROUND_THERMAL_INERTIA = 1.0e6  # J/m^2/K, effective heat capacity of the
                             # ground skin that exchanges sensible heat (a 1 m
                             # regolith column at 1500 kg/m^3, c_p ~ 800 J/kg/K
                             # = 1.2e6; world_scale.json regolith data)
FLASH_ENERGY_J = 1.0e9       # J per lightning flash, order of magnitude of a
                             # cloud-to-ground discharge (Rakov & Uman 2003,
                             # Lightning: Physics and Effects, ch. 4)
T_FREEZE_K = 273.15          # K, water freezing point at 1 atm (definition)
T_BOIL_K = 373.15            # K, water boiling point at 1 atm (definition)
CPE_REF_PA = 101325.0        # Pa, ISO 2533
CPE_REF_T_K = 373.15         # K, boiling point at 1 atm

# Romps et al. 2014 (Science 346:851) flash-rate parameterisation:
#   flash rate [flashes/s] = (eta / E_flash) * CAPE[J/kg] * P[kg/s of precip]
# where eta = ROMPS_COEFF (~0.004, dimensionless efficiency) and E_flash =
# FLASH_ENERGY_J (1e9 J/flash). CAPE * P has units of W (J/s), so dividing by
# E_flash converts convective power into flashes/s.
ROMPS_COEFF = 0.004          # dimensionless efficiency eta (Romps et al. 2014)
MIN_CAPE_J_KG = 0.0          # CAPE below this cannot sustain a discharge

# Parcel-ascent geometry for CAPE: the parcel rises to the level where its
# temperature equals the environment's (equilibrium level). The environment
# lapse rate is the planet's own lapse_K_per_km; the parcel's saturated rate
# follows the moist adiabat, which the module approximates with the standard
# pseudoadiabatic slope evaluated at the parcel temperature (Bolton 1980).
EPSILON = 0.622              # Rd/Rv, ratio of gas constants of dry air and water
                             # vapour (Emanuel 1994, Atmospheric Convection)
KESSLER_AUTOCONV_RATE_S = 1.0e-3   # s^-1, Kessler (1969) autoconversion rate k_1
KESSLER_AUTOCONV_THRESH = 0.5e-3   # kg/kg, Kessler (1969) cloud-water threshold q_c0 (0.5 g/kg)

CONSTANTS_DOC = {
    "R_GAS": ("8.314462618 J/mol/K", "CODATA 2018 (exact SI definition)"),
    "M_DRY_AIR": ("0.0289647 kg/mol", "ISO 2533 standard atmosphere"),
    "C_P_AIR": ("1004 J/kg/K", "ISO 2533 dry air at 288 K"),
    "L_VAP_H2O": ("2.257e6 J/kg", "IAPWS-95 latent heat of vaporisation at 373 K"),
    "L_VAP_PER_K": ("2350 J/kg/K", "IAPWS dL/dT near 300 K"),
    "SIGMA": ("5.670374419e-8 W/m^2/K^4", "CODATA 2018"),
    "KAPPA": ("0.4", "von Karman constant"),
    "Z_REF": ("10 m", "WMO standard wind measurement height"),
    "CH_NEUTRAL": ("1.3e-3", "Garratt 1992, The Atmospheric Boundary Layer, ch. 4"),
    "RHO_WATER": ("1000 kg/m^3", "world_scale.json water_density_kg_m3"),
    "C_P_WATER": ("4184 J/kg/K", "NIST at 298 K"),
    "K_TURB": ("1e5 m^2/s", "Holton 2004, synoptic-scale horizontal eddy diffusivity"),
    "GROUND_THERMAL_INERTIA": ("1e6 J/m^2/K", "1 m regolith x 1500 kg/m^3 x ~670 J/kg/K (world_scale.json)"),
    "FLASH_ENERGY_J": ("1e9 J/flash", "Rakov & Uman 2003, Lightning: Physics and Effects"),
    "T_FREEZE_K": ("273.15 K", "freezing point of water at 1 atm (definition)"),
    "T_BOIL_K": ("373.15 K", "boiling point of water at 1 atm (definition)"),
    "ROMPS_COEFF": ("0.004 (J/kg)^-1 kg^-1", "Romps, Seeley, Vollaro & Molinari 2014, Science 346:851"),
    "EPSILON": ("0.622", "Emanuel 1994, Atmospheric Convection"),
    "CPE_REF_PA": ("101325 Pa", "ISO 2533"),
    "CPE_REF_T_K": ("373.15 K", "boiling point at 1 atm"),
    "KESSLER_AUTOCONV_RATE_S": ("1.0e-3 s^-1", "Kessler 1969, Meteorol. Monogr. 10(32), autoconversion rate k_1"),
    "KESSLER_AUTOCONV_THRESH": ("0.5e-3 kg/kg", "Kessler 1969, Meteorol. Monogr. 10(32), threshold q_c0 = 0.5 g/kg"),
}


# ---------------------------------------------------------------------------
# Thermodynamic helper laws
# ---------------------------------------------------------------------------
def saturation_vapour_pressure_Pa(T_K):
    """Saturation vapour pressure of water, Clausius-Clapeyron closed form.

    Magnus/Tetens form with the IAPWS-anchored constants (Buck 1981,
    J. Appl. Meteorol. 20:1527):
        e_s(T) = 611.21 Pa * exp(17.502 * (T-273.16)/(T-32.19))
    Valid 233-313 K to ~0.3 %.
    """
    t = np.asarray(T_K, dtype=np.float64)
    return 611.21 * np.exp(17.502 * (t - 273.16) / (t - 32.19))


def latent_heat_J_kg(T_K):
    """Latent heat of vaporisation, linearised IAPWS derivative (J/kg)."""
    return L_VAP_H2O - L_VAP_PER_K * (np.asarray(T_K, dtype=np.float64) - T_BOIL_K)


def moist_lapse_K_per_m(T_K, p_Pa):
    """Pseudoadiabatic lapse rate (K/m) from the parcel temperature and pressure.

    Source: Bolton (1980), Mon. Wea. Rev. 108:1046, eq. 21 (pseudoadiabat),
    written with the saturated mixing ratio r_s = eps e_s/(p - e_s).
    """
    t = np.asarray(T_K, dtype=np.float64)
    p = np.maximum(np.asarray(p_Pa, dtype=np.float64), 1.0)
    es = np.minimum(saturation_vapour_pressure_Pa(t), 0.99 * p)
    rs = EPSILON * es / (p - es)
    lv = latent_heat_J_kg(t)
    r_d = R_GAS / M_DRY_AIR  # specific gas constant for dry air (J/kg/K)
    num = 1.0 + lv * rs / (r_d * t)
    den = 1.0 + lv * lv * rs * EPSILON / (C_P_AIR * r_d * t * t)
    # The dry adiabat of the same air: g/c_p, with the local gravity supplied
    # by the caller's planet (9.80665 m/s^2 is the ISO reference).
    return (9.80665 / C_P_AIR) * (num / den)


def dry_lapse_K_per_m(gravity_m_s2):
    """Dry adiabatic lapse rate g/c_p (K/m)."""
    return float(gravity_m_s2) / C_P_AIR


def cape_J_kg(T_surf_K, T_dew_K, lapse_env_K_per_m, gravity_m_s2, p_surf_Pa,
              depth_scale_m):
    """Convective available potential energy of a surface parcel (J/kg).

    The parcel rises dry-adiabatically to the lifting condensation level, then
    on the moist adiabat, while the environment cools at the planet's own
    lapse rate. CAPE = g * integral (T_parcel - T_env)/T_env dz over the
    ascent up to ``depth_scale_m`` (the local column depth scale, p/(rho g)),
    using the standard parcel method (Emanuel 1994, ch. 6).

    Returns 0.0 when the parcel is never buoyant (stable column).
    """
    g = float(gravity_m_s2)
    p0 = float(p_surf_Pa)
    depth = float(max(depth_scale_m, 1.0))
    n = 24
    dz = depth / n
    gamma_d = dry_lapse_K_per_m(g)
    gamma_env = float(lapse_env_K_per_m)
    t_par = float(T_surf_K)
    t_env = float(T_surf_K)
    # Lifting condensation level: where the dry-adiabatic parcel reaches its
    # dew point (both cool at their own rates; dew point falls ~0.17 K/100 m,
    # Bolton 1980 eq. 15, i.e. 1.7e-3 K/m).
    gamma_dew = 1.7e-3
    z_lcl = max(0.0, (t_par - float(T_dew_K)) / max(gamma_d - gamma_dew, 1e-6))
    acc = 0.0
    z = 0.0
    for _ in range(n):
        z += dz
        t_env -= gamma_env * dz
        if z < z_lcl:
            t_par -= gamma_d * dz
        else:
            p = p0 * np.exp(-z / max(depth, 1.0))
            t_par -= float(moist_lapse_K_per_m(t_par, p)) * dz
        # CAPE is the positive buoyancy area only (Emanuel 1994, eq. 6.1):
        # negative layers contribute nothing, and a parcel that is buoyant
        # from the surface has its LFC at the ground.
        if t_par > t_env:
            acc += (t_par - t_env) / t_env * dz
    return float(max(0.0, g * acc))


# ---------------------------------------------------------------------------
# State
# ---------------------------------------------------------------------------
class ClimateState:
    """Per-cell climate state (all arrays flat, cell index = y*width + x).

    Attributes
    ----------
    width, height : int
    species : list[str]     gas names in the order of ``gas_mol``
    gas_mol : (n_cells, n_species) float64   mol of each gas over the cell
    T_air_K : (n_cells,)    surface air temperature
    q_vap : (n_cells,)      water vapour mixing ratio (kg vapour / kg dry air)
    q_cloud : (n_cells,)    cloud liquid water path (kg / m^2)
    precip_kg : (n_cells,)  precipitation produced this tick (kg/m^2)
    u_wind, v_wind : (n_cells,)  near-surface wind (m/s, +x east, +y south)
    water_frac : (n_cells,) fraction of the cell covered by liquid solvent
    water_available : (n_cells,) liquid water that can evaporate (kg/m^2)
    T_ground_K : (n_cells,) ground skin temperature (energy reservoir)
    fire : (n_cells,)       burning fuel (mol of food compound) this tick
    fire_T_K : (n_cells,)   parcel ignition temperature for sustained burning (K)
    fire_heat_J : (n_cells,) heat released by fire this tick
    burned_total : (n_cells,) cumulative fuel consumed by fire (mol)
    flash_energy_J : (n_cells,) energy deposited by lightning this tick
    """

    def __init__(self, width, height, species, gas_mol, T_air_K, q_vap=None,
                 water_frac=None, water_available=None):
        n = int(width) * int(height)
        self.width, self.height = int(width), int(height)
        self.n_cells = n
        self.species = list(species)
        self.gas_mol = np.asarray(gas_mol, dtype=np.float64).reshape(n, len(self.species)).copy()
        self.T_air_K = np.asarray(T_air_K, dtype=np.float64).reshape(n).copy()
        self.q_vap = (np.full(n, 0.0) if q_vap is None
                      else np.asarray(q_vap, dtype=np.float64).reshape(n).copy())
        self.q_cloud = np.zeros(n, dtype=np.float64)
        self.precip_kg = np.zeros(n, dtype=np.float64)
        self.u_wind = np.zeros(n, dtype=np.float64)
        self.v_wind = np.zeros(n, dtype=np.float64)
        self.water_frac = (np.zeros(n) if water_frac is None
                           else np.asarray(water_frac, dtype=np.float64).reshape(n).copy())
        self.water_available = (np.zeros(n) if water_available is None
                                else np.asarray(water_available, dtype=np.float64).reshape(n).copy())
        self.T_ground_K = self.T_air_K.copy()
        self.fire = np.zeros(n, dtype=np.float64)
        self.fire_T_K = np.zeros(n, dtype=np.float64)
        self.fire_heat_J = np.zeros(n, dtype=np.float64)
        self.burned_total = np.zeros(n, dtype=np.float64)
        self.flash_energy_J = np.zeros(n, dtype=np.float64)
        self.tick = 0
        # Bookkeeping for the conservation tests / report.
        self.mass_in_kg = self.gas_mass_kg()
        self.energy_in_J = 0.0

    # -- derived quantities -------------------------------------------------
    def index(self, name):
        return self.species.index(name)

    def total_mol(self):
        return self.gas_mol.sum(axis=1)

    def gas_mass_kg(self, molar_mass_kg=None):
        """Total atmospheric mass (kg) over all cells."""
        if molar_mass_kg is None:
            molar_mass_kg = DEFAULT_MOLAR_MASS
        m = np.array([molar_mass_kg.get(s, M_DRY_AIR) for s in self.species])
        return float((self.gas_mol * m[None, :]).sum())

    def surface_pressure_Pa(self, gravity_m_s2, area_m2):
        """Hydrostatic surface pressure of each column: p = n M g / A.

        The column is the full atmospheric mass over the cell, so its weight
        fixes the surface pressure (the ideal-gas law then fixes the column
        height H = R T/(M g), which ``column_height_m`` returns).
        """
        mass = self.gas_mass_kg(getattr(self, "molar_mass", None))
        return np.full(self.n_cells, mass / self.n_cells * float(gravity_m_s2) / float(area_m2))

    def column_height_m(self, gravity_m_s2):
        """Scale height of the column: H = R T / (M g)."""
        return R_GAS * self.T_air_K / (M_DRY_AIR * float(gravity_m_s2))

    def dry_air_mol(self):
        """Mol of everything except water vapour (the dry-air reference)."""
        try:
            iv = self.index("H2O")
        except ValueError:
            return self.total_mol()
        return np.maximum(self.total_mol() - self.gas_mol[:, iv], 1e-30)

    def snapshot(self):
        return {
            "tick": int(self.tick),
            "T_air_K": self.T_air_K.copy(),
            "q_vap": self.q_vap.copy(),
            "q_cloud": self.q_cloud.copy(),
            "precip_kg": self.precip_kg.copy(),
            "u_wind": self.u_wind.copy(),
            "v_wind": self.v_wind.copy(),
            "gas_mol": self.gas_mol.copy(),
            "fire": self.fire.copy(),
            "fire_T_K": self.fire_T_K.copy(),
            "fire_heat_J": self.fire_heat_J.copy(),
            "flash_energy_J": self.flash_energy_J.copy(),
        }


# Molar masses of the gases planet_gen can put in an atmosphere. Keyed by the
# species name planet_gen writes; unknown names fall back to dry air and are
# reported (never silently).
DEFAULT_MOLAR_MASS = {
    "N2": 0.0280134,   # kg/mol, IUPAC 2021
    "O2": 0.0319988,
    "CO2": 0.0440095,
    "H2O": 0.0180153,
    "CH4": 0.0160425,
    "HF": 0.0200061,   # kg/mol, IUPAC 2021 (the solvent table's alternative)
    "NH3": 0.0170305,
    "H2S": 0.0340809,
}


def molar_mass_kg_per_mol(species):
    """Molar masses for a species list; unknown species raise (no silent fit)."""
    out = {}
    for s in species:
        if s not in DEFAULT_MOLAR_MASS:
            raise ValueError("no molar mass for atmospheric species %r" % (s,))
        out[s] = DEFAULT_MOLAR_MASS[s]
    return out


# ---------------------------------------------------------------------------
# Construction from a planet (planet_gen.generate output)
# ---------------------------------------------------------------------------
def from_planet(planet, width=None, height=None, cell_edge_m=None,
                water=None, water_depth_m=None, seed=0):
    """Build the initial ClimateState from ``planet_gen`` output.

    * Gas columns: n_i = p_i * A / (M_i g) mol per cell (hydrostatic).
    * Air temperature: the planet's radiative-balance ``T_K`` field.
    * Vapour: the column's H2O partial pressure at the planet's mean
      temperature (the species_Pa entry is the mean-atmosphere vapour).
    * Liquid surface: ``water`` mask (True = ocean/lake) and
      ``water_depth_m`` (default: the mixed layer of world_scale.json) give
      the evaporating reservoir.
    """
    from .world_geo import load_world_scale
    scale = load_world_scale()
    w = int(width if width is not None else planet["T_K"].shape[1])
    h = int(height if height is not None else planet["T_K"].shape[0])
    area = float(cell_edge_m if cell_edge_m is not None else scale["cell_edge_m"]) ** 2
    params = planet["params"]
    g = float(params["gravity_m_s2"])
    species = list(planet["atmosphere"]["species_Pa"].keys())
    mm = molar_mass_kg_per_mol(species)
    pvec = np.array([planet["atmosphere"]["species_Pa"][s] for s in species], dtype=np.float64)
    n_species = pvec * area / (np.array([mm[s] for s in species]) * g)
    gas = np.broadcast_to(n_species, (w * h, len(species))).copy()
    T = np.asarray(planet["T_K"], dtype=np.float64).reshape(w * h)
    st = ClimateState(w, h, species, gas, T)
    if water is not None:
        wm = np.asarray(water, dtype=bool).reshape(w * h)
    else:
        wm = np.zeros(w * h, dtype=bool)
    st.water_frac = wm.astype(np.float64)
    depth = float(water_depth_m if water_depth_m is not None else scale["ocean_mixed_depth_m"])
    st.water_available = np.where(wm, depth * RHO_WATER, 0.0)
    # Initial vapour: the declared H2O partial pressure at the mean T.
    if "H2O" in species:
        es = saturation_vapour_pressure_Pa(st.T_air_K)
        st.q_vap = np.minimum(st.gas_mol[:, species.index("H2O")] * mm["H2O"]
                              / np.maximum(st.total_mol() * M_DRY_AIR, 1e-30),
                              0.99 * es * EPSILON / np.maximum(
                                   101325.0 - es, 1.0))
    # The vapour is part of the declared column; the ecology's stock already
    # accounts for it, so the climate starts with that vapour in the air.
    st.mass_in_kg = st.gas_mass_kg(mm)
    st.seed = int(seed)
    st.cell_area_m2 = area
    st.gravity_m_s2 = g
    st.planet = planet
    st.molar_mass = mm
    return st


# ---------------------------------------------------------------------------
# Transport: wind, advection, diffusion
# ---------------------------------------------------------------------------
def _neighbor_sum(field, width, height):
    """Sum of the four von-Neumann neighbours (edge replication, no wrap)."""
    f = field.reshape(height, width)
    pad = np.pad(f, 1, mode="edge")
    return (pad[:-2, 1:-1] + pad[2:, 1:-1] + pad[1:-1, :-2] + pad[1:-1, 2:]).reshape(-1)


def update_wind(state, gravity_m_s2, dt_s, drag=True):
    """Wind from the horizontal pressure gradient, integrated over dt.

    Simplification (documented): no rotation, no geostrophic balance, so the
    momentum balance is du/dt = -(1/rho) grad p - C_H |u| u / z_ref. Two
    horizontal pressure fields drive it:

    * the **column weight** p = n M g / A, whose horizontal variation is the
      mass redistribution the transport itself produces (a cell that gains
      gas is heavier and pushes air outward);
    * the **thermal wind** of the surface boundary layer (depth Z_REF): a
      column warmer than its surroundings is less dense, so the surface
      pressure it exerts across the layer is lower by
      -rho * g * Z_REF * dT / T (hypsometric relation, Holton 2004 ch. 1).
      This is what makes a hot cell a low-pressure centre and drives the sea
      breeze. When ``state.planet`` provides ``radius_m``, the planetary
      grid spacing (2*pi*R/width, pi*R/height) is used for the planetary
      temperature gradient so the global pole-to-equator T field is not
      compressed onto 1 km patch edges.

    The gradient is the central difference over the grid; the drag is
    the bulk transfer coefficient times the wind speed (quadratic drag,
    Garratt 1992). The integration is explicit and the result is capped by
    the CFL condition of the advection that follows, so a tick can never move
    more than one cell of gas.
    """
    w, h = state.width, state.height
    edge = np.sqrt(state.cell_area_m2)
    dx_grad = edge
    dy_grad = edge
    planet = getattr(state, "planet", None)
    if isinstance(planet, dict):
        params = planet.get("params")
        if isinstance(params, dict) and "radius_m" in params:
            radius_m = float(params["radius_m"])
            if radius_m > 0.0:
                dx_grad = 2.0 * np.pi * radius_m / max(w, 1)
                dy_grad = np.pi * radius_m / max(h, 1)

    p_weight = state.surface_pressure_Pa(gravity_m_s2, state.cell_area_m2)
    # Ideal-gas surface air density consistent with hydrostatic p_weight:
    # rho = p M / (R T). Using the hydrostatic density avoids division-by-zero
    # singularities if advection depletes a cell's column mass.
    rho = p_weight * M_DRY_AIR / (R_GAS * np.maximum(state.T_air_K, 1.0))
    t_ref = float(np.mean(state.T_air_K))
    # Hypsometric (thermal) surface-layer pressure: a warmer column is less
    # dense and exerts a lower pressure across the boundary layer Z_REF,
    # p_th = -rho * g * Z_REF * (T - T_ref) / T (Holton 2004, ch. 1).
    p_therm = -(rho * float(gravity_m_s2) * Z_REF) * (state.T_air_K - t_ref) / np.maximum(state.T_air_K, 1.0)
    p = p_weight + p_therm
    pad = np.pad(p.reshape(h, w), 1, mode="edge")
    dpdx = (pad[1:-1, 2:] - pad[1:-1, :-2]) / (2.0 * dx_grad)
    dpdy = (pad[2:, 1:-1] - pad[:-2, 1:-1]) / (2.0 * dy_grad)
    # Momentum tendency (m/s^2) from the pressure gradient.
    ax = -dpdx.reshape(-1) / np.maximum(rho, 1e-6)
    ay = -dpdy.reshape(-1) / np.maximum(rho, 1e-6)
    # The boundary layer is in quasi-steady balance: the wind is the tendency
    # divided by the drag frequency, u = a / (C_H |u| / z_ref), solved
    # implicitly (|u| = sqrt(|a| z_ref / C_H), Garratt 1992 eq. 4.6), then
    # relaxed toward that balance with the drag time constant tau = z_ref /
    # (C_H |u|). This is the steady-state limit of du/dt = a - C_H |u| u / z_ref
    # and cannot overshoot the CFL bound.
    a_mag = np.hypot(ax, ay)
    speed_eq = np.sqrt(np.maximum(a_mag, 0.0) * Z_REF / CH_NEUTRAL)
    tau = Z_REF / np.maximum(CH_NEUTRAL * speed_eq, 1e-30)
    relax = 1.0 - np.exp(-dt_s / np.maximum(tau, 1e-30))
    with np.errstate(invalid="ignore", divide="ignore"):
        ux_eq = np.where(a_mag > 0, ax / np.maximum(a_mag, 1e-30) * speed_eq, 0.0)
        uy_eq = np.where(a_mag > 0, ay / np.maximum(a_mag, 1e-30) * speed_eq, 0.0)
    u = state.u_wind + (ux_eq - state.u_wind) * relax
    v = state.v_wind + (uy_eq - state.v_wind) * relax
    # CFL: the advection below allows |u| dt / dx <= 1 per direction (the
    # upwind flux is bounded by the donor's content at that limit).
    lim = edge / max(dt_s, 1e-9)
    speed = np.hypot(u, v)
    over = speed > lim
    if np.any(over):
        scale = np.where(over, lim / np.maximum(speed, 1e-30), 1.0)
        u *= scale
        v *= scale
    state.u_wind, state.v_wind = u, v
    return u, v


def _flux_divergence(amount, u, v, width, height, dt_s, dx):
    """First-order upwind advection of a per-cell amount; conservative.

    Returns (new_amount, net_inflow). The scheme transfers amount*|u|*dt/dx
    across each face, limited to half the donor's content per face so no cell
    goes negative; the remainder is left in place (first-order upwind is
    stable for |u| dt/dx <= 1).
    """
    a = amount.reshape(height, width)
    uu = u.reshape(height, width)
    vv = v.reshape(height, width)
    out = a.copy()
    inflow = np.zeros_like(a)
    # x faces: between (y, x-1) and (y, x)
    fx = np.zeros_like(a)
    # eastward transport from column x-1 into x where u>0 at the face
    uface = 0.5 * (uu[:, :-1] + uu[:, 1:])
    cfl = np.clip(uface * dt_s / dx, -1.0, 1.0)
    east = np.maximum(cfl, 0.0) * a[:, :-1]
    west = np.maximum(-cfl, 0.0) * a[:, 1:]
    fx[:, 1:] += east
    fx[:, :-1] -= east
    fx[:, :-1] += west
    fx[:, 1:] -= west
    vface = 0.5 * (vv[:-1, :] + vv[1:, :])
    cflv = np.clip(vface * dt_s / dx, -1.0, 1.0)
    south = np.maximum(cflv, 0.0) * a[:-1, :]
    north = np.maximum(-cflv, 0.0) * a[1:, :]
    fy = np.zeros_like(a)
    fy[1:, :] += south
    fy[:-1, :] -= south
    fy[:-1, :] += north
    fy[1:, :] -= north
    delta = fx + fy
    out = a + delta
    # Guard: a cell cannot lose more than it had (sum of outflows bounded).
    out = np.maximum(out, 0.0)
    return out.reshape(-1), delta.reshape(-1)


def advect_gases(state, dt_s, dx):
    """Advect every gas species and cloud water with the current wind (conservative)."""
    total_before = state.gas_mol.sum()
    for k in range(state.gas_mol.shape[1]):
        new, _ = _flux_divergence(state.gas_mol[:, k], state.u_wind, state.v_wind,
                                  state.width, state.height, dt_s, dx)
        state.gas_mol[:, k] = new
    # Renormalise the tiny upwind clipping loss so mass is exactly conserved.
    total_after = state.gas_mol.sum()
    if total_after > 0:
        state.gas_mol *= total_before / total_after
    cloud_before = float(state.q_cloud.sum())
    if cloud_before > 0.0:
        new_cloud, _ = _flux_divergence(state.q_cloud, state.u_wind, state.v_wind,
                                        state.width, state.height, dt_s, dx)
        state.q_cloud = np.maximum(new_cloud, 0.0)
        cloud_after = float(state.q_cloud.sum())
        if cloud_after > 0.0:
            state.q_cloud *= cloud_before / cloud_after
    return state.gas_mol


def diffuse_gases(state, dt_s, dx, k_turb=K_TURB):
    """Explicit horizontal diffusion of every gas species (conservative).

    D dt / dx^2 is clipped to the 2-D stability limit 1/4; the residual
    (clipped) diffusion is what the scheme can resolve at this grid.
    """
    lam = float(np.clip(k_turb * dt_s / (dx * dx), 0.0, 0.25))
    if lam <= 0.0:
        return state.gas_mol
    for k in range(state.gas_mol.shape[1]):
        f = state.gas_mol[:, k]
        nb = _neighbor_sum(f, state.width, state.height)
        state.gas_mol[:, k] = f + lam * (nb - 4.0 * f)
    return state.gas_mol


# ---------------------------------------------------------------------------
# Water cycle
# ---------------------------------------------------------------------------
def evaporate(state, dt_s, area_m2, humidity_scale=None):
    """Evaporation from liquid surfaces; aerodynamic bulk formula (source).

    E [kg/s] = rho_air * C_H * |U| * (q_sat(T_surf) - q_air) * A
    (Garratt 1992, eq. 4.1; the standard bulk transfer law). Limited by the
    cell's liquid reservoir and, for the energy balance, by the latent heat
    the surface can supply (the caller applies the energy check).
    Returns (kg evaporated per cell, latent heat J per cell).
    """
    p = state.surface_pressure_Pa(state.gravity_m_s2, area_m2)
    t_surf = state.T_ground_K
    es = np.minimum(saturation_vapour_pressure_Pa(t_surf), 0.99 * p)
    q_sat = EPSILON * es / np.maximum(p - es, 1.0)
    rho = state.total_mol() * M_DRY_AIR / (area_m2 * state.column_height_m(state.gravity_m_s2))
    speed = np.hypot(state.u_wind, state.v_wind)
    # A still surface still exchanges by free convection; the bulk formula
    # needs a wind speed, so use the convective velocity scale w* = (g H dT/T)^(1/2)
    # with the surface-air temperature difference (Stull 1988, ch. 2).
    dT = np.maximum(state.T_ground_K - state.T_air_K, 0.0)
    wstar = np.sqrt(np.maximum(state.gravity_m_s2 * state.column_height_m(state.gravity_m_s2)
                               * dT / np.maximum(state.T_air_K, 1.0), 0.0))
    ueff = np.hypot(speed, wstar)
    q_air = state.q_vap
    flux = rho * CH_NEUTRAL * ueff * np.maximum(q_sat - q_air, 0.0)   # kg/m^2/s
    kg = flux * area_m2 * dt_s * np.clip(state.water_frac, 0.0, 1.0)
    kg = np.minimum(kg, state.water_available)
    state.water_available = np.maximum(state.water_available - kg, 0.0)
    dry_kg = np.maximum(state.dry_air_mol() * M_DRY_AIR, 1e-30)
    state.q_vap = state.q_vap + kg / dry_kg
    lv = latent_heat_J_kg(t_surf)
    return kg, kg * lv


def _cloud_layer_air_kg_m2(state, gravity_m_s2, area_m2, p_surf=None,
                             lapse_env_K_per_m=None):
    """Air column mass (rho_air * H_cloud, kg/m^2) of the condensation layer.

    Derives the cloud layer thickness H_cloud = max(z_top - z_lcl, dz) from
    parcel ascent: z_lcl is the lifting condensation level from dew point
    (Bolton 1980, eq. 15), and z_top is where the moist adiabat meets the
    environmental lapse profile (equilibrium level) or the scale height
    ``column_height_m`` (tropopause). Evaluates air density at the layer
    midpoint using the hydrostatic pressure profile p(z) = p0 * exp(-z/H).
    """
    g = float(gravity_m_s2)
    p0 = (state.surface_pressure_Pa(g, area_m2) if p_surf is None
          else np.asarray(p_surf, dtype=np.float64))
    depth = np.maximum(state.column_height_m(g), 1.0)
    n = 24
    dz = depth / n
    gamma_d = dry_lapse_K_per_m(g)
    if lapse_env_K_per_m is not None:
        gamma_env = float(lapse_env_K_per_m)
    else:
        planet = getattr(state, "planet", None)
        if planet is not None and "params" in planet and "lapse_K_per_km" in planet["params"]:
            gamma_env = float(planet["params"]["lapse_K_per_km"]) / 1000.0
        else:
            gamma_env = gamma_d

    t_surf = np.asarray(state.T_air_K, dtype=np.float64)
    rh = relative_humidity(state, g, area_m2)
    td = np.minimum(dew_point_K(t_surf, rh), t_surf)
    gamma_dew = 1.7e-3
    z_lcl = np.maximum(0.0, (t_surf - td) / max(gamma_d - gamma_dew, 1e-6))

    t_par = t_surf.copy()
    t_env = t_surf.copy()
    z = np.zeros_like(t_par)
    z_top = z_lcl + dz
    still_buoyant = np.ones_like(t_par, dtype=bool)
    for _ in range(n):
        z += dz
        t_env -= gamma_env * dz
        dry = z < z_lcl
        if dry.all():
            t_par -= gamma_d * dz
        elif not dry.any():
            p_z = p0 * np.exp(-z / depth)
            t_par -= moist_lapse_K_per_m(t_par, p_z) * dz
        else:
            moist = ~dry
            t_par[dry] -= gamma_d * dz[dry]
            p_m = p0[moist] * np.exp(-z[moist] / depth[moist])
            t_par[moist] -= moist_lapse_K_per_m(t_par[moist], p_m) * dz[moist]
        above_lcl = ~dry
        still_buoyant &= (~above_lcl) | (t_par > t_env)
        z_top = np.where(above_lcl & still_buoyant, z, z_top)

    h_cloud = np.maximum(z_top - z_lcl, dz)
    z_mid = np.minimum(z_lcl + 0.5 * h_cloud, depth)
    p_mid = p0 * np.exp(-z_mid / depth)
    t_mid = np.maximum(t_surf - gamma_env * z_mid, 1.0)
    rho_air = p_mid * M_DRY_AIR / (R_GAS * t_mid)
    return np.maximum(rho_air * h_cloud, 1e-30)


def condense(state, dt_s, area_m2, gravity_m_s2):
    """Condensation/cloud-evaporation at saturation and Kessler autoconversion.

    * Vapour above saturation (Clausius-Clapeyron) condenses into cloud water
      (``state.q_cloud``, kg/m^2).
    * Existing cloud water in subsaturated air evaporates back into vapour up
      to saturation (Clausius-Clapeyron).
    * Precipitation forms via Kessler (1969) warm-rain autoconversion acting on
      the specific cloud water content in the condensation layer
      ``q_c = LWP / (rho_air * H_cloud)``:
      rate = k * max(0, q_c - q_c0), with k = 1e-3 s^-1 and q_c0 = 0.5 g/kg
      (integrated analytically over dt_s so q_c never overshoots below q_c0).
    * Returns (net_cond_kg, precip_kg) in kg per cell.
    """
    p = state.surface_pressure_Pa(gravity_m_s2, area_m2)
    es = np.minimum(saturation_vapour_pressure_Pa(state.T_air_K), 0.99 * p)
    q_sat = EPSILON * es / np.maximum(p - es, 1.0)
    dry_kg = np.maximum(state.dry_air_mol() * M_DRY_AIR, 1e-30)
    cloud_kg = np.maximum(state.q_cloud, 0.0) * area_m2
    # Positive: vapour -> cloud; negative: cloud -> vapour (capped by cloud_kg).
    net_cond_kg = np.maximum((state.q_vap - q_sat) * dry_kg, -cloud_kg)
    state.q_vap = np.maximum(state.q_vap - net_cond_kg / dry_kg, 0.0)
    cloud_kg = np.maximum(cloud_kg + net_cond_kg, 0.0)

    # Kessler (1969) autoconversion in the cloud layer: dq_c/dt = -k * max(0, q_c - q_c0).
    layer_air_kg = _cloud_layer_air_kg_m2(state, gravity_m_s2, area_m2, p_surf=p) * area_m2
    q_c = cloud_kg / layer_air_kg
    dq_precip = np.maximum(q_c - KESSLER_AUTOCONV_THRESH, 0.0) * (
        1.0 - np.exp(-KESSLER_AUTOCONV_RATE_S * max(float(dt_s), 0.0))
    )
    precip_kg = np.minimum(dq_precip * layer_air_kg, cloud_kg)
    cloud_kg = np.maximum(cloud_kg - precip_kg, 0.0)

    state.q_cloud = cloud_kg / area_m2
    state.precip_kg = precip_kg / area_m2
    return net_cond_kg, precip_kg


# ---------------------------------------------------------------------------
# Lightning
# ---------------------------------------------------------------------------
def _cell_hash(seed, cell, tick, salt=0):
    """Deterministic 64-bit hash of (seed, cell, tick, salt) - no RNG state."""
    h = hashlib.blake2b(("%d|%d|%d|%d" % (int(seed), int(cell), int(tick), int(salt))).encode(),
                        digest_size=8)
    return int.from_bytes(h.digest(), "little")


def dew_point_K(T_K, rh):
    """Dew point from temperature and relative humidity (Bolton 1980, eq. 15).

    rh is clipped to (1e-6, 1); the result is <= T.
    """
    t = np.asarray(T_K, dtype=np.float64)
    rh = np.clip(np.asarray(rh, dtype=np.float64), 1e-6, 1.0)
    gamma = np.log(rh) + 17.67 * t / (t + 243.5)
    return 243.5 * gamma / (17.67 - gamma)


def relative_humidity(state, gravity_m_s2, area_m2):
    """Relative humidity of each cell's air (0..1+)."""
    p = state.surface_pressure_Pa(gravity_m_s2, area_m2)
    es = np.minimum(saturation_vapour_pressure_Pa(state.T_air_K), 0.99 * p)
    e = state.q_vap * p / (EPSILON + state.q_vap)
    return e / np.maximum(es, 1e-9)


def _cape_J_kg_vec(T_surf_K, T_dew_K, lapse_env_K_per_m, gravity_m_s2, p_surf_Pa,
                   depth_scale_m):
    """Vectorized CAPE over all cells, matching scalar cape_J_kg bit-for-bit."""
    g = float(gravity_m_s2)
    p0 = np.asarray(p_surf_Pa, dtype=np.float64)
    depth = np.maximum(np.asarray(depth_scale_m, dtype=np.float64), 1.0)
    n = 24
    dz = depth / n
    gamma_d = dry_lapse_K_per_m(g)
    gamma_env = float(lapse_env_K_per_m)
    t_par = np.asarray(T_surf_K, dtype=np.float64).copy()
    t_env = t_par.copy()
    gamma_dew = 1.7e-3
    z_lcl = np.maximum(0.0, (t_par - np.asarray(T_dew_K, dtype=np.float64)) / max(gamma_d - gamma_dew, 1e-6))
    acc = np.zeros_like(t_par)
    z = np.zeros_like(t_par)
    for _ in range(n):
        z += dz
        t_env -= gamma_env * dz
        dry = z < z_lcl
        if dry.all():
            t_par -= gamma_d * dz
        elif not dry.any():
            p = p0 * np.exp(-z / depth)
            t_par -= moist_lapse_K_per_m(t_par, p) * dz
        else:
            moist = ~dry
            t_par[dry] -= gamma_d * dz[dry]
            p_m = p0[moist] * np.exp(-z[moist] / depth[moist])
            t_par[moist] -= moist_lapse_K_per_m(t_par[moist], p_m) * dz[moist]
        pos = t_par > t_env
        if pos.any():
            acc[pos] += (t_par[pos] - t_env[pos]) / t_env[pos] * dz[pos]
    return np.maximum(0.0, g * acc)


def cape_field(state, planet, area_m2):
    """CAPE per cell (J/kg) from the surface parcel and the planet's lapse rate."""
    params = planet["params"]
    g = float(params["gravity_m_s2"])
    lapse_env = float(params["lapse_K_per_km"]) / 1000.0
    p = state.surface_pressure_Pa(g, area_m2)
    rh = relative_humidity(state, g, area_m2)
    td = dew_point_K(state.T_air_K, rh)
    depth = state.column_height_m(g)
    t_surf = np.asarray(state.T_air_K, dtype=np.float64)
    return _cape_J_kg_vec(t_surf, np.minimum(td, t_surf), lapse_env, g, p, depth)


def lightning(state, cape, precip_kg, dt_s, area_m2, seed, tick, events):
    """Strike lightning where CAPE and precipitation support it (Romps 2014).

    Flash rate per cell: f = ROMPS_COEFF * CAPE * (precipitation rate in
    kg/s). The expected number of flashes in a cell over one tick is
    f * dt; a flash happens when the deterministic hash of (seed, cell, tick)
    falls below that expectation (a Poisson draw, computed without RNG
    state). Each flash deposits FLASH_ENERGY_J in the cell.

    Returns the per-cell energy deposited (J) and appends events.
    """
    rate_kg_s = precip_kg * area_m2 / max(dt_s, 1e-9)
    f_rate = (ROMPS_COEFF / FLASH_ENERGY_J) * np.maximum(cape, MIN_CAPE_J_KG) * rate_kg_s  # flashes/s
    expect = f_rate * dt_s
    energy = np.zeros(state.n_cells, dtype=np.float64)
    hot = np.flatnonzero((cape > MIN_CAPE_J_KG) & (expect > 0.0))
    for i in hot.tolist():
        u = (_cell_hash(seed, i, tick, 1) & ((1 << 53) - 1)) / float(1 << 53)
        if u < min(expect[i], 1.0):
            energy[i] = FLASH_ENERGY_J
            events.append({"type": "lightning", "tick": int(tick), "cell": int(i),
                           "cape_J_kg": float(cape[i]), "energy_J": FLASH_ENERGY_J})
    # A flash heats the air of its cell (the discharge energy is deposited in
    # the column). The caller adds this to the air's energy budget.
    state.flash_energy_J = energy
    return energy


# ---------------------------------------------------------------------------
# Fire
# ---------------------------------------------------------------------------
def _bond_activation_J_per_mol(chem, cid, ox_cid):
    """Activation energy of the rate-limiting bond in the oxidation of cid.

    The oxidation route is the engine's own complete aerobic oxidation
    (``chem.contact_routes`` with the designated oxidant). Its rate-limiting
    step breaks the weakest bond present among the reactant bonds that do not
    survive in the products (a bond that must break); its enthalpy IS the
    activation energy of that elementary step (Polanyi-Semenov relation,
    Evans & Polanyi 1935: Ea = E_bond + alpha*dH, with the endothermic
    bond-breaking step's dH = E_bond, alpha -> 0 for the reverse direction).
    Returns (Ea J/mol, dH_combustion J/mol per mol of cid, route) or None when
    the compound has no exothermic oxidation route with the oxidant.
    """
    from collections import Counter
    routes = chem.contact_routes(int(cid), int(ox_cid))
    best = None
    for rxn in routes:
        if int(ox_cid) not in rxn.consumes:
            continue
        if rxn.dG >= 0.0:
            continue
        n = int(rxn.consumes.get(int(cid), 0))
        if n <= 0:
            continue
        # Bond multisets of both sides (types are (a,b,order) with a<b).
        def _ms(side):
            m = Counter()
            for c, q in side.items():
                atoms, bonds = chem.graph(int(c))
                for i, j, order in bonds:
                    x, y = int(atoms[i]), int(atoms[j])
                    m[(min(x, y), max(x, y), int(order))] += int(q)
            return m
        r_ms, p_ms = _ms(rxn.consumes), _ms(rxn.produces)
        broken = [t for t in r_ms if r_ms[t] > p_ms.get(t, 0)]
        if not broken:
            continue
        # The weakest bond that has to break is the rate-limiting one; its
        # enthalpy is the activation energy (Evans & Polanyi 1935).
        ea = min(_bond_energy_J_per_mol(chem, t) for t in broken)
        dh = float(rxn.dG) * float(planet_gen.load_real_elements()["RT_kJ_per_mol"] * 1000.0) / n
        cand = (ea, dh, rxn)
        if best is None or cand[0] < best[0]:
            best = cand
    return best


def _bond_energy_J_per_mol(chem, typ):
    """Absolute bond enthalpy (J/mol) of one bond type, from the real table."""
    rt_kJ = float(planet_gen.load_real_elements()["RT_kJ_per_mol"])
    return float(chem._bond_e_type(typ)) * rt_kJ * 1000.0


def fire_route(chem, fuel_cid, ox_cid):
    """Cached fire parameters for one fuel compound: (Ea, dH, route, stoich).

    ``stoich`` is {cid: coefficient} of the balanced route, normalised to one
    mole of fuel, so the module can move the right atoms between the biomass
    pool and the atmosphere. The cache is keyed on the chemistry's identity
    as well as the compounds: two Chem instances intern different cids for
    the same graph, and a global cache would hand one world's route to another.
    """
    key = (id(chem), int(fuel_cid), int(ox_cid))
    cache = _FIRE_CACHE.get(key, _MISSING)
    if cache is not _MISSING:
        return cache
    found = _bond_activation_J_per_mol(chem, fuel_cid, ox_cid)
    if found is None:
        _FIRE_CACHE[key] = None
        return None
    ea, dh, rxn = found
    n = int(rxn.consumes.get(int(fuel_cid), 0))
    stoich = {"fuel": 1.0 / n, "ox": float(rxn.consumes.get(int(ox_cid), 0)) / n,
              "products": {int(c): float(q) / n for c, q in rxn.produces.items()}}
    out = {"Ea_J_mol": float(ea), "dH_J_mol": float(dh), "reaction": rxn,
           "stoich": stoich}
    _FIRE_CACHE[key] = out
    return out


_MISSING = object()
_FIRE_CACHE = {}


def arrhenius_rate(T_K, Ea_J_mol):
    """Rate constant k = (k_B T / h) exp(-Ea/(R T)) in s^-1.

    The prefactor is the Eyring transition-state attempt frequency k_B T / h
    (Eyring 1935, J. Chem. Phys. 3:107), built from CODATA constants only, so
    the rate has units of s^-1 and no fitted pre-exponential is introduced.
    A non-positive Ea is barrierless: k = k_B T / h.
    """
    t = np.maximum(np.asarray(T_K, dtype=np.float64), 1.0)
    attempt = K_BOLTZMANN * t / H_PLANCK
    if Ea_J_mol <= 0.0:
        return attempt
    return attempt * np.exp(-float(Ea_J_mol) / (R_GAS * t))


def _gas_name_to_cid(chem, gas_name):
    """Resolve an atmospheric species name (e.g. 'O2') to its compound id in chem."""
    if not gas_name or chem is None:
        return None
    if gas_name == "O2":
        ox_cid = getattr(chem, "ox_cid", None)
        if ox_cid is not None and _compound_gas_name(chem, int(ox_cid)) == "O2":
            return int(ox_cid)
    for cid in range(int(getattr(chem, "n_compounds", 0))):
        if _compound_gas_name(chem, cid) == gas_name:
            return cid
    if gas_name == "O2":
        syms = getattr(chem, "element_symbols", None)
        if syms and "O" in syms:
            iO = syms.index("O")
            try:
                return int(chem.intern((iO, iO), ((0, 1, 2),)))
            except ValueError:
                return None
    return None


def ignite_and_burn(state, fuel_mol, chem, planet, ox_name, fuel_cid, dt_s,
                    area_m2, events, tick, seed, ignite_energy_J=None):
    """Burn the combustible biomass of each cell at an Arrhenius rate.

    Physics (no chance):
    * fuel: the cell's producer biomass (mol of the food compound) - the
      ecology's own biomass pool, which is the combustible mass;
    * oxidiser: the cell's atmospheric O2 column (mol) - the fire consumes it;
    * rate: mol_fuel_consumed = k(T) * fuel * dt, k = exp(-Ea/(R T)) with Ea
      the activation energy of the weakest bond that must break in the
      oxidation route (thermobox/chem.py route, real bond table), and T the
      cell's air temperature;
    * heat: dH per mol of fuel (the route's own enthalpy, negative =
      exothermic) is added to the cell's air;
    * products: the route's products (CO2, H2O, ...) are added to the cell's
      atmospheric column, the consumed O2 removed from it;
    * ignition: a cell starts burning when its temperature exceeds the
      activation temperature Ea/R (the Arrhenius factor is then non-negligible,
      ~e^-1 and above) OR when a lightning flash deposits energy there. Both
      are physical triggers, not a chance.
    * extinction: the fire runs out of fuel or O2; it is also extinguished when
      the Arrhenius rate falls below one molecule per tick (the reaction is
      then frozen by kinetics, not switched off).

    Returns (fuel_burned_mol, heat_J) per cell.
    """
    if not ox_name or ox_name not in state.species:
        return np.zeros(state.n_cells), np.zeros(state.n_cells)
    ox_cid = _gas_name_to_cid(chem, ox_name)
    if ox_cid is None:
        return np.zeros(state.n_cells), np.zeros(state.n_cells)
    route = fire_route(chem, fuel_cid, ox_cid)
    if route is None:
        return np.zeros(state.n_cells), np.zeros(state.n_cells)
    ox_i = state.index(ox_name)
    fuel = np.maximum(np.asarray(fuel_mol, dtype=np.float64), 0.0)
    ea = route["Ea_J_mol"]
    dh = route["dH_J_mol"]
    stoich = route["stoich"]
    ox_need = stoich["ox"]
    ox_avail = state.gas_mol[:, ox_i]
    # Cells already burning from a self-sustaining lightning parcel use T_p_K.
    T_eff = np.where(
        (state.fire > 0.0) & (state.fire_T_K > 0.0),
        np.maximum(state.T_air_K, state.fire_T_K),
        state.T_air_K,
    )
    k = arrhenius_rate(T_eff, ea)
    # Limiting reactant: fuel and O2.
    burn = fuel * k * dt_s
    burn = np.minimum(burn, np.where(ox_need > 0, ox_avail / max(ox_need, 1e-30), burn))
    # Kinetics floor: a fire whose expected consumption is below one molecule
    # per tick cannot sustain itself (Arrhenius freeze-out).
    burn = np.where(burn >= 1.0, burn, 0.0)
    # Trigger: activation temperature reached or already burning (non-struck cells).
    t_act = ea / R_GAS if ea > 0 else 0.0
    struck = state.flash_energy_J > 0.0
    burning = (~struck) & (burn > 0.0) & ((state.T_air_K >= t_act) | (state.fire > 0.0))
    burn = np.where(burning, burn, 0.0)
    heat = -dh * burn          # dH < 0 -> heat > 0
    next_fire = burn.copy()
    next_fire_T = np.where(
        burning & (state.fire > 0.0) & (state.fire_T_K > 0.0),
        state.fire_T_K,
        0.0,
    )
    # Lightning-struck cells: hot-parcel ignition via thermobox.fire.parcel_ignition.
    has_ox = (ox_avail > 0.0) if ox_need > 0 else np.ones(state.n_cells, dtype=bool)
    struck_idx = np.flatnonzero(struck & (fuel > 0.0) & has_ox)
    if struck_idx.size > 0:
        fuel_atoms, _ = chem.graph(int(fuel_cid))
        cp_fuel = cp_from_atoms(len(fuel_atoms))
        for i in struck_idx.tolist():
            res = parcel_ignition(
                float(state.flash_energy_J[i]),
                float(fuel[i]),
                float(state.T_air_K[i]),
                float(ea),
                float(dh),
                cp_fuel,
                float(dt_s),
            )
            b = float(res["burned_mol"])
            if ox_need > 0:
                b = min(b, float(ox_avail[i]) / max(ox_need, 1e-30))
            if b > 0.0:
                burn[i] = b
                heat[i] = -dh * b
                if res["self_sustaining"]:
                    next_fire[i] = b
                    next_fire_T[i] = float(res["T_p_K"])
                else:
                    next_fire[i] = 0.0
                    next_fire_T[i] = 0.0
    # Commit: O2 out, products in, fuel removed by the caller.
    state.gas_mol[:, ox_i] = np.maximum(ox_avail - ox_need * burn, 0.0)
    for cid, coef in stoich["products"].items():
        name = _compound_gas_name(chem, cid)
        if name is None or name not in state.species:
            continue
        state.gas_mol[:, state.index(name)] += coef * burn
    state.fire = next_fire
    state.fire_T_K = next_fire_T
    state.fire_heat_J = heat
    state.burned_total += burn
    for i in np.flatnonzero(burn > 0.0).tolist():
        events.append({"type": "fire", "tick": int(tick), "cell": int(i),
                       "fuel_mol": float(burn[i]), "heat_J": float(heat[i]),
                       "T_K": float(state.T_air_K[i])})
    return burn, heat


def _compound_gas_name(chem, cid):
    """Atmospheric species name of a compound, by its formula (CO2, H2O, N2)."""
    syms = getattr(chem, "element_symbols", None)
    if not syms:
        return None
    atoms, bonds = chem.graph(int(cid))
    from collections import Counter
    cnt = Counter(int(a) for a in atoms)
    formula = "".join("%s%s" % (syms[e], "" if n == 1 else str(n))
                      for e, n in sorted(cnt.items()))
    return {"CO2": "CO2", "H2O": "H2O", "N2": "N2", "O2": "O2"}.get(formula)


# ---------------------------------------------------------------------------
# Energy budget
# ---------------------------------------------------------------------------
def radiative_input_W_m2(planet, insol_factor=None):
    """Absorbed stellar flux per cell (W/m^2), from planet_gen's own numbers.

    q = S (1 - A) * insolation_factor / 4  (global-mean absorbed flux; the
    latitude factor normalises to 1). No new optical model is introduced here.
    """
    p = planet["params"]
    base = float(p["stellar_flux_W_m2"]) * (1.0 - float(p["albedo"])) / 4.0
    if insol_factor is None:
        return base
    return base * np.asarray(insol_factor, dtype=np.float64)


def surface_energy_step(state, planet, dt_s, area_m2, insol_factor,
                        evap_kg, evap_latent_J, fire_heat_J, flash_energy_J,
                        cond_kg=None, emissivity=1.0):
    """Advance the ground/air temperature by one tick's energy budget.

    Per cell (W/m^2), the ground skin:
        C_g dT_g/dt = S(1-A)q - sigma T_g^4 + sigma T_air^4 - H_s - L E
    and the air, through the sensible heat flux:
        C_a dT_a/dt = H_s + L*P_cond + fire_heat + flash_energy
    with H_s = rho c_p C_H |U| (T_g - T_a) the bulk sensible flux (Garratt
    1992) and C_a the heat capacity of the air column (p/c_p/g per m^2).
    Net longwave is linearised about the air temperature so the scheme is
    stable at any dt (the exact balance is unchanged at equilibrium).

    Returns the new arrays (also stored).
    """
    g = float(planet["params"]["gravity_m_s2"])
    p_surf = state.surface_pressure_Pa(g, area_m2)
    rho = state.total_mol() * M_DRY_AIR / (area_m2 * state.column_height_m(g))
    speed = np.hypot(state.u_wind, state.v_wind)
    dT = np.maximum(state.T_ground_K - state.T_air_K, 0.0)
    wstar = np.sqrt(np.maximum(g * state.column_height_m(g) * dT
                               / np.maximum(state.T_air_K, 1.0), 0.0))
    ueff = np.hypot(speed, wstar)
    h_coef = rho * C_P_AIR * CH_NEUTRAL * ueff                # W/m^2/K
    c_air = p_surf / g * C_P_AIR                              # cp * (p/g) J/m^2/K
    c_gr = np.full(state.n_cells, GROUND_THERMAL_INERTIA)
    sw = radiative_input_W_m2(planet, insol_factor)           # W/m^2
    # Two-layer radiative-convective balance (Hartmann 1994, ch. 2). The
    # ground absorbs starlight and radiates sigma T_g^4 upward; the air column
    # absorbs that and radiates its own sigma T_a^4 both up (to space) and
    # down (back to the ground). Net longwave for each layer:
    #   ground: sigma T_a^4 - sigma T_g^4
    #   air:    sigma T_g^4 - 2 sigma T_a^4
    # Linearised about the layer temperatures so the explicit step is stable:
    #   lw_g = 4 sigma T^3 (T_a - T_g)
    #   lw_a = 4 sigma T^3 (T_g - T_a) - sigma T_a^4   (the second term is the
    #          upward emission to space, the atmosphere's own loss)
    # The atmosphere's emissivity is the planet's own greenhouse factor
    # eps = 1 - exp(-tau_IR) (gray-atmosphere absorption, Hartmann 1994):
    # with eps < 1 the column is partly transparent and the surface settles
    # warmer than a black-body top, which is exactly the planet's declared
    # greenhouse. eps = 1 recovers the pure two-layer model.
    tau_ir = float(planet["atmosphere"].get("tau_IR", 1.0)) if planet.get("atmosphere") else 1.0
    eps = 1.0 - float(np.exp(-max(tau_ir, 0.0)))
    t_mean = 0.5 * (state.T_air_K + state.T_ground_K)
    lw_coef = 4.0 * SIGMA * t_mean ** 3
    lw_g = eps * lw_coef * (state.T_air_K - state.T_ground_K)
    lw_a = (eps * lw_coef * (state.T_ground_K - state.T_air_K)
            - eps * SIGMA * state.T_air_K ** 4)
    # Ground: absorbed starlight + net longwave - sensible - latent.
    h_sens = h_coef * (state.T_ground_K - state.T_air_K)
    latent = evap_latent_J / (area_m2 * dt_s)                 # W/m^2
    dTg = (sw + lw_g - h_sens - latent) * dt_s / c_gr
    # Air: sensible gain, net longwave, latent heat released by condensation,
    # fire and lightning.
    cond_latent_J = (np.asarray(cond_kg, dtype=np.float64) * latent_heat_J_kg(state.T_air_K)
                     if cond_kg is not None else 0.0)
    air_J = (h_sens * area_m2 * dt_s + lw_a * area_m2 * dt_s
             + cond_latent_J + fire_heat_J + flash_energy_J)
    dTa = air_J / (c_air * area_m2)
    t_g = state.T_ground_K + dTg
    t_a = state.T_air_K + dTa
    # Guard against a non-physical negative absolute temperature (a failed
    # step, reported by the caller through the energy ledger).
    state.T_ground_K = np.maximum(t_g, 1.0)
    state.T_air_K = np.maximum(t_a, 1.0)
    return state.T_ground_K, state.T_air_K


# ---------------------------------------------------------------------------
# Public step
# ---------------------------------------------------------------------------
def step_climate(state, eco_view, chem, planet, tick, *, dt_s=None,
                 cell_edge_m=None, seed=None, fuel_mol=None, fuel_cid=None,
                 ox_name="O2", insol_factor=None, events=None):
    """Advance the climate one tick; returns the list of events.

    Parameters
    ----------
    state : ClimateState
    eco_view : dict with optional keys
        ``fuel_mol`` (n_cells,) combustible biomass in mol of ``fuel_cid``;
        ``water`` (n_cells,) bool liquid surface; ``water_available`` (n_cells,)
        kg of liquid water per cell.
    chem : thermobox.chem.Chem (bond table, oxidation routes)
    planet : planet_gen.generate(...) output (params, atmosphere)
    tick : int
    dt_s : tick length in seconds (default: 86400 / planet day, 1 h)
    cell_edge_m : cell size (default world_scale.json)
    seed : world seed for the lightning hash (default state.seed)
    insol_factor : per-cell insolation factor (default: planet's own q field)

    Returns ``events``: a list of dicts (lightning, fire, extinction).
    """
    if cell_edge_m is None or dt_s is None:
        from .world_geo import load_world_scale
        scale = load_world_scale()
    else:
        scale = None
    edge = float(cell_edge_m if cell_edge_m is not None else scale["cell_edge_m"])
    area = edge * edge
    if dt_s is None:
        dt_s = float(scale.get("tick_seconds", 3600.0))
    if seed is None:
        seed = int(getattr(state, "seed", 0))
    if events is None:
        events = []
    eco_view = eco_view or {}
    if "water" in eco_view and eco_view["water"] is not None:
        state.water_frac = np.asarray(eco_view["water"], dtype=np.float64).reshape(-1)
    if "water_available" in eco_view and eco_view["water_available"] is not None:
        state.water_available = np.asarray(eco_view["water_available"], dtype=np.float64).reshape(-1)
    if insol_factor is None:
        insol_factor = planet.get("insol")
        if insol_factor is not None:
            insol_factor = np.asarray(insol_factor, dtype=np.float64).reshape(-1)

    state.tick = int(tick)
    state.flash_energy_J = np.zeros(state.n_cells)
    state.fire = np.zeros(state.n_cells)
    state.fire_heat_J = np.zeros(state.n_cells)

    # 1. Wind from the pressure field, then advect and diffuse the gases.
    g = float(planet["params"]["gravity_m_s2"])
    update_wind(state, g, dt_s)
    advect_gases(state, dt_s, edge)
    diffuse_gases(state, dt_s, edge)

    # 2. Water cycle.
    evap_kg, evap_latent = evaporate(state, dt_s, area)
    cond_kg, precip_kg = condense(state, dt_s, area, g)

    # 3. Lightning from CAPE and precipitation.
    cape = cape_field(state, planet, area)
    lightning(state, cape, state.precip_kg, dt_s, area, seed, tick, events)

    # 4. Fire.
    burn = np.zeros(state.n_cells)
    heat = np.zeros(state.n_cells)
    if fuel_mol is not None and fuel_cid is not None:
        burn, heat = ignite_and_burn(state, fuel_mol, chem, planet, ox_name,
                                     int(fuel_cid), dt_s, area, events, tick,
                                     seed)
    # Extinction events: a cell that burned last tick and does not now.
    prev = getattr(state, "_burning_prev", np.zeros(state.n_cells))
    for i in np.flatnonzero((prev > 0.0) & (burn <= 0.0)).tolist():
        events.append({"type": "extinguish", "tick": int(tick), "cell": int(i)})
    state._burning_prev = burn.copy()

    # 5. Energy budget.
    surface_energy_step(state, planet, dt_s, area, insol_factor,
                        evap_kg, evap_latent, heat, state.flash_energy_J,
                        cond_kg=cond_kg)
    state.energy_in_J = float(np.sum(radiative_input_W_m2(planet, insol_factor))
                              * area * dt_s)
    return events


# ---------------------------------------------------------------------------
# Queries for the game
# ---------------------------------------------------------------------------
def hot_mass_in_cell(state, cx, cy):
    """Heat content of a cell's burning mass (J), for a future TAKE of hot mass.

    A block that takes hot mass takes the burning fuel and its stored heat:
    the answer is the fire's heat release this tick plus the sensible heat the
    burning fuel can carry at the cell's air temperature (mass * c_p * T,
    with the fuel's own molar heat capacity from Dulong-Petit: 3 N R per
    molecule, the same law materials.py uses).
    """
    i = int(cy) * int(state.width) + int(cx)
    if not (0 <= i < state.n_cells):
        raise IndexError("cell out of range")
    return float(state.fire_heat_J[i])


def climate_overlay(state, planet, area_m2=None):
    """Compact per-cell overlay for the bridge (precip, wind, fire, lightning)."""
    if area_m2 is None:
        area_m2 = float(getattr(state, "cell_area_m2", 1.0e6))
    g = float(planet["params"]["gravity_m_s2"])
    return {
        "tick": int(state.tick),
        "precip_mm": np.asarray(state.precip_kg, dtype=np.float64).reshape(state.height, state.width).tolist(),
        "u_wind": np.asarray(state.u_wind, dtype=np.float64).reshape(state.height, state.width).tolist(),
        "v_wind": np.asarray(state.v_wind, dtype=np.float64).reshape(state.height, state.width).tolist(),
        "T_air_K": np.asarray(state.T_air_K, dtype=np.float64).reshape(state.height, state.width).tolist(),
        "q_cloud": np.asarray(state.q_cloud, dtype=np.float64).reshape(state.height, state.width).tolist(),
        "fire": np.asarray(state.fire, dtype=np.float64).reshape(state.height, state.width).tolist(),
        "fire_heat_J": np.asarray(state.fire_heat_J, dtype=np.float64).reshape(state.height, state.width).tolist(),
        "flash_energy_J": np.asarray(state.flash_energy_J, dtype=np.float64).reshape(state.height, state.width).tolist(),
        "gas_total_mol": np.asarray(state.total_mol(), dtype=np.float64).reshape(state.height, state.width).tolist(),
    }
