"""Physically consistent planet generator (pure numpy, deterministic from seed).

One consistent physical system: a planet is drawn from plausible stellar /
atmospheric parameter ranges, its temperature field follows radiative balance
by latitude (annual-mean insolation with axial tilt) minus lapse-rate cooling
with elevation, a liquid solvent is chosen by liquid-range overlap with that
field, a chemical basis of life is scored from the real bond-enthalpy table,
and every cell gets continuous ZONE coordinates
(temperature, liquid availability, insolation, elevation).

Earth biome names are ONLY labels: the nearest Earth reference point in zone
space, for display. Physics (productivity, movement) reads the continuous
values, never the label.

World data with sources:
- stellar flux S at the orbit [W/m^2]: Earth solar constant 1361 (Kopp & Lean
  2011, SORCE/TIM). Drawn U(1450, 1650): warm planet near the inner edge of
  the habitable zone (absorbed flux stays below the runaway-greenhouse
  limit ~300+ W/m^2 only in the global mean; cold poles act as cold traps).
- Bond albedo A: Earth ~0.30 (Stephens et al. 2015, CERES). Drawn
  U(0.22, 0.30): ocean-dominated world with little ice cover.
- greenhouse forcing G [K of surface warming]: Earth ~33 K (Hartmann 1994,
  Global Physical Climatology). Drawn U(38, 50): denser CO2/H2O atmosphere
  than modern Earth's, still far from Venus-like conditions.
- axial tilt [deg]: Earth 23.44 (Berger 1978). Drawn U(5, 30).
- lapse rate [K/km]: Earth moist-adiabatic ~6.5 (ICAO standard atmosphere).
  Drawn U(4.5, 6.5): humid-atmosphere adiabat.
- relief [m] (max land height above sea level): Earth Everest 8848
  (NIMA/ordinary topographic record). Drawn U(5000, 7500): Earth-like or
  somewhat subdued orogeny.
- Stefan-Boltzmann sigma = 5.670374419e-8 W/m^2/K^4 (CODATA 2018).
- T_REF = 298.15 K; RT_REF = 2.4790 kJ/mol from real_elements.json (RT at
  298.15 K; the simulation's temperature T=1.0 is 298.15 K).
- solvent mp/bp at ~1 atm: thermobox/data/solvents.json (NIST, CRC).
- bond enthalpies: thermobox/data/real_elements.json (Atkins/CRC averages).
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

DATA_DIR = Path(__file__).resolve().parent / "data"
SIGMA = 5.670374419e-8  # W/m^2/K^4, CODATA 2018
G_GRAV = 6.67430e-11    # m^3/kg/s^2, CODATA 2018
R_EARTH_M = 6.371e6     # m, IAU 2015 nominal Earth radius
M_SUN_KG = 1.98847e30   # kg, IAU 2015
L_SUN_W = 3.828e26      # W, IAU 2015 nominal solar luminosity
R_SUN_M = 6.957e8       # m, IAU 2015 nominal solar radius
P_ATM_PA = 101325.0     # Pa, ISO 2533 standard atmosphere
T_REF_K = 298.15

PARAM_DOCS = {
    "stellar_flux_W_m2": "stellar flux at the orbit (Earth 1361, Kopp & Lean 2011); U(1450,1650)",
    "albedo": "Bond albedo (Earth ~0.30, CERES/Stephens+ 2015); U(0.22,0.30)",
    "greenhouse_K": "surface warming by atmosphere (Earth ~33 K, Hartmann 1994); U(38,50)",
    "tilt_deg": "axial tilt (Earth 23.44, Berger 1978); U(5,30)",
    "lapse_K_per_km": "temperature drop with height (Earth ~6.5, ICAO); U(4.5,6.5)",
    "relief_m": "max land height above sea level (Earth 8848 m); U(5000,7500)",
    "day_length_h": "solar rotation day length in hours (Earth 24.0 h, IERS); U(18.0,32.0)",
    "year_length_days": "orbital period in local solar days (Earth 365.2422 d, IAU); U(180.0,500.0)",
    "radius_m": "planet radius (Earth 6.371e6 m, IAU 2015); U(0.75,1.35)*R_earth",
    "mass_kg": "planet mass = (4/3)*pi*R^3*rho, rho ~ U(4200,6200) kg/m^3 (Valencia+ 2006)",
    "gravity_m_s2": "surface gravity g = G*M/R^2 (CODATA 2018)",
    "star_T_eff_K": "host star effective temperature from L_*/(4*pi*R_*^2*sigma) (Stefan-Boltzmann)",
    "star_luminosity_W": "main-sequence luminosity L_sun*(M_*/M_sun)^3.5 (Kippenhahn & Weigert)",
    "star_radius_m": "main-sequence radius R_sun*(M_*/M_sun)^0.8",
    "orbit_m": "orbital semi-major axis sqrt(L_*/(4*pi*S)) consistent with stellar_flux_W_m2",
}

# Earth reference points in zone space (T_sim, liquid, insol, elevation).
# Coordinates are illustrative Earth midpoints (ocean = liquid surface, ice =
# frozen surface, alpine = high elevation); labels are display only.
REFERENCE_ZONES = [
    ("ocean",            (1.00, 1.00, 0.95, 0.15)),
    ("ice",              (0.80, 0.05, 0.40, 0.30)),
    ("tundra",           (0.88, 0.25, 0.55, 0.45)),
    ("taiga",            (0.93, 0.45, 0.65, 0.45)),
    ("temperate_forest", (0.97, 0.70, 0.85, 0.45)),
    ("grassland",        (1.00, 0.40, 1.00, 0.45)),
    ("desert",           (1.06, 0.08, 1.15, 0.45)),
    ("savanna",          (1.03, 0.35, 1.10, 0.45)),
    ("rainforest",       (1.02, 0.95, 1.05, 0.42)),
    ("wetland",          (0.99, 1.00, 0.90, 0.38)),
    ("alpine",           (0.86, 0.30, 0.90, 0.85)),
]
ZONE_LABELS = [name for name, _ in REFERENCE_ZONES]
ZONE_REF = np.array([coords for _, coords in REFERENCE_ZONES], dtype=np.float64)
# Display weights for the zone-space distance (temperature dominates habitability).
ZONE_WEIGHTS = np.array([3.0, 2.0, 1.0, 1.5], dtype=np.float64)

_solvents_cache = None
_elements_cache = None


def load_solvents():
    global _solvents_cache
    if _solvents_cache is None:
        with open(DATA_DIR / "solvents.json", encoding="utf-8") as f:
            _solvents_cache = json.load(f)["solvents"]
    return _solvents_cache


def load_real_elements():
    global _elements_cache
    if _elements_cache is None:
        with open(DATA_DIR / "real_elements.json", encoding="utf-8") as f:
            _elements_cache = json.load(f)
    return _elements_cache


def real_symbols():
    """Element symbols of the real set (order as stored in the data file)."""
    return [e["symbol"] for e in load_real_elements()["elements"]]


def draw_params(seed: int) -> dict:
    """Draw planet parameters from physically plausible ranges (seeded)."""
    rng = np.random.default_rng(int(seed) * 7919 + 11)
    params = {
        "stellar_flux_W_m2": float(rng.uniform(1450.0, 1650.0)),
        "albedo": float(rng.uniform(0.22, 0.30)),
        "greenhouse_K": float(rng.uniform(38.0, 50.0)),
        "tilt_deg": float(rng.uniform(5.0, 30.0)),
        "lapse_K_per_km": float(rng.uniform(4.5, 6.5)),
        "relief_m": float(rng.uniform(5000.0, 7500.0)),
        "day_length_h": float(rng.uniform(18.0, 32.0)),
        "year_length_days": float(rng.uniform(180.0, 500.0)),
    }
    # Separate RNG stream so existing parameter hashes stay bit-for-bit identical.
    rng2 = np.random.default_rng(int(seed) * 104729 + 37)
    radius_m = float(R_EARTH_M * rng2.uniform(0.75, 1.35))
    bulk_rho = float(rng2.uniform(4200.0, 6200.0))
    mass_kg = float((4.0 / 3.0) * np.pi * (radius_m ** 3) * bulk_rho)
    gravity_m_s2 = float(G_GRAV * mass_kg / (radius_m ** 2))

    star_mass_ratio = float(rng2.uniform(0.65, 1.25))
    star_mass_kg = float(M_SUN_KG * star_mass_ratio)
    star_lum_W = float(L_SUN_W * (star_mass_ratio ** 3.5))
    star_rad_m = float(R_SUN_M * (star_mass_ratio ** 0.8))
    star_T_eff_K = float((star_lum_W / (4.0 * np.pi * (star_rad_m ** 2) * SIGMA)) ** 0.25)
    orbit_m = float(np.sqrt(star_lum_W / (4.0 * np.pi * params["stellar_flux_W_m2"])))

    params.update({
        "radius_m": radius_m,
        "mass_kg": mass_kg,
        "gravity_m_s2": gravity_m_s2,
        "star_mass_kg": star_mass_kg,
        "star_radius_m": star_rad_m,
        "star_luminosity_W": star_lum_W,
        "star_T_eff_K": star_T_eff_K,
        "orbit_m": orbit_m,
    })
    return params


def sun_direction(hour_frac: float, season_phase: float, tilt_deg: float) -> tuple[float, float, float]:
    """Unit 3D vector toward the host star in local Y-up world coordinates.

    Source: Duffie & Beckman (2013), Solar Engineering of Thermal Processes, Ch. 1.6.
    - season_phase in [0, 1): orbital angle theta = 2*pi*season_phase,
      solar declination delta = arcsin(sin(tilt) * sin(theta)).
    - hour_frac in [0, 1): local solar hour angle omega = 2*pi*(hour_frac - 0.5)
      (0.0 = midnight, 0.5 = solar noon).
    Returns (sx, sy, sz): +X East, +Y Zenith/Up, +Z South.
    """
    tilt = float(np.radians(tilt_deg))
    theta = 2.0 * np.pi * float(season_phase)
    sin_delta = float(np.sin(tilt) * np.sin(theta))
    cos_delta = float(np.sqrt(max(0.0, 1.0 - sin_delta * sin_delta)))
    omega = 2.0 * np.pi * (float(hour_frac) - 0.5)
    sx = -cos_delta * float(np.sin(omega))
    sy = cos_delta * float(np.cos(omega))
    sz = sin_delta
    norm = float(np.sqrt(sx * sx + sy * sy + sz * sz)) or 1.0
    return (sx / norm, sy / norm, sz / norm)


def instantaneous_insolation(
    lat_rad,
    hour_frac: float,
    season_phase: float,
    tilt_deg: float,
    lon_rad=None,
) -> np.ndarray:
    """Instantaneous solar insolation factor relative to global mean S(1-A)/4.

    Source: Duffie & Beckman (2013), Ch. 1.6 (solar zenith angle):
        cos(theta_z) = sin(lat)*sin(delta) + cos(lat)*cos(delta)*cos(omega)
    where delta = arcsin(sin(tilt)*sin(2*pi*season_phase)) and
    omega = 2*pi*(hour_frac - 0.5) (+ lon_rad if provided).
    Because the global area-mean of max(0, cos(theta_z)) on a sphere is 1/4,
    q_inst = 4 * max(0, cos(theta_z)) preserves the global mean flux S(1-A)/4
    while being strictly 0.0 during local night (cos(theta_z) <= 0).
    """
    lat = np.asarray(lat_rad, dtype=np.float64)
    tilt = float(np.radians(tilt_deg))
    theta = 2.0 * np.pi * float(season_phase)
    sin_delta = float(np.sin(tilt) * np.sin(theta))
    cos_delta = float(np.sqrt(max(0.0, 1.0 - sin_delta * sin_delta)))
    omega = 2.0 * np.pi * (float(hour_frac) - 0.5)
    if lon_rad is not None:
        omega = omega + np.asarray(lon_rad, dtype=np.float64)
    cos_z = np.sin(lat) * sin_delta + np.cos(lat) * cos_delta * np.cos(omega)
    return (4.0 * np.maximum(0.0, cos_z)).astype(np.float64)


def insolation_field(h: int, w: int, tilt_deg: float):
    """Annual-mean insolation factor q(lat), area-mean normalised to 1.

    raw(lat) = 1 - 0.62 sin^2(lat), slightly sharpened by tilt; the poles
    receive less annual-mean flux, the equator more (monotonic in |lat|).
    Normalisation is numeric so the global absorbed flux stays S(1-A)/4.
    """
    lat = np.linspace(-np.pi / 2, np.pi / 2, h, dtype=np.float64)[:, None]
    tilt = float(np.radians(tilt_deg))
    raw = 1.0 - (0.62 + 0.10 * np.sin(tilt)) * np.sin(lat) ** 2
    raw = np.maximum(raw, 0.15)
    q = np.broadcast_to(raw, (h, w)).copy()
    weights = np.cos(lat)  # area weight of each latitude row
    wmean = float(np.sum(q * weights) / (np.sum(weights) * w))
    q /= wmean
    return q, np.broadcast_to(lat, (h, w)).copy()


def temperature_field_K(q, elevation, params, sea_level=0.35):
    """Radiative-balance temperature: local effective temperature from the
    latitude insolation factor plus uniform greenhouse warming, minus
    lapse-rate cooling above sea level.

    T(lat) = ((S (1-A) q(lat)) / (4 sigma))^1/4 + G - lapse * h(elev).
    """
    s = float(params["stellar_flux_W_m2"])
    a = float(params["albedo"])
    g = float(params["greenhouse_K"])
    lapse = float(params["lapse_K_per_km"])
    relief_km = float(params["relief_m"]) / 1000.0
    teff = ((s * (1.0 - a) * q) / (4.0 * SIGMA)) ** 0.25
    land_h = np.clip((elevation - sea_level) / max(1e-6, 1.0 - sea_level), 0.0, 1.0)
    return (teff + g - lapse * relief_km * land_h).astype(np.float64)


def choose_solvent(T_K, allowed_symbols=None):
    """Pick the formable solvent liquid over the largest area.

    A solvent is formable when all its constituent elements are in the real
    element set. Liquid area = fraction of cells with mp <= T <= bp.
    Deterministic: table order breaks ties.
    """
    syms = set(allowed_symbols) if allowed_symbols is not None else set(real_symbols())
    best, best_area = None, -1.0
    scored = []
    for solv in load_solvents():
        formable = all(e in syms for e in solv["elements"])
        if formable:
            area = float(np.mean((T_K >= solv["mp_K"]) & (T_K <= solv["bp_K"])))
        else:
            area = 0.0
        scored.append((solv, formable, area))
        if formable and area > best_area:
            best, best_area = solv, area
    if best is None:  # no formable solvent: fall back to widest-range entry
        best = max(load_solvents(), key=lambda s: s["bp_K"] - s["mp_K"])
        best_area = 0.0
    return {"solvent": best, "liquid_area": float(best_area),
            "candidates": [{"name": s["name"], "formable": f, "liquid_area": a}
                           for s, f, a in scored]}


def choose_life_basis(mean_T_K):
    """Score real elements as the chemical basis of life.

    Only properties from real_elements.json are used:
    - valence >= 3 required (need 3D covalent networks);
    - catenation: self single-bond enthalpy E_XX relative to RT at the
      planet's mean temperature (strong self-bonds carry information);
    - bond diversity: number of distinct (partner, order) pairs in the table
      (versatile chemistry with H/O/N and others).

    score = valence + (E_self / RT_mean) / 25 + n_pairs / 4.
    Expected winner with the real table: C.
    """
    data = load_real_elements()
    rt_ref = float(data["RT_kJ_per_mol"])
    rt_mean = rt_ref * float(mean_T_K) / T_REF_K
    bonds = data["bonds_kJ_per_mol"]
    by_elem = {}
    for key, val in bonds.items():
        pair, order = key.rsplit(" ", 1)
        sa, sb = pair.split("-")
        by_elem.setdefault(sa, []).append((sb, int(order), float(val)))
        if sb != sa:
            by_elem.setdefault(sb, []).append((sa, int(order), float(val)))
        else:
            by_elem.setdefault(sb, []).append((sa, int(order), float(val)))
    # distinct (partner, order) pairs per element
    pairs = {s: {(p, o) for p, o, _ in lst} for s, lst in by_elem.items()}
    self_e = {}
    for s, lst in by_elem.items():
        own = [v for p, o, v in lst if p == s and o == 1]
        self_e[s] = max(own) if own else 0.0
    scores, why = {}, {}
    for e in data["elements"]:
        s, v = e["symbol"], int(e["valence"])
        if v < 3:
            scores[s] = 0.0
            why[s] = "excluded: valence %d < 3" % v
            continue
        n = len(pairs.get(s, ()))
        catenation = self_e.get(s, 0.0) / rt_mean
        score = v + catenation / 25.0 + n / 4.0
        scores[s] = float(score)
        why[s] = ("valence %d, self-bond %.0f kJ/mol (%.1f RT at mean T), "
                  "%d bond pairs" % (v, self_e.get(s, 0.0), catenation, n))
    # Deterministic and neutral: exact ties broken by symbol order, never toward a favoured element.
    top = max(scores.values())
    winner = sorted(s for s, sc in scores.items() if sc == top)[0]
    return {"element": winner, "scores": scores, "reasons": why,
            "RT_mean_kJ_per_mol": float(rt_mean), "self_bond_kJ_per_mol": dict(self_e)}


def kinetics_ea_kJ_per_mol(life_element):
    """Kinetic barrier for primary productivity, derived from the life
    basis bond data: one eighth of the winner's self single-bond enthalpy
    (residual barrier after enzymatic catalysis, which lowers uncatalysed
    barriers by roughly an order of magnitude). Normalised to 1 at T=1."""
    data = load_real_elements()
    bonds = data["bonds_kJ_per_mol"]
    key = "%s-%s 1" % tuple(sorted((life_element, life_element)))
    e_self = float(bonds[key]) if key in bonds else 0.0
    return e_self / 8.0


def arrhenius_factor(T_sim, Ea_kJ_per_mol):
    """exp(-Ea/(R T)) normalised to 1 at T_sim=1 (298.15 K)."""
    rt_ref = float(load_real_elements()["RT_kJ_per_mol"])
    t = np.maximum(np.asarray(T_sim, dtype=np.float64), 1e-6)
    return np.exp(-float(Ea_kJ_per_mol) / (rt_ref * t)
                  + float(Ea_kJ_per_mol) / rt_ref).astype(np.float64)


def label_zones(zone, water=None):
    """Nearest Earth reference point in weighted zone space (display only).

    Water surfaces are a liquid/frozen phase label: liquid surface -> ocean,
    frozen surface -> ice (nearest of those two references). Land cells use
    the nearest of all references.
    """
    d = zone.astype(np.float64)
    diff = d[..., None, :] - ZONE_REF[None, None, :, :]
    dist = np.sum((diff ** 2) * ZONE_WEIGHTS[None, None, :], axis=-1)
    if water is None:
        return np.argmin(dist, axis=-1).astype(np.int8)
    water = np.asarray(water, dtype=bool)
    lab = np.argmin(dist, axis=-1).astype(np.int8)
    ocean_d = dist[..., 0]
    ice_d = dist[..., 1]
    lab[water] = np.where(ocean_d[water] <= ice_d[water], 0, 1).astype(np.int8)
    return lab


def derive_atmosphere(params: dict, mean_T_K: float, solvent_info: dict, allowed_symbols=None) -> dict:
    """Derive atmospheric pressure, Rayleigh optical depth, and species partial pressures
    consistent with greenhouse_K, gravity_m_s2, solvent, and available elements.

    Source: Gray-atmosphere radiative-convective relation T_surf = T_eq * (1 + 3/4 tau_IR)^(1/4),
    Hartmann (1994) Global Physical Climatology; Rayleigh column optical depth scales with P/g.
    """
    syms = set(allowed_symbols) if allowed_symbols is not None else set(real_symbols())
    s_flux = float(params["stellar_flux_W_m2"])
    alb = float(params["albedo"])
    g_warm = float(params["greenhouse_K"])
    grav = float(params.get("gravity_m_s2", 9.80665))
    t_eq = ((s_flux * (1.0 - alb)) / (4.0 * SIGMA)) ** 0.25
    tau_ir = max(0.05, (4.0 / 3.0) * (((t_eq + g_warm) / max(1.0, t_eq)) ** 4 - 1.0))
    # Earth tau_IR ~ 0.95 at 101325 Pa, g = 9.80665 m/s^2
    pressure_pa = P_ATM_PA * max(0.2, tau_ir / 0.95) * ((grav / 9.80665) ** 0.5)
    # Rayleigh optical depth at 550 nm scales with atmospheric column mass (P / g)
    tau_550 = 0.097 * (pressure_pa / P_ATM_PA) * (9.80665 / max(0.1, grav))

    solv_name = solvent_info.get("solvent", {}).get("name", "H2O")
    liq_area = float(solvent_info.get("liquid_area", 0.5))
    species: dict[str, float] = {}
    # Greenhouse & oxidant fractions consistent with tau_IR and element set
    co2_frac = min(0.25, 0.005 * (tau_ir / 0.95) ** 2) if {"C", "O"} <= syms else 0.0
    solv_frac = min(0.05, 0.025 * max(0.1, liq_area))
    ox_frac = 0.20 if "O" in syms else (0.08 if {"C", "H"} <= syms else 0.0)
    rem_frac = max(0.0, 1.0 - co2_frac - solv_frac - ox_frac)

    if "N" in syms:
        species["N2"] = pressure_pa * rem_frac
    elif "C" in syms and "H" in syms:
        species["CH4"] = pressure_pa * rem_frac
    if co2_frac > 0.0:
        species["CO2"] = pressure_pa * co2_frac
    if ox_frac > 0.0:
        ox_name = "O2" if "O" in syms else "CH4"
        species[ox_name] = species.get(ox_name, 0.0) + pressure_pa * ox_frac
    if solv_frac > 0.0:
        species[solv_name] = species.get(solv_name, 0.0) + pressure_pa * solv_frac

    return {
        "pressure_Pa": float(pressure_pa),
        "tau_IR": float(tau_ir),
        "tau_550": float(tau_550),
        "species_Pa": {k: float(v) for k, v in species.items()},
        "mean_T_K": float(mean_T_K),
    }


def planet_summary(info):
    """One-line planet summary for the UI."""
    return ("Planet: %d K mean, solvent %s, life on %s"
            % (round(float(info["mean_T_K"])),
               info["solvent"]["solvent"]["name"],
               info["life"]["element"]))


def generate(seed, width, height, elevation, water, river, coast=None, *, solvent_name=None):
    """Build all planet fields for a terrain (deterministic from seed)."""
    elevation = np.asarray(elevation, dtype=np.float64)
    water = np.asarray(water, dtype=bool)
    river = np.asarray(river, dtype=np.float64)
    params = draw_params(int(seed))
    q, _lat = insolation_field(height, width, params["tilt_deg"])
    T_K = temperature_field_K(q, elevation, params)
    T_sim = T_K / T_REF_K
    solv = choose_solvent(T_K)
    if solvent_name is not None:
        # A reservoir with measured aqueous concentrations must actually be
        # water. Presence in the element alphabet alone is not a bulk supply.
        candidates = [s for s in load_solvents() if s['name'] == solvent_name]
        if len(candidates) != 1:
            raise ValueError('unknown reservoir solvent: ' + str(solvent_name))
        solvent = candidates[0]
        solv = dict(solv, solvent=solvent, liquid_area=float(np.mean(
            (T_K >= solvent['mp_K']) & (T_K <= solvent['bp_K']))))
    mp, bp = solv["solvent"]["mp_K"], solv["solvent"]["bp_K"]
    liquid_mask = (T_K >= mp) & (T_K <= bp)
    land_h = np.clip((elevation - 0.35) / 0.65, 0.0, 1.0)
    drain = np.clip(river * 2.5, 0.0, 1.0)
    lowland = 1.0 - land_h
    avail_land = np.clip(0.30 + 0.55 * drain + 0.15 * lowland, 0.0, 1.0)
    if coast is not None:
        avail_land = np.clip(avail_land + 0.10 * np.asarray(coast, dtype=np.float64), 0.0, 1.0)
    liquid = np.where(water, liquid_mask.astype(np.float64),
                      np.where(liquid_mask, avail_land, 0.0))
    mean_T = float(np.mean(T_K))
    t_min_k = float(np.min(T_K))
    t_max_k = float(np.max(T_K))
    life = choose_life_basis(mean_T)
    ea = kinetics_ea_kJ_per_mol(life["element"])
    zone = np.stack([T_sim, liquid, q, np.clip(elevation, 0.0, 1.0)], axis=-1)
    label = label_zones(zone, water)
    star = {
        "T_eff_K": float(params["star_T_eff_K"]),
        "mass_kg": float(params["star_mass_kg"]),
        "radius_m": float(params["star_radius_m"]),
        "luminosity_W": float(params["star_luminosity_W"]),
        "orbit_m": float(params["orbit_m"]),
    }
    atmosphere = derive_atmosphere(params, mean_T, solv)
    info = {"params": params, "param_docs": dict(PARAM_DOCS),
            "T_K": T_K.astype(np.float32), "T_sim": T_sim.astype(np.float32),
            "insol": q.astype(np.float32), "liquid": liquid.astype(np.float32),
            "zone": zone.astype(np.float32), "label": label,
            "label_names": list(ZONE_LABELS),
            "solvent": solv, "life": life,
            "star": star, "atmosphere": atmosphere,
            "Ea_kJ_per_mol": float(ea),
            "T_min_K": t_min_k, "mean_T_K": mean_T, "T_max_K": t_max_k,
            "T_range": [t_min_k, t_max_k],
            "RT_ref_kJ_per_mol": float(load_real_elements()["RT_kJ_per_mol"]),
            "T_ref_K": T_REF_K}
    info["summary"] = planet_summary(info)
    return info
