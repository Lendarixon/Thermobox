"""Thermobox Earth-like planetary generation.

Procedural planetary surface generation in equirectangular projection
(x = longitude, y = latitude from +90° North to -90° South).

COORDINATES & TOPOLOGY NOTE:
The planetary grid does not wrap in longitude within the ecology / simulation
array memory layout (coordinates remain standard 0 <= x < width and 0 <= y < height).
However, spatial movements and neighbor lookups across the antimeridian / date line
may wrap cyclically when wrap_x=True via the neighbors() helper.

CELL AREA NORMALISATION NOTE:
In equirectangular projection, cell physical area is proportional to cos(latitude).
Row area weights area[y] are computed by integrating cos(phi) over each latitude
band from phi_top to phi_bottom:
    area[y] ~ sin(phi_top) - sin(phi_bottom)
These weights are normalized such that the mean area weight across the entire
sphere is exactly 1.0:
    mean(area) == 1.0
"""
from __future__ import annotations

import numpy as np

# Biome constants (int8)
BIOME_OCEAN = 0
BIOME_DESERT = 1
BIOME_GRASSLAND = 2
BIOME_FOREST = 3
BIOME_TUNDRA = 4
BIOME_MOUNTAIN = 5
BIOME_WETLAND = 6
BIOME_ICE = 7
BIOME_TAIGA = 8
BIOME_TROPICS = 9

BIOME_NAMES = [
    "ocean",
    "desert",
    "grassland",
    "forest",
    "tundra",
    "mountain",
    "wetland",
    "ice",
    "taiga",
    "tropics",
]


def _smootherstep(t: np.ndarray) -> np.ndarray:
    """Quintic polynomial for C2-continuous smooth interpolation."""
    return t * t * t * (t * (t * 6.0 - 15.0) + 10.0)


def _cylindrical_value_noise(
    h: int, w: int, gy: int, gx: int, rng: np.random.Generator
) -> np.ndarray:
    """Generate smooth 2D value noise that is periodic in x (longitude)."""
    lattice = rng.uniform(-1.0, 1.0, size=(gy, gx)).astype(np.float32)

    y = np.linspace(0.0, gy - 1.0, h, dtype=np.float32)
    x = np.linspace(0.0, float(gx), w, endpoint=False, dtype=np.float32)

    iy0 = np.floor(y).astype(np.int32)
    iy1 = np.minimum(iy0 + 1, gy - 1)
    sy = _smootherstep(y - iy0)[:, None]

    ix0 = np.floor(x).astype(np.int32) % gx
    ix1 = (ix0 + 1) % gx
    sx = _smootherstep(x - np.floor(x))[None, :]

    top = (1.0 - sx) * lattice[iy0[:, None], ix0[None, :]] + sx * lattice[
        iy0[:, None], ix1[None, :]
    ]
    bottom = (1.0 - sx) * lattice[iy1[:, None], ix0[None, :]] + sx * lattice[
        iy1[:, None], ix1[None, :]
    ]
    return (1.0 - sy) * top + sy * bottom


def _cylindrical_fbm(
    h: int,
    w: int,
    base_gy: int,
    base_gx: int,
    octaves: int,
    persistence: float,
    lacunarity: float,
    rng: np.random.Generator,
) -> np.ndarray:
    """Fractal Brownian motion periodic in x."""
    total = np.zeros((h, w), dtype=np.float32)
    amp = 1.0
    max_amp = 0.0
    gy, gx = base_gy, base_gx
    for _ in range(octaves):
        n = _cylindrical_value_noise(h, w, gy, gx, rng)
        total += amp * n
        max_amp += amp
        amp *= persistence
        gy = max(gy + 1, int(round(gy * lacunarity)))
        gx = max(gx + 1, int(round(gx * lacunarity)))
    return total / max_amp


def neighbors(
    x: int,
    y: int,
    width: int = 360,
    height: int = 180,
    wrap_x: bool = True,
    diagonals: bool = False,
) -> list[tuple[int, int]]:
    """Return neighbor cell coordinates (nx, ny) for cell (x, y).

    In equirectangular projection, longitude moves wrap across the date line
    (x=0 adjacent to x=width-1) when wrap_x=True. Latitude (y) does not wrap.
    """
    dy_list = [-1, 1, 0, 0]
    dx_list = [0, 0, -1, 1]
    if diagonals:
        dy_list += [-1, -1, 1, 1]
        dx_list += [-1, 1, -1, 1]

    nbrs: list[tuple[int, int]] = []
    for dy, dx in zip(dy_list, dx_list):
        ny = y + dy
        if not (0 <= ny < height):
            continue
        nx = x + dx
        if wrap_x:
            nx = nx % width
        elif not (0 <= nx < width):
            continue
        nbrs.append((int(nx), int(ny)))
    return nbrs


def founder_cells(
    capacity: np.ndarray,
    n_bands: int,
    water: np.ndarray | None = None,
    rng: int | np.random.Generator | np.random.RandomState | None = None,
) -> np.ndarray:
    """Sample founder band starting cells on land weighted by carrying capacity.

    Returns an (n_bands, 2) int32 array of (x, y) coordinates.
    """
    if isinstance(rng, (int, np.integer)):
        gen = np.random.default_rng(int(rng))
    elif isinstance(rng, np.random.Generator):
        gen = rng
    elif isinstance(rng, np.random.RandomState):
        gen = np.random.default_rng(rng.randint(0, 2**31 - 1))
    elif rng is None:
        gen = np.random.default_rng()
    else:
        raise TypeError(f"Unsupported rng type: {type(rng)}")

    h, w = capacity.shape
    if water is None:
        water = capacity <= 0.0

    land_y, land_x = np.nonzero(~water & (capacity > 0.0))
    if len(land_y) == 0:
        land_y, land_x = np.nonzero(~water)
    if len(land_y) == 0:
        land_y, land_x = np.nonzero(np.ones((h, w), dtype=bool))

    weights = capacity[land_y, land_x].astype(np.float64)
    total_w = np.sum(weights)
    if total_w > 0.0:
        probs = weights / total_w
    else:
        probs = np.full(len(land_y), 1.0 / len(land_y), dtype=np.float64)

    chosen_indices = gen.choice(len(land_y), size=n_bands, p=probs, replace=True)
    coords = np.column_stack(
        [land_x[chosen_indices], land_y[chosen_indices]]
    ).astype(np.int32)
    return coords


def generate_earth_like(
    width: int = 360,
    height: int = 180,
    n_elements: int = 10,
    rng: int | np.random.Generator | np.random.RandomState | None = None,
) -> dict[str, np.ndarray]:
    """Generate an Earth-like planetary map in equirectangular projection.

    Returns a dict of (H, W) arrays:
      - elevation: float32 in [0, 1]
      - water: bool (ocean + inland water)
      - river: float32 flow accumulation, normalised
      - coast: bool
      - temperature: float32 in [0, 1]
      - moisture: float32 in [0, 1]
      - biome: int8 (ocean, desert, grassland, forest, tundra, mountain, wetland, ice, taiga, tropics)
      - roughness: float32 movement difficulty from slope and biome
      - mineral: float32 shaped (height, width, n_elements) geology richness
      - area: float32 cell area weights ~ cos(lat), normalized to mean 1.0
      - capacity: float32 carrying capacity map (people-carrying potential)
      - solar: float32 solar insolation by latitude
    """
    if isinstance(rng, (int, np.integer)):
        gen = np.random.default_rng(int(rng))
    elif isinstance(rng, np.random.Generator):
        gen = rng
    elif isinstance(rng, np.random.RandomState):
        gen = np.random.default_rng(rng.randint(0, 2**31 - 1))
    elif rng is None:
        gen = np.random.default_rng(1)
    else:
        raise TypeError(f"Unsupported rng type: {type(rng)}")

    h, w = height, width

    # 1. Equirectangular geometry & cell area weights area[y] ~ cos(lat)
    # y=0 is North Pole (+90 deg), y=h-1 is South Pole (-90 deg)
    lat_deg = np.linspace(90.0, -90.0, h, dtype=np.float32)
    lat_rad = np.radians(lat_deg)

    # Integrated spherical area weights for row bands [phi_top, phi_bottom]:
    # int_{phi_bot}^{phi_top} cos(phi) dphi = sin(phi_top) - sin(phi_bottom)
    phi_edges = np.linspace(np.pi / 2.0, -np.pi / 2.0, h + 1, dtype=np.float64)
    delta_sin = np.sin(phi_edges[:-1]) - np.sin(phi_edges[1:])
    # Normalise so that mean(area) == 1.0
    area_1d = ((h / 2.0) * delta_sin).astype(np.float32)
    area = np.tile(area_1d[:, None], (1, w))

    # Solar insolation: maximum at equator, zero at poles
    solar_1d = np.clip(np.cos(lat_rad), 0.0, 1.0).astype(np.float32)
    solar = np.tile(solar_1d[:, None], (1, w))

    # 2. Continents and Elevation (~29% land)
    # Multi-octave cylindrical noise periodic in x (longitude)
    cont_noise = _cylindrical_fbm(
        h, w, base_gy=3, base_gx=6, octaves=4, persistence=0.55, lacunarity=2.0, rng=gen
    )
    cont_norm = (cont_noise + 1.0) * 0.5

    # Mountain ridge noise: sharp mountain chains
    ridge_noise = _cylindrical_fbm(
        h, w, base_gy=4, base_gx=8, octaves=4, persistence=0.5, lacunarity=2.0, rng=gen
    )
    ridge = (1.0 - np.abs(ridge_noise)) ** 3

    # Polar landmass distribution: boost Antarctica landmass at South Pole (y > 0.85*h)
    polar_south_mask = np.clip((np.arange(h, dtype=np.float32) - 0.80 * h) / (0.15 * h), 0.0, 1.0)[:, None]
    antarctica_boost = 0.25 * polar_south_mask

    # North Pole basin (Arctic ocean)
    polar_north_mask = np.clip((0.15 * h - np.arange(h, dtype=np.float32)) / (0.15 * h), 0.0, 1.0)[:, None]
    arctic_penalty = 0.20 * polar_north_mask

    raw_elev = 0.65 * cont_norm + 0.35 * ridge + antarctica_boost - arctic_penalty

    # Target land fraction strictly between 0.2 and 0.4, centered on Earth's ~0.29
    target_land_frac = float(gen.uniform(0.285, 0.295))
    target_water_frac = 1.0 - target_land_frac
    sea_threshold = float(np.quantile(raw_elev, target_water_frac))

    sea_level = 0.35
    elevation = np.empty((h, w), dtype=np.float32)
    water_mask = raw_elev <= sea_threshold
    land_mask = ~water_mask

    min_elev = float(np.min(raw_elev))
    max_elev = float(np.max(raw_elev))

    if sea_threshold > min_elev:
        elevation[water_mask] = (
            sea_level * (raw_elev[water_mask] - min_elev) / (sea_threshold - min_elev)
        )
    else:
        elevation[water_mask] = sea_level * 0.5

    if max_elev > sea_threshold:
        elevation[land_mask] = sea_level + 1e-4 + (1.0 - sea_level - 1e-4) * (
            raw_elev[land_mask] - sea_threshold
        ) / (max_elev - sea_threshold)
    else:
        elevation[land_mask] = 1.0

    elevation = np.clip(elevation, 0.0, 1.0).astype(np.float32)
    water = elevation <= sea_level

    # 3. Hydrology (Steepest-Descent D4 Flow Routing)
    # Rivers flow downhill and terminate into water (ocean or inland lake)
    receiver = -np.ones((h, w), dtype=np.int32)
    dy_list = [-1, 1, 0, 0]
    dx_list = [0, 0, -1, 1]

    # Detect local depressions / sinks on land and mark them as inland water/lakes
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
                water[y, x] = True

    # Topological flow accumulation in descending elevation order
    flow = np.ones((h, w), dtype=np.float32)
    sort_order = np.argsort(-elevation.ravel())

    flat_receiver = receiver.ravel()
    flat_flow = flow.ravel()

    for idx in sort_order:
        rcv = flat_receiver[idx]
        if rcv >= 0:
            flat_flow[rcv] += flat_flow[idx]

    flow = flat_flow.reshape((h, w))
    max_flow = float(np.max(flow))
    if max_flow > 1.0:
        river = (flow - 1.0) / (max_flow - 1.0)
    else:
        river = np.zeros((h, w), dtype=np.float32)
    river = np.clip(river, 0.0, 1.0).astype(np.float32)

    # 4. Coast: land cells 4-adjacent to water
    coast = np.zeros((h, w), dtype=bool)
    shifted_water = np.zeros_like(water)
    shifted_water[:-1, :] |= water[1:, :]
    shifted_water[1:, :] |= water[:-1, :]
    shifted_water[:, :-1] |= water[:, 1:]
    shifted_water[:, 1:] |= water[:, :-1]
    coast = (~water) & shifted_water

    # 5. Climate: Temperature & Moisture
    # Temperature: solar insolation + lapse rate (-0.45 * elev) + noise
    temp_noise = _cylindrical_value_noise(h, w, 4, 8, gen) * 0.10
    temperature = 0.85 * np.cos(lat_rad)[:, None] - 0.40 * elevation + temp_noise
    temperature = np.clip(temperature, 0.0, 1.0).astype(np.float32)

    # Moisture: circulation belts (equatorial ITCZ +0.25, subtropical 30 deg desert -0.30, mid-latitude +0.15)
    abs_lat = np.abs(lat_deg)[:, None]
    itcz_moisture = np.clip(1.0 - abs_lat / 18.0, 0.0, 1.0) * 0.30
    subtropical_dry = np.clip(1.0 - np.abs(abs_lat - 28.0) / 12.0, 0.0, 1.0) * 0.35
    temperate_wet = np.clip(1.0 - np.abs(abs_lat - 50.0) / 14.0, 0.0, 1.0) * 0.18

    moist_noise = _cylindrical_fbm(
        h, w, base_gy=4, base_gx=8, octaves=3, persistence=0.5, lacunarity=2.0, rng=gen
    )
    moist_norm = (moist_noise + 1.0) * 0.5

    moisture = (
        0.40 * moist_norm
        + itcz_moisture
        - subtropical_dry
        + temperate_wet
        + 0.25 * river
        + 0.10 * coast.astype(np.float32)
    )
    moisture = np.where(water, 1.0, moisture)
    moisture = np.clip(moisture, 0.0, 1.0).astype(np.float32)

    # 6. Biomes:
    # Ocean, Desert, Grassland, Forest, Tundra, Mountain, Wetland, Ice, Taiga, Tropics
    biome = np.full((h, w), BIOME_GRASSLAND, dtype=np.int8)

    # Mountain belts (high elevation peaks)
    mtn_mask = elevation >= 0.72
    biome[mtn_mask] = BIOME_MOUNTAIN

    # Cold zones: Ice caps and Tundra
    # Ice caps: extreme polar latitudes (|lat| > 72 deg) with cold temp or glaciated peaks
    ice_mask = ((abs_lat >= 72.0) & (temperature < 0.20)) | (temperature < 0.10)
    biome[ice_mask & ~mtn_mask] = BIOME_ICE

    tundra_mask = (temperature < 0.28) & ~ice_mask & ~mtn_mask
    biome[tundra_mask] = BIOME_TUNDRA

    # Taiga: boreal forest in cold temperate belt
    taiga_mask = (
        (temperature >= 0.28)
        & (temperature < 0.42)
        & (moisture >= 0.30)
        & ~mtn_mask
        & ~ice_mask
        & ~tundra_mask
    )
    biome[taiga_mask] = BIOME_TAIGA

    # Deserts: arid regions, especially in the 30 deg desert belts
    desert_mask = (
        (moisture < 0.28)
        & (temperature >= 0.28)
        & ~mtn_mask
        & ~ice_mask
        & ~tundra_mask
    )
    biome[desert_mask] = BIOME_DESERT

    # Tropics: warm, humid equatorial zone
    tropics_mask = (
        (abs_lat < 22.0)
        & (temperature >= 0.62)
        & (moisture >= 0.50)
        & ~mtn_mask
    )
    biome[tropics_mask] = BIOME_TROPICS

    # Temperate forest: humid temperate regions
    forest_mask = (
        (moisture >= 0.50)
        & (temperature >= 0.42)
        & (temperature < 0.70)
        & ~tropics_mask
        & ~mtn_mask
    )
    biome[forest_mask] = BIOME_FOREST

    # Wetland: fertile river valleys and coastal delta lowlands
    wetland_mask = (
        ((river >= 0.25) | ((moisture >= 0.65) & (elevation < 0.48)))
        & (temperature >= 0.30)
        & ~mtn_mask
        & ~ice_mask
    )
    biome[wetland_mask] = BIOME_WETLAND

    # Water is ocean biome
    biome[water] = BIOME_OCEAN

    # 7. Roughness: movement difficulty from slope and biome
    dy_elev = np.zeros((h, w), dtype=np.float32)
    dx_elev = np.zeros((h, w), dtype=np.float32)
    dy_elev[:-1, :] = np.abs(elevation[1:, :] - elevation[:-1, :])
    dy_elev[-1, :] = dy_elev[-2, :]
    dx_elev[:, :-1] = np.abs(elevation[:, 1:] - elevation[:, :-1])
    dx_elev[:, -1] = np.abs(elevation[:, 0] - elevation[:, -1])  # wrap slope
    slope = np.sqrt(dy_elev * dy_elev + dx_elev * dx_elev)

    biome_cost_map = {
        BIOME_OCEAN: 3.0,
        BIOME_DESERT: 1.3,
        BIOME_GRASSLAND: 1.0,
        BIOME_FOREST: 1.5,
        BIOME_TUNDRA: 1.6,
        BIOME_MOUNTAIN: 2.5,
        BIOME_WETLAND: 1.8,
        BIOME_ICE: 2.8,
        BIOME_TAIGA: 1.6,
        BIOME_TROPICS: 1.7,
    }
    biome_diff = np.ones((h, w), dtype=np.float32)
    for b_id, cost in biome_cost_map.items():
        biome_diff[biome == b_id] = cost
    roughness = (biome_diff * (1.0 + 4.0 * slope)).astype(np.float32)

    # 8. Minerals: Richness by element (shaped H, W, n_elements)
    mineral = np.zeros((h, w, n_elements), dtype=np.float32)
    mtn_proximity = np.clip((elevation - 0.45) / 0.45, 0.0, 1.0)
    riv_proximity = np.clip(river * 3.0, 0.0, 1.0)

    for e in range(n_elements):
        target_mean = float(0.5 / (1.0 + 0.6 * e))
        patch_thresh = float(0.1 + 0.35 * (e / max(1, n_elements - 1)))
        p_noise = _cylindrical_fbm(
            h, w, base_gy=4, base_gx=8, octaves=3, persistence=0.5, lacunarity=2.0, rng=gen
        )
        p_norm = (p_noise + 1.0) * 0.5
        patch = np.maximum(0.0, p_norm - patch_thresh) ** 2

        e_seed = (e * 7 + 13) % 31
        mtn_weight = 1.0 + 1.5 * np.sin(e_seed * 0.7) ** 2
        riv_weight = 1.0 + 1.5 * np.cos(e_seed * 0.7) ** 2
        ore_enrichment = 1.0 + 0.6 * (mtn_weight * mtn_proximity + riv_weight * riv_proximity)

        richness = patch * ore_enrichment
        m_mean = float(np.mean(richness))
        if m_mean > 0.0:
            richness = (richness / m_mean) * target_mean
        mineral[:, :, e] = np.maximum(0.0, richness).astype(np.float32)

    # 9. Carrying Capacity Map capacity[H, W]
    # People-carrying potential from biome, temperature, moisture, and river valleys.
    # Polar caps and permanent ice have very low capacity; deserts low; river valleys high.
    biome_cap_map = {
        BIOME_OCEAN: 0.0,
        BIOME_ICE: 0.01,
        BIOME_TUNDRA: 0.10,
        BIOME_DESERT: 0.20,
        BIOME_MOUNTAIN: 0.25,
        BIOME_TAIGA: 0.60,
        BIOME_GRASSLAND: 1.00,
        BIOME_FOREST: 1.30,
        BIOME_WETLAND: 1.45,
        BIOME_TROPICS: 1.50,
    }
    b_cap = np.zeros((h, w), dtype=np.float32)
    for b_id, cap_val in biome_cap_map.items():
        b_cap[biome == b_id] = cap_val

    # Environmental multipliers
    temp_factor = np.clip(1.0 - 2.8 * ((temperature - 0.62) ** 2), 0.05, 1.15).astype(np.float32)
    moist_factor = (0.35 + 0.65 * moisture).astype(np.float32)
    river_boost = (1.0 + 1.0 * river).astype(np.float32)

    # Polar latitude suppression: high latitude (>70 deg) capacity squashed towards zero
    polar_suppression = np.clip((78.0 - abs_lat) / 16.0, 0.0, 1.0).astype(np.float32)

    capacity = (b_cap * temp_factor * moist_factor * river_boost * polar_suppression).astype(np.float32)
    capacity[water] = 0.0
    capacity = np.clip(capacity, 0.0, 3.0).astype(np.float32)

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
        "area": area,
        "capacity": capacity,
        "solar": solar,
    }
