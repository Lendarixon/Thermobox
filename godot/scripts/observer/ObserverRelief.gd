class_name ObserverRelief
extends RefCounted

## Scales TerrainField heights to planetary relief for the Observer client
## without modifying the shared TerrainField.gd used by voxel chunks.
## Also builds a 256x256 physical field lookup texture for terrain/water shaders.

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


func configure(tf: TerrainField, ov_data: Dictionary = {}) -> void:
	field = tf
	planet_w_m = float(tf.world_w) * TerrainField.CELL_SIZE_M
	planet_h_m = float(tf.world_h) * TerrainField.CELL_SIZE_M

	var planet: Dictionary = ov_data.get("planet", {}) as Dictionary
	var params: Dictionary = planet.get("params", {}) as Dictionary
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

	var gx: float = x_m / TerrainField.CELL_SIZE_M - 0.5
	var gz: float = z_m / TerrainField.CELL_SIZE_M - 0.5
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

	# Sea-level shoreline only for sea cells; a lake keeps its own elevation
	# (its surface is drawn at that height by PlanetQuadtreeTerrain).
	var w00: float = field._cell_ocean(ix, iz)
	var w10: float = field._cell_ocean(ix + 1, iz)
	var w01: float = field._cell_ocean(ix, iz + 1)
	var w11: float = field._cell_ocean(ix + 1, iz + 1)
	var water_f: float = lerpf(lerpf(w00, w10, ux), lerpf(w01, w11, ux), uz)

	# Smooth macro elevation from sim data using sea_level_elev derived from terrain.water/elevation.
	var sea_elev: float = field.sea_level_elev
	var h_m: float = TerrainField.WATER_SURFACE_M + (elev - sea_elev) * 12.0 * macro_scale

	# Sub-cell detail noise only below cell scale (< 1000 m), small amplitude, zero-mean
	if octaves > 1:
		var detail_sum: float = 0.0
		var amp: float = 0.55
		var freq: float = 1.0 / 320.0
		var norm: float = 0.0
		var n_oct: int = mini(octaves, 4)
		for i: int in range(n_oct):
			detail_sum += amp * TerrainField._value_noise2(x_m * freq, z_m * freq, field.world_seed + i * 1013)
			norm += amp
			freq *= 2.35
			amp *= 0.48
		var detail_n: float = detail_sum / maxf(norm, 1e-6)
		var lf_t: float = clampf((elev - (sea_elev - 0.03)) / 0.14, 0.0, 1.0)
		var land_f: float = lf_t * lf_t * (3.0 - 2.0 * lf_t)
		var shore_calm: float = clampf(absf(elev - sea_elev) / 0.035, 0.25, 1.0)
		var wf_calm: float = clampf(absf(water_f - 0.5) / 0.25, 0.25, 1.0)
		shore_calm = minf(shore_calm, wf_calm)
		var detail_amp_m: float = (3.5 + rough * 14.0) * lerpf(0.20, 1.0, land_f) * shore_calm
		h_m += detail_n * detail_amp_m

	# Enforce sim terrain.water shoreline without shifting interior land or deep ocean relief:
	# water_f <= 0.5 (land side) stays strictly above WATER_SURFACE_M;
	# water_f > 0.5 (water side, including inland lakes) stays strictly below WATER_SURFACE_M.
	if water_f <= 0.5:
		var coast_t: float = clampf(water_f * 2.0, 0.0, 1.0)
		var s: float = coast_t * coast_t * (3.0 - 2.0 * coast_t)
		if h_m > TerrainField.WATER_SURFACE_M:
			h_m = lerpf(h_m, TerrainField.WATER_SURFACE_M, s)
		var min_land_m: float = TerrainField.WATER_SURFACE_M + 0.01 * macro_scale * (1.0 - s)
		h_m = maxf(h_m, min_land_m)
	else:
		var lake_t: float = clampf((water_f - 0.5) * 2.0, 0.0, 1.0)
		var s: float = lake_t * lake_t * (3.0 - 2.0 * lake_t)
		var max_water_m: float = TerrainField.WATER_SURFACE_M - 0.02 * macro_scale * s
		if h_m < TerrainField.WATER_SURFACE_M:
			h_m = lerpf(TerrainField.WATER_SURFACE_M, h_m, s)
		else:
			h_m = max_water_m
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

	# Derive surface color strictly from world data (mineral_rgb, producer_rgb, bio_kg,
	# moisture darkening, and solvent melting point) without hardcoded Earth palettes.
	var mineral_col: Color = field.sample_mineral_color(x_m, z_m)
	var wet_f: float = 1.0 if h_m < TerrainField.WATER_SURFACE_M else moist * clampf(1.0 - slope, 0.0, 1.0)
	var col: Color = mineral_col * lerpf(1.0, 0.62, wet_f)

	var bio_kg: float = _sample_bio_kg(x_m, z_m) if _has_bio_kg else field.sample_bio_kg(x_m, z_m)
	var f_cover: float = _cell_canopy_cover(bio_kg)
	var cliff_mask: float = 1.0 - clampf((slope - 0.22) / 0.26, 0.0, 1.0)
	if h_m >= TerrainField.WATER_SURFACE_M and _has_producer_col and f_cover > 0.0:
		col = col.lerp(_producer_col, f_cover * cliff_mask)

	if field.solvent_melt_k > 0.0 and temp_k < field.solvent_melt_k and h_m >= TerrainField.WATER_SURFACE_M:
		var frost_col: Color = field._solvent_ice_col if field._has_solvent_ice_col else mineral_col
		var cold_t: float = clampf((field.solvent_melt_k - temp_k) / field.frost_scale_k(), 0.0, 0.92)
		cold_t *= clampf(1.0 - slope * 1.5, 0.25, 1.0)
		col = col.lerp(frost_col, cold_t)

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
