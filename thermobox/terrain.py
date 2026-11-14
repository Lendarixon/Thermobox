"""Thermobox terrain generation: procedural planetary surface generation.

Pure-numpy module for creating deterministic, physically plausible planetary
terrains with continents, mountains, hydrological networks, biomes, roughness,
and mineral distribution.
"""
from __future__ import annotations

import numpy as np
from thermobox.contracts import WorldConfig
from thermobox import planet_gen

# Biome constants (int8)
# Legacy 7-class ids, kept as deprecated aliases: the generator now emits
# continuous zone coordinates plus display-only zone labels (see ZONE_*).
# terrain["biome"] holds a zone-label id 0..10 (ZONE_NAMES), NOT a rule.
BIOME_OCEAN = 0
BIOME_DESERT = 1
BIOME_GRASSLAND = 2
BIOME_FOREST = 3
BIOME_TUNDRA = 4
BIOME_MOUNTAIN = 5
BIOME_WETLAND = 6

BIOME_NAMES = [
    "ocean", "desert", "grassland", "forest", "tundra", "mountain", "wetland"
]

# Continuous-zone display labels (Earth reference points; physics never
# reads these, only the zone coordinates in terrain["zone"]).
ZONE_NAMES = list(planet_gen.ZONE_LABELS)
(ZONE_OCEAN, ZONE_ICE, ZONE_TUNDRA, ZONE_TAIGA, ZONE_TEMPERATE_FOREST,
 ZONE_GRASSLAND, ZONE_DESERT, ZONE_SAVANNA, ZONE_RAINFOREST, ZONE_WETLAND,
 ZONE_ALPINE) = range(len(ZONE_NAMES))

ZONE_COLORS = {
    0: (25, 60, 130),    # ocean
    1: (235, 242, 246),  # ice
    2: (180, 190, 185),  # tundra
    3: (70, 130, 120),   # taiga
    4: (45, 110, 55),    # temperate forest
    5: (110, 170, 90),   # grassland
    6: (214, 186, 120),  # desert
    7: (150, 160, 90),   # savanna
    8: (30, 95, 45),     # rainforest
    9: (90, 140, 110),   # wetland
    10: (135, 135, 135), # alpine
}


def planet_for(seed, width, height, elevation, water, river, coast=None):
    """Physical planet for a terrain (deterministic from seed + arrays).

    Separate function (not a dict entry) so generate_planet keeps the
    documented all-arrays contract. World_geo and worldgen call this with
    the same seed used to build the terrain (cfg.seed + 1000).
    """
    return planet_gen.generate(
        int(seed), int(width), int(height),
        np.asarray(elevation), np.asarray(water, dtype=bool),
        np.asarray(river), coast if coast is None else np.asarray(coast),
    )


def _smootherstep(t: np.ndarray) -> np.ndarray:
    """Quintic polynomial for C2-continuous smooth interpolation."""
    return t * t * t * (t * (t * 6.0 - 15.0) + 10.0)


def _value_noise_2d(h: int, w: int, gy: int, gx: int, rng: np.random.Generator) -> np.ndarray:
    """Generate smooth 2D value noise on an h x w grid from a gy x gx lattice."""
    lattice = rng.uniform(-1.0, 1.0, size=(gy, gx)).astype(np.float32)

    y = np.linspace(0.0, gy - 1.0, h, dtype=np.float32)
    x = np.linspace(0.0, gx - 1.0, w, dtype=np.float32)

    iy0 = np.floor(y).astype(np.int32)
    iy1 = np.minimum(iy0 + 1, gy - 1)
    sy = _smootherstep(y - iy0)[:, None]

    ix0 = np.floor(x).astype(np.int32)
    ix1 = np.minimum(ix0 + 1, gx - 1)
    sx = _smootherstep(x - ix0)[None, :]

    top = (1.0 - sx) * lattice[iy0[:, None], ix0[None, :]] + sx * lattice[iy0[:, None], ix1[None, :]]
    bottom = (1.0 - sx) * lattice[iy1[:, None], ix0[None, :]] + sx * lattice[iy1[:, None], ix1[None, :]]
    return (1.0 - sy) * top + sy * bottom


def _fbm_2d(
    h: int,
    w: int,
    base_gy: int,
    base_gx: int,
    octaves: int,
    persistence: float,
    lacunarity: float,
    rng: np.random.Generator,
) -> np.ndarray:
    """Fractal Brownian motion via multi-octave 2D value noise."""
    total = np.zeros((h, w), dtype=np.float32)
    amp = 1.0
    max_amp = 0.0
    gy, gx = base_gy, base_gx
    for _ in range(octaves):
        n = _value_noise_2d(h, w, gy, gx, rng)
        total += amp * n
        max_amp += amp
        amp *= persistence
        gy = max(gy + 1, int(round(gy * lacunarity)))
        gx = max(gx + 1, int(round(gx * lacunarity)))
    return total / max_amp


def generate_planet(
    width: int,
    height: int,
    n_elements: int = 10,
    rng: int | np.random.Generator | np.random.RandomState | None = None,
    *,
    legacy_biome_roughness: bool = False,
) -> dict[str, np.ndarray]:
    """Generate a procedural planetary terrain map.

    Documented contract (pre-W, restored by W3): every value is an array of
    the documented shape/dtype/range:
      - elevation: float32 (h, w) in [0, 1]
      - water: bool (h, w) (ocean + lakes)
      - river: float32 (h, w) flow accumulation, normalised in [0, 1]
      - coast: bool (h, w)
      - temperature: float32 (h, w) in [0, 1] (legacy climate field)
      - moisture: float32 (h, w) in [0, 1] (legacy climate field)
      - biome: int8 (h, w) in 0..6 (BIOME_NAMES; display only)
      - roughness: float32 (h, w) movement difficulty from slope and biome
      - mineral: float32 (h, w, n_elements) geology richness
    New physical quantities live under NEW array keys (never a nested dict,
    so old iteration/finite checks keep passing):
      - temperature_K / temp_K: float32 (h, w) kelvin (radiative balance by
        latitude minus lapse-rate cooling with elevation)
      - insol: float32 (h, w) annual-mean insolation factor (global mean 1)
      - liquid: float32 (h, w) liquid-solvent availability in [0, 1]
      - zone: float32 (h, w, 4) continuous zone coordinates
        (temperature_sim, liquid, insolation, elevation)
      - zone_label: int8 (h, w) id 0..10 (ZONE_NAMES; display only)
    Full planet info (params, solvent, life basis, Ea, summary) is available
    via planet_for(seed, width, height, elevation, water, river, coast).
    """
    if isinstance(rng, (int, np.integer)):
        planet_seed = int(rng)
        gen = np.random.default_rng(int(rng))
    elif isinstance(rng, np.random.Generator):
        planet_seed = None  # drawn at the end to preserve legacy draws
        gen = rng
    elif isinstance(rng, np.random.RandomState):
        planet_seed = None
        gen = np.random.default_rng(rng.randint(0, 2**31 - 1))
    elif rng is None:
        planet_seed = 1
        gen = np.random.default_rng(1)
    else:
        raise TypeError(f"Unsupported rng type: {type(rng)}")

    h, w = height, width

    # 1. Continents and Elevation
    # Base continental noise: broad spatial structure (several landmasses)
    cont_noise = _fbm_2d(h, w, base_gy=3, base_gx=3, octaves=4, persistence=0.55, lacunarity=2.0, rng=gen)
    cont_norm = (cont_noise + 1.0) * 0.5

    # Mountain ridge noise: sharp, narrow mountain ranges
    ridge_noise = _fbm_2d(h, w, base_gy=4, base_gx=4, octaves=4, persistence=0.5, lacunarity=2.0, rng=gen)
    ridge = 1.0 - np.abs(ridge_noise)
    ridge = ridge * ridge * ridge  # sharpen ridge peaks

    # Edge falloff to encourage oceans around continental masses
    y_coords = np.linspace(-1.0, 1.0, h, dtype=np.float32)[:, None]
    x_coords = np.linspace(-1.0, 1.0, w, dtype=np.float32)[None, :]
    dist_border = np.maximum(np.abs(y_coords), np.abs(x_coords))
    edge_penalty = np.clip((dist_border - 0.75) / 0.25, 0.0, 1.0) ** 2 * 0.35

    raw_elev = 0.65 * cont_norm + 0.35 * ridge - edge_penalty

    # Target land fraction strictly between 0.3 and 0.7 (target ~ 0.48 - 0.52)
    target_land_frac = float(gen.uniform(0.46, 0.54))
    target_water_frac = 1.0 - target_land_frac
    sea_threshold = float(np.quantile(raw_elev, target_water_frac))

    sea_level = 0.35
    elevation = np.empty((h, w), dtype=np.float32)
    water_mask = raw_elev <= sea_threshold
    land_mask = ~water_mask

    min_elev = float(np.min(raw_elev))
    max_elev = float(np.max(raw_elev))

    # Scale water cells to [0, sea_level]
    if sea_threshold > min_elev:
        elevation[water_mask] = sea_level * (raw_elev[water_mask] - min_elev) / (sea_threshold - min_elev)
    else:
        elevation[water_mask] = sea_level * 0.5

    # Scale land cells to [sea_level + 1e-4, 1.0]
    if max_elev > sea_threshold:
        elevation[land_mask] = sea_level + 1e-4 + (1.0 - sea_level - 1e-4) * (
            raw_elev[land_mask] - sea_threshold
        ) / (max_elev - sea_threshold)
    else:
        elevation[land_mask] = 1.0

    elevation = np.clip(elevation, 0.0, 1.0).astype(np.float32)

    # Initial water from sea level
    water = (elevation <= sea_level)

    # 2. Climate Base (Temperature and Precipitation / Base Moisture)
    lat = np.abs(np.linspace(-1.0, 1.0, h, dtype=np.float32))[:, None]
    temp_noise = _value_noise_2d(h, w, 4, 4, gen) * 0.15
    temperature = 1.0 - 0.65 * lat - 0.45 * elevation + temp_noise
    temperature = np.clip(temperature, 0.0, 1.0).astype(np.float32)

    moist_noise = _fbm_2d(h, w, base_gy=4, base_gx=4, octaves=3, persistence=0.5, lacunarity=2.0, rng=gen)
    moist_norm = (moist_noise + 1.0) * 0.5
    base_moisture = 0.5 * moist_norm + 0.3 * (1.0 - np.abs(lat - 0.3))

    # 3. Steepest-Descent Hydrology (D4 flow routing)
    # Find downstream receiver for each land cell
    receiver = -np.ones((h, w), dtype=np.int32)
    dy_list = [-1, 1, 0, 0]
    dx_list = [0, 0, -1, 1]

    # Detect local depressions / sinks on land and classify them as lakes
    for y in range(h):
        for x in range(w):
            if water[y, x]:
                continue
            curr_e = elevation[y, x]
            best_drop = 0.0
            best_nbr = -1
            for dy, dx in zip(dy_list, dx_list):
                ny, nx = y + dy, x + dx
                if 0 <= ny < h and 0 <= nx < w:
                    drop = curr_e - elevation[ny, nx]
                    if drop > best_drop:
                        best_drop = drop
                        best_nbr = ny * w + nx
            if best_nbr >= 0:
                receiver[y, x] = best_nbr
            else:
                # Local depression / inland pit: forms a lake
                water[y, x] = True

    land = ~water

    # Flow accumulation in topological order (descending elevation)
    # Physical runoff generation: highland orographic relief & rainy areas feed stream heads
    elev_land = np.clip((elevation - sea_level) / (1.0 - sea_level), 0.0, 1.0)
    runoff = (elev_land ** 1.2) * (0.4 + 0.6 * np.clip(base_moisture, 0.0, 1.0)) + 0.05
    flow = np.zeros((h, w), dtype=np.float32)
    flow[land] = runoff[land]

    sort_order = np.argsort(-elevation.ravel())
    flat_receiver = receiver.ravel()
    flat_flow = flow.ravel()

    for idx in sort_order:
        rcv = flat_receiver[idx]
        if rcv >= 0:
            flat_flow[rcv] += flat_flow[idx]

    flow = flat_flow.reshape((h, w))

    # River formation: threshold chosen on flow accumulation so rivers form connected
    # paths from highland/rainy sources to water, comprising ~2-6% of land.
    if np.any(land):
        thresh = float(np.quantile(flow[land], 0.965))
        river_mask = (flow >= thresh) & land
        max_flow = float(np.max(flow[land]))
    else:
        thresh = 1.0
        river_mask = np.zeros((h, w), dtype=bool)
        max_flow = 1.0

    river = np.zeros((h, w), dtype=np.float32)
    if max_flow > thresh:
        river[river_mask] = 0.5 + 0.5 * (
            np.log(flow[river_mask]) - np.log(thresh)
        ) / max(1e-4, np.log(max_flow) - np.log(thresh))
    else:
        river[river_mask] = 0.5
    river = np.clip(river, 0.0, 1.0).astype(np.float32)

    # 4. Coast
    # Coast: land cells adjacent (4-connected) to water
    coast = np.zeros((h, w), dtype=bool)
    for dy, dx in zip(dy_list, dx_list):
        shifted_water = np.zeros_like(water)
        if dy == -1:
            shifted_water[:-1, :] |= water[1:, :]
        elif dy == 1:
            shifted_water[1:, :] |= water[:-1, :]
        if dx == -1:
            shifted_water[:, :-1] |= water[:, 1:]
        elif dx == 1:
            shifted_water[:, 1:] |= water[:, :-1]
        coast |= (~water & shifted_water)

    # 5. Moisture (modulated by river channels)
    moisture = base_moisture + 0.2 * river
    moisture = np.where(water, 1.0, moisture)
    moisture = np.clip(moisture, 0.0, 1.0).astype(np.float32)

    # 5. Biome Assignment
    # ocean, desert, grassland, forest, tundra, mountain, wetland
    biome = np.full((h, w), BIOME_GRASSLAND, dtype=np.int8)

    # High mountain peaks
    mountain_mask = elevation >= 0.72
    biome[mountain_mask] = BIOME_MOUNTAIN

    # Cold regions: tundra
    tundra_mask = (temperature < 0.28) & ~mountain_mask
    biome[tundra_mask] = BIOME_TUNDRA

    # Arid warm regions: desert
    desert_mask = (moisture < 0.30) & (temperature >= 0.28) & ~mountain_mask
    biome[desert_mask] = BIOME_DESERT

    # Humid / high moisture regions: forest
    forest_mask = (moisture >= 0.55) & (temperature >= 0.28) & ~mountain_mask
    biome[forest_mask] = BIOME_FOREST

    # River banks and wet lowlands: wetland
    wetland_mask = (
        ((river >= 0.25) | ((moisture >= 0.65) & (elevation < 0.48)))
        & (temperature >= 0.32)
        & ~mountain_mask
    )
    biome[wetland_mask] = BIOME_WETLAND

    # Water is ocean biome
    biome[water] = BIOME_OCEAN

    # 6. Slope from elevation differences (used for continuous physical roughness below)
    dy_elev = np.zeros((h, w), dtype=np.float32)
    dx_elev = np.zeros((h, w), dtype=np.float32)
    dy_elev[:-1, :] = np.abs(elevation[1:, :] - elevation[:-1, :])
    dy_elev[-1, :] = dy_elev[-2, :]
    dx_elev[:, :-1] = np.abs(elevation[:, 1:] - elevation[:, :-1])
    dx_elev[:, -1] = dx_elev[:, -2]
    slope = np.sqrt(dy_elev * dy_elev + dx_elev * dx_elev)

    roughness = None
    if legacy_biome_roughness:
        biome_cost_map = {
            BIOME_OCEAN: 3.0,
            BIOME_DESERT: 1.3,
            BIOME_GRASSLAND: 1.0,
            BIOME_FOREST: 1.5,
            BIOME_TUNDRA: 1.6,
            BIOME_MOUNTAIN: 2.5,
            BIOME_WETLAND: 1.8,
        }
        biome_diff = np.ones((h, w), dtype=np.float32)
        for b_id, cost in biome_cost_map.items():
            biome_diff[biome == b_id] = cost
        roughness = (biome_diff * (1.0 + 4.0 * slope)).astype(np.float32)

    # 7. Mineral Geology Richness
    # (H, W, n_elements): spatially coherent patches, ore bands near mountains/rivers, rare elements rarer
    mineral = np.zeros((h, w, n_elements), dtype=np.float32)

    mtn_proximity = np.clip((elevation - 0.45) / 0.45, 0.0, 1.0)
    riv_proximity = np.clip(river * 3.0, 0.0, 1.0)

    for e in range(n_elements):
        # Monotonically decreasing abundance target for rare elements
        target_mean = float(0.5 / (1.0 + 0.6 * e))
        patch_thresh = float(0.1 + 0.35 * (e / max(1, n_elements - 1)))

        p_noise = _fbm_2d(h, w, base_gy=4, base_gx=4, octaves=3, persistence=0.5, lacunarity=2.0, rng=gen)
        p_norm = (p_noise + 1.0) * 0.5
        patch = np.maximum(0.0, p_norm - patch_thresh) ** 2

        # Ore band enrichment near mountains and rivers
        e_seed = (e * 7 + 13) % 31
        mtn_weight = 1.0 + 1.5 * np.sin(e_seed * 0.7) ** 2
        riv_weight = 1.0 + 1.5 * np.cos(e_seed * 0.7) ** 2
        ore_enrichment = 1.0 + 0.6 * (mtn_weight * mtn_proximity + riv_weight * riv_proximity)

        richness = patch * ore_enrichment
        m_mean = float(np.mean(richness))
        if m_mean > 0.0:
            richness = (richness / m_mean) * target_mean

        mineral[:, :, e] = np.maximum(0.0, richness).astype(np.float32)

    # 8. Physical planet under NEW keys (arrays only; no nested dict).
    # Deterministic planet for this terrain; the seed was fixed at entry
    # (int) or is drawn here at the end (Generator/RandomState) so the
    # legacy draws above are untouched.
    if planet_seed is None:
        planet_seed = int(gen.integers(0, 2**31 - 1))
    planet = planet_gen.generate(
        int(planet_seed), w, h, elevation, water, river, coast)
    temp_K = planet["T_K"].astype(np.float32)
    temperature_K = temp_K.copy()
    insol = planet["insol"].astype(np.float32)
    liquid = planet["liquid"].astype(np.float32)
    zone = planet["zone"].astype(np.float32)
    zone_label = planet["label"].astype(np.int8)

    if roughness is None:
        roughness = continuous_roughness(
            slope=slope,
            liquid=liquid,
            water=water,
            river=river,
            insol=insol,
            T_sim=planet["T_sim"],
            elevation=elevation,
            Ea_kJ_per_mol=float(planet["Ea_kJ_per_mol"]),
            rt_ref=float(planet["RT_ref_kJ_per_mol"]),
        )

    return {
        "elevation": elevation,
        "water": water,
        "river": river,
        "coast": coast,
        "temperature": temperature,
        "moisture": moisture,
        "biome": biome,
        "roughness": roughness,
        "mineral": mineral,
        "temperature_K": temperature_K,
        "temp_K": temp_K,
        "insol": insol,
        "liquid": liquid,
        "zone": zone,
        "zone_label": zone_label,
    }


def continuous_roughness(
    slope: np.ndarray,
    liquid: np.ndarray,
    water: np.ndarray,
    river: np.ndarray,
    insol: np.ndarray,
    T_sim: np.ndarray,
    elevation: np.ndarray,
    Ea_kJ_per_mol: float,
    rt_ref: float,
) -> np.ndarray:
    """Derive continuous terrain movement roughness from physical fields (no biome table).

    Derivation & Sources:
    1. Slope metabolic drag: 1.0 + 4.0 * s + 6.0 * s^2
       (Minetti et al. 2002, J. Appl. Physiol. 93:1039-1046: energetic cost of
       locomotion rises superlinearly with terrain gradient).
    2. Liquid / hydrodynamic & soft-substrate drag:
       - Standing water (`water`): +1.80 hydrodynamic drag (Pendergast et al. 2003;
         ~2.8x energy cost of wading/swimming vs firm dry ground).
       - Soil wetness & riverine mud (`liquid`, `river`): +0.65 * liquid + 0.35 * min(1, 2*river)
         (Pandolf et al. 1977, J. Appl. Physiol. 43:577-581: terrain factor for
         wet/soft/marshy substrate ~1.6-1.8x vs firm ground 1.0x).
    3. Biomass/canopy clutter proxy: +0.45 * clip(insol * liquid * arrhenius(T_sim), 0, 1.5)
       where arrhenius(T_sim) = exp(-Ea/(RT) + Ea/RT_ref) measures primary-production
       potential (Pandolf et al. 1977: dense vegetation/brush factor ~1.3-1.5x).
    4. High-altitude scree / thin-air drag: +0.80 * max(0, elevation - 0.60) / 0.40.
    """
    s = np.maximum(0.0, np.asarray(slope, dtype=np.float64))
    liq = np.clip(np.asarray(liquid, dtype=np.float64), 0.0, 1.0)
    wat = np.asarray(water, dtype=np.float64)
    riv = np.clip(np.asarray(river, dtype=np.float64) * 2.0, 0.0, 1.0)
    ins = np.maximum(0.0, np.asarray(insol, dtype=np.float64))
    t_sim = np.maximum(np.asarray(T_sim, dtype=np.float64), 1e-6)
    elev = np.clip(np.asarray(elevation, dtype=np.float64), 0.0, 1.0)

    kin = np.exp(-float(Ea_kJ_per_mol) / (float(rt_ref) * t_sim) + float(Ea_kJ_per_mol) / float(rt_ref))
    bio_clutter = 0.45 * np.clip(ins * liq * kin, 0.0, 1.5) * (1.0 - wat)
    substrate = 1.0 + 1.80 * wat + 0.65 * liq * (1.0 - wat) + 0.35 * riv * (1.0 - wat) + bio_clutter
    alt_drag = 0.80 * np.maximum(0.0, elev - 0.60) / 0.40
    slope_drag = 1.0 + 4.0 * s + 6.0 * s * s
    return (substrate * slope_drag + alt_drag).astype(np.float32)


def movement_base_cost(
    terrain: dict[str, np.ndarray],
    x0: int,
    y0: int,
    x1: int,
    y1: int,
) -> float:
    """Compute base movement cost between (x0, y0) and (x1, y1).

    Roughness and water dictate cost. Deep water is impassable and returns inf.
    """
    h, w = terrain["elevation"].shape
    if not (0 <= x0 < w and 0 <= y0 < h and 0 <= x1 < w and 0 <= y1 < h):
        return float("inf")

    if x0 == x1 and y0 == y1:
        return 0.0

    water = terrain["water"]
    roughness = terrain["roughness"]

    # If target is water, check if it is deep water (no adjacent land cell)
    if water[y1, x1]:
        has_land_neighbor = False
        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            ny, nx = y1 + dy, x1 + dx
            if 0 <= ny < h and 0 <= nx < w and not water[ny, nx]:
                has_land_neighbor = True
                break
        if not has_land_neighbor:
            return float("inf")

    # If origin is deep water, impassable
    if water[y0, x0]:
        has_land_neighbor = False
        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            ny, nx = y0 + dy, x0 + dx
            if 0 <= ny < h and 0 <= nx < w and not water[ny, nx]:
                has_land_neighbor = True
                break
        if not has_land_neighbor:
            return float("inf")

    dx = float(x1 - x0)
    dy = float(y1 - y0)
    dist = float(np.sqrt(dx * dx + dy * dy))

    avg_roughness = float(0.5 * (roughness[y0, x0] + roughness[y1, x1]))

    # Water penalty for crossing shallow water
    water_multiplier = 2.5 if (water[y1, x1] or water[y0, x0]) else 1.0

    return float(dist * avg_roughness * water_multiplier)
