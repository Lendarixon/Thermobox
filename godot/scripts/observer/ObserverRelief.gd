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

	min_y_m = TerrainField.WATER_SURFACE_M + (TerrainField.MIN_HEIGHT_M - TerrainField.WATER_SURFACE_M) * macro_scale - 40.0
	max_y_m = TerrainField.WATER_SURFACE_M + (TerrainField.MAX_HEIGHT_M - TerrainField.WATER_SURFACE_M) * macro_scale + 40.0


func height_m(x_m: float, z_m: float, octaves: int = 4) -> float:
	if field == null:
		return TerrainField.WATER_SURFACE_M
	var base_h: float = field.height_m(x_m, z_m, 1)
	if octaves <= 1:
		return TerrainField.WATER_SURFACE_M + (base_h - TerrainField.WATER_SURFACE_M) * macro_scale
	var full_h: float = field.height_m(x_m, z_m, octaves)
	var detail_h: float = full_h - base_h
	return TerrainField.WATER_SURFACE_M + (base_h - TerrainField.WATER_SURFACE_M) * macro_scale + detail_h * detail_scale


func surface_color(x_m: float, z_m: float, slope: float, h_m: float) -> Color:
	if field == null:
		return Color(0.45, 0.45, 0.42)
	var f: Dictionary = field.sample_fields(x_m, z_m)
	var temp_k: float = float(f["temp_K"])
	var moist: float = clampf(float(f["moisture"]), 0.0, 1.0)
	var bio: float = float(f["bio_total"])
	var elev: float = float(f["elev"])
	var river: float = float(f["river"])

	# Rich physical-field color derivation (no hardcoded zone names):
	# - Moisture controls arid ochre vs dark fertile loam
	# - Biomass adds lush photosynthetic green/olive
	# - Temperature shifts cold toward alpine snow/ice and hot toward iron-oxide/basalt
	# - Slope & elevation expose mineral rock strata
	# - Depth below WATER_SURFACE_M transitions to sandy shore & seabed
	var arid_col := Color(0.66, 0.50, 0.32)
	var moist_soil := Color(0.32, 0.28, 0.20)
	var rock_col := Color(0.38, 0.37, 0.39)
	var dark_cliff := Color(0.24, 0.23, 0.25)
	var sand_col := Color(0.76, 0.69, 0.50)
	var seabed_col := Color(0.18, 0.26, 0.30)
	var bio_col := Color(0.17, 0.46, 0.21)
	var lush_col := Color(0.12, 0.38, 0.16)
	var frost_col := Color(0.90, 0.94, 0.98)
	var hot_col := Color(0.54, 0.24, 0.15)

	var col: Color = arid_col.lerp(moist_soil, moist)

	# Moisture + subtle elevation greening even before biomass accumulates,
	# amplified strongly by actual producer biomass
	var veg_potential: float = clampf((moist - 0.32) * 1.1, 0.0, 0.35) * clampf(1.0 - absf(temp_k - 290.0) / 45.0, 0.0, 1.0)
	var bio_factor: float = clampf(bio / 12.0, 0.0, 1.0) * clampf(moist * 1.4, 0.2, 1.0)
	col = col.lerp(bio_col, clampf(veg_potential + bio_factor * 0.85, 0.0, 0.92))
	if bio > 8.0:
		col = col.lerp(lush_col, clampf((bio - 8.0) / 16.0, 0.0, 0.65))

	# River valley fertility
	if river > 0.20 and h_m >= TerrainField.WATER_SURFACE_M:
		col = col.lerp(lush_col, clampf((river - 0.20) * 1.2, 0.0, 0.45))

	# Shorelines & underwater seabed (scaled to planetary meters)
	var rel_h: float = h_m - TerrainField.WATER_SURFACE_M
	if rel_h < 22.0:
		var shore_t: float = clampf((22.0 - rel_h) / 36.0, 0.0, 1.0)
		col = col.lerp(sand_col, shore_t * 0.72)
	if rel_h < -8.0:
		var deep_t: float = clampf((-8.0 - rel_h) / 180.0, 0.0, 1.0)
		col = col.lerp(seabed_col, deep_t * 0.85)

	# Steep slopes & high ridges expose mineral rock
	var rock_t: float = clampf(maxf((slope - 0.14) * 2.4, (elev - 0.64) * 2.2), 0.0, 1.0)
	var mineral: Color = rock_col.lerp(dark_cliff, clampf((slope - 0.22) * 2.5, 0.0, 1.0))
	col = col.lerp(mineral, rock_t * 0.90)

	# Thermal tinting (frost only where genuinely below freezing, weighted by altitude/cold)
	if temp_k < 271.5 and rel_h > 0.0:
		var cold_t: float = clampf((271.5 - temp_k) / 28.0, 0.0, 0.92)
		# Steep cliffs shed snow
		cold_t *= clampf(1.0 - (slope - 0.28) * 2.2, 0.25, 1.0)
		col = col.lerp(frost_col, cold_t)
	elif temp_k > 318.0:
		var heat_t: float = clampf((temp_k - 318.0) / 70.0, 0.0, 0.78)
		col = col.lerp(hot_col, heat_t)

	return col


func build_field_texture(res: int = 256) -> ImageTexture:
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
			var depth_norm: float = clampf((TerrainField.WATER_SURFACE_M - h) / 420.0, 0.0, 1.0)
			var temp_norm: float = clampf((float(f["temp_K"]) - 230.0) / 110.0, 0.0, 1.0)
			var bio_norm: float = clampf(float(f["bio_total"]) / 16.0, 0.0, 1.0)
			img.set_pixel(px, pz, Color(h_norm, depth_norm, temp_norm, bio_norm))

	return ImageTexture.create_from_image(img)
