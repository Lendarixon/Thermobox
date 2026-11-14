class_name TerrainField
extends RefCounted

const CELL_SIZE_M: float = 1000.0
const WATER_SURFACE_M: float = 7.425 # VoxelChunk.WATER_SURFACE_VOXEL_Y (14.85) * 0.5
const MIN_HEIGHT_M: float = 2.0
const MAX_HEIGHT_M: float = 18.0

var world_w: int = 16
var world_h: int = 16
var world_seed: int = 1
var planet_mean_t_k: float = 288.15

var _elev: PackedFloat32Array = PackedFloat32Array()
var _river: PackedFloat32Array = PackedFloat32Array()
var _rough: PackedFloat32Array = PackedFloat32Array()
var _liquid: PackedFloat32Array = PackedFloat32Array()
var _temp_k: PackedFloat32Array = PackedFloat32Array()
var _moist: PackedFloat32Array = PackedFloat32Array()
var _bio: PackedFloat32Array = PackedFloat32Array()
var _water: PackedByteArray = PackedByteArray()
var _coast: PackedByteArray = PackedByteArray()
var _has_data: bool = false


func set_from_overworld(ov: Dictionary) -> void:
	world_w = maxi(4, int(ov.get("width", 16)))
	world_h = maxi(4, int(ov.get("height", 16)))
	world_seed = int(ov.get("world_seed", 1))
	var planet: Dictionary = ov.get("planet", {}) as Dictionary
	planet_mean_t_k = float(planet.get("mean_T_K", 288.15))

	var n: int = world_w * world_h
	_elev.resize(n)
	_river.resize(n)
	_rough.resize(n)
	_liquid.resize(n)
	_temp_k.resize(n)
	_moist.resize(n)
	_bio.resize(n)
	_water.resize(n)
	_coast.resize(n)

	_elev.fill(0.45)
	_river.fill(0.0)
	_rough.fill(0.15)
	_liquid.fill(0.25)
	_temp_k.fill(planet_mean_t_k)
	_moist.fill(0.45)
	_bio.fill(0.0)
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
	_fill_bool_grid(terrain.get("water", []), _water)
	_fill_bool_grid(terrain.get("coast", []), _coast)
	_has_data = not terrain.is_empty()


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

	# Ocean basin smoothly dips below WATER_SURFACE_M when elevation is coastal/oceanic or outside bounds
	if elev < 0.27 or water_f > 0.35:
		var basin_e: float = clampf((0.28 - elev) / 0.14, 0.0, 1.0)
		var basin_t: float = maxf(basin_e, clampf((water_f - 0.25) / 0.55, 0.0, 1.0))
		basin_t = basin_t * basin_t * (3.0 - 2.0 * basin_t)
		var sea_bed_m: float = 4.6 + fbm * 0.8
		h_m = lerpf(h_m, sea_bed_m, basin_t)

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
	var bio: float = float(f["bio_total"])
	var elev: float = float(f["elev"])

	# Derive color strictly from physical fields (temperature, moisture, biomass, slope, elevation)
	var arid_col := Color(0.68, 0.56, 0.41)
	var moist_soil := Color(0.38, 0.34, 0.27)
	var rock_col := Color(0.46, 0.45, 0.47)
	var sand_col := Color(0.74, 0.68, 0.52)
	var bio_col := Color(0.24, 0.52, 0.28)
	var frost_col := Color(0.84, 0.91, 0.96)
	var hot_col := Color(0.56, 0.30, 0.22)

	var col: Color = arid_col.lerp(moist_soil, moist)
	var bio_factor: float = clampf(bio / 18.0, 0.0, 1.0) * clampf(moist * 1.4, 0.15, 1.0)
	col = col.lerp(bio_col, bio_factor * 0.85)

	# Shorelines & underwater seabed
	if h_m < WATER_SURFACE_M + 0.55:
		var shore_t: float = clampf((WATER_SURFACE_M + 0.55 - h_m) / 1.4, 0.0, 1.0)
		col = col.lerp(sand_col, shore_t * 0.78)

	# Steep slopes and high ridges expose mineral rock
	var rock_t: float = clampf(maxf((slope - 0.18) * 2.2, (elev - 0.68) * 2.1), 0.0, 1.0)
	col = col.lerp(rock_col, rock_t * 0.88)

	# Thermal tinting
	if temp_k < 273.15:
		var cold_t: float = clampf((273.15 - temp_k) / 35.0, 0.15, 0.92)
		col = col.lerp(frost_col, cold_t)
	elif temp_k > 325.0:
		var heat_t: float = clampf((temp_k - 325.0) / 90.0, 0.0, 0.75)
		col = col.lerp(hot_col, heat_t)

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
