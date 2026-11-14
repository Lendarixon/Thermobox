class_name VoxelWorldManager
extends Node3D

signal voxel_harvested(cid: int, wpos: Vector3i, moles: float)
signal chemistry_event(message: String, exothermic: bool)

const STREAM_RADIUS: int = 2 # 5x5 active voxel chunks (80m x 80m near-field around player)
const MAX_MESH_UPLOADS_PER_FRAME: int = 2

var player: PlayerBody3D = PlayerBody3D.new()
var overworld_data: Dictionary = {}
var chunk_nodes: Dictionary = {} # Vector2i (16m voxel chunk) -> VoxelChunk

var world_w: int = 16
var world_h: int = 16
var last_mesh_build_ms: float = 0.0

var _chunks_root := Node3D.new()
var _debris_root := Node3D.new()
var _world_env := WorldEnvironment.new()
var _sky_mat := ProceduralSkyMaterial.new()
var _sun := DirectionalLight3D.new()
var _terrain_field := TerrainField.new()
var _far_field := FarFieldTerrain.new()

var _sim_chunk_cache: Dictionary = {} # Vector2i (1000m sim cell) -> Dictionary
var _voxel_edits: Dictionary = {} # Vector2i (16m voxel chunk) -> Dictionary
var _pending_requests: Dictionary = {} # Vector2i (1000m sim cell) -> bool
var _compounds_requested: bool = false

var _mesh_mutex := Mutex.new()
## WorkerThreadPool task ids: joined on exit (exit segfault).
var _task_ids: Array[int] = []
var _mesh_completed: Array[Dictionary] = []
var _mesh_inflight: Dictionary = {} # Vector2i -> int (generation)
var _cid_meta_cache: Dictionary = {}
var _cid_meta_dirty: bool = true

var _debris_list: Array[Dictionary] = []
var _flash_lights: Array[Dictionary] = []
var _anim_t: float = 0.0
var _time_of_day: int = 0
var _center_voxel_chunk := Vector2i(-999999, -999999)


func _ready() -> void:
	_setup_atmosphere()
	add_child(_far_field)
	add_child(_chunks_root)
	add_child(_debris_root)
	player.bind_world(self)
	player.voxel_chunk_crossed.connect(_on_player_voxel_chunk_crossed)
	add_child(player)


func get_terrain_field() -> TerrainField:
	return _terrain_field


func get_cid_meta_snapshot() -> Dictionary:
	if _cid_meta_dirty or _cid_meta_cache.is_empty():
		_cid_meta_cache.clear()
		for cid: int in VoxelCatalog.all_cids():
			var formula_s: String = VoxelCatalog.formula(cid)
			var is_org: float = 1.0 if (formula_s.contains("C") and formula_s.contains("H")) else 0.0
			var luster: float = clampf(VoxelCatalog.prop(cid, "luster", 0.25), 0.0, 1.0)
			_cid_meta_cache[cid] = {
				"base_col": VoxelCatalog.base_color(cid),
				"hard": clampf(VoxelCatalog.prop(cid, "hardness", 0.4), 0.0, 1.0),
				"luster": luster,
				"org": is_org,
				"melt_k": VoxelCatalog.melt_point_K(cid),
				"boil_k": VoxelCatalog.boil_point_K(cid),
			}
		_cid_meta_dirty = false
	return _cid_meta_cache


func _setup_sky_and_sun() -> void:
	_setup_atmosphere()


func _setup_atmosphere() -> void:
	_sky_mat.sky_top_color = Color("#124178")
	_sky_mat.sky_horizon_color = Color("#a8dcf2")
	_sky_mat.sky_curve = 0.14
	_sky_mat.ground_bottom_color = Color("#182230")
	_sky_mat.ground_horizon_color = Color("#4d6982")
	_sky_mat.sun_angle_max = 28.0
	_sky_mat.sun_curve = 0.08

	var sky := Sky.new()
	sky.sky_material = _sky_mat

	var env := Environment.new()
	env.background_mode = Environment.BG_SKY
	env.sky = sky
	env.ambient_light_source = Environment.AMBIENT_SOURCE_SKY
	env.ambient_light_sky_contribution = 0.64
	env.fog_enabled = true
	env.fog_light_color = Color("#9fd0eb")
	env.fog_density = 0.00042
	env.fog_sky_affect = 0.28
	env.glow_enabled = true
	env.glow_intensity = 0.45
	env.glow_strength = 0.72
	env.glow_bloom = 0.18
	env.glow_hdr_threshold = 0.92
	_world_env.environment = env
	if _world_env.get_parent() == null:
		add_child(_world_env)

	_sun.light_color = Color("#fff4dc")
	_sun.light_energy = 1.12
	_sun.shadow_enabled = true
	_sun.shadow_bias = 0.03
	_sun.rotation_degrees = Vector3(-50.0, -34.0, 0.0)
	if _sun.get_parent() == null:
		add_child(_sun)


func cycle_day_night() -> String:
	_time_of_day = (_time_of_day + 1) % 3
	if _time_of_day == 0:
		_sun.rotation_degrees = Vector3(-50.0, -34.0, 0.0)
		_sun.light_energy = 1.12
		_sun.light_color = Color("#fff4dc")
		_sky_mat.sky_top_color = Color("#124178")
		_sky_mat.sky_horizon_color = Color("#a8dcf2")
		_world_env.environment.fog_light_color = Color("#9fd0eb")
		_world_env.environment.ambient_light_sky_contribution = 0.64
		return "День (300 K)"
	elif _time_of_day == 1:
		_sun.rotation_degrees = Vector3(-16.0, -68.0, 0.0)
		_sun.light_energy = 0.96
		_sun.light_color = Color("#ffb878")
		_sky_mat.sky_top_color = Color("#241f4e")
		_sky_mat.sky_horizon_color = Color("#e07c5c")
		_world_env.environment.fog_light_color = Color("#c87260")
		_world_env.environment.ambient_light_sky_contribution = 0.44
		return "Закат (Огни видны)"
	else:
		_sun.rotation_degrees = Vector3(25.0, -40.0, 0.0)
		_sun.light_energy = 0.18
		_sun.light_color = Color("#7494c7")
		_sky_mat.sky_top_color = Color("#050914")
		_sky_mat.sky_horizon_color = Color("#142238")
		_world_env.environment.fog_light_color = Color("#101b2c")
		_world_env.environment.ambient_light_sky_contribution = 0.24
		return "Ночь (Факелы и Реакции)"


func _process(delta: float) -> void:
	_anim_t += delta
	for cc_v: Variant in chunk_nodes.keys():
		var ch_v: Variant = chunk_nodes[cc_v]
		if is_instance_valid(ch_v) and ch_v is VoxelChunk:
			(ch_v as VoxelChunk).update_actor_animations(delta, _anim_t)

	# Decay physics debris fragments cleanly
	var i: int = _debris_list.size() - 1
	while i >= 0:
		var item: Dictionary = _debris_list[i]
		item["ttl"] = float(item["ttl"]) - delta
		var rb_v: Variant = item.get("node", null)
		if float(item["ttl"]) <= 0.0 or not is_instance_valid(rb_v):
			if is_instance_valid(rb_v):
				(rb_v as Node).queue_free()
			_debris_list.remove_at(i)
		i -= 1

	# Decay flash lights from exothermic reactions
	var fi: int = _flash_lights.size() - 1
	while fi >= 0:
		var f: Dictionary = _flash_lights[fi]
		f["ttl"] = float(f["ttl"]) - delta
		var l_v: Variant = f.get("node", null)
		if float(f["ttl"]) <= 0.0 or not is_instance_valid(l_v):
			if is_instance_valid(l_v):
				(l_v as Node).queue_free()
			_flash_lights.remove_at(fi)
		else:
			(l_v as OmniLight3D).light_energy = maxf(0.0, float(f["ttl"]) * 10.0)
		fi -= 1

	# Upload at most MAX_MESH_UPLOADS_PER_FRAME finished worker-thread meshes per frame
	var uploads: int = 0
	while uploads < MAX_MESH_UPLOADS_PER_FRAME:
		var job: Dictionary = {}
		_mesh_mutex.lock()
		if not _mesh_completed.is_empty():
			job = _mesh_completed.pop_front()
		_mesh_mutex.unlock()
		if job.is_empty():
			break
		var cc: Vector2i = job["chunk_coord"] as Vector2i
		var ch: VoxelChunk = get_chunk_node(cc)
		if ch != null:
			ch.apply_mesh_job_result(job)
			last_mesh_build_ms = float(job.get("build_ms", 0.0))
		uploads += 1


func get_chunk_node(cc: Vector2i) -> VoxelChunk:
	var ch_v: Variant = chunk_nodes.get(cc, null)
	if ch_v is VoxelChunk and is_instance_valid(ch_v):
		return ch_v as VoxelChunk
	return null


func world_pos_to_voxel(pos_m: Vector3) -> Vector3i:
	return Vector3i(
		floori(pos_m.x / VoxelChunk.VOXEL_SIZE),
		floori(pos_m.y / VoxelChunk.VOXEL_SIZE),
		floori(pos_m.z / VoxelChunk.VOXEL_SIZE)
	)


func voxel_to_world_center(wpos: Vector3i) -> Vector3:
	return (Vector3(wpos) + Vector3(0.5, 0.5, 0.5)) * VoxelChunk.VOXEL_SIZE


func world_to_chunk_and_local(wpos: Vector3i) -> Array:
	var cx: int = floori(float(wpos.x) / float(VoxelChunk.CHUNK_W))
	var cz: int = floori(float(wpos.z) / float(VoxelChunk.CHUNK_D))
	var lx: int = posmod(wpos.x, VoxelChunk.CHUNK_W)
	var lz: int = posmod(wpos.z, VoxelChunk.CHUNK_D)
	return [Vector2i(cx, cz), Vector3i(lx, wpos.y, lz)]


func get_cid_at_world(wpos: Vector3i) -> int:
	if wpos.y < 0 or wpos.y >= VoxelChunk.CHUNK_H:
		return VoxelCatalog.AIR_CID
	var pair: Array = world_to_chunk_and_local(wpos)
	var cc: Vector2i = pair[0] as Vector2i
	var loc: Vector3i = pair[1] as Vector3i
	var ch: VoxelChunk = get_chunk_node(cc)
	if ch == null:
		return VoxelCatalog.AIR_CID
	return ch.get_cid(loc.x, loc.y, loc.z)


func get_temp_at_world(wpos: Vector3i) -> float:
	if wpos.y < 0 or wpos.y >= VoxelChunk.CHUNK_H:
		return 290.0
	var pair: Array = world_to_chunk_and_local(wpos)
	var cc: Vector2i = pair[0] as Vector2i
	var loc: Vector3i = pair[1] as Vector3i
	var ch: VoxelChunk = get_chunk_node(cc)
	if ch == null:
		return 290.0
	return ch.get_temp(loc.x, loc.y, loc.z)


func get_surface_height_m_at_world(wx_m: float, wz_m: float) -> float:
	var vx: int = floori(wx_m / VoxelChunk.VOXEL_SIZE)
	var vz: int = floori(wz_m / VoxelChunk.VOXEL_SIZE)
	var pair: Array = world_to_chunk_and_local(Vector3i(vx, 0, vz))
	var cc: Vector2i = pair[0] as Vector2i
	var loc: Vector3i = pair[1] as Vector3i
	var ch: VoxelChunk = get_chunk_node(cc)
	if ch == null:
		return _terrain_field.height_m(wx_m, wz_m, 4)
	return ch.surface_height_m(loc.x, loc.z)


func _edit_key(loc: Vector3i) -> String:
	return "%d,%d,%d" % [loc.x, loc.y, loc.z]


func _record_edit(cc: Vector2i, loc: Vector3i, cid: int, temp_k: float, sdf_val: float = 999.0) -> void:
	var edits: Dictionary = _voxel_edits.get(cc, {}) as Dictionary
	var entry: Dictionary = {"cid": cid, "temp_k": temp_k}
	if sdf_val < 900.0:
		entry["sdf"] = sdf_val
	edits[_edit_key(loc)] = entry
	_voxel_edits[cc] = edits


func _record_temp_edit_if_modified(cc: Vector2i, loc: Vector3i, cid: int, temp_k: float, ambient_k: float, sdf_val: float = 999.0) -> void:
	var ek: String = _edit_key(loc)
	var edits: Dictionary = _voxel_edits.get(cc, {}) as Dictionary
	if edits.has(ek) or absf(temp_k - ambient_k) > 2.0:
		var entry: Dictionary = {"cid": cid, "temp_k": temp_k}
		if sdf_val < 900.0:
			entry["sdf"] = sdf_val
		elif edits.has(ek):
			var prev_v: Variant = edits[ek]
			if prev_v is Dictionary and (prev_v as Dictionary).has("sdf"):
				entry["sdf"] = float((prev_v as Dictionary)["sdf"])
		edits[ek] = entry
		_voxel_edits[cc] = edits


func _mark_seam_neighbors_dirty(cc: Vector2i, sx: int, sz: int, touched: Dictionary) -> void:
	touched[cc] = true
	if sx <= 1:
		touched[Vector2i(cc.x - 1, cc.y)] = true
	if sz <= 1:
		touched[Vector2i(cc.x, cc.y - 1)] = true
	if sx <= 1 and sz <= 1:
		touched[Vector2i(cc.x - 1, cc.y - 1)] = true
	if sx >= VoxelChunk.CHUNK_W - 1:
		touched[Vector2i(cc.x + 1, cc.y)] = true
	if sz >= VoxelChunk.CHUNK_D - 1:
		touched[Vector2i(cc.x, cc.y + 1)] = true
	if sx >= VoxelChunk.CHUNK_W - 1 and sz >= VoxelChunk.CHUNK_D - 1:
		touched[Vector2i(cc.x + 1, cc.y + 1)] = true


func _sync_border_sdf_sample(cc: Vector2i, lx: int, y: int, lz: int, sdf_val: float, cid: int, temp_k: float, record_edit_flag: bool, touched: Dictionary) -> void:
	_mark_seam_neighbors_dirty(cc, lx, lz, touched)
	if lx == 0:
		var n_cc := Vector2i(cc.x - 1, cc.y)
		var n_loc := Vector3i(VoxelChunk.CHUNK_W, y, lz)
		var n_ch: VoxelChunk = get_chunk_node(n_cc)
		if n_ch != null:
			n_ch.set_sdf(n_loc.x, n_loc.y, n_loc.z, sdf_val, cid, temp_k)
		if record_edit_flag:
			_record_edit(n_cc, n_loc, cid, temp_k, sdf_val)
	if lz == 0:
		var n_cc := Vector2i(cc.x, cc.y - 1)
		var n_loc := Vector3i(lx, y, VoxelChunk.CHUNK_D)
		var n_ch: VoxelChunk = get_chunk_node(n_cc)
		if n_ch != null:
			n_ch.set_sdf(n_loc.x, n_loc.y, n_loc.z, sdf_val, cid, temp_k)
		if record_edit_flag:
			_record_edit(n_cc, n_loc, cid, temp_k, sdf_val)
	if lx == 0 and lz == 0:
		var n_cc := Vector2i(cc.x - 1, cc.y - 1)
		var n_loc := Vector3i(VoxelChunk.CHUNK_W, y, VoxelChunk.CHUNK_D)
		var n_ch: VoxelChunk = get_chunk_node(n_cc)
		if n_ch != null:
			n_ch.set_sdf(n_loc.x, n_loc.y, n_loc.z, sdf_val, cid, temp_k)
		if record_edit_flag:
			_record_edit(n_cc, n_loc, cid, temp_k, sdf_val)


func _enqueue_mesh_job(cc: Vector2i) -> void:
	var ch: VoxelChunk = get_chunk_node(cc)
	if ch == null:
		return
	ch.dirty_mesh = false
	var cid_meta: Dictionary = get_cid_meta_snapshot()
	var snap: Dictionary = ch.make_mesh_snap(cid_meta)
	var gen: int = int(snap["generation"])
	_mesh_inflight[cc] = gen
	var mutex: Mutex = _mesh_mutex
	var completed: Array[Dictionary] = _mesh_completed
	var tid: int = WorkerThreadPool.add_task(func() -> void:
		var res: Dictionary = MeshJob.build_mesh_arrays(snap)
		mutex.lock()
		completed.append(res)
		mutex.unlock()
	)
	_reap_tasks()
	_task_ids.append(tid)


func _rebuild_touched_chunks(touched: Dictionary) -> void:
	for cc_v: Variant in touched.keys():
		var cc: Vector2i = cc_v as Vector2i
		if get_chunk_node(cc) != null:
			_enqueue_mesh_job(cc)


func _write_world_sdf_sample(
	wx: int,
	sy: int,
	wz: int,
	new_sdf: float,
	solid_cid: int,
	temp_k: float,
	record_edit_flag: bool,
	touched: Dictionary
) -> bool:
	if sy < 1 or sy >= VoxelChunk.CHUNK_H - 1:
		return false
	var pair: Array = world_to_chunk_and_local(Vector3i(wx, sy, wz))
	var cc: Vector2i = pair[0] as Vector2i
	var loc: Vector3i = pair[1] as Vector3i
	var ch: VoxelChunk = get_chunk_node(cc)
	if ch == null:
		return false

	var use_temp: float = temp_k if temp_k >= 0.0 else ch.ambient_temp_k
	ch.set_sdf(loc.x, loc.y, loc.z, new_sdf, solid_cid, use_temp)
	var final_cid: int = ch.get_cid(loc.x, loc.y, loc.z)
	var final_temp: float = ch.get_temp(loc.x, loc.y, loc.z)
	var final_sdf: float = ch.get_sdf(loc.x, loc.y, loc.z)

	if record_edit_flag:
		_record_edit(cc, loc, final_cid, final_temp, final_sdf)
	_sync_border_sdf_sample(cc, loc.x, loc.y, loc.z, final_sdf, final_cid, final_temp, record_edit_flag, touched)
	return true


func _set_voxel_internal(wpos: Vector3i, cid: int, temp_k: float, rebuild: bool, touched_out: Dictionary = {}) -> bool:
	if wpos.y < 1 or wpos.y >= VoxelChunk.CHUNK_H:
		return false
	var pair: Array = world_to_chunk_and_local(wpos)
	var cc: Vector2i = pair[0] as Vector2i
	var loc: Vector3i = pair[1] as Vector3i
	var ch: VoxelChunk = get_chunk_node(cc)
	if ch == null:
		return false

	var use_temp: float = temp_k if temp_k >= 0.0 else ch.ambient_temp_k
	ch.set_cid(loc.x, loc.y, loc.z, cid, use_temp)
	var new_sdf: float = ch.get_sdf(loc.x, loc.y, loc.z)
	_record_edit(cc, loc, cid, use_temp, new_sdf)

	var local_touched: Dictionary = touched_out
	_sync_border_sdf_sample(cc, loc.x, loc.y, loc.z, new_sdf, cid, use_temp, true, local_touched)
	if rebuild:
		_rebuild_touched_chunks(local_touched)
	return true


func _get_player_world_pos() -> Vector3:
	if player == null or not is_instance_valid(player):
		return Vector3.ZERO
	if player.is_inside_tree():
		return player.global_position
	return player.position


func _set_player_world_pos(pos: Vector3) -> void:
	if player == null or not is_instance_valid(player):
		return
	if player.is_inside_tree():
		player.global_position = pos
	else:
		player.position = pos


func _is_point_in_player_capsule(wx: int, sy: int, wz: int) -> bool:
	if player == null or not is_instance_valid(player):
		return false
	var p_pos: Vector3 = _get_player_world_pos()
	var p_min: Vector3i = world_pos_to_voxel(p_pos + Vector3(-0.28, 0.06, -0.28))
	var p_max: Vector3i = world_pos_to_voxel(p_pos + Vector3(0.28, 1.58, 0.28))
	return (
		wx >= p_min.x and wx <= p_max.x
		and sy >= p_min.y and sy <= p_max.y
		and wz >= p_min.z and wz <= p_max.z
	)


func sculpt_sphere_at_world(
	center_m: Vector3,
	radius_m: float,
	mode: String,
	cid: int = -1,
	temp_k: float = -1.0,
	flatten_normal: Vector3 = Vector3.UP
) -> Dictionary:
	var r_m: float = clampf(radius_m, 0.25, 6.0)
	var vs: float = VoxelChunk.VOXEL_SIZE
	var min_sx: int = floori((center_m.x - r_m) / vs)
	var max_sx: int = ceili((center_m.x + r_m) / vs)
	var min_sy: int = clampi(floori((center_m.y - r_m) / vs), 1, VoxelChunk.CHUNK_H - 2)
	var max_sy: int = clampi(ceili((center_m.y + r_m) / vs), 1, VoxelChunk.CHUNK_H - 2)
	var min_sz: int = floori((center_m.z - r_m) / vs)
	var max_sz: int = ceili((center_m.z + r_m) / vs)

	var touched_chunks: Dictionary = {}

	if mode == "dig":
		var cid_counts: Dictionary = {}
		var carved_count: int = 0
		var fallback_cid: int = VoxelCatalog.AIR_CID
		var fallback_temp: float = 290.0
		var best_dist: float = 1e9

		for sy: int in range(min_sy, max_sy + 1):
			for wz: int in range(min_sz, max_sz + 1):
				for wx: int in range(min_sx, max_sx + 1):
					var p_m := Vector3(float(wx), float(sy), float(wz)) * vs
					var dist: float = p_m.distance_to(center_m)
					if dist >= r_m:
						continue
					var wp := Vector3i(wx, sy, wz)
					var pair: Array = world_to_chunk_and_local(wp)
					var cc: Vector2i = pair[0] as Vector2i
					var loc: Vector3i = pair[1] as Vector3i
					var ch: VoxelChunk = get_chunk_node(cc)
					if ch == null:
						continue

					var cur_sdf: float = ch.get_sdf(loc.x, loc.y, loc.z)
					var cur_cid: int = ch.get_cid(loc.x, loc.y, loc.z)
					var cur_temp: float = ch.get_temp(loc.x, loc.y, loc.z)
					var is_solid: bool = (cur_cid != VoxelCatalog.AIR_CID) and (not VoxelCatalog.is_liquid_at(cur_cid, cur_temp))

					if is_solid and dist < best_dist:
						best_dist = dist
						fallback_cid = cur_cid
						fallback_temp = cur_temp

					var falloff: float = clampf(1.0 - dist / r_m, 0.0, 1.0)
					var new_sdf: float = clampf(cur_sdf - falloff * 1.65, -2.5, 2.5)
					if new_sdf <= 0.0 and (cur_sdf > 0.0 or is_solid):
						if is_solid:
							cid_counts[cur_cid] = int(cid_counts.get(cur_cid, 0)) + 1
							carved_count += 1
					elif is_solid and cur_sdf > 0.0:
						cid_counts[cur_cid] = int(cid_counts.get(cur_cid, 0)) + 1

					_write_world_sdf_sample(wx, sy, wz, new_sdf, -1, cur_temp, true, touched_chunks)

		_rebuild_touched_chunks(touched_chunks)

		var hit_cid: int = fallback_cid
		var best_cnt: int = -1
		for kv: Variant in cid_counts.keys():
			var cnt: int = int(cid_counts[kv])
			if cnt > best_cnt:
				best_cnt = cnt
				hit_cid = int(kv)

		if hit_cid == VoxelCatalog.AIR_CID or not VoxelCatalog.has_cid(hit_cid):
			return {"ok": false, "cid": VoxelCatalog.AIR_CID, "moles": 0.0}

		var moles: float = clampf(float(maxi(1, carved_count)) * 0.25, 0.25, 4.0)
		var deb_col: Color = VoxelCatalog.thermal_color(VoxelCatalog.base_color(hit_cid), fallback_temp)
		_spawn_debris(center_m, deb_col, clampi(3 + carved_count / 2, 4, 8))
		var center_wpos: Vector3i = world_pos_to_voxel(center_m)
		voxel_harvested.emit(hit_cid, center_wpos, moles)
		return {"ok": true, "cid": hit_cid, "moles": moles, "carved": carved_count}

	elif mode == "build":
		if cid == VoxelCatalog.AIR_CID or not VoxelCatalog.has_cid(cid):
			return {"ok": false, "error": "invalid_cid"}

		var built_count: int = 0
		for sy: int in range(min_sy, max_sy + 1):
			for wz: int in range(min_sz, max_sz + 1):
				for wx: int in range(min_sx, max_sx + 1):
					var p_m := Vector3(float(wx), float(sy), float(wz)) * vs
					var dist: float = p_m.distance_to(center_m)
					if dist >= r_m:
						continue
					var wp := Vector3i(wx, sy, wz)
					var pair: Array = world_to_chunk_and_local(wp)
					var cc: Vector2i = pair[0] as Vector2i
					var loc: Vector3i = pair[1] as Vector3i
					var ch: VoxelChunk = get_chunk_node(cc)
					if ch == null:
						continue

					var use_temp: float = temp_k if temp_k >= 0.0 else ch.ambient_temp_k
					var is_liq: bool = VoxelCatalog.is_liquid_at(cid, use_temp)
					if not is_liq and _is_point_in_player_capsule(wx, sy, wz):
						continue

					var cur_sdf: float = ch.get_sdf(loc.x, loc.y, loc.z)
					var cur_cid: int = ch.get_cid(loc.x, loc.y, loc.z)
					var falloff: float = clampf(1.0 - dist / r_m, 0.0, 1.0)

					if is_liq:
						if cur_sdf <= 0.0:
							ch.set_cid(loc.x, loc.y, loc.z, cid, use_temp)
							_record_edit(cc, loc, cid, use_temp, ch.get_sdf(loc.x, loc.y, loc.z))
							_sync_border_sdf_sample(cc, loc.x, loc.y, loc.z, ch.get_sdf(loc.x, loc.y, loc.z), cid, use_temp, true, touched_chunks)
							built_count += 1
					else:
						var brush_sdf: float = falloff * 1.95 - 0.30
						var new_sdf: float = clampf(maxf(cur_sdf + falloff * 1.25, brush_sdf), -2.5, 2.5)
						var apply_cid: int = cid if (cur_cid == VoxelCatalog.AIR_CID or VoxelCatalog.is_liquid_at(cur_cid, ch.get_temp(loc.x, loc.y, loc.z)) or falloff > 0.45) else cur_cid
						_write_world_sdf_sample(wx, sy, wz, new_sdf, apply_cid, use_temp, true, touched_chunks)
						if new_sdf > 0.0:
							built_count += 1

		_rebuild_touched_chunks(touched_chunks)
		return {"ok": built_count > 0, "cid": cid, "built": built_count}

	elif mode == "flatten":
		# Strictly volume-conserving flatten: carve solid voxels above plane and deposit exact same count below plane
		var n: Vector3 = flatten_normal.normalized() if flatten_normal.length_squared() > 1e-6 else Vector3.UP
		var high_pts: Array[Dictionary] = []
		var low_pts: Array[Vector3i] = []
		for sy: int in range(min_sy, max_sy + 1):
			for wz: int in range(min_sz, max_sz + 1):
				for wx: int in range(min_sx, max_sx + 1):
					var p_m := Vector3(float(wx), float(sy), float(wz)) * vs
					if p_m.distance_to(center_m) >= r_m:
						continue
					var wp := Vector3i(wx, sy, wz)
					var pair: Array = world_to_chunk_and_local(wp)
					var ch: VoxelChunk = get_chunk_node(pair[0] as Vector2i)
					if ch == null:
						continue
					var loc: Vector3i = pair[1] as Vector3i
					var cur_sdf: float = ch.get_sdf(loc.x, loc.y, loc.z)
					var cur_cid: int = ch.get_cid(loc.x, loc.y, loc.z)
					var cur_t: float = ch.get_temp(loc.x, loc.y, loc.z)
					var signed_plane_dist: float = (p_m - center_m).dot(n)
					if signed_plane_dist > vs * 0.25 and cur_sdf > 0.0 and cur_cid != VoxelCatalog.AIR_CID and not VoxelCatalog.is_liquid_at(cur_cid, cur_t):
						high_pts.append({"wp": wp, "cid": cur_cid, "temp": cur_t, "dist": signed_plane_dist})
					elif signed_plane_dist < -vs * 0.25 and cur_sdf <= 0.0 and not _is_point_in_player_capsule(wx, sy, wz):
						low_pts.append(wp)

		high_pts.sort_custom(func(a: Dictionary, b: Dictionary) -> bool: return float(a["dist"]) > float(b["dist"]))
		var transfer_n: int = mini(high_pts.size(), low_pts.size())
		for i: int in range(transfer_n):
			var src: Dictionary = high_pts[i]
			var swp: Vector3i = src["wp"] as Vector3i
			var dwp: Vector3i = low_pts[i]
			_write_world_sdf_sample(swp.x, swp.y, swp.z, -1.0, VoxelCatalog.AIR_CID, float(src["temp"]), true, touched_chunks)
			_write_world_sdf_sample(dwp.x, dwp.y, dwp.z, 1.0, int(src["cid"]), float(src["temp"]), true, touched_chunks)

		if transfer_n > 0:
			_rebuild_touched_chunks(touched_chunks)
		return {"ok": true, "cid": cid, "modified": transfer_n * 2, "net_volume": 0}

	return {"ok": false, "error": "unknown_mode"}


func break_voxel_at_world(wpos: Vector3i) -> int:
	if wpos.y <= 0 or wpos.y >= VoxelChunk.CHUNK_H:
		return VoxelCatalog.AIR_CID
	var old_cid: int = get_cid_at_world(wpos)
	if old_cid == VoxelCatalog.AIR_CID:
		return VoxelCatalog.AIR_CID
	var old_temp: float = get_temp_at_world(wpos)
	if VoxelCatalog.is_liquid_at(old_cid, old_temp):
		return VoxelCatalog.AIR_CID

	var col: Color = VoxelCatalog.thermal_color(VoxelCatalog.base_color(old_cid), old_temp)
	var center_m: Vector3 = voxel_to_world_center(wpos)
	_spawn_debris(center_m, col, 5)

	var touched: Dictionary = {}
	var r_m: float = 0.72
	var vs: float = VoxelChunk.VOXEL_SIZE
	var min_sx: int = floori((center_m.x - r_m) / vs)
	var max_sx: int = ceili((center_m.x + r_m) / vs)
	var min_sy: int = clampi(floori((center_m.y - r_m) / vs), 1, VoxelChunk.CHUNK_H - 2)
	var max_sy: int = clampi(ceili((center_m.y + r_m) / vs), 1, VoxelChunk.CHUNK_H - 2)
	var min_sz: int = floori((center_m.z - r_m) / vs)
	var max_sz: int = ceili((center_m.z + r_m) / vs)

	for sy: int in range(min_sy, max_sy + 1):
		for wz: int in range(min_sz, max_sz + 1):
			for wx: int in range(min_sx, max_sx + 1):
				var p_m := Vector3(float(wx), float(sy), float(wz)) * vs
				var dist: float = p_m.distance_to(center_m)
				if dist >= r_m:
					continue
				var pair: Array = world_to_chunk_and_local(Vector3i(wx, sy, wz))
				var ch: VoxelChunk = get_chunk_node(pair[0] as Vector2i)
				if ch == null:
					continue
				var loc: Vector3i = pair[1] as Vector3i
				var cur_sdf: float = ch.get_sdf(loc.x, loc.y, loc.z)
				var falloff: float = clampf(1.0 - dist / r_m, 0.0, 1.0)
				var new_sdf: float = clampf(cur_sdf - falloff * 1.35, -2.5, 2.5)
				_write_world_sdf_sample(wx, sy, wz, new_sdf, -1, ch.get_temp(loc.x, loc.y, loc.z), true, touched)

	# Guarantee target voxel itself becomes AIR_CID with negative SDF
	if not _set_voxel_internal(wpos, VoxelCatalog.AIR_CID, old_temp, false, touched):
		return VoxelCatalog.AIR_CID

	_rebuild_touched_chunks(touched)
	voxel_harvested.emit(old_cid, wpos, 1.0)
	return old_cid


func place_cid_at_world(wpos: Vector3i, cid: int, temp_k: float = -1.0) -> bool:
	if wpos.y < 1 or wpos.y >= VoxelChunk.CHUNK_H:
		return false
	if cid == VoxelCatalog.AIR_CID:
		return false

	var pair: Array = world_to_chunk_and_local(wpos)
	var cc: Vector2i = pair[0] as Vector2i
	var ch: VoxelChunk = get_chunk_node(cc)
	if ch == null:
		return false

	var use_temp: float = temp_k if temp_k >= 0.0 else ch.ambient_temp_k
	var is_liq: bool = VoxelCatalog.is_liquid_at(cid, use_temp)
	if not is_liq:
		if _is_point_in_player_capsule(wpos.x, wpos.y, wpos.z):
			return false

	var touched: Dictionary = {}
	if not is_liq:
		var center_m: Vector3 = voxel_to_world_center(wpos)
		var r_m: float = 0.72
		var vs: float = VoxelChunk.VOXEL_SIZE
		var min_sx: int = floori((center_m.x - r_m) / vs)
		var max_sx: int = ceili((center_m.x + r_m) / vs)
		var min_sy: int = clampi(floori((center_m.y - r_m) / vs), 1, VoxelChunk.CHUNK_H - 2)
		var max_sy: int = clampi(ceili((center_m.y + r_m) / vs), 1, VoxelChunk.CHUNK_H - 2)
		var min_sz: int = floori((center_m.z - r_m) / vs)
		var max_sz: int = ceili((center_m.z + r_m) / vs)

		for sy: int in range(min_sy, max_sy + 1):
			for wz: int in range(min_sz, max_sz + 1):
				for wx: int in range(min_sx, max_sx + 1):
					if wx == wpos.x and sy == wpos.y and wz == wpos.z:
						continue
					if _is_point_in_player_capsule(wx, sy, wz):
						continue
					var p_m := Vector3(float(wx), float(sy), float(wz)) * vs
					var dist: float = p_m.distance_to(center_m)
					if dist >= r_m:
						continue
					var n_pair: Array = world_to_chunk_and_local(Vector3i(wx, sy, wz))
					var n_ch: VoxelChunk = get_chunk_node(n_pair[0] as Vector2i)
					if n_ch == null:
						continue
					var n_loc: Vector3i = n_pair[1] as Vector3i
					var cur_sdf: float = n_ch.get_sdf(n_loc.x, n_loc.y, n_loc.z)
					var cur_cid: int = n_ch.get_cid(n_loc.x, n_loc.y, n_loc.z)
					var falloff: float = clampf(1.0 - dist / r_m, 0.0, 1.0)
					var swell_sdf: float = clampf(maxf(cur_sdf + falloff * 0.75, falloff * 1.15 - 0.10), -2.5, 2.5)
					var fill_cid: int = cid if (cur_cid == VoxelCatalog.AIR_CID or VoxelCatalog.is_liquid_at(cur_cid, n_ch.get_temp(n_loc.x, n_loc.y, n_loc.z))) else cur_cid
					_write_world_sdf_sample(wx, sy, wz, swell_sdf, fill_cid, use_temp, true, touched)

	if not _set_voxel_internal(wpos, cid, use_temp, false, touched):
		return false

	_rebuild_touched_chunks(touched)
	return true


func trigger_voxel_reaction_at(wpos: Vector3i, bridge: BridgeClient) -> void:
	var cid_a: int = get_cid_at_world(wpos)
	if cid_a == VoxelCatalog.AIR_CID:
		chemistry_event.emit("Наведите прицел на воксель для запуска реакции.", false)
		return

	var cid_b: int = -1
	var partner_pos := Vector3i(-999999, -999999, -999999)
	var dirs: Array[Vector3i] = [
		Vector3i(1, 0, 0), Vector3i(-1, 0, 0),
		Vector3i(0, 0, 1), Vector3i(0, 0, -1),
		Vector3i(0, 1, 0), Vector3i(0, -1, 0),
	]
	for d: Vector3i in dirs:
		var np: Vector3i = wpos + d
		if np.y < 1 or np.y >= VoxelChunk.CHUNK_H:
			continue
		var nb: int = get_cid_at_world(np)
		if nb != VoxelCatalog.AIR_CID and nb != cid_a:
			cid_b = nb
			partner_pos = np
			break

	var temp_k: float = get_temp_at_world(wpos)
	if bridge == null or not bridge.is_bridge_ready():
		chemistry_event.emit("Мост Python Sim не подключён — реакция отменена.", false)
		return

	var sim_cc: Vector2i = _terrain_field.sim_cell_clamped(voxel_to_world_center(wpos))
	var req_pos: Vector3i = wpos
	var req_partner: Vector3i = partner_pos
	var req_cid_a: int = cid_a
	var req_cid_b: int = cid_b
	var req_temp_k: float = temp_k

	var is_creative: bool = false
	if player != null and is_instance_valid(player):
		is_creative = player.creative_mode

	bridge.request(
		"voxel_react",
		{
			"cx": sim_cc.x,
			"cy": sim_cc.y,
			"cid_a": req_cid_a,
			"cid_b": req_cid_b,
			"temp_K": req_temp_k,
			"creative": is_creative,
		},
		func(resp: Dictionary) -> void:
			_on_voxel_react_reply(resp, req_pos, req_partner, req_cid_a, req_cid_b, req_temp_k)
	)


func _on_voxel_react_reply(
	resp: Dictionary,
	wpos: Vector3i,
	partner_pos: Vector3i,
	cid_a: int,
	cid_b: int,
	temp_k: float
) -> void:
	if not bool(resp.get("ok", false)):
		chemistry_event.emit(String(resp.get("error", "Ошибка сервера при реакции.")), false)
		return

	var data: Dictionary = resp
	var inner: Variant = resp.get("data", null)
	if inner is Dictionary:
		data = inner as Dictionary

	if data.has("compounds") or data.has("reactions"):
		VoxelCatalog.load_from_bridge(data)

	var reacted: bool = bool(data.get("reacted", false))
	if not reacted:
		var fa: String = VoxelCatalog.formula(cid_a)
		var fb: String = VoxelCatalog.formula(cid_b) if cid_b >= 0 else "—"
		var default_reason: String = "Реакция (%s + %s) при %.1f K не прошла (высокий барьер или dG > 0)." % [fa, fb, temp_k]
		var reason: String = String(data.get("reason", data.get("message", default_reason)))
		chemistry_event.emit(reason, false)
		return

	var heat_k: float = float(data.get("heat_K", data.get("heat_k", data.get("delta_T", 0.0))))
	var delta_h: float = float(data.get("delta_H", data.get("dH", -heat_k)))
	var is_exo: bool = delta_h < 0.0 or heat_k > 0.0
	var prod_cids: Array[int] = _parse_produces_cids(data.get("produces", []))

	var new_temp: float = clampf(temp_k + heat_k, 20.0, 4000.0)
	var touched_chunks: Dictionary = {}

	if prod_cids.size() >= 1:
		_set_voxel_internal(wpos, prod_cids[0], new_temp, false, touched_chunks)
		if cid_b >= 0 and partner_pos.y > 0:
			var second_cid: int = prod_cids[1] if prod_cids.size() >= 2 else VoxelCatalog.AIR_CID
			_set_voxel_internal(partner_pos, second_cid, new_temp, false, touched_chunks)
	else:
		_set_voxel_internal(wpos, VoxelCatalog.AIR_CID, new_temp, false, touched_chunks)
		if cid_b >= 0 and partner_pos.y > 0:
			_set_voxel_internal(partner_pos, VoxelCatalog.AIR_CID, new_temp, false, touched_chunks)

	# Radiate reaction heat_K delta into immediate neighbors
	for d: Vector3i in [
		Vector3i(1, 0, 0), Vector3i(-1, 0, 0),
		Vector3i(0, 1, 0), Vector3i(0, -1, 0),
		Vector3i(0, 0, 1), Vector3i(0, 0, -1),
	]:
		var np: Vector3i = wpos + d
		if np.y < 1 or np.y >= VoxelChunk.CHUNK_H:
			continue
		var n_pair: Array = world_to_chunk_and_local(np)
		var n_cc: Vector2i = n_pair[0] as Vector2i
		var n_loc: Vector3i = n_pair[1] as Vector3i
		var n_ch: VoxelChunk = get_chunk_node(n_cc)
		if n_ch != null:
			var n_cid: int = n_ch.get_cid(n_loc.x, n_loc.y, n_loc.z)
			if n_cid != VoxelCatalog.AIR_CID:
				var nb_new_t: float = clampf(n_ch.get_temp(n_loc.x, n_loc.y, n_loc.z) + heat_k * 0.45, 20.0, 4000.0)
				n_ch.set_temp(n_loc.x, n_loc.y, n_loc.z, nb_new_t)
				_record_temp_edit_if_modified(n_cc, n_loc, n_cid, nb_new_t, n_ch.ambient_temp_k, n_ch.get_sdf(n_loc.x, n_loc.y, n_loc.z))
				_mark_seam_neighbors_dirty(n_cc, n_loc.x, n_loc.z, touched_chunks)

	_rebuild_touched_chunks(touched_chunks)

	var spark_cid: int = prod_cids[0] if not prod_cids.is_empty() else cid_a
	var spark_col: Color = VoxelCatalog.thermal_color(VoxelCatalog.base_color(spark_cid), new_temp)
	var center_m: Vector3 = voxel_to_world_center(wpos)
	_spawn_debris(center_m, spark_col, 8)
	if is_exo and heat_k > 15.0:
		var fl := OmniLight3D.new()
		fl.light_color = Color("#ffa94d")
		fl.light_energy = 3.8
		fl.omni_range = 8.5
		fl.position = center_m + Vector3(0.0, 0.35, 0.0)
		_debris_root.add_child(fl)
		_flash_lights.append({"node": fl, "ttl": 0.40})

	var eq_str: String = String(data.get("formula_eq", data.get("equation", "")))
	if eq_str.is_empty():
		var lhs: String = VoxelCatalog.formula(cid_a)
		if cid_b >= 0:
			lhs += " + " + VoxelCatalog.formula(cid_b)
		var rhs_parts: Array[String] = []
		for pc: int in prod_cids:
			rhs_parts.append(VoxelCatalog.formula(pc))
		var rhs: String = " + ".join(rhs_parts) if not rhs_parts.is_empty() else "энергия"
		eq_str = "%s -> %s" % [lhs, rhs]

	chemistry_event.emit("%s (ΔH=%.1f, ΔT=%+.1f K)" % [eq_str, delta_h, heat_k], is_exo)


func _parse_produces_cids(raw_prod: Variant) -> Array[int]:
	var out: Array[int] = []
	if raw_prod is Array:
		for item_v: Variant in (raw_prod as Array):
			if item_v is Dictionary:
				var d: Dictionary = item_v as Dictionary
				var c: int = int(d.get("cid", -1))
				if c >= 0:
					out.append(c)
			elif item_v is Array:
				var a: Array = item_v as Array
				if not a.is_empty():
					var c: int = int(a[0])
					if c >= 0:
						out.append(c)
			else:
				var c: int = int(item_v)
				if c >= 0:
					out.append(c)
	elif raw_prod is Dictionary:
		var pd: Dictionary = raw_prod as Dictionary
		for kv: Variant in pd.keys():
			if float(pd[kv]) > 0.0:
				var c: int = int(String(kv))
				if c >= 0:
					out.append(c)
	return out


func reset_for_new_world(ov: Dictionary) -> void:
	overworld_data = ov
	world_w = maxi(4, int(ov.get("width", 16)))
	world_h = maxi(4, int(ov.get("height", 16)))
	_terrain_field.set_from_overworld(ov)
	_far_field.set_terrain_field(_terrain_field)

	for cc_v: Variant in chunk_nodes.keys():
		var ch_v: Variant = chunk_nodes[cc_v]
		if is_instance_valid(ch_v):
			(ch_v as Node).queue_free()
	chunk_nodes.clear()
	_sim_chunk_cache.clear()
	_voxel_edits.clear()
	_pending_requests.clear()
	_mesh_mutex.lock()
	_mesh_completed.clear()
	_mesh_mutex.unlock()
	_mesh_inflight.clear()
	_compounds_requested = false
	_cid_meta_dirty = true
	_center_voxel_chunk = Vector2i(-999999, -999999)

	for item: Dictionary in _debris_list:
		var rb_v: Variant = item.get("node", null)
		if is_instance_valid(rb_v):
			(rb_v as Node).queue_free()
	_debris_list.clear()

	for fl: Dictionary in _flash_lights:
		var l_v: Variant = fl.get("node", null)
		if is_instance_valid(l_v):
			(l_v as Node).queue_free()
	_flash_lights.clear()

	var ov_hash: String = String(ov.get("chem_hash", ""))
	if not ov_hash.is_empty() and not VoxelCatalog.chem_hash().is_empty() and ov_hash != VoxelCatalog.chem_hash():
		VoxelCatalog.reset()
	if ov.has("compounds") or ov.has("reactions"):
		VoxelCatalog.load_from_bridge(ov)
		_cid_meta_dirty = true
	elif not VoxelCatalog.is_loaded_from_bridge():
		var syms_raw: Variant = ov.get("element_symbols", [])
		if syms_raw is Array:
			VoxelCatalog.ensure_defaults(syms_raw as Array)
		else:
			VoxelCatalog.ensure_defaults([])
		_cid_meta_dirty = true


func spawn_player_at_cell(cx: int, cy: int, p_chunk: Dictionary, bridge: BridgeClient) -> void:
	var sim_cc := Vector2i(cx, cy)
	if not p_chunk.is_empty():
		if p_chunk.has("compounds") or p_chunk.has("reactions"):
			VoxelCatalog.load_from_bridge(p_chunk)
			_cid_meta_dirty = true
		_sim_chunk_cache[sim_cc] = p_chunk

	_request_compounds_if_needed(bridge)

	var tiles_raw: Variant = p_chunk.get("tiles", [])
	var tiles_arr: Array = tiles_raw as Array if tiles_raw is Array else []
	var src_grid: int = maxi(1, int(p_chunk.get("grid_size", tiles_arr.size() if not tiles_arr.is_empty() else 16)))

	var raw_lx: int = src_grid / 2
	var raw_ly: int = src_grid / 2
	var actors_raw: Variant = p_chunk.get("actors", p_chunk.get("agents", []))
	if actors_raw is Array:
		for ag_v: Variant in (actors_raw as Array):
			if ag_v is Dictionary:
				var ag: Dictionary = ag_v as Dictionary
				if bool(ag.get("is_player", false)):
					raw_lx = int(ag.get("lx", raw_lx))
					raw_ly = int(ag.get("ly", raw_ly))
					break

	var spawn_wm: Vector3 = _terrain_field.prop_world_pos(cx, cy, raw_lx, raw_ly, src_grid, "player")
	var wx_m: float = spawn_wm.x
	var wz_m: float = spawn_wm.z
	var gy_m: float = _terrain_field.height_m(wx_m, wz_m, 4)

	# If spawn point is underwater, search nearby in 25m steps within the 1000m cell for dry land
	if gy_m <= TerrainField.WATER_SURFACE_M:
		var best_d2: float = 1e18
		var best_x: float = wx_m
		var best_z: float = wz_m
		var cell_min_x: float = float(cx) * TerrainField.CELL_SIZE_M + 20.0
		var cell_max_x: float = float(cx + 1) * TerrainField.CELL_SIZE_M - 20.0
		var cell_min_z: float = float(cy) * TerrainField.CELL_SIZE_M + 20.0
		var cell_max_z: float = float(cy + 1) * TerrainField.CELL_SIZE_M - 20.0
		var sz_m: float = cell_min_z
		while sz_m <= cell_max_z:
			var sx_m: float = cell_min_x
			while sx_m <= cell_max_x:
				var th: float = _terrain_field.height_m(sx_m, sz_m, 4)
				if th > TerrainField.WATER_SURFACE_M + 0.15:
					var d2: float = (sx_m - wx_m) * (sx_m - wx_m) + (sz_m - wz_m) * (sz_m - wz_m)
					if d2 < best_d2:
						best_d2 = d2
						best_x = sx_m
						best_z = sz_m
				sx_m += 40.0
			sz_m += 40.0
		wx_m = best_x
		wz_m = best_z
		gy_m = _terrain_field.height_m(wx_m, wz_m, 4)

	var spawn_pos := Vector3(wx_m, gy_m + 0.35, wz_m)
	_set_player_world_pos(spawn_pos)
	player.velocity = Vector3.ZERO
	player.set_chunk_coord(cx, cy)

	var chunk_span_m: float = float(VoxelChunk.CHUNK_W) * VoxelChunk.VOXEL_SIZE
	var vcx: int = floori(wx_m / chunk_span_m)
	var vcz: int = floori(wz_m / chunk_span_m)
	_stream_voxel_chunks_around(Vector2i(vcx, vcz), bridge)


func update_cached_chunk(cx: int, cy: int, c_data: Dictionary) -> void:
	if c_data.has("compounds") or c_data.has("reactions"):
		VoxelCatalog.load_from_bridge(c_data)
		_cid_meta_dirty = true

	var sim_cc := Vector2i(cx, cy)
	var prev: Dictionary = _sim_chunk_cache.get(sim_cc, {}) as Dictionary
	var prev_deps: String = JSON.stringify(prev.get("matter_deposits", []))
	var next_deps: String = JSON.stringify(c_data.get("matter_deposits", []))
	_sim_chunk_cache[sim_cc] = c_data

	var touched: Dictionary = {}
	for vcc_v: Variant in chunk_nodes.keys():
		var vcc: Vector2i = vcc_v as Vector2i
		var ch: VoxelChunk = get_chunk_node(vcc)
		if ch != null and ch.sim_cell == sim_cc:
			if prev_deps != next_deps or prev.is_empty():
				_build_chunk_from_cache(vcc, ch, c_data, false)
				touched[vcc] = true
			else:
				ch.rebuild_agents(c_data)
	if not touched.is_empty():
		_rebuild_touched_chunks(touched)


func _on_player_voxel_chunk_crossed(_old_vc: Vector2i, new_vc: Vector2i) -> void:
	_stream_voxel_chunks_around(new_vc, null)


func ensure_stream_around(cx: int, cy: int, bridge: BridgeClient) -> void:
	_request_compounds_if_needed(bridge)
	var sim_cc := Vector2i(cx, cy)
	if not _sim_chunk_cache.has(sim_cc) and bridge != null and bridge.is_bridge_ready() and not _pending_requests.has(sim_cc):
		_request_sim_cell(sim_cc, bridge)

	var p_pos: Vector3 = _get_player_world_pos()
	var chunk_span_m: float = float(VoxelChunk.CHUNK_W) * VoxelChunk.VOXEL_SIZE
	var p_sim: Vector2i = _terrain_field.sim_cell_clamped(p_pos)
	var vcx: int
	var vcz: int
	if p_sim == sim_cc and p_pos != Vector3.ZERO:
		vcx = floori(p_pos.x / chunk_span_m)
		vcz = floori(p_pos.z / chunk_span_m)
	else:
		var center_x_m: float = (float(cx) + 0.5) * TerrainField.CELL_SIZE_M
		var center_z_m: float = (float(cy) + 0.5) * TerrainField.CELL_SIZE_M
		vcx = floori(center_x_m / chunk_span_m)
		vcz = floori(center_z_m / chunk_span_m)
	_stream_voxel_chunks_around(Vector2i(vcx, vcz), bridge)


func _request_sim_cell(sim_cc: Vector2i, bridge: BridgeClient) -> void:
	if bridge == null or not bridge.is_bridge_ready() or _pending_requests.has(sim_cc):
		return
	if sim_cc.x < 0 or sim_cc.x >= world_w or sim_cc.y < 0 or sim_cc.y >= world_h:
		return
	_pending_requests[sim_cc] = true
	bridge.request(
		"chunk",
		{"cx": sim_cc.x, "cy": sim_cc.y, "grid_size": 16, "apply_deltas": true},
		func(res: Dictionary) -> void:
			_pending_requests.erase(sim_cc)
			var d_v: Variant = res.get("data", {})
			if d_v is Dictionary and not (d_v as Dictionary).is_empty():
				update_cached_chunk(sim_cc.x, sim_cc.y, d_v as Dictionary)
	)


func _stream_voxel_chunks_around(center_vc: Vector2i, bridge: BridgeClient) -> void:
	_center_voxel_chunk = center_vc
	var needed: Dictionary = {}
	for dz: int in range(-STREAM_RADIUS, STREAM_RADIUS + 1):
		for dx: int in range(-STREAM_RADIUS, STREAM_RADIUS + 1):
			needed[Vector2i(center_vc.x + dx, center_vc.y + dz)] = true

	# Unload out-of-range voxel chunks
	for old_cc_v: Variant in chunk_nodes.keys():
		var old_cc: Vector2i = old_cc_v as Vector2i
		if not needed.has(old_cc):
			var old_ch: VoxelChunk = chunk_nodes[old_cc] as VoxelChunk
			if is_instance_valid(old_ch):
				old_ch.queue_free()
			chunk_nodes.erase(old_cc)

	var chunk_span_m: float = float(VoxelChunk.CHUNK_W) * VoxelChunk.VOXEL_SIZE
	var spawned: Array[Vector2i] = []
	for cc_v: Variant in needed.keys():
		var cc: Vector2i = cc_v as Vector2i
		if not chunk_nodes.has(cc):
			var ch := VoxelChunk.new()
			ch.set_world_manager(self)
			_chunks_root.add_child(ch)
			chunk_nodes[cc] = ch
			spawned.append(cc)

			var center_m := Vector3((float(cc.x) + 0.5) * chunk_span_m, 0.0, (float(cc.y) + 0.5) * chunk_span_m)
			var sim_cc: Vector2i = _terrain_field.sim_cell_clamped(center_m)
			var c_data: Dictionary = _sim_chunk_cache.get(sim_cc, {}) as Dictionary
			if c_data.is_empty() and bridge != null:
				_request_sim_cell(sim_cc, bridge)
			_build_chunk_from_cache(cc, ch, c_data, false)

	if not spawned.is_empty():
		var to_mesh: Dictionary = {}
		for scc: Vector2i in spawned:
			to_mesh[scc] = true
			to_mesh[Vector2i(scc.x - 1, scc.y)] = true
			to_mesh[Vector2i(scc.x, scc.y - 1)] = true
			to_mesh[Vector2i(scc.x - 1, scc.y - 1)] = true
		_rebuild_touched_chunks(to_mesh)

	var near_min_x: float = float(center_vc.x - STREAM_RADIUS) * chunk_span_m
	var near_min_z: float = float(center_vc.y - STREAM_RADIUS) * chunk_span_m
	var near_size: float = float(STREAM_RADIUS * 2 + 1) * chunk_span_m
	var near_bounds := Rect2(near_min_x, near_min_z, near_size, near_size)
	_far_field.update_around(_get_player_world_pos(), near_bounds)


func _request_compounds_if_needed(bridge: BridgeClient) -> void:
	if bridge == null or not bridge.is_bridge_ready():
		return
	if VoxelCatalog.is_loaded_from_bridge() or _compounds_requested:
		return
	_compounds_requested = true
	bridge.request("compounds", {}, func(res: Dictionary) -> void:
		if not bool(res.get("ok", false)):
			_compounds_requested = false
			return
		var payload: Variant = res.get("data", res)
		if payload is Dictionary:
			VoxelCatalog.load_from_bridge(payload as Dictionary)
			_cid_meta_dirty = true
			if VoxelCatalog.is_loaded_from_bridge():
				_rebuild_all_loaded_chunks()
			else:
				_compounds_requested = false
		else:
			_compounds_requested = false
	)


func _rebuild_all_loaded_chunks() -> void:
	var to_mesh: Dictionary = {}
	for cc_v: Variant in chunk_nodes.keys():
		var cc: Vector2i = cc_v as Vector2i
		var ch: VoxelChunk = get_chunk_node(cc)
		if ch != null:
			var c_data: Dictionary = _sim_chunk_cache.get(ch.sim_cell, {}) as Dictionary
			_build_chunk_from_cache(cc, ch, c_data, false)
			to_mesh[cc] = true
	_rebuild_touched_chunks(to_mesh)


func _build_chunk_from_cache(cc: Vector2i, ch: VoxelChunk, c_data: Dictionary, build_mesh_now: bool = true) -> void:
	ch.set_world_manager(self)
	var ambient_k: float = float(c_data.get("temperature_K", _sample_overworld_temp(ch.sim_cell.x, ch.sim_cell.y)))
	var edits: Dictionary = _voxel_edits.get(cc, {}) as Dictionary
	ch.build_from_data(cc, overworld_data, c_data, edits, ambient_k, true, _terrain_field)

	# Sync any sculpted border samples from already-loaded adjacent chunks
	var n_xp: VoxelChunk = get_chunk_node(Vector2i(cc.x + 1, cc.y))
	if n_xp != null:
		for sy: int in range(VoxelChunk.CHUNK_H):
			for sz: int in range(VoxelChunk.SDF_D):
				var ns: float = n_xp.get_sdf(0, sy, sz)
				if absf(ns - ch.get_sdf(VoxelChunk.CHUNK_W, sy, sz)) > 1e-4:
					ch.set_sdf(VoxelChunk.CHUNK_W, sy, sz, ns)
	var n_zp: VoxelChunk = get_chunk_node(Vector2i(cc.x, cc.y + 1))
	if n_zp != null:
		for sy: int in range(VoxelChunk.CHUNK_H):
			for sx: int in range(VoxelChunk.SDF_W):
				var ns: float = n_zp.get_sdf(sx, sy, 0)
				if absf(ns - ch.get_sdf(sx, sy, VoxelChunk.CHUNK_D)) > 1e-4:
					ch.set_sdf(sx, sy, VoxelChunk.CHUNK_D, ns)

	if build_mesh_now:
		var seam_neighbors: Dictionary = {}
		seam_neighbors[cc] = true
		seam_neighbors[Vector2i(cc.x - 1, cc.y)] = true
		seam_neighbors[Vector2i(cc.x, cc.y - 1)] = true
		seam_neighbors[Vector2i(cc.x - 1, cc.y - 1)] = true
		_rebuild_touched_chunks(seam_neighbors)


func _sample_overworld_temp(cx: int, cy: int) -> float:
	var terrain: Dictionary = overworld_data.get("terrain", {}) as Dictionary
	var temps_grid: Array = terrain.get("temperature_K", []) as Array
	if cy >= 0 and cy < temps_grid.size():
		var row_v: Variant = temps_grid[cy]
		if row_v is Array:
			var row: Array = row_v as Array
			if cx >= 0 and cx < row.size():
				return float(row[cx])
	var planet: Dictionary = overworld_data.get("planet", {}) as Dictionary
	return float(planet.get("mean_T_K", 290.0))


func _spawn_debris(pos: Vector3, col: Color, count: int) -> void:
	var asset_cls: GDScript = AssetLibrary
	var has_debris_fn: bool = asset_cls.has_method(&"make_debris_mesh")
	for _k: int in range(count):
		var rb := RigidBody3D.new()
		rb.collision_layer = 0
		rb.collision_mask = 1
		rb.position = pos + Vector3(randf_range(-0.18, 0.18), randf_range(-0.08, 0.18), randf_range(-0.18, 0.18))
		rb.linear_velocity = Vector3(randf_range(-3.2, 3.2), randf_range(2.2, 5.2), randf_range(-3.2, 3.2))
		rb.angular_velocity = Vector3(randf_range(-8.0, 8.0), randf_range(-8.0, 8.0), randf_range(-8.0, 8.0))

		var added_visual: bool = false
		if has_debris_fn:
			var made: Variant = asset_cls.call(&"make_debris_mesh", col, 0.22)
			if made is Mesh:
				var mi := MeshInstance3D.new()
				mi.mesh = made as Mesh
				var mat := StandardMaterial3D.new()
				mat.albedo_color = col
				mat.roughness = 0.7
				mi.material_override = mat
				rb.add_child(mi)
				added_visual = true
			elif made is MeshInstance3D:
				rb.add_child(made as MeshInstance3D)
				added_visual = true

		if not added_visual:
			var mi := MeshInstance3D.new()
			var bm := BoxMesh.new()
			bm.size = Vector3(0.22, 0.22, 0.22)
			var mat := StandardMaterial3D.new()
			mat.albedo_color = col
			mat.roughness = 0.72
			mi.mesh = bm
			mi.material_override = mat
			rb.add_child(mi)

		var cs := CollisionShape3D.new()
		var bs := BoxShape3D.new()
		bs.size = Vector3(0.20, 0.20, 0.20)
		cs.shape = bs
		rb.add_child(cs)

		_debris_root.add_child(rb)
		_debris_list.append({"node": rb, "ttl": 1.05})


func export_state() -> Dictionary:
	var out_edits: Dictionary = {}
	for cc_v: Variant in _voxel_edits.keys():
		var cc: Vector2i = cc_v as Vector2i
		var ckey: String = "%d,%d" % [cc.x, cc.y]
		var list: Array = []
		var ed: Dictionary = _voxel_edits[cc] as Dictionary
		for loc_k: Variant in ed.keys():
			var parts: PackedStringArray = String(loc_k).split(",")
			if parts.size() != 3:
				continue
			var ev: Variant = ed[loc_k]
			var cid_v: int = VoxelCatalog.AIR_CID
			var temp_v: float = 290.0
			var has_sdf: bool = false
			var sdf_v: float = 0.0
			if ev is Dictionary:
				var d: Dictionary = ev as Dictionary
				cid_v = int(d.get("cid", VoxelCatalog.AIR_CID))
				temp_v = float(d.get("temp_k", 290.0))
				if d.has("sdf"):
					has_sdf = true
					sdf_v = float(d["sdf"])
			else:
				cid_v = int(ev)
			if has_sdf:
				list.append([int(parts[0]), int(parts[1]), int(parts[2]), cid_v, temp_v, sdf_v])
			else:
				list.append([int(parts[0]), int(parts[1]), int(parts[2]), cid_v, temp_v])
		out_edits[ckey] = list

	var p_pos: Vector3 = _get_player_world_pos()
	return {
		"voxel_size": VoxelChunk.VOXEL_SIZE,
		"creative_mode": player.creative_mode,
		"player_pos": [p_pos.x, p_pos.y, p_pos.z],
		"edits": out_edits,
	}


func import_state(data: Dictionary) -> void:
	_voxel_edits.clear()

	var ed_map_v: Variant = data.get("edits", {})
	if ed_map_v is Dictionary:
		var ed_map: Dictionary = ed_map_v as Dictionary
		for ckey_v: Variant in ed_map.keys():
			var parts: PackedStringArray = String(ckey_v).split(",")
			if parts.size() != 2:
				continue
			var cc := Vector2i(int(parts[0]), int(parts[1]))
			var d: Dictionary = {}
			var chunk_ed_v: Variant = ed_map[ckey_v]
			if chunk_ed_v is Array:
				for row_v: Variant in (chunk_ed_v as Array):
					if row_v is Array:
						var row: Array = row_v as Array
						if row.size() >= 4:
							var loc := Vector3i(int(row[0]), int(row[1]), int(row[2]))
							var temp_v: float = float(row[4]) if row.size() >= 5 else 290.0
							var entry: Dictionary = {"cid": int(row[3]), "temp_k": temp_v}
							if row.size() >= 6:
								entry["sdf"] = float(row[5])
							d[_edit_key(loc)] = entry
			elif chunk_ed_v is Dictionary:
				var cd: Dictionary = chunk_ed_v as Dictionary
				for k_v: Variant in cd.keys():
					var ev: Variant = cd[k_v]
					if ev is Dictionary:
						d[String(k_v)] = (ev as Dictionary).duplicate()
			_voxel_edits[cc] = d

	if data.has("player_pos"):
		var pp_v: Variant = data["player_pos"]
		if pp_v is Array and (pp_v as Array).size() >= 3:
			var pp: Array = pp_v as Array
			_set_player_world_pos(Vector3(float(pp[0]), float(pp[1]), float(pp[2])))
			player.velocity = Vector3.ZERO
	player.set_creative(bool(data.get("creative_mode", false)))

	var p_now: Vector3 = _get_player_world_pos()
	var p_sim: Vector2i = _terrain_field.sim_cell_clamped(p_now)
	ensure_stream_around(p_sim.x, p_sim.y, null)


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
