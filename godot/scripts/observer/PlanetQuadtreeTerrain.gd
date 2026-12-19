class_name PlanetQuadtreeTerrain
extends Node3D

## Unified KSP-style 6-Face Cubed-Sphere PQS (Procedural Quadtree Sphere).
## Distance-based recursive LOD from 40 km orbit down to 6 m surface,
## with asynchronous WorkerThreadPool meshing, global spherical ocean, and
## Rayleigh atmosphere shell.

const GRID_RES: int = 24
const VERTS_SIDE: int = GRID_RES + 1
const MAX_LEVEL: int = 6
const MAX_MESH_UPLOADS_PER_FRAME: int = 6
const MAX_INFLIGHT_JOBS: int = 12
const MAX_CACHED_NODES: int = 420

const FACE_BASES: Array[Dictionary] = [
	{"n": Vector3(1, 0, 0),  "u": Vector3(0, 0, -1), "v": Vector3(0, 1, 0)},
	{"n": Vector3(-1, 0, 0), "u": Vector3(0, 0, 1),  "v": Vector3(0, 1, 0)},
	{"n": Vector3(0, 1, 0),  "u": Vector3(1, 0, 0),  "v": Vector3(0, 0, -1)},
	{"n": Vector3(0, -1, 0), "u": Vector3(1, 0, 0),  "v": Vector3(0, 0, 1)},
	{"n": Vector3(0, 0, 1),  "u": Vector3(1, 0, 0),  "v": Vector3(0, 1, 0)},
	{"n": Vector3(0, 0, -1), "u": Vector3(-1, 0, 0), "v": Vector3(0, 1, 0)},
]

var _field: TerrainField = null
var _relief: ObserverRelief = null
var _field_tex: ImageTexture = null
var _soil_tex: ImageTexture = null
var _has_moisture_tex: bool = false
var _planet_w_m: float = 32000.0
var _planet_h_m: float = 32000.0

var _shader: Shader = null
var _terrain_mat: ShaderMaterial = null
var _shared_indices: PackedInt32Array = PackedInt32Array()

# Vector4i(face, level, ix, iz) -> Dictionary{mi, last_used}
var _nodes: Dictionary = {}
var _active_keys: Dictionary = {}
var _pending_queue: Array[Dictionary] = []
var _task_ids: Array[int] = []
var _queued_keys: Dictionary = {}
var _inflight_keys: Dictionary = {}
var _completed_mutex := Mutex.new()
var _completed_queue: Array[Dictionary] = []

var _water_mi: MeshInstance3D = null
var _water_mat: ShaderMaterial = null
var _atmo_mi: MeshInstance3D = null
var _atmo_mat: ShaderMaterial = null

var _frame_counter: int = 0
var _last_cam_pos: Vector3 = Vector3(0.0, 20000.0, 20000.0)


func _ready() -> void:
	_ensure_initialized()


func _ensure_initialized() -> void:
	if not _shared_indices.is_empty():
		return
	_build_shared_indices()
	_shader = load("res://shaders/observer_terrain.gdshader") as Shader
	_terrain_mat = ShaderMaterial.new()
	_terrain_mat.shader = _shader
	_terrain_mat.set_shader_parameter("u_planet_radius", ObserverRelief.PLANET_RADIUS_M)
	_terrain_mat.set_shader_parameter("u_cam_pos", _last_cam_pos)
	_ensure_water_and_atmo()


func _build_shared_indices() -> void:
	_shared_indices.resize(GRID_RES * GRID_RES * 6)
	var k: int = 0
	for gz: int in range(GRID_RES):
		var row0: int = gz * VERTS_SIDE
		var row1: int = (gz + 1) * VERTS_SIDE
		for gx: int in range(GRID_RES):
			var i00: int = row0 + gx
			var i10: int = row0 + gx + 1
			var i01: int = row1 + gx
			var i11: int = row1 + gx + 1
			# Outward CCW winding when looking from outside the sphere
			_shared_indices[k] = i00
			_shared_indices[k + 1] = i11
			_shared_indices[k + 2] = i10
			_shared_indices[k + 3] = i00
			_shared_indices[k + 4] = i01
			_shared_indices[k + 5] = i11
			k += 6


func _ensure_water_and_atmo() -> void:
	if _water_mi == null or not is_instance_valid(_water_mi):
		var w_sphere := SphereMesh.new()
		w_sphere.radius = ObserverRelief.PLANET_RADIUS_M
		w_sphere.height = ObserverRelief.PLANET_RADIUS_M * 2.0
		w_sphere.radial_segments = 96
		w_sphere.rings = 48
		_water_mat = ShaderMaterial.new()
		_water_mat.shader = load("res://shaders/observer_water.gdshader") as Shader
		_water_mat.set_shader_parameter("u_cam_pos", _last_cam_pos)
		_water_mi = MeshInstance3D.new()
		_water_mi.name = "PlanetWaterSphere"
		_water_mi.mesh = w_sphere
		_water_mi.material_override = _water_mat
		_water_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		add_child(_water_mi)

	if _atmo_mi == null or not is_instance_valid(_atmo_mi):
		var a_sphere := SphereMesh.new()
		a_sphere.radius = ObserverRelief.PLANET_RADIUS_M * 1.045
		a_sphere.height = ObserverRelief.PLANET_RADIUS_M * 2.09
		a_sphere.radial_segments = 64
		a_sphere.rings = 32
		_atmo_mat = ShaderMaterial.new()
		_atmo_mat.shader = load("res://shaders/observer_atmo_shell.gdshader") as Shader
		_atmo_mi = MeshInstance3D.new()
		_atmo_mi.name = "PlanetAtmoShell"
		_atmo_mi.mesh = a_sphere
		_atmo_mi.material_override = _atmo_mat
		_atmo_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		add_child(_atmo_mi)


func set_terrain_field(field: TerrainField, ov_data: Dictionary = {}, relief: ObserverRelief = null) -> void:
	_ensure_initialized()
	clear_terrain()
	_field = field
	if relief != null:
		_relief = relief
	else:
		_relief = ObserverRelief.new()
		_relief.configure(field, ov_data)
	_planet_w_m = float(field.world_w) * TerrainField.CELL_SIZE_M
	_planet_h_m = float(field.world_h) * TerrainField.CELL_SIZE_M

	_field_tex = _relief.build_field_texture(128, {})
	_build_soil_texture(field, ov_data)
	var min_tex: ImageTexture = _relief.flush_mineral_texture()
	_terrain_mat.set_shader_parameter("u_planet_radius", ObserverRelief.PLANET_RADIUS_M)
	_terrain_mat.set_shader_parameter("u_planet_size", Vector2(_planet_w_m, _planet_h_m))
	_terrain_mat.set_shader_parameter("u_has_moisture_tex", _has_moisture_tex)
	if min_tex != null:
		_terrain_mat.set_shader_parameter("u_mineral_tex", min_tex)
	if _soil_tex != null:
		_terrain_mat.set_shader_parameter("u_soil_tex", _soil_tex)

	if _water_mat != null:
		_water_mat.set_shader_parameter("u_planet_size", Vector2(_planet_w_m, _planet_h_m))
		_water_mat.set_shader_parameter("u_field_tex", _field_tex)
		var solv_f: String = ObserverRelief.extract_solvent_formula(ov_data)
		var pal: Dictionary = ObserverRelief.solvent_palette(solv_f)
		_water_mat.set_shader_parameter("u_shallow_color", pal["shallow"] as Color)
		_water_mat.set_shader_parameter("u_mid_color", pal["mid"] as Color)
		_water_mat.set_shader_parameter("u_deep_color", pal["deep"] as Color)


func refresh_mineral_texture() -> void:
	if _relief == null or _terrain_mat == null:
		return
	var min_tex: ImageTexture = _relief.flush_mineral_texture()
	if min_tex != null:
		_terrain_mat.set_shader_parameter("u_mineral_tex", min_tex)


func _build_soil_texture(field: TerrainField, ov_data: Dictionary) -> void:
	var terrain: Dictionary = ov_data.get("terrain", {}) as Dictionary
	var moist_raw: Variant = terrain.get("moisture", null)
	var rough_raw: Variant = terrain.get("roughness", null)
	_has_moisture_tex = moist_raw is Array and not (moist_raw as Array).is_empty()
	var has_rough_grid: bool = rough_raw is Array and not (rough_raw as Array).is_empty()
	var w: int = maxi(1, field.world_w)
	var h: int = maxi(1, field.world_h)
	var img := Image.create(w, h, false, Image.FORMAT_RGBA8)
	var moist_rows: Array = moist_raw as Array if _has_moisture_tex else []
	var rough_rows: Array = rough_raw as Array if has_rough_grid else []
	for cy: int in range(h):
		var m_row: Array = moist_rows[cy] as Array if (_has_moisture_tex and cy < moist_rows.size() and moist_rows[cy] is Array) else []
		var r_row: Array = rough_rows[cy] as Array if (has_rough_grid and cy < rough_rows.size() and rough_rows[cy] is Array) else []
		for cx: int in range(w):
			var m_val: float = clampf(float(m_row[cx]), 0.0, 1.0) if cx < m_row.size() else 0.0
			var r_val: float = clampf(float(r_row[cx]), 0.0, 1.0) if cx < r_row.size() else clampf(field._cell_rough(cx, cy), 0.0, 1.0)
			img.set_pixel(cx, cy, Color(m_val, r_val, 1.0 if _has_moisture_tex else 0.0, 1.0))
	_soil_tex = ImageTexture.create_from_image(img)


func set_horizon_color(col: Color) -> void:
	if _water_mat != null:
		_water_mat.set_shader_parameter("u_horizon_color", Vector3(col.r, col.g, col.b))
	if _atmo_mat != null:
		_atmo_mat.set_shader_parameter("u_sky_color", col)


func set_sun_dir(sun_dir: Vector3) -> void:
	if _atmo_mat != null:
		_atmo_mat.set_shader_parameter("u_sun_dir", sun_dir)


func clear_terrain() -> void:
	_pending_queue.clear()
	_queued_keys.clear()
	_inflight_keys.clear()
	_completed_mutex.lock()
	_completed_queue.clear()
	_completed_mutex.unlock()
	for k: Variant in _nodes.keys():
		var entry: Dictionary = _nodes[k]
		var mi: MeshInstance3D = entry.get("mi", null) as MeshInstance3D
		if mi != null and is_instance_valid(mi):
			mi.queue_free()
	_nodes.clear()
	_active_keys.clear()


func update_lod(cam_pos: Vector3, max_uploads: int = MAX_MESH_UPLOADS_PER_FRAME) -> void:
	if _field == null:
		return
	_ensure_initialized()
	_frame_counter += 1
	_last_cam_pos = cam_pos
	_terrain_mat.set_shader_parameter("u_cam_pos", cam_pos)
	if _water_mat != null:
		_water_mat.set_shader_parameter("u_cam_pos", cam_pos)

	_drain_completed_uploads(max_uploads)

	_active_keys.clear()
	for f: int in range(6):
		_select_node(f, 0, 0, 0, cam_pos)

	for k: Variant in _nodes.keys():
		var entry: Dictionary = _nodes[k]
		var mi: MeshInstance3D = entry["mi"] as MeshInstance3D
		var is_active: bool = _active_keys.has(k)
		mi.visible = is_active
		if is_active:
			entry["last_used"] = _frame_counter

	_dispatch_pending_jobs(cam_pos)
	if _nodes.size() > MAX_CACHED_NODES:
		_evict_old_nodes()


func _face_dir(face: int, u: float, v: float) -> Vector3:
	var b: Dictionary = FACE_BASES[face]
	return ((b["n"] as Vector3) + (b["u"] as Vector3) * u + (b["v"] as Vector3) * v).normalized()


func _select_node(face: int, level: int, ix: int, iz: int, cam_pos: Vector3) -> void:
	var n_tiles: int = 1 << level
	var size_uv: float = 2.0 / float(n_tiles)
	var uc: float = -1.0 + (float(ix) + 0.5) * size_uv
	var vc: float = -1.0 + (float(iz) + 0.5) * size_uv
	var c_dir: Vector3 = _face_dir(face, uc, vc)
	var c_pos: Vector3 = c_dir * ObserverRelief.PLANET_RADIUS_M
	var chord_m: float = size_uv * ObserverRelief.PLANET_RADIUS_M
	var dist: float = cam_pos.distance_to(c_pos)

	# Horizon culling: don't subdivide patches on the far side of the sphere
	var cam_dir: Vector3 = cam_pos.normalized()
	var can_subdivide: bool = level < MAX_LEVEL and (c_dir.dot(cam_dir) > -0.25 or level == 0)
	if can_subdivide and dist < chord_m * 2.15:
		for dz: int in range(2):
			for dx: int in range(2):
				_select_node(face, level + 1, ix * 2 + dx, iz * 2 + dz, cam_pos)
		return

	var key := Vector4i(face, level, ix, iz)
	if _nodes.has(key):
		_active_keys[key] = true
		return

	_request_node_mesh(key, dist)
	# Render parent placeholder while child loads
	if level > 0:
		var pkey := Vector4i(face, level - 1, ix >> 1, iz >> 1)
		if _nodes.has(pkey):
			_active_keys[pkey] = true


func _request_node_mesh(key: Vector4i, dist: float) -> void:
	if _queued_keys.has(key) or _inflight_keys.has(key):
		return
	_queued_keys[key] = true
	_pending_queue.append({"key": key, "dist": dist})


func _dispatch_pending_jobs(_cam_pos: Vector3) -> void:
	_reap_finished_tasks()
	if _pending_queue.is_empty():
		return
	_pending_queue.sort_custom(func(a: Dictionary, b: Dictionary) -> bool:
		var ka: Vector4i = a["key"]
		var kb: Vector4i = b["key"]
		if ka.y != kb.y:
			return ka.y < kb.y
		return float(a["dist"]) < float(b["dist"])
	)
	while not _pending_queue.is_empty() and _inflight_keys.size() < MAX_INFLIGHT_JOBS:
		var item: Dictionary = _pending_queue.pop_front()
		var key: Vector4i = item["key"]
		_queued_keys.erase(key)
		_inflight_keys[key] = true
		var tid: int = WorkerThreadPool.add_task(_build_node_task.bind(key))
		_task_ids.append(tid)


func _build_node_task(key: Vector4i) -> void:
	var face: int = key.x
	var level: int = key.y
	var ix: int = key.z
	var iz: int = key.w
	var n_tiles: int = 1 << level
	var size_uv: float = 2.0 / float(n_tiles)
	var u0: float = -1.0 + float(ix) * size_uv
	var v0: float = -1.0 + float(iz) * size_uv
	var step_uv: float = size_uv / float(GRID_RES)
	var octaves: int = mini(4, 2 + (level / 2))
	var eps_ang: float = maxf(0.0004, size_uv * 0.03)

	var verts := PackedVector3Array()
	var norms := PackedVector3Array()
	var cols := PackedColorArray()
	var uvs := PackedVector2Array()
	verts.resize(VERTS_SIDE * VERTS_SIDE)
	norms.resize(VERTS_SIDE * VERTS_SIDE)
	cols.resize(VERTS_SIDE * VERTS_SIDE)
	uvs.resize(VERTS_SIDE * VERTS_SIDE)

	var b: Dictionary = FACE_BASES[face]
	var bn: Vector3 = b["n"] as Vector3
	var bu: Vector3 = b["u"] as Vector3
	var bv: Vector3 = b["v"] as Vector3

	for gz: int in range(VERTS_SIDE):
		var v: float = v0 + float(gz) * step_uv
		for gx: int in range(VERTS_SIDE):
			var u: float = u0 + float(gx) * step_uv
			var idx: int = gz * VERTS_SIDE + gx
			var dir: Vector3 = (bn + bu * u + bv * v).normalized()
			var h_m: float = _relief.sphere_height_m(dir, octaves)
			var r_m: float = ObserverRelief.PLANET_RADIUS_M + h_m
			verts[idx] = dir * r_m

			var dir_u: Vector3 = (bn + bu * (u + eps_ang) + bv * v).normalized()
			var dir_v: Vector3 = (bn + bu * u + bv * (v + eps_ang)).normalized()
			var pu: Vector3 = dir_u * (ObserverRelief.PLANET_RADIUS_M + _relief.sphere_height_m(dir_u, octaves))
			var pv: Vector3 = dir_v * (ObserverRelief.PLANET_RADIUS_M + _relief.sphere_height_m(dir_v, octaves))
			var n_vec: Vector3 = (pv - verts[idx]).cross(pu - verts[idx]).normalized()
			if n_vec.dot(dir) < 0.0:
				n_vec = -n_vec
			norms[idx] = n_vec

			var slope: float = clampf(1.0 - n_vec.dot(dir), 0.0, 1.0)
			cols[idx] = _relief.sphere_surface_color(dir, slope, h_m)

			var xz: Vector2 = _relief.unit_dir_to_xz(dir)
			uvs[idx] = Vector2(xz.x / maxf(_planet_w_m, 1.0), xz.y / maxf(_planet_h_m, 1.0))

	var arrays: Array = []
	arrays.resize(Mesh.ARRAY_MAX)
	arrays[Mesh.ARRAY_VERTEX] = verts
	arrays[Mesh.ARRAY_NORMAL] = norms
	arrays[Mesh.ARRAY_COLOR] = cols
	arrays[Mesh.ARRAY_TEX_UV] = uvs
	arrays[Mesh.ARRAY_INDEX] = _shared_indices

	_completed_mutex.lock()
	_completed_queue.append({"key": key, "arrays": arrays})
	_completed_mutex.unlock()


func _drain_completed_uploads(max_uploads: int) -> void:
	var uploaded: int = 0
	while uploaded < max_uploads:
		_completed_mutex.lock()
		var item: Dictionary = {}
		if not _completed_queue.is_empty():
			item = _completed_queue.pop_front()
		_completed_mutex.unlock()
		if item.is_empty():
			break

		var key: Vector4i = item["key"]
		_inflight_keys.erase(key)
		var mesh := ArrayMesh.new()
		mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, item["arrays"] as Array)

		var mi := MeshInstance3D.new()
		mi.name = "PQS_%d_%d_%d_%d" % [key.x, key.y, key.z, key.w]
		mi.mesh = mesh
		mi.material_override = _terrain_mat
		mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		mi.visible = false
		add_child(mi)

		_nodes[key] = {"mi": mi, "last_used": _frame_counter}
		uploaded += 1


func _evict_old_nodes() -> void:
	var candidates: Array[Dictionary] = []
	for k: Variant in _nodes.keys():
		if _active_keys.has(k):
			continue
		var entry: Dictionary = _nodes[k]
		candidates.append({"key": k, "last_used": int(entry["last_used"])})
	candidates.sort_custom(func(a: Dictionary, b: Dictionary) -> bool:
		return int(a["last_used"]) < int(b["last_used"])
	)
	var to_remove: int = _nodes.size() - MAX_CACHED_NODES
	for i: int in range(mini(to_remove, candidates.size())):
		var k: Vector4i = candidates[i]["key"]
		var mi: MeshInstance3D = _nodes[k]["mi"] as MeshInstance3D
		if mi != null and is_instance_valid(mi):
			mi.queue_free()
		_nodes.erase(k)


func _reap_finished_tasks() -> void:
	var keep: Array[int] = []
	for tid: int in _task_ids:
		if WorkerThreadPool.is_task_completed(tid):
			WorkerThreadPool.wait_for_task_completion(tid)
		else:
			keep.append(tid)
	_task_ids = keep


func _exit_tree() -> void:
	for tid: int in _task_ids:
		WorkerThreadPool.wait_for_task_completion(tid)
	_task_ids.clear()


func pending_job_count() -> int:
	return _pending_queue.size() + _inflight_keys.size()


func active_lod_count() -> int:
	return _active_keys.size()
