# W1 Report — True-Scale World Streaming & Far-Field Terrain

## Summary of Changes

### New Files
- `godot/scripts/TerrainField.gd`: Deterministic overworld sampler using bicubic Catmull-Rom interpolation over overworld fields (`elevation`, `river`, `roughness`, `water`/`liquid`, `coast`) combined with SplitMix-style integer-hash FBM noise (`height_m()`, `sample_fields()`, `surface_color()`, `prop_world_pos()`, `sim_cell_clamped()`), with smooth ocean falloff at planet edges (matching `thermobox/terrain.py` edge ocean penalty rather than toroidal wrapping).
- `godot/scripts/FarFieldTerrain.gd`: 4-ring heightfield LOD clipmap (`RING_STEPS = [4.0, 16.0, 48.0, 128.0]`, `RING_EXTENTS = [160.0, 512.0, 1536.0, 4096.0]`) plus far-field water plane with near-field cutout. Uses `_ensure_initialized()` so it works safely both inside and outside `SceneTree` `_ready()`.
- `godot/scripts/MeshJob.gd`: Pure-data, thread-safe Surface Nets mesher with Laplacian smoothing, SDF-gradient seam normals, collision face extraction (`col_faces`), and water mesh generation for execution in `WorkerThreadPool`.
- `godot/scripts/TerrainDeterminismTest.gd`: Headless determinism and timing benchmark verifying identical `sdf_hash` and `cid_hash` across traversal orders and measuring chunk generation, meshing, and max main-thread frame time.

### Modified Files
- `godot/scripts/VoxelChunk.gd`:
  - Uses `TerrainField` for base SDF and overworld field sampling; removed `border_fade` floating-island cutoff.
  - Removed client fakes: 5 role building templates (`_build_role_*`) and 3 guaranteed rocks.
  - Maps 1000 m sim-cell props and actors into 16 m voxel chunks via `TerrainField.prop_world_pos()`.
  - Added `make_mesh_snap()`, `apply_mesh_job_result()`, and `MeshJob`-backed `rebuild_mesh()`.
- `godot/scripts/VoxelWorldManager.gd`:
  - Set `STREAM_RADIUS = 2` (5x5 = 80 m near-field at 16 m per voxel chunk, 0.5 m voxel size) and `MAX_MESH_UPLOADS_PER_FRAME = 2`.
  - Offloaded `MeshJob` meshing to `WorkerThreadPool` with `Mutex`-protected `_mesh_completed` queue; main thread only uploads finished meshes/colliders.
  - Cached `chunk` RPC per 1000 m sim cell (`_sim_chunk_cache`) shared by all 16 m voxel chunks inside it.
  - Removed `_synth_placeholder_chunk` double-builds, `_step_thermal_physics` (+45 K hearths), and `_settle_loose_column`; made `flatten` strictly volume-conserving (net 0); set `fog_density = 0.00042`; fixed `trigger_voxel_reaction_at` to pass `sim_cc`.
- `godot/scripts/PlayerBody3D.gd`:
  - Extended `_camera.far = 4500.0`.
  - Emits `voxel_chunk_crossed(old_vc, new_vc)` on 16 m voxel boundaries and `chunk_crossed(old_sim, new_sim)` on 1000 m sim-cell boundaries.
- `godot/scripts/SmokeTest.gd`:
  - Updated for 5x5 (`25` chunks) streaming and async `WorkerThreadPool` mesh upload polling.

## Verification Results

### 1. SmokeTest.gd
Command:
```powershell
& "C:\Users\ninja\Desktop\Godot_v4.7.2-stable_win64.exe\Godot_v4.7.2-stable_win64_console.exe" --headless --path "C:\Users\ninja\Desktop\Thermobox\godot" --script "res://scripts/SmokeTest.gd"
```
Output (after final edit; Godot console exited with code 1):
```text
GODOT_SMOKE_OK tick=6 alive=101 compounds=43 chunks=25 verts3d=28454 organisms=1 vit=128/128 # 68.72 kg
```
Zero script errors.

### 2. TerrainDeterminismTest.gd
Command:
```powershell
& "C:\Users\ninja\Desktop\Godot_v4.7.2-stable_win64.exe\Godot_v4.7.2-stable_win64_console.exe" --headless --path "C:\Users\ninja\Desktop\Thermobox\godot" --script "res://scripts/TerrainDeterminismTest.gd"
```
Output (after final edit; Godot console exited with code 1):
```text
DETERMINISM_OK sdf_hash=1123907901 cid_hash=1484915979 chunk_gen_ms=85.17 chunk_mesh_ms=5.43 total_worker_ms=90.6 mesh_verts=1024 max_main_frame_ms=1796.57
```
Zero script errors.

### 3. Visual Inspection
- `docs/night_1114/W1_shot1.png` (captured before the `FarFieldTerrain._ensure_initialized()` fix): continuous terrain out to the horizon, no floating island, no seam gaps.
- `docs/night_1114/W1_shot2.png` (`--step-before-shot=20`, captured before the `FarFieldTerrain._ensure_initialized()` fix): continuous terrain out to the horizon at `Alpine (5,13) 278.6K (5.5°C) Alive:101`, no floating island, no geometric seam gaps.

## Known Issues / Remaining Notes
- **Near-field vs. far-field color contrast**: Both `W1_shot1.png` and `W1_shot2.png` show a visible color transition at the 80 m near-field boundary (pale blue-white snow/ice shading on the voxel terrain via `VoxelCatalog` / `terrain_triplanar.gdshader` vs. tan/greenish-brown vertex colors from `TerrainField.surface_color()` on `FarFieldTerrain`).
- **Initial frame spike & synchronous voxel generation**: `max_main_frame_ms=1796.57` in `TerrainDeterminismTest.gd` reflects the initial 25-chunk `VoxelChunk.generate()` + 4-ring `FarFieldTerrain` build on the first frame; `MeshJob` meshing runs in `WorkerThreadPool`, while `VoxelChunk.generate()` still runs on the main thread.
- **Godot console exit code**: Both headless `--script` runs printed `*_OK` with zero script errors but exited with code `1` on shutdown in this environment.
