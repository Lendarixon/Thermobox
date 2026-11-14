# W4 Report — Constructivist Object Model (`thermobox/mechanisms.py` & `MechanismRenderer.gd`)

## 1. Summary
Replaced type/archetype-based trees, rocks, and exosuit bodies with a pure physical-mechanism pipeline:
- **Python (`thermobox/mechanisms.py`)**: Pure, stateless, SplitMix64-deterministic functions deriving producer individuals, mineral pieces, organism body geometry, and causal labels from mass, compound composition, `chem.properties`, irradiance, and surface gravity.
- **Tests (`tests/test_mechanisms.py`)**: 6/6 tests passing (mass conservation to `1e-9` rel, determinism & call-order independence, gravity & stiffness monotonicity, alien chemistry without C/H2O, body scaling, causal descriptions).
- **Godot 4 (`godot/scripts/MechanismRenderer.gd`)**: Flat-shaded low-poly procedural mesh builder with quantized `MultiMeshInstance3D` bucketing for 500+ producers/minerals and articulated capsule bodies (no spacesuit).
- **Demo & Screenshot (`godot/scripts/MechanismDemo.gd`, `docs/night_1114/W4_demo.png`)**: Rendered 534 mechanism records (531 MultiMesh instances across 9 buckets + 3 bodies) in Godot 4.7.2.

---

## 2. Physics Formulas & Sources

### 2.1 Producer Mass Partitioning
- **Source**: Yoda et al. (1963) self-thinning law / West–Brown–Enquist metabolic stand scaling ($N(m) \propto m^{-\alpha}$).
- **Formula**: Cell biomass $M_{\text{cell}}$ is partitioned into $n = \text{clamp}(\text{round}(1 + 3.2 \ln(1 + M_{\text{cell}}) \cdot (0.5 + 0.5 \min(2, L))), 1, 24)$ individuals with rank weights $w_k = (k + 1)^{-1.5} \cdot u_k$, normalized so $\sum_k m_k = M_{\text{cell}}$ exactly (residual adjusted on $m_0$).

### 2.2 Self-Supporting Height Limit (Elastic Buckling)
- **Source**: Greenhill, A. G. (1881), *"Determination of the greatest height consistent with stability that a vertical pole or mast can be made, and of the greatest height to which a tree of given proportions can grow"*, *Proc. Cambridge Phil. Soc.* **4**, 65–73.
- **Formula**: Critical self-weight buckling height of a uniform cylinder ($I/A = r^2 / 4$, $C_{\text{GH}}^3 = 7.837 / 4$):
  $$h_{\text{crit}} = \left(\frac{7.837}{4} \frac{E \, r^2}{\rho \, g}\right)^{1/3}$$
  Eliminating $r^2$ via stem mass $m_{\text{stem}} = f_{\text{stem}} m = \rho \pi r^2 h$:
  $$h_{\max} = \left(\frac{7.837 \, f_{\text{stem}}}{4 \pi} \frac{E \, m}{\rho^2 \, g}\right)^{1/4}$$
  Yields strict physical monotonicity: $h_{\max} \propto g^{-1/4}$, $h_{\max} \propto E^{1/4}$, $h_{\max} \propto m^{1/4}$, $h_{\max} \propto \rho^{-1/2}$.
- **Stem & Crown Geometry**:
  - `stem_radius_m` $= \sqrt{m_{\text{stem}} / (\rho \pi h)}$.
  - `crown_radius_m` from porous canopy volume $V_{\text{crown}} = m(1 - f_{\text{stem}}) / (0.08 \rho)$, widened by irradiance $L$.
  - `branching` $= \text{clamp}(\text{round}(3.5 L \ln(1 + h / 0.4) (0.7 + 0.6 \cdot \text{hardness})), 0, 8)$.

### 2.3 Compound Property Fallback (Documented Assumption)
When `props` provides normalized `[0, 1]` `chem.properties(cid)` vectors without explicit SI `youngs_modulus_Pa` or `density_kg_m3`:
- $\rho = 250 + 2250 \cdot \text{density}_{01}\;\text{kg/m}^3$ (organic tissue to silicate).
- $E = 10^6 \exp(9.21 \cdot \text{hardness}_{01} + 1.5 \cdot \text{stability}_{01})\;\text{Pa}$ (~1 MPa soft gel to ~45 GPa stiff structural polymer/silicate).
- Surface RGB is the complementary hue of an absorption-band proxy (`0.45 * energy_yield + 0.35 * threshold + 0.20 * stability`), never hardcoded chlorophyll green.

### 2.4 Mineral Pieces & Cleavage
- Equivalent diameter $d = (6 m / (\pi \rho))^{1/3}$ with $\rho = 1200 + 3300 \cdot \text{density}_{01}\;\text{kg/m}^3$ (unless `density_kg_m3` is provided).
- Cleavage habit (`prismatic`, `conchoidal`, `tabular`, `cubic`, `granular`) and axial anisotropy `[ax, ay, az]` are derived from `hardness`, `stability`, and `threshold`.

### 2.5 Body Shape (No Spacesuit)
- Effective body density $\rho_{\text{body}} = 950 + 400 \cdot f_{\text{struct}}\;\text{kg/m}^3$, characteristic length $L_0 = (m / \rho_{\text{body}})^{1/3}$.
- Slenderness scales with `structural_fraction` and `G_SPEED`; `n_supports` $\in \{2, 4, 6\}$ increases when load index $(m/70)^{0.35} / (0.4 + f_{\text{struct}} + 0.2 g_{\text{str}})$ exceeds stability thresholds.

---

## 3. API Reference

### `thermobox/mechanisms.py`
- `producer_individuals(cell_bio_mass_kg, tissue, props, light, gravity_m_s2, seed, cx, cy) -> list[dict]`
- `mineral_pieces(stock_by_cid_kg, props, seed, cx, cy) -> list[dict]`
- `body_shape(body_elements_kg, genome=None) -> dict`
- `describe_entity(record) -> {"label_en": str, "label_ru": str, "why": list[str]}`

### `godot/scripts/MechanismRenderer.gd` (`class_name MechanismRenderer`)
- `render_records(records: Array, cell_size_m: float = 16.0, terrain_height_fn: Callable = Callable()) -> void`
- `build_producer_mesh(rec: Dictionary, unit_height: bool = false) -> ArrayMesh`
- `build_mineral_mesh(rec: Dictionary, unit_size: bool = false) -> ArrayMesh`
- `build_body_node(rec: Dictionary) -> Node3D`
- `clear() -> void`

---

## 4. Verification Output

### Python Unit Tests
Command:
```powershell
$env:PYTHONIOENCODING="utf-8"; $env:PYTHONPATH="C:\Users\ninja\Desktop\Thermobox"; venv\Scripts\python.exe -m pytest -v tests/test_mechanisms.py
```
Output:
```text
Desktop/Thermobox/tests/test_mechanisms.py::test_producer_mass_conservation PASSED [ 16%]
Desktop/Thermobox/tests/test_mechanisms.py::test_mineral_mass_conservation PASSED [ 33%]
Desktop/Thermobox/tests/test_mechanisms.py::test_determinism_and_order_independence PASSED [ 50%]
Desktop/Thermobox/tests/test_mechanisms.py::test_gravity_and_strength_monotonicity PASSED [ 66%]
Desktop/Thermobox/tests/test_mechanisms.py::test_alien_chemistry_without_c_h2o PASSED [ 83%]
Desktop/Thermobox/tests/test_mechanisms.py::test_body_shape_scaling_and_genome PASSED [100%]
6 passed in 0.22s
```

### Godot 4.7.2 Demo & Screenshot
Command:
```powershell
Godot_v4.7.2-stable_win64_console.exe --path C:\Users\ninja\Desktop\Thermobox\godot --script res://scripts/MechanismDemo.gd
```
Output:
```text
MECHANISM_RENDERED records=534 multimesh_buckets=9 multimesh_instances=531 bodies=3
MECHANISM_DEMO_SHOT=C:/Users/ninja/Desktop/Thermobox/docs/night_1114/W4_demo.png err=0 size=1360x800
```
Screenshot saved at `docs/night_1114/W4_demo.png` (534 records: gravity/stiffness/alien-chem producers, 5 cleavage mineral habits, 2/4/6-support capsule bodies, and a 520-plant MultiMesh grove).

---

## 5. Integration Guide (`reconstruct_chunk` & W1 Streaming)

### 5.1 `thermobox/godot_bridge.py` (`reconstruct_chunk`)
1. Replace `_chunk_prop_counts` + hardcoded `flora`/`rock` loops (`godot_bridge.py:737-774`) with:
   - Call `producer_individuals(bio_initial, {food_cid: 1.0}, chem.properties, light=insol, gravity_m_s2=gravity, seed=world_seed, cx=cx, cy=cy)` for cell biomass.
   - Call `mineral_pieces(mineral_stock_kg, chem.properties, seed=world_seed, cx=cx, cy=cy)` for solid `eco.stock` / `MatterLayer` pools.
2. Map each returned record's `pos_local` (`[0, 1)^2`) to `(lx, ly)` in `[0, grid_size)` and store the full mechanism dict inside `props` (preserving `prop_id`, `kind`, `cid`, `mass_kg`, and `deltas` mass accounting in `conservation`).
3. In `derive_agent_stats` / `chunk` actor serialization, attach `body_shape(body_elements_kg, genome)` as `actor["body_shape"]`.

### 5.2 W1 Streaming & Godot Client (`VoxelChunk.gd` / `VoxelWorldManager.gd`)
1. Remove `_build_procedural_rocks` (`VoxelChunk.gd:1205-1269`) and `_build_procedural_flora` (`VoxelChunk.gd:1271-1369`) from terrain SDF baking.
2. Attach a `MechanismRenderer` child per streamed zone/chunk (or global zone manager in W1).
3. On chunk/zone load, pass `chunk_data["props"]` to `mechanism_renderer.render_records(props, zone_size_m, terrain_height_fn)` so terrain heightfield/voxels stay clean and all 500+ props render via `MultiMeshInstance3D` buckets without blocking `WorkerThreadPool` meshing.
4. For interactive harvesting/mining, attach lightweight `StaticBody3D` / `Area3D` bounds per interactive prop (or spatial hash lookup against `props`) that routes `harvest_flora` / `take_drop` through `delta_journal` and `Sim` conservation.
