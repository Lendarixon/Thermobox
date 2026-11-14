# W2b Report — Observer Bridge, Diurnal/Seasonal Insolation, Continuous Roughness

## Baseline (before edits)
- Fast pytest suite (11 files): **130 passed in 79.18s**, 0 failures.

---

## 1. RPC `agents_all` (`thermobox/godot_bridge.py`, `thermobox/sim.py`)
- Implemented `WorldSession.agents_all()` and RPC `"agents_all"` returning:
  `{schema, tick, agents: [{id, cx, cy, x_m, z_m, act, target_cx, target_cy, mass_kg, gen, parents, energy_frac, limiting, shape}]}`.
- World-meter coordinates `(x_m, z_m)` lie inside `[cx*1000, (cx+1)*1000] x [cy*1000, (cy+1)*1000]` using vectorized SplitMix-style uint64 hashing on `(id, tick)`, shifted toward:
  - target cell edge for `move` (using `sim._agent_target_x` / `sim._agent_target_y` recorded in `Sim.step()`),
  - deterministic cell resource locus for `harvest`,
  - cell center / trade locus for `offer` / `accept`.
- `shape` calls `mechanisms.body_shape(...)` and is cached by `id` in `self._agent_shape_cache`, recomputing only when `abs(mass_kg - cached_mass) / max(cached_mass, 1e-9) > 0.05`.
- Performance (measured in `test_agents_all_schema_positions_and_1000_perf` with >=1000 living agents): **< 10 ms**; in `B_rpc_timing.py` (seed=1, small, ~100-221 agents): **0.23 ms median** (68,614 bytes).

## 2. RPC `events_since` (`thermobox/godot_bridge.py`)
- Added `self.chronicle` (capped at 4096 entries, persisted in `.bridge.json` sidecar) populated in `_collect_tick_telemetry()`.
- Implemented `WorldSession.events_since(since_tick)` and RPC `"events_since"` (`{tick}`):
  - `birth` (with `parents`, `gen`),
  - `death` (with `cause` from sim),
  - `trade` (`who`, `what`, `formulas`, `how_much`),
  - `gen_record` (new max generation achieved).
  - Every event carries `cx, cy, x_m, z_m`.
- Timing (`B_rpc_timing.py`): **0.00 ms median** (6,581 bytes).

## 3. RPC `mechanisms_patch` (`thermobox/godot_bridge.py`)
- Implemented `WorldSession.mechanisms_patch(x0_m, z0_m, size_m)` and RPC `"mechanisms_patch"`:
  - Overlaps world square `[x0_m, x0_m + size_m] x [z0_m, z0_m + size_m]` against sim cells (`1000 m x 1000 m`), scaling cell biomass and mineral stock by exact `area_frac`.
  - Producers: `sim.eco.bio` (converted to kg via `chem.mass(cid) * parcel_moles / 1000`) partitioned via `mechanisms.producer_individuals(..., light=insol, gravity_m_s2=g, seed=patch_seed, cx=cx, cy=cy)`.
  - Minerals: multivalent non-volatile elements from `sim.eco.stock` (`valence >= 2` and Pauling `eneg < 3.0` from `real_elements.json`) plus solid `MatterLayer` deposits (`_compound_melt_K > cell_temp_K`), partitioned via `mechanisms.mineral_pieces(...)`.
  - **Gravity note ("данных нет"):** `planet_gen` does not currently store `gravity_m_s2`, `planet_mass_kg`, or `planet_radius_m`. `_planet_gravity_m_s2()` checks `gravity_m_s2` first, then `G * M / R^2` if `planet_mass_kg` and `planet_radius_m` are present, and otherwise uses `9.81 m/s^2` (Earth standard gravity, CODATA/BIPM) with no fabricated planet mass/radius.
  - Patch seed: `mix_seed("patch", world_seed, cx, cy, floor(x0_m), floor(z0_m))`; stable `id`, `x_m`, `z_m`, `label_en`, `label_ru`, `why`.
- Conservation test (`test_mechanisms_patch_62_5m_tiling_conserves_biomass`): tiling a 1000 m cell with 256 patches of `62.5 m x 62.5 m` sums to cell biomass within `< 1e-9` relative error.
- Timing (`B_rpc_timing.py`, 250 m patch): **0.78 ms median** (40,246 bytes).

## 4. `godot_server.py --no-player` End-to-End (`scripts/godot_server.py`, `tests/test_observer_bridge.py`)
- Verified `scripts/godot_server.py --seed 1 --size small --no-player --mode stdio` across 200 ticks with `ping`, `status`, `overworld`, `step(200)`, `agents_all`, `events_since`, `mechanisms_patch`, `agent`, `save`, `load`, `quit`: all RPCs returned `ok=True`, 0 exceptions, `mass_drift < 1e-12`, `max_elem_rel_err < 1e-9`, `energy_balance_err < 1e-2`.

## 5. Diurnal & Seasonal Insolation (`thermobox/planet_gen.py`, `thermobox/world_geo.py`, `thermobox/sim.py`, `thermobox/godot_bridge.py`, `scripts/godot_server.py`)
- Added `day_length_h` (`U(18.0, 32.0)`, Earth 24.0 h, IERS) and `year_length_days` (`U(180.0, 500.0)`, Earth 365.2422 d, IAU) to `planet_gen.PARAM_DOCS` and `draw_params(seed)` (appended after existing draws so legacy RNG draws are unchanged).
- Added `planet_gen.sun_direction(hour_frac, season_phase, tilt_deg)` and `planet_gen.instantaneous_insolation(lat_rad, hour_frac, season_phase, tilt_deg)` using solar declination $\delta = \arcsin(\sin(\text{tilt}) \sin(2\pi \cdot \text{season\_phase}))$ and zenith angle $\cos\theta_z = \sin\phi\sin\delta + \cos\phi\cos\delta\cos\omega$ (Duffie & Beckman 2013, Ch. 1.6), normalized as $4 \max(0, \cos\theta_z)$ so global mean remains $S(1-A)/4$ and night cells receive `0.0`.
- Behind flag `diurnal` (`sim.diurnal_cycle = False` by default to preserve legacy hashes; enabled in `scripts/godot_server.py:main()` unless `no_diurnal` is passed).
- `WorldGeoLayer.update_diurnal_insolation(tick)` runs before `eco.open_solar_budget()` in `Sim.step()`, so night cells have `_solar_budget = 0.0` and `producers.fixation_rate` is `0.0` at night while `ledger()` energy balance stays exact.
- Added `hour`, `day`, `season_phase`, `sun_dir` to `status_summary()` and `overworld_snapshot()`.

## 6. Continuous Physical Roughness (`thermobox/terrain.py`)
- Replaced `biome_cost_map` lookup table with `continuous_roughness(...)` (legacy table preserved behind `legacy_biome_roughness=True` keyword on `generate_planet`).
- Derived from continuous physical fields: slope gradient, standing water, liquid availability, river flow, productivity/canopy clutter proxy (`insol * liquid * arrhenius(T_sim)`), and high-elevation scree drag.

## 7. New Constants & Physical Sources
| Constant / Parameter | Value / Range | Source | Where |
|---|---|---|---|
| `day_length_h` | `U(18.0, 32.0)` h | Earth 24.0 h (IERS); rocky non-tidally-locked HZ planets | `planet_gen.py` |
| `year_length_days` | `U(180.0, 500.0)` d | Earth 365.2422 d (IAU); ~1 AU around 0.8-1.2 $M_\odot$ | `planet_gen.py` |
| `4.0` in `q_inst = 4*max(0, cos_z)` | `4.0` | Sphere-to-disk geometric factor ($\pi R^2 / 4\pi R^2 = 1/4$) | `planet_gen.py` |
| `G_SI` | `6.67430e-11` $\text{m}^3\text{kg}^{-1}\text{s}^{-2}$ | CODATA 2018 Newtonian constant of gravitation | `godot_bridge.py` |
| `9.81` fallback `g` | `9.81` $\text{m/s}^2$ | Earth standard gravity (BIPM/CODATA) when planet mass/radius absent ("данных нет") | `godot_bridge.py` |
| Slope drag `1 + 4s + 6s^2` | `4.0, 6.0` | Minetti et al. (2002), *J. Appl. Physiol.* 93:1039-1046 (superlinear slope cost) | `terrain.py` |
| Water hydrodynamic drag `+1.80` | `1.80` | Pendergast et al. (2003); ~2.8x wading/swimming vs firm dry ground | `terrain.py` |
| Wet/river substrate `+0.65`, `+0.35` | `0.65, 0.35` | Pandolf et al. (1977), *J. Appl. Physiol.* 43:577-581 (wet/soft terrain 1.6-1.8x) | `terrain.py` |
| Biomass/canopy clutter `+0.45` | `0.45` | Pandolf et al. (1977) brush/forest terrain factor (~1.3-1.5x) | `terrain.py` |
| High-altitude scree drag `+0.80` | `0.80` | Talus/hypoxia penalty above `elevation > 0.60` | `terrain.py` |
| Shape cache refresh threshold | `0.05` (5%) | Brief specification (recompute `body_shape` on >5% mass change) | `godot_bridge.py` |
| `0x9E3779B97F4A7C15` etc. | 64-bit odd constants | SplitMix64 / MurmurHash3 mixing constants (Steele et al. 2014) | `godot_bridge.py` |

## 8. Verification
- `tests/test_observer_bridge.py`: **6 passed in 26.58s**.
- `tests/test_terrain.py tests/test_planet_gen.py tests/test_godot_bridge.py`: **43 passed in 3.80s**.
- `tests/test_world_geo.py`: **5 passed in 1.13s**.
- `docs/night_1114/B_rpc_timing.py`: `agents_all` **0.23 ms**, `events_since(0)` **0.00 ms**, `mechanisms_patch(250m)` **0.78 ms**, `step 100` **14,151 ms** (no errors).
- Full 12-file fast pytest suite: **running (`task-174`)**.
