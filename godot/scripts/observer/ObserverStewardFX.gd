class_name ObserverStewardFX
extends Node3D

## 3D targeting reticle & expanding shockwave pulse pool for Steward tools.

var _cursor: MeshInstance3D = null
var _cursor_mat: StandardMaterial3D = null
var _pulses: Array[Dictionary] = []
var _ring_mesh: TorusMesh = null


func _ready() -> void:
	_ring_mesh = TorusMesh.new()
	_ring_mesh.inner_radius = 16.0
	_ring_mesh.outer_radius = 20.0
	_ring_mesh.rings = 28
	_ring_mesh.ring_segments = 8

	_cursor_mat = StandardMaterial3D.new()
	_cursor_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	_cursor_mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	_cursor_mat.cull_mode = BaseMaterial3D.CULL_DISABLED
	_cursor_mat.no_depth_test = true
	_cursor_mat.albedo_color = Color(0.25, 0.92, 0.65, 0.85)

	_cursor = MeshInstance3D.new()
	_cursor.name = "StewardCursor"
	_cursor.mesh = _ring_mesh
	_cursor.material_override = _cursor_mat
	_cursor.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_cursor.visible = false
	add_child(_cursor)


func _orient_to_sphere(node: Node3D, world_pos: Vector3) -> void:
	var up: Vector3 = world_pos.normalized() if world_pos.length_squared() > 1.0 else Vector3.UP
	var ref: Vector3 = Vector3.FORWARD if absf(up.y) > 0.96 else Vector3.UP
	var right: Vector3 = ref.cross(up).normalized()
	var fwd: Vector3 = up.cross(right).normalized()
	node.basis = Basis(right, up, fwd)
	node.global_position = world_pos + up * 2.0


func set_cursor(world_pos: Vector3, valid: bool, color: Color) -> void:
	if _cursor == null:
		return
	_cursor.visible = true
	_orient_to_sphere(_cursor, world_pos)
	var col: Color = color if valid else Color(0.95, 0.25, 0.25, 0.85)
	_cursor_mat.albedo_color = Color(col.r, col.g, col.b, 0.85)


func hide_cursor() -> void:
	if _cursor != null:
		_cursor.visible = false


func spawn_pulse(world_pos: Vector3, color: Color) -> void:
	var mat := StandardMaterial3D.new()
	mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	mat.cull_mode = BaseMaterial3D.CULL_DISABLED
	mat.no_depth_test = true
	mat.albedo_color = Color(color.r, color.g, color.b, 0.95)

	var mi := MeshInstance3D.new()
	mi.mesh = _ring_mesh
	mi.material_override = mat
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(mi)
	_orient_to_sphere(mi, world_pos)
	_pulses.append({"node": mi, "mat": mat, "age": 0.0, "dur": 0.85, "color": color})


func _process(delta: float) -> void:
	if _cursor != null and _cursor.visible:
		var s: float = 1.0 + 0.08 * sin(float(Time.get_ticks_msec()) * 0.006)
		_cursor.scale = Vector3(s, 1.0, s)
	if _pulses.is_empty():
		return
	var keep: Array[Dictionary] = []
	for p: Dictionary in _pulses:
		var age: float = float(p["age"]) + delta
		var dur: float = float(p["dur"])
		var mi: MeshInstance3D = p["node"] as MeshInstance3D
		if age >= dur or mi == null or not is_instance_valid(mi):
			if mi != null and is_instance_valid(mi):
				mi.queue_free()
			continue
		var t: float = age / dur
		var sc: float = lerpf(0.6, 5.5, 1.0 - pow(1.0 - t, 2.0))
		mi.scale = Vector3(sc, 1.0, sc)
		var mat: StandardMaterial3D = p["mat"] as StandardMaterial3D
		var col: Color = p["color"] as Color
		mat.albedo_color = Color(col.r, col.g, col.b, (1.0 - t) * 0.90)
		p["age"] = age
		keep.append(p)
	_pulses = keep
