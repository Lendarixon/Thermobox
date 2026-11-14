class_name ObserverWeather
extends Node3D

## Climate layer for the Observer (W23).
##
## Reads the bridge's `climate_overlay` RPC (W22) and paints one quad per
## simulation cell: cloud condensate, precipitation, fire heat and lightning
## flash energy, mapped to colour + alpha by `observer_weather.gdshader`.
## The RPC is optional: if the server has no climate (flag off, or an older
## server that does not know the command) the layer stays empty and the
## observer is unchanged. Nothing here invents weather.

const RPC_INTERVAL_S: float = 0.45
const FADE_S: float = 0.35

var _field: TerrainField = null
var _relief: ObserverRelief = null
var _bridge: BridgeClient = null
var _rpc_supported: bool = true
var _enabled: bool = false

var _mesh: ArrayMesh = null
var _mmi: MultiMeshInstance3D = null
var _mm: MultiMesh = null
var _mat: ShaderMaterial = null

var _elapsed: float = 0.0
var _inflight: bool = false
var _last_tick: int = -1
var _last_energy_J: float = 0.0
var _flash_decay: float = 0.0

# Scales used by the shader; also reported by `describe()` for the legend.
var _cloud_sat: float = 1.0e-4
var _precip_sat_mm: float = 2.0
var _fire_sat_J: float = 2.0e8
var _flash_sat_J: float = 5.0e8


func configure(field: TerrainField, bridge: BridgeClient, relief: ObserverRelief = null) -> void:
	_field = field
	_relief = relief
	_bridge = bridge
	_rpc_supported = true
	_enabled = false
	_elapsed = 0.0
	_last_tick = -1
	_ensure_layer()


func _ensure_layer() -> void:
	if _mmi != null and is_instance_valid(_mmi):
		return
	_mesh = _build_unit_quad()
	_mm = MultiMesh.new()
	_mm.transform_format = MultiMesh.TRANSFORM_3D
	_mm.use_colors = true
	_mm.mesh = _mesh
	_mm.instance_count = 0

	_mat = ShaderMaterial.new()
	_mat.shader = load("res://shaders/observer_weather.gdshader")
	_mat.set_shader_parameter("u_cloud_sat", _cloud_sat)
	_mat.set_shader_parameter("u_precip_sat_mm", _precip_sat_mm)
	_mat.set_shader_parameter("u_fire_sat_J", _fire_sat_J)
	_mat.set_shader_parameter("u_flash_sat_J", _flash_sat_J)
	_mat.set_shader_parameter("u_cloud_lift_m", 380.0)

	_mmi = MultiMeshInstance3D.new()
	_mmi.name = "ClimateLayer"
	_mmi.multimesh = _mm
	_mmi.material_override = _mat
	_mmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_mmi.visible = false
	add_child(_mmi)


func _build_unit_quad() -> ArrayMesh:
	# Unit quad in x/z with UV 0..1; scaled per instance to the cell edge.
	var verts := PackedVector3Array([
		Vector3(0.0, 0.0, 0.0), Vector3(1.0, 0.0, 0.0),
		Vector3(1.0, 0.0, 1.0), Vector3(0.0, 0.0, 1.0),
	])
	var norms := PackedVector3Array([
		Vector3.UP, Vector3.UP, Vector3.UP, Vector3.UP,
	])
	var uvs := PackedVector2Array([
		Vector2(0.0, 0.0), Vector2(1.0, 0.0), Vector2(1.0, 1.0), Vector2(0.0, 1.0),
	])
	var idx := PackedInt32Array([0, 1, 2, 0, 2, 3])
	var arr: Array = []
	arr.resize(Mesh.ARRAY_MAX)
	arr[Mesh.ARRAY_VERTEX] = verts
	arr[Mesh.ARRAY_NORMAL] = norms
	arr[Mesh.ARRAY_TEX_UV] = uvs
	arr[Mesh.ARRAY_INDEX] = idx
	var m := ArrayMesh.new()
	m.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arr)
	return m


func is_active() -> bool:
	return _enabled and _mm != null and _mm.instance_count > 0


## Called once per frame from Observer._process.
func update(delta: float, cam_pos: Vector3) -> void:
	if _field == null or _bridge == null or not _rpc_supported:
		return
	_flash_decay = maxf(0.0, _flash_decay - delta / maxf(FADE_S, 0.01))
	_apply_flash_boost()
	if not _bridge.is_bridge_ready():
		return
	_elapsed += delta
	if _inflight or _elapsed < RPC_INTERVAL_S:
		return
	_elapsed = 0.0
	_inflight = true
	_bridge.request("climate_overlay", {}, _on_overlay)


func _on_overlay(resp: Dictionary) -> void:
	_inflight = false
	if not bool(resp.get("ok", false)):
		var err: String = String(resp.get("error", ""))
		# Older servers: no such command. Stop asking, keep rendering nothing.
		if err.contains("unknown RPC command") or err.contains("unknown command"):
			_rpc_supported = false
		return
	var data: Dictionary = resp.get("data", {}) as Dictionary
	if data.is_empty() or not bool(data.get("enabled", false)):
		_enabled = false
		if _mmi != null:
			_mmi.visible = false
		return
	_build_from_overlay(data)


func _grid(data: Dictionary, key: String) -> Array:
	var g: Variant = data.get(key, null)
	return g as Array if g is Array else []


func _build_from_overlay(data: Dictionary) -> void:
	_ensure_layer()
	var q_grid: Array = _grid(data, "q_cloud")
	var p_grid: Array = _grid(data, "precip_mm")
	var f_grid: Array = _grid(data, "fire_heat_J")
	var fl_grid: Array = _grid(data, "flash_energy_J")
	if q_grid.is_empty():
		_enabled = false
		_mmi.visible = false
		return

	var h: int = mini(q_grid.size(), _field.world_h)
	var w: int = _field.world_w
	var cell_m: float = TerrainField.CELL_SIZE_M
	var items: Array[Dictionary] = []
	var energy_J: float = 0.0

	for cy: int in range(h):
		var qrow: Variant = q_grid[cy]
		if not (qrow is Array):
			continue
		var prow: Variant = p_grid[cy] if cy < p_grid.size() else null
		var frow: Variant = f_grid[cy] if cy < f_grid.size() else null
		var flrow: Variant = fl_grid[cy] if cy < fl_grid.size() else null
		var qa: Array = qrow as Array
		for cx: int in range(mini(qa.size(), w)):
			var q: float = float(qa[cx])
			var p: float = _row_at(prow, cx)
			var f: float = _row_at(frow, cx)
			var fl: float = _row_at(flrow, cx)
			energy_J += fl
			# Only cells with something to show cost an instance.
			if q <= 0.0 and p <= 0.0 and f <= 0.0 and fl <= 0.0:
				continue
			var x0: float = float(cx) * cell_m
			var z0: float = float(cy) * cell_m
			var y: float = TerrainField.WATER_SURFACE_M
			if _relief != null:
				y = maxf(_relief.height_m(x0 + cell_m * 0.5, z0 + cell_m * 0.5, 2), TerrainField.WATER_SURFACE_M)
			items.append({
				"pos": Vector3(x0, y + 2.0, z0),
				"q": maxf(q, 0.0),
				"p": maxf(p, 0.0),
				"f": maxf(f, 0.0),
				"fl": maxf(fl, 0.0),
			})

	# A strike is an event, not a standing field: when the strike energy in the
	# overlay jumps, hold a flash for FADE_S seconds on the cells that carry it.
	if energy_J > 0.0 and energy_J > _last_energy_J:
		_flash_decay = 1.0
	_last_energy_J = energy_J

	_mm.instance_count = items.size()
	var basis := Basis.from_scale(Vector3(cell_m, 1.0, cell_m))
	for i: int in range(items.size()):
		var it: Dictionary = items[i]
		_mm.set_instance_transform(i, Transform3D(basis, it["pos"] as Vector3))
		var fl: float = float(it["fl"]) * clampf(_flash_decay, 0.0, 1.0)
		_mm.set_instance_color(i, Color(float(it["q"]), float(it["p"]), float(it["f"]), fl))
	_enabled = items.size() > 0
	_mmi.visible = _enabled
	_last_tick = int(data.get("tick", _last_tick))


## Re-apply the flash envelope without re-fetching: the shader alpha is the
## only thing that changes while a strike fades.
func _apply_flash_boost() -> void:
	if _mat == null:
		return
	_mat.set_shader_parameter("u_flash_alpha", 0.95 * clampf(_flash_decay, 0.0, 1.0))


func _row_at(row: Variant, cx: int) -> float:
	if not (row is Array):
		return 0.0
	var a: Array = row as Array
	if cx < 0 or cx >= a.size():
		return 0.0
	return float(a[cx])


## Human-readable state for the HUD legend / tests.
func describe() -> Dictionary:
	return {
		"supported": _rpc_supported,
		"active": is_active(),
		"cells": _mm.instance_count if _mm != null else 0,
		"tick": _last_tick,
		"cloud_sat": _cloud_sat,
		"precip_sat_mm": _precip_sat_mm,
	}
