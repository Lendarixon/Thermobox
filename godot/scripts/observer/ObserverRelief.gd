class_name ObserverRelief
extends RefCounted

## Scales TerrainField heights to planetary relief for the Observer client
## without modifying the shared TerrainField.gd used by voxel chunks.
## Also builds a 256x256 physical field lookup texture for terrain/water shaders.

const PLANET_RADIUS_M: float = 10000.0

var field: TerrainField = null
var macro_scale: float = 140.0
var detail_scale: float = 12.0
var planet_w_m: float = 32000.0
var planet_h_m: float = 32000.0
var min_y_m: float = -500.0
var max_y_m: float = 1600.0
var relief_m: float = 7100.0

var _base_mineral_img: Image = null
var _mineral_img: Image = null
var _mineral_tex: ImageTexture = null
var _mineral_dirty: bool = false
var _bio_kg: PackedFloat32Array = PackedFloat32Array()
var _has_bio_kg: bool = false
var _producer_col: Color = Color(0.5, 0.5, 0.5, 1.0)
var _has_producer_col: bool = false
var _solvent_formula: String = "H2O"
var _lapse_k_per_km: float = 6.5


static func extract_solvent_formula(ov_data: Dictionary) -> String:
	var planet: Dictionary = ov_data.get("planet", {}) as Dictionary
	var solv_outer: Variant = planet.get("solvent", {})
	if solv_outer is Dictionary:
		var sd: Dictionary = solv_outer as Dictionary
		var inner: Variant = sd.get("solvent", sd)
		if inner is Dictionary:
			return String((inner as Dictionary).get("formula", (inner as Dictionary).get("name", "H2O")))
	return "H2O"


static func solvent_palette(formula: String) -> Dictionary:
	match formula:
		"NH3":
			return {
				"shallow": Color(0.14, 0.36, 0.62, 0.78),
				"mid": Color(0.08, 0.18, 0.44, 0.90),
				"deep": Color(0.03, 0.06, 0.22, 0.98),
				"ice": Color(0.76, 0.84, 0.94, 1.0),
				"seabed": Color(0.10, 0.18, 0.32, 1.0),
			}
		"CH4":
			return {
				"shallow": Color(0.24, 0.42, 0.34, 0.80),
				"mid": Color(0.14, 0.26, 0.24, 0.92),
				"deep": Color(0.06, 0.12, 0.14, 0.98),
				"ice": Color(0.82, 0.80, 0.74, 1.0),
				"seabed": Color(0.16, 0.22, 0.20, 1.0),
			}
		"HF":
			return {
				"shallow": Color(0.18, 0.52, 0.48, 0.78),
				"mid": Color(0.08, 0.30, 0.34, 0.90),
				"deep": Color(0.02, 0.12, 0.18, 0.98),
				"ice": Color(0.82, 0.92, 0.90, 1.0),
				"seabed": Color(0.12, 0.28, 0.28, 1.0),
			}
		"H2S":
			return {
				"shallow": Color(0.38, 0.44, 0.22, 0.80),
				"mid": Color(0.22, 0.28, 0.14, 0.92),
				"deep": Color(0.10, 0.14, 0.08, 0.98),
				"ice": Color(0.86, 0.86, 0.72, 1.0),
				"seabed": Color(0.22, 0.24, 0.14, 1.0),
			}
		_:
			return {
				"shallow": Color(0.06, 0.46, 0.54, 0.78),
				"mid": Color(0.03, 0.20, 0.38, 0.90),
				"deep": Color(0.015, 0.07, 0.18, 0.98),
				"ice": Color(0.84, 0.89, 0.94, 1.0),
				"seabed": Color(0.12, 0.26, 0.30, 1.0),
			}


func configure(tf: TerrainField, ov_data: Dictionary = {}) -> void:
	field = tf
	planet_w_m = float(tf.world_w) * TerrainField.CELL_SIZE_M
	planet_h_m = float(tf.world_h) * TerrainField.CELL_SIZE_M

	var planet: Dictionary = ov_data.get("planet", {}) as Dictionary
	var params: Dictionary = planet.get("params", {}) as Dictionary
	_solvent_formula = extract_solvent_formula(ov_data)
	_lapse_k_per_km = float(params.get("lapse_K_per_km", 6.5))
	relief_m = float(params.get("relief_m", 5000.0))
	# Scale ~10m TerrainField span to ~1.4-2.2km planetary relief over 32km
	macro_scale = clampf((relief_m * 0.22) / 10.0, 95.0, 190.0)
	detail_scale = 12.0

	min_y_m = minf(TerrainField.WATER_SURFACE_M + ((0.0 - tf.sea_level_elev) * 12.0) * macro_scale - 40.0, TerrainField.WATER_SURFACE_M - 40.0)
	max_y_m = maxf(TerrainField.WATER_SURFACE_M + ((1.0 - tf.sea_level_elev) * 12.0) * macro_scale + 40.0, TerrainField.WATER_SURFACE_M + 40.0)

	_base_mineral_img = Image.create(tf.world_w, tf.world_h, false, Image.FORMAT_RGBA8)
	_base_mineral_img.fill(Color(0.5, 0.5, 0.5, 0.0))
	var terrain: Dictionary = ov_data.get("terrain", {}) as Dictionary
	var min_rgb_grid: Variant = terrain.get("mineral_rgb", null)
	if min_rgb_grid is Array:
		var rows: Array = min_rgb_grid as Array
		for cy: int in range(mini(tf.world_h, rows.size())):
			if rows[cy] is Array:
				var row: Array = rows[cy] as Array
				for cx: int in range(mini(tf.world_w, row.size())):
					var c_v: Variant = row[cx]
					if c_v is Array and (c_v as Array).size() >= 3:
						var ca: Array = c_v as Array
						_base_mineral_img.set_pixel(cx, cy, Color(float(ca[0]), float(ca[1]), float(ca[2]), 1.0))
	_mineral_img = Image.create(tf.world_w, tf.world_h, false, Image.FORMAT_RGBA8)
	_mineral_tex = ImageTexture.create_from_image(_mineral_img)
	_mineral_dirty = false

	var n_cells: int = tf.world_w * tf.world_h
	_bio_kg.resize(n_cells)
	_bio_kg.fill(0.0)
	_has_bio_kg = false
	update_bio_from_overworld(ov_data)
	_rebuild_mineral_composite()
	_mineral_tex.update(_mineral_img)
	_mineral_dirty = false


func update_bio_from_overworld(ov_data: Dictionary) -> bool:
	if field == null:
		return false
	var prod_rgb: Variant = ov_data.get("producer_rgb", null)
	if prod_rgb is Array and (prod_rgb as Array).size() >= 3:
		var pr: Array = prod_rgb as Array
		_producer_col = Color(clampf(float(pr[0]), 0.0, 1.0), clampf(float(pr[1]), 0.0, 1.0), clampf(float(pr[2]), 0.0, 1.0), 1.0)
		_has_producer_col = true
	var bio_kg_grid: Variant = ov_data.get("bio_kg", null)
	if not (bio_kg_grid is Array):
		return false
	var brows: Array = bio_kg_grid as Array
	for cy: int in range(mini(field.world_h, brows.size())):
		if brows[cy] is Array:
			var brow: Array = brows[cy] as Array
			var base: int = cy * field.world_w
			for cx: int in range(mini(field.world_w, brow.size())):
				_bio_kg[base + cx] = maxf(0.0, float(brow[cx]))
	_has_bio_kg = true
	_rebuild_mineral_composite()
	_mineral_dirty = true
	return true


func _cell_canopy_cover(bio_kg: float) -> float:
	return TerrainField.canopy_cover_from_bio_kg(bio_kg)


func _update_composite_pixel(cx: int, cy: int) -> void:
	if field == null or _base_mineral_img == null or _mineral_img == null:
		return
	var f_cover: float = _cell_canopy_cover(_bio_kg[cy * field.world_w + cx]) if _has_bio_kg else 0.0
	if _has_producer_col and f_cover > 0.005:
		# Encode canopy cover in alpha (0.5, 1.0] with producer_rgb so observer_terrain.gdshader
		# updates orbital vegetation tint live without rebuilding LOD meshes.
		_mineral_img.set_pixel(cx, cy, Color(_producer_col.r, _producer_col.g, _producer_col.b, 0.5 + 0.5 * f_cover))
	else:
		var base_c: Color = _base_mineral_img.get_pixel(cx, cy)
		_mineral_img.set_pixel(cx, cy, Color(base_c.r, base_c.g, base_c.b, 0.5 * base_c.a))


func _rebuild_mineral_composite() -> void:
	if field == null or _base_mineral_img == null or _mineral_img == null:
		return
	for cy: int in range(field.world_h):
		for cx: int in range(field.world_w):
			_update_composite_pixel(cx, cy)


func set_cell_mineral_color(cx: int, cy: int, col: Color) -> void:
	if field == null or _base_mineral_img == null:
		return
	if cx < 0 or cx >= field.world_w or cy < 0 or cy >= field.world_h:
		return
	var target := Color(col.r, col.g, col.b, 1.0)
	if _base_mineral_img.get_pixel(cx, cy).is_equal_approx(target):
		return
	_base_mineral_img.set_pixel(cx, cy, target)
	field.set_cell_mineral_color(cx, cy, target)
	_update_composite_pixel(cx, cy)
	_mineral_dirty = true


func flush_mineral_texture() -> ImageTexture:
	if _mineral_dirty and _mineral_img != null and _mineral_tex != null:
		_mineral_tex.update(_mineral_img)
		_mineral_dirty = false
	return _mineral_tex


func get_mineral_texture() -> ImageTexture:
	return _mineral_tex


func height_m(x_m: float, z_m: float, octaves: int = 4) -> float:
	if field == null:
		return TerrainField.WATER_SURFACE_M

	# Organic domain warp so 32x32 grid cells become curved coastlines & natural lakes
	var seed_i: int = field.world_seed
	var warp_x: float = (
		TerrainField._value_noise2(x_m / 1600.0, z_m / 1600.0, seed_i + 307) * 280.0
		+ TerrainField._value_noise2(x_m / 650.0, z_m / 650.0, seed_i + 613) * 100.0
	)
	var warp_z: float = (
		TerrainField._value_noise2(x_m / 1600.0, z_m / 1600.0, seed_i + 911) * 280.0
		+ TerrainField._value_noise2(x_m / 650.0, z_m / 650.0, seed_i + 1217) * 100.0
	)
	var wx_m: float = x_m + warp_x
	var wz_m: float = z_m + warp_z

	var gx: float = wx_m / TerrainField.CELL_SIZE_M - 0.5
	var gz: float = wz_m / TerrainField.CELL_SIZE_M - 0.5
	var ix: int = floori(gx)
	var iz: int = floori(gz)
	var fx: float = gx - float(ix)
	var fz: float = gz - float(iz)
	var ux: float = fx * fx * (3.0 - 2.0 * fx)
	var uz: float = fz * fz * (3.0 - 2.0 * fz)

	var elev: float = field._sample_bicubic_elev(gx, gz)

	var r00: float = field._cell_rough(ix, iz)
	var r10: float = field._cell_rough(ix + 1, iz)
	var r01: float = field._cell_rough(ix, iz + 1)
	var r11: float = field._cell_rough(ix + 1, iz + 1)
	var rough: float = lerpf(lerpf(r00, r10, ux), lerpf(r01, r11, ux), uz)

	var w00: float = field._cell_ocean(ix, iz)
	var w10: float = field._cell_ocean(ix + 1, iz)
	var w01: float = field._cell_ocean(ix, iz + 1)
	var w11: float = field._cell_ocean(ix + 1, iz + 1)
	var water_f: float = lerpf(lerpf(w00, w10, ux), lerpf(w01, w11, ux), uz)

	var sea_elev: float = field.sea_level_elev
	var h_m: float = TerrainField.WATER_SURFACE_M + (elev - sea_elev) * 12.0 * macro_scale

	# Smooth planetary ocean-border falloff so continents taper naturally into the sea
	var edge_cells: float = minf(
		minf(x_m / TerrainField.CELL_SIZE_M, (planet_w_m - x_m) / TerrainField.CELL_SIZE_M),
		minf(z_m / TerrainField.CELL_SIZE_M, (planet_h_m - z_m) / TerrainField.CELL_SIZE_M)
	)
	var edge_t: float = clampf(edge_cells / 2.2, 0.0, 1.0)
	var edge_s: float = edge_t * edge_t * (3.0 - 2.0 * edge_t)
	if edge_s < 1.0:
		h_m = lerpf(TerrainField.WATER_SURFACE_M - 0.12 * macro_scale, h_m, edge_s)

	# Ridged multifractal mountain chains + sub-cell detail
	if octaves > 1:
		var detail_sum: float = 0.0
		var ridge_sum: float = 0.0
		var amp: float = 0.55
		var freq: float = 1.0 / 320.0
		var norm: float = 0.0
		var n_oct: int = mini(octaves, 4)
		for i: int in range(n_oct):
			var n_val: float = TerrainField._value_noise2(x_m * freq, z_m * freq, seed_i + i * 1013)
			detail_sum += amp * n_val
			var r_val: float = 1.0 - absf(TerrainField._value_noise2(x_m * (freq * 0.42), z_m * (freq * 0.42), seed_i + 4099 + i * 733))
			ridge_sum += amp * (r_val * r_val)
			norm += amp
			freq *= 2.35
			amp *= 0.48
		var detail_n: float = detail_sum / maxf(norm, 1e-6)
		var ridge_n: float = ridge_sum / maxf(norm, 1e-6)
		var lf_t: float = clampf((elev - (sea_elev - 0.03)) / 0.14, 0.0, 1.0)
		var land_f: float = lf_t * lf_t * (3.0 - 2.0 * lf_t)
		var shore_calm: float = clampf(absf(elev - sea_elev) / 0.035, 0.20, 1.0)
		var detail_amp_m: float = (4.5 + rough * 18.0) * lerpf(0.20, 1.0, land_f) * shore_calm
		h_m += detail_n * detail_amp_m + (ridge_n - 0.35) * (18.0 + rough * 95.0) * land_f * edge_s

	# Gentle shoreline transition without hard boxy holes
	if water_f <= 0.52:
		var coast_t: float = clampf(water_f / 0.52, 0.0, 1.0)
		var s: float = coast_t * coast_t * (3.0 - 2.0 * coast_t)
		if h_m > TerrainField.WATER_SURFACE_M:
			h_m = lerpf(h_m, TerrainField.WATER_SURFACE_M + 1.5, s * 0.45)
	else:
		var lake_t: float = clampf((water_f - 0.52) / 0.48, 0.0, 1.0)
		var s: float = lake_t * lake_t * (3.0 - 2.0 * lake_t)
		var max_water_m: float = TerrainField.WATER_SURFACE_M - 0.03 * macro_scale * s
		h_m = minf(h_m, max_water_m)

	return h_m


func _sample_bio_kg(x_m: float, z_m: float) -> float:
	if field == null or not _has_bio_kg or _bio_kg.is_empty():
		return 0.0
	var gx: float = clampf(x_m / TerrainField.CELL_SIZE_M - 0.5, 0.0, float(field.world_w - 1))
	var gz: float = clampf(z_m / TerrainField.CELL_SIZE_M - 0.5, 0.0, float(field.world_h - 1))
	var ix0: int = clampi(floori(gx), 0, field.world_w - 1)
	var iz0: int = clampi(floori(gz), 0, field.world_h - 1)
	var ix1: int = mini(ix0 + 1, field.world_w - 1)
	var iz1: int = mini(iz0 + 1, field.world_h - 1)
	var fx: float = gx - float(ix0)
	var fz: float = gz - float(iz0)
	var w: int = field.world_w
	var b00: float = _bio_kg[iz0 * w + ix0]
	var b10: float = _bio_kg[iz0 * w + ix1]
	var b01: float = _bio_kg[iz1 * w + ix0]
	var b11: float = _bio_kg[iz1 * w + ix1]
	return lerpf(lerpf(b00, b10, fx), lerpf(b01, b11, fx), fz)


func surface_color(x_m: float, z_m: float, slope: float, h_m: float) -> Color:
	if field == null:
		return Color(0.5, 0.5, 0.5, 1.0)
	var f: Dictionary = field.sample_fields(x_m, z_m)
	var temp_k: float = float(f["temp_K"])
	var moist: float = clampf(float(f["moisture"]), 0.0, 1.0)
	var river: float = clampf(float(f["river"]), 0.0, 1.0)
	var bio_tot: float = maxf(0.0, float(f["bio_total"]))
	var rel_y: float = h_m - TerrainField.WATER_SURFACE_M
	var pal: Dictionary = solvent_palette(_solvent_formula)

	if rel_y < 0.0:
		return pal["seabed"] as Color

	var mineral_col: Color = field.sample_mineral_color(x_m, z_m)
	var bio_kg: float = _sample_bio_kg(x_m, z_m) if _has_bio_kg else field.sample_bio_kg(x_m, z_m)

	# 100% physics-derived biome palette:
	# - Arid/soil from mineral_rgb (darkened by moisture)
	# - Vegetation from producer_rgb under this world's star + Beer-Lambert canopy shading
	# - Snowline from local temperature (temp_K - altitude * lapse_K_per_km) vs solvent_melt_k
	var arid_col: Color = mineral_col * lerpf(1.0, 0.72, moist)
	var veg_base: Color = _producer_col if _has_producer_col else mineral_col * Color(0.55, 0.72, 0.45, 1.0)
	var grass_col: Color = veg_base.lerp(mineral_col, 0.30) * 0.82
	var forest_col: Color = veg_base * 0.46
	var rock_col: Color = mineral_col.darkened(0.45).lerp(Color(0.30, 0.32, 0.36, 1.0), 0.35)
	var beach_col: Color = mineral_col.lightened(0.16)
	var ice_col: Color = field._solvent_ice_col if field._has_solvent_ice_col else (pal["ice"] as Color)

	var veg_drive: float = clampf(
		moist * 1.10 + river * 0.65 + clampf(log(1.0 + bio_kg * 0.005 + bio_tot * 0.6) * 0.25, 0.0, 0.65),
		0.0,
		1.0
	)
	var col: Color = arid_col.lerp(grass_col, smoothstep_f(0.18, 0.52, veg_drive))
	col = col.lerp(forest_col, smoothstep_f(0.50, 0.88, veg_drive))

	if _has_producer_col and bio_kg > 0.0:
		var f_cover: float = _cell_canopy_cover(bio_kg)
		col = col.lerp(forest_col, f_cover * 0.60)

	var beach_t: float = (1.0 - smoothstep_f(2.0, 24.0, rel_y)) * (1.0 - smoothstep_f(0.14, 0.28, slope))
	col = col.lerp(beach_col, beach_t * 0.75)

	var rock_t: float = maxf(smoothstep_f(0.18, 0.40, slope), smoothstep_f(340.0, 620.0, rel_y) * 0.72)
	col = col.lerp(rock_col, clampf(rock_t, 0.0, 0.90))

	if field.solvent_melt_k > 0.0:
		var local_t_k: float = temp_k - (maxf(0.0, rel_y) / 1000.0) * _lapse_k_per_km
		if local_t_k < field.solvent_melt_k:
			var cold_t: float = clampf((field.solvent_melt_k - local_t_k) / field.frost_scale_k(), 0.0, 0.86)
			cold_t *= clampf(1.0 - slope * 1.3, 0.25, 1.0)
			col = col.lerp(ice_col, cold_t)

	return col


static func smoothstep_f(edge0: float, edge1: float, x: float) -> float:
	var t: float = clampf((x - edge0) / maxf(edge1 - edge0, 1e-6), 0.0, 1.0)
	return t * t * (3.0 - 2.0 * t)


## --- Unified KSP-style Spherical Coordinates & Seamless 360-deg PQS Relief ---

func xz_to_unit_dir(x_m: float, z_m: float) -> Vector3:
	var u: float = clampf(x_m / maxf(planet_w_m, 1.0), 0.0, 1.0)
	var v: float = clampf(z_m / maxf(planet_h_m, 1.0), 0.0, 1.0)
	var lon: float = u * TAU
	var lat: float = (0.5 - v) * PI
	var cl: float = cos(lat)
	return Vector3(cl * cos(lon), sin(lat), cl * sin(lon)).normalized()


func unit_dir_to_xz(dir: Vector3) -> Vector2:
	var d: Vector3 = dir.normalized()
	var lat: float = asin(clampf(d.y, -1.0, 1.0))
	var lon: float = atan2(d.z, d.x)
	if lon < 0.0:
		lon += TAU
	return Vector2(
		clampf((lon / TAU) * planet_w_m, 0.0, planet_w_m),
		clampf((0.5 - lat / PI) * planet_h_m, 0.0, planet_h_m)
	)


func sphere_height_m(dir: Vector3, octaves: int = 4) -> float:
	if field == null:
		return 0.0
	var d: Vector3 = dir.normalized()
	var xz: Vector2 = unit_dir_to_xz(d)
	var gx: float = xz.x / TerrainField.CELL_SIZE_M - 0.5
	var gz: float = xz.y / TerrainField.CELL_SIZE_M - 0.5
	var elev: float = field._sample_bicubic_elev(gx, gz)
	var sea_elev: float = field.sea_level_elev
	var sim_rel: float = (elev - sea_elev) * 12.0 * macro_scale

	var seed_i: int = field.world_seed
	var polar_f: float = smoothstep_f(0.70, 0.92, absf(d.y))
	var n_macro: float = TerrainField._value_noise2(d.x * 2.4 + d.z * 1.3, d.y * 2.4 - d.z * 1.1, seed_i + 101)
	var n_mid: float = TerrainField._value_noise2(d.x * 5.8 - d.y * 2.1, d.z * 5.8 + d.x * 1.7, seed_i + 313)
	var sphere_rel: float = (n_macro * 0.62 + n_mid * 0.38) * 580.0

	var prime_lon: float = atan2(d.z, d.x)
	if prime_lon < 0.0:
		prime_lon += TAU
	var prime_mask: float = smoothstep_f(0.10, 0.35, sin(prime_lon * 0.5)) * (1.0 - polar_f * 0.75)
	var rel_y: float = lerpf(sphere_rel, sim_rel, prime_mask * 0.80)

	if octaves > 1:
		var ridge_sum: float = 0.0
		var detail_sum: float = 0.0
		var amp: float = 0.55
		var freq: float = 7.5
		var norm: float = 0.0
		for i: int in range(mini(octaves, 4)):
			var nv: float = TerrainField._value_noise2(d.x * freq + d.y * 3.1, d.z * freq - d.y * 2.7, seed_i + 4099 + i * 733)
			var rv: float = 1.0 - absf(nv)
			ridge_sum += amp * (rv * rv)
			detail_sum += amp * TerrainField._value_noise2(d.x * freq * 1.7, d.z * freq * 1.7 + d.y * freq, seed_i + 1013 + i * 317)
			norm += amp
			freq *= 2.25
			amp *= 0.48
		var land_f: float = smoothstep_f(-80.0, 140.0, rel_y)
		var ridge_n: float = ridge_sum / maxf(norm, 1e-6)
		var detail_n: float = detail_sum / maxf(norm, 1e-6)
		rel_y += ((ridge_n - 0.35) * 140.0 + detail_n * 38.0) * land_f

	if polar_f > 0.05:
		rel_y = maxf(rel_y, polar_f * 65.0)
	return rel_y


func sphere_pos(x_m: float, z_m: float, octaves: int = 4) -> Vector3:
	var d: Vector3 = xz_to_unit_dir(x_m, z_m)
	return d * (PLANET_RADIUS_M + sphere_height_m(d, octaves))


func sphere_surface_color(dir: Vector3, slope: float, rel_y: float) -> Color:
	var xz: Vector2 = unit_dir_to_xz(dir)
	var col: Color = surface_color(xz.x, xz.y, slope, TerrainField.WATER_SURFACE_M + rel_y)
	var polar_f: float = smoothstep_f(0.72, 0.92, absf(dir.y))
	if polar_f > 0.02 and rel_y >= -5.0:
		var pal: Dictionary = solvent_palette(_solvent_formula)
		var ice_col: Color = field._solvent_ice_col if (field != null and field._has_solvent_ice_col) else (pal["ice"] as Color)
		col = col.lerp(ice_col, polar_f * 0.88)
	return col


## `lake_levels`: Vector2i cell -> lake surface height (m); depth there is measured
## from the lake surface instead of sea level.
func build_field_texture(res: int = 256, lake_levels: Dictionary = {}) -> ImageTexture:
	var img := Image.create(res, res, false, Image.FORMAT_RGBA8)
	if field == null:
		img.fill(Color(0.5, 0.0, 0.5, 0.0))
		return ImageTexture.create_from_image(img)

	var inv: float = 1.0 / float(maxi(1, res - 1))
	for pz: int in range(res):
		var wz: float = float(pz) * inv * planet_h_m
		for px: int in range(res):
			var wx: float = float(px) * inv * planet_w_m
			var h: float = height_m(wx, wz, 2)
			var f: Dictionary = field.sample_fields(wx, wz)
			var h_norm: float = clampf((h - TerrainField.WATER_SURFACE_M) / 1400.0 * 0.5 + 0.5, 0.0, 1.0)
			var surf_m: float = TerrainField.WATER_SURFACE_M
			if not lake_levels.is_empty():
				var lk := Vector2i(clampi(int(wx / TerrainField.CELL_SIZE_M), 0, field.world_w - 1), clampi(int(wz / TerrainField.CELL_SIZE_M), 0, field.world_h - 1))
				if lake_levels.has(lk):
					surf_m = float(lake_levels[lk])
			var depth_norm: float = clampf((surf_m - h) / 420.0, 0.0, 1.0)
			var temp_norm: float = clampf((float(f["temp_K"]) - 230.0) / 110.0, 0.0, 1.0)
			var bio_norm: float = clampf(float(f["bio_total"]) / 16.0, 0.0, 1.0)
			img.set_pixel(px, pz, Color(h_norm, depth_norm, temp_norm, bio_norm))

	return ImageTexture.create_from_image(img)
