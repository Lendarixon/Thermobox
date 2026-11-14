class_name PlanetQuadtreeTerrain
extends Node3D

## Seamless whole-planet CDLOD quadtree terrain with WorkerThreadPool meshing,
## <= 2 mesh uploads per frame, and vertex morphing between LOD levels.

const GRID_RES: int = 32
const VERTS_SIDE: int = GRID_RES + 1
const MAX_MESH_UPLOADS_PER_FRAME: int = 2
const MAX_INFLIGHT_JOBS: int = 6
const MAX_CACHED_NODES: int = 384

var _field: TerrainField = null
var _relief: ObserverRelief = null
var _field_tex: ImageTexture = null
var _soil_tex: ImageTexture = null
var _has_moisture_tex: bool = false
var _planet_w_m: float = 16000.0
var _planet_h_m: float = 16000.0
var _root_size_m: float = 16000.0
var _max_level: int = 8

var _shader: Shader = null
var _level_materials: Array[ShaderMaterial] = []
var _lod_ranges: Array[float] = []

var _shared_indices: PackedInt32Array = PackedInt32Array()
var _nodes: Dictionary = {} # Vector3i(level, ix, iz) -> Dictionary{mi, rect, last_used}
var _active_keys: Dictionary = {} # Vector3i -> bool

var _pending_queue: Array[Dictionary] = []
## WorkerThreadPool task ids: joined on exit so no job touches freed nodes (exit segfault).
var _task_ids: Array[int] = []
var _queued_keys: Dictionary = {} # Vector3i -> bool
var _inflight_keys: Dictionary = {} # Vector3i -> bool
var _completed_mutex := Mutex.new()
var _completed_queue: Array[Dictionary] = []

var _water_mi: MeshInstance3D = null
var _water_mat: ShaderMaterial = null
var _seabed_mi: MeshInstance3D = null
var _seabed_mat: StandardMaterial3D = null
var _has_any_water: bool = true

var _frame_counter: int = 0
var _last_cam_pos: Vector3 = Vector3(8000.0, 2000.0, 8000.0)


func _ready() -> void:
	_ensure_initialized()


func _ensure_initialized() -> void:
	if not _shared_indices.is_empty():
		return
	_build_shared_indices()
	_shader = load("res://shaders/observer_terrain.gdshader") as Shader
	_rebuild_level_configs()
	_ensure_water_node()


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
			_shared_indices[k] = i00
			_shared_indices[k + 1] = i10
			_shared_indices[k + 2] = i11
			_shared_indices[k + 3] = i00
			_shared_indices[k + 4] = i11
			_shared_indices[k + 5] = i01
			k += 6


func _rebuild_level_configs() -> void:
	_level_materials.clear()
	_lod_ranges.clear()
	for lvl: int in range(_max_level + 1):
		var node_size: float = _root_size_m / float(1 << (_max_level - lvl))
		var lod_r: float = node_size * 2.65 if lvl < _max_level else 1e9
		_lod_ranges.append(lod_r)

		var mat := ShaderMaterial.new()
		mat.shader = _shader
		var morph_end: float = lod_r
		var morph_start: float = lod_r * 0.70
		mat.set_shader_parameter("u_morph_start", morph_start)
		mat.set_shader_parameter("u_morph_end", morph_end)
		mat.set_shader_parameter("u_cam_pos", _last_cam_pos)
		mat.set_shader_parameter("u_planet_size", Vector2(_planet_w_m, _planet_h_m))
		mat.set_shader_parameter("u_water_y", TerrainField.WATER_SURFACE_M)
		if _relief != null and _relief.get_mineral_texture() != null:
			mat.set_shader_parameter("u_mineral_tex", _relief.get_mineral_texture())
		mat.set_shader_parameter("u_has_moisture_tex", _has_moisture_tex)
		if _soil_tex != null:
			mat.set_shader_parameter("u_soil_tex", _soil_tex)
		_level_materials.append(mat)


func _ensure_water_node() -> void:
	if _seabed_mi == null or not is_instance_valid(_seabed_mi):
		_seabed_mi = MeshInstance3D.new()
		_seabed_mi.name = "PlanetSeabed"
		_seabed_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		_seabed_mat = StandardMaterial3D.new()
		_seabed_mat.albedo_color = Color(0.03, 0.09, 0.18, 1.0)
		_seabed_mat.roughness = 0.95
		_seabed_mat.metallic = 0.0
		_seabed_mi.material_override = _seabed_mat
		add_child(_seabed_mi)
	if _water_mi != null and is_instance_valid(_water_mi):
		return
	_water_mi = MeshInstance3D.new()
	_water_mi.name = "PlanetWater"
	_water_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	var w_shader := load("res://shaders/observer_water.gdshader") as Shader
	_water_mat = ShaderMaterial.new()
	_water_mat.shader = w_shader
	_water_mat.set_shader_parameter("u_cam_pos", _last_cam_pos)
	_water_mi.material_override = _water_mat
	add_child(_water_mi)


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

	var max_dim_cells: int = maxi(field.world_w, field.world_h)
	var pow2_cells: int = 1
	while pow2_cells < max_dim_cells:
		pow2_cells *= 2
	_root_size_m = float(pow2_cells) * TerrainField.CELL_SIZE_M
	# Target ~62.5 m leaf nodes (16 leaves per 1000 m sim cell)
	var leaf_cells: int = pow2_cells * 16
	_max_level = 0
	var s: int = leaf_cells
	while s > 1:
		s /= 2
		_max_level += 1
	_rebuild_level_configs()

	# Water depth lookup only (shader reads .g). 250 m texels resolve the 1 km sim cells;
	# 512² cost 13.8 s of GDScript on every world load.
	_field_tex = _relief.build_field_texture(128, _lake_levels(TerrainField.CELL_SIZE_M))
	_build_soil_texture(field, ov_data)
	var min_tex: ImageTexture = _relief.flush_mineral_texture()
	if min_tex != null:
		for mat: ShaderMaterial in _level_materials:
			mat.set_shader_parameter("u_mineral_tex", min_tex)
	for mat: ShaderMaterial in _level_materials:
		mat.set_shader_parameter("u_has_moisture_tex", _has_moisture_tex)
		if _soil_tex != null:
			mat.set_shader_parameter("u_soil_tex", _soil_tex)
	if _water_mat != null:
		_water_mat.set_shader_parameter("u_planet_size", Vector2(_planet_w_m, _planet_h_m))
		_water_mat.set_shader_parameter("u_field_tex", _field_tex)

	_has_any_water = _detect_water_presence(ov_data)
	_rebuild_water_mesh()


func refresh_mineral_texture() -> void:
	if _relief == null:
		return
	var min_tex: ImageTexture = _relief.flush_mineral_texture()
	if min_tex != null:
		for mat: ShaderMaterial in _level_materials:
			mat.set_shader_parameter("u_mineral_tex", min_tex)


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


func _detect_water_presence(ov_data: Dictionary) -> bool:
	var terrain: Dictionary = ov_data.get("terrain", {}) as Dictionary
	var water_raw: Variant = terrain.get("water", [])
	if water_raw is Array:
		for row_v: Variant in (water_raw as Array):
			if row_v is Array:
				for cell_v: Variant in (row_v as Array):
					if bool(cell_v):
						return true
	var liq_raw: Variant = terrain.get("liquid", [])
	if liq_raw is Array:
		for row_v: Variant in (liq_raw as Array):
			if row_v is Array:
				for cell_v: Variant in (row_v as Array):
					if float(cell_v) > 0.05:
						return true
	return true


func _rebuild_water_mesh() -> void:
	_ensure_water_node()
	_water_mi.visible = _has_any_water
	_seabed_mi.visible = _has_any_water
	if not _has_any_water:
		_water_mi.mesh = null
		_seabed_mi.mesh = null
		return
	# Extended horizon ocean & seabed plane (260+ km radius) so ocean reaches the sky horizon cleanly
	var span: float = maxf(_planet_w_m, _planet_h_m) + 260000.0
	var cx: float = _planet_w_m * 0.5
	var cz: float = _planet_h_m * 0.5
	var x_min: float = cx - span
	var z_min: float = cz - span
	var segs: int = 48
	var verts := PackedVector3Array()
	var norms := PackedVector3Array()
	var indices := PackedInt32Array()
	var y_w: float = TerrainField.WATER_SURFACE_M
	var dx: float = (span * 2.0) / float(segs)
	var dz: float = (span * 2.0) / float(segs)
	for gz: int in range(segs + 1):
		for gx: int in range(segs + 1):
			verts.append(Vector3(x_min + float(gx) * dx, y_w, z_min + float(gz) * dz))
			norms.append(Vector3.UP)
	for gz: int in range(segs):
		var r0: int = gz * (segs + 1)
		var r1: int = (gz + 1) * (segs + 1)
		for gx: int in range(segs):
			var i00: int = r0 + gx
			var i10: int = r0 + gx + 1
			var i01: int = r1 + gx
			var i11: int = r1 + gx + 1
			indices.append(i00)
			indices.append(i10)
			indices.append(i11)
			indices.append(i00)
			indices.append(i11)
			indices.append(i01)
	# Lakes (sim water cells not connected to the sea). A closed basin fills to its
	# spill point: the surface of each connected lake is the lowest relief height on
	# its shore (centres of the land cells bordering it), so the lake sits in its
	# basin instead of a pit down to sea level.
	if _field != null and _relief != null:
		var cs: float = TerrainField.CELL_SIZE_M
		# One surface per lake over its bounding box grown by one cell: any ground in
		# that box lower than the spill level is under water (as it would be), and the
		# higher shore hides the surface edge.
		for lake: Dictionary in _lake_components(cs):
			var r: Rect2i = lake["bbox"] as Rect2i
			var ly_m: float = float(lake["level"])
			var x0: float = float(r.position.x - 1) * cs
			var z0: float = float(r.position.y - 1) * cs
			var x1: float = float(r.end.x + 1) * cs
			var z1: float = float(r.end.y + 1) * cs
			var base: int = verts.size()
			for c: Vector2 in [Vector2(x0, z0), Vector2(x1, z0), Vector2(x1, z1), Vector2(x0, z1)]:
				verts.append(Vector3(c.x, ly_m, c.y))
				norms.append(Vector3.UP)
			indices.append_array(PackedInt32Array([base, base + 1, base + 2, base, base + 2, base + 3]))
	var arr: Array = []
	arr.resize(Mesh.ARRAY_MAX)
	arr[Mesh.ARRAY_VERTEX] = verts
	arr[Mesh.ARRAY_NORMAL] = norms
	arr[Mesh.ARRAY_INDEX] = indices
	var mesh := ArrayMesh.new()
	mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arr)
	_water_mi.mesh = mesh

	var sb_plane := PlaneMesh.new()
	sb_plane.size = Vector2(span * 2.0, span * 2.0)
	_seabed_mi.mesh = sb_plane
	_seabed_mi.position = Vector3(cx, TerrainField.WATER_SURFACE_M - 350.0, cz)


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

	for mat: ShaderMaterial in _level_materials:
		mat.set_shader_parameter("u_cam_pos", cam_pos)
	if _water_mat != null:
		_water_mat.set_shader_parameter("u_cam_pos", cam_pos)

	# 1. Upload up to max_uploads completed meshes from WorkerThreadPool
	_drain_completed_uploads(max_uploads)

	# 2. Traverse quadtree to select active LOD leaf nodes
	_active_keys.clear()
	_select_node(_max_level, 0, 0, cam_pos)

	# 3. Update visibility & touch LRU
	for k: Variant in _nodes.keys():
		var entry: Dictionary = _nodes[k]
		var mi: MeshInstance3D = entry["mi"] as MeshInstance3D
		var is_active: bool = _active_keys.has(k)
		mi.visible = is_active
		if is_active:
			entry["last_used"] = _frame_counter

	# 4. Dispatch background WorkerThreadPool jobs (closest / coarsest priority)
	_dispatch_pending_jobs(cam_pos)

	# 5. Evict old cached nodes if over budget
	if _nodes.size() > MAX_CACHED_NODES:
		_evict_old_nodes()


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

		var key: Vector3i = item["key"]
		_inflight_keys.erase(key)
		var arr: Array = item["arrays"]
		var mesh := ArrayMesh.new()
		mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arr)

		var entry: Dictionary
		if _nodes.has(key):
			entry = _nodes[key]
			(entry["mi"] as MeshInstance3D).mesh = mesh
		else:
			var mi := MeshInstance3D.new()
			mi.name = "LOD_%d_%d_%d" % [key.x, key.y, key.z]
			mi.mesh = mesh
			mi.material_override = _level_materials[key.x]
			mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_ON
			mi.visible = false
			add_child(mi)
			entry = {"mi": mi, "last_used": _frame_counter}
			_nodes[key] = entry
		uploaded += 1


func _node_rect_m(level: int, ix: int, iz: int) -> Rect2:
	var size_m: float = _root_size_m / float(1 << (_max_level - level))
	return Rect2(float(ix) * size_m, float(iz) * size_m, size_m, size_m)


func _dist_to_rect_aabb(cam_pos: Vector3, r: Rect2) -> float:
	var cx: float = clampf(cam_pos.x, r.position.x, r.position.x + r.size.x)
	var cz: float = clampf(cam_pos.z, r.position.y, r.position.y + r.size.y)
	var min_y: float = _relief.min_y_m if _relief != null else TerrainField.MIN_HEIGHT_M
	var max_y: float = _relief.max_y_m if _relief != null else TerrainField.MAX_HEIGHT_M
	var cy: float = clampf(cam_pos.y, min_y, max_y)
	return cam_pos.distance_to(Vector3(cx, cy, cz))


func _select_node(level: int, ix: int, iz: int, cam_pos: Vector3) -> bool:
	var r: Rect2 = _node_rect_m(level, ix, iz)
	# Skip nodes completely outside the planet bounds
	if r.position.x >= _planet_w_m or r.position.y >= _planet_h_m:
		return true
	if r.position.x + r.size.x <= 0.0 or r.position.y + r.size.y <= 0.0:
		return true

	var key := Vector3i(level, ix, iz)
	var has_self: bool = _nodes.has(key)

	if level == 0:
		if has_self:
			_active_keys[key] = true
			return true
		_enqueue_node(key, r, cam_pos)
		return false

	var dist: float = _dist_to_rect_aabb(cam_pos, r)
	var child_range: float = _lod_ranges[level - 1]

	if dist > child_range:
		# Coarse enough: render this node
		if has_self:
			_active_keys[key] = true
			return true
		_enqueue_node(key, r, cam_pos)
		return false

	# Want to subdivide into 4 children
	var child_lvl: int = level - 1
	var c_coords: Array[Vector2i] = [
		Vector2i(ix * 2, iz * 2),
		Vector2i(ix * 2 + 1, iz * 2),
		Vector2i(ix * 2, iz * 2 + 1),
		Vector2i(ix * 2 + 1, iz * 2 + 1),
	]

	# Check if all in-bounds children are already built
	var all_children_ready: bool = true
	for cc: Vector2i in c_coords:
		var cr: Rect2 = _node_rect_m(child_lvl, cc.x, cc.y)
		if cr.position.x >= _planet_w_m or cr.position.y >= _planet_h_m:
			continue
		var ckey := Vector3i(child_lvl, cc.x, cc.y)
		if not _nodes.has(ckey):
			all_children_ready = false
			_enqueue_node(ckey, cr, cam_pos)

	if all_children_ready:
		for cc: Vector2i in c_coords:
			_select_node(child_lvl, cc.x, cc.y, cam_pos)
		return true

	# Fallback to parent while children stream in (prevents holes!)
	if has_self:
		_active_keys[key] = true
		return true
	_enqueue_node(key, r, cam_pos)
	return false


func _enqueue_node(key: Vector3i, rect: Rect2, cam_pos: Vector3) -> void:
	if _nodes.has(key) or _queued_keys.has(key) or _inflight_keys.has(key):
		return
	_queued_keys[key] = true
	var dist: float = _dist_to_rect_aabb(cam_pos, rect)
	_pending_queue.append({
		"key": key,
		"rect": rect,
		"dist": dist,
	})


func _dispatch_pending_jobs(cam_pos: Vector3) -> void:
	if _pending_queue.is_empty():
		return
	if _inflight_keys.size() >= MAX_INFLIGHT_JOBS:
		return

	# Sort so coarsest levels (for instant whole-planet coverage) and closest nodes build first
	for item: Dictionary in _pending_queue:
		var r: Rect2 = item["rect"]
		var lvl: int = (item["key"] as Vector3i).x
		item["score"] = _dist_to_rect_aabb(cam_pos, r) - float(lvl) * 800.0
	_pending_queue.sort_custom(func(a: Dictionary, b: Dictionary) -> bool:
		return float(a["score"]) < float(b["score"])
	)

	while not _pending_queue.is_empty() and _inflight_keys.size() < MAX_INFLIGHT_JOBS:
		var job: Dictionary = _pending_queue.pop_front()
		var key: Vector3i = job["key"]
		_queued_keys.erase(key)
		if _nodes.has(key) or _inflight_keys.has(key):
			continue
		_inflight_keys[key] = true
		var rect: Rect2 = job["rect"]
		var octaves: int = 4 if key.x <= 2 else (3 if key.x <= 5 else 2)
		var relief_ref: ObserverRelief = _relief
		var tid: int = WorkerThreadPool.add_task(func() -> void:
			_worker_build_mesh(key, rect, octaves, relief_ref)
		)
		_reap_tasks()
		_task_ids.append(tid)


func _worker_build_mesh(key: Vector3i, rect: Rect2, octaves: int, relief_ref: ObserverRelief) -> void:
	var x0: float = rect.position.x
	var z0: float = rect.position.y
	var step_m: float = rect.size.x / float(GRID_RES)

	# Sample (VERTS_SIDE + 2)^2 heights so boundary finite-difference normals match neighbors exactly
	var pad_side: int = VERTS_SIDE + 2
	var pad_h := PackedFloat32Array()
	pad_h.resize(pad_side * pad_side)
	for pz: int in range(pad_side):
		var wz: float = z0 + float(pz - 1) * step_m
		var row_off: int = pz * pad_side
		for px: int in range(pad_side):
			var wx: float = x0 + float(px - 1) * step_m
			pad_h[row_off + px] = relief_ref.height_m(wx, wz, octaves)

	var vert_count: int = VERTS_SIDE * VERTS_SIDE
	var verts := PackedVector3Array()
	verts.resize(vert_count)
	var norms := PackedVector3Array()
	norms.resize(vert_count)
	var cols := PackedColorArray()
	cols.resize(vert_count)
	var uvs := PackedVector2Array()
	uvs.resize(vert_count)
	var uv2s := PackedVector2Array()
	uv2s.resize(vert_count)

	var inv_2step: float = 1.0 / (2.0 * step_m)
	var inv_pw: float = 1.0 / maxf(1.0, _planet_w_m)
	var inv_ph: float = 1.0 / maxf(1.0, _planet_h_m)

	for gz: int in range(VERTS_SIDE):
		var wz: float = z0 + float(gz) * step_m
		var p_row: int = (gz + 1) * pad_side
		var p_row_m: int = gz * pad_side
		var p_row_p: int = (gz + 2) * pad_side
		var v_row: int = gz * VERTS_SIDE
		for gx: int in range(VERTS_SIDE):
			var wx: float = x0 + float(gx) * step_m
			var idx: int = v_row + gx
			var px: int = gx + 1
			var h_m: float = pad_h[p_row + px]

			verts[idx] = Vector3(wx, h_m, wz)
			uvs[idx] = Vector2(wx * inv_pw, wz * inv_ph)

			var dhdx: float = (pad_h[p_row + px + 1] - pad_h[p_row + px - 1]) * inv_2step
			var dhdz: float = (pad_h[p_row_p + px] - pad_h[p_row_m + px]) * inv_2step
			var n := Vector3(-dhdx, 1.0, -dhdz).normalized()
			norms[idx] = n

			var slope: float = clampf(1.0 - n.y, 0.0, 1.0)
			cols[idx] = relief_ref.surface_color(wx, wz, slope, h_m)

			# Compute CDLOD morph delta toward parent (even-grid) height
			var h_coarse: float = h_m
			var odd_x: bool = (gx & 1) == 1
			var odd_z: bool = (gz & 1) == 1
			if odd_x and not odd_z:
				h_coarse = 0.5 * (pad_h[p_row + px - 1] + pad_h[p_row + px + 1])
			elif not odd_x and odd_z:
				h_coarse = 0.5 * (pad_h[p_row_m + px] + pad_h[p_row_p + px])
			elif odd_x and odd_z:
				h_coarse = 0.25 * (
					pad_h[p_row_m + px - 1] + pad_h[p_row_m + px + 1]
					+ pad_h[p_row_p + px - 1] + pad_h[p_row_p + px + 1]
				)
			uv2s[idx] = Vector2(h_coarse - h_m, 0.0)

	var arr: Array = []
	arr.resize(Mesh.ARRAY_MAX)
	arr[Mesh.ARRAY_VERTEX] = verts
	arr[Mesh.ARRAY_NORMAL] = norms
	arr[Mesh.ARRAY_COLOR] = cols
	arr[Mesh.ARRAY_TEX_UV] = uvs
	arr[Mesh.ARRAY_TEX_UV2] = uv2s
	arr[Mesh.ARRAY_INDEX] = _shared_indices

	_completed_mutex.lock()
	_completed_queue.append({"key": key, "arrays": arr})
	_completed_mutex.unlock()


func _evict_old_nodes() -> void:
	var candidates: Array[Dictionary] = []
	for k: Variant in _nodes.keys():
		var key: Vector3i = k as Vector3i
		if _active_keys.has(key) or key.x >= _max_level - 1:
			continue
		var entry: Dictionary = _nodes[key]
		candidates.append({"key": key, "last_used": int(entry["last_used"])})
	candidates.sort_custom(func(a: Dictionary, b: Dictionary) -> bool:
		return int(a["last_used"]) < int(b["last_used"])
	)
	var to_remove: int = _nodes.size() - MAX_CACHED_NODES
	for i: int in range(mini(to_remove, candidates.size())):
		var key: Vector3i = candidates[i]["key"]
		var entry: Dictionary = _nodes[key]
		var mi: MeshInstance3D = entry["mi"] as MeshInstance3D
		if mi != null and is_instance_valid(mi):
			mi.queue_free()
		_nodes.erase(key)


func active_lod_count() -> int:
	return _active_keys.size()


func cached_node_count() -> int:
	return _nodes.size()


func pending_job_count() -> int:
	return _pending_queue.size() + _inflight_keys.size()


func _exit_tree() -> void:
	for tid: int in _task_ids:
		WorkerThreadPool.wait_for_task_completion(tid)
	_task_ids.clear()


## Join finished jobs (instant) so the id list stays short during play.
func _reap_tasks() -> void:
	var live: Array[int] = []
	for t: int in _task_ids:
		if WorkerThreadPool.is_task_completed(t):
			WorkerThreadPool.wait_for_task_completion(t)
		else:
			live.append(t)
	_task_ids = live


## Spill level (m) per lake cell: flood-fill each lake, level = min relief height of
## the land cells on its shore (a basin overflows at its lowest rim).
func _lake_levels(cs: float) -> Dictionary:
	var out: Dictionary = {}
	for lake: Dictionary in _lake_components(cs):
		for c: Vector2i in lake["cells"]:
			out[c] = float(lake["level"])
	return out


func _lake_components(cs: float) -> Array:
	var lakes: Array = []
	var out: Dictionary = {}
	var seen: Dictionary = {}
	for y0: int in range(_field.world_h):
		for x0: int in range(_field.world_w):
			var k0 := Vector2i(x0, y0)
			if seen.has(k0) or not _field.is_lake_cell(x0, y0):
				continue
			var comp: Array[Vector2i] = []
			var stack: Array[Vector2i] = [k0]
			seen[k0] = true
			var rim: float = INF
			while not stack.is_empty():
				var c: Vector2i = stack.pop_back()
				comp.append(c)
				for d: Vector2i in [Vector2i(1, 0), Vector2i(-1, 0), Vector2i(0, 1), Vector2i(0, -1)]:
					var n: Vector2i = c + d
					if n.x < 0 or n.y < 0 or n.x >= _field.world_w or n.y >= _field.world_h:
						continue
					if _field.is_lake_cell(n.x, n.y):
						if not seen.has(n):
							seen[n] = true
							stack.append(n)
					elif _field._cell_water(n.x, n.y) < 0.5:
						rim = minf(rim, _relief.height_m((float(n.x) + 0.5) * cs, (float(n.y) + 0.5) * cs, 1))
			if rim == INF:
				continue
			var bb := Rect2i(comp[0], Vector2i.ONE)
			for c: Vector2i in comp:
				bb = bb.expand(c).expand(c + Vector2i.ONE)
			lakes.append({"cells": comp, "level": rim, "bbox": bb})
	return lakes
