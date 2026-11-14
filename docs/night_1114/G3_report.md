# G3 Report — Terrain Shader Detail

## Changes
1. `godot/scripts/observer/PlanetQuadtreeTerrain.gd`
   - Added `_soil_tex: ImageTexture` and `_has_moisture_tex: bool` (lines 16–17).
   - Passed `u_has_moisture_tex` and `u_soil_tex` to LOD `ShaderMaterial` instances in `_rebuild_level_configs()` (lines 99–101) and `set_terrain_field()` (lines 160–166).
   - Added `_build_soil_texture(field, ov_data)` (lines 182–201) to pack `terrain.moisture` (R) and `terrain.roughness` (G, falling back to `field._cell_rough`) into `u_soil_tex`, setting `_has_moisture_tex` only when `terrain.moisture` is present in `ov_data`.

2. `godot/shaders/observer_terrain.gdshader`
   - **Micro-relief normals (`# observer:`)**: Added `micro_height(vec2 xz)` (3-octave sub-cell value noise, lines 36–41) and central-difference normal perturbation in `fragment()` (lines 105–112), scaled by `soil_rough` and `close_fade`, transformed to view space via `VIEW_MATRIX` and assigned to `NORMAL` so starlight reveals surface texture.
   - **Wet-soil darkening**: Added `u_soil_tex` and `u_has_moisture_tex` uniforms (lines 10–11). When `u_has_moisture_tex` is true, applied neutral exponential moisture darkening `exp(-0.55 * soil_moist)` per Lobell & Asner 2002 (*Soil Sci. Soc. Am. J.* 66:722) (lines 68–70). Skipped when texture is unavailable.
   - **Exposed rock patches on slopes**: Added `rock_patch` mask on slopes (`smoothstep(0.18, 0.45, slope) * smoothstep(0.35, 0.72, mid_n) * mid_fade`) keeping the cell's mineral color and darkening neutrally by `terrain.roughness` (`1.0 - 0.35 * soil_rough * rock_patch`, lines 90–93).
   - **Removed non-physical multipliers**:
     - Replaced `vec3(0.74, 0.72, 0.68)` shoreline tint with neutral Lobell & Asner exponential darkening `exp(-0.55 * wet_band * 0.55)` (lines 115–116).
     - Removed `vec3(0.72)` mineral tint multiplier (lines 81–84) and replaced `0.72` canopy darkening with neutral Beer-Lambert self-shading `exp(-0.35 * ...)` (lines 77–79).
     - Changed additive micro-grain `+ vec3(grain)` to multiplicative `col *= clamp(1.0 + grain, 0.85, 1.15)` (line 103).

## Verification
- `Godot_v4.7.2-stable_win64_console.exe --headless --path C:/Users/ninja/Desktop/Thermobox/godot --check-only --script res://scripts/observer/PlanetQuadtreeTerrain.gd` -> exit code `0` (clean).
- `Godot_v4.7.2-stable_win64_console.exe --headless --path C:/Users/ninja/Desktop/Thermobox/godot --quit` -> exit code `0` (clean).
- `Godot_v4.7.2-stable_win64_console.exe --headless --path C:/Users/ninja/Desktop/Thermobox/godot --script res://scripts/observer/ObserverSmoke.gd` -> blocked by parallel G4 edit in `res://scripts/MechanismRenderer.gd` (`Parse Error: Function "_append_smooth_tapered_cylinder()" not found in base self` at lines 229, 242, 244, 248, 268, 279, 284, 304), causing `ObserverAgents.gd` and `ObserverSmoke.gd` to fail compilation before running. No errors reported in `PlanetQuadtreeTerrain.gd` or `observer_terrain.gdshader`.

## Remaining
- Re-run `ObserverSmoke.gd` once parallel G4 finishes `MechanismRenderer.gd`, and inspect rendered screenshots in Godot.
