class_name ObserverGroundCover
extends Node3D

## Renders sub-threshold ground cover (grass tufts) per 125 m mechanism patch
## from `mechanisms_patch` -> `ground_cover` using MultiMeshInstance3D.
##
## No hardcoded palette or biome rules: color, height range, radius, and density
## come directly from `ground_cover`.

# observer: max MultiMesh instances per patch and distance LOD tiers to keep frame time bounded
const MAX_TUFTS_PER_PATCH: int = 2048
const LOD_DIST_T0_M: float = 60.0
const LOD_DIST_T1_M: float = 130.0
const LOD_DIST_T2_M: float = 220.0
const LOD_DENSITY_BY_TIER: Array[float] = [1.0, 0.36, 0.14, 0.05]

static var _tuft_mesh: ArrayMesh = null
static var _tuft_material: StandardMaterial3D = null

var _patch_data: Dictionary = {} # Vector2i -> Dictionary {gc, origin_x, origin_z, size_m}
var _patch_nodes: Dictionary = {} # Vector2i -> MultiMeshInstance3D
var _patch_tiers: Dictionary = {} # Vector2i -> int
var _field: TerrainField = null
var _relief: ObserverRelief = null
var _last_cam_pos: Vector3 = Vector3.ZERO
var _has_cam_pos: bool = false


func configure(field: TerrainField, relief: ObserverRelief = null) -> void:
	_field = field
	_relief = relief
	clear_all()


func clear_all() -> void:
	for k: Variant in _patch_nodes.keys():
		var mmi: MultiMeshInstance3D = _patch_nodes[k] as MultiMeshInstance3D
		if mmi != null and is_instance_valid(mmi):
			mmi.queue_free()
	_patch_nodes.clear()
	_patch_data.clear()
	_patch_tiers.clear()


func remove_patch(pk: Vector2i) -> void:
	if _patch_nodes.has(pk):
		var mmi: MultiMeshInstance3D = _patch_nodes[pk] as MultiMeshInstance3D
		if mmi != null and is_instance_valid(mmi):
			mmi.queue_free()
		_patch_nodes.erase(pk)
	_patch_data.erase(pk)
	_patch_tiers.erase(pk)


func set_patch(pk: Vector2i, ground_cover: Variant, origin_x: float, origin_z: float, size_m: float) -> void:
	if not (ground_cover is Dictionary):
		remove_patch(pk)
		return
	var gc: Dictionary = ground_cover as Dictionary
	if gc.is_empty() or float(gc.get("count_per_m2", 0.0)) <= 0.0:
		remove_patch(pk)
		return
	_patch_data[pk] = {
		"gc": gc.duplicate(true),
		"origin_x": origin_x,
		"origin_z": origin_z,
		"size_m": size_m,
	}
	var tier: int = _compute_tier(origin_x, origin_z, size_m)
	_rebuild_patch(pk, tier)


func update_around(cam_pos: Vector3) -> void:
	_last_cam_pos = cam_pos
	_has_cam_pos = true
	for k: Variant in _patch_data.keys():
		var pk: Vector2i = k as Vector2i
		var entry: Dictionary = _patch_data[pk] as Dictionary
		var tier: int = _compute_tier(
			float(entry["origin_x"]),
			float(entry["origin_z"]),
			float(entry["size_m"])
		)
		if int(_patch_tiers.get(pk, -1)) != tier:
			_rebuild_patch(pk, tier)


func _compute_tier(origin_x: float, origin_z: float, size_m: float) -> int:
	if not _has_cam_pos:
		return 0
	var cx: float = origin_x + size_m * 0.5
	var cz: float = origin_z + size_m * 0.5
	var dist_xz: float = Vector2(cx - _last_cam_pos.x, cz - _last_cam_pos.z).length()
	if dist_xz < LOD_DIST_T0_M:
		return 0
	if dist_xz < LOD_DIST_T1_M:
		return 1
	if dist_xz < LOD_DIST_T2_M:
		return 2
	return 3


func _rebuild_patch(pk: Vector2i, tier: int) -> void:
	if _patch_nodes.has(pk):
		var old_mmi: MultiMeshInstance3D = _patch_nodes[pk] as MultiMeshInstance3D
		if old_mmi != null and is_instance_valid(old_mmi):
			old_mmi.queue_free()
		_patch_nodes.erase(pk)

	_patch_tiers[pk] = tier
	if not _patch_data.has(pk):
		return

	var entry: Dictionary = _patch_data[pk] as Dictionary
	var gc: Dictionary = entry["gc"] as Dictionary
	var origin_x: float = float(entry["origin_x"])
	var origin_z: float = float(entry["origin_z"])
	var size_m: float = float(entry["size_m"])
	var area_m2: float = size_m * size_m
	if area_m2 <= 0.0:
		return

	var count_per_m2: float = maxf(0.0, float(gc.get("count_per_m2", 0.0)))
	var n_phys: float = count_per_m2 * area_m2
	if n_phys <= 0.0:
		return

	# observer: LOD density reduction; tuft XZ scale grows by 1/sqrt(keep_frac) so area coverage stays invariant
	var lod_density: float = LOD_DENSITY_BY_TIER[clampi(tier, 0, LOD_DENSITY_BY_TIER.size() - 1)]
	var target_n: int = int(round(n_phys * lod_density))
	if target_n <= 0 and n_phys >= 0.5:
		target_n = 1
	var drawn_n: int = mini(target_n, MAX_TUFTS_PER_PATCH)
	if drawn_n <= 0:
		return

	var keep_frac: float = clampf(float(drawn_n) / maxf(n_phys, 1e-9), 1e-6, 1.0)
	var lod_xz_scale: float = 1.0 / sqrt(keep_frac)

	var h_mean: float = maxf(0.002, float(gc.get("height_mean_m", 0.05)))
	var h_max: float = maxf(0.002, float(gc.get("height_max_m", h_mean)))
	var h_lo: float = minf(h_mean, h_max)
	var h_hi: float = maxf(h_mean, h_max)

	var base_radius: float = float(gc.get("crown_radius_m", 0.0))
	if base_radius <= 0.0:
		var stem_r: float = float(gc.get("stem_radius_m", 0.0))
		base_radius = maxf(stem_r * 3.0, h_mean * 0.25)
	var radius_lod: float = maxf(0.005, base_radius * lod_xz_scale)

	var seed_val: int = int(gc.get("seed", 0))
	var tuft_col: Color = _srgb_to_linear_color(gc.get("color_rgb", null))

	var transforms: Array[Transform3D] = []
	transforms.resize(drawn_n)
	var valid_n: int = 0
	for i: int in range(drawn_n):
		var u: float = _hash01(seed_val, i, 1)
		var v: float = _hash01(seed_val, i, 2)
		var wx: float = origin_x + u * size_m
		var wz: float = origin_z + v * size_m
		var wy: float = _sample_height_m(wx, wz)
		if wy <= TerrainField.WATER_SURFACE_M:
			continue
		var th: float = _hash01(seed_val, i, 3)
		var tyaw: float = _hash01(seed_val, i, 4)
		var h_i: float = lerpf(h_lo, h_hi, th)
		var yaw: float = tyaw * TAU
		var basis := Basis(Vector3.UP, yaw).scaled(Vector3(radius_lod, h_i, radius_lod))
		transforms[valid_n] = Transform3D(basis, Vector3(wx, wy, wz))
		valid_n += 1

	if valid_n == 0:
		return
	transforms.resize(valid_n)

	var mm := MultiMesh.new()
	mm.transform_format = MultiMesh.TRANSFORM_3D
	mm.use_colors = true
	mm.mesh = _ensure_tuft_mesh()
	mm.instance_count = transforms.size()
	for idx: int in range(transforms.size()):
		mm.set_instance_transform(idx, transforms[idx])
		mm.set_instance_color(idx, tuft_col)

	var mmi := MultiMeshInstance3D.new()
	mmi.name = "GroundCover_%d_%d" % [pk.x, pk.y]
	mmi.multimesh = mm
	mmi.material_override = _ensure_material()
	mmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(mmi)
	_patch_nodes[pk] = mmi


func _sample_height_m(wx: float, wz: float) -> float:
	if _relief != null:
		return _relief.height_m(wx, wz, 4)
	if _field != null:
		return _field.height_m(wx, wz, 4)
	return TerrainField.WATER_SURFACE_M


static func _srgb_to_linear_color(rgb_v: Variant) -> Color:
	if rgb_v is Array:
		var rgb: Array = rgb_v as Array
		if rgb.size() >= 3:
			var c := Color(
				clampf(float(rgb[0]), 0.0, 1.0),
				clampf(float(rgb[1]), 0.0, 1.0),
				clampf(float(rgb[2]), 0.0, 1.0),
				1.0
			)
			return c.srgb_to_linear()
	return Color(0.5, 0.5, 0.5, 1.0).srgb_to_linear()


static func _hash01(seed_val: int, idx: int, salt: int) -> float:
	var x: int = (seed_val ^ (idx * 0x9E3779B9) ^ (salt * 0x85EBCA6B)) & 0xFFFFFFFF
	x = ((x >> 16) ^ x) * 0x45D9F3B & 0xFFFFFFFF
	x = ((x >> 16) ^ x) * 0x45D9F3B & 0xFFFFFFFF
	x = (x >> 16) ^ x
	return float(x & 0xFFFFFF) / 16777216.0


static func _ensure_material() -> StandardMaterial3D:
	if _tuft_material == null:
		_tuft_material = StandardMaterial3D.new()
		_tuft_material.vertex_color_use_as_albedo = true
		_tuft_material.cull_mode = BaseMaterial3D.CULL_DISABLED
		_tuft_material.roughness = 0.88
		_tuft_material.metallic = 0.0
		_tuft_material.shading_mode = BaseMaterial3D.SHADING_MODE_PER_PIXEL
	return _tuft_material


static func _ensure_tuft_mesh() -> ArrayMesh:
	if _tuft_mesh != null:
		return _tuft_mesh

	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)

	# 3 crossed tapered grass blades (0, 60, 120 deg) with root-to-tip AO vertex color.
	# Unit dimensions: radius = 1.0 in XZ, height = 1.0 in Y.
	var ao_root := Color(0.50, 0.50, 0.50, 1.0) # observer: root self-occlusion AO
	var ao_mid := Color(0.82, 0.82, 0.82, 1.0)
	var ao_tip := Color(1.0, 1.0, 1.0, 1.0)

	var angles: Array[float] = [0.0, PI / 3.0, 2.0 * PI / 3.0]
	for ang: float in angles:
		var dir := Vector3(cos(ang), 0.0, sin(ang))
		var nrm := Vector3(-sin(ang) * 0.35, 0.94, cos(ang) * 0.35).normalized()

		var b_l := -dir * 0.55
		var b_r := dir * 0.55
		var m_l := -dir * 0.85 + Vector3(0.0, 0.55, 0.0)
		var m_r := dir * 0.85 + Vector3(0.0, 0.55, 0.0)
		var t_l := -dir * 0.35 + Vector3(0.0, 1.0, 0.0)
		var t_r := dir * 0.35 + Vector3(0.0, 1.0, 0.0)

		# Lower quad (b_l, b_r, m_r, m_l)
		_emit_tri(st, b_l, b_r, m_r, ao_root, ao_root, ao_mid, nrm)
		_emit_tri(st, b_l, m_r, m_l, ao_root, ao_mid, ao_mid, nrm)
		# Upper quad (m_l, m_r, t_r, t_l)
		_emit_tri(st, m_l, m_r, t_r, ao_mid, ao_mid, ao_tip, nrm)
		_emit_tri(st, m_l, t_r, t_l, ao_mid, ao_tip, ao_tip, nrm)

	_tuft_mesh = st.commit()
	return _tuft_mesh


static func _emit_tri(
	st: SurfaceTool,
	a: Vector3,
	b: Vector3,
	c: Vector3,
	ca: Color,
	cb: Color,
	cc: Color,
	nrm: Vector3
) -> void:
	st.set_normal(nrm)
	st.set_color(ca)
	st.add_vertex(a)
	st.set_normal(nrm)
	st.set_color(cb)
	st.add_vertex(b)
	st.set_normal(nrm)
	st.set_color(cc)
	st.add_vertex(c)
