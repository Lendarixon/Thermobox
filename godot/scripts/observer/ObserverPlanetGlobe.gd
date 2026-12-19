class_name ObserverPlanetGlobe
extends Node3D

## KSP-style Scaled-Space 3D Spherical Planet Globe + Rayleigh Atmosphere Shell
## + Orbital Biosphere Pins. Smoothly takes over when the camera zooms out >19 km.

const GLOBE_RADIUS_M: float = 11500.0
const TEX_W: int = 256
const TEX_H: int = 128

var _field: TerrainField = null
var _relief: ObserverRelief = null
var _planet_w_m: float = 32000.0
var _planet_h_m: float = 32000.0

var _globe_mi: MeshInstance3D = null
var _globe_mat: ShaderMaterial = null
var _atmo_mi: MeshInstance3D = null
var _atmo_mat: ShaderMaterial = null
var _pins_mmi: MultiMeshInstance3D = null
var _pins_mm: MultiMesh = null
var _pins_mat: StandardMaterial3D = null

var _albedo_tex: ImageTexture = null
var _height_tex: ImageTexture = null


func _ready() -> void:
	_ensure_initialized()


func _ensure_initialized() -> void:
	if _globe_mi != null and is_instance_valid(_globe_mi):
		return

	var sphere := SphereMesh.new()
	sphere.radius = GLOBE_RADIUS_M
	sphere.height = GLOBE_RADIUS_M * 2.0
	sphere.radial_segments = 96
	sphere.rings = 48

	_globe_mat = ShaderMaterial.new()
	_globe_mat.shader = load("res://shaders/observer_globe.gdshader") as Shader

	_globe_mi = MeshInstance3D.new()
	_globe_mi.name = "PlanetGlobeMesh"
	_globe_mi.mesh = sphere
	_globe_mi.material_override = _globe_mat
	_globe_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(_globe_mi)

	var atmo_sphere := SphereMesh.new()
	atmo_sphere.radius = GLOBE_RADIUS_M * 1.045
	atmo_sphere.height = GLOBE_RADIUS_M * 2.09
	atmo_sphere.radial_segments = 64
	atmo_sphere.rings = 32

	_atmo_mat = ShaderMaterial.new()
	_atmo_mat.shader = load("res://shaders/observer_atmo_shell.gdshader") as Shader

	_atmo_mi = MeshInstance3D.new()
	_atmo_mi.name = "AtmosphereShell"
	_atmo_mi.mesh = atmo_sphere
	_atmo_mi.material_override = _atmo_mat
	_atmo_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(_atmo_mi)

	_pins_mm = MultiMesh.new()
	_pins_mm.transform_format = MultiMesh.TRANSFORM_3D
	_pins_mm.use_colors = true
	var pin_mesh := SphereMesh.new()
	pin_mesh.radius = 120.0
	pin_mesh.height = 240.0
	pin_mesh.radial_segments = 8
	pin_mesh.rings = 4
	_pins_mm.mesh = pin_mesh
	_pins_mm.instance_count = 0

	_pins_mat = StandardMaterial3D.new()
	_pins_mat.vertex_color_use_as_albedo = true
	_pins_mat.vertex_color_is_srgb = true
	_pins_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED

	_pins_mmi = MultiMeshInstance3D.new()
	_pins_mmi.name = "OrbitalBiospherePins"
	_pins_mmi.multimesh = _pins_mm
	_pins_mmi.material_override = _pins_mat
	_pins_mmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(_pins_mmi)
	visible = false


func configure(field: TerrainField, relief: ObserverRelief, ov_data: Dictionary) -> void:
	_ensure_initialized()
	_field = field
	_relief = relief
	_planet_w_m = float(field.world_w) * TerrainField.CELL_SIZE_M
	_planet_h_m = float(field.world_h) * TerrainField.CELL_SIZE_M
	position = Vector3(_planet_w_m * 0.5, 0.0, _planet_h_m * 0.5)
	_bake_planet_textures(ov_data)


func _bake_planet_textures(ov_data: Dictionary) -> void:
	if _field == null or _relief == null:
		return
	var alb_img := Image.create(TEX_W, TEX_H, false, Image.FORMAT_RGBA8)
	var hgt_img := Image.create(TEX_W, TEX_H, false, Image.FORMAT_RGBA8)
	var solv_f: String = ObserverRelief.extract_solvent_formula(ov_data)
	var pal: Dictionary = ObserverRelief.solvent_palette(solv_f)
	var shallow_c: Color = pal["shallow"] as Color
	var deep_c: Color = pal["deep"] as Color
	var ice_c: Color = _field._solvent_ice_col if _field._has_solvent_ice_col else (pal["ice"] as Color)
	var seed_i: int = _field.world_seed

	for py: int in range(TEX_H):
		var v: float = float(py) / float(TEX_H - 1)
		var lat: float = (0.5 - v) * PI
		var cos_lat: float = cos(lat)
		var sin_lat: float = sin(lat)
		var polar_f: float = ObserverRelief.smoothstep_f(0.68, 0.90, absf(sin_lat))
		for px: int in range(TEX_W):
			var u: float = float(px) / float(TEX_W - 1)
			var lon: float = u * TAU
			# 3D sphere point for seamless longitude wrapping (zero UV seam!)
			var nx: float = cos_lat * cos(lon)
			var ny: float = sin_lat
			var nz: float = cos_lat * sin(lon)

			# Blend simulation continents (centered in prime hemisphere) + 3D spherical tectonic noise
			# so the ENTIRE 360-degree globe is covered in realistic continents, archipelagos, and oceans!
			var sim_x: float = clampf(u * _planet_w_m, 0.0, _planet_w_m - 1.0)
			var sim_z: float = clampf(v * _planet_h_m, 0.0, _planet_h_m - 1.0)
			var sim_h: float = _relief.height_m(sim_x, sim_z, 2)
			var sim_rel: float = sim_h - TerrainField.WATER_SURFACE_M

			var n_macro: float = TerrainField._value_noise2(nx * 2.4 + nz * 1.3, ny * 2.4 - nz * 1.1, seed_i + 101)
			var n_mid: float = TerrainField._value_noise2(nx * 5.8 - ny * 2.1, nz * 5.8 + nx * 1.7, seed_i + 313)
			var n_ridge: float = 1.0 - absf(TerrainField._value_noise2(nx * 9.5, nz * 9.5 + ny * 4.0, seed_i + 709))
			var sphere_rel: float = (n_macro * 0.55 + n_mid * 0.30 + (n_ridge * n_ridge - 0.35) * 0.35) * 650.0

			# Seamless blend: prime simulation region keeps true sim relief, far hemisphere extends organically
			var prime_mask: float = ObserverRelief.smoothstep_f(0.10, 0.30, sin(lon * 0.5)) * (1.0 - polar_f * 0.7)
			var rel_y: float = lerpf(sphere_rel, sim_rel, prime_mask * 0.75)

			var is_land: float = 1.0 if rel_y > 0.0 else 0.0
			var col: Color
			if is_land > 0.5:
				var slope_est: float = clampf(absf(n_ridge - 0.5) * 0.55, 0.0, 0.6)
				col = _relief.surface_color(sim_x, sim_z, slope_est, TerrainField.WATER_SURFACE_M + rel_y)
			else:
				var depth_t: float = clampf(-rel_y / 380.0, 0.0, 1.0)
				col = shallow_c.lerp(deep_c, depth_t)
				col.a = 1.0

			if polar_f > 0.05:
				col = col.lerp(ice_c, polar_f * 0.85)
				is_land = maxf(is_land, polar_f)

			var elev_norm: float = clampf((rel_y + 400.0) / 1400.0, 0.0, 1.0)
			alb_img.set_pixel(px, py, Color(col.r, col.g, col.b, 1.0))
			hgt_img.set_pixel(px, py, Color(elev_norm, is_land, 0.0, 1.0))

	_albedo_tex = ImageTexture.create_from_image(alb_img)
	_height_tex = ImageTexture.create_from_image(hgt_img)
	_globe_mat.set_shader_parameter("u_albedo_tex", _albedo_tex)
	_globe_mat.set_shader_parameter("u_height_tex", _height_tex)


func update_globe(sun_dir: Vector3, sky_col: Color, agent_recs: Array[Dictionary], globe_blend: float) -> void:
	visible = globe_blend > 0.01
	if not visible:
		return
	if _atmo_mat != null:
		_atmo_mat.set_shader_parameter("u_sun_dir", sun_dir)
		_atmo_mat.set_shader_parameter("u_sky_color", sky_col)
	_sync_orbital_pins(agent_recs)


func _sync_orbital_pins(agent_recs: Array[Dictionary]) -> void:
	if _pins_mm == null:
		return
	var n: int = mini(agent_recs.size(), 256)
	_pins_mm.instance_count = n
	for i: int in range(n):
		var rec: Dictionary = agent_recs[i]
		var pos: Vector3 = rec.get("cur_pos", Vector3.ZERO) as Vector3
		var u: float = clampf(pos.x / maxf(_planet_w_m, 1.0), 0.0, 1.0)
		var v: float = clampf(pos.z / maxf(_planet_h_m, 1.0), 0.0, 1.0)
		var lon: float = u * TAU
		var lat: float = (0.5 - v) * PI
		var dir := Vector3(cos(lat) * cos(lon), sin(lat), cos(lat) * sin(lon)).normalized()
		var p: Vector3 = dir * (GLOBE_RADIUS_M + 140.0)
		_pins_mm.set_instance_transform(i, Transform3D(Basis.IDENTITY, p))
		var col: Color = rec.get("color", Color(0.3, 0.9, 0.8)) as Color
		_pins_mm.set_instance_color(i, col)


func pick_world_xz_on_globe(cam: Camera3D, screen_pos: Vector2) -> Dictionary:
	if not visible or cam == null:
		return {"hit": false}
	var ro: Vector3 = cam.project_ray_origin(screen_pos) - global_position
	var rd: Vector3 = cam.project_ray_normal(screen_pos)
	var b: float = ro.dot(rd)
	var c: float = ro.dot(ro) - GLOBE_RADIUS_M * GLOBE_RADIUS_M
	var disc: float = b * b - c
	if disc < 0.0:
		return {"hit": false}
	var t: float = -b - sqrt(disc)
	if t <= 0.0:
		return {"hit": false}
	var hp: Vector3 = (ro + rd * t).normalized()
	var lat: float = asin(clampf(hp.y, -1.0, 1.0))
	var lon: float = atan2(hp.z, hp.x)
	if lon < 0.0:
		lon += TAU
	var u: float = lon / TAU
	var v: float = 0.5 - lat / PI
	return {
		"hit": true,
		"x_m": clampf(u * _planet_w_m, 0.0, _planet_w_m),
		"z_m": clampf(v * _planet_h_m, 0.0, _planet_h_m),
	}
