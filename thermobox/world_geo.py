"""Geography world layer for Thermobox.

Procedural planetary terrain drives cell capacity, roughness, mineral richness,
passability, and movement cost.
"""
from __future__ import annotations

import numpy as np

from thermobox.layers import Layer
from thermobox.terrain import generate_planet, movement_base_cost, planet_for
from thermobox import planet_gen
import json as _json
import re as _re
from pathlib import Path as _Path


# Canonical element order of the reservoir tables (real_elements.json order).
RESERVOIR_ORDER = ["H", "C", "N", "O", "F", "Si", "P", "S", "Cl"]

_reservoirs_cache = None


def load_surface_reservoirs():
    """World-data tables for the three surface reservoirs (cached)."""
    global _reservoirs_cache
    if _reservoirs_cache is None:
        path = _Path(__file__).resolve().parent / "data" / "surface_reservoirs.json"
        with open(path, encoding="utf-8") as f:
            _reservoirs_cache = _json.load(f)
    return _reservoirs_cache


def load_world_scale():
    """SI world data; no seed-dependent or per-element abundance calibration."""
    return _json.loads((_Path(__file__).resolve().parent / "data" /
                        "world_scale.json").read_text(encoding="utf-8"))


def parcel_moles():
    masses = {e["symbol"]: float(e["mass"])
              for e in planet_gen.load_real_elements()["elements"]}
    return load_world_scale()["organism"]["birth_element_kg"]["C"] * 1000 / masses["C"]


def physical_reservoir_moles(terrain, planet):
    """Finite atom inventories in mol/cell, each column in SI before conversion.

    Regolith includes its carbonate carbon; liquid includes measured DIC and
    dissolved nitrogen; the complete atmosphere includes N2 and CO2. A stock
    is not a flow: do not multiply it by Arrhenius kinetics or precipitation.
    Chemical speciation inside the elemental compartment is unresolved (B1).
    """
    data, scale = load_surface_reservoirs(), load_world_scale()
    order = data["order"]
    masses = {e["symbol"]: float(e["mass"])
              for e in planet_gen.load_real_elements()["elements"]}
    atomic_kg = np.array([masses[s] / 1000 for s in order])
    area = scale["cell_edge_m"] ** 2
    water = np.asarray(terrain["water"], dtype=bool)
    liquid = np.asarray(terrain["liquid"], dtype=np.float64)
    land_h = np.clip((terrain["elevation"].astype(np.float64) - .35) / .65, 0, 1)
    # Existing geology supplies composition, never an amount multiplier.
    dy, dx = np.zeros(water.shape), np.zeros(water.shape)
    dy[:-1] = np.diff(terrain["elevation"].astype(np.float64), axis=0)
    dx[:, :-1] = np.diff(terrain["elevation"].astype(np.float64), axis=1)
    slope = np.clip(np.hypot(dx, dy) * data["process"]["slope_gain"], 0, 1)
    mafic = np.clip(.9 * land_h + .6 * slope - .25, 0, 1)
    ends = data["rock_endmembers"]
    felsic = np.array([ends["felsic"][s] for s in order])
    basalt = np.array([ends["mafic"][s] for s in order])
    rock = ((1 - mafic[..., None]) * felsic + mafic[..., None] * basalt)
    rock *= area * scale["regolith_depth_m"] * scale["regolith_bulk_density_kg_m3"] / atomic_kg
    rock[water] = 0
    formula = _parse_formula(planet["solvent"]["solvent"].get("formula", "H2O"))
    solvent_kg_mol = sum(masses[s] * n for s, n in formula.items()) / 1000
    own_atoms = np.array([formula.get(s, 0) / solvent_kg_mol for s in order])
    sea = np.array([data["seawater_dissolved_mol_per_kg_water"].get(s, 0) for s in order])
    river = np.array([data["river_dissolved_mol_per_kg_water"].get(s, 0) for s in order])
    porosity = 1 - scale["regolith_bulk_density_kg_m3"] / scale["mineral_particle_density_kg_m3"]
    depth = np.where(water, scale["ocean_mixed_depth_m"], scale["regolith_depth_m"] * porosity)
    solvent = (area * depth * scale["water_density_kg_m3"] * liquid)[..., None]
    solvent = solvent * (own_atoms + np.where(water[..., None], sea, river))
    atm = data["atmosphere"]
    # Declared reference atmosphere. Greenhouse temperature is not a partial
    # pressure: do not infer CO2 abundance linearly from greenhouse_K.
    co2 = atm["co2_base_mole_frac"]
    air = np.zeros(len(order))
    air[order.index("N")] = 2 * atm["N2"]
    air[order.index("O")] = 2 * atm["O2"] + 2 * co2 + atm["h2o_vapor_mole_frac"]
    air[order.index("C")] = co2
    air[order.index("H")] = 2 * atm["h2o_vapor_mole_frac"]
    pressure = np.exp(-land_h * planet["params"]["relief_m"] / (1000 * data["process"]["scale_height_km"]))
    air = (area * atm["air_mol_per_m2"] * pressure)[..., None] * air
    return rock + solvent + air


def _parse_formula(formula):
    """Molecule formula (e.g. 'H2O') -> {symbol: count}."""
    out = {}
    for sym, num in _re.findall(r"([A-Z][a-z]?)(\d*)", str(formula)):
        out[sym] = out.get(sym, 0) + (int(num) if num else 1)
    return out


def surface_reservoir_moles(terrain, planet):
    """Per-cell accessible reservoir, moles per cell-equivalent, (h, w, 9).

    Canonical column order is RESERVOIR_ORDER. Sum of three sources:
    rock/regolith (end-member mixing from terrain geology x weathering
    exposure), solvent (own atoms + dissolved ions/gases, gated by liquid
    availability), atmosphere (column x surface pressure).
    """
    data = load_surface_reservoirs()
    order = list(data["order"])
    masses = {e["symbol"]: float(e["mass"])
              for e in planet_gen.load_real_elements()["elements"]}
    m = np.array([masses[s] for s in order], dtype=np.float64)

    h, w = terrain["elevation"].shape
    elev = terrain["elevation"].astype(np.float64)
    water = terrain["water"].astype(bool)
    river = terrain["river"].astype(np.float64)
    liquid = terrain["liquid"].astype(np.float64)
    land = ~water
    proc = data["process"]

    # Geology: mafic (fresh, uplifted) vs felsic (weathered lowland) mixing
    # from elevation + slope; weathering exposure from slope + rivers.
    land_h = np.clip((elev - 0.35) / 0.65, 0.0, 1.0)
    dy = np.zeros((h, w), dtype=np.float64)
    dx = np.zeros((h, w), dtype=np.float64)
    dy[:-1, :] = np.abs(elev[1:, :] - elev[:-1, :])
    dx[:, :-1] = np.abs(elev[:, 1:] - elev[:, :-1])
    slope = np.sqrt(dy * dy + dx * dx)
    slope_norm = np.clip(slope * float(proc["slope_gain"]), 0.0, 1.0)
    mafic = np.clip(0.9 * land_h + 0.6 * slope_norm - 0.25, 0.0, 1.0)
    exposure = 0.5 + slope_norm + np.clip(river, 0.0, 1.0)

    def rock_moles(key):
        frac = data["rock_endmembers"][key]
        return np.array([float(frac[s]) / m[i] for i, s in enumerate(order)],
                        dtype=np.float64)

    mafic_mol = rock_moles("mafic")
    felsic_mol = rock_moles("felsic")
    rock_per_kg = ((1.0 - mafic)[..., None] * felsic_mol[None, None, :]
                   + mafic[..., None] * mafic_mol[None, None, :])
    # Chemical weathering releases rock ions only through liquid solvent,
    # with temperature kinetics (Arrhenius, normalised to mean 1 on land;
    # cf. Dessert et al. 2003 basalt weathering vs runoff and temperature).
    # Physical simulation temperature comes from the NEW temperature_K key
    # (kelvin); the legacy terrain["temperature"] field is [0, 1].
    t_k = terrain.get("temperature_K", terrain.get("temp_K", None))
    if t_k is None:
        t_k = np.asarray(terrain["temperature"], dtype=np.float64) * 298.15
    t_sim = np.maximum(np.asarray(t_k, dtype=np.float64) / 298.15, 1e-6)
    rt_ref = float(planet["RT_ref_kJ_per_mol"])
    ea = float(planet["Ea_kJ_per_mol"])
    kin = np.exp(-ea / (rt_ref * t_sim) + ea / rt_ref)
    kin_mean = float(np.mean(kin[land])) if np.any(land) else 1.0
    wgate = (liquid * kin / max(kin_mean, 1e-300))[..., None]
    rock_access = (float(proc["rock_access_kg_per_cell"]) * exposure[..., None]
                   * wgate * rock_per_kg)
    rock_access[~land] = 0.0

    # Solvent: the solvent's own atoms plus dissolved load. Land soil water
    # is dilute drainage (world-average river composition); only ocean cells
    # carry the concentrated seawater load (evapoconcentration over geologic
    # time). Both are gated by liquid availability.
    solv = planet["solvent"]["solvent"]
    counts = _parse_formula(solv.get("formula", solv["name"]))
    mol_mass_kg = sum(counts.get(s, 0) * masses[s] for s in counts) / 1000.0
    self_per_kg = np.array([counts.get(s, 0) / mol_mass_kg for s in order],
                           dtype=np.float64)
    sea = np.array([float(data["seawater_dissolved_mol_per_kg_water"].get(s, 0.0))
                    for s in order], dtype=np.float64)
    riv = np.array([float(data["river_dissolved_mol_per_kg_water"].get(s, 0.0))
                    for s in order], dtype=np.float64)
    dissolved = np.where(water[..., None], sea[None, None, :], riv[None, None, :])
    water_kg = np.where(water, float(proc["ocean_exchange_kg_per_cell"]),
                        float(proc["land_water_throughflow_kg_per_cell"]))
    solv_access = (water_kg[..., None] * liquid[..., None]
                   * (self_per_kg[None, None, :] + dissolved))

    # Atmosphere: well-mixed column (N2/O2/CO2/H2O vapour), CO2 partial
    # pressure rising with the planet's greenhouse forcing; per-cell amount
    # follows surface pressure (scale-height falloff with elevation).
    atm = data["atmosphere"]
    co2 = float(atm["co2_base_mole_frac"]) * (
        float(planet["params"]["greenhouse_K"]) / 33.0)
    col = float(atm["air_mol_per_m2"])
    atm_vec = np.zeros(9, dtype=np.float64)
    iH, iC, iN, iO = (order.index("H"), order.index("C"),
                      order.index("N"), order.index("O"))
    atm_vec[iN] = 2.0 * float(atm["N2"]) * col
    atm_vec[iO] = (2.0 * float(atm["O2"]) + 2.0 * co2
                   + float(atm["h2o_vapor_mole_frac"])) * col
    atm_vec[iC] = co2 * col
    atm_vec[iH] = 2.0 * float(atm["h2o_vapor_mole_frac"]) * col
    relief_km = float(planet["params"]["relief_m"]) / 1000.0
    pressure = np.where(water, 1.0,
                        np.exp(-land_h * relief_km
                               / float(proc["scale_height_km"])))
    atm_access = (float(atm["access_frac"]) * pressure[..., None]
                  * atm_vec[None, None, :])

    return rock_access + solv_access + atm_access


def _copy_terrain_value(v):
    if isinstance(v, np.ndarray):
        return v.copy()
    if isinstance(v, dict):
        return {k: _copy_terrain_value(x) for k, x in v.items()}
    if isinstance(v, list):
        return [_copy_terrain_value(x) for x in v]
    return v


def _restore_terrain_value(v):
    if isinstance(v, np.ndarray):
        return np.array(v, copy=True)
    if isinstance(v, dict):
        # Planet-info style nested dict: restore arrays leaf-wise so a
        # saved dict never becomes a 0-d object array.
        out = {}
        for k, x in v.items():
            if isinstance(x, np.ndarray):
                out[k] = np.array(x, copy=True)
            elif isinstance(x, dict):
                out[k] = _restore_terrain_value(x)
            elif isinstance(x, list):
                out[k] = [_restore_terrain_value(e) if isinstance(e, (dict, list))
                          else (np.array(e, copy=True) if isinstance(e, np.ndarray) else e)
                          for e in x]
            else:
                out[k] = x
        return out
    if isinstance(v, (str, bytes)):
        return v
    return np.array(v, copy=True)


class GeographyLayer(Layer):
    """World layer providing planetary terrain, hydrology, biomes, and geology."""

    name = "geography"

    def __init__(self, sim):
        super().__init__(sim)
        self.terrain: dict[str, np.ndarray] = {}
        self.planet: dict = {}
        self._deep_water: np.ndarray | None = None
        self._has_land_neighbor: np.ndarray | None = None

    def _precompute(self):
        """Compute deep water mask and land adjacency for fast lookup."""
        if not self.terrain or "water" not in self.terrain:
            self._deep_water = None
            self._has_land_neighbor = None
            return

        water = self.terrain["water"]
        h, w = water.shape
        has_land = np.zeros((h, w), dtype=bool)
        has_land[1:, :] |= ~water[:-1, :]
        has_land[:-1, :] |= ~water[1:, :]
        has_land[:, 1:] |= ~water[:, :-1]
        has_land[:, :-1] |= ~water[:, 1:]

        self._has_land_neighbor = has_land
        self._deep_water = water & (~has_land)

    def on_init(self):
        """Generate terrain, set capacity from surface reservoirs, place agents on land."""
        cfg = self.sim.cfg
        self.terrain = generate_planet(
            width=cfg.width,
            height=cfg.height,
            n_elements=cfg.n_elements,
            rng=cfg.seed + 1000,
        )
        self._precompute()

        h, w = cfg.height, cfg.width
        n_cells = h * w
        n_elements = cfg.n_elements

        water = self.terrain["water"]
        insol = self.terrain["insol"]
        liquid = self.terrain["liquid"]
        mineral = self.terrain["mineral"]
        # Physical planet via the separate function (same seed convention as
        # the terrain: cfg.seed + 1000), kept as a layer attribute so the
        # terrain dict stays all-arrays per the documented contract.
        planet = planet_for(
            cfg.seed + 1000, cfg.width, cfg.height,
            self.terrain["elevation"], self.terrain["water"],
            self.terrain["river"], self.terrain["coast"],
        )
        if getattr(cfg, 'body_model', 'off') == 'chnops_v1':
            planet = planet_gen.generate(cfg.seed + 1000, cfg.width, cfg.height,
                self.terrain['elevation'], self.terrain['water'],
                self.terrain['river'], self.terrain['coast'],
                solvent_name=load_world_scale()['reservoir_solvent'])
            for field, key in (('liquid', 'liquid'), ('zone', 'zone'),
                               ('zone_label', 'label'), ('biome', 'label')):
                self.terrain[field] = planet[key].copy()
            liquid = self.terrain['liquid']
        self.planet = planet

        # 1. Continuous primary-productivity potential (no lookup tables):
        # insolation x liquid-solvent availability x temperature kinetics.
        # Kinetics is the Arrhenius factor exp(-Ea/(R T)) with Ea derived
        # from the life-basis bond data (planet_gen), normalised to 1 at
        # T=1 (298.15 K). Habitability is productivity normalised so the
        # mean multiplier over productive land is 1 (keeps the total food
        # flux scale of the baseline world; contrast is preserved).
        # T_sim comes from the NEW temperature_K key (kelvin / 298.15).
        t_k = self.terrain["temperature_K"].astype(np.float64)
        t_sim = np.maximum(t_k / 298.15, 1e-6)
        rt_ref = float(planet["RT_ref_kJ_per_mol"])
        ea = float(planet["Ea_kJ_per_mol"])
        kin = np.exp(-ea / (rt_ref * t_sim) + ea / rt_ref)
        prod = (insol.astype(np.float64) * liquid.astype(np.float64)
                * kin).astype(np.float32)
        land = ~water
        productive = prod[land & (prod > 0)]
        norm = float(np.mean(productive)) if productive.size else 1.0
        habitability = (prod / max(norm, 1e-6)).astype(np.float32)
        habitability[water] = 0.0

        hab_flat = habitability.ravel()
        land_mask = ~water.ravel()

        old_cap = self.sim.eco.cap.copy()
        old_stock = self.sim.eco.stock.copy()

        symbols = getattr(self.sim.chem, "element_symbols", None)
        real_mode = (symbols is not None and n_elements == len(RESERVOIR_ORDER)
                     and set(symbols) == set(RESERVOIR_ORDER))
        physical = real_mode and getattr(cfg, "body_model", "off") == "chnops_v1"
        if physical:
            # Exactly one conversion, shared with birth bodies and chemistry.
            scale = load_world_scale()
            res = physical_reservoir_moles(self.terrain, planet)
            to_chem = [RESERVOIR_ORDER.index(s) for s in symbols]
            self.sim.eco.cap = np.ascontiguousarray(
                res.reshape(n_cells, -1)[:, to_chem] / parcel_moles(), dtype=np.float64)
            self.sim.eco.stock = self.sim.eco.cap.copy()
            # No unbudgeted biomass from the old random cap field. The first
            # formation step must assemble food from this finite inventory.
            self.sim.eco.bio = np.zeros_like(self.sim.eco.bio, dtype=np.float64)
            self.sim.eco.waste_qty = self.sim.eco.waste_qty.astype(np.float64)
            # There is no external mineral grant. Released body/waste atoms are
            # recycled; the finite root-zone/air/liquid inventory can deplete.
            self.sim.eco.regrowth_rate = self.sim.eco.seed_rate = 0.0
            self.sim.eco.physical_units = True
            self.sim.eco.cell_edge_m = scale["cell_edge_m"]
            self.sim.eco.tick_seconds = 86400 / cfg.ticks_per_day
            # Explicit 2-D diffusion stencil: four faces, D dt / dx^2 each.
            self.sim.eco.diffusion_rate = 4 * scale['aqueous_diffusion_m2_s'] * self.sim.eco.tick_seconds / scale['cell_edge_m'] ** 2
            self.sim.eco.parcel_moles = parcel_moles()
            self.sim.eco.reaction_event_parcels = 1 / (scale['avogadro_per_mol'] * parcel_moles())
            # E engine = kJ / (RT_ref * mol_per_parcel). Latitude factor is
            # already a geometric S/4 field in planet_gen, not a gameplay fit.
            energy_kJ = parcel_moles() * float(planet["RT_ref_kJ_per_mol"])
            self.sim.eco.sunlight = (planet["params"]["stellar_flux_W_m2"] *
                (1 - planet["params"]["albedo"]) / 4 * scale["cell_edge_m"] ** 2 *
                self.sim.eco.tick_seconds / (1000 * energy_kJ))
            self.sim.eco.solar_factor = insol.astype(np.float64).ravel()
        elif real_mode:
            # 2. Accessible element reservoir = rock + solvent + atmosphere
            # (surface_reservoir_moles, canonical order). ONE global scale
            # factor for all elements (owner's consistency rule): the true
            # relative abundances from rock + solvent + air are preserved,
            # and the planet-wide total accessible moles stays the same
            # order as before (land-mean total 9 * baseline per cell).
            # Ocean cells use the same scale (no per-element or per-domain
            # calibration); agents still live on land.
            data = load_surface_reservoirs()
            res = surface_reservoir_moles(self.terrain, planet)  # (h, w, 9)
            res_flat = res.reshape(n_cells, len(RESERVOIR_ORDER))
            order = list(data["order"])
            base = float(data["calibration"]["baseline_mean_cap_per_element"])
            n_land = int(land_mask.sum())
            if n_land > 0:
                total_land = float(res_flat[land_mask].sum())
            else:
                total_land = float(res_flat.sum())
                n_land = n_cells
            target_land = 9.0 * base * n_land
            scale = target_land / total_land if total_land > 0 else 1.0
            cap_canon = (res_flat * scale).astype(np.float64)
            # Map canonical order onto this chemistry's element indices.
            to_chem = [order.index(s) for s in symbols]
            self.sim.eco.cap = np.ascontiguousarray(
                cap_canon[:, to_chem], dtype=np.float32)
            self.sim.eco.stock = (0.7 * self.sim.eco.cap).astype(np.float32)
        else:
            # 2. Scale sim.eco.cap in place by habitability
            self.sim.eco.cap *= hab_flat[:, None]

            # 3. Add mineral richness into element caps so rare elements concentrate in ore regions
            minerals_flat = mineral.reshape(n_cells, n_elements)
            self.sim.eco.cap[land_mask] += (minerals_flat[land_mask] * 20.0).astype(np.float32)

            # Enforce ocean cells have cap strictly 0
            self.sim.eco.cap[~land_mask] = 0.0

            # 4. Keep stock <= cap, stock proportional, no negative
            cap_ratio = np.divide(
                self.sim.eco.cap,
                np.maximum(old_cap, 1e-8),
                out=np.zeros_like(self.sim.eco.cap),
                where=old_cap > 0,
            )
            new_stock = old_stock * cap_ratio
            new_stock = np.clip(new_stock, 0.0, self.sim.eco.cap)
            new_stock[~land_mask] = 0.0
            self.sim.eco.stock[:] = new_stock

        # 5. Mass accounting: adjust sim.eco's influx bookkeeping so ledger mass drift < 1e-3
        delta_stock = self.sim.eco.stock.astype(np.float64) - old_stock.astype(np.float64)
        delta_mass = float(np.sum(delta_stock * self.sim.chem.elem_mass))
        self.sim.eco.influx_total += delta_mass

        # 6. Move agents standing on water cells to nearest land cell
        a = self.sim.a
        alive_mask = a["alive"]
        if np.any(alive_mask):
            agent_x = a["x"][alive_mask]
            agent_y = a["y"][alive_mask]
            on_water = water[agent_y, agent_x]
            if np.any(on_water):
                water_indices = np.flatnonzero(alive_mask)[on_water]
                land_y, land_x = np.nonzero(~water)
                if len(land_y) > 0:
                    wx = a["x"][water_indices][:, None]
                    wy = a["y"][water_indices][:, None]
                    dx = land_x[None, :] - wx
                    dy = land_y[None, :] - wy
                    dist_sq = dx * dx + dy * dy
                    nearest_idx = np.argmin(dist_sq, axis=1)
                    a["x"][water_indices] = land_x[nearest_idx].astype(a["x"].dtype)
                    a["y"][water_indices] = land_y[nearest_idx].astype(a["y"].dtype)

    def passable(self, x, y):
        """bool array: may an agent stand at cell (x,y)? False on deep water."""
        x_arr = np.atleast_1d(np.asarray(x, dtype=np.int32))
        y_arr = np.atleast_1d(np.asarray(y, dtype=np.int32))
        h, w = self.terrain["elevation"].shape
        in_bounds = (x_arr >= 0) & (x_arr < w) & (y_arr >= 0) & (y_arr < h)
        res = np.zeros(len(x_arr), dtype=bool)
        if self._deep_water is not None:
            res[in_bounds] = ~self._deep_water[y_arr[in_bounds], x_arr[in_bounds]]
        else:
            res[in_bounds] = True
        return res

    def move_cost_multiplier(self, idx, x0, y0, x1, y1, load):
        """Multiplier on the energy cost of moving idx from (x0,y0) to (x1,y1) carrying load."""
        n = len(idx)
        if n == 0:
            return np.empty(0, dtype=np.float32)

        x0_arr = np.broadcast_to(np.atleast_1d(x0).astype(np.int32), (n,))
        y0_arr = np.broadcast_to(np.atleast_1d(y0).astype(np.int32), (n,))
        x1_arr = np.broadcast_to(np.atleast_1d(x1).astype(np.int32), (n,))
        y1_arr = np.broadcast_to(np.atleast_1d(y1).astype(np.int32), (n,))
        load_arr = np.broadcast_to(np.atleast_1d(load).astype(np.float32), (n,))

        costs = np.empty(n, dtype=np.float32)
        river = self.terrain["river"]
        coast = self.terrain["coast"]
        roughness = self.terrain["roughness"]

        for i in range(n):
            c = movement_base_cost(
                self.terrain,
                int(x0_arr[i]),
                int(y0_arr[i]),
                int(x1_arr[i]),
                int(y1_arr[i]),
            )
            if np.isinf(c):
                costs[i] = np.inf
            elif c == 0.0:
                costs[i] = 1.0
            else:
                xi0, yi0 = int(x0_arr[i]), int(y0_arr[i])
                xi1, yi1 = int(x1_arr[i]), int(y1_arr[i])
                avg_r = 0.5 * float(roughness[yi0, xi0] + roughness[yi1, xi1])
                riv_val = 0.5 * float(river[yi0, xi0] + river[yi1, xi1])
                cst_val = float(coast[yi0, xi0] or coast[yi1, xi1])
                path_discount = 1.0 / (1.0 + 0.5 * riv_val + 0.3 * cst_val)
                load_penalty = 1.0 + 0.1 * max(0.0, float(load_arr[i])) * avg_r
                costs[i] = float(c * path_discount * load_penalty)

        return costs

    def update_diurnal_insolation(self, tick: int) -> None:
        """Update terrain['insol'], eco.solar_factor, and eco._producer_insol for `tick`."""
        if not getattr(self.sim, "diurnal_cycle", False):
            return
        planet = getattr(self, "planet", None)
        if not planet or not self.terrain:
            return
        params = planet.get("params", {})
        tpd = max(1, int(getattr(self.sim.cfg, "ticks_per_day", 24)))
        year_days = float(params.get("year_length_days", 365.2422))
        tilt_deg = float(params.get("tilt_deg", 23.44))
        hour_frac = float(int(tick) % tpd) / float(tpd)
        season_phase = (float(tick) / (float(tpd) * max(1.0, year_days))) % 1.0
        h, w = self.terrain["elevation"].shape
        lat = np.linspace(-np.pi / 2, np.pi / 2, h, dtype=np.float64)[:, None]
        lat_grid = np.broadcast_to(lat, (h, w))
        q_inst = planet_gen.instantaneous_insolation(lat_grid, hour_frac, season_phase, tilt_deg)
        self.terrain["insol"] = q_inst.astype(np.float32)
        q_flat = np.ascontiguousarray(q_inst.ravel(), dtype=np.float64)
        if getattr(self.sim.eco, "solar_factor", None) is not None:
            self.sim.eco.solar_factor = q_flat
        if getattr(self.sim.eco, "_producer_insol", None) is not None:
            self.sim.eco._producer_insol = q_flat

    def metrics(self):
        """Summary metrics for the geography layer."""
        if not self.terrain:
            return {
                "geo_land_fraction": 0.0,
                "geo_mean_roughness": 0.0,
            }
        water = self.terrain["water"]
        roughness = self.terrain["roughness"]
        out = {
            "geo_land_fraction": float(np.mean(~water)),
            "geo_mean_roughness": float(np.mean(roughness)),
        }
        planet = getattr(self, "planet", None) or self.terrain.get("planet")
        if planet is not None:
            out["geo_mean_T_K"] = float(planet["mean_T_K"])
            out["geo_solvent"] = planet["solvent"]["solvent"]["name"]
            out["geo_life_element"] = planet["life"]["element"]
            labels = planet.get("label_names", [])
            lab = np.asarray(
                self.terrain.get("zone_label", self.terrain.get("biome"))).ravel()
            for i, name in enumerate(labels):
                out["geo_zone_%s" % name] = float(np.mean(lab == i))
        elif "temperature_K" in self.terrain:
            out["geo_mean_T_K"] = float(np.mean(self.terrain["temperature_K"]))
        return out

    def state_dict(self):
        """Save terrain arrays (plus the planet attribute)."""
        d = {
            "terrain": {k: _copy_terrain_value(v) for k, v in self.terrain.items()}
        }
        if getattr(self, "planet", None):
            d["planet"] = _copy_terrain_value(self.planet)
        return d

    def load_state_dict(self, d):
        """Restore terrain arrays (plus the planet attribute)."""
        if "terrain" in d and isinstance(d["terrain"], dict):
            self.terrain = {k: _restore_terrain_value(v)
                            for k, v in d["terrain"].items()}
        else:
            terr_src = d.get("terrain", d) if isinstance(d, dict) else d
            self.terrain = {k: _restore_terrain_value(v) for k, v in terr_src.items()}
        if isinstance(d, dict) and "planet" in d and isinstance(d["planet"], dict):
            self.planet = _restore_terrain_value(d["planet"])
        else:
            self.planet = {}
        # Back-compat: old saves nested the planet dict inside terrain.
        if isinstance(self.terrain, dict) and isinstance(self.terrain.get("planet"), dict):
            nested = self.terrain.pop("planet")
            if not self.planet:
                self.planet = _restore_terrain_value(nested)
        self._precompute()
