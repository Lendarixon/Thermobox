class_name MeshJob
extends RefCounted

const VOXEL_SIZE: float = 0.5
const CHUNK_W: int = 32
const CHUNK_H: int = 40
const CHUNK_D: int = 32
const WATER_Y: int = 14
const VOXEL_SLICE: int = CHUNK_W * CHUNK_D
const SDF_W: int = CHUNK_W + 1
const SDF_D: int = CHUNK_D + 1
const SDF_SLICE: int = SDF_W * SDF_D
const CELL_H: int = CHUNK_H - 1
const EXT_CELL_W: int = CHUNK_W + 1
const EXT_CELL_D: int = CHUNK_D + 1
const EXT_CELL_SLICE: int = EXT_CELL_W * EXT_CELL_D
const TOTAL_EXT_CELLS: int = EXT_CELL_W * CELL_H * EXT_CELL_D
const SMOOTH_FACTOR: float = 0.42
const WATER_SURFACE_VOXEL_Y: float = float(WATER_Y) + 0.85
const AIR_CID: int = -1


static func _is_liquid_cid_temp(cid: int, temp_k: float, cid_meta: Dictionary) -> bool:
	if cid == AIR_CID:
		return false
	var m_v: Variant = cid_meta.get(cid, null)
	if m_v is Dictionary:
		var m: Dictionary = m_v as Dictionary
		var melt_k: float = float(m.get("melt_k", 273.15))
		var boil_k: float = float(m.get("boil_k", 373.15))
		return temp_k >= melt_k and temp_k < boil_k
	return false


static func _thermal_color(base_c: Color, temp_k: float) -> Color:
	var c: Color = base_c
	if temp_k < 273.15:
		var cold_t: float = clampf((273.15 - temp_k) / 60.0, 0.0, 0.55)
		c = c.lerp(Color(0.80, 0.90, 0.98, c.a), cold_t)
	elif temp_k > 390.0:
		var hot_t: float = clampf((temp_k - 390.0) / 800.0, 0.0, 0.65)
		c = c.lerp(Color(0.95, 0.36, 0.08, c.a), hot_t)
	return c


static func _lookup_cid_temp_ext(
	sx: int,
	sy: int,
	sz: int,
	cids: PackedInt32Array,
	temps: PackedFloat32Array,
	nx_p: Dictionary,
	nz_p: Dictionary,
	nxz_p: Dictionary
) -> Vector2:
	var src_cids: PackedInt32Array = cids
	var src_temps: PackedFloat32Array = temps
	var lx: int = sx
	var lz: int = sz
	if sx >= CHUNK_W and sz >= CHUNK_D:
		if not nxz_p.is_empty():
			src_cids = nxz_p["cids"] as PackedInt32Array
			src_temps = nxz_p["temps"] as PackedFloat32Array
			lx = clampi(sx - CHUNK_W, 0, CHUNK_W - 1)
			lz = clampi(sz - CHUNK_D, 0, CHUNK_D - 1)
		else:
			lx = CHUNK_W - 1
			lz = CHUNK_D - 1
	elif sx >= CHUNK_W:
		if not nx_p.is_empty():
			src_cids = nx_p["cids"] as PackedInt32Array
			src_temps = nx_p["temps"] as PackedFloat32Array
			lx = clampi(sx - CHUNK_W, 0, CHUNK_W - 1)
		else:
			lx = CHUNK_W - 1
	elif sz >= CHUNK_D:
		if not nz_p.is_empty():
			src_cids = nz_p["cids"] as PackedInt32Array
			src_temps = nz_p["temps"] as PackedFloat32Array
			lz = clampi(sz - CHUNK_D, 0, CHUNK_D - 1)
		else:
			lz = CHUNK_D - 1
	var vi: int = lx + lz * CHUNK_W + sy * VOXEL_SLICE
	return Vector2(float(src_cids[vi]), src_temps[vi])


static func _read_sdf_grid_ext(
	sx: int,
	sy: int,
	sz: int,
	sdfs: PackedFloat32Array,
	neighbors: Dictionary
) -> float:
	if sy < 0:
		return 2.5
	if sy >= CHUNK_H:
		return -2.5
	var n_key := Vector2i.ZERO
	var lx: int = sx
	var lz: int = sz
	if sx < 0:
		if sz < 0:
			n_key = Vector2i(-1, -1)
			lx = CHUNK_W + sx
			lz = CHUNK_D + sz
		elif sz > CHUNK_D:
			n_key = Vector2i(-1, 1)
			lx = CHUNK_W + sx
			lz = sz - CHUNK_D
		else:
			n_key = Vector2i(-1, 0)
			lx = CHUNK_W + sx
	elif sx > CHUNK_W:
		if sz < 0:
			n_key = Vector2i(1, -1)
			lx = sx - CHUNK_W
			lz = CHUNK_D + sz
		elif sz > CHUNK_D:
			n_key = Vector2i(1, 1)
			lx = sx - CHUNK_W
			lz = sz - CHUNK_D
		else:
			n_key = Vector2i(1, 0)
			lx = sx - CHUNK_W
	else:
		if sz < 0:
			n_key = Vector2i(0, -1)
			lz = CHUNK_D + sz
		elif sz > CHUNK_D:
			n_key = Vector2i(0, 1)
			lz = sz - CHUNK_D

	var src_sdfs: PackedFloat32Array = sdfs
	if n_key != Vector2i.ZERO:
		var nb: Dictionary = neighbors.get(n_key, {}) as Dictionary
		if nb.is_empty():
			lx = clampi(sx, 0, CHUNK_W)
			lz = clampi(sz, 0, CHUNK_D)
		else:
			src_sdfs = nb["sdfs"] as PackedFloat32Array
	lx = clampi(lx, 0, CHUNK_W)
	lz = clampi(lz, 0, CHUNK_D)
	return src_sdfs[lx + lz * SDF_W + sy * SDF_SLICE]


static func _sample_sdf_ext(
	fx: float,
	fy: float,
	fz: float,
	sdfs: PackedFloat32Array,
	neighbors: Dictionary
) -> float:
	var ix0: int = floori(fx)
	var iy0: int = clampi(floori(fy), 0, CHUNK_H - 2)
	var iz0: int = floori(fz)
	var tx: float = fx - float(ix0)
	var ty: float = clampf(fy - float(iy0), 0.0, 1.0)
	var tz: float = fz - float(iz0)

	var c000: float
	var c100: float
	var c010: float
	var c110: float
	var c001: float
	var c101: float
	var c011: float
	var c111: float

	if ix0 >= 0 and ix0 + 1 <= CHUNK_W and iz0 >= 0 and iz0 + 1 <= CHUNK_D:
		var b0: int = ix0 + iz0 * SDF_W + iy0 * SDF_SLICE
		c000 = sdfs[b0]
		c100 = sdfs[b0 + 1]
		c010 = sdfs[b0 + SDF_SLICE]
		c110 = sdfs[b0 + SDF_SLICE + 1]
		c001 = sdfs[b0 + SDF_W]
		c101 = sdfs[b0 + SDF_W + 1]
		c011 = sdfs[b0 + SDF_SLICE + SDF_W]
		c111 = sdfs[b0 + SDF_SLICE + SDF_W + 1]
	else:
		c000 = _read_sdf_grid_ext(ix0, iy0, iz0, sdfs, neighbors)
		c100 = _read_sdf_grid_ext(ix0 + 1, iy0, iz0, sdfs, neighbors)
		c010 = _read_sdf_grid_ext(ix0, iy0 + 1, iz0, sdfs, neighbors)
		c110 = _read_sdf_grid_ext(ix0 + 1, iy0 + 1, iz0, sdfs, neighbors)
		c001 = _read_sdf_grid_ext(ix0, iy0, iz0 + 1, sdfs, neighbors)
		c101 = _read_sdf_grid_ext(ix0 + 1, iy0, iz0 + 1, sdfs, neighbors)
		c011 = _read_sdf_grid_ext(ix0, iy0 + 1, iz0 + 1, sdfs, neighbors)
		c111 = _read_sdf_grid_ext(ix0 + 1, iy0 + 1, iz0 + 1, sdfs, neighbors)

	var x00: float = lerpf(c000, c100, tx)
	var x10: float = lerpf(c010, c110, tx)
	var x01: float = lerpf(c001, c101, tx)
	var x11: float = lerpf(c011, c111, tx)
	var y0v: float = lerpf(x00, x10, ty)
	var y1v: float = lerpf(x01, x11, ty)
	return lerpf(y0v, y1v, tz)


static func _get_cid_attr(cid: int, ambient_temp_k: float, cid_meta: Dictionary, cache: Dictionary) -> Array:
	if cache.has(cid):
		return cache[cid] as Array
	var m: Dictionary = cid_meta.get(cid, {}) as Dictionary
	var base_c: Color = m.get("base_col", Color(0.55, 0.55, 0.58, 1.0)) as Color
	var hard: float = float(m.get("hard", 0.4))
	var luster: float = float(m.get("luster", 0.25))
	var org_flag: float = float(m.get("org", 0.0))
	var amb_col: Color = _thermal_color(base_c, ambient_temp_k)
	amb_col.a = 1.0
	var amb_uv2 := Vector2(clampf((ambient_temp_k - 200.0) / 1000.0, 0.0, 2.0), org_flag)
	var info: Array = [base_c, Vector2(hard, luster), org_flag, amb_col, amb_uv2]
	cache[cid] = info
	return info


static func _emit_cell_vertex(
	x: int,
	y: int,
	z: int,
	s0: float, s1: float, s2: float, s3: float,
	s4: float, s5: float, s6: float, s7: float,
	mask: int,
	cids: PackedInt32Array,
	temps: PackedFloat32Array,
	nx_p: Dictionary,
	nz_p: Dictionary,
	nxz_pp: Dictionary,
	bedrock_cid: int,
	ambient_temp_k: float,
	cid_meta: Dictionary,
	attr_cache: Dictionary,
	liq_cache: Dictionary,
	op_verts: PackedVector3Array,
	op_cols: PackedColorArray,
	op_uvs: PackedVector2Array,
	op_uv2s: PackedVector2Array,
	vert_meta: PackedInt32Array
) -> int:
	var px: float = 0.0
	var py: float = 0.0
	var pz: float = 0.0
	var ec: int = 0
	var d: float = 0.0
	var t: float = 0.5

	if (mask & 1) != ((mask >> 1) & 1):
		d = s0 - s1
		t = clampf(s0 / d, 0.0, 1.0) if absf(d) > 1e-6 else 0.5
		px += t
		ec += 1
	if ((mask >> 2) & 1) != ((mask >> 3) & 1):
		d = s2 - s3
		t = clampf(s2 / d, 0.0, 1.0) if absf(d) > 1e-6 else 0.5
		px += t
		py += 1.0
		ec += 1
	if ((mask >> 4) & 1) != ((mask >> 5) & 1):
		d = s4 - s5
		t = clampf(s4 / d, 0.0, 1.0) if absf(d) > 1e-6 else 0.5
		px += t
		pz += 1.0
		ec += 1
	if ((mask >> 6) & 1) != ((mask >> 7) & 1):
		d = s6 - s7
		t = clampf(s6 / d, 0.0, 1.0) if absf(d) > 1e-6 else 0.5
		px += t
		py += 1.0
		pz += 1.0
		ec += 1

	if (mask & 1) != ((mask >> 2) & 1):
		d = s0 - s2
		t = clampf(s0 / d, 0.0, 1.0) if absf(d) > 1e-6 else 0.5
		py += t
		ec += 1
	if ((mask >> 1) & 1) != ((mask >> 3) & 1):
		d = s1 - s3
		t = clampf(s1 / d, 0.0, 1.0) if absf(d) > 1e-6 else 0.5
		px += 1.0
		py += t
		ec += 1
	if ((mask >> 4) & 1) != ((mask >> 6) & 1):
		d = s4 - s6
		t = clampf(s4 / d, 0.0, 1.0) if absf(d) > 1e-6 else 0.5
		py += t
		pz += 1.0
		ec += 1
	if ((mask >> 5) & 1) != ((mask >> 7) & 1):
		d = s5 - s7
		t = clampf(s5 / d, 0.0, 1.0) if absf(d) > 1e-6 else 0.5
		px += 1.0
		py += t
		pz += 1.0
		ec += 1

	if (mask & 1) != ((mask >> 4) & 1):
		d = s0 - s4
		t = clampf(s0 / d, 0.0, 1.0) if absf(d) > 1e-6 else 0.5
		pz += t
		ec += 1
	if ((mask >> 1) & 1) != ((mask >> 5) & 1):
		d = s1 - s5
		t = clampf(s1 / d, 0.0, 1.0) if absf(d) > 1e-6 else 0.5
		px += 1.0
		pz += t
		ec += 1
	if ((mask >> 2) & 1) != ((mask >> 6) & 1):
		d = s2 - s6
		t = clampf(s2 / d, 0.0, 1.0) if absf(d) > 1e-6 else 0.5
		py += 1.0
		pz += t
		ec += 1
	if ((mask >> 3) & 1) != ((mask >> 7) & 1):
		d = s3 - s7
		t = clampf(s3 / d, 0.0, 1.0) if absf(d) > 1e-6 else 0.5
		px += 1.0
		py += 1.0
		pz += t
		ec += 1

	var inv_ec: float = 1.0 / float(maxi(1, ec))
	var v_pos := Vector3(
		(float(x) + clampf(px * inv_ec, 0.0, 1.0)) * VOXEL_SIZE,
		(float(y) + clampf(py * inv_ec, 0.0, 1.0)) * VOXEL_SIZE,
		(float(z) + clampf(pz * inv_ec, 0.0, 1.0)) * VOXEL_SIZE
	)

	var corners: Array[float] = [s0, s1, s2, s3, s4, s5, s6, s7]
	var dom_cid: int = bedrock_cid
	var best_score: float = -1e9
	var t_sum: float = 0.0
	var t_wsum: float = 0.0
	var single_cid: int = -1
	var used_dict: bool = false
	var cid_weights: Dictionary = {}
	var all_local: bool = (x < CHUNK_W - 1 and z < CHUNK_D - 1)
	var v_base: int = x + z * CHUNK_W + y * VOXEL_SLICE

	for ci: int in range(8):
		if (mask & (1 << ci)) == 0:
			continue
		var cs: float = corners[ci]
		var ccid: int
		var ctemp: float
		if all_local:
			var v_off: int = v_base + (ci & 1) + ((ci >> 2) & 1) * CHUNK_W + ((ci >> 1) & 1) * VOXEL_SLICE
			ccid = cids[v_off]
			ctemp = temps[v_off]
		else:
			var ct: Vector2 = _lookup_cid_temp_ext(
				x + (ci & 1),
				y + ((ci >> 1) & 1),
				z + ((ci >> 2) & 1),
				cids, temps, nx_p, nz_p, nxz_pp
			)
			ccid = int(ct.x)
			ctemp = ct.y

		var w: float = maxf(0.08, cs)
		t_sum += ctemp * w
		t_wsum += w
		if ccid != AIR_CID:
			var lkey: int = ccid * 16384 + clampi(int(ctemp * 2.0), 0, 16383)
			var is_liq: bool
			if liq_cache.has(lkey):
				is_liq = bool(liq_cache[lkey])
			else:
				is_liq = _is_liquid_cid_temp(ccid, ctemp, cid_meta)
				liq_cache[lkey] = is_liq
			if not is_liq:
				var bonus: float = 0.0 if ccid == bedrock_cid else 0.25
				var add_w: float = w + bonus
				if not used_dict:
					if single_cid < 0 or single_cid == ccid:
						if single_cid < 0:
							single_cid = ccid
							best_score = add_w
							dom_cid = ccid
						else:
							best_score += add_w
					else:
						used_dict = true
						cid_weights[single_cid] = best_score
						cid_weights[ccid] = add_w
						if add_w > best_score:
							best_score = add_w
							dom_cid = ccid
				else:
					var prev_w: float = float(cid_weights.get(ccid, 0.0)) + add_w
					cid_weights[ccid] = prev_w
					if prev_w > best_score:
						best_score = prev_w
						dom_cid = ccid

	var cell_temp: float = ambient_temp_k
	if t_wsum > 1e-5:
		cell_temp = t_sum / t_wsum
	var cmeta: Array = _get_cid_attr(dom_cid, ambient_temp_k, cid_meta, attr_cache)
	var col: Color
	var uv2_val: Vector2
	if absf(cell_temp - ambient_temp_k) < 0.75:
		col = cmeta[3] as Color
		uv2_val = cmeta[4] as Vector2
	else:
		col = _thermal_color(cmeta[0] as Color, cell_temp)
		col.a = 1.0
		uv2_val = Vector2(clampf((cell_temp - 200.0) / 1000.0, 0.0, 2.0), float(cmeta[2]))

	var vi: int = op_verts.size()
	op_verts.append(v_pos)
	op_cols.append(col)
	op_uvs.append(cmeta[1] as Vector2)
	op_uv2s.append(uv2_val)
	var is_int: int = 1 if (x >= 1 and x <= CHUNK_W - 2 and z >= 1 and z <= CHUNK_D - 2 and y >= 2) else 0
	vert_meta.append(x | (y << 6) | (z << 12) | (mask << 18) | (is_int << 26))
	return vi


static func _build_water_arrays(snap: Dictionary, cid_meta: Dictionary) -> Array:
	var sdfs: PackedFloat32Array = snap["sdfs"] as PackedFloat32Array
	var cids: PackedInt32Array = snap["cids"] as PackedInt32Array
	var temps: PackedFloat32Array = snap["temps"] as PackedFloat32Array
	var neighbors: Dictionary = snap["neighbors"] as Dictionary
	var nx_p: Dictionary = neighbors.get(Vector2i(1, 0), {}) as Dictionary
	var nz_p: Dictionary = neighbors.get(Vector2i(0, 1), {}) as Dictionary
	var nxz_pp: Dictionary = neighbors.get(Vector2i(1, 1), {}) as Dictionary

	var w_y_off: int = WATER_Y * VOXEL_SLICE
	var has_liq: bool = false
	for i: int in range(VOXEL_SLICE):
		var c: int = cids[w_y_off + i]
		if c != AIR_CID and _is_liquid_cid_temp(c, temps[w_y_off + i], cid_meta):
			has_liq = true
			break
	if not has_liq and not nx_p.is_empty():
		var nc: PackedInt32Array = nx_p["cids"] as PackedInt32Array
		var nt: PackedFloat32Array = nx_p["temps"] as PackedFloat32Array
		for z: int in range(CHUNK_D):
			var vi: int = w_y_off + z * CHUNK_W
			if _is_liquid_cid_temp(nc[vi], nt[vi], cid_meta):
				has_liq = true
				break
	if not has_liq and not nz_p.is_empty():
		var nc: PackedInt32Array = nz_p["cids"] as PackedInt32Array
		var nt: PackedFloat32Array = nz_p["temps"] as PackedFloat32Array
		for x: int in range(CHUNK_W):
			var vi: int = w_y_off + x
			if _is_liquid_cid_temp(nc[vi], nt[vi], cid_meta):
				has_liq = true
				break
	if not has_liq:
		return []

	var corner_liq := PackedByteArray()
	corner_liq.resize(SDF_W * SDF_D)
	corner_liq.fill(0)
	var corner_open := PackedByteArray()
	corner_open.resize(SDF_W * SDF_D)
	corner_open.fill(0)
	var sdf_w_y1_off: int = (WATER_Y + 1) * SDF_SLICE

	for sz: int in range(SDF_D):
		var row_sdf: int = sdf_w_y1_off + sz * SDF_W
		var row_out: int = sz * SDF_W
		for sx: int in range(SDF_W):
			if sdfs[row_sdf + sx] <= 0.15:
				corner_open[row_out + sx] = 1
			var ccid: int
			var ctemp: float
			if sx < CHUNK_W and sz < CHUNK_D:
				var vi: int = w_y_off + sz * CHUNK_W + sx
				ccid = cids[vi]
				ctemp = temps[vi]
			else:
				var ct: Vector2 = _lookup_cid_temp_ext(sx, WATER_Y, sz, cids, temps, nx_p, nz_p, nxz_pp)
				ccid = int(ct.x)
				ctemp = ct.y
			if _is_liquid_cid_temp(ccid, ctemp, cid_meta):
				corner_liq[row_out + sx] = 1

	var quad_active := PackedByteArray()
	quad_active.resize(VOXEL_SLICE)
	quad_active.fill(0)
	var any_water: bool = false
	for z: int in range(CHUNK_D):
		var c0_row: int = z * SDF_W
		var c1_row: int = (z + 1) * SDF_W
		var q_row: int = z * CHUNK_W
		for x: int in range(CHUNK_W):
			var i00: int = c0_row + x
			var i10: int = i00 + 1
			var i01: int = c1_row + x
			var i11: int = i01 + 1
			if (corner_liq[i00] | corner_liq[i10] | corner_liq[i01] | corner_liq[i11]) != 0:
				if (corner_open[i00] | corner_open[i10] | corner_open[i01] | corner_open[i11]) != 0:
					quad_active[q_row + x] = 1
					any_water = true
	if not any_water:
		return []

	var grid_to_vert := PackedInt32Array()
	grid_to_vert.resize(SDF_W * SDF_D)
	grid_to_vert.fill(-1)

	var tr_verts := PackedVector3Array()
	var tr_norms := PackedVector3Array()
	var tr_cols := PackedColorArray()
	var tr_uvs := PackedVector2Array()
	var tr_uv2s := PackedVector2Array()
	var tr_idx := PackedInt32Array()
	var y_surf_m: float = WATER_SURFACE_VOXEL_Y * VOXEL_SIZE
	var water_tint := Color(0.14, 0.58, 0.88, 0.78)

	for z: int in range(CHUNK_D):
		var q_row: int = z * CHUNK_W
		for x: int in range(CHUNK_W):
			if quad_active[q_row + x] == 0:
				continue
			var corners_xz: Array[Vector2i] = [
				Vector2i(x, z), Vector2i(x + 1, z), Vector2i(x + 1, z + 1), Vector2i(x, z + 1)
			]
			var v_ids: Array[int] = [0, 0, 0, 0]
			for k: int in range(4):
				var vx: int = corners_xz[k].x
				var vz: int = corners_xz[k].y
				var g_idx: int = vx + vz * SDF_W
				var vi: int = grid_to_vert[g_idx]
				if vi < 0:
					vi = tr_verts.size()
					grid_to_vert[g_idx] = vi
					tr_verts.append(Vector3(float(vx) * VOXEL_SIZE, y_surf_m, float(vz) * VOXEL_SIZE))
					tr_norms.append(Vector3.UP)
					var s_w0: float = sdfs[vx + vz * SDF_W + WATER_Y * SDF_SLICE]
					var s_w1: float = sdfs[vx + vz * SDF_W + (WATER_Y + 1) * SDF_SLICE]
					var s_at_water: float = lerpf(s_w0, s_w1, 0.85)
					var shore_dist_norm: float = clampf(-s_at_water * 0.55, 0.0, 1.0)
					var s_below: float = sdfs[vx + vz * SDF_W + maxi(0, WATER_Y - 1) * SDF_SLICE]
					if s_below > 0.0:
						shore_dist_norm = minf(shore_dist_norm, clampf(0.45 - s_below * 0.25, 0.02, 0.35))
					var shallow_prox: float = 1.0 - shore_dist_norm
					var sx_c: int = mini(vx, CHUNK_W - 1)
					var sz_c: int = mini(vz, CHUNK_D - 1)
					var w_temp: float = temps[w_y_off + sz_c * CHUNK_W + sx_c]
					var w_col: Color = water_tint
					if w_temp > 340.0:
						w_col = water_tint.lerp(Color(0.32, 0.78, 0.88, 0.82), clampf((w_temp - 340.0) / 160.0, 0.0, 1.0) * 0.5)
					tr_cols.append(w_col)
					tr_uvs.append(Vector2(shore_dist_norm, shallow_prox))
					tr_uv2s.append(Vector2(clampf((w_temp - 200.0) / 1000.0, 0.0, 2.0), 0.0))
				v_ids[k] = vi
			tr_idx.append(v_ids[0])
			tr_idx.append(v_ids[1])
			tr_idx.append(v_ids[2])
			tr_idx.append(v_ids[0])
			tr_idx.append(v_ids[2])
			tr_idx.append(v_ids[3])

	if tr_verts.is_empty() or tr_idx.is_empty():
		return []
	var tr_arr: Array = []
	tr_arr.resize(Mesh.ARRAY_MAX)
	tr_arr[Mesh.ARRAY_VERTEX] = tr_verts
	tr_arr[Mesh.ARRAY_NORMAL] = tr_norms
	tr_arr[Mesh.ARRAY_COLOR] = tr_cols
	tr_arr[Mesh.ARRAY_TEX_UV] = tr_uvs
	tr_arr[Mesh.ARRAY_TEX_UV2] = tr_uv2s
	tr_arr[Mesh.ARRAY_INDEX] = tr_idx
	return tr_arr


static func build_mesh_arrays(snap: Dictionary) -> Dictionary:
	var t0_us: int = Time.get_ticks_usec()
	var cc: Vector2i = snap["chunk_coord"] as Vector2i
	var gen: int = int(snap["generation"])
	var sdfs: PackedFloat32Array = snap["sdfs"] as PackedFloat32Array
	var cids: PackedInt32Array = snap["cids"] as PackedInt32Array
	var temps: PackedFloat32Array = snap["temps"] as PackedFloat32Array
	var y_min_air: int = int(snap["y_min_air"])
	var y_max_solid: int = int(snap["y_max_solid"])
	var ambient_temp_k: float = float(snap["ambient_temp_k"])
	var bedrock_cid: int = int(snap["bedrock_cid"])
	var cid_meta: Dictionary = snap["cid_meta"] as Dictionary
	var neighbors: Dictionary = snap["neighbors"] as Dictionary

	var nx_p: Dictionary = neighbors.get(Vector2i(1, 0), {}) as Dictionary
	var nx_m: Dictionary = neighbors.get(Vector2i(-1, 0), {}) as Dictionary
	var nz_p: Dictionary = neighbors.get(Vector2i(0, 1), {}) as Dictionary
	var nz_m: Dictionary = neighbors.get(Vector2i(0, -1), {}) as Dictionary
	var nxz_pp: Dictionary = neighbors.get(Vector2i(1, 1), {}) as Dictionary

	var cell_to_vert := PackedInt32Array()
	cell_to_vert.resize(TOTAL_EXT_CELLS)
	cell_to_vert.fill(-1)

	var op_verts := PackedVector3Array()
	var op_cols := PackedColorArray()
	var op_uvs := PackedVector2Array()
	var op_uv2s := PackedVector2Array()
	var vert_meta := PackedInt32Array()
	var attr_cache: Dictionary = {}
	var liq_cache: Dictionary = {}

	var y_start: int = maxi(0, y_min_air - 1)
	var y_end: int = mini(CELL_H, y_max_solid + 1)
	for y: int in range(y_start, y_end):
		var y_sdf_off: int = y * SDF_SLICE
		var y_cell_off: int = y * EXT_CELL_SLICE
		for z: int in range(CHUNK_D):
			var row0: int = y_sdf_off + z * SDF_W
			var row1: int = row0 + SDF_W
			var row2: int = row0 + SDF_SLICE
			var row3: int = row2 + SDF_W
			var z_cell_off: int = y_cell_off + z * EXT_CELL_W
			var s0: float = sdfs[row0]
			var s2: float = sdfs[row2]
			var s4: float = sdfs[row1]
			var s6: float = sdfs[row3]
			var m_left: int = 0
			if s0 >= 0.0:
				m_left |= 1
			if s2 >= 0.0:
				m_left |= 4
			if s4 >= 0.0:
				m_left |= 16
			if s6 >= 0.0:
				m_left |= 64

			for sx: int in range(1, SDF_W):
				var s1: float = sdfs[row0 + sx]
				var s3: float = sdfs[row2 + sx]
				var s5: float = sdfs[row1 + sx]
				var s7: float = sdfs[row3 + sx]
				var m_right: int = 0
				if s1 >= 0.0:
					m_right |= 2
				if s3 >= 0.0:
					m_right |= 8
				if s5 >= 0.0:
					m_right |= 32
				if s7 >= 0.0:
					m_right |= 128

				var mask: int = m_left | m_right
				if mask != 0 and mask != 255:
					var cell_x: int = sx - 1
					var vi: int = _emit_cell_vertex(
						cell_x, y, z, s0, s1, s2, s3, s4, s5, s6, s7, mask,
						cids, temps, nx_p, nz_p, nxz_pp, bedrock_cid, ambient_temp_k,
						cid_meta, attr_cache, liq_cache,
						op_verts, op_cols, op_uvs, op_uv2s, vert_meta
					)
					cell_to_vert[z_cell_off + cell_x] = vi

				s0 = s1
				s2 = s3
				s4 = s5
				s6 = s7
				m_left = m_right >> 1

	var local_vert_count: int = op_verts.size()

	# Ghost seam cells on +X, +Z, +XZ
	if not nx_p.is_empty():
		var nsdfs: PackedFloat32Array = nx_p["sdfs"] as PackedFloat32Array
		var nx_y0: int = maxi(0, int(nx_p["y_min_air"]) - 1)
		var nx_y1: int = mini(CELL_H, int(nx_p["y_max_solid"]) + 1)
		for y: int in range(nx_y0, nx_y1):
			var y_sdf_off: int = y * SDF_SLICE
			var y_cell_off: int = y * EXT_CELL_SLICE
			for z: int in range(CHUNK_D):
				var nb0: int = y_sdf_off + z * SDF_W
				var s0: float = nsdfs[nb0]
				var s2: float = nsdfs[nb0 + SDF_SLICE]
				var s4: float = nsdfs[nb0 + SDF_W]
				var s6: float = nsdfs[nb0 + SDF_SLICE + SDF_W]
				var face_m: int = 0
				if s0 >= 0.0:
					face_m |= 1
				if s2 >= 0.0:
					face_m |= 4
				if s4 >= 0.0:
					face_m |= 16
				if s6 >= 0.0:
					face_m |= 64
				if face_m == 0 or face_m == 85:
					continue
				var s1: float = nsdfs[nb0 + 1]
				var s3: float = nsdfs[nb0 + SDF_SLICE + 1]
				var s5: float = nsdfs[nb0 + SDF_W + 1]
				var s7: float = nsdfs[nb0 + SDF_SLICE + SDF_W + 1]
				var mask: int = face_m
				if s1 >= 0.0:
					mask |= 2
				if s3 >= 0.0:
					mask |= 8
				if s5 >= 0.0:
					mask |= 32
				if s7 >= 0.0:
					mask |= 128
				var vi: int = _emit_cell_vertex(
					CHUNK_W, y, z, s0, s1, s2, s3, s4, s5, s6, s7, mask,
					cids, temps, nx_p, nz_p, nxz_pp, bedrock_cid, ambient_temp_k,
					cid_meta, attr_cache, liq_cache,
					op_verts, op_cols, op_uvs, op_uv2s, vert_meta
				)
				cell_to_vert[y_cell_off + z * EXT_CELL_W + CHUNK_W] = vi

	if not nz_p.is_empty():
		var nsdfs: PackedFloat32Array = nz_p["sdfs"] as PackedFloat32Array
		var nz_y0: int = maxi(0, int(nz_p["y_min_air"]) - 1)
		var nz_y1: int = mini(CELL_H, int(nz_p["y_max_solid"]) + 1)
		for y: int in range(nz_y0, nz_y1):
			var y_sdf_off: int = y * SDF_SLICE
			var y_cell_off: int = y * EXT_CELL_SLICE
			for x: int in range(CHUNK_W):
				var nb0: int = y_sdf_off + x
				var s0: float = nsdfs[nb0]
				var s1: float = nsdfs[nb0 + 1]
				var s2: float = nsdfs[nb0 + SDF_SLICE]
				var s3: float = nsdfs[nb0 + SDF_SLICE + 1]
				var face_m: int = 0
				if s0 >= 0.0:
					face_m |= 1
				if s1 >= 0.0:
					face_m |= 2
				if s2 >= 0.0:
					face_m |= 4
				if s3 >= 0.0:
					face_m |= 8
				if face_m == 0 or face_m == 15:
					continue
				var s4: float = nsdfs[nb0 + SDF_W]
				var s5: float = nsdfs[nb0 + SDF_W + 1]
				var s6: float = nsdfs[nb0 + SDF_SLICE + SDF_W]
				var s7: float = nsdfs[nb0 + SDF_SLICE + SDF_W + 1]
				var mask: int = face_m
				if s4 >= 0.0:
					mask |= 16
				if s5 >= 0.0:
					mask |= 32
				if s6 >= 0.0:
					mask |= 64
				if s7 >= 0.0:
					mask |= 128
				var vi: int = _emit_cell_vertex(
					x, y, CHUNK_D, s0, s1, s2, s3, s4, s5, s6, s7, mask,
					cids, temps, nx_p, nz_p, nxz_pp, bedrock_cid, ambient_temp_k,
					cid_meta, attr_cache, liq_cache,
					op_verts, op_cols, op_uvs, op_uv2s, vert_meta
				)
				cell_to_vert[y_cell_off + CHUNK_D * EXT_CELL_W + x] = vi

	if not nxz_pp.is_empty():
		var nsdfs: PackedFloat32Array = nxz_pp["sdfs"] as PackedFloat32Array
		var nxz_y0: int = maxi(0, int(nxz_pp["y_min_air"]) - 1)
		var nxz_y1: int = mini(CELL_H, int(nxz_pp["y_max_solid"]) + 1)
		for y: int in range(nxz_y0, nxz_y1):
			var nb0: int = y * SDF_SLICE
			var s0: float = nsdfs[nb0]
			var s2: float = nsdfs[nb0 + SDF_SLICE]
			if (s0 >= 0.0) == (s2 >= 0.0):
				continue
			var s1: float = nsdfs[nb0 + 1]
			var s3: float = nsdfs[nb0 + SDF_SLICE + 1]
			var s4: float = nsdfs[nb0 + SDF_W]
			var s5: float = nsdfs[nb0 + SDF_W + 1]
			var s6: float = nsdfs[nb0 + SDF_SLICE + SDF_W]
			var s7: float = nsdfs[nb0 + SDF_SLICE + SDF_W + 1]
			var mask: int = 0
			if s0 >= 0.0:
				mask |= 1
			if s1 >= 0.0:
				mask |= 2
			if s2 >= 0.0:
				mask |= 4
			if s3 >= 0.0:
				mask |= 8
			if s4 >= 0.0:
				mask |= 16
			if s5 >= 0.0:
				mask |= 32
			if s6 >= 0.0:
				mask |= 64
			if s7 >= 0.0:
				mask |= 128
			var vi: int = _emit_cell_vertex(
				CHUNK_W, y, CHUNK_D, s0, s1, s2, s3, s4, s5, s6, s7, mask,
				cids, temps, nx_p, nz_p, nxz_pp, bedrock_cid, ambient_temp_k,
				cid_meta, attr_cache, liq_cache,
				op_verts, op_cols, op_uvs, op_uv2s, vert_meta
			)
			cell_to_vert[y * EXT_CELL_SLICE + CHUNK_D * EXT_CELL_W + CHUNK_W] = vi

	var total_verts: int = op_verts.size()
	var quads := PackedInt32Array()
	var q_cap: int = maxi(16, total_verts * 5)
	quads.resize(q_cap)
	var q_ptr: int = 0
	var smooth_sum := PackedVector3Array()
	var smooth_cnt := PackedInt32Array()
	if total_verts > 0:
		smooth_sum.resize(total_verts)
		smooth_sum.fill(Vector3.ZERO)
		smooth_cnt.resize(total_verts)
		smooth_cnt.fill(0)

	var max_x_edge: int = CHUNK_W + 1 if not nx_p.is_empty() else CHUNK_W
	var max_z_edge: int = CHUNK_D + 1 if not nz_p.is_empty() else CHUNK_D

	for vi: int in range(total_verts):
		var vm: int = vert_meta[vi]
		var x: int = vm & 63
		var y: int = (vm >> 6) & 63
		var z: int = (vm >> 12) & 63
		var m: int = (vm >> 18) & 255
		var b0_bit: int = m & 1

		if x < CHUNK_W and y >= 1 and z >= 1 and z < max_z_edge:
			var b1_bit: int = (m >> 1) & 1
			if b0_bit != b1_bit:
				var q0: int = cell_to_vert[x + (z - 1) * EXT_CELL_W + (y - 1) * EXT_CELL_SLICE]
				var q1: int = cell_to_vert[x + (z - 1) * EXT_CELL_W + y * EXT_CELL_SLICE]
				var q2: int = vi
				var q3: int = cell_to_vert[x + z * EXT_CELL_W + (y - 1) * EXT_CELL_SLICE]
				if q0 >= 0 and q1 >= 0 and q3 >= 0:
					if q_ptr + 4 > q_cap:
						q_cap = q_cap * 2 + 16
						quads.resize(q_cap)
					if b0_bit != 0:
						quads[q_ptr] = q0; quads[q_ptr + 1] = q3; quads[q_ptr + 2] = q2; quads[q_ptr + 3] = q1
					else:
						quads[q_ptr] = q0; quads[q_ptr + 1] = q1; quads[q_ptr + 2] = q2; quads[q_ptr + 3] = q3
					q_ptr += 4
					var e13: Vector3 = op_verts[q1] + op_verts[q3]
					var e02: Vector3 = op_verts[q0] + op_verts[q2]
					smooth_sum[q0] += e13; smooth_cnt[q0] += 2
					smooth_sum[q2] += e13; smooth_cnt[q2] += 2
					smooth_sum[q1] += e02; smooth_cnt[q1] += 2
					smooth_sum[q3] += e02; smooth_cnt[q3] += 2

		if x >= 1 and z >= 1 and x < max_x_edge and z < max_z_edge:
			if not (x == CHUNK_W and z == CHUNK_D and nxz_pp.is_empty()):
				var b2_bit: int = (m >> 2) & 1
				if b0_bit != b2_bit:
					var q0: int = cell_to_vert[(x - 1) + (z - 1) * EXT_CELL_W + y * EXT_CELL_SLICE]
					var q1: int = cell_to_vert[x + (z - 1) * EXT_CELL_W + y * EXT_CELL_SLICE]
					var q2: int = vi
					var q3: int = cell_to_vert[(x - 1) + z * EXT_CELL_W + y * EXT_CELL_SLICE]
					if q0 >= 0 and q1 >= 0 and q3 >= 0:
						if q_ptr + 4 > q_cap:
							q_cap = q_cap * 2 + 16
							quads.resize(q_cap)
						if b0_bit != 0:
							quads[q_ptr] = q0; quads[q_ptr + 1] = q1; quads[q_ptr + 2] = q2; quads[q_ptr + 3] = q3
						else:
							quads[q_ptr] = q0; quads[q_ptr + 1] = q3; quads[q_ptr + 2] = q2; quads[q_ptr + 3] = q1
						q_ptr += 4
						var e13: Vector3 = op_verts[q1] + op_verts[q3]
						var e02: Vector3 = op_verts[q0] + op_verts[q2]
						smooth_sum[q0] += e13; smooth_cnt[q0] += 2
						smooth_sum[q2] += e13; smooth_cnt[q2] += 2
						smooth_sum[q1] += e02; smooth_cnt[q1] += 2
						smooth_sum[q3] += e02; smooth_cnt[q3] += 2

		if z < CHUNK_D and x >= 1 and y >= 1 and x < max_x_edge:
			var b4_bit: int = (m >> 4) & 1
			if b0_bit != b4_bit:
				var q0: int = cell_to_vert[(x - 1) + z * EXT_CELL_W + (y - 1) * EXT_CELL_SLICE]
				var q1: int = cell_to_vert[x + z * EXT_CELL_W + (y - 1) * EXT_CELL_SLICE]
				var q2: int = vi
				var q3: int = cell_to_vert[(x - 1) + z * EXT_CELL_W + y * EXT_CELL_SLICE]
				if q0 >= 0 and q1 >= 0 and q3 >= 0:
					if q_ptr + 4 > q_cap:
						q_cap = q_cap * 2 + 16
						quads.resize(q_cap)
					if b0_bit != 0:
						quads[q_ptr] = q0; quads[q_ptr + 1] = q3; quads[q_ptr + 2] = q2; quads[q_ptr + 3] = q1
					else:
						quads[q_ptr] = q0; quads[q_ptr + 1] = q1; quads[q_ptr + 2] = q2; quads[q_ptr + 3] = q3
					q_ptr += 4
					var e13: Vector3 = op_verts[q1] + op_verts[q3]
					var e02: Vector3 = op_verts[q0] + op_verts[q2]
					smooth_sum[q0] += e13; smooth_cnt[q0] += 2
					smooth_sum[q2] += e13; smooth_cnt[q2] += 2
					smooth_sum[q1] += e02; smooth_cnt[q1] += 2
					smooth_sum[q3] += e02; smooth_cnt[q3] += 2

	for vi: int in range(local_vert_count):
		if ((vert_meta[vi] >> 26) & 1) == 1 and smooth_cnt[vi] > 0:
			var avg_p: Vector3 = smooth_sum[vi] / float(smooth_cnt[vi])
			op_verts[vi] = op_verts[vi].lerp(avg_p, SMOOTH_FACTOR)

	var op_norms := PackedVector3Array()
	op_norms.resize(total_verts)
	op_norms.fill(Vector3.ZERO)

	var quad_count: int = q_ptr / 4
	var op_idx := PackedInt32Array()
	op_idx.resize(quad_count * 6)
	var col_faces := PackedVector3Array()
	col_faces.resize(quad_count * 6)

	var w_ptr: int = 0
	for qi: int in range(0, q_ptr, 4):
		var i0: int = quads[qi]
		var i1: int = quads[qi + 1]
		var i2: int = quads[qi + 2]
		var i3: int = quads[qi + 3]

		var v0: Vector3 = op_verts[i0]
		var v1: Vector3 = op_verts[i1]
		var v2: Vector3 = op_verts[i2]
		var v3: Vector3 = op_verts[i3]

		if v0.distance_squared_to(v2) <= v1.distance_squared_to(v3):
			op_idx[w_ptr] = i0; op_idx[w_ptr + 1] = i1; op_idx[w_ptr + 2] = i2
			op_idx[w_ptr + 3] = i0; op_idx[w_ptr + 4] = i2; op_idx[w_ptr + 5] = i3
			col_faces[w_ptr] = v0; col_faces[w_ptr + 1] = v1; col_faces[w_ptr + 2] = v2
			col_faces[w_ptr + 3] = v0; col_faces[w_ptr + 4] = v2; col_faces[w_ptr + 5] = v3
			var fn0: Vector3 = (v2 - v0).cross(v1 - v0)
			var fn1: Vector3 = (v3 - v0).cross(v2 - v0)
			op_norms[i0] += fn0 + fn1; op_norms[i1] += fn0; op_norms[i2] += fn0 + fn1; op_norms[i3] += fn1
		else:
			op_idx[w_ptr] = i1; op_idx[w_ptr + 1] = i2; op_idx[w_ptr + 2] = i3
			op_idx[w_ptr + 3] = i1; op_idx[w_ptr + 4] = i3; op_idx[w_ptr + 5] = i0
			col_faces[w_ptr] = v1; col_faces[w_ptr + 1] = v2; col_faces[w_ptr + 2] = v3
			col_faces[w_ptr + 3] = v1; col_faces[w_ptr + 4] = v3; col_faces[w_ptr + 5] = v0
			var fn0: Vector3 = (v3 - v1).cross(v2 - v1)
			var fn1: Vector3 = (v0 - v1).cross(v3 - v1)
			op_norms[i1] += fn0 + fn1; op_norms[i2] += fn0; op_norms[i3] += fn0 + fn1; op_norms[i0] += fn1
		w_ptr += 6

	for vi: int in range(total_verts):
		var vm: int = vert_meta[vi]
		var cx: int = vm & 63
		var cz: int = (vm >> 12) & 63
		var on_seam_x: bool = (cx == 0 and not nx_m.is_empty()) or (cx == CHUNK_W and not nx_p.is_empty())
		var on_seam_z: bool = (cz == 0 and not nz_m.is_empty()) or (cz == CHUNK_D and not nz_p.is_empty())
		if on_seam_x or on_seam_z:
			var gp: Vector3 = op_verts[vi] / VOXEL_SIZE
			var eps: float = 0.45
			var gx: float = _sample_sdf_ext(gp.x + eps, gp.y, gp.z, sdfs, neighbors) - _sample_sdf_ext(gp.x - eps, gp.y, gp.z, sdfs, neighbors)
			var gy: float = _sample_sdf_ext(gp.x, gp.y + eps, gp.z, sdfs, neighbors) - _sample_sdf_ext(gp.x, gp.y - eps, gp.z, sdfs, neighbors)
			var gz: float = _sample_sdf_ext(gp.x, gp.y, gp.z + eps, sdfs, neighbors) - _sample_sdf_ext(gp.x, gp.y, gp.z - eps, sdfs, neighbors)
			var grad_n := Vector3(-gx, -gy, -gz)
			if grad_n.length_squared() > 1e-8:
				op_norms[vi] = grad_n.normalized()
				continue
		var n: Vector3 = op_norms[vi]
		op_norms[vi] = n.normalized() if n.length_squared() > 1e-8 else Vector3.UP

	var op_arr: Array = []
	if not op_verts.is_empty() and not op_idx.is_empty():
		op_arr.resize(Mesh.ARRAY_MAX)
		op_arr[Mesh.ARRAY_VERTEX] = op_verts
		op_arr[Mesh.ARRAY_NORMAL] = op_norms
		op_arr[Mesh.ARRAY_COLOR] = op_cols
		op_arr[Mesh.ARRAY_TEX_UV] = op_uvs
		op_arr[Mesh.ARRAY_TEX_UV2] = op_uv2s
		op_arr[Mesh.ARRAY_INDEX] = op_idx

	var water_arr: Array = _build_water_arrays(snap, cid_meta)
	var build_ms: float = float(Time.get_ticks_usec() - t0_us) / 1000.0
	return {
		"chunk_coord": cc,
		"generation": gen,
		"op_arr": op_arr,
		"col_faces": col_faces,
		"water_arr": water_arr,
		"vert_count": op_verts.size(),
		"build_ms": build_ms,
	}
