class_name ObserverCamera
extends Camera3D

## Smooth god camera for planet observation:
## - Pan: WASD / Arrows / screen edges / RMB drag
## - Zoom: Mouse wheel (5 m above ground to whole-planet orbit)
## - Rotate/Tilt: Q/E or MMB drag
## - Follow: F to follow agent, Esc to release

signal follow_released

@export var edge_pan_enabled: bool = false
@export var min_dist: float = 5.5
@export var max_dist: float = 26000.0

var _field: TerrainField = null
var _relief: ObserverRelief = null
var _planet_w_m: float = 16000.0
var _planet_h_m: float = 16000.0

var _target_xz: Vector2 = Vector2(8000.0, 8000.0)
var _target_dist: float = 12000.0
var _target_yaw: float = 0.45
var _target_pitch: float = 0.95

var _cur_target_xz: Vector2 = Vector2(8000.0, 8000.0)
var _cur_dist: float = 12000.0
var _cur_yaw: float = 0.45
var _cur_pitch: float = 0.95

var _following: bool = false
var _follow_world_pos: Vector3 = Vector3.ZERO

var _rmb_down: bool = false
var _mmb_down: bool = false
var _last_mouse_pos: Vector2 = Vector2.ZERO


func _ready() -> void:
	far = 35000.0
	near = 1.0
	_apply_transform(true)


func configure_planet(field: TerrainField, relief: ObserverRelief = null) -> void:
	_field = field
	_relief = relief
	_planet_w_m = float(field.world_w) * TerrainField.CELL_SIZE_M
	_planet_h_m = float(field.world_h) * TerrainField.CELL_SIZE_M
	max_dist = maxf(_planet_w_m, _planet_h_m) * 1.65


func set_orbit_preset() -> void:
	_following = false
	_target_xz = Vector2(_planet_w_m * 0.5, _planet_h_m * 0.5)
	_target_dist = maxf(_planet_w_m, _planet_h_m) * 0.72
	_target_yaw = 0.55
	_target_pitch = 0.58
	_snap_to_targets()


## `sun_dir` (toward the star): if given, the camera stands on the star's side so the
## observer sees lit faces (front light), not silhouettes. Observer choice only.
func set_close_preset(world_pos: Vector3, sun_dir: Vector3 = Vector3.ZERO, dist_m: float = 20.0) -> void:
	_following = false
	_target_xz = Vector2(world_pos.x, world_pos.z)
	_target_dist = dist_m
	_target_yaw = 0.65
	if Vector2(sun_dir.x, sun_dir.z).length_squared() > 1e-6:
		_target_yaw = atan2(sun_dir.x, sun_dir.z)
	_target_pitch = 0.42
	_snap_to_targets()


func start_follow(world_pos: Vector3) -> void:
	_following = true
	_follow_world_pos = world_pos
	_target_xz = Vector2(world_pos.x, world_pos.z)
	_target_dist = clampf(_target_dist, 14.0, 24.0)
	_target_pitch = clampf(_target_pitch, 0.36, 0.65)


func update_follow_pos(world_pos: Vector3) -> void:
	if not _following:
		return
	_follow_world_pos = world_pos
	_target_xz = Vector2(world_pos.x, world_pos.z)


func stop_follow() -> void:
	if _following:
		_following = false
		follow_released.emit()


func is_following() -> bool:
	return _following


func jump_to(world_pos: Vector3, dist: float = -1.0) -> void:
	_target_xz = Vector2(
		clampf(world_pos.x, 0.0, _planet_w_m),
		clampf(world_pos.z, 0.0, _planet_h_m)
	)
	if dist > 0.0:
		_target_dist = clampf(dist, min_dist, max_dist)


func snap_now() -> void:
	_snap_to_targets()


func _snap_to_targets() -> void:
	_cur_target_xz = _target_xz
	_cur_dist = _target_dist
	_cur_yaw = _target_yaw
	_cur_pitch = _target_pitch
	_apply_transform(true)


func handle_input(event: InputEvent) -> bool:
	if event is InputEventMouseButton:
		var mb := event as InputEventMouseButton
		if mb.button_index == MOUSE_BUTTON_RIGHT:
			_rmb_down = mb.pressed
			_last_mouse_pos = mb.position
			return true
		elif mb.button_index == MOUSE_BUTTON_MIDDLE:
			_mmb_down = mb.pressed
			_last_mouse_pos = mb.position
			return true
		elif mb.pressed and mb.button_index == MOUSE_BUTTON_WHEEL_UP:
			_target_dist = clampf(_target_dist * 0.84, min_dist, max_dist)
			return true
		elif mb.pressed and mb.button_index == MOUSE_BUTTON_WHEEL_DOWN:
			_target_dist = clampf(_target_dist / 0.84, min_dist, max_dist)
			return true

	elif event is InputEventMouseMotion:
		var mm := event as InputEventMouseMotion
		var rel: Vector2 = mm.relative
		if _rmb_down:
			stop_follow()
			var pan_scale: float = _cur_dist * 0.0014
			var fwd := Vector2(-sin(_cur_yaw), -cos(_cur_yaw))
			var right := Vector2(cos(_cur_yaw), -sin(_cur_yaw))
			_target_xz -= right * rel.x * pan_scale
			_target_xz -= fwd * rel.y * pan_scale
			_clamp_target()
			return true
		elif _mmb_down:
			_target_yaw -= rel.x * 0.0055
			_target_pitch = clampf(_target_pitch + rel.y * 0.0055, 0.18, 1.48)
			return true

	return false


func _process(delta: float) -> void:
	var pan_vec := Vector2.ZERO
	if Input.is_key_pressed(KEY_W) or Input.is_key_pressed(KEY_UP):
		pan_vec.y += 1.0
	if Input.is_key_pressed(KEY_S) or Input.is_key_pressed(KEY_DOWN):
		pan_vec.y -= 1.0
	if Input.is_key_pressed(KEY_A) or Input.is_key_pressed(KEY_LEFT):
		pan_vec.x -= 1.0
	if Input.is_key_pressed(KEY_D) or Input.is_key_pressed(KEY_RIGHT):
		pan_vec.x += 1.0

	if edge_pan_enabled and not _rmb_down and not _mmb_down:
		var vp := get_viewport()
		if vp != null:
			var vr: Rect2 = vp.get_visible_rect()
			var mp: Vector2 = vp.get_mouse_position()
			var margin: float = 12.0
			if mp.x >= 0.0 and mp.y >= 0.0 and mp.x <= vr.size.x and mp.y <= vr.size.y:
				if mp.x < margin:
					pan_vec.x -= 1.0
				elif mp.x > vr.size.x - margin:
					pan_vec.x += 1.0
				if mp.y < margin:
					pan_vec.y += 1.0
				elif mp.y > vr.size.y - margin:
					pan_vec.y -= 1.0

	if pan_vec.length_squared() > 0.01:
		stop_follow()
		pan_vec = pan_vec.normalized()
		var speed: float = maxf(18.0, _cur_dist * 0.85) * _sens()
		var fwd := Vector2(-sin(_cur_yaw), -cos(_cur_yaw))
		var right := Vector2(cos(_cur_yaw), -sin(_cur_yaw))
		_target_xz += (right * pan_vec.x + fwd * pan_vec.y) * speed * delta
		_clamp_target()

	if Input.is_key_pressed(KEY_Q):
		_target_yaw += 1.4 * delta * _sens()
	if Input.is_key_pressed(KEY_E):
		_target_yaw -= 1.4 * delta * _sens()

	var t: float = 1.0 - exp(-delta * 10.0)
	_cur_target_xz = _cur_target_xz.lerp(_target_xz, t)
	_cur_dist = lerpf(_cur_dist, _target_dist, t)
	_cur_yaw = lerp_angle(_cur_yaw, _target_yaw, t)
	_cur_pitch = lerpf(_cur_pitch, _target_pitch, t)
	_apply_transform(false)


func _clamp_target() -> void:
	_target_xz.x = clampf(_target_xz.x, -400.0, _planet_w_m + 400.0)
	_target_xz.y = clampf(_target_xz.y, -400.0, _planet_h_m + 400.0)


func _ground_height_m(x: float, z: float) -> float:
	if _relief != null:
		return _relief.height_m(x, z, 4)
	if _field != null:
		return _field.height_m(x, z, 4)
	return TerrainField.WATER_SURFACE_M


func _apply_transform(_snap: bool) -> void:
	var ground_y: float = maxf(_ground_height_m(_cur_target_xz.x, _cur_target_xz.y), TerrainField.WATER_SURFACE_M)
	if _following:
		ground_y = _follow_world_pos.y + 0.8

	var pivot := Vector3(_cur_target_xz.x, ground_y, _cur_target_xz.y)
	var horiz: float = cos(_cur_pitch) * _cur_dist
	var vert: float = sin(_cur_pitch) * _cur_dist
	var offset := Vector3(sin(_cur_yaw) * horiz, vert, cos(_cur_yaw) * horiz)
	var cam_pos: Vector3 = pivot + offset

	if _field != null:
		var cam_ground: float = maxf(_ground_height_m(cam_pos.x, cam_pos.z), TerrainField.WATER_SURFACE_M)
		cam_pos.y = maxf(cam_pos.y, cam_ground + 3.2)

	near = clampf(_cur_dist * 0.002, 0.25, 16.0)
	far = maxf(260000.0, _cur_dist * 10.0)

	global_position = cam_pos
	look_at(pivot, Vector3.UP)


func _sens() -> float:
	var ml := Engine.get_main_loop() as SceneTree
	var gc: Node = ml.root.get_node_or_null("GameConfig") if ml != null else null
	return float(gc.camera_sensitivity) if gc != null else 1.0
