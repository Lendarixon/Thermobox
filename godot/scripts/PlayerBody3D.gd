class_name PlayerBody3D
extends CharacterBody3D

signal chunk_crossed(old_chunk: Vector2i, new_chunk: Vector2i)
signal voxel_chunk_crossed(old_vc: Vector2i, new_vc: Vector2i)
signal voxel_break_requested(wpos: Vector3i)
signal voxel_place_requested(wpos: Vector3i, normal_dir: Vector3i)
signal voxel_react_requested(wpos: Vector3i)
signal voxel_aim_changed(wpos: Vector3i, cid: int, temp_k: float)
signal terrain_sculpt_requested(mode: String, hit_pos: Vector3, hit_normal: Vector3, radius_m: float, wpos: Vector3i)

const WALK_SPEED: float = 5.2
const SPRINT_SPEED: float = 8.4
const JUMP_VELOCITY: float = 7.5
const GRAVITY: float = 22.0
const FLY_SPEED: float = 11.0
const STEP_HEIGHT_M: float = 0.55
const VOXEL_REACH_M: float = 6.2

var creative_mode: bool = false
var flying: bool = false
var first_person: bool = false
var mouse_captured: bool = false
var input_enabled: bool = true
var sculpt_mode: String = "dig"
var sculpt_radius_m: float = 0.85

var _yaw: float = 0.55
var _pitch: float = -0.30
var _cam_dist: float = 4.6
var _dragging_orbit: bool = false
var _lmb_down: bool = false
var _rmb_down: bool = false
var _rmb_drag_dist: float = 0.0
var _sculpt_cd: float = 0.0
var _last_mouse_pos: Vector2 = Vector2.ZERO
var _space_tap_timer: float = 0.0
var _walk_anim_t: float = 0.0
var _acting_tag: String = ""
var _acting_timer: float = 0.0

var _visual_root: Node3D = Node3D.new()
var _organism: VoxelOrganism = null
var _cam_pivot: Node3D = Node3D.new()
var _camera: Camera3D = Camera3D.new()
var _col: CollisionShape3D = CollisionShape3D.new()
var _aim_ring: MeshInstance3D = MeshInstance3D.new()
var _aim_core: MeshInstance3D = MeshInstance3D.new()
var _aim_ring_mat: StandardMaterial3D = StandardMaterial3D.new()
var _aim_core_mat: StandardMaterial3D = StandardMaterial3D.new()
var _current_chunk: Vector2i = Vector2i(0, 0)
var _current_voxel_chunk: Vector2i = Vector2i(0, 0)
var _in_water: bool = false

var _world_ref: Node = null
var _last_aim_wpos: Vector3i = Vector3i(-999999, -999999, -999999)
var _last_aim_cid: int = VoxelCatalog.AIR_CID
var _last_aim_temp: float = -1.0


func _ready() -> void:
	collision_layer = 8
	collision_mask = 1
	floor_max_angle = deg_to_rad(52.0)

	var cap := CapsuleShape3D.new()
	cap.radius = 0.32
	cap.height = 1.55
	_col.shape = cap
	_col.position = Vector3(0.0, 0.775, 0.0)
	add_child(_col)

	add_child(_visual_root)
	var starter_ag: Dictionary = {
		"id": 0,
		"health": 1.0,
		"energy": 100.0,
		"generation": 0,
		"is_player": true,
	}
	_organism = AssetLibrary.make_voxel_organism(starter_ag, true)
	if _organism != null:
		_visual_root.add_child(_organism)

	_cam_pivot.position = Vector3(0.0, 1.38, 0.0)
	add_child(_cam_pivot)

	_camera.fov = 62.0
	_camera.near = 0.08
	_camera.far = 4500.0
	_camera.current = true
	_cam_pivot.add_child(_camera)

	# Astroneer holographic Terrain Tool ring + spherical brush projector
	var ring_m := TorusMesh.new()
	ring_m.inner_radius = 0.88
	ring_m.outer_radius = 1.0
	ring_m.rings = 28
	ring_m.ring_segments = 10
	_aim_ring_mat.albedo_color = Color(0.32, 0.90, 1.0, 0.82)
	_aim_ring_mat.emission_enabled = true
	_aim_ring_mat.emission = Color(0.24, 0.82, 1.0, 1.0)
	_aim_ring_mat.emission_energy_multiplier = 1.35
	_aim_ring_mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	_aim_ring_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	_aim_ring.mesh = ring_m
	_aim_ring.material_override = _aim_ring_mat
	_aim_ring.visible = false
	_aim_ring.top_level = true
	add_child(_aim_ring)

	var core_m := SphereMesh.new()
	core_m.radius = 1.0
	core_m.height = 2.0
	core_m.radial_segments = 18
	core_m.rings = 10
	_aim_core_mat.albedo_color = Color(0.35, 0.92, 1.0, 0.14)
	_aim_core_mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	_aim_core_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	_aim_core_mat.cull_mode = BaseMaterial3D.CULL_DISABLED
	_aim_core.mesh = core_m
	_aim_core.material_override = _aim_core_mat
	_aim_core.visible = false
	_aim_core.top_level = true
	add_child(_aim_core)

	_update_camera_pose()


func cycle_sculpt_mode() -> String:
	if sculpt_mode == "dig":
		sculpt_mode = "flatten"
	else:
		sculpt_mode = "dig"
	return sculpt_mode


func adjust_sculpt_radius(delta_m: float) -> float:
	sculpt_radius_m = clampf(sculpt_radius_m + delta_m, 0.55, 1.55)
	return sculpt_radius_m


func bind_world(w: Node) -> void:
	_world_ref = w


func set_chunk_coord(cx: int, cy: int) -> void:
	_current_chunk = Vector2i(cx, cy)
	var p: Vector3 = global_position if is_inside_tree() else position
	var chunk_w_m: float = float(VoxelChunk.CHUNK_W) * VoxelChunk.VOXEL_SIZE
	var chunk_d_m: float = float(VoxelChunk.CHUNK_D) * VoxelChunk.VOXEL_SIZE
	_current_voxel_chunk = Vector2i(floori(p.x / chunk_w_m), floori(p.z / chunk_d_m))


func get_current_chunk() -> Vector2i:
	return _current_chunk


func sync_from_player_data(p_data: Dictionary) -> void:
	if p_data.is_empty():
		return
	var derived: Dictionary = p_data.get("derived", {})
	var si: Dictionary = derived.get("si", {})
	var trpg: Dictionary = derived.get("trpg", {})
	var chunk_d: Dictionary = p_data.get("chunk", {})
	var actors: Array = chunk_d.get("actors", [])
	var ag: Dictionary = {}
	for raw_item: Variant in actors:
		if raw_item is Dictionary:
			var actor_d: Dictionary = raw_item
			if bool(actor_d.get("is_player", false)):
				ag = actor_d.duplicate()
				break

	ag["id"] = int(derived.get("id", ag.get("id", 0)))
	ag["health"] = float(derived.get("health", ag.get("health", 1.0)))
	ag["effective_health"] = float(derived.get("effective_health", ag["health"]))
	ag["generation"] = int(derived.get("generation", ag.get("generation", 0)))
	ag["energy"] = float(si.get("energy_engine", ag.get("energy", 100.0)))
	ag["last_action"] = String(derived.get("last_action_name", ag.get("last_action", "idle")))
	ag["si"] = si
	ag["trpg"] = trpg
	ag["is_player"] = true

	if _organism == null:
		_organism = AssetLibrary.make_voxel_organism(ag, true)
		if _organism != null:
			_visual_root.add_child(_organism)
	else:
		_organism.build_from_agent(ag, true)


func trigger_acting_pulse(tag: String, duration: float = 0.28) -> void:
	_acting_tag = tag
	_acting_timer = duration


func toggle_view_mode() -> void:
	first_person = not first_person
	_visual_root.visible = not first_person
	_update_camera_pose()


func set_creative(enabled: bool) -> void:
	creative_mode = enabled
	if not creative_mode:
		flying = false


func toggle_fly() -> void:
	if not creative_mode:
		return
	flying = not flying
	if flying:
		velocity.y = 0.0


func set_mouse_capture(captured: bool) -> void:
	mouse_captured = captured
	if captured:
		Input.set_mouse_mode(Input.MOUSE_MODE_CAPTURED)
	else:
		Input.set_mouse_mode(Input.MOUSE_MODE_VISIBLE)


func _update_camera_pose() -> void:
	if first_person:
		_visual_root.visible = false
		_camera.position = Vector3.ZERO
		_camera.rotation = Vector3(_pitch, _yaw, 0.0)
	else:
		_visual_root.visible = true
		var cp: float = cos(-_pitch)
		var sp: float = sin(-_pitch)
		var dir: Vector3 = Vector3(sin(_yaw) * cp, sp, cos(_yaw) * cp)
		var actual_dist: float = _cam_dist
		if is_inside_tree():
			var pivot_g: Vector3 = _cam_pivot.global_position
			var space: PhysicsDirectSpaceState3D = get_world_3d().direct_space_state
			if space != null:
				var q := PhysicsRayQueryParameters3D.create(pivot_g, pivot_g + dir * _cam_dist)
				q.collision_mask = 1 | 4
				q.exclude = [get_rid()]
				var hit: Dictionary = space.intersect_ray(q)
				if not hit.is_empty():
					var hpos: Vector3 = hit["position"]
					actual_dist = clampf(pivot_g.distance_to(hpos) - 0.35, 1.25, _cam_dist)
		_camera.position = dir * actual_dist
		_camera.look_at(_cam_pivot.global_position + Vector3(0.0, 0.14, 0.0), Vector3.UP)


func handle_input_event(event: InputEvent, viewport_pos: Vector2) -> void:
	if event is InputEventMouseButton:
		var mb: InputEventMouseButton = event as InputEventMouseButton
		if mb.button_index == MOUSE_BUTTON_WHEEL_UP and mb.pressed:
			_cam_dist = clampf(_cam_dist - 0.65, 1.9, 14.0)
			if _cam_dist <= 2.05:
				first_person = true
			elif first_person:
				first_person = false
			_update_camera_pose()
		elif mb.button_index == MOUSE_BUTTON_WHEEL_DOWN and mb.pressed:
			first_person = false
			_cam_dist = clampf(_cam_dist + 0.65, 2.1, 14.0)
			_update_camera_pose()
		elif mb.button_index == MOUSE_BUTTON_MIDDLE:
			_dragging_orbit = mb.pressed
			_last_mouse_pos = viewport_pos
		elif mb.button_index == MOUSE_BUTTON_LEFT:
			_lmb_down = mb.pressed
			if mb.pressed and input_enabled:
				request_break_aimed(viewport_pos)
				_sculpt_cd = 0.14
		elif mb.button_index == MOUSE_BUTTON_RIGHT:
			if mouse_captured:
				if mb.pressed and input_enabled:
					request_place_aimed(viewport_pos)
			else:
				if mb.pressed:
					_rmb_down = true
					_rmb_drag_dist = 0.0
					_last_mouse_pos = viewport_pos
				else:
					if _rmb_down and _rmb_drag_dist < 6.0 and input_enabled:
						request_place_aimed(viewport_pos)
					_rmb_down = false
	elif event is InputEventMouseMotion:
		var mm: InputEventMouseMotion = event as InputEventMouseMotion
		if mouse_captured or _dragging_orbit or _rmb_down:
			var rel: Vector2 = mm.relative if mouse_captured else (viewport_pos - _last_mouse_pos)
			_last_mouse_pos = viewport_pos
			if _rmb_down:
				_rmb_drag_dist += rel.length()
			_yaw -= rel.x * 0.0055
			_pitch = clampf(_pitch - rel.y * 0.0045, -1.25, 0.75)
			_update_camera_pose()


func _physics_process(delta: float) -> void:
	if _space_tap_timer > 0.0:
		_space_tap_timer -= delta
	if _sculpt_cd > 0.0:
		_sculpt_cd = maxf(0.0, _sculpt_cd - delta)
	if _acting_timer > 0.0:
		_acting_timer = maxf(0.0, _acting_timer - delta)
		if _acting_timer <= 0.0:
			_acting_tag = ""

	if _lmb_down and not Input.is_mouse_button_pressed(MOUSE_BUTTON_LEFT):
		_lmb_down = false
	if _rmb_down and not Input.is_mouse_button_pressed(MOUSE_BUTTON_RIGHT):
		_rmb_down = false
	if _dragging_orbit and not Input.is_mouse_button_pressed(MOUSE_BUTTON_MIDDLE):
		_dragging_orbit = false
	if _lmb_down and input_enabled and _sculpt_cd <= 0.0:
		_sculpt_cd = 0.13
		request_break_aimed(Vector2.ZERO)

	# Smooth camera orbit with Arrow keys and left-hand Q/Z
	if input_enabled:
		if Input.is_key_pressed(KEY_LEFT) or Input.is_key_pressed(KEY_Q):
			_yaw += delta * 2.1
		if Input.is_key_pressed(KEY_RIGHT) or Input.is_key_pressed(KEY_Z):
			_yaw -= delta * 2.1
		if Input.is_key_pressed(KEY_UP):
			_pitch = clampf(_pitch + delta * 1.4, -1.25, 0.75)
		if Input.is_key_pressed(KEY_DOWN):
			_pitch = clampf(_pitch - delta * 1.4, -1.25, 0.75)

	var move_dir: Vector3 = Vector3.ZERO
	var forward: Vector3 = Vector3(-sin(_yaw), 0.0, -cos(_yaw)).normalized()
	var right: Vector3 = Vector3(cos(_yaw), 0.0, -sin(_yaw)).normalized()
	if input_enabled:
		if Input.is_key_pressed(KEY_W):
			move_dir += forward
		if Input.is_key_pressed(KEY_S):
			move_dir -= forward
		if Input.is_key_pressed(KEY_A):
			move_dir -= right
		if Input.is_key_pressed(KEY_D):
			move_dir += right
	if move_dir.length_squared() > 0.001:
		move_dir = move_dir.normalized()

	# Check liquid voxel at waist (H2O or low-hardness melted compound)
	_in_water = false
	if _world_ref != null and _world_ref.has_method("get_cid_at_world"):
		var waist_pos: Vector3 = global_position + Vector3(0.0, 0.55, 0.0)
		var wcell: Vector3i = _world_pos_to_voxel(waist_pos)
		var cid: int = int(_world_ref.call("get_cid_at_world", wcell))
		if cid != VoxelCatalog.AIR_CID:
			var temp_k: float = 288.15
			if _world_ref.has_method("get_temp_at_world"):
				temp_k = float(_world_ref.call("get_temp_at_world", wcell))
			var is_h2o: bool = VoxelCatalog.formula(cid) == "H2O"
			var is_soft: bool = VoxelCatalog.prop(cid, "hardness", 0.5) < 0.15
			var melted: bool = temp_k >= VoxelCatalog.melt_point_K(cid)
			if (is_h2o or is_soft) and melted:
				_in_water = true

	var sprinting: bool = input_enabled and Input.is_key_pressed(KEY_SHIFT)
	var spd: float = WALK_SPEED
	if flying:
		spd = FLY_SPEED
	elif sprinting:
		spd = SPRINT_SPEED
	if _in_water and not flying:
		spd *= 0.68

	velocity.x = move_dir.x * spd
	velocity.z = move_dir.z * spd

	if flying:
		var vy: float = 0.0
		if input_enabled and Input.is_key_pressed(KEY_SPACE):
			vy += FLY_SPEED * 0.85
		if input_enabled and Input.is_key_pressed(KEY_CTRL):
			vy -= FLY_SPEED * 0.85
		velocity.y = vy
	elif _in_water:
		velocity.y = clampf(velocity.y - GRAVITY * 0.25 * delta, -3.5, 5.0)
		if input_enabled and Input.is_key_pressed(KEY_SPACE):
			velocity.y = 4.6
	else:
		if not is_on_floor():
			velocity.y -= GRAVITY * delta
		elif input_enabled and Input.is_key_pressed(KEY_SPACE):
			velocity.y = JUMP_VELOCITY

	var was_on_floor: bool = is_on_floor()
	move_and_slide()

	# Smooth 0.5m sub-voxel step-up climb
	if not flying and not _in_water and was_on_floor and is_on_wall() and move_dir.length_squared() > 0.01:
		var fwd_probe: Vector3 = move_dir * 0.20
		if not test_move(global_transform, Vector3(0.0, STEP_HEIGHT_M, 0.0)):
			var raised_xf: Transform3D = global_transform.translated(Vector3(0.0, STEP_HEIGHT_M, 0.0))
			if not test_move(raised_xf, fwd_probe):
				global_position.y += STEP_HEIGHT_M
				move_and_collide(fwd_probe)
				move_and_collide(Vector3(0.0, -STEP_HEIGHT_M, 0.0))
				velocity.y = maxf(0.0, velocity.y)

	# Safety floor rescue
	if global_position.y < -3.0:
		var safe_y: float = 12.0
		if _world_ref != null and _world_ref.has_method("get_surface_height_m_at_world"):
			safe_y = float(_world_ref.call("get_surface_height_m_at_world", global_position.x, global_position.z)) + 0.5
		global_position.y = safe_y
		velocity = Vector3.ZERO

	# Animate procedural VoxelOrganism avatar
	if move_dir.length_squared() > 0.01:
		var target_rot: float = atan2(move_dir.x, move_dir.z)
		_visual_root.rotation.y = lerp_angle(_visual_root.rotation.y, target_rot, minf(1.0, delta * 12.0))
		_walk_anim_t += delta * (9.5 if sprinting else 6.8)
		var speed_norm: float = 1.0 if sprinting else 0.72
		if _organism != null:
			_organism.set_walk_phase(_walk_anim_t, speed_norm, _acting_tag)
	else:
		_walk_anim_t += delta * 1.4
		if _organism != null:
			_organism.set_walk_phase(_walk_anim_t, 0.0, _acting_tag)

	_update_camera_pose()

	# Check 16m voxel chunk crossing for near-field streaming
	var chunk_w_m: float = float(VoxelChunk.CHUNK_W) * VoxelChunk.VOXEL_SIZE
	var chunk_d_m: float = float(VoxelChunk.CHUNK_D) * VoxelChunk.VOXEL_SIZE
	var vcx: int = floori(global_position.x / chunk_w_m)
	var vcz: int = floori(global_position.z / chunk_d_m)
	var nvchunk: Vector2i = Vector2i(vcx, vcz)
	if nvchunk != _current_voxel_chunk:
		var old_vc: Vector2i = _current_voxel_chunk
		_current_voxel_chunk = nvchunk
		voxel_chunk_crossed.emit(old_vc, nvchunk)

	# Check 1000m simulator cell crossing for Main.gd & overworld sync
	var scx: int = floori(global_position.x / TerrainField.CELL_SIZE_M)
	var scy: int = floori(global_position.z / TerrainField.CELL_SIZE_M)
	if _world_ref != null:
		var ww: int = int(_world_ref.get("world_w")) if _world_ref.get("world_w") != null else 16
		var wh: int = int(_world_ref.get("world_h")) if _world_ref.get("world_h") != null else 16
		scx = clampi(scx, 0, maxi(0, ww - 1))
		scy = clampi(scy, 0, maxi(0, wh - 1))
	var nchunk: Vector2i = Vector2i(scx, scy)
	if nchunk != _current_chunk:
		var old_ch: Vector2i = _current_chunk
		_current_chunk = nchunk
		chunk_crossed.emit(old_ch, nchunk)


func handle_jump_double_tap() -> void:
	if not creative_mode:
		return
	if _space_tap_timer > 0.0:
		toggle_fly()
		_space_tap_timer = 0.0
	else:
		_space_tap_timer = 0.28


func _world_pos_to_voxel(pos_m: Vector3) -> Vector3i:
	if _world_ref != null and _world_ref.has_method("world_pos_to_voxel"):
		var res: Variant = _world_ref.call("world_pos_to_voxel", pos_m)
		if res is Vector3i:
			return res
	var vs: float = VoxelChunk.VOXEL_SIZE
	return Vector3i(
		floori(pos_m.x / vs),
		floori(pos_m.y / vs),
		floori(pos_m.z / vs)
	)


func _emit_aim_change_if_needed(wpos: Vector3i, cid: int, temp_k: float) -> void:
	if wpos != _last_aim_wpos or cid != _last_aim_cid or absf(temp_k - _last_aim_temp) > 0.25:
		_last_aim_wpos = wpos
		_last_aim_cid = cid
		_last_aim_temp = temp_k
		voxel_aim_changed.emit(wpos, cid, temp_k)


func request_break_aimed(screen_pos: Vector2 = Vector2.ZERO) -> bool:
	var hit: Dictionary = _resolve_aim_for_action(screen_pos)
	if String(hit.get("kind", "")) != "voxel":
		return false
	var wpos: Vector3i = hit["wpos"]
	var hit_pos: Vector3 = hit.get("pos", Vector3.ZERO)
	var hit_norm: Vector3 = hit.get("normal", Vector3.UP)
	trigger_acting_pulse("harvest", 0.28)
	terrain_sculpt_requested.emit(sculpt_mode, hit_pos, hit_norm, sculpt_radius_m, wpos)
	return true


func request_place_aimed(screen_pos: Vector2 = Vector2.ZERO) -> bool:
	var hit: Dictionary = _resolve_aim_for_action(screen_pos)
	if String(hit.get("kind", "")) != "voxel":
		return false
	var wpos: Vector3i = hit["wpos"]
	var hit_pos: Vector3 = hit.get("pos", Vector3.ZERO)
	var hit_norm: Vector3 = hit.get("normal", Vector3.UP)
	trigger_acting_pulse("store", 0.26)
	terrain_sculpt_requested.emit("build", hit_pos, hit_norm, sculpt_radius_m, wpos)
	return true


func request_react_aimed(screen_pos: Vector2 = Vector2.ZERO) -> bool:
	var hit: Dictionary = _resolve_aim_for_action(screen_pos)
	if String(hit.get("kind", "")) != "voxel":
		return false
	var wpos: Vector3i = hit["wpos"]
	trigger_acting_pulse("react", 0.35)
	voxel_react_requested.emit(wpos)
	return true


func _resolve_aim_for_action(screen_pos: Vector2) -> Dictionary:
	var use_center: bool = mouse_captured or first_person
	var vp: Viewport = get_viewport()
	var pt: Vector2 = screen_pos
	if not use_center and pt == Vector2.ZERO and vp != null:
		pt = vp.get_mouse_position()
	return raycast_aim(pt, use_center, VOXEL_REACH_M)


func raycast_aim(screen_pos: Vector2, use_center: bool, max_dist: float = VOXEL_REACH_M) -> Dictionary:
	var vp: Viewport = get_viewport()
	if vp == null:
		return {}
	var aim_pt: Vector2 = vp.get_visible_rect().size * 0.5 if use_center else screen_pos
	var ro: Vector3 = _camera.project_ray_origin(aim_pt)
	var rd: Vector3 = _camera.project_ray_normal(aim_pt)
	var cam_offset: float = 0.0 if first_person else _camera.global_position.distance_to(_cam_pivot.global_position)
	var ray_len: float = max_dist + cam_offset
	var space: PhysicsDirectSpaceState3D = get_world_3d().direct_space_state
	if space == null:
		return {}
	var q := PhysicsRayQueryParameters3D.create(ro, ro + rd * ray_len)
	q.collision_mask = 1 | 2 | 4
	q.exclude = [get_rid()]
	var hit: Dictionary = space.intersect_ray(q)
	if hit.is_empty():
		_aim_ring.visible = false
		_aim_core.visible = false
		_emit_aim_change_if_needed(Vector3i(-999999, -999999, -999999), VoxelCatalog.AIR_CID, -1.0)
		return {}

	var col: Object = hit["collider"]
	var pos: Vector3 = hit["position"]
	var norm: Vector3 = hit["normal"]
	var reach_limit: float = max_dist + (0.45 if use_center else 2.5)
	if pos.distance_to(_cam_pivot.global_position) > reach_limit:
		_aim_ring.visible = false
		_aim_core.visible = false
		_emit_aim_change_if_needed(Vector3i(-999999, -999999, -999999), VoxelCatalog.AIR_CID, -1.0)
		return {}

	if col != null and col.has_meta("pick_kind"):
		_aim_ring.visible = false
		_aim_core.visible = false
		_emit_aim_change_if_needed(Vector3i(-999999, -999999, -999999), VoxelCatalog.AIR_CID, -1.0)
		var pick_res: Dictionary = {
			"kind": String(col.get_meta("pick_kind")),
			"data": col.get_meta("pick_data"),
			"chunk_coord": col.get_meta("chunk_coord", Vector2i.ZERO),
			"pos": pos,
			"normal": norm,
		}
		return pick_res

	var ax: float = absf(norm.x)
	var ay: float = absf(norm.y)
	var az: float = absf(norm.z)
	var normal_dir: Vector3i = Vector3i.ZERO
	if ax >= ay and ax >= az:
		normal_dir = Vector3i(1 if norm.x >= 0.0 else -1, 0, 0)
	elif ay >= ax and ay >= az:
		normal_dir = Vector3i(0, 1 if norm.y >= 0.0 else -1, 0)
	else:
		normal_dir = Vector3i(0, 0, 1 if norm.z >= 0.0 else -1)

	var vs: float = VoxelChunk.VOXEL_SIZE
	var inside_pos: Vector3 = pos - Vector3(normal_dir) * (vs * 0.12)
	var b_wpos: Vector3i = _world_pos_to_voxel(inside_pos)
	var p_wpos: Vector3i = b_wpos + normal_dir

	var cid: int = VoxelCatalog.AIR_CID
	var temp_k: float = 288.15
	if _world_ref != null:
		if _world_ref.has_method("get_cid_at_world"):
			cid = int(_world_ref.call("get_cid_at_world", b_wpos))
		if _world_ref.has_method("get_temp_at_world"):
			temp_k = float(_world_ref.call("get_temp_at_world", b_wpos))

	var n_unit: Vector3 = norm.normalized() if norm.length_squared() > 1e-5 else Vector3.UP
	var up_ref: Vector3 = Vector3.FORWARD if absf(n_unit.y) > 0.92 else Vector3.UP
	var tangent: Vector3 = up_ref.cross(n_unit).normalized()
	var bitan: Vector3 = n_unit.cross(tangent).normalized()
	var ring_col: Color = Color(0.28, 0.90, 1.0, 0.85)
	var core_col: Color = Color(0.28, 0.90, 1.0, 0.14)
	if sculpt_mode == "flatten":
		ring_col = Color(0.98, 0.78, 0.24, 0.88)
		core_col = Color(0.98, 0.78, 0.24, 0.16)
	_aim_ring_mat.albedo_color = ring_col
	_aim_ring_mat.emission = ring_col
	_aim_core_mat.albedo_color = core_col
	_aim_ring.visible = true
	_aim_ring.global_transform = Transform3D(
		Basis(tangent * sculpt_radius_m, n_unit * 0.40, bitan * sculpt_radius_m),
		pos + n_unit * 0.04
	)
	_aim_core.visible = true
	_aim_core.global_transform = Transform3D(
		Basis.IDENTITY.scaled(Vector3.ONE * (sculpt_radius_m * 0.52)),
		pos
	)
	_emit_aim_change_if_needed(b_wpos, cid, temp_k)

	var vox_res: Dictionary = {
		"kind": "voxel",
		"wpos": b_wpos,
		"break_cell": b_wpos,
		"place_cell": p_wpos,
		"normal_dir": normal_dir,
		"cid": cid,
		"temp_k": temp_k,
		"pos": pos,
		"normal": norm,
	}
	return vox_res
