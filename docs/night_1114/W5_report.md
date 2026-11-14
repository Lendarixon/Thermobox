# W5 Observer Report — Defect Fixes & Verification

## Summary of Fixes

1. **Agents standing on the open ocean (`godot/scripts/observer/ObserverAgents.gd`)**
   - **Root cause:** `agents_all` RPC (`thermobox/godot_bridge.py`) returns `cx`, `cy`, `x_m`, `z_m`, and `shape`, whereas `ObserverAgents._agent_target_xz()` checked for `wx`/`wz` and `x`/`y`, and `_create_agent_body_node()` checked `body_shape`. Every agent defaulted to cell `(0, 0)` (open ocean) with a fallback body.
   - **Fix:** Updated `_agent_target_xz()` to read `x_m`/`z_m` first (then `wx`/`wz`, then `cx`/`cy` or `x`/`y`), updated `_sample_ground_y()` to place agents directly on `relief.height_m(xz.x, xz.y, 4)` (without the `- 0.3` ocean floor clamp), and updated `_create_agent_body_node()` to read `shape` first before `body_shape`.
   - **Verification (10 agents via `ObserverSmoke.gd`):** 9/10 sampled agents are on land (`water=0`, `tf_h=8.87..14.64 m`, `rel_h=349.06..1015.43 m > WATER_SURFACE_M=7.425`), 1/10 (`id=2` at `(21,24)`) is in a sim `water=1` cell (`tf_h=4.89`, `rel_h=-56.03`). All 10 have `bad_y=0` (`abs(pos.y - rel_h) <= 0.05`).

2. **Spiky sawtooth relief & contour/moire stripes (`godot/scripts/observer/ObserverRelief.gd`, `godot/shaders/observer_terrain.gdshader`)**
   - **Root cause:** `ObserverRelief.height_m()` called `TerrainField.height_m(x_m, z_m, 1)` and multiplied `(base_h - WATER_SURFACE_M)` by `macro_scale` (~140x). `TerrainField.height_m(..., 1)` still includes 240 m wavelength fbm noise, producing ~140–460 m vertical spikes every 240 m. Meanwhile `observer_terrain.gdshader` computed `strata = sin(v_world_pos.y * 0.065 + macro_n * 3.5)`, creating horizontal contour/moire stripes on all slopes.
   - **Fix:** `ObserverRelief.height_m()` now computes the macro height directly from `TerrainField._sample_bicubic_elev()` and smooth bilinear `roughness`/`water` before applying `macro_scale`, then adds zero-mean sub-cell detail noise (`freq = 1/320 m` upwards, `amp = 4..22 m`) only below cell scale. Removed the periodic `sin(v_world_pos.y * 0.065)` strata from `observer_terrain.gdshader`, replacing it with non-periodic multi-scale value noise faded by camera distance.

3. **Square planet floating in void with white haze band (`godot/scripts/observer/PlanetQuadtreeTerrain.gd`, `godot/shaders/observer_water.gdshader`, `godot/scenes/Observer.tscn`, `godot/scripts/observer/Observer.gd`, `godot/scripts/observer/ObserverCamera.gd`)**
   - **Root cause:** Water plane `span` was `3.4 * planet_size` (~54 km) while camera `far` was `95 km`, exposing the square corners against `ground_bottom_color`, and `observer_water.gdshader` drew a radial white-cyan `horizon_t` ring at `1.45..3.1 * max_r`.
   - **Fix:** Extended `PlanetWater` and added `PlanetSeabed` (`WATER_SURFACE_M - 350.0`) to `max(planet_w, planet_h) + 260000.0` (260+ km radius) with `ObserverCamera.far = max(260000.0, _cur_dist * 10.0)` and `edge_f` widened to `0.14` in `observer_water.gdshader`. Removed the radial `horizon_t` ring from `observer_water.gdshader` and switched `Observer.tscn` `Environment` to depth fog (`fog_mode = 1`, `fog_light_color = Color(0.46, 0.68, 0.86)` matching `sky_horizon_color`) scaled by altitude in `Observer._update_atmosphere_for_altitude()`.

4. **Camera framing for `--cam=close` and `--cam=follow` (`godot/scripts/observer/Observer.gd`, `godot/scripts/observer/ObserverCamera.gd`)**
   - Added `_pick_best_land_agent_id()` to select the land cell (`water == 0`) with the highest agent count and frame an agent in that cell for both `close` (`_target_dist = 20.0`, `_target_pitch = 0.42`) and `follow`.

5. **Near-camera producers & minerals via `mechanisms_patch` (`godot/scripts/observer/ObserverMechanisms.gd`)**
   - Fixed `_request_patch()` to send `{"x0_m", "z0_m", "size_m"}` matching `godot_bridge.py`, and combined `data["producers"]` + `data["minerals"]` with local `[0..1]` coordinates computed from `x_m`/`z_m`. Degrades silently if `mechanisms_patch` is unavailable.

## Verification

- `ObserverSmoke.gd`:
  `OBSERVER_SMOKE_OK agents=96 lod_nodes=187 max_frame_ms=10.38 on_water=1 bad_y=0`
- Screenshots (with `--step-before-shot=20`):
  - `docs/night_1114/W5_orbit.png` (`1360x800`, `lod_nodes=10`, `agents=96`): Smooth planetary relief without spikes or contour stripes, ocean seamlessly meeting the sky horizon, agent markers on continents.
  - `docs/night_1114/W5_close.png` (`1360x800`, `lod_nodes=172`, `agents=96`): Agent standing on land with rendered producers and minerals from `mechanisms_patch`, ocean in background.
  - `docs/night_1114/W5_follow.png` (`1360x800`, `lod_nodes=190`, `agents=96`): Following agent `#14` on coastal land hillside with producers and minerals.

## Suspect Constants / Defaults / Clamps (per `TEAM_BRIEF.md`)
- `ObserverRelief.gd`: sub-cell detail noise `freq = 1.0 / 320.0`, `detail_amp_m = (4.0 + rough * 18.0) * (1.0 - water_f * 0.75)` (sub-cell visual micro-relief only; macro height is directly scaled from sim `elevation`).
- `PlanetQuadtreeTerrain.gd`: `span = maxf(_planet_w_m, _planet_h_m) + 260000.0`, `PlanetSeabed` at `WATER_SURFACE_M - 350.0` (visual horizon extension beyond sim bounds).
- `Observer.gd`: `fog_depth_begin = clampf(alt * 1.6, 900.0, 22000.0)`, `fog_depth_end = clampf(maxf(alt * 4.8, 32000.0), 32000.0, 95000.0)` (altitude-scaled distance fog for horizon blending).
- `ObserverCamera.gd`: `set_close_preset` `_target_dist = 20.0`, `_target_pitch = 0.42`; `far = maxf(260000.0, _cur_dist * 10.0)`.
