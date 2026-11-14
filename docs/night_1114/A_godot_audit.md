# Thermobox Godot 4 Client Audit: Chunk System & Constructivism

**Scope**: Deep audit of `C:/Users/ninja/Desktop/Thermobox/godot/` and its Python bridge `thermobox/godot_bridge.py`, verified against `docs/night_1114/TEAM_BRIEF.md` and `docs/ENGINE_HANDOFF.md`.  
**Baseline checks run (no code modified)**:
- Headless smoke test (`SmokeTest.gd`): `GODOT_SMOKE_OK tick=6 alive=101 compounds=43 chunks=9 verts3d=19779 organisms=1 vit=128/128 # 68.72 kg`
- Visual capture (`A_shot.png`): `SCREENSHOT_SAVED=C:/Users/ninja/Desktop/Thermobox/docs/night_1114/A_shot.png err=0` (48×48 m 3×3 island floating in empty sky, coarse 0.5 m Surface Nets spikes, humanoid robot organism, hardcoded Earth-formula hotbar).

---

## 1. How the Chunk System Works Now

### Data Flow & Mapping to the Simulation
1. **Bootstrap**: `Main.gd` connects `BridgeClient.gd` (TCP JSON-line RPC over `StreamPeerTCP`, auto-launching `scripts/godot_server.py` at `BridgeClient.gd:1-184`) and requests `"compounds"` and `"overworld"`. `VoxelCatalog.load_from_bridge()` caches compound metadata, while `VoxelWorldManager.reset_for_new_world()` initializes world bounds and calls `ensure_stream_around()`.
2. **Scale & Coordinate Mapping**:
   - `VoxelChunk.gd:4-8` defines `VOXEL_SIZE = 0.5`, `CHUNK_W = 32`, `CHUNK_H = 40`, `CHUNK_D = 32`, `WATER_Y = 14`. Each chunk is **16 m × 20 m × 16 m** (33×41×33 SDF vertices).
   - `VoxelWorldManager.gd:1140` clamps chunk coordinates directly to overworld grid bounds (`if nx >= 0 and nx < world_w and ny >= 0 and ny < world_h`). Because each Python simulation cell represents **1 km × 1 km** (`TEAM_BRIEF.md:31`), the client maps **1 km² of simulation onto a single 16 m × 16 m chunk** (a 62.5× linear / 3,906× areal compression). An entire 16×16 km planet is compressed to 256 m × 256 m.
3. **Streaming Window (`3×3`)**:
   - `VoxelWorldManager.gd:7` sets `STREAM_RADIUS = 1`, keeping at most **9 chunks (48 m × 48 m)** loaded around `PlayerBody3D` (`PlayerBody3D.gd:88` sets `_camera.far = 180.0`).
   - When `PlayerBody3D` crosses a 16 m boundary (`chunk_crossed` signal), `VoxelWorldManager.gd:1064-1065` calls `ensure_stream_around()`, while `Main.gd:1067-1073` fires a **second, duplicate** `"chunk"` RPC for `new_chunk`.
   - In `ensure_stream_around()` (`VoxelWorldManager.gd:1158-1195`), each newly entered chunk is immediately populated with `_synth_placeholder_chunk()` (`1166`), built and meshed synchronously (`1185, 1195`), while an async `"chunk"` RPC is sent (`1170`). When the RPC returns (`1173-1183`), `_build_chunk_from_cache(..., true)` **overwrites and re-meshes** the chunk and its neighbors.
4. **Chunk Construction (`VoxelChunk._generate_voxels`)**:
   - **Pass 1 (SDF)**: Generates base terrain heightfield from overworld elevation/biome + FBM noise, carving river channels and water basins.
   - **Pass 2 (Compounds & Temp)**: Assigns compound IDs (`cids`) and temperatures (`temps`) per voxel using `_pick_crust_and_top_cids()` (`VoxelChunk.gd:463-520`).
   - **Pass 3 (Props & Structures)**: Stamps mineral deposits, procedural rocks (`VoxelChunk.gd:1205-1232`), procedural flora (`1235-1369`), and role-based structures (`1098-1201`) **directly into the terrain `sdfs`/`cids` array**.
   - **Pass 4 (Edits)**: Replays client-side `_voxel_edits` (`VoxelWorldManager.gd:24`) on top of regenerated voxels.
5. **Meshing, Seams & Collision**:
   - `VoxelChunk.gd:1855` (`rebuild_mesh`) runs **Surface Nets** on the main thread in GDScript over `32×39×32` cells, plus ghost seam cells sampling `nx_p` / `nz_p` neighbor chunks (`1942-2068`), Laplacian vertex smoothing (`2203`), finite-difference SDF gradient normals (`2272-2296`), `ConcavePolygonShape3D.set_faces(col_faces)` (`2320-2322`), and `_rebuild_water_mesh()` (`2326`).
   - River/water borders force `border_fade` to `0.0` at `sx == 0` or `CHUNK_W` (`VoxelChunk.gd:605, 624-636`), and SDF stamps clamp `x, z` to `[1, CHUNK_W-1]` (`648-653, 820-825, 865-870, 910-915, 943-948`).
6. **Persistence**:
   - Unloading a chunk calls `old_ch.queue_free()` (`VoxelWorldManager.gd:1150`), discarding `sdfs`/`cids`/`temps`. Edits live only in `_voxel_edits` in memory (never pruned on unload) and are saved locally to `quicksave.npz.voxel.json` (`Main.gd:2127`). Python's `WorldSession` maintains a separate `delta_journal` (`thermobox/godot_bridge.py:895, 987`) that is never synchronized with `_voxel_edits`.
7. **Per-Frame & Periodic Costs**:
   - `Main.gd:803` runs `world.player.raycast_aim(...)` every frame in `_process`.
   - `VoxelWorldManager.gd:916-1013` (`_step_thermal_physics`) ticks every `0.25s`, iterating up to 240 active cells and calling synchronous `rebuild_mesh()` / `rebuild_mesh_if_dirty()` (`1005-1012`).
   - `terrain_triplanar.gdshader:178-187` evaluates `eval_geo_relief` 4× per fragment (base + 3 finite-diff taps, each running 4× `fbm3` + 27-tap `worley3d`).

---

## 2. Defects Ranked by Severity

### Critical
1. **62.5× Scale Mismatch & Floating-Island World Edge** (`VoxelChunk.gd:4-8`, `VoxelWorldManager.gd:7, 1140`, `PlayerBody3D.gd:88`):
   - `1 km × 1 km` sim cells map 1:1 to `16 m × 16 m` chunks, and `STREAM_RADIUS = 1` loads only `48 m × 48 m` against a `180 m` far plane. As seen in `A_shot.png`, the world terminates abruptly in mid-air 24 m from the player with no far-field terrain.
2. **Conservation & Accounting Violations** (`VoxelWorldManager.gd:466, 470, 522-565, 618`, `Main.gd:950-970, 1039-1054`):
   - `sculpt_sphere_at_world("dig")` yields `moles = clampf(carved_count * 0.25, 0.25, 4.0)` regardless of compound molar mass/density, and `Main.gd:1039-1054` calls `matter_pickup` without recording a terrain delta in Python `delta_journal`.
   - `sculpt_sphere_at_world("flatten")` (`522-565`) creates and destroys terrain infinitely with **zero** matter cost or yield.
   - `break_voxel_at_world` (`618`) always emits `1.0` mole; `Main.gd:950-970` (`build`) sculpts a whole multi-voxel sphere while deducting `qty: 1.0` mole.
3. **Split-Brain Persistence (`_voxel_edits` vs `delta_journal`)** (`VoxelWorldManager.gd:24, 1150`, `Main.gd:2127`, `godot_bridge.py:895, 987`):
   - Terrain edits never reach `delta_journal`, and `delta_journal` does not drive `_voxel_edits`. Loading a save on a different client or re-entering a cell via Python loses or desyncs geometry.

### High
4. **Main-Thread Meshing & Collision Hitches** (`VoxelChunk.gd:1855, 2203, 2272-2326`, `VoxelWorldManager.gd:296-301, 1005-1012, 1212`, `PlayerBody3D.gd:310`):
   - Surface Nets + smoothing + gradient normals + `ConcavePolygonShape3D` bake run 100% synchronously on the main thread: on every chunk spawn, on every `0.13s` sculpt drag tick (up to 4 chunks), on every `0.25s` thermal tick, and across **all 9 chunks simultaneously** when `compounds` arrives (`VoxelWorldManager.gd:1212`).
5. **Placeholder Popping & Duplicate RPCs** (`VoxelWorldManager.gd:1064-1065, 1158-1195`, `Main.gd:1067-1073`):
   - Chunks are built and meshed from `_synth_placeholder_chunk`, then torn down and re-meshed when `"chunk"` RPC completes. Crossing a chunk border also triggers a duplicate `"chunk"` request from `Main.gd:1069`.
6. **Client-Only Fake Physics & AI** (`VoxelWorldManager.gd:622-655, 916-1013`, `VoxelChunk.gd:203-204, 1228-1232, 2617, 2726-2780`):
   - Thermal diffusion (`_step_thermal_physics`), eternal `+45 K` hearth heat sources (`953-956`), arbitrary `273.15 K / 400.0 K` phase thresholds (`VoxelChunk.gd:203-204`), sand gravity (`_is_loose_granular`), 3 guaranteed fake rocks (`1228-1232`), and NPC patrol loops (`update_actor_animations`) all run purely on the client, uncoupled from Python `Sim`.
7. **Unreachable Prop Harvesting** (`VoxelChunk.gd:1205-1369`, `Main.gd:1092-1112`):
   - Rocks and flora are baked into the terrain SDF without `StaticBody3D` `pick_kind` metadata, so `raycast_aim` always returns `kind == "voxel"` and `_harvest_picked_prop` is dead code for rocks/flora (only actors set `pick_kind = "actor"` at `VoxelChunk.gd:2590`).

### Medium
8. **Chunk Border Seams & River Flattening** (`VoxelChunk.gd:605, 624-636, 1942-2068`):
   - `border_fade` flattens rivers/water at chunk edges, and missing neighbor chunks (`nx_p == null`) leave open border skirts until neighbors load and force a re-mesh.
9. **Unbounded `_voxel_edits` Memory Growth** (`VoxelWorldManager.gd:24, 1150`):
   - Chunks are freed on unload, but `_voxel_edits` entries are never evicted or compacted.
10. **Heavy Per-Frame Fragment & Raycast Cost** (`Main.gd:803`, `terrain_triplanar.gdshader:178-187`):
    - Raycasting every frame in `_process` plus 4× `eval_geo_relief` (with 27-tap `worley3d`) per terrain pixel wastes GPU/CPU budget.

---

## 3. Feature Inventory

| Feature / Binding | Implementation | Status |
|---|---|---|
| Movement, jump, orbit camera (`WASD`, `Space`, Mouse) | `PlayerBody3D.gd` | **Works** (liquid waist check, step-up, `VOXEL_REACH_M = 6.2`) |
| Dig / Break (`LMB`) | `VoxelWorldManager.gd:466`, `Main.gd:1039-1054` | **Partial / Fake math** (non-conservative fixed mole clamp, no `delta_journal` write) |
| Place / Build (`RMB`) | `Main.gd:950-970` | **Partial / Fake math** (sculpts multi-voxel sphere for 1.0 mole) |
| Flatten sculpt (`X` mode) | `VoxelWorldManager.gd:522-565` | **Fake** (client-only infinite matter creation/destruction) |
| Reaction trigger (`R`) | `VoxelWorldManager.gd`, `SmokeTest.gd` | **Partial** (calls `voxel_react` RPC, client visuals decoupled from SDF mass) |
| Hotbar `1..9` & compound selection | `Main.gd:1167-1177` | **Partial** (works for selection, but populated via hardcoded Earth formula priority list) |
| `[B]` Neighbors / Cell modal | `Main.gd` | **Works** (displays cell agents/compounds from bridge) |
| `[Tab]` Science / Compounds modal | `Main.gd`, `VoxelCatalog.gd` | **Partial** (displays compounds, but melt/boil/colors fall back to hardcoded Earth tables) |
| `[E]` Lab / Synthesis modal | `Main.gd` | **Works** (RPC-backed) |
| `[M]` Overworld Map modal | `Main.gd`, `OverworldView.gd:1-100` | **Works** (2D grid with zone colors, player/selected cell markers, click-to-select) |
| `[N]` Chronicle / Events modal | `Main.gd` | **Works** (displays sim log) |
| `[F2]` Survival / Sandbox toggle, `[Enter]` Run/Pause, `[T]` Day/Night, `1x` speed | `Main.gd` | **Works** (`[T]` is visual client lighting; `[Enter]`/`1x` drive bridge `step`) |
| `[Esc]` Pause / Save / Load / New World | `Main.gd:2127` | **Partial** (saves `.npz` + local `.voxel.json`; client voxel edits diverge from Python `delta_journal`) |
| `[F1]` Help modal | `Main.gd` | **Works** |
| Flora / Rock raycast harvesting | `Main.gd:1092-1112`, `VoxelChunk.gd:1205-1369` | **Broken** (SDF-baked props have no `pick_kind` collider metadata) |

---

## 4. Violations of Constructivism & "Everything from Physics"

1. **Hardcoded Earth Chemistry & Phase Tables** (`VoxelCatalog.gd:27, 29, 399, 441, 600-774, 813-847`):
   - `SOLVENT_FORMULAS`, `DEFAULT_ELEMENTS`, `_derive_melt_point_K`, `_derive_boil_point_K`, `_default_element_spec`, `_element_palette_color`, and `_derive_compound_color` hardcode Earth formulas (`H2O`, `NH3`, `CH4`, `SiO2`, `C2H6O`) and arbitrary thresholds instead of deriving optical/phase properties solely from bridge-supplied molecular descriptors (`molar_mass`, `bond_polarity`, `band_gap`, `phase_diagram`).
2. **Hardcoded Strata & Hotbar Priority Lists** (`VoxelChunk.gd:463-520`, `Main.gd:1167-1177`):
   - `_pick_crust_and_top_cids` sorts compounds into fixed roles (`bedrock`, `sub`, `top_land`, `sand`, `trunk`, `leaf`) using Earth formula arrays (`["CH2O", "C2H4O", ...]`, `["C2", "C", ...]`). `Main.gd:1167-1177` initializes hotbar slots from a hardcoded Earth list (`Si2`, `CH2O`, `C2`, etc.).
3. **5 Hardcoded Architectural Structure Templates** (`VoxelChunk.gd:1098-1201`):
   - Structures are switched on `role` string (`"store"` → geodesic dome silo; `"defend"` → slanted rampart wall; `"move"` → arched causeway; `"react"` → heated torus hearth; `"harvest"` → twin-arched gateway) rather than constructed from actual deposited mass, structural strength, and heat-flow geometry.
4. **Archetype Templates for Flora & Rocks** (`VoxelChunk.gd:1205-1369`, `godot_bridge.py:688-882`):
   - `_build_procedural_flora` stamps a fixed Earth-tree template (3 roots + 2-segment trunk + 2–3 branches + ellipsoid canopies) and `_build_procedural_rocks` stamps a fixed boulder + crystal rib (plus 3 guaranteed fake rocks). Neither derives morphology from tissue composition, gravity, or mineral crystal habit.
5. **Fixed Humanoid Exosuit Organism** (`VoxelOrganism.gd:8-24, 114-537, 595-638`, `VoxelChunk.gd:2783-2788`):
   - Every organism is built with the exact same astronaut-exosuit anatomy (pelvis, chest carapace, pauldrons, visor dome, antennae, 2 arms, 2 legs) and 5 hardcoded animation branches over 15 `_ACTION_ID_NAMES`, ignoring actual body-plan composition, limb count, or metabolic/locomotion traits.
6. **HUD Violates Reverse-TRPG Format** (`A_shot.png`, `TEAM_BRIEF.md:11`):
   - `SmokeTest.gd` logs `vit=128/128 # 68.72 kg`, but the live HUD top-right (`A_shot.png`) still renders `HP 100% • 18637.2 кДж • 68.7 кг` instead of `x/128 # y` with no exposed `HP %`.

---

## 5. Proposed Replacement Chunk Architecture & 3–4h Plan

### Target Architecture (Holographic Boundary + Two-Tier LOD)
1. **Two-Tier World Representation**:
   - **Far-Field Terrain (0–2 km+)**: A GPU/CPU **heightfield clipmap** (3–4 nested rings, e.g. 64×64m, 128×128m, 512×512m, 2048×2048m) sampled directly from the deterministic Python overworld/elevation/biome fields (`world = f(seed, chem, coords)`). Eliminates the 48 m floating-island cutoff while keeping `1 km` sim cells at true scale (or configurable local-scene scale).
   - **Near-Field Editable Voxels (e.g. 96×96 m active bubble)**: `32×32×32` chunks at `0.5 m` (16 m) stored as deterministic base SDF `f(seed, chem, world_pos)` **plus** sparse `delta_journal` overrides. No `_synth_placeholder_chunk`: base terrain is deterministic on-demand; bridge RPCs deliver only `delta_journal` entries and dynamic actors/deposits.
2. **Async `WorkerThreadPool` Meshing**:
   - Move Surface Nets extraction, normal calculation, and `PackedVector3Array` collision face building into `WorkerThreadPool.add_task()`. Main thread only uploads finished `ArrayMesh` + `ConcavePolygonShape3D` (budgeted 1–2 uploads/frame) — zero sculpt/stream hitches.
3. **Unified `delta_journal` & Strict Mass Conservation**:
   - Every dig/build/flatten/reaction computes exact voxel volume × compound density → molar transfer, validates player/cell inventory first, and sends **one** atomic `chunk_edit` RPC that writes to Python `delta_journal` and updates agent/cell mass in the same step. Remove `_step_thermal_physics` and `_settle_loose_column` from the client; render temperature/phase changes only from bridge state diffs.
4. **Constructivist Props & Mechanisms**:
   - Replace `_build_procedural_flora`, `_build_procedural_rocks`, and 5 role buildings with a **component-mechanism renderer** (`VoxelMechanism.gd` / SDF primitives): objects are records (`mass_by_cid`, `heat_W`, `porosity`, `tensile_kPa`, `attachments`) rendered from their actual material properties and mass, with real `Area3D`/`StaticBody3D` bounds so raycast picking works uniformly.

### 3–4 Hour Implementation Plan

| Step | Files | Changes | Est. |
|---|---|---|---|
| **1. Async Meshing & Seam Fix** | `godot/scripts/VoxelChunk.gd`, `godot/scripts/VoxelWorldManager.gd` | Extract pure-data voxel/mesh builder into a thread-safe helper; dispatch `rebuild_mesh` via `WorkerThreadPool`; remove `_synth_placeholder_chunk` double-build and duplicate `"chunk"` RPC in `Main.gd:1069`; remove `border_fade` river clamping. | 60m |
| **2. Far-Field Clipmap LOD** | `godot/scripts/FarTerrainClipmap.gd` (new), `godot/scripts/VoxelWorldManager.gd`, `godot/scripts/PlayerBody3D.gd` | Add 3-ring heightfield mesh sampling overworld elevation/biome out to `far = 1200.0`; blend seam at near-field `STREAM_RADIUS = 2` (80×80 m) boundary. | 55m |
| **3. Unified `delta_journal` & Conservation** | `thermobox/godot_bridge.py`, `godot/scripts/VoxelWorldManager.gd`, `godot/scripts/Main.gd` | Replace `matter_pickup`/`matter_deposit`/local `_voxel_edits` split with atomic `chunk_delta` RPC; derive moles from `voxel_vol * density / molar_mass`; disable infinite-matter `"flatten"` and client `_step_thermal_physics`. | 55m |
| **4. Constructivist Cleanup & HUD** | `godot/scripts/VoxelCatalog.gd`, `godot/scripts/VoxelChunk.gd`, `godot/scripts/Main.gd` | Remove Earth formula lookup tables & 5 hardcoded building templates; drive hotbar/colors/phase purely from bridge descriptors; expose prop `pick_kind` colliders; fix HUD `HP 100%` → `x/128 # y`. | 50m |

### Acceptance Checks
1. **Smoke & Performance**: `SmokeTest.gd` prints `GODOT_SMOKE_OK` with zero main-thread frame spikes >16.6 ms during chunk streaming or continuous sculpting.
2. **Visual Horizon**: Screenshot (`--screenshot`) shows continuous far-field terrain to the horizon with no floating-island cutoff and no river-border pinching.
3. **Conservation Roundtrip**: Digging $N$ voxels of compound $C$, moving >100 m away (unloading chunk), returning, and reloading save reproduces the exact carved geometry and exact total mass (player + cell + terrain = constant).
4. **Alien Chemistry Test**: Booting with non-Earth compound formulas (no `H2O`/`SiO2`/`CH2O`) populates hotbar, terrain colors, and phase visuals without fallback errors.
