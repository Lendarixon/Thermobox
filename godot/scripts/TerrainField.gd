class_name TerrainField
extends RefCounted

const CELL_SIZE_M: float = 1000.0
const WATER_SURFACE_M: float = 7.425 # VoxelChunk.WATER_SURFACE_VOXEL_Y (14.85) * 0.5
const MIN_HEIGHT_M: float = 2.0
const MAX_HEIGHT_M: float = 18.0

var world_w: int = 16
var world_h: int = 16
var world_seed: int = 1
var planet_mean_t_k: float = NAN
var solvent_melt_k: float = -1.0
var solvent_boil_k: float = -1.0
var planet_t_span_k: float = 0.0
var sea_level_elev: float = 0.35

var _elev: PackedFloat32Array = PackedFloat32Array()
var _river: PackedFloat32Array = PackedFloat32Array()
var _rough: PackedFloat32Array = PackedFloat32Array()
var _liquid: PackedFloat32Array = PackedFloat32Array()
var _temp_k: PackedFloat32Array = PackedFloat32Array()
var _moist: PackedFloat32Array = PackedFloat32Array()
var _bio: PackedFloat32Array = PackedFloat32Array()
var _bio_kg: PackedFloat32Array = PackedFloat32Array()
var _has_bio_kg: bool = false
var _mineral_rgb: PackedColorArray = PackedColorArray()
var _producer_col: Color = Color(0.5, 0.5, 0.5, 1.0)
var _has_producer_col: bool = false
var _solvent_ice_col: Color = Color(0.5, 0.5, 0.5, 1.0)
var _has_solvent_ice_col: bool = false
var _water: PackedByteArray = PackedByteArray()
## Water cells connected to the map edge (the sea); the rest are lakes with their own level.
var _ocean: PackedByteArray = PackedByteArray()
var _coast: PackedByteArray = PackedByteArray()
var _has_data: bool = false


func set_from_overworld(ov: Dictionary) -> void:
	world_w = maxi(4, int(ov.get("width", 16)))
	world_h = maxi(4, int(ov.get("height", 16)))
	world_seed = int(ov.get("world_seed", 1))
	var planet: Dictionary = ov.get("planet", {}) as Dictionary
	var mean_t_v: Variant = planet.get("mean_T_K", null)
	planet_mean_t_k = float(mean_t_v) if mean_t_v != null else NAN

	solvent_melt_k = -1.0
	solvent_boil_k = -1.0
	_has_solvent_ice_col = false
	_solvent_ice_col = Color(0.5, 0.5, 0.5, 1.0)
	var solv_outer: Variant = planet.get("solvent", {})
	if solv_outer is Dictionary:
		var sd: Dictionary = solv_outer as Dictionary
		var solv_inner: Dictionary = sd.get("solvent", {}) as Dictionary if sd.get("solvent", null) is Dictionary else sd
		solvent_melt_k = float(solv_inner.get("mp_K", solv_inner.get("melt_K", sd.get("mp_K", sd.get("melt_K", -1.0)))))
		solvent_boil_k = float(solv_inner.get("bp_K", solv_inner.get("boil_K", sd.get("bp_K", sd.get("boil_K", -1.0)))))
		var ice_v: Variant = solv_inner.get("ice_rgb", solv_inner.get("solid_rgb", solv_inner.get("color_rgb", sd.get("ice_rgb", ov.get("solvent_ice_rgb", null)))))
		if ice_v is Array and (ice_v as Array).size() >= 3:
			var ia: Array = ice_v as Array
			_solvent_ice_col = Color(clampf(float(ia[0]), 0.0, 1.0), clampf(float(ia[1]), 0.0, 1.0), clampf(float(ia[2]), 0.0, 1.0), 1.0)
			_has_solvent_ice_col = true

	planet_t_span_k = 0.0
	var t_range_v: Variant = ov.get("T_range", planet.get("T_range", null))
	if t_range_v is Array and (t_range_v as Array).size() >= 2:
		var tr: Array = t_range_v as Array
		planet_t_span_k = maxf(0.0, float(tr[1]) - float(tr[0]))
	elif planet.has("T_max_K") and planet.has("T_min_K"):
		planet_t_span_k = maxf(0.0, float(planet["T_max_K"]) - float(planet["T_min_K"]))

	_has_producer_col = false
	_producer_col = Color(0.5, 0.5, 0.5, 1.0)
	var prod_v: Variant = ov.get("producer_rgb", null)
	if prod_v is Array and (prod_v as Array).size() >= 3:
		var pr: Array = prod_v as Array
		_producer_col = Color(clampf(float(pr[0]), 0.0, 1.0), clampf(float(pr[1]), 0.0, 1.0), clampf(float(pr[2]), 0.0, 1.0), 1.0)
		_has_producer_col = true

	var n: int = world_w * world_h
	_elev.resize(n)
	_river.resize(n)
	_rough.resize(n)
	_liquid.resize(n)
	_temp_k.resize(n)
	_moist.resize(n)
	_bio.resize(n)
	_bio_kg.resize(n)
	_mineral_rgb.resize(n)
	_water.resize(n)
	_coast.resize(n)

	_elev.fill(0.45)
	_river.fill(0.0)
	_rough.fill(0.15)
	_liquid.fill(0.25)
	_temp_k.fill(planet_mean_t_k)
	_moist.fill(0.45)
	_bio.fill(0.0)
	_bio_kg.fill(0.0)
	_mineral_rgb.fill(Color(0.5, 0.5, 0.5, 1.0))
	_water.fill(0)
	_coast.fill(0)

	var terrain: Dictionary = ov.get("terrain", {}) as Dictionary
	_fill_float_grid(terrain.get("elevation", []), _elev)
	_fill_float_grid(terrain.get("river", []), _river)
	_fill_float_grid(terrain.get("roughness", []), _rough)
	_fill_float_grid(terrain.get("liquid", []), _liquid)
	_fill_float_grid(terrain.get("temperature_K", []), _temp_k)
	_fill_float_grid(terrain.get("moisture", []), _moist)
	_fill_float_grid(ov.get("bio_total", []), _bio)
	var bio_kg_raw: Variant = ov.get("bio_kg", null)
	_has_bio_kg = bio_kg_raw is Array
	if _has_bio_kg:
		_fill_float_grid(bio_kg_raw, _bio_kg)
	_fill_color_grid(terrain.get("mineral_rgb", null), _mineral_rgb)
	_fill_bool_grid(terrain.get("water", []), _water)
	_fill_bool_grid(terrain.get("coast", []), _coast)
	_has_data = not terrain.is_empty()
	_compute_ocean_mask()
	sea_level_elev = _compute_sea_level_elev()


func _compute_sea_level_elev() -> float:
	# Derive render sea-level elevation threshold from sim terrain.water and terrain.elevation.
	# If water and land elevations are separable (max_water <= min_land), use their midpoint.
	# If they overlap (e.g. inland lakes/depressions), sweep all candidate thresholds in O(n log n)
	# and pick the one minimizing misclassified cells (water >= t or land < t).
	if not _has_data or _elev.is_empty() or _water.is_empty():
		return 0.35
	var n: int = mini(_elev.size(), _water.size())
	var water_elevs := PackedFloat32Array()
	var land_elevs := PackedFloat32Array()
	var max_water: float = -INF
	var min_land: float = INF
	for i: int in range(n):
		var e: float = _elev[i]
		if _water[i] != 0:
			water_elevs.append(e)
			if e > max_water:
				max_water = e
		else:
			land_elevs.append(e)
			if e < min_land:
				min_land = e
	var w_cnt: int = water_elevs.size()
	var l_cnt: int = land_elevs.size()
	if w_cnt == 0 and l_cnt == 0:
		return 0.35
	if w_cnt == 0:
		return min_land - 1e-4
	if l_cnt == 0:
		return max_water + 1e-4
	if max_water <= min_land:
		return 0.5 * (max_water + min_land)

	water_elevs.sort()
	land_elevs.sort()
	var mid_ref: float = 0.5 * (max_water + min_land)
	var best_err: int = w_cnt # threshold below all cells: all water misclassified, 0 land misclassified
	var first_v: float = minf(water_elevs[0], land_elevs[0])
	var best_t: float = first_v - 1e-4
	var wi: int = 0
	var li: int = 0
	while wi < w_cnt or li < l_cnt:
		var v: float
		if wi < w_cnt and li < l_cnt:
			v = minf(water_elevs[wi], land_elevs[li])
		elif wi < w_cnt:
			v = water_elevs[wi]
		else:
			v = land_elevs[li]
		while wi < w_cnt and water_elevs[wi] <= v + 1e-7:
			wi += 1
		while li < l_cnt and land_elevs[li] <= v + 1e-7:
			li += 1
		var err: int = (w_cnt - wi) + li
		var cand_t: float
		if wi < w_cnt and li < l_cnt:
			cand_t = 0.5 * (v + minf(water_elevs[wi], land_elevs[li]))
		elif wi < w_cnt:
			cand_t = 0.5 * (v + water_elevs[wi])
		elif li < l_cnt:
			cand_t = 0.5 * (v + land_elevs[li])
		else:
			cand_t = v + 1e-4
		if err < best_err or (err == best_err and absf(cand_t - mid_ref) < absf(best_t - mid_ref)):
			best_err = err
			best_t = cand_t
	return best_t


func _fill_float_grid(raw: Variant, dst: PackedFloat32Array) -> void:
	if not (raw is Array):
		return
	var rows: Array = raw as Array
	var max_y: int = mini(world_h, rows.size())
	for y: int in range(max_y):
		var row_v: Variant = rows[y]
		if row_v is Array:
			var row: Array = row_v as Array
			var max_x: int = mini(world_w, row.size())
			var base: int = y * world_w
			for x: int in range(max_x):
				dst[base + x] = float(row[x])


func _fill_bool_grid(raw: Variant, dst: PackedByteArray) -> void:
	if not (raw is Array):
		return
	var rows: Array = raw as Array
	var max_y: int = mini(world_h, rows.size())
	for y: int in range(max_y):
		var row_v: Variant = rows[y]
		if row_v is Array:
			var row: Array = row_v as Array
			var max_x: int = mini(world_w, row.size())
			var base: int = y * world_w
			for x: int in range(max_x):
				dst[base + x] = 1 if bool(row[x]) else 0


func _fill_color_grid(raw: Variant, dst: PackedColorArray) -> void:
	if not (raw is Array):
		return
	var rows: Array = raw as Array
	var max_y: int = mini(world_h, rows.size())
	for y: int in range(max_y):
		var row_v: Variant = rows[y]
		if row_v is Array:
			var row: Array = row_v as Array
			var max_x: int = mini(world_w, row.size())
			var base: int = y * world_w
			for x: int in range(max_x):
				var cv: Variant = row[x]
				if cv is Array and (cv as Array).size() >= 3:
					var ca: Array = cv as Array
					dst[base + x] = Color(clampf(float(ca[0]), 0.0, 1.0), clampf(float(ca[1]), 0.0, 1.0), clampf(float(ca[2]), 0.0, 1.0), 1.0)


func set_cell_mineral_color(cx: int, cy: int, col: Color) -> void:
	if cx < 0 or cx >= world_w or cy < 0 or cy >= world_h or _mineral_rgb.is_empty():
		return
	_mineral_rgb[cy * world_w + cx] = Color(col.r, col.g, col.b, 1.0)


func sample_mineral_color(x_m: float, z_m: float) -> Color:
	if _mineral_rgb.is_empty():
		return Color(0.5, 0.5, 0.5, 1.0)
	var gx: float = clampf(x_m / CELL_SIZE_M - 0.5, 0.0, float(world_w - 1))
	var gz: float = clampf(z_m / CELL_SIZE_M - 0.5, 0.0, float(world_h - 1))
	var ix0: int = clampi(floori(gx), 0, world_w - 1)
	var iz0: int = clampi(floori(gz), 0, world_h - 1)
	var ix1: int = mini(ix0 + 1, world_w - 1)
	var iz1: int = mini(iz0 + 1, world_h - 1)
	var fx: float = gx - float(ix0)
	var fz: float = gz - float(iz0)
	var c00: Color = _mineral_rgb[iz0 * world_w + ix0]
	var c10: Color = _mineral_rgb[iz0 * world_w + ix1]
	var c01: Color = _mineral_rgb[iz1 * world_w + ix0]
	var c11: Color = _mineral_rgb[iz1 * world_w + ix1]
	return c00.lerp(c10, fx).lerp(c01.lerp(c11, fx), fz)


func sample_bio_kg(x_m: float, z_m: float) -> float:
	if not _has_bio_kg or _bio_kg.is_empty():
		return 0.0
	var gx: float = clampf(x_m / CELL_SIZE_M - 0.5, 0.0, float(world_w - 1))
	var gz: float = clampf(z_m / CELL_SIZE_M - 0.5, 0.0, float(world_h - 1))
	var ix0: int = clampi(floori(gx), 0, world_w - 1)
	var iz0: int = clampi(floori(gz), 0, world_h - 1)
	var ix1: int = mini(ix0 + 1, world_w - 1)
	var iz1: int = mini(iz0 + 1, world_h - 1)
	var fx: float = gx - float(ix0)
	var fz: float = gz - float(iz0)
	var b00: float = _bio_kg[iz0 * world_w + ix0]
	var b10: float = _bio_kg[iz0 * world_w + ix1]
	var b01: float = _bio_kg[iz1 * world_w + ix0]
	var b11: float = _bio_kg[iz1 * world_w + ix1]
	return lerpf(lerpf(b00, b10, fx), lerpf(b01, b11, fx), fz)


static func canopy_cover_from_bio_kg(bio_kg: float) -> float:
	# Physical canopy cover fraction from cell biomass (`eco.bio` in kg):
	#   cell_area = CELL_SIZE_M^2 = 1e6 m^2
	#   sigma_bio = bio_kg / cell_area  (kg/m^2)
	#   From mechanisms.producer_individuals (Greenhill buckling + Yoda self-thinning),
	#   a mature ~8 m tree has M_tree ~ 1500 kg and crown_r ~ 3.0 m -> A_crown = pi * r^2 ~ 28.3 m^2,
	#   giving woody crown areal mass sigma_crown = M_tree / A_crown ~ 53.0 kg/m^2.
	#   Photosynthetic foliage + understory mat is ~1% of woody stand mass
	#   (sigma_foliage ~ 0.55 kg/m^2 at closed canopy, LAI ~ 2.5); by Beer-Lambert:
	#   f_cover = 1.0 - exp(-sigma_bio / sigma_foliage).
	if bio_kg <= 0.0:
		return 0.0
	var cell_area_m2: float = CELL_SIZE_M * CELL_SIZE_M
	var sigma_bio: float = bio_kg / cell_area_m2
	const SIGMA_FOLIAGE_KG_M2: float = 0.55
	return clampf(1.0 - exp(-sigma_bio / SIGMA_FOLIAGE_KG_M2), 0.0, 0.92)


func frost_scale_k() -> float:
	if planet_t_span_k > 0.0:
		return maxf(planet_t_span_k * 0.25, 1.0)
	if solvent_melt_k > 0.0 and solvent_boil_k > solvent_melt_k:
		return maxf((solvent_boil_k - solvent_melt_k) * 0.25, 1.0)
	return 1.0


func sim_cell_raw(pos_m: Vector3) -> Vector2i:
	return Vector2i(floori(pos_m.x / CELL_SIZE_M), floori(pos_m.z / CELL_SIZE_M))


func sim_cell_clamped(pos_m: Vector3) -> Vector2i:
	return Vector2i(
		clampi(floori(pos_m.x / CELL_SIZE_M), 0, world_w - 1),
		clampi(floori(pos_m.z / CELL_SIZE_M), 0, world_h - 1)
	)


# --- Deterministic 64-bit integer hash & quintic value noise (order-independent) ---

static func _hash2i(ix: int, iz: int, seed: int) -> int:
	var h: int = (ix * 73856093) ^ (iz * 19349663) ^ (seed * 83492791)
	h = (h ^ (h >> 16)) * 0x45d9f3b
	h = (h ^ (h >> 16)) * 0x45d9f3b
	h = h ^ (h >> 16)
	return h


static func _hash_unit(ix: int, iz: int, seed: int) -> float:
	var h: int = _hash2i(ix, iz, seed) & 0x7FFFFFFF
	return float(h) / 2147483647.0


static func _hash_signed(ix: int, iz: int, seed: int) -> float:
	return _hash_unit(ix, iz, seed) * 2.0 - 1.0


static func _value_noise2(x: float, z: float, seed: int) -> float:
	var ix: int = floori(x)
	var iz: int = floori(z)
	var fx: float = x - float(ix)
	var fz: float = z - float(iz)
	var ux: float = fx * fx * fx * (fx * (fx * 6.0 - 15.0) + 10.0)
	var uz: float = fz * fz * fz * (fz * (fz * 6.0 - 15.0) + 10.0)

	var n00: float = _hash_signed(ix, iz, seed)
	var n10: float = _hash_signed(ix + 1, iz, seed)
	var n01: float = _hash_signed(ix, iz + 1, seed)
	var n11: float = _hash_signed(ix + 1, iz + 1, seed)

	var nx0: float = n00 + (n10 - n00) * ux
	var nx1: float = n01 + (n11 - n01) * ux
	return nx0 + (nx1 - nx0) * uz


func _fbm2(x_m: float, z_m: float, octaves: int) -> float:
	var sum: float = 0.0
	var amp: float = 0.55
	var freq: float = 1.0 / 240.0
	var norm: float = 0.0
	for i: int in range(octaves):
		sum += amp * _value_noise2(x_m * freq, z_m * freq, world_seed + i * 1013)
		norm += amp
		freq *= 2.35
		amp *= 0.48
	return sum / maxf(norm, 1e-6)


# --- Smooth Catmull-Rom / bicubic cell sampling with ocean falloff at planet edges ---

func _edge_ocean_factor(cx: int, cy: int) -> float:
	var dx: int = 0
	if cx < 0:
		dx = -cx
	elif cx >= world_w:
		dx = cx - (world_w - 1)
	var dy: int = 0
	if cy < 0:
		dy = -cy
	elif cy >= world_h:
		dy = cy - (world_h - 1)
	var d: float = sqrt(float(dx * dx + dy * dy))
	return clampf(d / 1.5, 0.0, 1.0)


func _cell_elev(cx: int, cy: int) -> float:
	if not _has_data:
		return 0.45
	var ccx: int = clampi(cx, 0, world_w - 1)
	var ccy: int = clampi(cy, 0, world_h - 1)
	var e: float = _elev[ccy * world_w + ccx]
	var out_f: float = _edge_ocean_factor(cx, cy)
	if out_f > 0.0:
		e = lerpf(e, 0.08, out_f)
	return e


func _cell_river(cx: int, cy: int) -> float:
	if cx < 0 or cx >= world_w or cy < 0 or cy >= world_h or not _has_data:
		return 0.0
	return _river[cy * world_w + cx]


func _cell_rough(cx: int, cy: int) -> float:
	if not _has_data:
		return 0.15
	var ccx: int = clampi(cx, 0, world_w - 1)
	var ccy: int = clampi(cy, 0, world_h - 1)
	var r: float = _rough[ccy * world_w + ccx]
	var out_f: float = _edge_ocean_factor(cx, cy)
	return lerpf(r, 0.06, out_f)


func _cell_temp(cx: int, cy: int) -> float:
	if not _has_data:
		return planet_mean_t_k
	var ccx: int = clampi(cx, 0, world_w - 1)
	var ccy: int = clampi(cy, 0, world_h - 1)
	return _temp_k[ccy * world_w + ccx]


func _cell_moist(cx: int, cy: int) -> float:
	if not _has_data:
		return 0.45
	var ccx: int = clampi(cx, 0, world_w - 1)
	var ccy: int = clampi(cy, 0, world_h - 1)
	var m: float = _moist[ccy * world_w + ccx]
	var out_f: float = _edge_ocean_factor(cx, cy)
	return lerpf(m, 1.0, out_f)


func _cell_bio(cx: int, cy: int) -> float:
	if cx < 0 or cx >= world_w or cy < 0 or cy >= world_h or not _has_data:
		return 0.0
	return _bio[cy * world_w + cx]


func _cell_water(cx: int, cy: int) -> float:
	if cx < 0 or cx >= world_w or cy < 0 or cy >= world_h:
		return 1.0
	if not _has_data:
		return 0.0
	return float(_water[cy * world_w + cx])


static func _catmull(p0: float, p1: float, p2: float, p3: float, t: float) -> float:
	var t2: float = t * t
	var t3: float = t2 * t
	return 0.5 * (
		(2.0 * p1)
		+ (-p0 + p2) * t
		+ (2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3) * t2
		+ (-p0 + 3.0 * p1 - 3.0 * p2 + p3) * t3
	)


func _sample_bicubic_elev(gx: float, gz: float) -> float:
	var ix: int = floori(gx)
	var iz: int = floori(gz)
	var fx: float = gx - float(ix)
	var fz: float = gz - float(iz)
	var r0: float = _catmull(_cell_elev(ix - 1, iz - 1), _cell_elev(ix, iz - 1), _cell_elev(ix + 1, iz - 1), _cell_elev(ix + 2, iz - 1), fx)
	var r1: float = _catmull(_cell_elev(ix - 1, iz), _cell_elev(ix, iz), _cell_elev(ix + 1, iz), _cell_elev(ix + 2, iz), fx)
	var r2: float = _catmull(_cell_elev(ix - 1, iz + 1), _cell_elev(ix, iz + 1), _cell_elev(ix + 1, iz + 1), _cell_elev(ix + 2, iz + 1), fx)
	var r3: float = _catmull(_cell_elev(ix - 1, iz + 2), _cell_elev(ix, iz + 2), _cell_elev(ix + 1, iz + 2), _cell_elev(ix + 2, iz + 2), fx)
	return clampf(_catmull(r0, r1, r2, r3, fz), 0.0, 1.0)


func _bilerp_field(gx: float, gz: float, fn: Callable) -> float:
	var ix: int = floori(gx)
	var iz: int = floori(gz)
	var fx: float = gx - float(ix)
	var fz: float = gz - float(iz)
	var ux: float = fx * fx * (3.0 - 2.0 * fx)
	var uz: float = fz * fz * (3.0 - 2.0 * fz)
	var v00: float = float(fn.call(ix, iz))
	var v10: float = float(fn.call(ix + 1, iz))
	var v01: float = float(fn.call(ix, iz + 1))
	var v11: float = float(fn.call(ix + 1, iz + 1))
	return lerpf(lerpf(v00, v10, ux), lerpf(v01, v11, ux), uz)


func height_m(x_m: float, z_m: float, octaves: int = 4) -> float:
	var gx: float = x_m / CELL_SIZE_M - 0.5
	var gz: float = z_m / CELL_SIZE_M - 0.5
	var ix: int = floori(gx)
	var iz: int = floori(gz)
	var fx: float = gx - float(ix)
	var fz: float = gz - float(iz)
	var ux: float = fx * fx * (3.0 - 2.0 * fx)
	var uz: float = fz * fz * (3.0 - 2.0 * fz)

	var elev: float = _sample_bicubic_elev(gx, gz)

	var r00: float = _cell_rough(ix, iz)
	var r10: float = _cell_rough(ix + 1, iz)
	var r01: float = _cell_rough(ix, iz + 1)
	var r11: float = _cell_rough(ix + 1, iz + 1)
	var rough: float = lerpf(lerpf(r00, r10, ux), lerpf(r01, r11, ux), uz)

	var rv00: float = _cell_river(ix, iz)
	var rv10: float = _cell_river(ix + 1, iz)
	var rv01: float = _cell_river(ix, iz + 1)
	var rv11: float = _cell_river(ix + 1, iz + 1)
	var river: float = lerpf(lerpf(rv00, rv10, ux), lerpf(rv01, rv11, ux), uz)

	var w00: float = _cell_water(ix, iz)
	var w10: float = _cell_water(ix + 1, iz)
	var w01: float = _cell_water(ix, iz + 1)
	var w11: float = _cell_water(ix + 1, iz + 1)
	var water_f: float = lerpf(lerpf(w00, w10, ux), lerpf(w01, w11, ux), uz)

	var fbm: float = _fbm2(x_m, z_m, octaves)
	var relief_amp: float = (0.85 + rough * 2.45) * (1.0 - water_f * 0.65)
	var h_m: float = 5.0 + elev * 10.2 + fbm * relief_amp

	# Shoreline strictly follows sim terrain.water without shifting interior land relief:
	# water_f <= 0.5 stays above WATER_SURFACE_M; water_f > 0.5 dips below into sea_bed_m.
	if water_f <= 0.5:
		var coast_t: float = clampf(water_f * 2.0, 0.0, 1.0)
		var s: float = coast_t * coast_t * (3.0 - 2.0 * coast_t)
		if h_m > WATER_SURFACE_M:
			h_m = lerpf(h_m, WATER_SURFACE_M, s)
		var min_land_m: float = WATER_SURFACE_M + 0.15 * (1.0 - s)
		h_m = maxf(h_m, min_land_m)
	else:
		var lake_t: float = clampf((water_f - 0.5) * 2.0, 0.0, 1.0)
		var s: float = lake_t * lake_t * (3.0 - 2.0 * lake_t)
		var sea_bed_m: float = 4.6 + fbm * 0.8
		var max_water_m: float = WATER_SURFACE_M - 0.25 * s
		h_m = lerpf(WATER_SURFACE_M, minf(h_m, sea_bed_m), s)
		h_m = minf(h_m, max_water_m)

	# Deterministic meandering river channel carving
	if river > 0.20 and water_f < 0.75:
		var warp: float = _value_noise2(x_m * 0.008, z_m * 0.008, world_seed + 4099) * 48.0
		var channel_d: float = absf(sin((x_m + warp) * 0.012 + cos((z_m - warp) * 0.011)))
		var carve_mask: float = clampf(1.0 - channel_d / 0.28, 0.0, 1.0) * clampf((river - 0.20) / 0.45, 0.0, 1.0)
		h_m = lerpf(h_m, WATER_SURFACE_M - 1.35, carve_mask * 0.88)

	return clampf(h_m, MIN_HEIGHT_M, MAX_HEIGHT_M)


func sample_fields(x_m: float, z_m: float) -> Dictionary:
	var gx: float = x_m / CELL_SIZE_M - 0.5
	var gz: float = z_m / CELL_SIZE_M - 0.5
	var ix: int = floori(gx)
	var iz: int = floori(gz)
	var fx: float = gx - float(ix)
	var fz: float = gz - float(iz)
	var ux: float = fx * fx * (3.0 - 2.0 * fx)
	var uz: float = fz * fz * (3.0 - 2.0 * fz)

	var elev: float = _sample_bicubic_elev(gx, gz)
	var temp_k: float = lerpf(lerpf(_cell_temp(ix, iz), _cell_temp(ix + 1, iz), ux), lerpf(_cell_temp(ix, iz + 1), _cell_temp(ix + 1, iz + 1), ux), uz)
	var moist: float = lerpf(lerpf(_cell_moist(ix, iz), _cell_moist(ix + 1, iz), ux), lerpf(_cell_moist(ix, iz + 1), _cell_moist(ix + 1, iz + 1), ux), uz)
	var bio: float = lerpf(lerpf(_cell_bio(ix, iz), _cell_bio(ix + 1, iz), ux), lerpf(_cell_bio(ix, iz + 1), _cell_bio(ix + 1, iz + 1), ux), uz)
	var river: float = lerpf(lerpf(_cell_river(ix, iz), _cell_river(ix + 1, iz), ux), lerpf(_cell_river(ix, iz + 1), _cell_river(ix + 1, iz + 1), ux), uz)
	var rough: float = lerpf(lerpf(_cell_rough(ix, iz), _cell_rough(ix + 1, iz), ux), lerpf(_cell_rough(ix, iz + 1), _cell_rough(ix + 1, iz + 1), ux), uz)
	var water_f: float = lerpf(lerpf(_cell_water(ix, iz), _cell_water(ix + 1, iz), ux), lerpf(_cell_water(ix, iz + 1), _cell_water(ix + 1, iz + 1), ux), uz)

	return {
		"elev": elev,
		"temp_K": temp_k,
		"moisture": moist,
		"bio_total": bio,
		"river": river,
		"roughness": rough,
		"water": water_f > 0.5,
		"height_m": height_m(x_m, z_m, 4),
	}


func surface_color(x_m: float, z_m: float, slope: float, h_m: float) -> Color:
	var f: Dictionary = sample_fields(x_m, z_m)
	var temp_k: float = float(f["temp_K"])
	var moist: float = clampf(float(f["moisture"]), 0.0, 1.0)

	# Derive surface color strictly from world data (mineral_rgb, producer_rgb, bio_kg,
	# moisture darkening, and solvent melting point) without hardcoded Earth palettes.
	var mineral_col: Color = sample_mineral_color(x_m, z_m)
	var wet_f: float = 1.0 if h_m < WATER_SURFACE_M else moist * clampf(1.0 - slope, 0.0, 1.0)
	var col: Color = mineral_col * lerpf(1.0, 0.62, wet_f)

	var f_cover: float = canopy_cover_from_bio_kg(sample_bio_kg(x_m, z_m))
	var cliff_mask: float = 1.0 - clampf((slope - 0.22) / 0.26, 0.0, 1.0)
	if h_m >= WATER_SURFACE_M and _has_producer_col and f_cover > 0.0:
		col = col.lerp(_producer_col, f_cover * cliff_mask)

	if solvent_melt_k > 0.0 and is_finite(temp_k) and temp_k < solvent_melt_k and h_m >= WATER_SURFACE_M:
		var frost_col: Color = _solvent_ice_col if _has_solvent_ice_col else mineral_col
		var cold_t: float = clampf((solvent_melt_k - temp_k) / frost_scale_k(), 0.0, 0.92)
		cold_t *= clampf(1.0 - slope * 1.5, 0.25, 1.0)
		col = col.lerp(frost_col, cold_t)

	return col


func prop_world_pos(sim_cx: int, sim_cy: int, lx: int, ly: int, grid_size: int, prop_id_str: String) -> Vector3:
	var g: float = float(maxi(1, grid_size))
	var cell_step_m: float = CELL_SIZE_M / g
	var h: int = prop_id_str.hash()
	var jx: float = (_hash_signed(h, sim_cx, world_seed + 71) * 0.32) * cell_step_m
	var jz: float = (_hash_signed(h, sim_cy, world_seed + 137) * 0.32) * cell_step_m
	var wx_m: float = float(sim_cx) * CELL_SIZE_M + (float(lx) + 0.5) * cell_step_m + jx
	var wz_m: float = float(sim_cy) * CELL_SIZE_M + (float(ly) + 0.5) * cell_step_m + jz
	var wy_m: float = height_m(wx_m, wz_m, 4)
	return Vector3(wx_m, wy_m, wz_m)


## Flood fill over sim `terrain.water` from the map edge (outside the map is sea).
## A water cell not reached is a lake: its surface is at its own elevation, not sea level.
func _compute_ocean_mask() -> void:
	var n: int = world_w * world_h
	_ocean = PackedByteArray()
	_ocean.resize(n)
	if _water.size() < n:
		return
	var stack: Array[int] = []
	for cy: int in range(world_h):
		for cx: int in range(world_w):
			if (cx == 0 or cy == 0 or cx == world_w - 1 or cy == world_h - 1) and _water[cy * world_w + cx] != 0:
				_ocean[cy * world_w + cx] = 1
				stack.append(cy * world_w + cx)
	while not stack.is_empty():
		var i: int = stack.pop_back()
		var x: int = i % world_w
		var y: int = i / world_w
		for d: Vector2i in [Vector2i(1, 0), Vector2i(-1, 0), Vector2i(0, 1), Vector2i(0, -1)]:
			var nx: int = x + d.x
			var ny: int = y + d.y
			if nx < 0 or ny < 0 or nx >= world_w or ny >= world_h:
				continue
			var j: int = ny * world_w + nx
			if _water[j] != 0 and _ocean[j] == 0:
				_ocean[j] = 1
				stack.append(j)


func _cell_ocean(cx: int, cy: int) -> float:
	if cx < 0 or cx >= world_w or cy < 0 or cy >= world_h:
		return 1.0
	if not _has_data or _ocean.is_empty():
		return _cell_water(cx, cy)
	return float(_ocean[cy * world_w + cx])


func is_lake_cell(cx: int, cy: int) -> bool:
	return _cell_water(cx, cy) > 0.5 and _cell_ocean(cx, cy) < 0.5
