# E — Hardcode / Convention Audit (client + bridge, whole surface)

Scope (read-only; **no code was edited**):
`godot/scripts/*.gd` (26 files), `godot/scripts/ui/*.gd` (8), `godot/shaders/*.gdshader` (5),
`thermobox/mechanisms.py`, `thermobox/godot_bridge.py`, `thermobox/terrain.py`, `thermobox/planet_gen.py`,
`thermobox/producers.py`, `thermobox/decide_energy.py`, plus `ui/goals.py` and `thermobox/matter_effects.py`
where the bridge reads them.

Rule applied (TEAM_BRIEF.md top block): a value is a violation when it is a **table keyed by a name/type**
(`"H2O"`, `"Si"`, `"tree"`, `zone id`), an **Earth formula list**, a **palette keyed by zone/biome/compound**,
a **fixed template** (tree/rock/house/spacesuit body), an **invented goal/reward**, a **threshold or coefficient
chosen for looks**, **client-side physics the sim lacks**, or a **normalized 0..1 property mapped to SI with an
invented range**. Zone *names* are allowed as display labels; zone *ids used as inputs* are not.

Severity: **A** = player-visible or affects what the player can do/see-believe; **B** = internal/plumbing
(no wrong physics shown, but it is still a convention that will fork from the sim).

Baseline facts used below:
- sim cell = 1 km, tick = 1 h (`TEAM_BRIEF.md`), voxel = 0.5 m, chunk = 32×40×32 (`VoxelChunk.gd:4-8`).
- `planet_gen.py` already emits continuous zone coordinates `(T_sim, liquid, insol, elevation)` and
  `label_zones()` is documented display-only; the bridge already ships `temperature_K`, `insol`, `liquid`,
  `zone_label`, `planet.params`, `planet.solvent`, `planet.life`.
- `thermobox/mechanisms.py` already produces constructivist producer/mineral/body records — **and nothing in
  the running game consumes them** (only `MechanismDemo.gd`, a screenshot script, calls `MechanismRenderer`).
  The live world is still built from the old prop/type pipeline (`VoxelChunk._build_procedural_rocks/_flora`).

---

## Summary counts

| Severity | Count |
|---|---|
| A | 81 |
| B | 74 |

Top 8 by damage:
1. `VoxelChunk._build_procedural_flora` — fixed tree template, client-side growth, ignores `mechanisms.producer_individuals`.
2. `VoxelChunk._build_procedural_rocks` — fixed boulder template, mineral cid chosen by hash, not by the cell's stock.
3. `VoxelCatalog` — ~10 name-keyed tables (`SOLVENT_FORMULAS`, `_derive_melt_point_K`, `_default_element_spec`, palettes).
4. `VoxelOrganism` — fixed humanoid "exosuit" body with 68.72 kg fallback and invented trait→geometry maps.
5. `VoxelWorldManager.cycle_day_night` — 3-state day cycle with hardcoded "300 K" label; the sim has no diurnal cycle.
6. `VoxelChunk` water: `WATER_Y = 14` + `273.15 K` freeze test, independent of the planet's actual solvent mp.
7. `ui/goals.py` — "Survive 500 ticks", "Raise a child", "Store N energy", lineage score weights.
8. `TerrainField.surface_color` / `OverworldView.ZONE_COLORS` / `_temp_color` — palettes and Earth temperature anchors.

---

## A. Severity A — player-visible or physics-affecting

| # | file:line | snippet | why it is a convention | consistent replacement |
|---|---|---|---|---|
| A1 | `godot/scripts/VoxelChunk.gd:1131-1203` (`_build_procedural_flora`) | `var h_trunk := clampf(3.6 + minf(qty_f,8.0)*0.45 + variant%3*0.75, 3.6, 7.6)`; 3 root buttresses; `branch_n = 2 + variant%2`; crown ellipsoid `canopy_r = 2.05 if h_trunk>=5.0 else 1.65` | Fixed "tree" template: height, branch count, canopy radius, lean are functions of a hash `variant`, not of mass/composition/gravity. Directly violates "дерево — не class Tree". | Delete the template. Consume `mechanisms.producer_individuals(cell_bio_mass_kg, tissue, chem.properties, light=insol, gravity_m_s2, seed, cx, cy)` → per-individual `height_m`, `stem_radius_m`, `branching`, `crown_radius_m`, `color_rgb`, `pos_local` (already mass-conserving, Greenhill-buckled). Bridge must ship these records per cell (see M1). |
| A2 | `VoxelChunk.gd:1179` | `h_trunk` uses `qty_f` (moles of one compound) as the growth driver | Plant height is not a function of moles of food compound; it is a buckling limit of stem mass. | `height_m` from Greenhill (already in `mechanisms.py:352`). |
| A3 | `VoxelChunk.gd:1069-1126` (`_build_procedural_rocks`) | `rx_rad = 1.45 + variant%3*0.25`, `ry_rad`, `rz_rad`, capsule rib `0.82/0.42`; `r_cid = mineral_pool[absi(chunk_seed + ridx*17) % pool.size()]` | Boulder shape is a template; the rock's **composition** is chosen by a hash over a pool, not by what the cell actually holds. | `mechanisms.mineral_pieces(stock_by_cid_kg, props, seed, cx, cy)` → `size_m`, `cleavage`, `cleavage_axes`, `density_kg_m3`, `color_rgb`; stamp an ellipsoid with `size_m` and axes. Composition must come from `sim.eco.stock[cell]` (see M2). |
| A4 | `VoxelChunk.gd:440-475` (`_build_mineral_pool`) | `if sym == "H" or sym == "O": continue`; `find_cid_by_formula(sym+"2")` then `sym`; `weight = clampi(round(log(1+qty)*0.45),1,5)` | Element→compound lookup table keyed by symbol name, plus an invented "diatomic" convention; weight is a magic log scale. | Derive the mineral species from the cell's actual `chem` compounds that contain that element (bridge: `compounds` per cell with `atoms`), weighted by `stock_moles × molar_mass` (kg). No `sym+"2"` guess. |
| A5 | `VoxelChunk.gd:478-535` (`_pick_crust_and_top_cids`) | `for bio_f in ["CH2O","C2H4O","C2H4O2","C3H6O3","CH4O"]`; `for tf in ["C2","C","C2H4O2","CH4O"]`; `for lf in ["C2H6O","C2H4O","CH2O","C3H6O3"]`; `find_cid_by_formula("Si2")`, `("C2")` | Earth formula lists for soil/topsoil/trunk/leaf, keyed by literal formula strings. | Soil/top/trunk/leaf must be **outputs** of the producer mechanism (tissue composition from `sim.eco.bio_cids` + `chem.properties`) and of the crust mineral record. Bridge ships `tissue` composition per cell; client picks the highest-mass fraction, not a formula. |
| A6 | `VoxelChunk.gd:663-664` | `top_cid = sand_cid if top_solid_y <= 27 else bedrock_cid`; `sub_layer_cid = sand_cid if top_solid_y <= 25` | Strata by absolute voxel height (27/25) — a "sand layer" convention. | Strata from the cell's mineral stock sorted by density/hardness (`chem.properties`), thickness from stock mass / (cell_area × density). |
| A7 | `VoxelChunk.gd:673-679` | `vein_wave = sin(wx*0.29 + y*0.41) + cos(wz*0.31 - y*0.37)`; `if vein_wave > 1.02 or seam_hash < 12` | Ore veins placed by a hand-tuned sine/hash pattern (12 % seam density). | Ore placement from the cell's `mineral` richness field (`terrain["mineral"]`, already in `terrain.py:369`) and `stock`; no client-side vein noise. |
| A8 | `VoxelChunk.gd:615` + `:27` | `is_frozen_water := (col_t < 273.15)`; `WATER_SURFACE_VOXEL_Y = float(WATER_Y)+0.85` | Freeze test hardcodes Earth water's melting point; the planet's solvent may be NH3/HF/CH4/H2S (`planet_gen.choose_solvent`). Water level is a constant `WATER_Y=14` regardless of the cell's `liquid`/`elevation`. | Freeze at `VoxelCatalog.melt_point_K(solvent_cid)` where `solvent_cid` comes from `planet.solvent` (bridge already ships it). Water surface from `terrain["liquid"]` + elevation, not a constant. |
| A9 | `VoxelChunk.gd:1446`, `MeshJob.gd:208` | `amb_uv2 = Vector2(clampf((ambient_temp_k - 200.0)/1000.0, 0.0, 2.0), org_flag)` | Normalized→SI mapping with invented range (200 K offset, 1000 K span) shipped to the shader as a 0..2 UV. | Ship `temp_K` directly (a float per vertex is fine) or normalize by the **planet's** min/max `T_K` from `planet.params`/terrain, not a constant. |
| A10 | `godot/shaders/terrain_triplanar.gdshader:165,236,252` | `temp_k = clamp(v_chem.z*1000.0+200.0, 150.0, 2500.0)`; `if (temp_k < 273.15)`; `if (temp_k > 390.0)`; `heat_norm = (temp_k-390.0)/1100.0` | Decodes the invented 0..2 encoding; freeze at 273.15 K; "incandescence" threshold 390 K and 1100 K span are chosen for looks. | Take `temp_K` from the vertex attribute (A9). Freeze at the planet's solvent mp. Emission from **blackbody** (Planck at `temp_K`, already approximated in the same shader) with the sim's radiant flux, not a 390 K switch. |
| A11 | `godot/scripts/MeshJob.gd:35-43` (`_thermal_color`) | `if temp_k < 273.15: cold_t=(273.15-temp_k)/60.0`; `elif temp_k > 390.0: hot_t=(temp_k-390.0)/800.0` | Duplicate of A10 with different constants (60/800 vs 48/1100) — two palettes that will diverge. | One function; blackbody + solvent-mp phase change. Delete the duplicate. |
| A12 | `godot/scripts/VoxelCatalog.gd:246-266` (`thermal_color`) | `if temp_k < 273.15 … frost "#cbe8ff" *0.62`; `elif temp_k > 400.0 … ember/amber`; `elif temp_k > 330.0 … warm "#e89a56" *0.14` | Third thermal palette with its own thresholds (273.15/330/400). | Same as A11. Delete. |
| A13 | `godot/scripts/VoxelWorldManager.gd:120-145` (`cycle_day_night`) | `_time_of_day = (_time_of_day+1)%3`; returns `"День (300 K)"`, `"Закат (Очи видны)"`, `"Ночь (Факелы и Реакции)"` | An invented 3-state day cycle with a hardcoded planet mean temperature. The sim has **no** diurnal cycle (tick = 1 h, `insol` is annual-mean). The sun angle/colour are picked for looks. | Delete the cycle, or drive it from a real diurnal model added in Python (see M9). Until then: label the sky from `planet.params` (flux, tilt) and the cell's `insol`, and show "no diurnal cycle in sim" honestly. |
| A14 | `VoxelWorldManager.gd:81-118` (`_setup_atmosphere`) | `sky_top_color "#124178"`, `fog_density 0.00042`, `glow_intensity 0.45`, `sun.light_energy 1.12`, `sun.light_color "#fff4dc"`, `sun.rotation_degrees (-50,-34)` | Earth-sky palette and a fixed sun direction; atmosphere/fog density is not derived from the planet's atmosphere. | Sky colour from Rayleigh scattering of the star's **spectrum** (`planet_gen` has the star flux; spectrum must be added — M10); sun direction from `tilt_deg` + latitude; fog density from atmosphere column (greenhouse_K / pressure). |
| A15 | `godot/scripts/VoxelOrganism.gd:97-109` | `mass_kg = 68.72` (player) else `68.72 * lerpf(0.62,1.48,hash)`; `mass_ratio = mass_kg/68.72`; `_mass_scale = clampf(pow(mass_ratio,1/3),0.78,1.35)` | Earth human reference mass hardcoded; body size clamped to a chosen band. | `si.elemental_mass_kg` is always present from the bridge (`godot_bridge.py:639`); on absence show "no data". Scale = `(m/ρ_body)^(1/3)` with `ρ_body` from `body_shape()` (already derived from structural fraction). |
| A16 | `VoxelOrganism.gd:61-540` (whole `build_from_agent`) | fixed humanoid: pelvis torus, chest carapace, pauldrons, "pressurized chemical canister pack", "dome helmet", "visor dome", "antennae", "boot sole", "emitter nozzle" | This is the forbidden **spacesuit body template**: a fixed anatomy regardless of the organism's elements/genome. | Use `mechanisms.body_shape(body_elements_kg, genome)` → `n_supports`, `height_m`, `width_m`, `limb_length_m`, `limb_radius_m`, `torso_*`, `color_rgb` and render with `MechanismRenderer.build_body_node()` (already written, never wired). |
| A17 | `VoxelOrganism.gd:115-118, 306-308, 473-474, 522` | `_leg_len = 0.66*lerpf(0.86,1.18,dex_t)*ms`; `torso_h = 0.58*lerpf(0.90,1.12,0.5*con+0.5*str)`; `head_w = 0.32*lerpf(0.92,1.14,int_t*0.6+con_t*0.4)`; `arm_len = 0.50*lerpf(0.84,1.20,dex)` | Genome trait → body proportion tables with hand-picked ranges ("DEX makes arms longer"). | Proportions from `body_shape` (volume + slenderness from structural fraction); genome enters only through mass/carry, not through invented limb-length ramps. |
| A18 | `VoxelOrganism.gd:87-92` | `_read_trait(trpg, ["STR"], genes, 0, _hash01(aid,11))` … `_hash01(aid,23)` … | Trait read from a TRPG **label** list, falling back to a hash of the agent id — i.e. appearance from a random number when the field is missing. | Read `trpg[abbr].raw` / `.score` by the bridge's own axis names (`_TRPG_GENE_AXES`, `godot_bridge.py:62`); no hash fallback. |
| A19 | `VoxelOrganism.gd:912-1038` (`_build_materials`) | `col_c = Color(0.20,0.23,0.28)`, `col_h`, `col_n`, `col_o`, `col_p`, `col_s`; `chnops_weight = 0.28 if ratios.is_empty() else 0.52`; `shell_col = Color.from_hsv(0.54,0.50,0.62)` for player | Element→colour palette keyed by symbol; player gets a fixed hue. | Compound/element colour from `chem.properties` (the bridge already has `_compound_color` using electronegativity/mass, `godot_bridge.py:288`); body colour from `body_shape.color_rgb`. |
| A20 | `VoxelOrganism.gd:8-24` (`_ACTION_ID_NAMES`) | `0:"IDLE" … 14:"TELL"` | Duplicate action-id table; the bridge already sends `last_action_name` (`godot_bridge.py:669`). When `contracts.py` reorders actions, the client animates the wrong gesture. | Delete; use `last_action_name` only. |
| A21 | `VoxelOrganism.gd:595-638` (`set_walk_phase`, action branch) | `if tag_u.contains("HARVEST")`, `"STORE"`, `"REACT"`, `"EAT"/"CONSUME"`, `"DEFEND"/"SEIZE"` → fixed arm/leg poses | Gesture table keyed by action **name string**. | Gesture from the action's physical target/effort (bridge can ship `action_effort_kJ` and target cid); or at minimum key on the numeric `last_action` id from `contracts.py` via a bridge-provided enum, not a substring match. |
| A22 | `VoxelOrganism.gd:1113-1125` (`_compute_energy_norm`) | `e_kj/4500.0`, `e_raw/150.0`, `return 0.65` | Normalized→SI with invented capacities when `energy_cap_kJ` is missing. | `energy_kJ / energy_cap_kJ` (both shipped); if cap is `null` the sim says "unbounded" → show raw kJ, do not invent a 4500 kJ tank. |
| A23 | `VoxelOrganism.gd:94-95` | `age_norm = clampf(age_ticks/160.0, 0.0, 1.0)` | 160-tick lifespan invented for a head-size ramp. | Lifespan from `G_LONGEV` gene (`genetics.trait`) — the sim already has it; or delete the age-driven head scaling. |
| A24 | `godot/scripts/PlayerBody3D.gd:12-18` | `WALK_SPEED 5.2`, `SPRINT_SPEED 8.4`, `JUMP_VELOCITY 7.5`, `GRAVITY 22.0`, `FLY_SPEED 11.0`, `VOXEL_REACH_M 6.2` | Client-side locomotion physics the sim does not have: the sim moves one **1 km cell per move action** and charges `body_move_work` kJ. The client lets the player walk 5 m/s for free. | Speed from `si.walk_cost_kJ_per_km`, `G_SPEED`, body mass and the **planet's** `g` (add `gravity_m_s2` to the bridge — M3); each metre walked must debit energy via a new `walk` RPC or be purely cosmetic with an explicit "cosmetic" flag. `VOXEL_REACH_M` from body height × arm length, not 6.2. |
| A25 | `PlayerBody3D.gd:299-411` (`_physics_process`) | `spd *= 0.68` in water; `velocity.y = 4.6` swim-up; `GRAVITY*0.25` buoyancy | Invented buoyancy/drag coefficients. | Buoyancy from `ρ_body` vs `ρ_fluid` (both derivable: `body_shape` gives ρ_body, `chem` gives fluid density) — `a = g(1 − ρ_f/ρ_b)`. |
| A26 | `PlayerBody3D.gd:355-358` | `is_h2o: bool = VoxelCatalog.formula(cid) == "H2O"`; `is_soft: hardness < 0.15`; `melted: temp_k >= melt_point_K(cid)` | Literal "H2O" test for swimming; the solvent may be NH3/HF/CH4/H2S. | `cid == solvent_cid` from `planet.solvent`; "liquid" from `VoxelCatalog.is_liquid_at(cid, T)` against the compound's own mp/bp. |
| A27 | `PlayerBody3D.gd:406` | `var safe_y: float = 12.0` (fall respawn) | Magic rescue height. | Respawn from the sim's authoritative cell elevation (`terrain.elevation`) — or delete (the sim owns position). |
| A28 | `godot/scripts/VoxelWorldManager.gd:454, 498, 521, 565, 653, 714` | `r_m = clampf(radius_m, 0.25, 6.0)`; `new_sdf = clampf(cur_sdf - falloff*1.65, -2.5, 2.5)`; `moles = clampf(carved_count*0.25, 0.25, 4.0)`; `swell_sdf = … falloff*1.15-0.10` | Client-side sculpt physics: brush strength 1.65, SDF band ±2.5, and **moles invented from voxel count** (0.25 mol per voxel, clamped 0.25..4). | Moles must be `voxel_volume × ρ(cid) / M(cid)` from `chem` (molar mass + density), i.e. mass-conserving; the harvest must go through the sim's matter layer. Brush strength is a UI parameter — acceptable **if** the resulting mass is computed physically. |
| A29 | `VoxelWorldManager.gd:814, 843` | `new_temp = clampf(temp_k + heat_K, 20.0, 4000.0)`; `nb_new_t = clampf(… + heat_K*0.45, 20.0, 4000.0)` | Reaction heat applied client-side with an invented 45 % conduction fraction and a 20..4000 K clamp. | `heat_K` already comes from the sim (`delta_H`); the client must not re-derive conduction. Either the sim returns neighbour temperatures (M4) or the client only displays the reaction. |
| A30 | `VoxelWorldManager.gd:854-860` | `if is_exo and heat_k > 15.0: OmniLight3D … light_energy 3.8 … ttl 0.40` | Flash light gated by a 15 K threshold. | Light from emitted power (`ΔH` × moles / tick) via blackbody radiance; no threshold. |
| A31 | `VoxelWorldManager.gd:7` | `STREAM_RADIUS = 2` (comment says 5×5) | Streaming radius is a gameplay constant, and the brief's chunk system is under revision. | Keep as a perf knob but derive the *content* from the sim cell grid; document as perf-only. |
| A32 | `VoxelWorldManager.gd:60-62` | `is_org = 1.0 if (formula.contains("C") and formula.contains("H")) else 0.0` | "Organic = contains C and H" convention — false for carbonates, chlorocarbons, and non-C life. | `chem` has `nutrition`, `energy_yield`, `P_*`; organic flag from `nutrition > 0` and bond table (`real_elements.json`), not substring matching. |
| A33 | `godot/scripts/VoxelChunk.gd:1239-1262` (`_compute_mineral_luster`) | `if form.contains("Si") or "S" or "P" or "F" or "Cl": luster += 0.34`; `role == "react"/"harvest": += 0.14`; `organic: luster *= 0.32` | Luster from a substring table of element symbols. | Luster from `chem` optical descriptors (band gap / electronegativity) — or from `mechanisms._derive_color_rgb`'s absorption proxy. |
| A34 | `VoxelChunk.gd:1264-1278` (`_compute_organic_flag`) | `if form.contains("Si")… return 0.0`; `if nutr >= 0.18: return 1.0`; `if C and H: return 1.0` | Same convention, plus a 0.18 nutrition threshold. | `nutrition` (continuous) → shader mask; no threshold, no symbol list. |
| A35 | `godot/scripts/TerrainField.gd:354-392` (`surface_color`) | `arid_col (0.68,0.56,0.41)`, `moist_soil`, `rock_col`, `sand_col`, `bio_col (0.24,0.52,0.28)`, `frost_col`; `bio/18.0`; `(slope-0.18)*2.2`; `(elev-0.68)*2.1`; `(273.15-temp)/35`; `(temp-325)/90` | Earth-green biomass palette plus five hand-tuned ramps. | Base colour from the cell's top compound `chem` colour (`_compound_color`); biomass tint from `bio_total × color_rgb`; frost from solvent mp; rock from hardness. |
| A36 | `godot/scripts/OverworldView.gd:13-25` (`ZONE_COLORS`) | 11 colours keyed by zone id 0..10 | Palette keyed by zone **name** — explicitly forbidden. | Colour from continuous zone coordinates (`temperature_K`, `liquid`, `elevation`, `bio_total`) as a continuous ramp; zone names only as a label in the cell card. |
| A37 | `OverworldView.gd:146-153` (`_temp_color`) | `240 K (blue) → 295 K (green) → 360 K (red)` | Earth temperature anchors. | Ramp from the planet's own `T_K` min/max (bridge can ship `planet.T_min_K/T_max_K`) or from the solvent's liquid range. |
| A38 | `OverworldView.gd:155-230` (`_draw`, LENS_ELEM branch) | `t_f = 1 - clampf(absf(tk-295.0)/80.0)`; `score = 0.65*b_f + 0.35*t_f + (0.15 if rv > 0.25)` | "Habitability" score invented client-side (295 K optimum, 0.65/0.35 weights, river bonus). | Use `planet.life`/`Ea_kJ_per_mol` + `arrhenius_factor(T_sim, Ea)` from `planet_gen.py` — the sim already computes the kinetic factor. |
| A39 | `godot/scripts/ui/Loc.gd:84,275` | `"map_leg_temp": "240 K (cold, blue) — 300 K (green) — 360+ K (hot, red)"` | Legend text encodes the same Earth anchors. | Legend generated from the ramp's actual endpoints (A37). |
| A40 | `godot/scripts/ui/BodyNeedsPanel.gd:57,62,105-110` | `_bar_phi.max_value = 2.0`; `lim_ratio >= 1.0 / >= 0.65` colour bands; `lim_ratio < 2.0` → "to fission" | The "2.0 = fission" ceiling and 0.65 warning band are invented UI thresholds. | Fission condition must come from the sim (`sim` body split rule / `body.py`), shipped as `si.fission_ratio_threshold`; φ warning band from the actual death threshold. |
| A41 | `godot/scripts/ui/EventFeedPanel.gd:52-82` (`ingest_state`) | `phi < 0.78` warn, `phi >= 0.88` clear; `hrs < 6.0` warn, `hrs >= 10.0` clear | Hysteresis thresholds chosen for feel. | Thresholds from the sim's own viability limits (`body_status` / death rule), shipped as `si.warn_phi`, `si.warn_hours`. |
| A42 | `godot/scripts/ui/ContextualHints.gd:73-90` (`evaluate_state`) | `phi < 0.85 or hrs < 12.0` → "hunger" hint | Third copy of the same invented thresholds (0.85 / 12 h). | Same as A41. |
| A43 | `godot/scripts/ui/AgentCardModal.gd:163` | `pb.max_value = 2.0; pb.value = clampf(rval, 0.0, 2.0)` | Same invented 2× "fission" scale for body ratios. | Same as A40. |
| A44 | `godot/scripts/Main.gd:1201` | `mm = maxf(1.0, compound_info(cid).get("molar_mass", 18.0))` | Sorts the hotbar by an invented molar mass; the bridge never ships `molar_mass` (it ships `atoms`, `mass` is absent from `compound_summary`). | Add `molar_mass_g_per_mol` to `compound_summary` (M5); sort by real kg. |
| A45 | `Main.gd:2087` | `food_cid = int(_player_data.get("food_cid", VoxelCatalog.find_cid_by_formula("C2H6O", 0)))` | Earth ethanol as the fallback food. | `food_cid` is always shipped (`godot_bridge.py:1999`); delete the fallback. |
| A46 | `Main.gd:1467, 1857, 2081, 2160` | `_player_data.get("element_symbols", ["C","H","N","O","P","S"])`; `VoxelCatalog.ensure_defaults(["C","H","N","O","P","S"])` | CHNOPS hardcoded as the fallback element set (and `ensure_defaults` then fabricates a whole fake chemistry — see B18). | `element_symbols` is always shipped; on absence → "no data", never a fake element set. |
| A47 | `Main.gd:1800, 1983, 2480` | `String(si.get("limiting_element", "C"))` | Carbon assumed as the limiting element. | `limiting_element` always shipped; fallback `"—"`. |
| A48 | `Main.gd:50, 2251, 2252` | `_aim_temp_k: float = 288.15`; `_current_cell_temp_k()` returns `288.15` when the chunk has no temperature | Earth mean temperature as a default display value. | `null` → show "no data". |
| A49 | `Main.gd:2256, 2267` | `var zname: String = "Равнина"` (Plain) default zone name | Invented zone label. | `Loc.t("zone_default")` or "—". |
| A50 | `Main.gd:2277-2278` | `day = (t_tick / 24) + 1; hour = t_tick % 24` | 24 h/day hardcoded; the sim ships `si.ticks_per_day` (`godot_bridge.py:603`). | Use `ticks_per_day` from the bridge. |
| A51 | `Main.gd:2302` | `hrs_left = (en_kj/bmr_h) if bmr_h > 1e-6 else 999.0` | 999 sentinel. | `null` → "—". |
| A52 | `Main.gd:2077-2083` (`_harvest_limiting_element`) | `_send_player_action({"act":"harvest","target":["elem", elem_idx],"qty": 3.0})` | Fixed harvest quantity 3.0 mol. | Quantity from carry capacity (`G_CARRY`, `INV_SLOTS`) or a user-chosen amount. |
| A53 | `Main.gd:2086-2106` (`_consume_best_food`) | `{"act":"consume","cid":cid_to_eat,"qty": minf(8.0, best_q)}` | Fixed 8 mol bite. | Bite = energy deficit / `energy_yield` of the compound (`chem.properties`). |
| A54 | `Main.gd:2125-2171` (`_send_social_action`) | `give_q = minf(1.0, q*0.5)`; `want_qty = 0.5` | Invented barter quantities. | Let `decide_energy.plan_trade` (the sim's own trader) produce the offer; the client sends "offer" and the sim fills quantities. |
| A55 | `Main.gd:2166` | `want_cid = (give_cid + 1) % maxi(2, syms.size())` | "Next element" as a fallback want. | `limiting_element` (already used) or no offer. |
| A56 | `Main.gd:2335-2350` + `ui/goals.py:14-27` | `("Survive 500 ticks", ticks_alive >= 500, …)`, `("Raise a child", children >= 1)`, `("Discover a reaction")`, `("Complete a trade")`, `("Store %d energy")` | **Invented game goals/quests** — explicitly forbidden ("ни одной «цели игры» вроде «выживи 500 тиков»"). | Delete `objectives()`. Replace with *readouts* of the sim's own state: lineage depth, φ, limiting element, energy reserve in hours — no completion flags, no rewards. |
| A57 | `ui/goals.py:66-73` (`lineage_score`) | `total += ticks_alive + 100*children + 50*recipes + 50*trades` | Invented reward weights. | Delete, or make it a pure physical quantity (total metabolic work kJ over the lineage). |
| A58 | `ui/goals.py:11` | `def objectives(record, energy_goal=200)` | Default goal in engine units. | Delete with A56. |
| A59 | `godot_bridge.py:1990-1993` | `e_goal = int(0.9*cap) … objectives(..., energy_goal=e_goal)` | 90 % of capacity as a "goal". | Delete. |
| A60 | `godot/scripts/Main.gd:8-9` | `SPEED_INTERVALS = [0.50, 0.14, 0.04]`, `SPEED_LABELS = ["1×","4×","16×"]` | Wall-clock seconds per tick chosen for feel; label does not match the ratio (0.50/0.14 = 3.6×, not 4×). | Compute labels from the intervals; document as a UI knob (acceptable), but fix the mismatch. |
| A61 | `Main.gd:3-7` | `PROP_KEYS` (10), `ROLE_KEYS` (6) | Duplicated property/role name lists; `contracts.PROP_NAMES` is authoritative. | Ship `PROP_NAMES` in the `compounds` payload and iterate that. |
| A62 | `Main.gd:1611, 2423-2427` | `["VIT","STA","STR","DEX","INT","PER","MET","CAR"]` and the 18-axis order | Two different hardcoded stat orders; `_TRPG_GENE_AXES` (16 axes) is authoritative. | Ship the axis list + labels from the bridge. |
| A63 | `Main.gd:2422` | `"Профиль Reverse-TRPG (18 характеристик, /128)"` | Claims 18 axes; the bridge ships 16 + VIT/STA overrides = 18 only by accident. | Generate the count from the payload. |
| A64 | `Main.gd:1445-1463` (`_refresh_matter_modal`, social buttons) | `social_specs = [["Обмен+","offer"],["Принять","accept"],["Потомство","reproduce"],["Учиться","imitate"],["Атака","attack"]]` | Action list with invented names `"reproduce"`/`"attack"` that are **not** in `ACTION_ID_BY_NAME` (`godot_bridge.py:45-60`: `mate`, `seize`) → the RPC raises `unknown action name`. | Build the buttons from `ACTION_NAME_BY_ID` shipped by the bridge. |
| A65 | `Main.gd:1088-1092` (`_on_voxel_harvested`) | `take_qty = maxf(0.1, moles)` | 0.1 mol floor on harvest. | Use `moles` as returned; the sim's `_QTY_FLOOR` is 0.01. |
| A66 | `Main.gd:1149, 1150, 1156` | `{"op":"harvest_flora","qty":0.35}`; `{"act":"harvest","target":["bio",0],"qty":4.0}`; `{"op":"take_drop","qty":0.5}` | Invented harvest amounts for props. | Prop harvest must debit the sim's `bio`/`waste` arrays via a bridge op that returns the actual removed moles (M6). |
| A67 | `Main.gd:1532` (`_refresh_matter_modal`, take button) | `take_q = minf(1.0, d_qty)` | 1 mol pickup cap. | User-chosen or carry-capacity-limited. |
| A68 | `Main.gd:1570-1574` (`_refresh_matter_modal`, reaction list) | `if shown >= 16: break` | Reaction list truncated at 16. | Paginate; no silent cap. |
| A69 | `Main.gd:2485-2492` (`_start_walk_to_cell`) | `_walk_accum = 0.25` | Walk pacing constant. | Derive from tick length (`ticks_per_day`, `cell_edge_m`, `walk_cost_kJ_per_km`). |
| A70 | `Main.gd:2694-2700` (`_toast`) | `if _toast_lines.size() > 4 … _toast_ttl = 5.5` | UI-only, acceptable. | Keep (documented as UI). |
| A71 | `Main.gd:1892-1894` (`_open_ui_for_screenshot`) | `_death_modal.show_recap(_player_data, "starvation (demo)")` | A **fake death cause** injected for screenshots. | Pass the real cause from `life_record.cause`; if absent, "unknown". |
| A72 | `Main.gd:1184-1238` (`_rebuild_hotbar_from_sim`) | sorts by "mass = qty × molar_mass", then pads with the whole catalog in creative | Acceptable ordering, but based on a non-existent field (A44). | Fix A44. |
| A73 | `Main.gd:1261` | `qty_lbl.text = "%.1f" % q if q >= 10.0 else "%.2f" % q` | Formatting only. | Keep. |
| A74 | `godot/scripts/ui/ChronicleModal.gd:44-48, 87-116` (`update_content`) | filter list `["birth","death","body_trade","notes"]`; `col = "#86efac"` for birth, `"#fca5a5"` for death; `extra = "Gen %d"` | Event-type table with per-type colours — the event vocabulary is the sim's (`sim.events`), duplicated here. | Ship `event_types` + colours from the bridge, or derive colour from severity only. |
| A75 | `EventFeedPanel.gd:104-118` (`ingest_state`, milestone match) | `match typ: "birth" … "death" … "body_trade" … "player_succession"` | Same duplicated event vocabulary; unknown types are silently dropped. | Same as A74; render unknown types generically. |
| A76 | `EventFeedPanel.gd:110` | `cause = String(dd.get("cause", "starve"))` | Default death cause invented. | `"unknown"`. |
| A77 | `godot/scripts/ui/DeathRecapModal.gd:68` | `cause = String(lr.get("cause_of_death", lr.get("cause", "starvation / metabolic failure")))` | Invented default cause. | `"unknown"`. |
| A78 | `godot/scripts/ui/DeathRecapModal.gd:64-65` | `d = age_t/24; h = age_t%24` | 24 h/day hardcoded (see A50). | `ticks_per_day`. |
| A79 | `godot/scripts/ui/OverworldMapModal.gd:250-251` | `zid = _grid_i(terrain.get("zone_label",[]), cx, cy, 0)`; `zname = String(znames[zid])` | Falls back to zone id 0 ("ocean") when data is missing. | `"—"`. |
| A80 | `godot/scripts/ui/Loc.gd:143-150, 334-341` | `"hint_welcome_body": "Your body is built from real elements (C, H, N, O, P, S)"` | CHNOPS hardcoded in player-facing copy; the planet's life basis is `planet.life.element`. | Format the hint with `planet.life.element` and `element_symbols`. |
| A81 | `godot/scripts/ui/AgentCardModal.gd:169` | `order = ["VIT","STA","STR","END","DEX","MET","INT","PER","TRU","AGG","FEC","LON"]` | Third hardcoded stat order. | Ship from bridge. |

---

## B. Severity B — internal / plumbing conventions

| # | file:line | snippet | why it is a convention | consistent replacement |
|---|---|---|---|---|
| B1 | `VoxelCatalog.gd:27` | `SOLVENT_FORMULAS = ["H2O","NH3","HF","CH4","H2S"]` | Earth solvent list keyed by formula; used for transparency, `water_cid()`, `is_liquid_at`, `primary_solid_cid`. | `planet.solvent` (already shipped) gives the solvent's formula + mp/bp; use it everywhere. |
| B2 | `VoxelCatalog.gd:29` | `DEFAULT_ELEMENTS = ["H","C","N","O","F","Si","P","S","Cl"]` | CHNOPS+ default element set. | `element_symbols` from the bridge; if absent, empty. |
| B3 | `VoxelCatalog.gd:600-631` (`_derive_melt_point_K`) | `match form: "H2O": 273.15; "NH3": 195.42; "HF": 189.55; "CH4": 90.69; "H2S": 187.70; "CO2": 216.58; "S": 388.36; "P": 317.30; "C": 3823; "Si": 1687; "SiO2": 1986; "C2H6O": 351` + `165 + 460*hard + 250*stab + 180*dens + 14*min(n_atoms,12)` | A **table of Earth compounds** keyed by formula, plus a linear fit with invented coefficients. | Melting point from bond enthalpy / entropy of fusion in `real_elements.json` (Lindemann criterion or `T_m ≈ ΔH_fus/ΔS_fus` with ΔS_fus ≈ R·ln 2 for small molecules); bridge must ship `melt_K` per compound (M7). |
| B4 | `VoxelCatalog.gd:634-649` (`_derive_boil_point_K`) | `match form: "H2O": 373.15 …`; `return melt_k + 110.0 + 260.0*stab` | Same table for boiling; invented 110/260 K. | Trouton's rule `T_b ≈ ΔH_vap/ΔS_vap` (ΔS_vap ≈ 88 J/mol/K) from bond data. |
| B5 | `VoxelCatalog.gd:652-749` (`_default_element_spec`) | `match sym: "Si": hard=0.64 … "C": … "S": … "P": … "N": … "O": … "H": … "F": … "Cl": …`; `"mass": 12.0` for every element | Element→property table (hardness, density, stability, energy_yield, melt_K) keyed by symbol; every element gets mass 12. | Properties from the real element table (`real_elements.json`: valence, electronegativity, molar mass, bond enthalpies) via a documented derivation in `chem.py`; `mass` = molar mass. |
| B6 | `VoxelCatalog.gd:752-773` (`_element_palette_color`) | `match sym: "C": "#363d49"; "H": "#b8d4ea"; "N": "#5c78ad"; "O": "#8bb9df"; "F": "#52cf9f"; "Si": "#788698"; "P": "#d96b43"; "S": "#dfba2c"; "Cl": "#7db548"` | Element→colour palette keyed by symbol. | Colour from electronegativity → visible-spectrum absorption proxy (as `godot_bridge._compound_color` already does with `elem_eneg`). |
| B7 | `VoxelCatalog.gd:813-846` (`_derive_compound_color`) | `match form: "H2O": (0.16,0.56,0.84,0.72); "NH3": …; "C2H6O": "#25b889"; "C2H4O","CH2O": "#499848"; "C2H4O2","C3H6O3": "#5c8f43"; "CH4O": "#7b5c3d"; "C2H5NO2","CH4N2O","CH3NO": "#53847a"` | Compound→colour palette keyed by formula (the "chlorophyll green" convention). | `chem`-derived colour (bridge `_compound_color`); ship `color` in `compound_summary` (it already exists) and delete the client copy. |
| B8 | `VoxelCatalog.gd:502-505` | `if form == "H2O": col.a = minf(col.a, 0.74) elif SOLVENT_FORMULAS.has(form) or form == "CO2": col.a = minf(col.a, 0.78)` | Alpha keyed by formula. | Alpha from `is_liquid_at` / `translucent` flags in the compound record. |
| B9 | `VoxelCatalog.gd:269-300` (`is_liquid_at`, `is_translucent`) | `if SOLVENT_FORMULAS.has(form): return true`; `if hardness < 0.25 and fluidity > 0.45` | Solvent-by-name shortcut and a hardness/fluidity threshold pair. | `melt_K <= T < boil_K` only (both shipped); delete the shortcuts. |
| B10 | `VoxelCatalog.gd:348-375` (`primary_solid_cid`) | `score = hard*2.2 + stab*1.4 + dens*1.1 - tox*0.25`; `if form.contains("Si"): +0.65 elif form.contains("C"): +0.35`; `if ey > 40: -0.35`; `if melt_point_K < 350: -0.8` | Hand-weighted crust-material score with element bonuses. | The crust compound is whatever the cell's `stock` says dominates (kg); no scoring. |
| B11 | `VoxelCatalog.gd:378-393` (`water_cid`) | `for solv in SOLVENT_FORMULAS: find_cid_by_formula(solv)`; `for elem_f in ["O","H"]` | Solvent by formula list. | `planet.solvent` cid. |
| B12 | `VoxelCatalog.gd:396-423` (`food_or_bio_cid`) | `for bio_f in ["C2H6O","C2H4O","CH2O","C3H6O3","CH4O"]`; `score = nutr*(1-tox*0.5) + min(ey,600)*0.008`; `if C and H: +1.2` | Earth food list + invented score. | `sim.food_cid` (shipped) — `producers.search_food` already ranks food physically. |
| B13 | `VoxelCatalog.gd:426-446` (`fuel_or_react_cid`) | `score = min(ey,700)*0.004 + pwr*2.2 + (rmult-1)*2.5 - nutr*1.2`; `if form in ["S","S2","P","P2"]: +0.8` | Invented fuel score with element bonuses. | Reactivity from bond enthalpies (`real_elements.json`) / `chem.formation_energy`. |
| B14 | `VoxelCatalog.gd:549-566` (`_fallback_prop_default`) | `"density": 0.45, "hardness": 0.40, "stability": 0.60, "threshold": 0.50, "retention": 0.35, "power": 0.25, "defense": 0.30` | Invented property defaults when the bridge omits a property. | Bridge must always ship all 10 `PROP_NAMES`; on absence → `null` and the UI shows "no data". |
| B15 | `VoxelCatalog.gd:569-597` (`_compute_matter_effect_mult`) | `raw_score = -0.5*hard - 0.5*dens + 0.5*tox - 1.0*hard*dens` … `return exp(log(5.0)*tanh(score))` | A **second, client-side copy** of role multipliers with different weights from `matter_effects.effect`. | Delete; `compound_summary.roles` already ships the sim's multipliers. |
| B16 | `VoxelCatalog.gd:313-333` (`emergent_role_label`) | `if r == "move" or r == "store": score = 1-m else m-1` | Client-side role classification. | `compound_summary.dominant_role` (shipped). |
| B17 | `VoxelCatalog.gd:29, 485-487` | `for role in ["move","carry","harvest","store","react","defend"]` | Role list duplicated (see A61). | Ship from bridge (`matter_effects.SUPPORTED_ACTIONS`). |
| B18 | `VoxelCatalog.gd:130-158` (`ensure_defaults`) | builds a fake element catalog when the bridge is silent | A silent bridge produces fabricated chemistry. | Fail visibly ("bridge not ready"); never fabricate compounds. |
| B19 | `VoxelCatalog.gd:221-232` (`melt_point_K` / `boil_point_K`) | `return 350.0`; `return 800.0`; `melt_point_K(cid) + 250.0` | Invented phase-change defaults. | `null` → "no data". |
| B20 | `godot_bridge.py:374-380` (`_compound_melt_K`) | `if formula == "H2O": return 273.15`; `return round(150 + 350*stab + 700*hard + 400*stab*hard, 2)` | Bridge-side Earth special case + invented linear fit, **and it disagrees with the client's** `_derive_melt_point_K` (165+460h+250s+180d). Two different melting points for the same compound. | One physical derivation in Python (M7), shipped as `melt_K`/`boil_K`; client never derives. |
| B21 | `godot_bridge.py:288-296` (`_compound_color`) | `if formula == "H2O": return [0.16, 0.50, 0.84]` | Earth-water colour special case (and it differs from the client's `(0.16,0.56,0.84)`). | Elemental/electronegativity derivation for all compounds including the solvent. |
| B22 | `godot_bridge.py:275-286` (`_ELEM_NATURAL_RGB`) | `{"C": (0.29,0.24,0.20), "H": …, "N": …, "O": …, "Si": …, "S": …, "P": …, "F": …, "Cl": …}` | Element→colour table in the bridge keyed by symbol. | Electronegativity → absorption (the fallback branch at `:321-323` already does this); delete the table. |
| B23 | `godot_bridge.py:383-420` (`_compound_roles`) | `harvest_phys = 0.2 + 2.0*(0.4*stab + 0.35*pwr + 0.25*dens)`; `baselines = {"move":1.38,"store":1.18,"defend":1.92,"react":2.30}` | Invented "natural Action baselines" used to pick a dominant role. | Dominant role = argmax of the sim's own multipliers (no baselines), or drop `dominant_role` entirely and let the UI show all multipliers. |
| B24 | `godot_bridge.py:677-685` (`_chunk_prop_counts`) | `flora_n = min(24, max(1, ceil(log1p(bio_sum)*2.5)))`; `rock_n = min(16, max(1, round(rough*12)))` | **Count clamps** — number of trees/rocks per cell invented from log of biomass. | Count from `mechanisms.producer_individuals` / `mineral_pieces` (mass-conserving, no clamp). |
| B25 | `godot_bridge.py:745-761` | flora prop: `"variant": int(_unit_float(p_seed,4)*4)`, `"cid": food_cid`, `"qty": bio_initial*weights[k]` | Every plant is the **food compound**, with 4 variants. | Producer records with real tissue composition (`eco.bio_cids`). |
| B26 | `godot_bridge.py:763-774` | rock prop: `"size": 0.4 + 0.8*u`, `"blocking": u > 0.5` | Rock size and blocking are random, not from mass/hardness. | `mineral_pieces` records. |
| B27 | `godot_bridge.py:711` | `liquid = float(cell_snapshot.get("liquid", 1.0 if is_water else 0.3))` | Invented 0.3 land liquid default. | `liquid` is always shipped (`cell_snapshot:1276`); no default. |
| B28 | `godot_bridge.py:721-723` | `micro = (u-0.5)*0.08*(0.2+roughness)`; `in_river = river > 0.25 and abs(lx - grid//2 + …) <= 1` | Tile micro-relief and river width are invented; the river is a straight line down the middle of the cell. | Tile elevation from the terrain field (the client already has `TerrainField`); river from `terrain["river"]` resampled, not a straight band. |
| B29 | `godot_bridge.py:704` | `if grid_size < 4 or grid_size > 64: raise` | Arbitrary clamp (acceptable as a guard, but undocumented). | Document as a protocol limit. |
| B30 | `godot_bridge.py:1310, 1317` | `base_T = 288.15`; `base_T = 288.15 * float(cell_t[0])` | Earth T_REF as a fallback. | `planet.T_ref_K` (shipped) or `null`. |
| B31 | `godot_bridge.py:1990-1991` | `e_goal = int(0.9*cap) … else 200` | 90 %/200 magic (see A59). | Delete. |
| B32 | `godot_bridge.py:62-79` (`_TRPG_GENE_AXES`) | 16 axes; VIT/STA overridden at `:653-654` | Acceptable (gene axes are the sim's), but the client hardcodes the order twice (A62/A81). | Ship the list. |
| B33 | `godot_bridge.py:1241-1242` | `"zone_names": list(ZONE_NAMES), "biome_names": list(BIOME_NAMES)` | `BIOME_NAMES` is a **legacy 7-class Earth biome list** (`terrain.py:25`) that no longer matches `zone_label` (11 classes). Nothing reads it, but it invites the old palette. | Delete `biome_names` from the payload. |
| B34 | `terrain.py:36-48` (`ZONE_COLORS`) | 11 RGB tuples keyed by zone id | Zone→colour palette in Python (unused by the client, which has its own `ZONE_COLORS`). | Delete; colour from continuous coordinates (A36). |
| B35 | `terrain.py:312-339` (biome assignment) | `mountain_mask = elevation >= 0.72`; `tundra = temperature < 0.28`; `desert = moisture < 0.30`; `forest = moisture >= 0.55`; `wetland = river >= 0.25 or (moisture >= 0.65 and elevation < 0.48)` | The legacy `biome` field is a **threshold table** producing Earth biome classes. It is documented display-only, but it is still shipped and still looks like physics. | Delete `biome` from the payload (keep `zone_label`), or keep it clearly marked `legacy_display_only`. |
| B36 | `terrain.py:352-365` (`biome_cost_map`) | `{OCEAN:3.0, DESERT:1.3, GRASSLAND:1.0, FOREST:1.5, TUNDRA:1.6, MOUNTAIN:2.5, WETLAND:1.8}`; `roughness = biome_diff*(1+4*slope)` | **Movement cost keyed by biome name** — a rule reading a label, which the brief forbids ("физика их не читает"). | Cost from slope + solvent depth + `chem` friction (hardness/stability of the surface compound). |
| B37 | `terrain.py:377-378` | `target_mean = 0.5/(1+0.6*e)`; `patch_thresh = 0.1 + 0.35*(e/(n-1))` | Mineral abundance keyed by **element index** in the array (rarity by position). | Abundance from crustal abundance in `real_elements.json` if present, else from the planet's `life`/`solvent` chemistry; never by index. |
| B38 | `terrain.py:385-386` | `e_seed = (e*7+13)%31`; `mtn_weight = 1+1.5*sin(e_seed*0.7)**2` | Ore-band weights from a sine of the element index. | Ore enrichment from geological process (river/mountain proximity is fine) with weights from the compound's own density/solubility. |
| B39 | `terrain.py:275` | `thresh = quantile(flow[land], 0.965)` | River threshold chosen so ~3.5 % of land is river. | Acceptable as a *visual* density knob — but it must be documented as a rendering choice, not hydrology. |
| B40 | `terrain.py:184` | `target_land_frac = uniform(0.46, 0.54)` | Land fraction picked for looks. | Acceptable (planet design parameter) if added to `PARAM_DOCS` with a source. |
| B41 | `planet_gen.py:66-78` (`REFERENCE_ZONES`, `ZONE_WEIGHTS`) | `("ocean",(1.00,1.00,0.95,0.15)) … ("alpine",(0.86,0.30,0.90,0.85))` | Earth reference points in zone space. **Allowed by the brief** (labels only) — but `ZONE_WEIGHTS = [3.0,2.0,1.0,1.5]` (`:80`) is an undocumented weighting chosen for looks. | Document the weights as display-only in `PARAM_DOCS`, or derive them from the sensitivity of `arrhenius_factor` to each coordinate. |
| B42 | `planet_gen.py:226` | `best = max(load_solvents(), key=lambda s: s["bp_K"]-s["mp_K"])` when nothing is formable | Falls back to the widest liquid range — a convention. | Return `None` and let the UI say "no solvent on this planet". |
| B43 | `planet_gen.py:180-181` (`insolation_field`) | `raw = 1 - (0.62 + 0.10*sin(tilt))*sin(lat)^2`; `max(raw, 0.15)` | A fitted annual-mean insolation profile (0.62/0.10/0.15), not the true `⟨max(0, sin δ…)⟩` integral. | Compute the annual mean of `max(0, S·cos z)` over the orbit from `tilt` and latitude (closed form in terms of the obliquity integral). |
| B44 | `planet_gen.py:200-215` (`choose_solvent` area test) | `area = mean((T_K>=mp)&(T_K<=bp))` | Fine (physical), listed only because it is a hard window (no supercritical phase). | Add supercritical region `T > T_c` (needs `T_c` in `solvents.json`). |
| B45 | `producers.py:173-188` (`formation_coefficients`) | `for k in (1,2,4)` | Search grid over small integers — acceptable (a search), but hard-capped at k=4. | Extend the search until a balanced solution is found (bounded by atom budget). |
| B46 | `producers.py:140-171` (`_candidates`) | 10 fixed C/H/O(/N) graphs (`CH2O`, `CH4O`, `CH2O2`, `C2H4O`, `C2H6O`, `C2H4O2`, `CH3NO`, `C2H5NO2`, `CH4N2O`, `C3H6O3`) | A **fixed list of Earth biochemistry molecules** as the food search space. | Generate candidate graphs from the bond table (`real_elements.json`) with valence constraints, ranked by `dH_comb`; keep the list only as a cached subset. |
| B47 | `producers.py:92-98` (`_body_ratios`) + `:100-107` (`solvent_h2o_symbols`) | `if solv["name"] == "H2O": return list(solv["elements"])`; `raise ValueError("H2O solvent entry missing")` | Hard requirement that the solvent is water. | `planet.solvent` (whatever was chosen). |
| B48 | `producers.py:109-112` (`carbon_index`) | `return int(_symbols(chem).index("C"))` | Carbon assumed as life basis. | `planet.life.element`. |
| B49 | `producers.py:114-127` (`ensure_oxidant`) | O = "the non-H element of the H2O solvent entry" | Oxygen assumed from water. | Oxidant from the planet's atmosphere composition (needs `atmosphere` in `planet_gen` — M10). |
| B50 | `producers.py:327` (`wire`) / `:321` (`default_Ea`) | `default_Ea()` | A default activation energy when the planet's is missing. | `planet.Ea_kJ_per_mol` (already computed in `planet_gen.kinetics_ea_kJ_per_mol`). |
| B51 | `decide_energy.py:88-106` | `_MOVE_WORK = 0.1`, `_EXPLORE_COST = 0.5`, `_SEIZE_BASE = 0.5`, `_SEIZE_PWR = 0.1`, `_EFF_CAP = 0.95`, `_EFF_SLOPE = 0.8`, `_HOME_BONUS = 0.25`, `_PRICE_CONF = 0.55`, `_VIS_NOISE = 0.55`, `_VIS_VIG = 0.2`, `_VIS_CORR = 0.5`, `_TRADE_FRACS = (0.25,0.5,1.0)` | Each is documented as "mirrors sim.py", i.e. a **copy of a constant that lives elsewhere**. Drift is guaranteed. | Import the values from `sim.py`/`violence.py` (single source), or have those modules export them. |
| B52 | `mechanisms.py:523` (`_STRUCTURAL_SYMBOLS`) | `frozenset({"C","Si","P","S","N","B","Fe","Ca"})` | Structural-element table keyed by symbol. | Structural contribution from bond order/enthalpy in `real_elements.json` (e.g. mean single-bond energy × valence). |
| B53 | `mechanisms.py:552-557` | numeric-index branch: `struct_kg += m*0.45`; `struct_kg = sum(v*(0.25+0.5*i/(n-1)))` | When symbols are absent, structure = 45 % or an index ramp — invented. | Require symbols (the sim always has them); raise otherwise. |
| B54 | `mechanisms.py:229, 236` | `rho_kg_m3 = 250 + 2250*density_01`; `E_Pa = 1e6*exp(9.21*hardness_01 + 1.5*stability_01)` | Normalized→SI mapping with invented ranges (documented as an assumption, but still a convention). | Add `density_kg_m3` and `youngs_modulus_Pa` to `chem.properties` from real molar volume / bond stiffness (M8); then these fallbacks never fire. |
| B55 | `mechanisms.py:443` | `rho = 1200.0 + 3300.0*p["density"]` | Same for minerals. | M8. |
| B56 | `mechanisms.py:395-406` (`_classify_producer_label`) | `if height_m < 0.15: "mat"; < 0.8 and stem<0.025 and branching<=1: "herb"; < 2.5 and branching>=2: "shrub"; >= 2.5 and branching>=1: "tree"; else "stalk"` | Labels from geometry thresholds — **allowed** (label = post-hoc readout) but the thresholds are Earth-sized. | Keep the mechanism; document thresholds as display-only, or derive from the same buckling ratio. |
| B57 | `mechanisms.py:509-517` (`_classify_mineral_label`) | `size < 0.15 "pebble"`, `< 0.65 "cobble"`, else "boulder"` | Same, allowed; thresholds Earth-sized. | Document as display-only. |
| B58 | `mechanisms.py:487-506` (`_derive_cleavage`) | `if hardness >= 0.72 and stability >= 0.60: "prismatic" …` | Crystal habit table with 5 hand-picked threshold pairs. | Habit from the compound's bond anisotropy (needs directional bond data); until then document as heuristic. |
| B59 | `mechanisms.py:571-588` (`body_shape`) | `rho_body = 950 + 400*structural_fraction`; `slenderness = 3.2 + 1.8*s + 0.6*g_spd - 0.5*g_car`; `load_index = (m/70)^0.35/(0.4+s+0.2*g_str)`; `<1.15 → 2, <1.85 → 4, else 6` supports | Body-shape coefficients chosen to look right; "70 kg" and support-count thresholds are Earth conventions. | `ρ_body` from `body_mass`/`body_volume` in `body.py`; support count from static stability (centre of mass over support polygon) — or document as display heuristic. |
| B60 | `mechanisms.py:597-599` | `hue = (0.08 + 0.55*structural_fraction + 0.15*g_spd) % 1.0` | Body colour from an invented hue ramp. | `chem` compound colour (B21). |
| B61 | `mechanisms.py:317-318` | `n_target = round(1 + 3.2*log1p(total_mass)*(0.5+0.5*min(2,light)))`; `n_ind = max(1, min(24, n_target))` | **Count clamp 24** and a fitted log law. | Self-thinning gives the count from the mass distribution; keep the clamp only as a render budget and say so. |
| B62 | `mechanisms.py:322-324` | `jitter = 0.75 + 0.50*u`; `w = (k+1)^-1.5 * jitter` | Yoda exponent 3/2 is physical; the ±50 % jitter is decorative. | Keep (decorative, deterministic) but mark as visual jitter. |
| B63 | `mechanisms.py:334, 346` | `f_stem = clamp(0.30 + 0.35*hardness + 0.15*(1-light), 0.20, 0.80)`; `stretch = clamp(0.65+0.30*(1-light), 0.45, 0.95)` | Invented allocation/stretch coefficients. | Allocation from the compound's C:N:P:S ratio and light (photosynthate balance) — needs the producer growth model (M11). |
| B64 | `mechanisms.py:356, 360, 363` | `crown_bulk_rho = max(10, 0.08*rho)`; `crown_radius *= (0.85+0.30*min(1.5,light))`; `branch_score = light*3.5*log1p(h/0.4)*(0.7+0.6*hardness)` | Invented canopy porosity and branching law. | Canopy porosity from leaf area index vs mass; branching from light competition (M11). |
| B65 | `mechanisms.py:449` | `n_pieces = max(1, min(8, round(1 + 1.8*log1p(cid_mass))))` | Count clamp 8. | Fragment size distribution from fracture energy (Griffith) — or document as render budget. |
| B66 | `MechanismRenderer.gd:148-150, 188-190` | `clampf(stem_radius_m/h, 0.015, 0.35)`, `clampf(crown_radius_m/h, 0.08, 1.2)` | Aspect clamps chosen for looks. | Render the record as-is; if it looks wrong the mechanism is wrong. |
| B67 | `MechanismRenderer.gd:198-235` | `trunk_col = Color(0.68,0.62,0.58)`; `crown_col = Color(1,1,1)` multiplied by instance colour; `ang = bi*2.399963` (golden angle); `b_len = trunk_h*(0.28+0.14*(1-frac)) + crown_r*0.45` | Fixed trunk colour, phyllotaxis angle, and branch-length law. | Branch geometry from `branching` + `crown_radius_m` only; colour from `color_rgb` (already per-record) for both trunk and crown, differentiated by a physical term (lignin fraction). |
| B68 | `MechanismRenderer.gd:280-284` | `rec.get("torso_radius_m", 0.18)`, `torso_height_m 0.65`, `limb_radius_m 0.06`, `limb_length_m 0.65`, `n_supports 2` | Defaults recreate a humanoid when fields are missing. | Require the fields; raise otherwise. |
| B69 | `AssetLibrary.gd:8, 21-45, 139-143` | `_NUGGET_VARIANTS = 6`; `tint_shift randf_range(0.88,1.12)`; `roughness 0.74..0.88`; `metallic 0.06..0.18`; `_sculpt_nugget_vertex` sine noise | Debris shard geometry/material chosen for looks; also uses the **global** RNG (`randi()`), so debris is non-deterministic. | Debris = the actual carved fragment (mineral record) with `chem`-derived roughness/metallic; seed from `(cell, wpos, tick)`. |
| B70 | `AssetLibrary.gd` (whole file) | — | The CC0 `.glb` packs in `godot/assets/models` (36 files, Quaternius) are **not used** by any script (grep: zero `res://assets` / `.glb` loads outside `SmokeTest` guards). No violation today, but the folder invites type→model mapping (tree/rock/house/spacesuit). | Keep unused, or delete to prevent the temptation; add a CI grep that fails on `res://assets/models` loads. |
| B71 | `godot/scripts/SmokeTest.gd:114` | `if goals.size() != 5: _fail("expected 5 player objectives")` | Test asserts the invented goal count. | Remove with A56. |
| B72 | `godot/scripts/SmokeTest.gd:390` | `if sfile.to_lower().ends_with(".glb")` (forbidden-node scan) | Good guard — keep; extend to `res://assets`. | Keep. |
| B73 | `godot/scripts/Main.gd:1-9` + `VoxelCatalog.PROP_KEYS` | `PROP_KEYS` declared in both | Duplicate of `contracts.PROP_NAMES`. | Ship from bridge (A61). |
| B74 | `godot/scripts/MechanismDemo.gd:9-10` | absolute Windows paths `C:/Users/ninja/Desktop/Thermobox/docs/...` | Machine-specific path in a shipped script. | `res://` or a CLI arg. |

---

## Missing physical quantities (what the sim must provide so clients stop inventing)

Each item: **what**, **why the client needs it**, **how to derive it from existing data**, **where it lands**.

**M1. Producer individuals per cell (records, not counts).**
`mechanisms.producer_individuals()` exists and is mass-conserving but is never called by the bridge.
Derivation: `cell_bio_mass_kg` = `sum(sim.eco.bio[cell]) × molar_mass` (kg); `tissue` = `eco.bio_cids[cell]`
fractions; `light` = `terrain["insol"][cy,cx]`; `gravity_m_s2` = M3; `props` = `sim.chem.properties`.
Add to `cell_snapshot`/`chunk_snapshot`: `"producers": [...]` (id, mass_kg, height_m, stem_radius_m,
branching, crown_radius_m, color_rgb, pos_local, composition). Client: `VoxelChunk` stamps from these
(replaces A1–A2, B24, B25).

**M2. Mineral pieces per cell.**
`mechanisms.mineral_pieces(stock_by_cid_kg, props, seed, cx, cy)`; `stock_by_cid_kg` from
`eco.stock[cell] × molar_mass`. Ship `"minerals": [...]` (cid, mass_kg, size_m, cleavage, cleavage_axes,
density_kg_m3, color_rgb, pos_local). Replaces A3, A4, A7, B26.

**M3. Surface gravity `g` (m/s²).**
Not in any payload. Derive in `planet_gen` from planet radius + mass (add `radius_m`, `mass_kg` to
`draw_params` with planetary-physics ranges) via `g = G·M/R²`; or, if the planet is Earth-sized by design,
ship the constant **once** from Python with its source. Needed by `mechanisms` (Greenhill), `PlayerBody3D`
(jump/fall), and the shader (dust settling). Ship as `planet.params.gravity_m_s2`.

**M4. Neighbour heat conduction after a reaction.**
`voxel_react` returns `heat_K` for the reacted voxel only; the client invents a 0.45 neighbour fraction
(A29). Derive in Python: 1-D conduction over the 6-neighbour stencil with `k` from `chem` (thermal
conductivity per compound, or `k ≈ ρ·c_p·α` with α from hardness) over one tick, and return
`"neighbour_dT_K": [6 floats]`.

**M5. Molar mass and mass per compound.**
`compound_summary` ships `atoms` but not `molar_mass`. Derive: `Σ atoms[sym] × elem_mass[sym]` (already in
`chem.elem_mass`). Ship `molar_mass_g_per_mol` and `mass_kg_per_mol`. Fixes A44 and makes every mole↔kg
conversion in the client physical.

**M6. Authoritative prop harvest / drop ops.**
`delta` ops `harvest_flora` / `take_drop` take a client-chosen `qty` (A66) and do not debit `eco.bio` /
`eco.waste`. Add `bio_harvest(cx, cy, prop_id, max_qty)` and `waste_take(cx, cy, prop_id, max_qty)` that
clamp to what the cell actually holds, debit it, credit the player's inventory, and return the actual moles.

**M7. Phase-change temperatures per compound (`melt_K`, `boil_K`).**
Three divergent implementations today (client `_derive_melt_point_K`, bridge `_compound_melt_K`,
`VoxelCatalog.melt_point_K` default 350 K). Derive once in Python from bond data:
`T_m ≈ ΔH_fus / ΔS_fus` with `ΔH_fus ≈ 0.2 × Σ bond enthalpies` (Turnbull's rule for the fusion entropy
`ΔS_fus ≈ R ln 2` for small molecules, `≈ R` for network solids — cite Turnbull 1961), and
`T_b ≈ ΔH_vap / ΔS_vap` with Trouton `ΔS_vap ≈ 88 J mol⁻¹ K⁻¹`. Ship in `compound_summary`; delete all
client/bridge derivations (B3, B4, B19, B20, A8, A11).

**M8. SI density and Young's modulus per compound.**
`mechanisms` maps normalized `density`/`hardness` to kg/m³ and Pa with invented ranges (B54, B55).
Derive: `ρ = M / V_m` with `V_m` from covalent radii (`real_elements.json`) and packing fraction; `E` from
bond stiffness `k = d²U/dr²` at the equilibrium bond length (harmonic approximation of the Morse/Lennard-Jones
potential fitted to the bond enthalpy and length). Ship as `density_kg_m3`, `youngs_modulus_Pa` in
`chem.properties` so `_blend_tissue_props` never falls back.

**M9. Diurnal cycle (or an explicit "none").**
The sim has annual-mean `insol` only; the client invents a 3-state day (A13). Either (a) add
`diurnal_insol(lat, hour, tilt, S)` in `planet_gen` = `max(0, S·(sin φ sin δ + cos φ cos δ cos H))` and ship
`insol_now` per tick, or (b) ship `planet.has_diurnal_cycle = false` and have the client stop pretending.

**M10. Star spectrum + atmosphere composition.**
Needed for sky colour (A14), oxidant selection (`producers.ensure_oxidant`, B49) and fog density. Add to
`planet_gen`: `star.spectrum` (blackbody `T_eff` at minimum, or a Planck-weighted RGB), and
`atmosphere` (species → partial pressure) drawn consistently with `greenhouse_K`. Then sky colour =
Rayleigh scattering of the spectrum with the atmosphere's optical depth.

**M11. Producer growth allocation (stem vs canopy, branching).**
`f_stem`, `stretch`, `crown_bulk_rho`, `branch_score` are invented (B63, B64). Derive from a
photosynthate balance: `dM/dt = A·L·(1 − R)` with `A` from `arrhenius_factor(T, Ea)` and `L` = light, and
allocate to stem until the buckling limit is reached, then to canopy (the Greenhill limit is already in
`mechanisms`). Ship `f_stem`/`branching` from this model rather than from the coefficient table.

**M12. Viability / warning thresholds.**
φ warning band, energy-hours warning, fission ratio (A40–A43) are invented in three places. Export from the
sim's own death/split rules: `si.warn_phi`, `si.warn_hours`, `si.fission_ratio_threshold`.

**M13. Planet temperature range for ramps.**
`T_min_K`, `T_max_K`, `T_mean_K` per world (from `planet_gen.T_K`). Lets the map/thermal ramps (A37, A39)
and the vertex temperature normalisation (A9) be physical instead of 240/295/360 K.

**M14. Event vocabulary + severity.**
`sim.events` types are duplicated in three GDScript files (A74, A75). Ship `event_types: [{type, severity,
color}]` in `status` so the UI stops hardcoding `"birth"/"death"/"body_trade"`.

**M15. TRPG axis list and property names.**
Ship `trpg_axes: [{abbr, label, unit, scale}]` and `prop_names` in `player`/`compounds` (A61, A62, A81,
B73).

---

## Notes / non-violations (checked, keep as-is)

- `planet_gen.label_zones()` — nearest-Earth-reference labelling, explicitly display-only, documented. OK.
- `mechanisms._classify_producer_label` / `_classify_mineral_label` — labels derived **from** geometry. OK
  (thresholds are Earth-sized; see B56/B57).
- `thermobox/mechanisms.py` Greenhill buckling, Yoda self-thinning, mass conservation — physical, cited. Keep.
- `decide_energy.py` header table documents every constant with a source/mirror; the only problem is that the
  values are **copies** (B51).
- `godot/assets/models/*.glb` — CC0, credited, and **not referenced** by any script (B70). No type mapping
  exists today.
- `ThemeHelper.gd` colours, panel paddings, `Main.gd` toast TTL — pure UI, acceptable.
- `VoxelChunk`/`MeshJob` Surface-Nets constants, `SMOOTH_FACTOR`, `VOXEL_SIZE`, chunk dims — geometry
  parameters, not physics conventions.
