class_name ObserverDeposits
extends Node3D

## Physical deposited-matter pile layer for the Observer (B3).
##
## Polls the `deposits` RPC every REFRESH_TICK_INTERVAL simulation ticks
## (silently degrades if the server does not expose `deposits`) and renders
## each non-empty cell deposit slot as a cone of repose:
## - Volume V = mass_kg / density_kg_m3
## - Angle of repose theta from cohesion in [0, 1]:
##   dry cohesionless sand ~32 deg (Al-Hashemi & Al-Amoudi 2018, Powder Technol. 330:397),
##   cohesive/cemented material steeper up to 65 deg.
## - Cone geometry: V = (1/3) * pi * r^3 * tan(theta) => r = (3V / (pi * tan(theta)))^(1/3),
##   h = r * tan(theta).
## - Deterministic sub-cell position from hash(cx, cy, cid).
## - Albedo from `color_rgb` (sRGB directly, no manual pow 2.2).
## - Thermal glow via Planck blackbody (`ObserverWeather._blackbody_srgb`) when
##   deposit `T_K` exceeds the cell's air temperature, scaled by Stefan-Boltzmann
##   radiative excess relative to host star flux.

const ObserverWeatherScript := preload("res://scripts/observer/ObserverWeather.gd")

const REFRESH_TICK_INTERVAL: int = 4

# Angle of repose bounds (Al-Hashemi & Al-Amoudi 2018, Powder Technol. 330:397-417):
# dry granular sand ~30-35 deg (32 deg midpoint); cohesive/interlocking up to ~65 deg.
const ANGLE_REPOSE_LOOSE_DEG: float = 32.0
const ANGLE_REPOSE_COHESIVE_DEG: float = 65.0

# CODATA 2018 Stefan-Boltzmann constant sigma = 5.670374419e-8 W m^-2 K^-4
const STEFAN_BOLTZMANN_W_M2_K4: float = 5.670374419e-8
const CONE_SIDES: int = 16

var _field: TerrainField = null
var _relief: ObserverRelief = null
var _bridge: BridgeClient = null
var _weather_helper: ObserverWeatherScript = null

var _rpc_supported: bool = true
var _inflight: bool = false
var _last_fetch_tick: int = -1
var _stellar_flux_W_m2: float = 1361.0

var _cone_mesh: ArrayMesh = null
var _mm: MultiMesh = null
var _mmi: MultiMeshInstance3D = null


func configure(field: TerrainField, bridge: BridgeClient, relief: ObserverRelief = null, ov: Dictionary = {}) -> void:
	_field = field
	_relief = relief
	_bridge = bridge
	_rpc_supported = true
	_inflight = false
	_last_fetch_tick = -1

	var planet: Dictionary = ov.get("planet", {}) as Dictionary
	var params: Dictionary = planet.get("params", {}) as Dictionary
	_stellar_flux_W_m2 = maxf(1.0, float(params.get("stellar_flux_W_m2", 1361.0)))

	_ensure_layer()
	if _mmi != null:
		_mmi.visible = false
	if _mm != null:
		_mm.instance_count = 0

	on_sim_tick(int(ov.get("tick", 0)))


func on_sim_tick(tick: int) -> void:
	if _field == null or _bridge == null or not _rpc_supported:
		return
	if not _bridge.is_bridge_ready():
		return
	if _inflight:
		return
	if _last_fetch_tick >= 0 and (tick - _last_fetch_tick) < REFRESH_TICK_INTERVAL:
		return
	_last_fetch_tick = tick
	_inflight = true
	_bridge.request("deposits", {}, _on_deposits)


func _on_deposits(resp: Dictionary) -> void:
	_inflight = false
	if not bool(resp.get("ok", false)):
		var err: String = String(resp.get("error", ""))
		if err.contains("unknown RPC command") or err.contains("unknown command") or err.contains("ValueError"):
			_rpc_supported = false
		return
	var data: Variant = resp.get("data", null)
	var items: Array = []
	if data is Array:
		items = data as Array
	elif data is Dictionary:
		var d: Dictionary = data as Dictionary
		var v: Variant = d.get("deposits", d.get("items", []))
		if v is Array:
			items = v as Array
	_apply_deposits(items)


func _ensure_layer() -> void:
	if _weather_helper == null:
		_weather_helper = ObserverWeatherScript.new()
	if _cone_mesh == null:
		_cone_mesh = _build_unit_cone(CONE_SIDES)
	if _mmi == null or not is_instance_valid(_mmi):
		_mm = MultiMesh.new()
		_mm.transform_format = MultiMesh.TRANSFORM_3D
		_mm.use_colors = true
		_mm.use_custom_data = true
		_mm.mesh = _cone_mesh
		_mm.instance_count = 0

		var mat := ShaderMaterial.new()
		var sh := Shader.new()
		sh.code = """shader_type spatial;
render_mode blend_mix, cull_back;

varying vec4 v_col;
varying vec4 v_custom;

void vertex() {
	v_col = COLOR;
	v_custom = INSTANCE_CUSTOM;
}

void fragment() {
	ALBEDO = v_col.rgb;
	ROUGHNESS = 0.88;
	METALLIC = 0.02;
	EMISSION = v_custom.rgb * v_custom.a;
}
"""
		mat.shader = sh
		_mmi = MultiMeshInstance3D.new()
		_mmi.name = "DepositsLayer"
		_mmi.multimesh = _mm
		_mmi.material_override = mat
		_mmi.visible = false
		add_child(_mmi)


func _build_unit_cone(sides: int) -> ArrayMesh:
	var verts := PackedVector3Array()
	var norms := PackedVector3Array()
	var idx := PackedInt32Array()
	var apex := Vector3(0.0, 1.0, 0.0)
	var v_idx: int = 0
	for i: int in range(sides):
		var a0: float = float(i) * TAU / float(sides)
		var a1: float = float(i + 1) * TAU / float(sides)
		var p0 := Vector3(cos(a0), 0.0, sin(a0))
		var p1 := Vector3(cos(a1), 0.0, sin(a1))
		var n: Vector3 = (p1 - apex).cross(p0 - apex).normalized()
		verts.append(apex)
		verts.append(p1)
		verts.append(p0)
		norms.append(n)
		norms.append(n)
		norms.append(n)
		idx.append(v_idx)
		idx.append(v_idx + 1)
		idx.append(v_idx + 2)
		v_idx += 3
	var arr: Array = []
	arr.resize(Mesh.ARRAY_MAX)
	arr[Mesh.ARRAY_VERTEX] = verts
	arr[Mesh.ARRAY_NORMAL] = norms
	arr[Mesh.ARRAY_INDEX] = idx
	var m := ArrayMesh.new()
	m.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arr)
	return m


func _apply_deposits(items: Array) -> void:
	_ensure_layer()
	if items.is_empty():
		_mm.instance_count = 0
		_mmi.visible = false
		return

	var valid: Array[Dictionary] = []
	var cell_m: float = TerrainField.CELL_SIZE_M
	var max_r_m: float = cell_m * 0.45

	for it_v: Variant in items:
		if not (it_v is Dictionary):
			continue
		var it: Dictionary = it_v as Dictionary
		var mass_kg: float = float(it.get("mass_kg", 0.0))
		var rho: float = float(it.get("density_kg_m3", 0.0))
		if mass_kg <= 0.0 or rho <= 0.0:
			continue
		var vol_m3: float = mass_kg / rho
		var coh: float = clampf(float(it.get("cohesion", 0.0)), 0.0, 1.0)
		var theta_rad: float = deg_to_rad(lerpf(ANGLE_REPOSE_LOOSE_DEG, ANGLE_REPOSE_COHESIVE_DEG, coh))
		var tan_theta: float = maxf(tan(theta_rad), 1e-4)
		var r_m: float = minf(pow((3.0 * vol_m3) / (PI * tan_theta), 1.0 / 3.0), max_r_m)
		var h_m: float = r_m * tan_theta
		if r_m <= 1e-4 or h_m <= 1e-4:
			continue

		var cx: int = int(it.get("cx", 0))
		var cy: int = int(it.get("cy", 0))
		var cid: int = int(it.get("cid", 0))
		var ux: float = 0.15 + 0.70 * TerrainField._hash_unit(cx, cy, cid * 2654435761 + 17)
		var uz: float = 0.15 + 0.70 * TerrainField._hash_unit(cx, cy, cid * 2246822519 + 53)
		var wx: float = (float(cx) + ux) * cell_m
		var wz: float = (float(cy) + uz) * cell_m
		var gy: float = _ground_y(wx, wz)

		var col := Color(0.5, 0.5, 0.5, 1.0)
		var rgb_v: Variant = it.get("color_rgb", null)
		if rgb_v is Array and (rgb_v as Array).size() >= 3:
			var rgb: Array = rgb_v as Array
			col = Color(clampf(float(rgb[0]), 0.0, 1.0), clampf(float(rgb[1]), 0.0, 1.0), clampf(float(rgb[2]), 0.0, 1.0), 1.0)

		var glow_col := Color(0.0, 0.0, 0.0, 1.0)
		var emit_strength: float = 0.0
		var t_k: float = float(it.get("T_K", 0.0))
		var t_air: float = _field._cell_temp(cx, cy) if _field != null else NAN
		if t_k > 0.0 and not is_nan(t_air) and t_k > t_air:
			glow_col = _weather_helper._blackbody_srgb(t_k)
			var rad_excess: float = STEFAN_BOLTZMANN_W_M2_K4 * (pow(t_k, 4.0) - pow(maxf(t_air, 0.0), 4.0))
			emit_strength = clampf(rad_excess / _stellar_flux_W_m2, 0.0, 8.0)

		valid.append({
			"xform": Transform3D(Basis.from_scale(Vector3(r_m, h_m, r_m)), Vector3(wx, gy, wz)),
			"col": col,
			"custom": Color(glow_col.r, glow_col.g, glow_col.b, emit_strength),
		})

	_mm.instance_count = valid.size()
	for i: int in range(valid.size()):
		var v: Dictionary = valid[i]
		_mm.set_instance_transform(i, v["xform"] as Transform3D)
		_mm.set_instance_color(i, v["col"] as Color)
		_mm.set_instance_custom_data(i, v["custom"] as Color)
	_mmi.visible = valid.size() > 0


func _ground_y(wx: float, wz: float) -> float:
	if _relief != null:
		return _relief.height_m(wx, wz, 4)
	if _field != null:
		return _field.height_m(wx, wz, 4)
	return TerrainField.WATER_SURFACE_M


func _exit_tree() -> void:
	if _weather_helper != null:
		_weather_helper.free()
		_weather_helper = null
