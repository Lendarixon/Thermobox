class_name ObserverWeather
extends Node3D

## Physical weather layer for the Observer (H17).
##
## Polls `climate_overlay` on a fixed timer and renders:
## 1) Clouds: semi-transparent layer above cells, opacity from `q_cloud` via
##    Stephens (1978) optical depth tau = 3 * LWP / (2 * rho_w * r_e),
##    opacity = 1 - exp(-tau). Hidden if `q_cloud` is absent.
## 2) Fire: per-cell glow with brightness proportional to
##    (fire_heat_J / (area * dt_s)) / cell_solar_flux_W_m2, colored by Planck
##    blackbody spectrum at `fire_T_K` when present, or a dark char patch when
##    `fire_T_K` is absent.
## 3) Lightning: 0.15 s OmniLight3D flash at strike cells from `lightning`
##    chronicle events, energy proportional to flash energy / session max.

const RPC_INTERVAL_S: float = 1.0
const FLASH_DURATION_S: float = 0.15
const MAX_ACTIVE_FLASHES: int = 8
const SECONDS_PER_HOUR: float = 3600.0

# Physical constants for cloud optical depth (Stephens 1978, J. Atmos. Sci. 35, 2123):
#   tau = 3 * LWP / (2 * rho_w * r_e)
#   rho_w = 1000 kg/m^3 (liquid water density, SI)
#   r_e = 10 um = 10e-6 m (typical liquid cloud droplet effective radius;
#   Stephens 1978; Han et al. 1994, J. Climate 7, 465)
const RHO_WATER_KG_M3: float = 1000.0
const DROPLET_R_EFF_M: float = 10.0e-6

# CODATA 2018 exact constants for Planck blackbody radiance B_lambda(lambda, T)
const H_PLANCK_J_S: float = 6.62607015e-34
const C_LIGHT_M_S: float = 2.99792458e8
const K_BOLTZ_J_K: float = 1.380649e-23
const PLANCK_LAM_STEPS: int = 21 # 380..780 nm at 20 nm step

const CLOUD_ALTITUDE_M: float = 320.0
const FLASH_HEIGHT_M: float = 120.0
const FLASH_BASE_ENERGY: float = 16.0

var _field: TerrainField = null
var _relief: ObserverRelief = null
var _bridge: BridgeClient = null
var _rpc_supported: bool = true
var _inflight: bool = false
var _elapsed: float = 0.0

var _stellar_flux_W_m2: float = 1361.0
var _dt_s: float = 3600.0
var _insol: Array = []

var _quad_mesh: ArrayMesh = null
var _cloud_mm: MultiMesh = null
var _cloud_mmi: MultiMeshInstance3D = null
var _fire_mm: MultiMesh = null
var _fire_mmi: MultiMeshInstance3D = null

var _flashes: Array[Dictionary] = [] # {light: OmniLight3D, age: float, peak_energy: float}
var _seen_lightning: Dictionary = {}
var _backfill_done: bool = false
var _max_flash_energy_J: float = 0.0
var _last_tick: int = -1
## Cloud sheet is off in this build: the climate keeps whole-column condensate
## (q_cloud up to ~6 kg/m^2, tau ~ 900), so every cloudy cell is an opaque slab
## that hides the surface. Re-enable once condensate is resolved per layer.
var show_clouds: bool = false


func configure(field: TerrainField, bridge: BridgeClient, relief: ObserverRelief = null, ov: Dictionary = {}) -> void:
	_field = field
	_relief = relief
	_bridge = bridge
	_rpc_supported = true
	_inflight = false
	_elapsed = 0.0
	_last_tick = -1
	_backfill_done = false
	_seen_lightning.clear()
	_max_flash_energy_J = 0.0
	_clear_flashes()
	_cache_world_params(ov)
	_ensure_layers()
	if _cloud_mmi != null:
		_cloud_mmi.visible = false
	if _fire_mmi != null:
		_fire_mmi.visible = false


func _cache_world_params(ov: Dictionary) -> void:
	var planet: Dictionary = ov.get("planet", {}) as Dictionary
	var params: Dictionary = planet.get("params", {}) as Dictionary
	_stellar_flux_W_m2 = float(params.get("stellar_flux_W_m2", 1361.0))
	var day_h: float = float(params.get("day_length_h", 24.0))
	var tpd: float = maxf(1.0, float(ov.get("ticks_per_day", 24.0)))
	_dt_s = maxf(1.0, (day_h * SECONDS_PER_HOUR) / tpd)
	var terrain: Dictionary = ov.get("terrain", {}) as Dictionary
	var insol_v: Variant = terrain.get("insol", null)
	_insol = insol_v as Array if insol_v is Array else []


func _ensure_layers() -> void:
	if _quad_mesh == null:
		_quad_mesh = _build_unit_quad()
	if _cloud_mmi == null or not is_instance_valid(_cloud_mmi):
		_cloud_mm = MultiMesh.new()
		_cloud_mm.transform_format = MultiMesh.TRANSFORM_3D
		_cloud_mm.use_colors = true
		_cloud_mm.mesh = _quad_mesh
		_cloud_mm.instance_count = 0

		var cmat := ShaderMaterial.new()
		var csh := Shader.new()
		csh.code = """shader_type spatial;
render_mode blend_mix, depth_draw_never, cull_disabled, shadows_disabled;

varying vec2 v_uv;
varying vec4 v_col;

void vertex() {
	v_uv = UV;
	v_col = COLOR;
}

void fragment() {
	ALBEDO = v_col.rgb;
	ALPHA = clamp(v_col.a, 0.0, 1.0);
}
"""
		cmat.shader = csh
		_cloud_mmi = MultiMeshInstance3D.new()
		_cloud_mmi.name = "CloudLayer"
		_cloud_mmi.multimesh = _cloud_mm
		_cloud_mmi.material_override = cmat
		_cloud_mmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		_cloud_mmi.visible = false
		add_child(_cloud_mmi)

	if _fire_mmi == null or not is_instance_valid(_fire_mmi):
		_fire_mm = MultiMesh.new()
		_fire_mm.transform_format = MultiMesh.TRANSFORM_3D
		_fire_mm.use_colors = true
		_fire_mm.use_custom_data = true
		_fire_mm.mesh = _quad_mesh
		_fire_mm.instance_count = 0

		var fmat := ShaderMaterial.new()
		var fsh := Shader.new()
		fsh.code = """shader_type spatial;
render_mode blend_mix, depth_draw_never, cull_disabled, shadows_disabled;

varying vec2 v_uv;
varying vec4 v_col;
varying vec4 v_custom;

void vertex() {
	v_uv = UV;
	v_col = COLOR;
	v_custom = INSTANCE_CUSTOM;
}

void fragment() {
	vec2 e = min(v_uv, 1.0 - v_uv);
	float edge = smoothstep(0.0, 0.16, min(e.x, e.y));
	ALBEDO = v_col.rgb;
	EMISSION = v_col.rgb * v_custom.r;
	ALPHA = clamp(v_col.a * edge, 0.0, 1.0);
}
"""
		fmat.shader = fsh
		_fire_mmi = MultiMeshInstance3D.new()
		_fire_mmi.name = "FireLayer"
		_fire_mmi.multimesh = _fire_mm
		_fire_mmi.material_override = fmat
		_fire_mmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		_fire_mmi.visible = false
		add_child(_fire_mmi)


func _build_unit_quad() -> ArrayMesh:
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


func update(delta: float, _cam_pos: Vector3) -> void:
	_update_flashes(delta)
	if _field == null or _bridge == null or not _rpc_supported:
		return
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
		if err.contains("unknown RPC command") or err.contains("unknown command"):
			_rpc_supported = false
		return
	var data: Dictionary = resp.get("data", {}) as Dictionary
	if data.is_empty() or not bool(data.get("enabled", false)):
		if _cloud_mmi != null:
			_cloud_mmi.visible = false
		if _fire_mmi != null:
			_fire_mmi.visible = false
		return
	_apply_overlay(data)


func _apply_overlay(data: Dictionary) -> void:
	_ensure_layers()
	_last_tick = int(data.get("tick", _last_tick))
	var w: int = _field.world_w
	var h: int = _field.world_h
	var cell_m: float = TerrainField.CELL_SIZE_M
	var area_m2: float = cell_m * cell_m
	var basis := Basis.from_scale(Vector3(cell_m, 1.0, cell_m))

	# 1. Clouds from q_cloud via Stephens (1978) optical depth
	var q_grid: Array = _grid(data, "q_cloud") if show_clouds else []
	if q_grid.is_empty():
		_cloud_mm.instance_count = 0
		_cloud_mmi.visible = false
	else:
		var cloud_items: Array[Dictionary] = []
		var tau_coeff: float = 3.0 / (2.0 * RHO_WATER_KG_M3 * DROPLET_R_EFF_M)
		var rows_n: int = mini(q_grid.size(), h)
		for cy: int in range(rows_n):
			var qrow: Variant = q_grid[cy]
			if not (qrow is Array):
				continue
			var qa: Array = qrow as Array
			for cx: int in range(mini(qa.size(), w)):
				var lwp: float = maxf(0.0, float(qa[cx]))
				if lwp <= 0.0:
					continue
				var tau: float = tau_coeff * lwp
				var opacity: float = 1.0 - exp(-tau)
				if opacity <= 0.005:
					continue
				var x0: float = float(cx) * cell_m
				var z0: float = float(cy) * cell_m
				var gy: float = _ground_y(x0 + cell_m * 0.5, z0 + cell_m * 0.5)
				cloud_items.append({
					"pos": Vector3(x0, gy + CLOUD_ALTITUDE_M, z0),
					"alpha": clampf(opacity, 0.0, 1.0),
				})
		_cloud_mm.instance_count = cloud_items.size()
		for i: int in range(cloud_items.size()):
			var it: Dictionary = cloud_items[i]
			_cloud_mm.set_instance_transform(i, Transform3D(basis, it["pos"] as Vector3))
			_cloud_mm.set_instance_color(i, Color(0.95, 0.96, 0.98, float(it["alpha"])))
		_cloud_mmi.visible = cloud_items.size() > 0

	# 2. Fire: heat flux relative to cell solar flux, blackbody color at fire_T_K if present
	var fh_grid: Array = _grid(data, "fire_heat_J")
	var ft_grid: Array = _grid(data, "fire_T_K")
	if fh_grid.is_empty():
		_fire_mm.instance_count = 0
		_fire_mmi.visible = false
	else:
		var has_fire_T: bool = not ft_grid.is_empty()
		var fire_items: Array[Dictionary] = []
		var frows_n: int = mini(fh_grid.size(), h)
		for cy: int in range(frows_n):
			var frow: Variant = fh_grid[cy]
			if not (frow is Array):
				continue
			var fa: Array = frow as Array
			var trow: Variant = ft_grid[cy] if (has_fire_T and cy < ft_grid.size()) else null
			for cx: int in range(mini(fa.size(), w)):
				var heat_J: float = maxf(0.0, float(fa[cx]))
				if heat_J <= 0.0:
					continue
				var fire_flux_W_m2: float = heat_J / (area_m2 * _dt_s)
				var insol_f: float = _cell_insol(cx, cy)
				var cell_solar_W_m2: float = maxf(_stellar_flux_W_m2 * insol_f, 1.0)
				var rel_flux: float = fire_flux_W_m2 / cell_solar_W_m2
				var x0: float = float(cx) * cell_m
				var z0: float = float(cy) * cell_m
				var gy: float = _ground_y(x0 + cell_m * 0.5, z0 + cell_m * 0.5)
				var fire_T: float = _row_at(trow, cx) if has_fire_T else 0.0
				var col: Color
				var emit: float = 0.0
				if has_fire_T and fire_T > 0.0:
					col = _blackbody_srgb(fire_T)
					col.a = clampf(rel_flux, 0.15, 0.92)
					emit = clampf(rel_flux, 0.05, 8.0)
				else:
					# No fire_T_K in overlay: do not invent a flame color; draw dark char only.
					col = Color(0.05, 0.05, 0.05, clampf(rel_flux, 0.25, 0.85))
					emit = 0.0
				fire_items.append({
					"pos": Vector3(x0, gy + 2.5, z0),
					"col": col,
					"emit": emit,
				})
		_fire_mm.instance_count = fire_items.size()
		for i: int in range(fire_items.size()):
			var it: Dictionary = fire_items[i]
			_fire_mm.set_instance_transform(i, Transform3D(basis, it["pos"] as Vector3))
			_fire_mm.set_instance_color(i, it["col"] as Color)
			_fire_mm.set_instance_custom_data(i, Color(float(it["emit"]), 0.0, 0.0, 0.0))
		_fire_mmi.visible = fire_items.size() > 0


## Ingest `events_since` payload and trigger 0.15 s OmniLight3D flashes for new lightning events.
func ingest_events(evs: Array) -> void:
	if _field == null:
		return
	var is_initial: bool = not _backfill_done
	for ev_v: Variant in evs:
		if not (ev_v is Dictionary):
			continue
		var ev: Dictionary = ev_v as Dictionary
		var typ: String = String(ev.get("type", ev.get("kind", "")))
		if typ != "lightning":
			continue
		var tick_i: int = int(ev.get("tick", -1))
		var cell_i: int = int(ev.get("cell", -1))
		var key: String = "%d:%d" % [tick_i, cell_i]
		if _seen_lightning.has(key):
			continue
		_seen_lightning[key] = true
		var e_J: float = maxf(0.0, float(ev.get("energy_J", 0.0)))
		if e_J > _max_flash_energy_J:
			_max_flash_energy_J = e_J
		if not is_initial:
			var cx: int = int(ev.get("cx", 0))
			var cy: int = int(ev.get("cy", 0))
			var cell_m: float = TerrainField.CELL_SIZE_M
			var wx: float = float(ev.get("x_m", (float(cx) + 0.5) * cell_m))
			var wz: float = float(ev.get("z_m", (float(cy) + 0.5) * cell_m))
			_spawn_flash(wx, wz, e_J)
	_backfill_done = true
	if _seen_lightning.size() > 2048:
		_seen_lightning.clear()


func _spawn_flash(wx: float, wz: float, energy_J: float) -> void:
	if _flashes.size() >= MAX_ACTIVE_FLASHES:
		var oldest: Dictionary = _flashes.pop_front() as Dictionary
		var old_light: OmniLight3D = oldest.get("light", null) as OmniLight3D
		if old_light != null and is_instance_valid(old_light):
			old_light.queue_free()
	var gy: float = _ground_y(wx, wz)
	var rel_e: float = (energy_J / _max_flash_energy_J) if _max_flash_energy_J > 0.0 else 1.0
	var peak: float = FLASH_BASE_ENERGY * clampf(rel_e, 0.05, 1.0)
	var light := OmniLight3D.new()
	light.position = Vector3(wx, gy + FLASH_HEIGHT_M, wz)
	light.omni_range = TerrainField.CELL_SIZE_M * 1.8
	light.omni_attenuation = 1.0
	light.shadow_enabled = false
	light.light_color = Color(0.88, 0.93, 1.0, 1.0)
	light.light_energy = peak
	add_child(light)
	_flashes.append({"light": light, "age": 0.0, "peak_energy": peak})


func _update_flashes(delta: float) -> void:
	if _flashes.is_empty():
		return
	var keep: Array[Dictionary] = []
	for f: Dictionary in _flashes:
		var age: float = float(f["age"]) + delta
		var light: OmniLight3D = f["light"] as OmniLight3D
		if age >= FLASH_DURATION_S or light == null or not is_instance_valid(light):
			if light != null and is_instance_valid(light):
				light.queue_free()
			continue
		f["age"] = age
		var fade: float = 1.0 - (age / FLASH_DURATION_S)
		light.light_energy = float(f["peak_energy"]) * fade
		keep.append(f)
	_flashes = keep


func _clear_flashes() -> void:
	for f: Dictionary in _flashes:
		var light: OmniLight3D = f.get("light", null) as OmniLight3D
		if light != null and is_instance_valid(light):
			light.queue_free()
	_flashes.clear()


func _ground_y(wx: float, wz: float) -> float:
	if _relief != null:
		return maxf(_relief.height_m(wx, wz, 2), TerrainField.WATER_SURFACE_M)
	return TerrainField.WATER_SURFACE_M


func _cell_insol(cx: int, cy: int) -> float:
	if cy >= 0 and cy < _insol.size() and _insol[cy] is Array:
		var row: Array = _insol[cy] as Array
		if cx >= 0 and cx < row.size():
			return maxf(0.0, float(row[cx]))
	return 1.0


func _grid(data: Dictionary, key: String) -> Array:
	var g: Variant = data.get(key, null)
	return g as Array if g is Array else []


func _row_at(row: Variant, cx: int) -> float:
	if not (row is Array):
		return 0.0
	var a: Array = row as Array
	if cx < 0 or cx >= a.size():
		return 0.0
	return float(a[cx])


## Planck (1901) blackbody radiance convolved with Wyman, Sloan & Shirley (2013)
## CIE 1931 2-deg CMFs and converted via IEC 61966-2-1 XYZ -> sRGB matrix.
func _blackbody_srgb(T_K: float) -> Color:
	var T: float = maxf(200.0, T_K)
	var X: float = 0.0
	var Y: float = 0.0
	var Z: float = 0.0
	var dlam_nm: float = 400.0 / float(PLANCK_LAM_STEPS - 1)
	for i: int in range(PLANCK_LAM_STEPS):
		var lam_nm: float = 380.0 + float(i) * dlam_nm
		var lam_m: float = lam_nm * 1.0e-9
		var x_arg: float = clampf((H_PLANCK_J_S * C_LIGHT_M_S) / (lam_m * K_BOLTZ_J_K * T), 1.0e-6, 700.0)
		var b_lam: float = (2.0 * H_PLANCK_J_S * C_LIGHT_M_S * C_LIGHT_M_S) / (pow(lam_m, 5.0) * (exp(x_arg) - 1.0))

		var t1: float = (lam_nm - 442.0) * (0.0624 if lam_nm < 442.0 else 0.0374)
		var t2: float = (lam_nm - 599.8) * (0.0264 if lam_nm < 599.8 else 0.0323)
		var t3: float = (lam_nm - 501.1) * (0.0490 if lam_nm < 501.1 else 0.0382)
		var xb: float = 0.362 * exp(-0.5 * t1 * t1) + 1.056 * exp(-0.5 * t2 * t2) - 0.065 * exp(-0.5 * t3 * t3)

		var u1: float = (lam_nm - 568.8) * (0.0213 if lam_nm < 568.8 else 0.0247)
		var u2: float = (lam_nm - 530.9) * (0.0613 if lam_nm < 530.9 else 0.0322)
		var yb: float = 0.821 * exp(-0.5 * u1 * u1) + 0.286 * exp(-0.5 * u2 * u2)

		var v1: float = (lam_nm - 437.0) * (0.0845 if lam_nm < 437.0 else 0.0278)
		var v2: float = (lam_nm - 459.0) * (0.0385 if lam_nm < 459.0 else 0.0725)
		var zb: float = 1.217 * exp(-0.5 * v1 * v1) + 0.681 * exp(-0.5 * v2 * v2)

		var w_trap: float = 0.5 if (i == 0 or i == PLANCK_LAM_STEPS - 1) else 1.0
		X += b_lam * xb * w_trap * dlam_nm
		Y += b_lam * yb * w_trap * dlam_nm
		Z += b_lam * zb * w_trap * dlam_nm

	var norm: float = maxf(1.0e-30, Y)
	var xn: float = X / norm
	var yn: float = Y / norm
	var zn: float = Z / norm

	var r_lin: float = maxf(0.0,  3.2404542 * xn - 1.5371385 * yn - 0.4985314 * zn)
	var g_lin: float = maxf(0.0, -0.9692660 * xn + 1.8760108 * yn + 0.0415560 * zn)
	var b_lin: float = maxf(0.0,  0.0556434 * xn - 0.2040259 * yn + 1.0572252 * zn)
	var mx: float = maxf(r_lin, maxf(g_lin, b_lin))
	if mx > 1.0:
		r_lin /= mx
		g_lin /= mx
		b_lin /= mx
	return Color(_srgb_gamma(r_lin), _srgb_gamma(g_lin), _srgb_gamma(b_lin), 1.0)


func _srgb_gamma(c: float) -> float:
	var v: float = clampf(c, 0.0, 1.0)
	return (12.92 * v) if v <= 0.0031308 else (1.055 * pow(v, 1.0 / 2.4) - 0.055)
