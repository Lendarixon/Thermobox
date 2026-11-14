class_name VoxelChunk
extends Node3D

const VOXEL_SIZE: float = 0.5
const CHUNK_W: int = 32
const CHUNK_H: int = 40
const CHUNK_D: int = 32
const WATER_Y: int = 14
const VOXEL_SLICE: int = CHUNK_W * CHUNK_D
const TOTAL_VOXELS: int = VOXEL_SLICE * CHUNK_H

const SDF_W: int = CHUNK_W + 1
const SDF_H: int = CHUNK_H
const SDF_D: int = CHUNK_D + 1
const SDF_SLICE: int = SDF_W * SDF_D
const TOTAL_SDF_SAMPLES: int = SDF_W * SDF_H * SDF_D

const CELL_H: int = CHUNK_H - 1
const EXT_CELL_W: int = CHUNK_W + 1
const EXT_CELL_D: int = CHUNK_D + 1
const EXT_CELL_SLICE: int = EXT_CELL_W * EXT_CELL_D
const TOTAL_EXT_CELLS: int = EXT_CELL_W * CELL_H * EXT_CELL_D

const TERRAIN_SHADER_PATH: String = "res://shaders/terrain_triplanar.gdshader"
const WATER_SHADER_PATH: String = "res://shaders/water_liquid.gdshader"
const SMOOTH_FACTOR: float = 0.42
const WATER_SURFACE_VOXEL_Y: float = float(WATER_Y) + 0.85

var chunk_coord := Vector2i(0, 0)
var chunk_data: Dictionary = {}
var ambient_temp_k: float = 290.0
var dirty_mesh: bool = false

var cids := PackedInt32Array()
var temps := PackedFloat32Array()
var sdfs := PackedFloat32Array()

var _opaque_mesh_inst := MeshInstance3D.new()
var _trans_mesh_inst := MeshInstance3D.new()
var _static_body := StaticBody3D.new()
var _col_shape := CollisionShape3D.new()
var _actors_root := Node3D.new()

var _opaque_mat := StandardMaterial3D.new()
var _trans_mat := StandardMaterial3D.new()
var _terrain_shader_mat: ShaderMaterial = null
var _water_shader_mat: ShaderMaterial = null
var _nodes_initialized: bool = false
var _world_mgr: Node = null

var _deposit_targets: Array[Dictionary] = []
var _flora_targets: Array[Vector3i] = []
var _hearth_locals: Array[Vector3i] = []
var _animated_actors: Array[Dictionary] = []

var _bedrock_cid: int = 0
var _sub_cid: int = 0
var _top_land_cid: int = 0
var _sand_cid: int = 0
var _trunk_cid: int = 0
var _leaf_cid: int = 0
var _water_cid: int = -1
var _scratch_cid_weights: Dictionary = {}
var _scratch_liq_cache: Dictionary = {}
var _scratch_corners := PackedFloat32Array([0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0])
var _scratch_c2v := PackedInt32Array()
var _y_min_air: int = 0
var _y_max_solid: int = CELL_H - 1


func _init() -> void:
	cids.resize(TOTAL_VOXELS)
	cids.fill(VoxelCatalog.AIR_CID)
	temps.resize(TOTAL_VOXELS)
	temps.fill(ambient_temp_k)
	sdfs.resize(TOTAL_SDF_SAMPLES)
	sdfs.fill(-2.0)
	_scratch_c2v.resize(TOTAL_EXT_CELLS)


func _ready() -> void:
	_ensure_nodes()


func set_world_manager(mgr: Node) -> void:
	_world_mgr = mgr


func _load_shader_materials() -> void:
	if _terrain_shader_mat == null and FileAccess.file_exists(TERRAIN_SHADER_PATH):
		var t_res: Resource = ResourceLoader.load(TERRAIN_SHADER_PATH)
		if t_res is Shader:
			var sm := ShaderMaterial.new()
			sm.shader = t_res as Shader
			_terrain_shader_mat = sm

	if _water_shader_mat == null and FileAccess.file_exists(WATER_SHADER_PATH):
		var w_res: Resource = ResourceLoader.load(WATER_SHADER_PATH)
		if w_res is Shader:
			var wm := ShaderMaterial.new()
			wm.shader = w_res as Shader
			_water_shader_mat = wm

	if _terrain_shader_mat != null:
		_opaque_mesh_inst.material_override = _terrain_shader_mat
	else:
		_opaque_mesh_inst.material_override = _opaque_mat

	if _water_shader_mat != null:
		_trans_mesh_inst.material_override = _water_shader_mat
	else:
		_trans_mesh_inst.material_override = _trans_mat


func _ensure_nodes() -> void:
	if not _nodes_initialized:
		_nodes_initialized = true

		_opaque_mat.vertex_color_use_as_albedo = true
		_opaque_mat.roughness = 0.84
		_opaque_mat.metallic = 0.06

		_trans_mat.vertex_color_use_as_albedo = true
		_trans_mat.roughness = 0.14
		_trans_mat.metallic = 0.14
		_trans_mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
		_trans_mat.cull_mode = BaseMaterial3D.CULL_DISABLED

		_opaque_mesh_inst.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_ON
		if _opaque_mesh_inst.get_parent() == null:
			add_child(_opaque_mesh_inst)

		_trans_mesh_inst.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		if _trans_mesh_inst.get_parent() == null:
			add_child(_trans_mesh_inst)

		_static_body.collision_layer = 1
		_static_body.collision_mask = 0
		_static_body.set_meta("chunk_coord", chunk_coord)
		if _col_shape.get_parent() == null:
			_static_body.add_child(_col_shape)
		if _static_body.get_parent() == null:
			add_child(_static_body)

		if _actors_root.get_parent() == null:
			add_child(_actors_root)

		_load_shader_materials()


func _idx(lx: int, y: int, lz: int) -> int:
	return lx + lz * CHUNK_W + y * (CHUNK_W * CHUNK_D)


func _sidx(sx: int, sy: int, sz: int) -> int:
	return sx + sz * SDF_W + sy * SDF_SLICE


func get_cid(lx: int, y: int, lz: int) -> int:
	if lx < 0 or lx >= CHUNK_W or y < 0 or y >= CHUNK_H or lz < 0 or lz >= CHUNK_D:
		return VoxelCatalog.AIR_CID
	return cids[_idx(lx, y, lz)]


func set_cid(lx: int, y: int, lz: int, cid: int, temp_k: float = 290.0) -> void:
	if lx < 0 or lx >= CHUNK_W or y < 0 or y >= CHUNK_H or lz < 0 or lz >= CHUNK_D:
		return
	var i: int = _idx(lx, y, lz)
	var si: int = _sidx(lx, y, lz)
	var is_air_or_liq: bool = (cid == VoxelCatalog.AIR_CID) or VoxelCatalog.is_liquid_at(cid, temp_k)
	var target_sdf: float = 0.75
	if is_air_or_liq:
		target_sdf = -0.75
	if y == 0:
		target_sdf = 2.0
	elif y == CHUNK_H - 1:
		target_sdf = -2.0
	if cids[i] != cid or absf(temps[i] - temp_k) > 0.25 or (sdfs[si] > 0.0) != (target_sdf > 0.0):
		dirty_mesh = true
	cids[i] = cid
	temps[i] = temp_k
	sdfs[si] = target_sdf
	if target_sdf <= 0.0:
		_y_min_air = mini(_y_min_air, y)
	if target_sdf >= 0.0:
		_y_max_solid = maxi(_y_max_solid, y)


func get_temp(lx: int, y: int, lz: int) -> float:
	if lx < 0 or lx >= CHUNK_W or y < 0 or y >= CHUNK_H or lz < 0 or lz >= CHUNK_D:
		return ambient_temp_k
	return temps[_idx(lx, y, lz)]


func set_temp(lx: int, y: int, lz: int, temp_k: float) -> void:
	if lx < 0 or lx >= CHUNK_W or y < 0 or y >= CHUNK_H or lz < 0 or lz >= CHUNK_D:
		return
	var i: int = _idx(lx, y, lz)
	var old_t: float = temps[i]
	var cur_cid: int = cids[i]
	temps[i] = temp_k
	if cur_cid != VoxelCatalog.AIR_CID:
		var crossed_freeze: bool = (old_t < 273.15) != (temp_k < 273.15)
		var crossed_hot: bool = (old_t > 400.0) != (temp_k > 400.0)
		var was_liq: bool = VoxelCatalog.is_liquid_at(cur_cid, old_t)
		var now_liq: bool = VoxelCatalog.is_liquid_at(cur_cid, temp_k)
		if was_liq != now_liq:
			var si: int = _sidx(lx, y, lz)
			if now_liq:
				sdfs[si] = -0.75
				_y_min_air = mini(_y_min_air, y)
			else:
				sdfs[si] = 0.75
				_y_max_solid = maxi(_y_max_solid, y)
			dirty_mesh = true
		elif crossed_freeze or crossed_hot or absf(old_t - temp_k) >= 6.0:
			dirty_mesh = true


func get_sdf(sx: int, sy: int, sz: int) -> float:
	if sy < 0:
		return 2.0
	if sy >= CHUNK_H or sx < 0 or sx >= SDF_W or sz < 0 or sz >= SDF_D:
		return -2.0
	return sdfs[_sidx(sx, sy, sz)]


func set_sdf(sx: int, sy: int, sz: int, val: float, solid_cid: int = -1, temp_k: float = -1.0) -> void:
	if sx < 0 or sx >= SDF_W or sy < 0 or sy >= SDF_H or sz < 0 or sz >= SDF_D:
		return
	var clamped_v: float = clampf(val, -3.0, 3.0)
	if sy == 0:
		clamped_v = maxf(clamped_v, 1.5)
	elif sy == CHUNK_H - 1:
		clamped_v = minf(clamped_v, -1.5)

	var si: int = _sidx(sx, sy, sz)
	if absf(sdfs[si] - clamped_v) > 1e-4:
		dirty_mesh = true
	sdfs[si] = clamped_v
	if clamped_v <= 0.0:
		_y_min_air = mini(_y_min_air, sy)
	if clamped_v >= 0.0:
		_y_max_solid = maxi(_y_max_solid, sy)

	if sx < CHUNK_W and sz < CHUNK_D:
		var vi: int = _idx(sx, sy, sz)
		var cur_cid: int = cids[vi]
		var cur_t: float = temps[vi]
		var use_t: float = cur_t
		if temp_k >= 0.0:
			use_t = temp_k
		if clamped_v > 0.0:
			var cur_is_solid: bool = (cur_cid != VoxelCatalog.AIR_CID) and (not VoxelCatalog.is_liquid_at(cur_cid, cur_t))
			if solid_cid >= 0 and VoxelCatalog.has_cid(solid_cid) and not VoxelCatalog.is_liquid_at(solid_cid, use_t):
				if not cur_is_solid or cur_cid != solid_cid:
					dirty_mesh = true
				cids[vi] = solid_cid
				temps[vi] = use_t
			elif not cur_is_solid:
				var fallback_cid: int = _bedrock_cid
				if not VoxelCatalog.has_cid(fallback_cid):
					fallback_cid = VoxelCatalog.primary_solid_cid()
				cids[vi] = fallback_cid
				temps[vi] = use_t
				dirty_mesh = true
			elif temp_k >= 0.0 and absf(cur_t - temp_k) > 0.25:
				temps[vi] = temp_k
				dirty_mesh = true
		else:
			if cur_cid != VoxelCatalog.AIR_CID and not VoxelCatalog.is_liquid_at(cur_cid, cur_t):
				cids[vi] = VoxelCatalog.AIR_CID
				dirty_mesh = true


func surface_voxel_y(lx: int, lz: int) -> int:
	var clx: int = clampi(lx, 0, CHUNK_W - 1)
	var clz: int = clampi(lz, 0, CHUNK_D - 1)
	for y: int in range(CHUNK_H - 1, -1, -1):
		if cids[_idx(clx, y, clz)] != VoxelCatalog.AIR_CID:
			return mini(CHUNK_H, y + 1)
	return 1


func solid_surface_voxel_y(lx: int, lz: int) -> int:
	var clx: int = clampi(lx, 0, CHUNK_W - 1)
	var clz: int = clampi(lz, 0, CHUNK_D - 1)
	for y: int in range(CHUNK_H - 1, -1, -1):
		var i: int = _idx(clx, y, clz)
		var cid: int = cids[i]
		if cid != VoxelCatalog.AIR_CID and not VoxelCatalog.is_liquid_at(cid, temps[i]):
			return mini(CHUNK_H, y + 1)
	return 1


func solid_surface_height_m(lx: int, lz: int) -> float:
	var clx: int = clampi(lx, 0, CHUNK_W - 1)
	var clz: int = clampi(lz, 0, CHUNK_D - 1)
	for y: int in range(CHUNK_H - 2, -1, -1):
		var s0: float = 0.25 * (
			sdfs[_sidx(clx, y, clz)]
			+ sdfs[_sidx(clx + 1, y, clz)]
			+ sdfs[_sidx(clx, y, clz + 1)]
			+ sdfs[_sidx(clx + 1, y, clz + 1)]
		)
		var s1: float = 0.25 * (
			sdfs[_sidx(clx, y + 1, clz)]
			+ sdfs[_sidx(clx + 1, y + 1, clz)]
			+ sdfs[_sidx(clx, y + 1, clz + 1)]
			+ sdfs[_sidx(clx + 1, y + 1, clz + 1)]
		)
		if s0 >= 0.0 and s1 < 0.0:
			var denom: float = s0 - s1
			var t: float = clampf(s0 / denom, 0.0, 1.0) if absf(denom) > 1e-6 else 0.5
			return (float(y) + t) * VOXEL_SIZE
		if s0 >= 0.0 and y == CHUNK_H - 2:
			return float(y + 1) * VOXEL_SIZE
	return float(solid_surface_voxel_y(clx, clz)) * VOXEL_SIZE


func surface_height_m(lx: int, lz: int) -> float:
	var clx: int = clampi(lx, 0, CHUNK_W - 1)
	var clz: int = clampi(lz, 0, CHUNK_D - 1)
	var solid_h: float = solid_surface_height_m(clx, clz)
	var wy_idx: int = _idx(clx, WATER_Y, clz)
	var w_cid: int = cids[wy_idx]
	if w_cid != VoxelCatalog.AIR_CID and VoxelCatalog.is_liquid_at(w_cid, temps[wy_idx]):
		return maxf(solid_h, WATER_SURFACE_VOXEL_Y * VOXEL_SIZE)
	return solid_h


func get_hearth_locals() -> Array[Vector3i]:
	return _hearth_locals.duplicate()


func get_deposit_targets() -> Array[Dictionary]:
	return _deposit_targets.duplicate(true)


func build_from_data(
	c_coord: Vector2i,
	ov: Dictionary,
	c_data: Dictionary,
	edits: Dictionary,
	ambient_k: float = 290.0,
	defer_mesh: bool = false
) -> void:
	_ensure_nodes()
	chunk_coord = c_coord
	chunk_data = c_data
	ambient_temp_k = float(c_data.get("temperature_K", ambient_k))
	_static_body.set_meta("chunk_coord", chunk_coord)
	position = Vector3(float(chunk_coord.x * CHUNK_W) * VOXEL_SIZE, 0.0, float(chunk_coord.y * CHUNK_D) * VOXEL_SIZE)

	if c_data.has("compounds") or c_data.has("reactions"):
		VoxelCatalog.load_from_bridge(c_data)
	elif VoxelCatalog.all_cids().is_empty():
		var syms_raw: Variant = ov.get("element_symbols", c_data.get("element_symbols", []))
		if syms_raw is Array:
			VoxelCatalog.ensure_defaults(syms_raw as Array)
		else:
			VoxelCatalog.ensure_defaults([])

	_generate_voxels(ov, c_data, edits)
	if not defer_mesh:
		rebuild_mesh()
	rebuild_agents(c_data)


func _sample_overworld_elev(ov: Dictionary, cx: int, cy: int) -> float:
	var terrain_v: Variant = ov.get("terrain", {})
	var terrain: Dictionary = terrain_v as Dictionary if terrain_v is Dictionary else {}
	var elev_v: Variant = terrain.get("elevation", [])
	var elev_grid: Array = elev_v as Array if elev_v is Array else []
	var water_v: Variant = terrain.get("water", [])
	var water_grid: Array = water_v as Array if water_v is Array else []
	var h: int = elev_grid.size()
	if h == 0:
		return 0.5
	var first_row: Variant = elev_grid[0]
	if not (first_row is Array):
		return 0.5
	var w: int = (first_row as Array).size()
	if w <= 0:
		return 0.5
	var sx: int = clampi(cx, 0, w - 1)
	var sy: int = clampi(cy, 0, h - 1)
	var row_e: Array = elev_grid[sy] as Array
	var e: float = float(row_e[sx])
	if sy < water_grid.size():
		var row_w: Variant = water_grid[sy]
		if row_w is Array and sx < (row_w as Array).size():
			if bool((row_w as Array)[sx]):
				e = minf(e, 0.22)
	return e


func _sample_overworld_temp_grid(ov: Dictionary, cx: int, cy: int, fallback_k: float) -> float:
	var terrain_v: Variant = ov.get("terrain", {})
	var terrain: Dictionary = terrain_v as Dictionary if terrain_v is Dictionary else {}
	var tgrid_v: Variant = terrain.get("temperature_K", [])
	var tgrid: Array = tgrid_v as Array if tgrid_v is Array else []
	var h: int = tgrid.size()
	if h <= 0:
		return fallback_k
	var sy: int = clampi(cy, 0, h - 1)
	var row_v: Variant = tgrid[sy]
	if not (row_v is Array):
		return fallback_k
	var row: Array = row_v as Array
	if row.is_empty():
		return fallback_k
	var sx: int = clampi(cx, 0, row.size() - 1)
	return float(row[sx])


func _has_overworld_elev(ov: Dictionary) -> bool:
	var terrain_v: Variant = ov.get("terrain", {})
	if not (terrain_v is Dictionary):
		return false
	var elev_v: Variant = (terrain_v as Dictionary).get("elevation", [])
	return elev_v is Array and not (elev_v as Array).is_empty()


func _build_mineral_pool(ov: Dictionary, c_data: Dictionary, bedrock_cid: int) -> Array[int]:
	var pool: Array[int] = []
	var syms_raw: Variant = ov.get("element_symbols", c_data.get("element_symbols", VoxelCatalog.element_symbols()))
	var syms: Array = syms_raw as Array if syms_raw is Array else []
	var stock_raw: Variant = c_data.get("element_stock", c_data.get("stock", []))
	var stock_arr: Array = stock_raw as Array if stock_raw is Array else []

	for idx: int in range(syms.size()):
		var sym: String = String(syms[idx])
		if sym == "H" or sym == "O":
			continue
		var qty_val: float = float(stock_arr[idx]) if idx < stock_arr.size() else 10.0
		if qty_val <= 0.0:
			continue
		var cid: int = VoxelCatalog.find_cid_by_formula(sym + "2", -1)
		if cid < 0 or VoxelCatalog.is_liquid_at(cid, ambient_temp_k):
			cid = VoxelCatalog.find_cid_by_formula(sym, -1)
		if cid >= 0 and cid != bedrock_cid and not VoxelCatalog.is_liquid_at(cid, ambient_temp_k):
			var weight: int = clampi(int(round(log(1.0 + qty_val) * 0.45)), 1, 5)
			for _w: int in range(weight):
				pool.append(cid)

	var fuel_cid: int = VoxelCatalog.fuel_or_react_cid()
	if fuel_cid >= 0 and fuel_cid != bedrock_cid and not VoxelCatalog.is_liquid_at(fuel_cid, ambient_temp_k):
		pool.append(fuel_cid)

	if pool.is_empty():
		var all_c: Array[int] = VoxelCatalog.all_cids()
		for c: int in all_c:
			if c != bedrock_cid and not VoxelCatalog.is_liquid_at(c, ambient_temp_k):
				pool.append(c)
				if pool.size() >= 6:
					break
	if pool.is_empty():
		pool.append(bedrock_cid)
	return pool


func _pick_crust_and_top_cids(solid_cid: int, food_cid: int, fuel_cid: int) -> Dictionary:
	var cids_all: Array[int] = VoxelCatalog.all_cids()
	var si_cid: int = VoxelCatalog.find_cid_by_formula("Si2", -1)
	if si_cid < 0:
		si_cid = VoxelCatalog.find_cid_by_formula("Si", solid_cid)

	var c_cid: int = VoxelCatalog.find_cid_by_formula("C2", -1)
	if c_cid < 0:
		c_cid = VoxelCatalog.find_cid_by_formula("C", -1)

	var top_land_cid: int = -1
	for bio_f: String in ["CH2O", "C2H4O", "C2H4O2", "C3H6O3", "CH4O"]:
		var cand: int = VoxelCatalog.find_cid_by_formula(bio_f, -1)
		if cand >= 0 and not VoxelCatalog.is_liquid_at(cand, ambient_temp_k):
			top_land_cid = cand
			break
	if top_land_cid < 0:
		if food_cid >= 0 and not VoxelCatalog.is_liquid_at(food_cid, ambient_temp_k):
			top_land_cid = food_cid
		elif c_cid >= 0:
			top_land_cid = c_cid
		else:
			top_land_cid = solid_cid

	var sub_cid: int = c_cid if (c_cid >= 0 and c_cid != top_land_cid) else solid_cid
	var sand_cid: int = si_cid if si_cid >= 0 else solid_cid
	var trunk_cid: int = -1
	for tf: String in ["C2", "C", "C2H4O2", "CH4O"]:
		var cand: int = VoxelCatalog.find_cid_by_formula(tf, -1)
		if cand >= 0 and not VoxelCatalog.is_liquid_at(cand, ambient_temp_k):
			trunk_cid = cand
			break
	if trunk_cid < 0:
		trunk_cid = top_land_cid

	var leaf_cid: int = food_cid if (food_cid >= 0 and not VoxelCatalog.is_liquid_at(food_cid, ambient_temp_k)) else top_land_cid
	if leaf_cid == trunk_cid:
		for lf: String in ["C2H6O", "C2H4O", "CH2O", "C3H6O3"]:
			var cand: int = VoxelCatalog.find_cid_by_formula(lf, -1)
			if cand >= 0 and cand != trunk_cid and not VoxelCatalog.is_liquid_at(cand, ambient_temp_k):
				leaf_cid = cand
				break

	if fuel_cid >= 0 and sub_cid == solid_cid:
		for cc: int in cids_all:
			if cc != solid_cid and cc != top_land_cid and not VoxelCatalog.is_liquid_at(cc, ambient_temp_k):
				if VoxelCatalog.prop(cc, "hardness", 0.0) > 0.30:
					sub_cid = cc
					break

	return {
		"bedrock": solid_cid,
		"sub": sub_cid,
		"top_land": top_land_cid,
		"sand": sand_cid,
		"trunk": trunk_cid,
		"leaf": leaf_cid,
	}


func _generate_voxels(ov: Dictionary, c_data: Dictionary, edits: Dictionary) -> void:
	cids.fill(VoxelCatalog.AIR_CID)
	temps.fill(ambient_temp_k)
	sdfs.fill(-2.0)
	_y_min_air = CHUNK_H - 1
	_y_max_solid = 0
	_deposit_targets.clear()
	_flora_targets.clear()
	_hearth_locals.clear()

	var zone_id: int = int(c_data.get("zone_id", c_data.get("zone_label", 5)))
	var tiles_raw: Variant = c_data.get("tiles", [])
	var tiles: Array = tiles_raw as Array if tiles_raw is Array else []
	var src_grid: int = maxi(1, tiles.size())
	var world_seed: int = int(ov.get("world_seed", c_data.get("world_seed", 1)))
	var chunk_seed: int = int(c_data.get("chunk_seed", hash("%d:%d:%d" % [world_seed, chunk_coord.x, chunk_coord.y])))
	var is_water_cell: bool = bool(c_data.get("water", false))
	var moisture: float = float(c_data.get("moisture", 0.5))

	var solid_cid: int = VoxelCatalog.primary_solid_cid()
	var water_cid: int = VoxelCatalog.water_cid()
	var food_cid: int = int(c_data.get("food_cid", VoxelCatalog.food_or_bio_cid()))
	if not VoxelCatalog.has_cid(food_cid):
		food_cid = VoxelCatalog.food_or_bio_cid()
	var fuel_cid: int = VoxelCatalog.fuel_or_react_cid()

	var palette: Dictionary = _pick_crust_and_top_cids(solid_cid, food_cid, fuel_cid)
	var bedrock_cid: int = int(palette["bedrock"])
	var sub_cid: int = int(palette["sub"])
	var top_land_cid: int = int(palette["top_land"])
	var sand_cid: int = int(palette["sand"])
	var trunk_cid: int = int(palette["trunk"])
	var leaf_cid: int = int(palette["leaf"])

	_bedrock_cid = bedrock_cid
	_sub_cid = sub_cid
	_top_land_cid = top_land_cid
	_sand_cid = sand_cid
	_trunk_cid = trunk_cid
	_leaf_cid = leaf_cid
	_water_cid = water_cid

	var mineral_pool: Array[int] = _build_mineral_pool(ov, c_data, bedrock_cid)

	var has_ov_elev: bool = _has_overworld_elev(ov)
	var e00: float = _sample_overworld_elev(ov, chunk_coord.x, chunk_coord.y)
	var e10: float = _sample_overworld_elev(ov, chunk_coord.x + 1, chunk_coord.y)
	var e01: float = _sample_overworld_elev(ov, chunk_coord.x, chunk_coord.y + 1)
	var e11: float = _sample_overworld_elev(ov, chunk_coord.x + 1, chunk_coord.y + 1)

	var t00: float = _sample_overworld_temp_grid(ov, chunk_coord.x, chunk_coord.y, ambient_temp_k)
	var t10: float = _sample_overworld_temp_grid(ov, chunk_coord.x + 1, chunk_coord.y, ambient_temp_k)
	var t01: float = _sample_overworld_temp_grid(ov, chunk_coord.x, chunk_coord.y + 1, ambient_temp_k)
	var t11: float = _sample_overworld_temp_grid(ov, chunk_coord.x + 1, chunk_coord.y + 1, ambient_temp_k)

	var seed_f: float = float(world_seed)
	var base_wx: int = chunk_coord.x * CHUNK_W
	var base_wz: int = chunk_coord.y * CHUNK_D

	var col_ground_h := PackedFloat32Array()
	col_ground_h.resize(SDF_W * SDF_D)
	var col_temps := PackedFloat32Array()
	col_temps.resize(SDF_W * SDF_D)
	var col_water_flag := PackedByteArray()
	col_water_flag.resize(SDF_W * SDF_D)
	col_water_flag.fill(0)

	# Pass 1: Continuous world-coordinate SDF field across all (33 x 40 x 33) samples
	# Guarantee: sample coordinate sx == CHUNK_W evaluates identically to neighbor sx == 0
	for sz: int in range(SDF_D):
		var v: float = float(sz) / float(CHUNK_D)
		var wz: int = base_wz + sz
		var wz_m: float = float(wz) * VOXEL_SIZE
		var tz: int = clampi((mini(sz, CHUNK_D - 1) * src_grid) / CHUNK_D, 0, src_grid - 1)
		var row: Array = (tiles[tz] as Array) if (tz < tiles.size() and tiles[tz] is Array) else []
		var edge_z: float = float(mini(sz, CHUNK_D - sz))

		for sx: int in range(SDF_W):
			var u: float = float(sx) / float(CHUNK_W)
			var wx: int = base_wx + sx
			var wx_m: float = float(wx) * VOXEL_SIZE
			var edge_x: float = float(mini(sx, CHUNK_W - sx))
			var border_fade: float = clampf(minf(edge_x, edge_z) / 2.5, 0.0, 1.0)

			var bil_e: float = (e00 * (1.0 - u) + e10 * u) * (1.0 - v) + (e01 * (1.0 - u) + e11 * u) * v
			var bil_t: float = (t00 * (1.0 - u) + t10 * u) * (1.0 - v) + (t01 * (1.0 - u) + t11 * u) * v

			var s1: float = sin(wx_m * 0.14 + seed_f * 0.37) * cos(wz_m * 0.15 - seed_f * 0.19)
			var s2: float = sin(wx_m * 0.31 - wz_m * 0.27 + seed_f * 0.71)
			var s3: float = cos(wx_m * 0.56 + wz_m * 0.51 - seed_f * 1.13)
			var rolling: float = s1 * 3.1 + s2 * 1.35 + s3 * 0.52

			var raw_h: float = 10.6 + bil_e * 17.2 + rolling
			var water_basin: bool = bil_e <= 0.24
			if water_basin:
				var w_blend: float = clampf((0.28 - bil_e) / 0.08, 0.0, 1.0)
				w_blend = w_blend * w_blend * (3.0 - 2.0 * w_blend)
				raw_h = lerpf(raw_h, float(WATER_Y) - 2.6 + s2 * 0.75, w_blend)

			# Fallback water basin if overworld elevation wasn't supplied
			if not has_ov_elev and is_water_cell:
				raw_h = lerpf(raw_h, float(WATER_Y) - 2.4 + s2 * 0.6, border_fade)
				water_basin = true

			# Blend interior river tiles cleanly while keeping chunk borders strictly world-continuous
			var col_t: float = bil_t
			if sx < CHUNK_W and sz < CHUNK_D and not row.is_empty():
				var tx: int = clampi((sx * src_grid) / CHUNK_W, 0, src_grid - 1)
				var td: Dictionary = (row[tx] as Dictionary) if (tx < row.size() and row[tx] is Dictionary) else {}
				var tile_t: float = float(td.get("temperature_K", bil_t))
				col_t = lerpf(bil_t, tile_t, border_fade)
				if String(td.get("surface", "land")) == "water" and border_fade > 0.05:
					raw_h = lerpf(raw_h, float(WATER_Y) - 2.4 + s2 * 0.55, border_fade)
					water_basin = true

			raw_h = clampf(raw_h, 3.8, 29.5)
			var c_off: int = sx + sz * SDF_W
			col_ground_h[c_off] = raw_h
			col_temps[c_off] = col_t
			if water_basin or raw_h < float(WATER_Y) - 0.15:
				col_water_flag[c_off] = 1

			var is_frozen_water: bool = (col_t < 273.15) and (water_cid >= 0) and (raw_h < float(WATER_Y) + 0.35)

			for sy: int in range(SDF_H):
				if sy == 0:
					sdfs[_sidx(sx, sy, sz)] = 2.5
					continue
				if sy >= CHUNK_H - 1:
					sdfs[_sidx(sx, sy, sz)] = -2.5
					continue

				var sdf_val: float = raw_h - float(sy)
				var y_m: float = float(sy) * VOXEL_SIZE

				# Subtle 3D canyon / overhang perturbation strictly from world coordinates
				var oh_env: float = clampf(1.0 - absf(sdf_val) / 2.8, 0.0, 1.0)
				var oh_wave: float = sin(wx_m * 0.42 + y_m * 0.65 + seed_f * 0.5) * cos(wz_m * 0.44 - y_m * 0.55)
				sdf_val += oh_wave * 0.65 * oh_env

				# Occasional smooth subterranean grotto pockets below thick ridges
				if sy >= 3 and float(sy) < raw_h - 3.6 and raw_h > float(WATER_Y) + 3.5:
					var cave_n: float = (
						sin(wx_m * 0.36 + seed_f * 0.9) * cos(y_m * 0.52 + wz_m * 0.34)
						+ cos(wz_m * 0.41 - y_m * 0.45 + seed_f * 0.3)
					)
					if cave_n > 1.62:
						sdf_val = minf(sdf_val, -(cave_n - 1.62) * 2.4)

				# Freezing water becomes continuous solid icy SDF terrain across chunk borders
				if is_frozen_water and sy <= WATER_Y:
					sdf_val = maxf(sdf_val, float(WATER_Y) + 0.35 - float(sy))

				var final_s: float = clampf(sdf_val, -2.5, 2.5)
				sdfs[_sidx(sx, sy, sz)] = final_s
				if final_s >= 0.0 and sy > _y_max_solid:
					_y_max_solid = sy
				if final_s <= 0.0 and sy < _y_min_air:
					_y_min_air = sy

	# Pass 2: Synchronize voxel compound IDs (cids) and temperatures (temps) from SDF
	for lz: int in range(CHUNK_D):
		var wz: int = base_wz + lz
		for lx: int in range(CHUNK_W):
			var wx: int = base_wx + lx
			var c_off: int = lx + lz * SDF_W
			var raw_h: float = col_ground_h[c_off]
			var col_t: float = col_temps[c_off]
			var col_is_water: bool = col_water_flag[c_off] == 1

			# Determine highest solid voxel in this column for soil/subsoil/bedrock strata & water fill
			var top_solid_y: int = 0
			for sy: int in range(CHUNK_H - 2, -1, -1):
				if sdfs[_sidx(lx, sy, lz)] > 0.0:
					top_solid_y = sy
					break

			var top_cid: int = top_land_cid
			var sub_layer_cid: int = sub_cid
			if col_t < 273.15 and water_cid >= 0:
				top_cid = water_cid
				sub_layer_cid = sand_cid
			elif zone_id == 6 or moisture < 0.26 or col_is_water or top_solid_y <= WATER_Y + 1 or top_solid_y >= 26:
				top_cid = sand_cid if top_solid_y <= 27 else bedrock_cid
				sub_layer_cid = sand_cid if top_solid_y <= 25 else bedrock_cid

			for y: int in range(CHUNK_H - 1):
				var si: int = _sidx(lx, y, lz)
				var vi: int = _idx(lx, y, lz)
				var sv: float = sdfs[si]
				if sv > 0.0:
					var cid: int = bedrock_cid
					var above_air: bool = (y + 1 >= CHUNK_H) or (sdfs[_sidx(lx, y + 1, lz)] <= 0.0)
					if col_t < 273.15 and water_cid >= 0 and y <= WATER_Y and float(y) > raw_h:
						cid = water_cid
					elif above_air or y == top_solid_y:
						cid = top_cid
					elif y >= top_solid_y - 3 and y > 1:
						cid = sub_layer_cid
					elif y >= 1:
						var vein_wave: float = sin(float(wx) * 0.29 + float(y) * 0.41) + cos(float(wz) * 0.31 - float(y) * 0.37)
						var seam_hash: int = absi(hash("%d:%d:%d:%d" % [world_seed, wx, y, wz])) % 100
						if vein_wave > 1.02 or seam_hash < 12:
							var pidx: int = absi(hash("%d:%d:%d" % [world_seed, wx >> 1, wz >> 1]) + y * 7) % mineral_pool.size()
							cid = mineral_pool[pidx]
					cids[vi] = cid
					temps[vi] = col_t
				elif y <= WATER_Y and y > top_solid_y and water_cid >= 0 and (col_is_water or top_solid_y < WATER_Y):
					# Liquid water basin below WATER_Y (keeps sdfs <= 0.0 so terrain lake bed stays carved)
					cids[vi] = water_cid
					temps[vi] = col_t

	# Exclusion centers around actors so flora never buries spawns or structures
	var clear_pts: Array[Vector2] = []
	var actors_raw: Variant = c_data.get("actors", c_data.get("agents", []))
	if actors_raw is Array:
		for ag_v: Variant in (actors_raw as Array):
			if ag_v is Dictionary:
				var ag: Dictionary = ag_v as Dictionary
				var ax: int = clampi(int(round((float(ag.get("lx", src_grid * 0.5)) + 0.5) * float(CHUNK_W) / float(src_grid))), 2, CHUNK_W - 3)
				var az: int = clampi(int(round((float(ag.get("ly", src_grid * 0.5)) + 0.5) * float(CHUNK_D) / float(src_grid))), 2, CHUNK_D - 3)
				clear_pts.append(Vector2(float(ax), float(az)))

	# Pass 3: Smooth SDF architecture, boulders & sculptural branching flora
	_build_emergent_deposits(c_data, src_grid, chunk_seed, clear_pts)
	_build_procedural_rocks(c_data, src_grid, chunk_seed, mineral_pool, clear_pts)
	_build_procedural_flora(c_data, src_grid, chunk_seed, moisture, trunk_cid, leaf_cid, clear_pts)

	# Pass 4: Apply sparse voxel & smooth SDF edits on top
	for raw_k: Variant in edits.keys():
		var loc: Vector3i = _parse_edit_key(raw_k)
		if loc.x < 0 or loc.x >= SDF_W or loc.y < 0 or loc.y >= SDF_H or loc.z < 0 or loc.z >= SDF_D:
			continue
		var ev: Variant = edits[raw_k]
		var e_cid: int = VoxelCatalog.AIR_CID
		var e_temp: float = ambient_temp_k
		var has_sdf_edit: bool = false
		var e_sdf: float = 0.0
		if ev is Dictionary:
			var ed: Dictionary = ev as Dictionary
			e_cid = int(ed.get("cid", VoxelCatalog.AIR_CID))
			e_temp = float(ed.get("temp_k", ed.get("temp_K", ambient_temp_k)))
			if ed.has("sdf"):
				has_sdf_edit = true
				e_sdf = float(ed["sdf"])
		elif ev is Array:
			var ea: Array = ev as Array
			if ea.size() >= 1:
				e_cid = int(ea[0])
			if ea.size() >= 2:
				e_temp = float(ea[1])
			if ea.size() >= 3:
				has_sdf_edit = true
				e_sdf = float(ea[2])
		else:
			e_cid = int(ev)

		if has_sdf_edit:
			set_sdf(loc.x, loc.y, loc.z, e_sdf, e_cid, e_temp)
		elif loc.x < CHUNK_W and loc.z < CHUNK_D:
			set_cid(loc.x, loc.y, loc.z, e_cid, e_temp)

	dirty_mesh = true


func _parse_edit_key(raw_k: Variant) -> Vector3i:
	if raw_k is Vector3i:
		return raw_k as Vector3i
	var s: String = String(raw_k)
	var parts: PackedStringArray = s.split(",")
	if parts.size() == 3:
		return Vector3i(int(parts[0]), int(parts[1]), int(parts[2]))
	return Vector3i(-1, -1, -1)


# --- Smooth SDF Shape Stamping Primitives (Positive-Inside Convention) ---

func _smax(a: float, b: float, k: float) -> float:
	if k <= 1e-4:
		return maxf(a, b)
	var h: float = clampf(0.5 + 0.5 * (b - a) / k, 0.0, 1.0)
	return lerpf(a, b, h) + k * h * (1.0 - h)


func _stamp_sdf_ellipsoid(
	center: Vector3,
	radii: Vector3,
	cid: int,
	temp_k: float,
	smooth_k: float = 0.25,
	ridge_amp: float = 0.0,
	record_hearth: bool = false
) -> void:
	var rx: float = maxf(0.2, radii.x)
	var ry: float = maxf(0.2, radii.y)
	var rz: float = maxf(0.2, radii.z)
	var pad: float = smooth_k + ridge_amp + 1.0
	var x0: int = clampi(floori(center.x - rx - pad), 1, CHUNK_W - 1)
	var x1: int = clampi(ceili(center.x + rx + pad), 1, CHUNK_W - 1)
	var y0: int = clampi(floori(center.y - ry - pad), 1, CHUNK_H - 2)
	var y1: int = clampi(ceili(center.y + ry + pad), 1, CHUNK_H - 2)
	var z0: int = clampi(floori(center.z - rz - pad), 1, CHUNK_D - 1)
	var z1: int = clampi(ceili(center.z + rz + pad), 1, CHUNK_D - 1)
	var min_r: float = minf(rx, minf(ry, rz))

	for sy: int in range(y0, y1 + 1):
		var dy: float = (float(sy) - center.y) / ry
		for sz: int in range(z0, z1 + 1):
			var dz: float = (float(sz) - center.z) / rz
			for sx: int in range(x0, x1 + 1):
				var dx: float = (float(sx) - center.x) / rx
				var ell_dist: float = sqrt(dx * dx + dy * dy + dz * dz)
				var d: float = (1.0 - ell_dist) * min_r
				if ridge_amp > 0.0:
					d += sin(float(sx) * 2.1 + float(sy) * 1.4) * cos(float(sz) * 2.1) * ridge_amp
				if d < -smooth_k - 0.5:
					continue
				var si: int = _sidx(sx, sy, sz)
				var old_s: float = sdfs[si]
				var new_s: float = clampf(_smax(old_s, d, smooth_k), -2.5, 2.5)
				sdfs[si] = new_s
				if new_s >= 0.0 and sy > _y_max_solid:
					_y_max_solid = sy
				if d > 0.0 or (new_s > 0.0 and d > old_s - 0.2):
					var vi: int = _idx(sx, sy, sz)
					cids[vi] = cid
					temps[vi] = temp_k
					if record_hearth:
						_hearth_locals.append(Vector3i(sx, sy, sz))


func _stamp_sdf_capsule(
	a: Vector3,
	b: Vector3,
	r_a: float,
	r_b: float,
	cid: int,
	temp_k: float,
	smooth_k: float = 0.22,
	record_hearth: bool = false
) -> void:
	var max_r: float = maxf(r_a, r_b) + smooth_k + 1.0
	var x0: int = clampi(floori(minf(a.x, b.x) - max_r), 1, CHUNK_W - 1)
	var x1: int = clampi(ceili(maxf(a.x, b.x) + max_r), 1, CHUNK_W - 1)
	var y0: int = clampi(floori(minf(a.y, b.y) - max_r), 1, CHUNK_H - 2)
	var y1: int = clampi(ceili(maxf(a.y, b.y) + max_r), 1, CHUNK_H - 2)
	var z0: int = clampi(floori(minf(a.z, b.z) - max_r), 1, CHUNK_D - 1)
	var z1: int = clampi(ceili(maxf(a.z, b.z) + max_r), 1, CHUNK_D - 1)

	var ab: Vector3 = b - a
	var ab_len2: float = maxf(1e-5, ab.length_squared())

	for sy: int in range(y0, y1 + 1):
		for sz: int in range(z0, z1 + 1):
			for sx: int in range(x0, x1 + 1):
				var p := Vector3(float(sx), float(sy), float(sz))
				var h: float = clampf((p - a).dot(ab) / ab_len2, 0.0, 1.0)
				var r_here: float = lerpf(r_a, r_b, h)
				var dist: float = p.distance_to(a + ab * h)
				var d: float = r_here - dist
				if d < -smooth_k - 0.5:
					continue
				var si: int = _sidx(sx, sy, sz)
				var old_s: float = sdfs[si]
				var new_s: float = clampf(_smax(old_s, d, smooth_k), -2.5, 2.5)
				sdfs[si] = new_s
				if new_s >= 0.0 and sy > _y_max_solid:
					_y_max_solid = sy
				if d > 0.0 or (new_s > 0.0 and d > old_s - 0.2):
					var vi: int = _idx(sx, sy, sz)
					cids[vi] = cid
					temps[vi] = temp_k
					if record_hearth:
						_hearth_locals.append(Vector3i(sx, sy, sz))


func _stamp_sdf_torus(
	center: Vector3,
	major_r: float,
	minor_r: float,
	cid: int,
	temp_k: float,
	smooth_k: float = 0.22,
	record_hearth: bool = false
) -> void:
	var span_xz: float = major_r + minor_r + smooth_k + 1.0
	var span_y: float = minor_r + smooth_k + 1.0
	var x0: int = clampi(floori(center.x - span_xz), 1, CHUNK_W - 1)
	var x1: int = clampi(ceili(center.x + span_xz), 1, CHUNK_W - 1)
	var y0: int = clampi(floori(center.y - span_y), 1, CHUNK_H - 2)
	var y1: int = clampi(ceili(center.y + span_y), 1, CHUNK_H - 2)
	var z0: int = clampi(floori(center.z - span_xz), 1, CHUNK_D - 1)
	var z1: int = clampi(ceili(center.z + span_xz), 1, CHUNK_D - 1)

	for sy: int in range(y0, y1 + 1):
		var dy: float = float(sy) - center.y
		for sz: int in range(z0, z1 + 1):
			var dz: float = float(sz) - center.z
			for sx: int in range(x0, x1 + 1):
				var dx: float = float(sx) - center.x
				var qx: float = sqrt(dx * dx + dz * dz) - major_r
				var d: float = minor_r - sqrt(qx * qx + dy * dy)
				if d < -smooth_k - 0.5:
					continue
				var si: int = _sidx(sx, sy, sz)
				var old_s: float = sdfs[si]
				var new_s: float = clampf(_smax(old_s, d, smooth_k), -2.5, 2.5)
				sdfs[si] = new_s
				if new_s >= 0.0 and sy > _y_max_solid:
					_y_max_solid = sy
				if d > 0.0 or (new_s > 0.0 and d > old_s - 0.2):
					var vi: int = _idx(sx, sy, sz)
					cids[vi] = cid
					temps[vi] = temp_k
					if record_hearth:
						_hearth_locals.append(Vector3i(sx, sy, sz))


func _carve_sdf_sphere(center: Vector3, radius: float) -> void:
	var pad: float = radius + 1.0
	var x0: int = clampi(floori(center.x - pad), 1, CHUNK_W - 1)
	var x1: int = clampi(ceili(center.x + pad), 1, CHUNK_W - 1)
	var y0: int = clampi(floori(center.y - pad), 1, CHUNK_H - 2)
	var y1: int = clampi(ceili(center.y + pad), 1, CHUNK_H - 2)
	var z0: int = clampi(floori(center.z - pad), 1, CHUNK_D - 1)
	var z1: int = clampi(ceili(center.z + pad), 1, CHUNK_D - 1)

	for sy: int in range(y0, y1 + 1):
		for sz: int in range(z0, z1 + 1):
			for sx: int in range(x0, x1 + 1):
				var p := Vector3(float(sx), float(sy), float(sz))
				var carve_d: float = radius - p.distance_to(center)
				if carve_d <= -0.5:
					continue
				var si: int = _sidx(sx, sy, sz)
				var new_s: float = clampf(minf(sdfs[si], -carve_d), -2.5, 2.5)
				sdfs[si] = new_s
				if new_s <= 0.0:
					if sy < _y_min_air:
						_y_min_air = sy
					cids[_idx(sx, sy, sz)] = VoxelCatalog.AIR_CID


func _carve_sdf_capsule(a: Vector3, b: Vector3, radius: float) -> void:
	var pad: float = radius + 1.0
	var x0: int = clampi(floori(minf(a.x, b.x) - pad), 1, CHUNK_W - 1)
	var x1: int = clampi(ceili(maxf(a.x, b.x) + pad), 1, CHUNK_W - 1)
	var y0: int = clampi(floori(minf(a.y, b.y) - pad), 1, CHUNK_H - 2)
	var y1: int = clampi(ceili(maxf(a.y, b.y) + pad), 1, CHUNK_H - 2)
	var z0: int = clampi(floori(minf(a.z, b.z) - pad), 1, CHUNK_D - 1)
	var z1: int = clampi(ceili(maxf(a.z, b.z) + pad), 1, CHUNK_D - 1)

	var ab: Vector3 = b - a
	var ab_len2: float = maxf(1e-5, ab.length_squared())

	for sy: int in range(y0, y1 + 1):
		for sz: int in range(z0, z1 + 1):
			for sx: int in range(x0, x1 + 1):
				var p := Vector3(float(sx), float(sy), float(sz))
				var h: float = clampf((p - a).dot(ab) / ab_len2, 0.0, 1.0)
				var carve_d: float = radius - p.distance_to(a + ab * h)
				if carve_d <= -0.5:
					continue
				var si: int = _sidx(sx, sy, sz)
				var new_s: float = clampf(minf(sdfs[si], -carve_d), -2.5, 2.5)
				sdfs[si] = new_s
				if new_s <= 0.0:
					if sy < _y_min_air:
						_y_min_air = sy
					cids[_idx(sx, sy, sz)] = VoxelCatalog.AIR_CID


# --- Emergent AI MatterLayer Architecture (Zero STRUCT_* Presets) ---

func _deposit_dominant_role(dep: Dictionary, cid: int) -> String:
	var dom: String = String(dep.get("dominant_role", ""))
	if VoxelCatalog.ROLE_NAMES.has(dom):
		return dom
	var roles_raw: Variant = dep.get("roles", null)
	if roles_raw is Dictionary:
		var rdict: Dictionary = roles_raw as Dictionary
		if not rdict.is_empty():
			var best_r: String = ""
			var best_s: float = -1.0
			for rname: String in VoxelCatalog.ROLE_NAMES:
				if rdict.has(rname):
					var v: float = float(rdict[rname])
					var score: float = maxf(0.0, 1.0 - v) if (rname == "move" or rname == "store") else maxf(0.0, v - 1.0)
					if score > best_s:
						best_s = score
						best_r = rname
			if not best_r.is_empty():
				return best_r
	return VoxelCatalog.emergent_role_label(cid)


func _build_emergent_deposits(c_data: Dictionary, src_grid: int, chunk_seed: int, clear_pts: Array[Vector2]) -> void:
	var deposits_raw: Variant = c_data.get("matter_deposits", [])
	var deposits: Array[Dictionary] = []
	if deposits_raw is Array:
		for dv: Variant in (deposits_raw as Array):
			if dv is Dictionary:
				deposits.append(dv as Dictionary)

	if deposits.is_empty():
		var props_raw: Variant = c_data.get("props", [])
		if props_raw is Array:
			for pv: Variant in (props_raw as Array):
				if pv is Dictionary:
					var pd: Dictionary = pv as Dictionary
					var knd: String = String(pd.get("kind", ""))
					if knd == "waste_drop" or knd == "player_drop":
						var pcid: int = int(pd.get("cid", -1))
						var pqty: float = float(pd.get("qty", 0.0))
						if pcid >= 0 and pqty > 0.0:
							deposits.append({
								"cid": pcid,
								"qty": pqty,
								"lx": int(pd.get("lx", src_grid / 2)),
								"ly": int(pd.get("ly", src_grid / 2)),
							})

	if deposits.is_empty():
		return

	var base_offsets: Array[Vector2i] = [
		Vector2i(16, 16),
		Vector2i(10, 14),
		Vector2i(22, 15),
		Vector2i(15, 22),
		Vector2i(16, 9),
		Vector2i(9, 21),
		Vector2i(23, 21),
	]

	for d_idx: int in range(deposits.size()):
		var dep: Dictionary = deposits[d_idx]
		var cid: int = int(dep.get("cid", -1))
		var qty: float = float(dep.get("qty", 0.0))
		if cid < 0 or qty <= 0.001 or not VoxelCatalog.has_cid(cid):
			continue

		var role: String = _deposit_dominant_role(dep, cid)
		var cx_loc: int
		var cz_loc: int
		if dep.has("lx") and (dep.has("ly") or dep.has("lz")):
			var raw_x: float = float(dep.get("lx", src_grid * 0.5))
			var raw_z: float = float(dep.get("lz", dep.get("ly", src_grid * 0.5)))
			cx_loc = clampi(int(round((raw_x + 0.5) * float(CHUNK_W) / float(src_grid))), 4, CHUNK_W - 5)
			cz_loc = clampi(int(round((raw_z + 0.5) * float(CHUNK_D) / float(src_grid))), 4, CHUNK_D - 5)
		else:
			var slot: Vector2i = base_offsets[d_idx % base_offsets.size()]
			var jx: int = (absi(hash(chunk_seed + d_idx * 31)) % 5) - 2
			var jz: int = (absi(hash(chunk_seed + d_idx * 97)) % 5) - 2
			cx_loc = clampi(slot.x + jx, 4, CHUNK_W - 5)
			cz_loc = clampi(slot.y + jz, 4, CHUNK_D - 5)

		if solid_surface_voxel_y(cx_loc, cz_loc) <= WATER_Y:
			var best_pt := Vector2i(cx_loc, cz_loc)
			var best_dist: int = 9999
			for tz: int in range(4, CHUNK_D - 4, 2):
				for tx: int in range(4, CHUNK_W - 4, 2):
					if solid_surface_voxel_y(tx, tz) > WATER_Y:
						var d2: int = (tx - cx_loc) * (tx - cx_loc) + (tz - cz_loc) * (tz - cz_loc)
						if d2 < best_dist:
							best_dist = d2
							best_pt = Vector2i(tx, tz)
			cx_loc = best_pt.x
			cz_loc = best_pt.y

		clear_pts.append(Vector2(float(cx_loc), float(cz_loc)))

		var budget: int = clampi(int(ceil(sqrt(qty) * 5.0 + qty * 0.6)), 4, 56)
		var placed_pos: Vector3i = Vector3i(cx_loc, solid_surface_voxel_y(cx_loc, cz_loc), cz_loc)

		match role:
			"store":
				placed_pos = _build_role_store(cx_loc, cz_loc, cid, budget)
			"defend":
				placed_pos = _build_role_defend(cx_loc, cz_loc, cid, budget)
			"move":
				placed_pos = _build_role_move(cx_loc, cz_loc, cid, budget)
			"react":
				placed_pos = _build_role_react(cx_loc, cz_loc, cid, budget)
			"harvest":
				placed_pos = _build_role_harvest(cx_loc, cz_loc, cid, budget)
			_:
				placed_pos = _build_role_store(cx_loc, cz_loc, cid, budget)

		_deposit_targets.append({
			"cid": cid,
			"pos": placed_pos,
			"role": role,
			"qty": qty,
		})


func _build_role_store(cx: int, cz: int, cid: int, budget: int) -> Vector3i:
	# Smooth hollowed geodesic dome silo with circular tunnel archway on +Z
	var base_y_m: float = solid_surface_height_m(cx, cz) / VOXEL_SIZE
	var base_y: int = clampi(int(round(base_y_m)), 2, CHUNK_H - 8)
	var r_out: float = clampf(2.1 + float(budget) * 0.032, 2.2, 3.8)
	var center := Vector3(float(cx), base_y_m + 0.15, float(cz))
	_stamp_sdf_ellipsoid(center, Vector3(r_out, r_out * 0.92, r_out), cid, ambient_temp_k, 0.25)
	_carve_sdf_sphere(center + Vector3(0.0, 0.35, 0.0), maxf(1.1, r_out - 0.95))
	_carve_sdf_capsule(
		Vector3(float(cx), base_y_m + 0.75, float(cz) + 0.3),
		Vector3(float(cx), base_y_m + 0.75, float(cz) + r_out + 1.1),
		1.05
	)
	return Vector3i(cx, base_y, mini(CHUNK_D - 2, cz + 2))


func _build_role_defend(cx: int, cz: int, cid: int, budget: int) -> Vector3i:
	# Curved slanted rampart wall ridge facing outward
	var base_y_m: float = solid_surface_height_m(cx, cz) / VOXEL_SIZE
	var base_y: int = clampi(int(round(base_y_m)), 2, CHUNK_H - 8)
	var wall_h: float = clampf(2.0 + float(budget) * 0.045, 2.2, 4.2)
	var span: float = clampf(2.4 + float(budget) * 0.03, 2.4, 3.8)
	var p_left := Vector3(float(cx) - span, solid_surface_height_m(maxi(2, cx - 3), cz) / VOXEL_SIZE + 0.2, float(cz) - 0.5)
	var p_mid_l := Vector3(float(cx) - span * 0.45, base_y_m + wall_h * 0.55, float(cz) - 1.35)
	var p_mid_r := Vector3(float(cx) + span * 0.45, base_y_m + wall_h * 0.55, float(cz) - 1.35)
	var p_right := Vector3(float(cx) + span, solid_surface_height_m(mini(CHUNK_W - 3, cx + 3), cz) / VOXEL_SIZE + 0.2, float(cz) - 0.5)
	_stamp_sdf_capsule(p_left, p_mid_l, 0.85, 1.05, cid, ambient_temp_k, 0.30)
	_stamp_sdf_capsule(p_mid_l, p_mid_r, 1.05, 1.05, cid, ambient_temp_k, 0.30)
	_stamp_sdf_capsule(p_mid_r, p_right, 1.05, 0.85, cid, ambient_temp_k, 0.30)
	return Vector3i(cx, base_y, cz)


func _build_role_move(cx: int, cz: int, cid: int, budget: int) -> Vector3i:
	# Beveled smooth arched causeway ramp across uneven ground
	var half_len: float = clampf(2.5 + float(budget) * 0.08, 2.5, 6.2)
	var dir_x: float = 1.0 if cx <= 16 else -1.0
	var sx_a: int = clampi(int(round(float(cx) - half_len * dir_x)), 2, CHUNK_W - 3)
	var sx_b: int = clampi(int(round(float(cx) + half_len * dir_x)), 2, CHUNK_W - 3)
	var ya: float = solid_surface_height_m(sx_a, cz) / VOXEL_SIZE - 0.25
	var yb: float = solid_surface_height_m(sx_b, cz) / VOXEL_SIZE - 0.25
	var ymid: float = solid_surface_height_m(cx, cz) / VOXEL_SIZE + 0.15
	var pa := Vector3(float(sx_a), ya, float(cz))
	var pmid := Vector3(float(cx), ymid, float(cz))
	var pb := Vector3(float(sx_b), yb, float(cz))
	_stamp_sdf_capsule(pa, pmid, 0.95, 1.15, cid, ambient_temp_k, 0.25)
	_stamp_sdf_capsule(pmid, pb, 1.15, 0.95, cid, ambient_temp_k, 0.25)
	_carve_sdf_capsule(pa + Vector3(0.0, 2.0, 0.0), pmid + Vector3(0.0, 2.0, 0.0), 1.35)
	_carve_sdf_capsule(pmid + Vector3(0.0, 2.0, 0.0), pb + Vector3(0.0, 2.0, 0.0), 1.35)
	return Vector3i(cx, clampi(int(round(ymid)), 2, CHUNK_H - 4), cz)


func _build_role_react(cx: int, cz: int, cid: int, budget: int) -> Vector3i:
	# Concave sculpted catalytic basin / hearth ring heated above ambient (+45 K)
	var hearth_temp: float = ambient_temp_k + 45.0
	var base_y_m: float = solid_surface_height_m(cx, cz) / VOXEL_SIZE
	var base_y: int = clampi(int(round(base_y_m)), 2, CHUNK_H - 6)
	var major_r: float = clampf(1.6 + float(budget) * 0.025, 1.6, 2.6)
	var center := Vector3(float(cx), base_y_m + 0.35, float(cz))
	_stamp_sdf_torus(center, major_r, 0.85, cid, hearth_temp, 0.24, true)
	_stamp_sdf_ellipsoid(Vector3(float(cx), base_y_m - 0.15, float(cz)), Vector3(major_r * 0.85, 0.65, major_r * 0.85), cid, hearth_temp, 0.20, 0.0, true)
	_carve_sdf_sphere(Vector3(float(cx), base_y_m + 0.85, float(cz)), maxf(0.85, major_r * 0.62))
	return Vector3i(cx, base_y, cz)


func _build_role_harvest(cx: int, cz: int, cid: int, budget: int) -> Vector3i:
	# Smooth twin-arched gateway & elevated canopy collector ring
	var base_y_m: float = solid_surface_height_m(cx, cz) / VOXEL_SIZE
	var base_y: int = clampi(int(round(base_y_m)), 2, CHUNK_H - 9)
	var arch_h: float = clampf(3.0 + float(budget) * 0.04, 3.0, 4.8)
	var p_fl := Vector3(float(cx) - 2.1, base_y_m - 0.2, float(cz) - 1.2)
	var p_fr := Vector3(float(cx) + 2.1, base_y_m - 0.2, float(cz) - 1.2)
	var p_bl := Vector3(float(cx) - 2.1, base_y_m - 0.2, float(cz) + 1.6)
	var p_br := Vector3(float(cx) + 2.1, base_y_m - 0.2, float(cz) + 1.6)
	var apex_f := Vector3(float(cx), base_y_m + arch_h, float(cz) - 1.0)
	var apex_b := Vector3(float(cx), base_y_m + arch_h, float(cz) + 1.4)
	_stamp_sdf_capsule(p_fl, apex_f, 0.72, 0.62, cid, ambient_temp_k, 0.22)
	_stamp_sdf_capsule(p_fr, apex_f, 0.72, 0.62, cid, ambient_temp_k, 0.22)
	_stamp_sdf_capsule(p_bl, apex_b, 0.72, 0.62, cid, ambient_temp_k, 0.22)
	_stamp_sdf_capsule(p_br, apex_b, 0.72, 0.62, cid, ambient_temp_k, 0.22)
	_stamp_sdf_capsule(apex_f, apex_b, 0.72, 0.72, cid, ambient_temp_k, 0.25)
	return Vector3i(cx, base_y, cz)


# --- Smooth Anisotropic Mineral Boulders & Sculptural Branching Bio-Flora ---

func _build_procedural_rocks(
	c_data: Dictionary,
	src_grid: int,
	chunk_seed: int,
	mineral_pool: Array[int],
	clear_pts: Array[Vector2]
) -> void:
	if mineral_pool.is_empty():
		return
	var props_raw: Variant = c_data.get("props", [])
	var rock_sites: Array[Dictionary] = []
	if props_raw is Array:
		for pv: Variant in (props_raw as Array):
			if pv is Dictionary:
				var pd: Dictionary = pv as Dictionary
				if String(pd.get("kind", "")) == "rock":
					var rx: int = clampi(int(round((float(pd.get("lx", src_grid * 0.5)) + 0.5) * float(CHUNK_W) / float(src_grid))), 3, CHUNK_W - 4)
					var rz: int = clampi(int(round((float(pd.get("ly", src_grid * 0.5)) + 0.5) * float(CHUNK_D) / float(src_grid))), 3, CHUNK_D - 4)
					rock_sites.append({"lx": rx, "lz": rz, "variant": int(pd.get("variant", rock_sites.size()))})
					if rock_sites.size() >= 10:
						break

	# Guarantee subtle geological mineral clusters even on sparse placeholder chunks
	if rock_sites.size() < 3:
		for k: int in range(3):
			var rx: int = 3 + (absi(hash(chunk_seed + k * 79 + 11)) % (CHUNK_W - 6))
			var rz: int = 3 + (absi(hash(chunk_seed + k * 149 + 29)) % (CHUNK_D - 6))
			rock_sites.append({"lx": rx, "lz": rz, "variant": k})

	for ridx: int in range(rock_sites.size()):
		var rs: Dictionary = rock_sites[ridx]
		var rx: int = int(rs["lx"])
		var rz: int = int(rs["lz"])
		var p2 := Vector2(float(rx), float(rz))
		var too_close: bool = false
		for cp: Vector2 in clear_pts:
			if p2.distance_to(cp) < 3.4:
				too_close = true
				break
		if too_close:
			continue
		var by_i: int = solid_surface_voxel_y(rx, rz)
		if by_i <= WATER_Y or by_i >= CHUNK_H - 6:
			continue
		clear_pts.append(p2)

		var by_f: float = solid_surface_height_m(rx, rz) / VOXEL_SIZE
		var variant: int = int(rs["variant"])
		var r_cid: int = mineral_pool[absi(chunk_seed + ridx * 17) % mineral_pool.size()]
		var ang: float = float(absi(hash(chunk_seed + ridx * 43)) % 628) * 0.01

		# Main anisotropic boulder lobe embedded smoothly into hill
		var rx_rad: float = 1.45 + float(variant % 3) * 0.25
		var ry_rad: float = 1.05 + float((variant + 1) % 3) * 0.22
		var rz_rad: float = 1.35 + float((variant + 2) % 2) * 0.30
		var main_c := Vector3(float(rx), by_f + 0.12, float(rz))
		_stamp_sdf_ellipsoid(main_c, Vector3(rx_rad, ry_rad, rz_rad), r_cid, ambient_temp_k, 0.26, 0.16)

		# Secondary tilted mineral crystal rib / outcrop lobe
		var dir_x: float = cos(ang)
		var dir_z: float = sin(ang)
		var rib_a := main_c + Vector3(dir_x * 0.35, -0.15, dir_z * 0.35)
		var rib_b := main_c + Vector3(dir_x * 1.15, 1.35 + float(variant % 2) * 0.45, dir_z * 1.15)
		_stamp_sdf_capsule(rib_a, rib_b, 0.82, 0.42, r_cid, ambient_temp_k, 0.18)


func _build_procedural_flora(
	c_data: Dictionary,
	src_grid: int,
	chunk_seed: int,
	moisture: float,
	trunk_cid: int,
	leaf_cid: int,
	clear_pts: Array[Vector2]
) -> void:
	var flora_sites: Array[Dictionary] = []
	var props_raw: Variant = c_data.get("props", [])
	if props_raw is Array:
		for pv: Variant in (props_raw as Array):
			if pv is Dictionary:
				var pd: Dictionary = pv as Dictionary
				if String(pd.get("kind", "")) == "flora":
					var fx: int = clampi(int(round((float(pd.get("lx", src_grid * 0.5)) + 0.5) * float(CHUNK_W) / float(src_grid))), 4, CHUNK_W - 5)
					var fz: int = clampi(int(round((float(pd.get("ly", src_grid * 0.5)) + 0.5) * float(CHUNK_D) / float(src_grid))), 4, CHUNK_D - 5)
					flora_sites.append({"lx": fx, "lz": fz, "qty": float(pd.get("qty", 2.0)), "variant": int(pd.get("variant", 0))})

	if flora_sites.is_empty():
		var bio_raw: Variant = c_data.get("bio", [])
		var bio_sum: float = 0.0
		if bio_raw is Array:
			for bv: Variant in (bio_raw as Array):
				bio_sum += float(bv)
		if bio_sum > 0.05 and moisture > 0.12:
			var count: int = clampi(int(ceil(log(1.0 + bio_sum) * 2.2)), 1, 7)
			for k: int in range(count):
				var fx: int = 4 + (absi(hash(chunk_seed + k * 131 + 17)) % (CHUNK_W - 8))
				var fz: int = 4 + (absi(hash(chunk_seed + k * 257 + 53)) % (CHUNK_D - 8))
				flora_sites.append({"lx": fx, "lz": fz, "qty": bio_sum / float(count), "variant": k % 4})

	for idx: int in range(flora_sites.size()):
		var site: Dictionary = flora_sites[idx]
		var lx: int = int(site["lx"])
		var lz: int = int(site["lz"])
		var p2 := Vector2(float(lx), float(lz))
		var too_close: bool = false
		for cp: Vector2 in clear_pts:
			if p2.distance_to(cp) < 4.5:
				too_close = true
				break
		if too_close:
			continue

		var base_y: int = solid_surface_voxel_y(lx, lz)
		if base_y <= WATER_Y or base_y >= CHUNK_H - 9:
			continue
		if get_cid(lx, base_y, lz) != VoxelCatalog.AIR_CID:
			continue

		clear_pts.append(p2)
		_flora_targets.append(Vector3i(lx, base_y, lz))

		var by_f: float = solid_surface_height_m(lx, lz) / VOXEL_SIZE
		var qty_f: float = float(site["qty"])
		var variant: int = int(site["variant"])
		var h_trunk: float = clampf(3.6 + minf(qty_f, 8.0) * 0.45 + float(variant % 3) * 0.75, 3.6, 7.6)

		var yaw_base: float = float(absi(hash(chunk_seed + idx * 67)) % 628) * 0.01
		var lean_x: float = cos(yaw_base) * (0.45 + float(variant % 2) * 0.40)
		var lean_z: float = sin(yaw_base) * (0.45 + float(variant % 2) * 0.40)

		var p_root := Vector3(float(lx), by_f - 0.35, float(lz))
		var p_mid := Vector3(float(lx) + lean_x * 0.55, by_f + h_trunk * 0.52, float(lz) + lean_z * 0.55)
		var p_top := Vector3(float(lx) + lean_x, by_f + h_trunk, float(lz) + lean_z)

		# Flared root buttresses gripping terrain smoothly
		for ri: int in range(3):
			var ra: float = yaw_base + float(ri) * (TAU / 3.0)
			var r_end := Vector3(float(lx) + cos(ra) * 1.45, by_f - 0.25, float(lz) + sin(ra) * 1.45)
			_stamp_sdf_capsule(p_root + Vector3(0.0, 0.9, 0.0), r_end, 0.62, 0.48, trunk_cid, ambient_temp_k, 0.26)

		# Curved tapered trunk
		_stamp_sdf_capsule(p_root, p_mid, 0.92, 0.72, trunk_cid, ambient_temp_k, 0.20)
		_stamp_sdf_capsule(p_mid, p_top, 0.72, 0.54, trunk_cid, ambient_temp_k, 0.18)

		# Curved organic branches + bulbous alien dome canopies
		var branch_n: int = 2 + (variant % 2)
		var canopy_r: float = 2.05 if h_trunk >= 5.0 else 1.65
		for bi: int in range(branch_n):
			var ba: float = yaw_base + 0.8 + float(bi) * (TAU / float(branch_n))
			var b_start := p_mid.lerp(p_top, 0.55 + float(bi % 2) * 0.25)
			var b_end := b_start + Vector3(cos(ba) * 1.55, 1.05, sin(ba) * 1.55)
			b_end.y = minf(b_end.y, float(CHUNK_H - 4))
			_stamp_sdf_capsule(b_start, b_end, 0.54, 0.42, trunk_cid, ambient_temp_k, 0.16)
			_stamp_sdf_ellipsoid(
				b_end + Vector3(0.0, 0.35, 0.0),
				Vector3(canopy_r * 0.78, canopy_r * 0.56, canopy_r * 0.78),
				leaf_cid,
				ambient_temp_k,
				0.28,
				0.12
			)

		# Primary sculptural crown canopy dome
		var crown_c := Vector3(p_top.x, minf(p_top.y + 0.55, float(CHUNK_H - 4)), p_top.z)
		_stamp_sdf_ellipsoid(crown_c, Vector3(canopy_r, canopy_r * 0.64, canopy_r), leaf_cid, ambient_temp_k, 0.28, 0.14)


# --- Watertight 3D Surface Nets Mesher + Continuous Shore-Foam Water Sheet ---

func rebuild_mesh_if_dirty() -> void:
	if dirty_mesh:
		rebuild_mesh()


func _get_neighbor_chunk(dx: int, dz: int) -> VoxelChunk:
	if _world_mgr == null or not is_instance_valid(_world_mgr):
		return null
	if _world_mgr.has_method(&"get_chunk_node"):
		var res: Variant = _world_mgr.call(&"get_chunk_node", Vector2i(chunk_coord.x + dx, chunk_coord.y + dz))
		if res is VoxelChunk and is_instance_valid(res):
			return res as VoxelChunk
	return null


func _compute_mineral_luster(cid: int, organic_flag: float) -> float:
	if cid == VoxelCatalog.AIR_CID:
		return 0.0
	var form: String = VoxelCatalog.formula(cid)
	var dens: float = VoxelCatalog.prop(cid, "density", 0.45)
	var hard: float = VoxelCatalog.prop(cid, "hardness", 0.40)
	if cid == _water_cid:
		return 0.78
	var luster: float = dens * 0.48 + hard * 0.24
	if (
		form.contains("Si")
		or form.contains("S")
		or form.contains("P")
		or form.contains("F")
		or form.contains("Cl")
	):
		luster += 0.34
	var role: String = VoxelCatalog.emergent_role_label(cid)
	if role == "react" or role == "harvest":
		luster += 0.14
	if organic_flag > 0.5:
		luster = clampf(luster * 0.32, 0.04, 0.26)
	return clampf(luster, 0.0, 1.0)


func _compute_organic_flag(cid: int) -> float:
	if cid == VoxelCatalog.AIR_CID:
		return 0.0
	if cid == _water_cid or cid == _bedrock_cid or cid == _sand_cid:
		return 0.0
	var form: String = VoxelCatalog.formula(cid)
	if form.contains("Si") or form.contains("S") or form.contains("P") or form.contains("F") or form.contains("Cl"):
		return 0.0
	if cid == _leaf_cid or cid == _trunk_cid or cid == _top_land_cid:
		return 1.0
	var nutr: float = VoxelCatalog.prop(cid, "nutrition", 0.0)
	if nutr >= 0.18:
		return 1.0
	if form.contains("C") and form.contains("H"):
		return 1.0
	return 0.0


func _lookup_cid_temp_ext(
	sx: int,
	sy: int,
	sz: int,
	nx_p: VoxelChunk,
	nz_p: VoxelChunk,
	nxz_p: VoxelChunk
) -> Vector2:
	# Returns Vector2(float(cid), temp_k)
	var src: VoxelChunk = self
	var lx: int = sx
	var lz: int = sz
	if sx >= CHUNK_W and sz >= CHUNK_D:
		if nxz_p != null:
			src = nxz_p
			lx = clampi(sx - CHUNK_W, 0, CHUNK_W - 1)
			lz = clampi(sz - CHUNK_D, 0, CHUNK_D - 1)
		else:
			lx = CHUNK_W - 1
			lz = CHUNK_D - 1
	elif sx >= CHUNK_W:
		if nx_p != null:
			src = nx_p
			lx = clampi(sx - CHUNK_W, 0, CHUNK_W - 1)
		else:
			lx = CHUNK_W - 1
	elif sz >= CHUNK_D:
		if nz_p != null:
			src = nz_p
			lz = clampi(sz - CHUNK_D, 0, CHUNK_D - 1)
		else:
			lz = CHUNK_D - 1
	var vi: int = lx + lz * CHUNK_W + sy * (CHUNK_W * CHUNK_D)
	return Vector2(float(src.cids[vi]), src.temps[vi])


func _sample_sdf_ext(
	fx: float,
	fy: float,
	fz: float,
	nx_m: VoxelChunk,
	nx_p: VoxelChunk,
	nz_m: VoxelChunk,
	nz_p: VoxelChunk,
	nxz_mm: VoxelChunk,
	nxz_pm: VoxelChunk,
	nxz_mp: VoxelChunk,
	nxz_pp: VoxelChunk
) -> float:
	var ix0: int = floori(fx)
	var iy0: int = clampi(floori(fy), 0, CHUNK_H - 2)
	var iz0: int = floori(fz)
	var tx: float = fx - float(ix0)
	var ty: float = clampf(fy - float(iy0), 0.0, 1.0)
	var tz: float = fz - float(iz0)

	var c000: float
	var c100: float
	var c010: float
	var c110: float
	var c001: float
	var c101: float
	var c011: float
	var c111: float

	if ix0 >= 0 and ix0 + 1 <= CHUNK_W and iz0 >= 0 and iz0 + 1 <= CHUNK_D:
		var b0: int = ix0 + iz0 * SDF_W + iy0 * SDF_SLICE
		c000 = sdfs[b0]
		c100 = sdfs[b0 + 1]
		c010 = sdfs[b0 + SDF_SLICE]
		c110 = sdfs[b0 + SDF_SLICE + 1]
		c001 = sdfs[b0 + SDF_W]
		c101 = sdfs[b0 + SDF_W + 1]
		c011 = sdfs[b0 + SDF_SLICE + SDF_W]
		c111 = sdfs[b0 + SDF_SLICE + SDF_W + 1]
	else:
		c000 = _read_sdf_grid_ext(ix0, iy0, iz0, nx_m, nx_p, nz_m, nz_p, nxz_mm, nxz_pm, nxz_mp, nxz_pp)
		c100 = _read_sdf_grid_ext(ix0 + 1, iy0, iz0, nx_m, nx_p, nz_m, nz_p, nxz_mm, nxz_pm, nxz_mp, nxz_pp)
		c010 = _read_sdf_grid_ext(ix0, iy0 + 1, iz0, nx_m, nx_p, nz_m, nz_p, nxz_mm, nxz_pm, nxz_mp, nxz_pp)
		c110 = _read_sdf_grid_ext(ix0 + 1, iy0 + 1, iz0, nx_m, nx_p, nz_m, nz_p, nxz_mm, nxz_pm, nxz_mp, nxz_pp)
		c001 = _read_sdf_grid_ext(ix0, iy0, iz0 + 1, nx_m, nx_p, nz_m, nz_p, nxz_mm, nxz_pm, nxz_mp, nxz_pp)
		c101 = _read_sdf_grid_ext(ix0 + 1, iy0, iz0 + 1, nx_m, nx_p, nz_m, nz_p, nxz_mm, nxz_pm, nxz_mp, nxz_pp)
		c011 = _read_sdf_grid_ext(ix0, iy0 + 1, iz0 + 1, nx_m, nx_p, nz_m, nz_p, nxz_mm, nxz_pm, nxz_mp, nxz_pp)
		c111 = _read_sdf_grid_ext(ix0 + 1, iy0 + 1, iz0 + 1, nx_m, nx_p, nz_m, nz_p, nxz_mm, nxz_pm, nxz_mp, nxz_pp)

	var x00: float = lerpf(c000, c100, tx)
	var x10: float = lerpf(c010, c110, tx)
	var x01: float = lerpf(c001, c101, tx)
	var x11: float = lerpf(c011, c111, tx)
	var y0v: float = lerpf(x00, x10, ty)
	var y1v: float = lerpf(x01, x11, ty)
	return lerpf(y0v, y1v, tz)


func _read_sdf_grid_ext(
	sx: int,
	sy: int,
	sz: int,
	nx_m: VoxelChunk,
	nx_p: VoxelChunk,
	nz_m: VoxelChunk,
	nz_p: VoxelChunk,
	nxz_mm: VoxelChunk,
	nxz_pm: VoxelChunk,
	nxz_mp: VoxelChunk,
	nxz_pp: VoxelChunk
) -> float:
	if sy < 0:
		return 2.5
	if sy >= CHUNK_H:
		return -2.5
	var src: VoxelChunk = self
	var lx: int = sx
	var lz: int = sz
	if sx < 0:
		if sz < 0:
			src = nxz_mm
			lx = CHUNK_W + sx
			lz = CHUNK_D + sz
		elif sz > CHUNK_D:
			src = nxz_mp
			lx = CHUNK_W + sx
			lz = sz - CHUNK_D
		else:
			src = nx_m
			lx = CHUNK_W + sx
	elif sx > CHUNK_W:
		if sz < 0:
			src = nxz_pm
			lx = sx - CHUNK_W
			lz = CHUNK_D + sz
		elif sz > CHUNK_D:
			src = nxz_pp
			lx = sx - CHUNK_W
			lz = sz - CHUNK_D
		else:
			src = nx_p
			lx = sx - CHUNK_W
	else:
		if sz < 0:
			src = nz_m
			lz = CHUNK_D + sz
		elif sz > CHUNK_D:
			src = nz_p
			lz = sz - CHUNK_D

	if src == null:
		lx = clampi(sx, 0, CHUNK_W)
		lz = clampi(sz, 0, CHUNK_D)
		return sdfs[lx + lz * SDF_W + sy * SDF_SLICE]
	lx = clampi(lx, 0, CHUNK_W)
	lz = clampi(lz, 0, CHUNK_D)
	return src.sdfs[lx + lz * SDF_W + sy * SDF_SLICE]


func _get_cid_attr_meta(cid: int, meta_cache: Dictionary) -> Array:
	if meta_cache.has(cid):
		return meta_cache[cid] as Array
	var base_c: Color = VoxelCatalog.base_color(cid)
	var hard: float = clampf(VoxelCatalog.prop(cid, "hardness", 0.4), 0.0, 1.0)
	var org_flag: float = _compute_organic_flag(cid)
	var luster: float = _compute_mineral_luster(cid, org_flag)
	var amb_col: Color = VoxelCatalog.thermal_color(base_c, ambient_temp_k)
	amb_col.a = 1.0
	var amb_uv2 := Vector2(clampf((ambient_temp_k - 200.0) / 1000.0, 0.0, 2.0), org_flag)
	var info: Array = [base_c, Vector2(hard, luster), org_flag, amb_col, amb_uv2]
	meta_cache[cid] = info
	return info


func _emit_cell_vertex(
	x: int,
	y: int,
	z: int,
	s0: float, s1: float, s2: float, s3: float,
	s4: float, s5: float, s6: float, s7: float,
	mask: int,
	nx_p: VoxelChunk,
	nz_p: VoxelChunk,
	nxz_p: VoxelChunk,
	meta_cache: Dictionary,
	op_verts: PackedVector3Array,
	op_cols: PackedColorArray,
	op_uvs: PackedVector2Array,
	op_uv2s: PackedVector2Array,
	vert_meta: PackedInt32Array
) -> int:
	var px: float = 0.0
	var py: float = 0.0
	var pz: float = 0.0
	var ec: int = 0
	var d: float = 0.0
	var t: float = 0.5

	# 4 X-edges
	if (mask & 1) != ((mask >> 1) & 1):
		d = s0 - s1
		if absf(d) > 1e-6:
			t = clampf(s0 / d, 0.0, 1.0)
		else:
			t = 0.5
		px += t
		ec += 1
	if ((mask >> 2) & 1) != ((mask >> 3) & 1):
		d = s2 - s3
		if absf(d) > 1e-6:
			t = clampf(s2 / d, 0.0, 1.0)
		else:
			t = 0.5
		px += t
		py += 1.0
		ec += 1
	if ((mask >> 4) & 1) != ((mask >> 5) & 1):
		d = s4 - s5
		if absf(d) > 1e-6:
			t = clampf(s4 / d, 0.0, 1.0)
		else:
			t = 0.5
		px += t
		pz += 1.0
		ec += 1
	if ((mask >> 6) & 1) != ((mask >> 7) & 1):
		d = s6 - s7
		if absf(d) > 1e-6:
			t = clampf(s6 / d, 0.0, 1.0)
		else:
			t = 0.5
		px += t
		py += 1.0
		pz += 1.0
		ec += 1

	# 4 Y-edges
	if (mask & 1) != ((mask >> 2) & 1):
		d = s0 - s2
		if absf(d) > 1e-6:
			t = clampf(s0 / d, 0.0, 1.0)
		else:
			t = 0.5
		py += t
		ec += 1
	if ((mask >> 1) & 1) != ((mask >> 3) & 1):
		d = s1 - s3
		if absf(d) > 1e-6:
			t = clampf(s1 / d, 0.0, 1.0)
		else:
			t = 0.5
		px += 1.0
		py += t
		ec += 1
	if ((mask >> 4) & 1) != ((mask >> 6) & 1):
		d = s4 - s6
		if absf(d) > 1e-6:
			t = clampf(s4 / d, 0.0, 1.0)
		else:
			t = 0.5
		py += t
		pz += 1.0
		ec += 1
	if ((mask >> 5) & 1) != ((mask >> 7) & 1):
		d = s5 - s7
		if absf(d) > 1e-6:
			t = clampf(s5 / d, 0.0, 1.0)
		else:
			t = 0.5
		px += 1.0
		py += t
		pz += 1.0
		ec += 1

	# 4 Z-edges
	if (mask & 1) != ((mask >> 4) & 1):
		d = s0 - s4
		if absf(d) > 1e-6:
			t = clampf(s0 / d, 0.0, 1.0)
		else:
			t = 0.5
		pz += t
		ec += 1
	if ((mask >> 1) & 1) != ((mask >> 5) & 1):
		d = s1 - s5
		if absf(d) > 1e-6:
			t = clampf(s1 / d, 0.0, 1.0)
		else:
			t = 0.5
		px += 1.0
		pz += t
		ec += 1
	if ((mask >> 2) & 1) != ((mask >> 6) & 1):
		d = s2 - s6
		if absf(d) > 1e-6:
			t = clampf(s2 / d, 0.0, 1.0)
		else:
			t = 0.5
		py += 1.0
		pz += t
		ec += 1
	if ((mask >> 3) & 1) != ((mask >> 7) & 1):
		d = s3 - s7
		if absf(d) > 1e-6:
			t = clampf(s3 / d, 0.0, 1.0)
		else:
			t = 0.5
		px += 1.0
		py += 1.0
		pz += t
		ec += 1

	var inv_ec: float = 1.0 / float(maxi(1, ec))
	var v_pos := Vector3(
		(float(x) + clampf(px * inv_ec, 0.0, 1.0)) * VOXEL_SIZE,
		(float(y) + clampf(py * inv_ec, 0.0, 1.0)) * VOXEL_SIZE,
		(float(z) + clampf(pz * inv_ec, 0.0, 1.0)) * VOXEL_SIZE
	)

	# Dominant solid cid & weighted temp_k from positive corners without heap allocs
	var corners: PackedFloat32Array = _scratch_corners
	corners[0] = s0
	corners[1] = s1
	corners[2] = s2
	corners[3] = s3
	corners[4] = s4
	corners[5] = s5
	corners[6] = s6
	corners[7] = s7

	var dom_cid: int = _bedrock_cid
	var best_score: float = -1e9
	var t_sum: float = 0.0
	var t_wsum: float = 0.0
	var single_cid: int = -1
	var used_dict: bool = false
	var all_local: bool = (x < CHUNK_W - 1 and z < CHUNK_D - 1)
	var v_base: int = x + z * CHUNK_W + y * VOXEL_SLICE
	var local_cids: PackedInt32Array = cids
	var local_temps: PackedFloat32Array = temps
	var liq_cache: Dictionary = _scratch_liq_cache

	for ci: int in range(8):
		if (mask & (1 << ci)) == 0:
			continue
		var cs: float = corners[ci]
		var ccid: int
		var ctemp: float
		if all_local:
			var v_off: int = v_base + (ci & 1) + ((ci >> 2) & 1) * CHUNK_W + ((ci >> 1) & 1) * VOXEL_SLICE
			ccid = local_cids[v_off]
			ctemp = local_temps[v_off]
		else:
			var ct: Vector2 = _lookup_cid_temp_ext(
				x + (ci & 1),
				y + ((ci >> 1) & 1),
				z + ((ci >> 2) & 1),
				nx_p, nz_p, nxz_p
			)
			ccid = int(ct.x)
			ctemp = ct.y

		var w: float = maxf(0.08, cs)
		t_sum += ctemp * w
		t_wsum += w
		if ccid != VoxelCatalog.AIR_CID:
			var lkey: int = ccid * 16384 + clampi(int(ctemp * 2.0), 0, 16383)
			var is_liq: bool
			if liq_cache.has(lkey):
				is_liq = bool(liq_cache[lkey])
			else:
				is_liq = VoxelCatalog.is_liquid_at(ccid, ctemp)
				liq_cache[lkey] = is_liq
			if not is_liq:
				var bonus: float = 0.25
				if ccid == _bedrock_cid:
					bonus = 0.0
				var add_w: float = w + bonus
				if not used_dict:
					if single_cid < 0 or single_cid == ccid:
						if single_cid < 0:
							single_cid = ccid
							best_score = add_w
							dom_cid = ccid
						else:
							best_score += add_w
					else:
						used_dict = true
						_scratch_cid_weights.clear()
						_scratch_cid_weights[single_cid] = best_score
						_scratch_cid_weights[ccid] = add_w
						if add_w > best_score:
							best_score = add_w
							dom_cid = ccid
				else:
					var prev_w: float = float(_scratch_cid_weights.get(ccid, 0.0)) + add_w
					_scratch_cid_weights[ccid] = prev_w
					if prev_w > best_score:
						best_score = prev_w
						dom_cid = ccid

	var cell_temp: float = ambient_temp_k
	if t_wsum > 1e-5:
		cell_temp = t_sum / t_wsum
	var cmeta: Array = _get_cid_attr_meta(dom_cid, meta_cache)
	var col: Color
	var uv2_val: Vector2
	if absf(cell_temp - ambient_temp_k) < 0.75:
		col = cmeta[3] as Color
		uv2_val = cmeta[4] as Vector2
	else:
		col = VoxelCatalog.thermal_color(cmeta[0] as Color, cell_temp)
		col.a = 1.0
		uv2_val = Vector2(clampf((cell_temp - 200.0) / 1000.0, 0.0, 2.0), float(cmeta[2]))

	var vi: int = op_verts.size()
	op_verts.append(v_pos)
	op_cols.append(col)
	op_uvs.append(cmeta[1] as Vector2)
	op_uv2s.append(uv2_val)
	var is_int: int = 0
	if x >= 1 and x <= CHUNK_W - 2 and z >= 1 and z <= CHUNK_D - 2 and y >= 2:
		is_int = 1
	vert_meta.append(x | (y << 6) | (z << 12) | (mask << 18) | (is_int << 26))
	return vi


func rebuild_mesh() -> void:
	_ensure_nodes()
	dirty_mesh = false
	_scratch_liq_cache.clear()

	var nx_p: VoxelChunk = _get_neighbor_chunk(1, 0)
	var nx_m: VoxelChunk = _get_neighbor_chunk(-1, 0)
	var nz_p: VoxelChunk = _get_neighbor_chunk(0, 1)
	var nz_m: VoxelChunk = _get_neighbor_chunk(0, -1)
	var nxz_pp: VoxelChunk = _get_neighbor_chunk(1, 1)
	var nxz_mm: VoxelChunk = _get_neighbor_chunk(-1, -1)
	var nxz_pm: VoxelChunk = _get_neighbor_chunk(1, -1)
	var nxz_mp: VoxelChunk = _get_neighbor_chunk(-1, 1)

	var cell_to_vert: PackedInt32Array = _scratch_c2v
	if cell_to_vert.size() != TOTAL_EXT_CELLS:
		cell_to_vert.resize(TOTAL_EXT_CELLS)
	cell_to_vert.fill(-1)

	var op_verts := PackedVector3Array()
	var op_cols := PackedColorArray()
	var op_uvs := PackedVector2Array()
	var op_uv2s := PackedVector2Array()
	var vert_meta := PackedInt32Array()
	var meta_cache: Dictionary = {}

	# Pass 1A: Local cells within active solid/air vertical band
	var local_sdfs: PackedFloat32Array = sdfs
	var y_start: int = maxi(0, _y_min_air - 1)
	var y_end: int = mini(CELL_H, _y_max_solid + 1)
	for y: int in range(y_start, y_end):
		var y_sdf_off: int = y * SDF_SLICE
		var y_cell_off: int = y * EXT_CELL_SLICE
		for z: int in range(CHUNK_D):
			var row0: int = y_sdf_off + z * SDF_W
			var row1: int = row0 + SDF_W
			var row2: int = row0 + SDF_SLICE
			var row3: int = row2 + SDF_W
			var z_cell_off: int = y_cell_off + z * EXT_CELL_W
			var s0: float = local_sdfs[row0]
			var s2: float = local_sdfs[row2]
			var s4: float = local_sdfs[row1]
			var s6: float = local_sdfs[row3]
			var m_left: int = 0
			if s0 >= 0.0:
				m_left |= 1
			if s2 >= 0.0:
				m_left |= 4
			if s4 >= 0.0:
				m_left |= 16
			if s6 >= 0.0:
				m_left |= 64

			for sx: int in range(1, SDF_W):
				var s1: float = local_sdfs[row0 + sx]
				var s3: float = local_sdfs[row2 + sx]
				var s5: float = local_sdfs[row1 + sx]
				var s7: float = local_sdfs[row3 + sx]
				var m_right: int = 0
				if s1 >= 0.0:
					m_right |= 2
				if s3 >= 0.0:
					m_right |= 8
				if s5 >= 0.0:
					m_right |= 32
				if s7 >= 0.0:
					m_right |= 128

				var mask: int = m_left | m_right
				if mask != 0 and mask != 255:
					var cell_x: int = sx - 1
					var vi: int = _emit_cell_vertex(
						cell_x, y, z, s0, s1, s2, s3, s4, s5, s6, s7, mask,
						nx_p, nz_p, nxz_pp, meta_cache,
						op_verts, op_cols, op_uvs, op_uv2s, vert_meta
					)
					cell_to_vert[z_cell_off + cell_x] = vi

				s0 = s1
				s2 = s3
				s4 = s5
				s6 = s7
				m_left = m_right >> 1

	var local_vert_count: int = op_verts.size()

	# Pass 1B: Seam ghost cells on +X (x == CHUNK_W), +Z (z == CHUNK_D), and +XZ corner
	if nx_p != null:
		var nsdfs: PackedFloat32Array = nx_p.sdfs
		var nx_y0: int = maxi(0, nx_p._y_min_air - 1)
		var nx_y1: int = mini(CELL_H, nx_p._y_max_solid + 1)
		for y: int in range(nx_y0, nx_y1):
			var y_sdf_off: int = y * SDF_SLICE
			var y_cell_off: int = y * EXT_CELL_SLICE
			for z: int in range(CHUNK_D):
				var nb0: int = y_sdf_off + z * SDF_W
				var s0: float = nsdfs[nb0]
				var s2: float = nsdfs[nb0 + SDF_SLICE]
				var s4: float = nsdfs[nb0 + SDF_W]
				var s6: float = nsdfs[nb0 + SDF_SLICE + SDF_W]
				var face_m: int = 0
				if s0 >= 0.0:
					face_m |= 1
				if s2 >= 0.0:
					face_m |= 4
				if s4 >= 0.0:
					face_m |= 16
				if s6 >= 0.0:
					face_m |= 64
				if face_m == 0 or face_m == 85:
					continue
				var s1: float = nsdfs[nb0 + 1]
				var s3: float = nsdfs[nb0 + SDF_SLICE + 1]
				var s5: float = nsdfs[nb0 + SDF_W + 1]
				var s7: float = nsdfs[nb0 + SDF_SLICE + SDF_W + 1]
				var mask: int = face_m
				if s1 >= 0.0:
					mask |= 2
				if s3 >= 0.0:
					mask |= 8
				if s5 >= 0.0:
					mask |= 32
				if s7 >= 0.0:
					mask |= 128
				var vi: int = _emit_cell_vertex(
					CHUNK_W, y, z, s0, s1, s2, s3, s4, s5, s6, s7, mask,
					nx_p, nz_p, nxz_pp, meta_cache,
					op_verts, op_cols, op_uvs, op_uv2s, vert_meta
				)
				cell_to_vert[y_cell_off + z * EXT_CELL_W + CHUNK_W] = vi

	if nz_p != null:
		var nsdfs: PackedFloat32Array = nz_p.sdfs
		var nz_y0: int = maxi(0, nz_p._y_min_air - 1)
		var nz_y1: int = mini(CELL_H, nz_p._y_max_solid + 1)
		for y: int in range(nz_y0, nz_y1):
			var y_sdf_off: int = y * SDF_SLICE
			var y_cell_off: int = y * EXT_CELL_SLICE
			for x: int in range(CHUNK_W):
				var nb0: int = y_sdf_off + x
				var s0: float = nsdfs[nb0]
				var s1: float = nsdfs[nb0 + 1]
				var s2: float = nsdfs[nb0 + SDF_SLICE]
				var s3: float = nsdfs[nb0 + SDF_SLICE + 1]
				var face_m: int = 0
				if s0 >= 0.0:
					face_m |= 1
				if s1 >= 0.0:
					face_m |= 2
				if s2 >= 0.0:
					face_m |= 4
				if s3 >= 0.0:
					face_m |= 8
				if face_m == 0 or face_m == 15:
					continue
				var s4: float = nsdfs[nb0 + SDF_W]
				var s5: float = nsdfs[nb0 + SDF_W + 1]
				var s6: float = nsdfs[nb0 + SDF_SLICE + SDF_W]
				var s7: float = nsdfs[nb0 + SDF_SLICE + SDF_W + 1]
				var mask: int = face_m
				if s4 >= 0.0:
					mask |= 16
				if s5 >= 0.0:
					mask |= 32
				if s6 >= 0.0:
					mask |= 64
				if s7 >= 0.0:
					mask |= 128
				var vi: int = _emit_cell_vertex(
					x, y, CHUNK_D, s0, s1, s2, s3, s4, s5, s6, s7, mask,
					nx_p, nz_p, nxz_pp, meta_cache,
					op_verts, op_cols, op_uvs, op_uv2s, vert_meta
				)
				cell_to_vert[y_cell_off + CHUNK_D * EXT_CELL_W + x] = vi

	if nxz_pp != null:
		var nsdfs: PackedFloat32Array = nxz_pp.sdfs
		var nxz_y0: int = maxi(0, nxz_pp._y_min_air - 1)
		var nxz_y1: int = mini(CELL_H, nxz_pp._y_max_solid + 1)
		for y: int in range(nxz_y0, nxz_y1):
			var nb0: int = y * SDF_SLICE
			var s0: float = nsdfs[nb0]
			var s2: float = nsdfs[nb0 + SDF_SLICE]
			if (s0 >= 0.0) == (s2 >= 0.0):
				continue
			var s1: float = nsdfs[nb0 + 1]
			var s3: float = nsdfs[nb0 + SDF_SLICE + 1]
			var s4: float = nsdfs[nb0 + SDF_W]
			var s5: float = nsdfs[nb0 + SDF_W + 1]
			var s6: float = nsdfs[nb0 + SDF_SLICE + SDF_W]
			var s7: float = nsdfs[nb0 + SDF_SLICE + SDF_W + 1]
			var mask: int = 0
			if s0 >= 0.0:
				mask |= 1
			if s1 >= 0.0:
				mask |= 2
			if s2 >= 0.0:
				mask |= 4
			if s3 >= 0.0:
				mask |= 8
			if s4 >= 0.0:
				mask |= 16
			if s5 >= 0.0:
				mask |= 32
			if s6 >= 0.0:
				mask |= 64
			if s7 >= 0.0:
				mask |= 128
			var vi: int = _emit_cell_vertex(
				CHUNK_W, y, CHUNK_D, s0, s1, s2, s3, s4, s5, s6, s7, mask,
				nx_p, nz_p, nxz_pp, meta_cache,
				op_verts, op_cols, op_uvs, op_uv2s, vert_meta
			)
			cell_to_vert[y * EXT_CELL_SLICE + CHUNK_D * EXT_CELL_W + CHUNK_W] = vi

	# Pass 2: Collect properly wound quads across active edges & accumulate Laplacian smoothing sums
	var total_verts: int = op_verts.size()
	var quads := PackedInt32Array()
	var q_cap: int = maxi(16, total_verts * 5)
	quads.resize(q_cap)
	var q_ptr: int = 0
	var smooth_sum := PackedVector3Array()
	var smooth_cnt := PackedInt32Array()
	if total_verts > 0:
		smooth_sum.resize(total_verts)
		smooth_sum.fill(Vector3.ZERO)
		smooth_cnt.resize(total_verts)
		smooth_cnt.fill(0)

	var max_x_edge: int = CHUNK_W
	if nx_p != null:
		max_x_edge = CHUNK_W + 1
	var max_z_edge: int = CHUNK_D
	if nz_p != null:
		max_z_edge = CHUNK_D + 1

	for vi: int in range(total_verts):
		var vm: int = vert_meta[vi]
		var x: int = vm & 63
		var y: int = (vm >> 6) & 63
		var z: int = (vm >> 12) & 63
		var m: int = (vm >> 18) & 255
		var b0_bit: int = m & 1

		# X-edge: (x, y, z) -> (x + 1, y, z)
		if x < CHUNK_W and y >= 1 and z >= 1 and z < max_z_edge:
			var b1_bit: int = (m >> 1) & 1
			if b0_bit != b1_bit:
				var q0: int = cell_to_vert[x + (z - 1) * EXT_CELL_W + (y - 1) * EXT_CELL_SLICE]
				var q1: int = cell_to_vert[x + (z - 1) * EXT_CELL_W + y * EXT_CELL_SLICE]
				var q2: int = vi
				var q3: int = cell_to_vert[x + z * EXT_CELL_W + (y - 1) * EXT_CELL_SLICE]
				if q0 >= 0 and q1 >= 0 and q3 >= 0:
					if q_ptr + 4 > q_cap:
						q_cap = q_cap * 2 + 16
						quads.resize(q_cap)
					if b0_bit != 0:
						quads[q_ptr] = q0
						quads[q_ptr + 1] = q3
						quads[q_ptr + 2] = q2
						quads[q_ptr + 3] = q1
					else:
						quads[q_ptr] = q0
						quads[q_ptr + 1] = q1
						quads[q_ptr + 2] = q2
						quads[q_ptr + 3] = q3
					q_ptr += 4
					var e13: Vector3 = op_verts[q1] + op_verts[q3]
					var e02: Vector3 = op_verts[q0] + op_verts[q2]
					smooth_sum[q0] += e13
					smooth_cnt[q0] += 2
					smooth_sum[q2] += e13
					smooth_cnt[q2] += 2
					smooth_sum[q1] += e02
					smooth_cnt[q1] += 2
					smooth_sum[q3] += e02
					smooth_cnt[q3] += 2

		# Y-edge: (x, y, z) -> (x, y + 1, z)
		if x >= 1 and z >= 1 and x < max_x_edge and z < max_z_edge:
			if not (x == CHUNK_W and z == CHUNK_D and nxz_pp == null):
				var b2_bit: int = (m >> 2) & 1
				if b0_bit != b2_bit:
					var q0: int = cell_to_vert[(x - 1) + (z - 1) * EXT_CELL_W + y * EXT_CELL_SLICE]
					var q1: int = cell_to_vert[x + (z - 1) * EXT_CELL_W + y * EXT_CELL_SLICE]
					var q2: int = vi
					var q3: int = cell_to_vert[(x - 1) + z * EXT_CELL_W + y * EXT_CELL_SLICE]
					if q0 >= 0 and q1 >= 0 and q3 >= 0:
						if q_ptr + 4 > q_cap:
							q_cap = q_cap * 2 + 16
							quads.resize(q_cap)
						if b0_bit != 0:
							quads[q_ptr] = q0
							quads[q_ptr + 1] = q1
							quads[q_ptr + 2] = q2
							quads[q_ptr + 3] = q3
						else:
							quads[q_ptr] = q0
							quads[q_ptr + 1] = q3
							quads[q_ptr + 2] = q2
							quads[q_ptr + 3] = q1
						q_ptr += 4
						var e13: Vector3 = op_verts[q1] + op_verts[q3]
						var e02: Vector3 = op_verts[q0] + op_verts[q2]
						smooth_sum[q0] += e13
						smooth_cnt[q0] += 2
						smooth_sum[q2] += e13
						smooth_cnt[q2] += 2
						smooth_sum[q1] += e02
						smooth_cnt[q1] += 2
						smooth_sum[q3] += e02
						smooth_cnt[q3] += 2

		# Z-edge: (x, y, z) -> (x, y, z + 1)
		if z < CHUNK_D and x >= 1 and y >= 1 and x < max_x_edge:
			var b4_bit: int = (m >> 4) & 1
			if b0_bit != b4_bit:
				var q0: int = cell_to_vert[(x - 1) + z * EXT_CELL_W + (y - 1) * EXT_CELL_SLICE]
				var q1: int = cell_to_vert[x + z * EXT_CELL_W + (y - 1) * EXT_CELL_SLICE]
				var q2: int = vi
				var q3: int = cell_to_vert[(x - 1) + z * EXT_CELL_W + y * EXT_CELL_SLICE]
				if q0 >= 0 and q1 >= 0 and q3 >= 0:
					if q_ptr + 4 > q_cap:
						q_cap = q_cap * 2 + 16
						quads.resize(q_cap)
					if b0_bit != 0:
						quads[q_ptr] = q0
						quads[q_ptr + 1] = q3
						quads[q_ptr + 2] = q2
						quads[q_ptr + 3] = q1
					else:
						quads[q_ptr] = q0
						quads[q_ptr + 1] = q1
						quads[q_ptr + 2] = q2
						quads[q_ptr + 3] = q3
					q_ptr += 4
					var e13: Vector3 = op_verts[q1] + op_verts[q3]
					var e02: Vector3 = op_verts[q0] + op_verts[q2]
					smooth_sum[q0] += e13
					smooth_cnt[q0] += 2
					smooth_sum[q2] += e13
					smooth_cnt[q2] += 2
					smooth_sum[q1] += e02
					smooth_cnt[q1] += 2
					smooth_sum[q3] += e02
					smooth_cnt[q3] += 2

	# Pass 3: Border-locked Laplacian smoothing pass (keeps boundary cells untouched)
	for vi: int in range(local_vert_count):
		if ((vert_meta[vi] >> 26) & 1) == 1 and smooth_cnt[vi] > 0:
			var avg_p: Vector3 = smooth_sum[vi] / float(smooth_cnt[vi])
			op_verts[vi] = op_verts[vi].lerp(avg_p, SMOOTH_FACTOR)

	# Pass 4: Triangulate quads (shorter diagonal) + accumulate area-weighted smooth normals + collision faces
	var op_norms := PackedVector3Array()
	op_norms.resize(total_verts)
	op_norms.fill(Vector3.ZERO)

	var quad_count: int = q_ptr / 4
	var op_idx := PackedInt32Array()
	op_idx.resize(quad_count * 6)
	var col_faces := PackedVector3Array()
	col_faces.resize(quad_count * 6)

	var w_ptr: int = 0
	for qi: int in range(0, q_ptr, 4):
		var i0: int = quads[qi]
		var i1: int = quads[qi + 1]
		var i2: int = quads[qi + 2]
		var i3: int = quads[qi + 3]

		var v0: Vector3 = op_verts[i0]
		var v1: Vector3 = op_verts[i1]
		var v2: Vector3 = op_verts[i2]
		var v3: Vector3 = op_verts[i3]

		if v0.distance_squared_to(v2) <= v1.distance_squared_to(v3):
			op_idx[w_ptr] = i0
			op_idx[w_ptr + 1] = i1
			op_idx[w_ptr + 2] = i2
			op_idx[w_ptr + 3] = i0
			op_idx[w_ptr + 4] = i2
			op_idx[w_ptr + 5] = i3
			col_faces[w_ptr] = v0
			col_faces[w_ptr + 1] = v1
			col_faces[w_ptr + 2] = v2
			col_faces[w_ptr + 3] = v0
			col_faces[w_ptr + 4] = v2
			col_faces[w_ptr + 5] = v3
			var fn0: Vector3 = (v2 - v0).cross(v1 - v0)
			var fn1: Vector3 = (v3 - v0).cross(v2 - v0)
			op_norms[i0] += fn0 + fn1
			op_norms[i1] += fn0
			op_norms[i2] += fn0 + fn1
			op_norms[i3] += fn1
		else:
			op_idx[w_ptr] = i1
			op_idx[w_ptr + 1] = i2
			op_idx[w_ptr + 2] = i3
			op_idx[w_ptr + 3] = i1
			op_idx[w_ptr + 4] = i3
			op_idx[w_ptr + 5] = i0
			col_faces[w_ptr] = v1
			col_faces[w_ptr + 1] = v2
			col_faces[w_ptr + 2] = v3
			col_faces[w_ptr + 3] = v1
			col_faces[w_ptr + 4] = v3
			col_faces[w_ptr + 5] = v0
			var fn0: Vector3 = (v3 - v1).cross(v2 - v1)
			var fn1: Vector3 = (v0 - v1).cross(v3 - v1)
			op_norms[i1] += fn0 + fn1
			op_norms[i2] += fn0
			op_norms[i3] += fn0 + fn1
			op_norms[i0] += fn1
		w_ptr += 6

	# Pass 5: Normalize smooth normals & match seam vertex normals via shared SDF gradient
	for vi: int in range(total_verts):
		var vm: int = vert_meta[vi]
		var cx: int = vm & 63
		var cz: int = (vm >> 12) & 63
		var on_seam_x: bool = (cx == 0 and nx_m != null) or (cx == CHUNK_W and nx_p != null)
		var on_seam_z: bool = (cz == 0 and nz_m != null) or (cz == CHUNK_D and nz_p != null)
		if on_seam_x or on_seam_z:
			var gp: Vector3 = op_verts[vi] / VOXEL_SIZE
			var eps: float = 0.45
			var gx: float = (
				_sample_sdf_ext(gp.x + eps, gp.y, gp.z, nx_m, nx_p, nz_m, nz_p, nxz_mm, nxz_pm, nxz_mp, nxz_pp)
				- _sample_sdf_ext(gp.x - eps, gp.y, gp.z, nx_m, nx_p, nz_m, nz_p, nxz_mm, nxz_pm, nxz_mp, nxz_pp)
			)
			var gy: float = (
				_sample_sdf_ext(gp.x, gp.y + eps, gp.z, nx_m, nx_p, nz_m, nz_p, nxz_mm, nxz_pm, nxz_mp, nxz_pp)
				- _sample_sdf_ext(gp.x, gp.y - eps, gp.z, nx_m, nx_p, nz_m, nz_p, nxz_mm, nxz_pm, nxz_mp, nxz_pp)
			)
			var gz: float = (
				_sample_sdf_ext(gp.x, gp.y, gp.z + eps, nx_m, nx_p, nz_m, nz_p, nxz_mm, nxz_pm, nxz_mp, nxz_pp)
				- _sample_sdf_ext(gp.x, gp.y, gp.z - eps, nx_m, nx_p, nz_m, nz_p, nxz_mm, nxz_pm, nxz_mp, nxz_pp)
			)
			var grad_n := Vector3(-gx, -gy, -gz)
			if grad_n.length_squared() > 1e-8:
				op_norms[vi] = grad_n.normalized()
				continue

		var n: Vector3 = op_norms[vi]
		if n.length_squared() > 1e-8:
			op_norms[vi] = n.normalized()
		else:
			op_norms[vi] = Vector3.UP

	if not op_verts.is_empty() and not op_idx.is_empty():
		var op_arr: Array = []
		op_arr.resize(Mesh.ARRAY_MAX)
		op_arr[Mesh.ARRAY_VERTEX] = op_verts
		op_arr[Mesh.ARRAY_NORMAL] = op_norms
		op_arr[Mesh.ARRAY_COLOR] = op_cols
		op_arr[Mesh.ARRAY_TEX_UV] = op_uvs
		op_arr[Mesh.ARRAY_TEX_UV2] = op_uv2s
		op_arr[Mesh.ARRAY_INDEX] = op_idx
		var op_mesh := ArrayMesh.new()
		op_mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, op_arr)
		_opaque_mesh_inst.mesh = op_mesh
	else:
		_opaque_mesh_inst.mesh = null

	if not col_faces.is_empty():
		var shape := ConcavePolygonShape3D.new()
		shape.set_faces(col_faces)
		_col_shape.shape = shape
	else:
		_col_shape.shape = null

	_rebuild_water_mesh(nx_p, nz_p, nxz_pp)


func _water_corner_vertex(
	vx: int,
	vz: int,
	y_surf_m: float,
	w_y_off: int,
	water_tint: Color,
	grid_to_vert: PackedInt32Array,
	tr_verts: PackedVector3Array,
	tr_norms: PackedVector3Array,
	tr_cols: PackedColorArray,
	tr_uvs: PackedVector2Array,
	tr_uv2s: PackedVector2Array
) -> int:
	var g_idx: int = vx + vz * SDF_W
	var vi: int = grid_to_vert[g_idx]
	if vi >= 0:
		return vi
	vi = tr_verts.size()
	grid_to_vert[g_idx] = vi
	tr_verts.append(Vector3(float(vx) * VOXEL_SIZE, y_surf_m, float(vz) * VOXEL_SIZE))
	tr_norms.append(Vector3.UP)

	var s_w0: float = sdfs[_sidx(vx, WATER_Y, vz)]
	var s_w1: float = sdfs[_sidx(vx, WATER_Y + 1, vz)]
	var s_at_water: float = lerpf(s_w0, s_w1, 0.85)
	var shore_dist_norm: float = clampf(-s_at_water * 0.55, 0.0, 1.0)
	var s_below: float = sdfs[_sidx(vx, maxi(0, WATER_Y - 1), vz)]
	if s_below > 0.0:
		shore_dist_norm = minf(shore_dist_norm, clampf(0.45 - s_below * 0.25, 0.02, 0.35))
	var shallow_prox: float = 1.0 - shore_dist_norm

	var sx_c: int = mini(vx, CHUNK_W - 1)
	var sz_c: int = mini(vz, CHUNK_D - 1)
	var w_temp: float = temps[w_y_off + sz_c * CHUNK_W + sx_c]
	var w_col: Color = water_tint
	if w_temp > 340.0:
		var hot_t: float = clampf((w_temp - 340.0) / 160.0, 0.0, 1.0)
		w_col = water_tint.lerp(Color(0.32, 0.78, 0.88, 0.82), hot_t * 0.5)

	tr_cols.append(w_col)
	tr_uvs.append(Vector2(shore_dist_norm, shallow_prox))
	tr_uv2s.append(Vector2(clampf((w_temp - 200.0) / 1000.0, 0.0, 2.0), 0.0))
	return vi


func _has_potential_liquid_at_water_y(nx_p: VoxelChunk, nz_p: VoxelChunk, nxz_pp: VoxelChunk) -> bool:
	var w_y_off: int = WATER_Y * VOXEL_SLICE
	for i: int in range(VOXEL_SLICE):
		var c: int = cids[w_y_off + i]
		if c != VoxelCatalog.AIR_CID and c != _bedrock_cid and c != _sub_cid and c != _top_land_cid and c != _sand_cid and c != _trunk_cid and c != _leaf_cid:
			if VoxelCatalog.is_liquid_at(c, temps[w_y_off + i]):
				return true
	if nx_p != null:
		for z: int in range(CHUNK_D):
			var vi: int = w_y_off + z * CHUNK_W
			var c: int = nx_p.cids[vi]
			if c != VoxelCatalog.AIR_CID and VoxelCatalog.is_liquid_at(c, nx_p.temps[vi]):
				return true
	if nz_p != null:
		for x: int in range(CHUNK_W):
			var vi: int = w_y_off + x
			var c: int = nz_p.cids[vi]
			if c != VoxelCatalog.AIR_CID and VoxelCatalog.is_liquid_at(c, nz_p.temps[vi]):
				return true
	if nxz_pp != null:
		var c: int = nxz_pp.cids[w_y_off]
		if c != VoxelCatalog.AIR_CID and VoxelCatalog.is_liquid_at(c, nxz_pp.temps[w_y_off]):
			return true
	return false


func _rebuild_water_mesh(nx_p: VoxelChunk, nz_p: VoxelChunk, nxz_pp: VoxelChunk) -> void:
	if not _has_potential_liquid_at_water_y(nx_p, nz_p, nxz_pp):
		_trans_mesh_inst.mesh = null
		return

	var y_surf_m: float = WATER_SURFACE_VOXEL_Y * VOXEL_SIZE
	var w_y_off: int = WATER_Y * VOXEL_SLICE

	# Determine which grid corners in (0..CHUNK_W, 0..CHUNK_D) are liquid water & exposed overhead
	var corner_liq := PackedByteArray()
	corner_liq.resize(SDF_W * SDF_D)
	corner_liq.fill(0)
	var corner_open := PackedByteArray()
	corner_open.resize(SDF_W * SDF_D)
	corner_open.fill(0)
	var sdf_w_y1_off: int = (WATER_Y + 1) * SDF_SLICE

	for sz: int in range(SDF_D):
		var row_sdf: int = sdf_w_y1_off + sz * SDF_W
		var row_out: int = sz * SDF_W
		for sx: int in range(SDF_W):
			if sdfs[row_sdf + sx] <= 0.15:
				corner_open[row_out + sx] = 1
			var ccid: int
			var ctemp: float
			if sx < CHUNK_W and sz < CHUNK_D:
				var vi: int = w_y_off + sz * CHUNK_W + sx
				ccid = cids[vi]
				ctemp = temps[vi]
			else:
				var ct: Vector2 = _lookup_cid_temp_ext(sx, WATER_Y, sz, nx_p, nz_p, nxz_pp)
				ccid = int(ct.x)
				ctemp = ct.y
			if ccid != VoxelCatalog.AIR_CID and VoxelCatalog.is_liquid_at(ccid, ctemp):
				corner_liq[row_out + sx] = 1

	var quad_active := PackedByteArray()
	quad_active.resize(VOXEL_SLICE)
	quad_active.fill(0)
	var any_water: bool = false

	for z: int in range(CHUNK_D):
		var c0_row: int = z * SDF_W
		var c1_row: int = (z + 1) * SDF_W
		var q_row: int = z * CHUNK_W
		for x: int in range(CHUNK_W):
			var i00: int = c0_row + x
			var i10: int = i00 + 1
			var i01: int = c1_row + x
			var i11: int = i01 + 1
			if (corner_liq[i00] | corner_liq[i10] | corner_liq[i01] | corner_liq[i11]) != 0:
				if (corner_open[i00] | corner_open[i10] | corner_open[i01] | corner_open[i11]) != 0:
					quad_active[q_row + x] = 1
					any_water = true

	if not any_water:
		_trans_mesh_inst.mesh = null
		return

	var grid_to_vert := PackedInt32Array()
	grid_to_vert.resize(SDF_W * SDF_D)
	grid_to_vert.fill(-1)

	var tr_verts := PackedVector3Array()
	var tr_norms := PackedVector3Array()
	var tr_cols := PackedColorArray()
	var tr_uvs := PackedVector2Array()
	var tr_uv2s := PackedVector2Array()
	var tr_idx := PackedInt32Array()

	var water_tint := Color(0.14, 0.58, 0.88, 0.78)

	for z: int in range(CHUNK_D):
		var q_row: int = z * CHUNK_W
		for x: int in range(CHUNK_W):
			if quad_active[q_row + x] == 0:
				continue

			var v0: int = _water_corner_vertex(
				x, z, y_surf_m, w_y_off, water_tint,
				grid_to_vert, tr_verts, tr_norms, tr_cols, tr_uvs, tr_uv2s
			)
			var v1: int = _water_corner_vertex(
				x + 1, z, y_surf_m, w_y_off, water_tint,
				grid_to_vert, tr_verts, tr_norms, tr_cols, tr_uvs, tr_uv2s
			)
			var v2: int = _water_corner_vertex(
				x + 1, z + 1, y_surf_m, w_y_off, water_tint,
				grid_to_vert, tr_verts, tr_norms, tr_cols, tr_uvs, tr_uv2s
			)
			var v3: int = _water_corner_vertex(
				x, z + 1, y_surf_m, w_y_off, water_tint,
				grid_to_vert, tr_verts, tr_norms, tr_cols, tr_uvs, tr_uv2s
			)

			# Clockwise top-facing triangles in Godot
			tr_idx.append(v0)
			tr_idx.append(v1)
			tr_idx.append(v2)
			tr_idx.append(v0)
			tr_idx.append(v2)
			tr_idx.append(v3)

	if not tr_verts.is_empty() and not tr_idx.is_empty():
		var tr_arr: Array = []
		tr_arr.resize(Mesh.ARRAY_MAX)
		tr_arr[Mesh.ARRAY_VERTEX] = tr_verts
		tr_arr[Mesh.ARRAY_NORMAL] = tr_norms
		tr_arr[Mesh.ARRAY_COLOR] = tr_cols
		tr_arr[Mesh.ARRAY_TEX_UV] = tr_uvs
		tr_arr[Mesh.ARRAY_TEX_UV2] = tr_uv2s
		tr_arr[Mesh.ARRAY_INDEX] = tr_idx
		var tr_mesh := ArrayMesh.new()
		tr_mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, tr_arr)
		_trans_mesh_inst.mesh = tr_mesh
	else:
		_trans_mesh_inst.mesh = null


func get_opaque_vertex_count() -> int:
	if _opaque_mesh_inst.mesh == null or _opaque_mesh_inst.mesh.get_surface_count() == 0:
		return 0
	var arrays: Array = _opaque_mesh_inst.mesh.surface_get_arrays(0)
	var verts: PackedVector3Array = arrays[Mesh.ARRAY_VERTEX] as PackedVector3Array
	return verts.size()


# --- AI Organisms & Actor Animations ---

func _clear_node_children(root: Node3D) -> void:
	for c: Node in root.get_children():
		root.remove_child(c)
		c.queue_free()


func rebuild_agents(c_data: Dictionary) -> void:
	_ensure_nodes()
	_clear_node_children(_actors_root)
	_animated_actors.clear()

	var tiles_raw: Variant = c_data.get("tiles", [])
	var tiles_arr: Array = tiles_raw as Array if tiles_raw is Array else []
	var src_grid: int = maxi(1, int(c_data.get("grid_size", tiles_arr.size() if not tiles_arr.is_empty() else 16)))
	var actors_raw: Variant = c_data.get("actors", c_data.get("agents", []))
	if not (actors_raw is Array):
		return

	var asset_cls: GDScript = AssetLibrary
	var has_factory: bool = asset_cls.has_method(&"make_voxel_organism")
	var ai_list: Array[Dictionary] = []
	for ag_v: Variant in (actors_raw as Array):
		if ag_v is Dictionary:
			var ag: Dictionary = ag_v as Dictionary
			if not bool(ag.get("is_player", false)):
				ai_list.append(ag)

	var homes_m: Array[Vector3] = []
	for ag: Dictionary in ai_list:
		var aid: int = int(ag.get("id", 0))
		var raw_lx: float = float(ag.get("lx", float(absi(hash("ax_%d" % aid)) % src_grid)))
		var raw_lz: float = float(ag.get("ly", float(absi(hash("az_%d" % aid)) % src_grid)))
		var lx: int = clampi(int(round((raw_lx + 0.5) * float(CHUNK_W) / float(src_grid))), 1, CHUNK_W - 2)
		var lz: int = clampi(int(round((raw_lz + 0.5) * float(CHUNK_D) / float(src_grid))), 1, CHUNK_D - 2)
		var gy_m: float = surface_height_m(lx, lz)
		homes_m.append(Vector3((float(lx) + 0.5) * VOXEL_SIZE, gy_m, (float(lz) + 0.5) * VOXEL_SIZE))

	for idx: int in range(ai_list.size()):
		var ag: Dictionary = ai_list[idx]
		var aid: int = int(ag.get("id", 0))
		var home_m: Vector3 = homes_m[idx]
		var raw_act: Variant = ag.get("last_action_name", ag.get("last_action", ag.get("action", "idle")))
		var last_act: String = _resolve_action_label(raw_act)

		var target_v: Vector3i = _pick_actor_target_voxel(home_m, last_act, homes_m, idx, aid)
		var target_m := Vector3((float(target_v.x) + 0.5) * VOXEL_SIZE, surface_height_m(target_v.x, target_v.z), (float(target_v.z) + 0.5) * VOXEL_SIZE)

		var org: Node3D = null
		if has_factory:
			var made: Variant = asset_cls.call(&"make_voxel_organism", ag, false)
			if made is Node3D:
				org = made as Node3D
		if org == null:
			org = _make_fallback_voxel_organism(ag)

		org.position = home_m
		org.rotation.y = float(absi(hash(aid)) % 628) * 0.01

		var hit := StaticBody3D.new()
		hit.collision_layer = 4
		hit.collision_mask = 0
		hit.set_meta("pick_kind", "actor")
		hit.set_meta("pick_data", ag)
		hit.set_meta("chunk_coord", chunk_coord)
		var cs := CollisionShape3D.new()
		var cap := CapsuleShape3D.new()
		cap.radius = 0.36
		cap.height = 1.45
		cs.shape = cap
		cs.position = Vector3(0.0, 0.72, 0.0)
		hit.add_child(cs)
		org.add_child(hit)

		_actors_root.add_child(org)
		_animated_actors.append({
			"node": org,
			"id": aid,
			"home_m": home_m,
			"target_m": target_m,
			"target_voxel": target_v,
			"last_action": last_act,
			"phase": float(absi(hash(aid)) % 100) * 0.06,
			"speed_mps": 0.95 + float(absi(aid) % 5) * 0.16,
			"work_timer": 0.0,
			"returning": false,
		})


func _pick_actor_target_voxel(home_m: Vector3, last_act: String, homes_m: Array[Vector3], self_idx: int, aid: int) -> Vector3i:
	var hx: int = clampi(floori(home_m.x / VOXEL_SIZE), 1, CHUNK_W - 2)
	var hz: int = clampi(floori(home_m.z / VOXEL_SIZE), 1, CHUNK_D - 2)

	if last_act == "store" or last_act == "react" or last_act == "defend" or last_act == "move" or last_act == "offer" or last_act == "accept":
		if not _deposit_targets.is_empty():
			var best_pos := Vector3i(hx, surface_voxel_y(hx, hz), hz)
			var best_score: float = 1e9
			for dt: Dictionary in _deposit_targets:
				var dp: Vector3i = dt["pos"] as Vector3i
				var d_role: String = String(dt.get("role", ""))
				var dm := Vector3((float(dp.x) + 0.5) * VOXEL_SIZE, home_m.y, (float(dp.z) + 0.5) * VOXEL_SIZE)
				var dist: float = home_m.distance_to(dm)
				if d_role == last_act:
					dist *= 0.4
				if dist < best_score:
					best_score = dist
					best_pos = dp
			return best_pos

	if last_act == "harvest" or last_act == "consume":
		if not _flora_targets.is_empty():
			var best_fp: Vector3i = _flora_targets[0]
			var best_d: float = 1e9
			for fp: Vector3i in _flora_targets:
				var fm := Vector3((float(fp.x) + 0.5) * VOXEL_SIZE, home_m.y, (float(fp.z) + 0.5) * VOXEL_SIZE)
				var d: float = home_m.distance_to(fm)
				if d < best_d:
					best_d = d
					best_fp = fp
			return best_fp
		if not _deposit_targets.is_empty():
			return _deposit_targets[0]["pos"] as Vector3i

	if last_act == "mate" or last_act == "tell" or last_act == "imitate" or last_act == "seize":
		var best_n := Vector3i(-1, 0, -1)
		var best_nd: float = 1e9
		for oi: int in range(homes_m.size()):
			if oi == self_idx:
				continue
			var om: Vector3 = homes_m[oi]
			var nd: float = home_m.distance_to(om)
			if nd > 0.6 and nd < best_nd:
				best_nd = nd
				best_n = Vector3i(clampi(floori(om.x / VOXEL_SIZE), 1, CHUNK_W - 2), 1, clampi(floori(om.z / VOXEL_SIZE), 1, CHUNK_D - 2))
		if best_n.x >= 0:
			best_n.y = surface_voxel_y(best_n.x, best_n.z)
			return best_n

	if not _deposit_targets.is_empty():
		return _deposit_targets[absi(aid) % _deposit_targets.size()]["pos"] as Vector3i
	if not _flora_targets.is_empty():
		return _flora_targets[absi(aid) % _flora_targets.size()]

	var dx: int = ((absi(hash(aid * 19 + 3)) % 9) - 4)
	var dz: int = ((absi(hash(aid * 37 + 11)) % 9) - 4)
	var tx: int = clampi(hx + dx, 2, CHUNK_W - 3)
	var tz: int = clampi(hz + dz, 2, CHUNK_D - 3)
	return Vector3i(tx, surface_voxel_y(tx, tz), tz)


func _make_fallback_voxel_organism(ag: Dictionary) -> Node3D:
	var root := Node3D.new()
	var aid: int = int(ag.get("id", 0))
	var gen: int = int(ag.get("generation", 0))
	var hue: float = float(absi(hash(aid * 2654435761)) % 360) / 360.0
	var col: Color = Color.from_hsv(hue, 0.58, 0.85) if gen > 0 else Color.from_hsv(hue, 0.45, 0.72)

	var mat := StandardMaterial3D.new()
	mat.albedo_color = col
	mat.roughness = 0.72

	var body := MeshInstance3D.new()
	var bmesh := BoxMesh.new()
	bmesh.size = Vector3(0.42, 0.56, 0.28)
	body.mesh = bmesh
	body.material_override = mat
	body.position = Vector3(0.0, 0.68, 0.0)
	root.add_child(body)

	var head := MeshInstance3D.new()
	var hmesh := BoxMesh.new()
	hmesh.size = Vector3(0.32, 0.32, 0.32)
	head.mesh = hmesh
	head.material_override = mat
	head.position = Vector3(0.0, 1.15, 0.0)
	root.add_child(head)

	var arm_mat := StandardMaterial3D.new()
	arm_mat.albedo_color = col.darkened(0.22)
	var arm_l := MeshInstance3D.new()
	var amesh := BoxMesh.new()
	amesh.size = Vector3(0.14, 0.44, 0.14)
	arm_l.mesh = amesh
	arm_l.material_override = arm_mat
	arm_l.position = Vector3(-0.30, 0.70, 0.0)
	arm_l.set_meta("limb", "arm_l")
	root.add_child(arm_l)

	var arm_r := MeshInstance3D.new()
	arm_r.mesh = amesh
	arm_r.material_override = arm_mat
	arm_r.position = Vector3(0.30, 0.70, 0.0)
	arm_r.set_meta("limb", "arm_r")
	root.add_child(arm_r)

	return root


func update_actor_animations(delta: float, sim_time: float) -> void:
	var max_bound_m: float = float(CHUNK_W - 1) * VOXEL_SIZE
	for entry: Dictionary in _animated_actors:
		var n_v: Variant = entry.get("node", null)
		if not is_instance_valid(n_v) or not (n_v is Node3D):
			continue
		var n: Node3D = n_v as Node3D
		var phase: float = float(entry["phase"])
		var spd: float = float(entry["speed_mps"])
		var work_timer: float = float(entry["work_timer"])
		var returning: bool = bool(entry["returning"])
		var home_m: Vector3 = entry["home_m"] as Vector3
		var target_m: Vector3 = entry["target_m"] as Vector3

		var act_tag: String = String(entry.get("last_action", ""))
		if work_timer > 0.0:
			work_timer -= delta
			entry["work_timer"] = work_timer
			var work_swing: float = sin(sim_time * 9.0 + phase)
			var pause_act: String = act_tag
			if pause_act == "move" and not _deposit_targets.is_empty():
				pause_act = "store"
			_apply_organism_pose(n, sim_time * 4.2 + phase, 0.0, work_swing, pause_act)
			if work_timer <= 0.0:
				entry["returning"] = not returning
			continue

		var goal_m: Vector3 = home_m if returning else target_m
		var dx: float = goal_m.x - n.position.x
		var dz: float = goal_m.z - n.position.z
		var dist_xz: float = sqrt(dx * dx + dz * dz)

		if dist_xz < 0.35:
			entry["work_timer"] = 1.6 + float(int(entry["id"]) % 4) * 0.35
			var arrive_act: String = act_tag
			if arrive_act == "move" and not _deposit_targets.is_empty():
				arrive_act = "store"
			_apply_organism_pose(n, sim_time * 4.2 + phase, 0.0, 0.8, arrive_act)
			continue

		var inv_d: float = 1.0 / maxf(0.001, dist_xz)
		var step_d: float = minf(dist_xz, spd * delta)
		var nx: float = clampf(n.position.x + dx * inv_d * step_d, VOXEL_SIZE, max_bound_m)
		var nz: float = clampf(n.position.z + dz * inv_d * step_d, VOXEL_SIZE, max_bound_m)
		var vx: int = clampi(floori(nx / VOXEL_SIZE), 0, CHUNK_W - 1)
		var vz: int = clampi(floori(nz / VOXEL_SIZE), 0, CHUNK_D - 1)
		var gy: float = surface_height_m(vx, vz)

		n.position.x = nx
		n.position.z = nz
		n.position.y = lerpf(n.position.y, gy, minf(1.0, delta * 12.0))
		var target_yaw: float = atan2(dx, dz)
		n.rotation.y = lerp_angle(n.rotation.y, target_yaw, minf(1.0, delta * 10.0))

		_apply_organism_pose(n, sim_time * spd * 6.5 + phase, 1.0, 0.0, "")


func _resolve_action_label(raw: Variant) -> String:
	const ACTION_NAMES: Array[String] = [
		"idle", "move", "harvest", "react", "offer",
		"accept", "store", "consume", "invest", "explore",
		"seize", "imitate", "rest", "mate", "tell",
	]
	if raw is int or raw is float:
		var aid_i: int = int(raw)
		if aid_i >= 0 and aid_i < ACTION_NAMES.size():
			return ACTION_NAMES[aid_i]
		return "idle"
	if raw is Dictionary:
		var d: Dictionary = raw as Dictionary
		if d.has("act"):
			return _resolve_action_label(d.get("act", "idle"))
		return "idle"
	var s: String = String(raw).strip_edges().to_lower()
	if s.is_valid_int():
		var idx: int = int(s)
		if idx >= 0 and idx < ACTION_NAMES.size():
			return ACTION_NAMES[idx]
	if s.is_empty():
		return "idle"
	return s


func _apply_organism_pose(
	n: Node3D,
	walk_phase: float,
	walk_amp: float,
	work_amp: float,
	acting_tag: String = ""
) -> void:
	if n.has_method(&"set_walk_phase"):
		n.call(&"set_walk_phase", walk_phase, walk_amp, acting_tag)
		return
	if n.has_method(&"animate_walk"):
		n.call(&"animate_walk", walk_phase, walk_amp, work_amp)
		return
	if n.has_method(&"set_anim_state"):
		n.call(&"set_anim_state", walk_phase, walk_amp, work_amp)
		return
	if n.has_method(&"pose"):
		n.call(&"pose", walk_phase, maxf(walk_amp, absf(work_amp)))
		return
	for c: Node in n.get_children():
		if c is Node3D and c.has_meta("limb"):
			var limb_tag: String = String(c.get_meta("limb"))
			var limb_n: Node3D = c as Node3D
			if limb_tag == "arm_l":
				limb_n.rotation.x = sin(walk_phase) * 0.65 * walk_amp + work_amp * 0.85
			elif limb_tag == "arm_r":
				limb_n.rotation.x = -sin(walk_phase) * 0.65 * walk_amp - work_amp * 0.85
