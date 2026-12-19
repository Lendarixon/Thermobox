class_name ObserverCamera
extends Camera3D

## Smooth KSP-style spherical god camera for the 3D Cubed-Sphere Planet:
## - Pan: WASD / Arrows / RMB drag (rotates across sphere surface)
## - Zoom: Mouse wheel (6 m above organism up to 36 km deep space)
## - Rotate/Tilt: Q/E or MMB drag
## - Follow: F to follow agent, Esc to release

signal follow_released

@export var edge_pan_enabled: bool = false
@export var min_dist: float = 6.0
@export var max_dist: float = 36000.0

var _field: TerrainField = null
var _relief: ObserverRelief = null
var _planet_w_m: float = 32000.0
var _planet_h_m: float = 32000.0

var _target_dir: Vector3 = Vector3(0.0, 0.35, 0.93).normalized()
var _target_dist: float = 22000.0
var _target_yaw: float = 0.45
var _target_pitch: float = 0.42

var _cur_dir: Vector3 = Vector3(0.0, 0.35, 0.93).normalized()
var _cur_dist: float = 22000.0
var _cur_yaw: float = 0.45
var _cur_pitch: float = 0.42

var _following: bool = false
var _follow_world_pos: Vector3 = Vector3.ZERO
var _rmb_down: bool = false
var _mmb_down: bool = false


func _ready() -> void:
	far = 260000.0
	near = 0.5
	_apply_transform(true)


func configure_planet(field: TerrainField, relief: ObserverRelief = null) -> void:
	_field = field
	_relief = relief
	_planet_w_m = float(field.world_w) * TerrainField.CELL_SIZE_M
	_planet_h_m = float(field.world_h) * TerrainField.CELL_SIZE_M
	max_dist = 36000.0


func get_cur_dist() -> float:
	return _cur_dist


func set_orbit_preset() -> void:
	_following = false
	if _relief != null:
		_target_dir = _relief.xz_to_unit_dir(_planet_w_m * 0.5, _planet_h_m * 0.5)
	_target_dist = 22000.0
	_target_yaw = 0.45
	_target_pitch = 0.35
	_snap_to_targets()


func set_globe_preset() -> void:
	_following = false
	if _relief != null:
		_target_dir = _relief.xz_to_unit_dir(_planet_w_m * 0.5, _planet_h_m * 0.5)
	_target_dist = 26000.0
	_target_yaw = 0.45
	_target_pitch = 0.28
	_snap_to_targets()


func set_regional_preset() -> void:
	_following = false
	if _relief != null:
		_target_dir = _relief.xz_to_unit_dir(_planet_w_m * 0.5, _planet_h_m * 0.5)
	_target_dist = 4200.0
	_target_yaw = 0.55
	_target_pitch = 0.48
	_snap_to_targets()


func set_close_preset(world_pos: Vector3, _sun_dir: Vector3 = Vector3.ZERO, dist_m: float = 20.0) -> void:
	_following = false
	if world_pos.length_squared() > 1.0:
		_target_dir = world_pos.normalized()
	_target_dist = clampf(dist_m, min_dist, max_dist)
	_target_yaw = 0.65
	_target_pitch = 0.38
	_snap_to_targets()


func start_follow(world_pos: Vector3) -> void:
	_following = true
	_follow_world_pos = world_pos
	if world_pos.length_squared() > 1.0:
		_target_dir = world_pos.normalized()
	_target_dist = clampf(_target_dist, 14.0, 28.0)
	_target_pitch = clampf(_target_pitch, 0.34, 0.65)


func update_follow_pos(world_pos: Vector3) -> void:
	if not _following or world_pos.length_squared() <= 1.0:
		return
	_follow_world_pos = world_pos
	_target_dir = world_pos.normalized()


func stop_follow() -> void:
	if _following:
		_following = false
		follow_released.emit()


func is_following() -> bool:
	return _following


func jump_to(world_pos: Vector3, dist: float = -1.0) -> void:
	if world_pos.length_squared() > 1.0:
		_target_dir = world_pos.normalized()
	if dist > 0.0:
		_target_dist = clampf(dist, min_dist, max_dist)


func snap_now() -> void:
	_snap_to_targets()


func _snap_to_targets() -> void:
	_cur_dir = _target_dir
	_cur_dist = _target_dist
	_cur_yaw = _target_yaw
	_cur_pitch = _target_pitch
	_apply_transform(true)


func _tangent_basis(up_dir: Vector3) -> Array[Vector3]:
	var ref: Vector3 = Vector3.FORWARD if absf(up_dir.y) > 0.96 else Vector3.UP
	var east: Vector3 = ref.cross(up_dir).normalized()
	var north: Vector3 = up_dir.cross(east).normalized()
	var right: Vector3 = (east * cos(_cur_yaw) - north * sin(_cur_yaw)).normalized()
	var fwd: Vector3 = (north * cos(_cur_yaw) + east * sin(_cur_yaw)).normalized()
	return [right, fwd]


func handle_input(event: InputEvent) -> bool:
	if event is InputEventMouseButton:
		var mb := event as InputEventMouseButton
		if mb.button_index == MOUSE_BUTTON_RIGHT:
			_rmb_down = mb.pressed
			return true
		elif mb.button_index == MOUSE_BUTTON_MIDDLE:
			_mmb_down = mb.pressed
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
			var ang_scale: float = (_cur_dist / ObserverRelief.PLANET_RADIUS_M) * 0.0018
			var tb: Array[Vector3] = _tangent_basis(_target_dir)
			_target_dir = (_target_dir - tb[0] * rel.x * ang_scale + tb[1] * rel.y * ang_scale).normalized()
			return true
		elif _mmb_down:
			_target_yaw -= rel.x * 0.0055
			_target_pitch = clampf(_target_pitch + rel.y * 0.0055, 0.16, 1.48)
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

	if pan_vec.length_squared() > 0.01:
		stop_follow()
		pan_vec = pan_vec.normalized()
		var ang_speed: float = clampf(_cur_dist / ObserverRelief.PLANET_RADIUS_M, 0.003, 1.4) * 0.9 * _sens()
		var tb: Array[Vector3] = _tangent_basis(_target_dir)
		_target_dir = (_target_dir + (tb[0] * pan_vec.x + tb[1] * pan_vec.y) * ang_speed * delta).normalized()

	if Input.is_key_pressed(KEY_Q):
		_target_yaw += 1.4 * delta * _sens()
	if Input.is_key_pressed(KEY_E):
		_target_yaw -= 1.4 * delta * _sens()

	var t: float = 1.0 - exp(-delta * 10.0)
	_cur_dir = _cur_dir.lerp(_target_dir, t).normalized()
	_cur_dist = lerpf(_cur_dist, _target_dist, t)
	_cur_yaw = lerp_angle(_cur_yaw, _target_yaw, t)
	_cur_pitch = lerpf(_cur_pitch, _target_pitch, t)
	_apply_transform(false)


func _apply_transform(_snap: bool) -> void:
	var h_m: float = _relief.sphere_height_m(_cur_dir, 4) if _relief != null else 0.0
	var surf_r: float = ObserverRelief.PLANET_RADIUS_M + maxf(h_m, 0.0)
	var pivot: Vector3 = _cur_dir * surf_r
	if _following and _follow_world_pos.length_squared() > 1.0:
		pivot = _follow_world_pos + _cur_dir * 0.8

	var tb: Array[Vector3] = _tangent_basis(_cur_dir)
	var right: Vector3 = tb[0]
	var fwd: Vector3 = tb[1]
	var horiz_dir: Vector3 = (-fwd * cos(_cur_yaw * 0.0) + right * 0.0).normalized()
	horiz_dir = (-fwd).normalized()
	var offset: Vector3 = (horiz_dir * cos(_cur_pitch) + _cur_dir * sin(_cur_pitch)).normalized() * _cur_dist
	var cam_pos: Vector3 = pivot + offset

	if _relief != null:
		var cam_dir: Vector3 = cam_pos.normalized()
		var cam_surf_r: float = ObserverRelief.PLANET_RADIUS_M + maxf(_relief.sphere_height_m(cam_dir, 2), 0.0)
		if cam_pos.length() < cam_surf_r + 3.2:
			cam_pos = cam_dir * (cam_surf_r + 3.2)

	near = clampf(_cur_dist * 0.002, 0.25, 25.0)
	far = maxf(260000.0, _cur_dist * 10.0)
	global_position = cam_pos
	look_at(pivot, _cur_dir)


func _sens() -> float:
	var ml := Engine.get_main_loop() as SceneTree
	var gc: Node = ml.root.get_node_or_null("GameConfig") if ml != null else null
	return float(gc.camera_sensitivity) if gc != null else 1.0
