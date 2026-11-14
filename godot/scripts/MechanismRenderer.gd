class_name MechanismRenderer
extends Node3D

## Constructivist low-poly flat-shaded renderer for physical mechanism records
## produced by `thermobox/mechanisms.py` (producers, minerals, bodies).
##
## Supports bucketed MultiMeshInstance3D batching so 500+ producers and
## minerals render in a handful of draw calls.

static var _shared_material: StandardMaterial3D = null
static var _leaf_material: StandardMaterial3D = null
static var _leaf_texture: ImageTexture = null
static var _shadow_mat: StandardMaterial3D = null
static var _shadow_mesh: QuadMesh = null
static var _mesh_cache: Dictionary = {}
const NEUTRAL_NO_DATA_COLOR := Color(0.5, 0.5, 0.5, 1.0) # нет данных (нейтральный серый)
const LEAF_CARDS_PER_CLUSTER: int = 4 # observer: 4 перекрёстных квада на кластер кроны
var _multimesh_nodes: Array[MultiMeshInstance3D] = []
var _body_nodes: Array[Node3D] = []


func _ensure_material() -> StandardMaterial3D:
	if _shared_material == null:
		_shared_material = StandardMaterial3D.new()
		_shared_material.vertex_color_use_as_albedo = true
		_shared_material.roughness = 0.86
		_shared_material.metallic = 0.04
		_shared_material.shading_mode = BaseMaterial3D.SHADING_MODE_PER_PIXEL
		_shared_material.cull_mode = BaseMaterial3D.CULL_BACK
	return _shared_material


func _ensure_leaf_texture() -> ImageTexture:
	if _leaf_texture != null:
		return _leaf_texture
	var res: int = 128 # observer: процедурная текстура кластера листьев (128x128)
	var img := Image.create(res, res, false, Image.FORMAT_RGBA8)
	# 7 overlapping lanceolate leaves on a central twiglet: [base, tip, half_width]
	var leaves: Array = [
		[Vector2(0.50, 0.32), Vector2(0.50, 0.04), 0.14],
		[Vector2(0.50, 0.44), Vector2(0.16, 0.16), 0.135],
		[Vector2(0.50, 0.42), Vector2(0.84, 0.16), 0.135],
		[Vector2(0.50, 0.62), Vector2(0.08, 0.42), 0.145],
		[Vector2(0.50, 0.60), Vector2(0.92, 0.40), 0.145],
		[Vector2(0.50, 0.80), Vector2(0.15, 0.70), 0.135],
		[Vector2(0.50, 0.78), Vector2(0.85, 0.68), 0.135],
	]
	for py in range(res):
		var v_y: float = (float(py) + 0.5) / float(res)
		for px in range(res):
			var u_x: float = (float(px) + 0.5) / float(res)
			var p := Vector2(u_x, v_y)
			var alpha: float = 0.0
			var shade: float = 0.92

			# Central twiglet
			if p.y >= 0.24 and p.y <= 0.95 and absf(p.x - 0.50) <= 0.020:
				alpha = 1.0
				shade = 0.74

			for leaf in leaves:
				var base: Vector2 = leaf[0]
				var tip: Vector2 = leaf[1]
				var hw: float = float(leaf[2])
				var axis: Vector2 = tip - base
				var length: float = axis.length()
				if length < 1e-5:
					continue
				var dir: Vector2 = axis / length
				var perp := Vector2(-dir.y, dir.x)
				var rel: Vector2 = p - base
				var lu: float = rel.dot(dir) / length
				if lu < 0.0 or lu > 1.0:
					continue
				var lv: float = rel.dot(perp)
				var w_u: float = hw * pow(maxf(0.0, sin(PI * lu)), 0.72) * (1.0 - 0.16 * lu)
				if w_u < 1e-4:
					continue
				var d: float = absf(lv) / w_u
				var a_l: float = clampf(1.0 - smoothstep(0.86, 1.04, d), 0.0, 1.0)
				if a_l > alpha:
					alpha = a_l
					# Neutral grayscale variation (midrib/tip) so INSTANCE_COLOR hue is preserved
					shade = clampf(0.86 + 0.14 * lu - 0.07 * minf(d, 1.0), 0.76, 1.0)

			img.set_pixel(px, py, Color(shade, shade, shade, alpha))
	img.generate_mipmaps()
	_leaf_texture = ImageTexture.create_from_image(img)
	return _leaf_texture


func _ensure_leaf_material() -> StandardMaterial3D:
	if _leaf_material == null:
		_leaf_material = StandardMaterial3D.new()
		_leaf_material.vertex_color_use_as_albedo = true
		_leaf_material.albedo_texture = _ensure_leaf_texture()
		_leaf_material.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA_SCISSOR
		_leaf_material.alpha_scissor_threshold = 0.45
		_leaf_material.cull_mode = BaseMaterial3D.CULL_DISABLED
		_leaf_material.shading_mode = BaseMaterial3D.SHADING_MODE_PER_PIXEL
		_leaf_material.roughness = 0.78
		_leaf_material.metallic = 0.02
		_leaf_material.backlight_enabled = true
		_leaf_material.backlight = Color(0.32, 0.32, 0.32, 1.0) # нейтральное просвечивание листвы
		_leaf_material.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS
	return _leaf_material


func clear() -> void:
	for mm in _multimesh_nodes:
		if is_instance_valid(mm):
			mm.queue_free()
	_multimesh_nodes.clear()
	for bn in _body_nodes:
		if is_instance_valid(bn):
			bn.queue_free()
	_body_nodes.clear()


func render_records(records: Array, cell_size_m: float = 16.0, terrain_height_fn: Callable = Callable()) -> void:
	"""Batch-render an array of mechanism records using quantized MultiMesh buckets."""
	clear()

	# Group producers and minerals into quantized geometry buckets
	var prod_buckets: Dictionary = {}
	var min_buckets: Dictionary = {}

	for item in records:
		if not (item is Dictionary):
			continue
		var rec: Dictionary = item
		var kind: String = String(rec.get("kind", ""))
		if kind == "producer":
			var bkey: String = _producer_bucket_key(rec)
			if not prod_buckets.has(bkey):
				prod_buckets[bkey] = {"sample": rec, "items": []}
			(prod_buckets[bkey]["items"] as Array).append(rec)
		elif kind == "mineral":
			var mkey: String = _mineral_bucket_key(rec)
			if not min_buckets.has(mkey):
				min_buckets[mkey] = {"sample": rec, "items": []}
			(min_buckets[mkey]["items"] as Array).append(rec)
		elif kind == "body":
			var body_node := build_body_node(rec)
			var pos := _resolve_world_pos(rec, cell_size_m, terrain_height_fn)
			body_node.position = pos
			add_child(body_node)
			_body_nodes.append(body_node)

	# Emit MultiMeshInstance3D per producer bucket
	for bkey in prod_buckets.keys():
		var bucket: Dictionary = prod_buckets[bkey]
		var sample: Dictionary = bucket["sample"]
		var items: Array = bucket["items"]
		var mesh: ArrayMesh = _get_or_build_producer_unit_mesh(bkey, sample)
		_emit_multimesh_bucket(mesh, items, true, cell_size_m, terrain_height_fn)

	# Emit MultiMeshInstance3D per mineral bucket
	for mkey in min_buckets.keys():
		var bucket: Dictionary = min_buckets[mkey]
		var sample: Dictionary = bucket["sample"]
		var items: Array = bucket["items"]
		var mesh: ArrayMesh = _get_or_build_mineral_unit_mesh(mkey, sample)
		_emit_multimesh_bucket(mesh, items, false, cell_size_m, terrain_height_fn)


func _emit_multimesh_bucket(
	mesh: ArrayMesh,
	items: Array,
	is_producer: bool,
	cell_size_m: float,
	terrain_height_fn: Callable
) -> void:
	if items.is_empty():
		return
	var mm := MultiMesh.new()
	mm.transform_format = MultiMesh.TRANSFORM_3D
	mm.use_colors = true
	mm.mesh = mesh
	mm.instance_count = items.size()

	for i in range(items.size()):
		var rec: Dictionary = items[i]
		var pos := _resolve_world_pos(rec, cell_size_m, terrain_height_fn)
		var yaw: float = float(absi(hash(String(rec.get("id", str(i))))) % 628) * 0.01
		var basis := Basis(Vector3.UP, yaw)
		if is_producer:
			var h: float = maxf(0.02, float(rec["height_m"])) if rec.has("height_m") else 1.0 # нет данных
			basis = basis.scaled(Vector3(h, h, h))
		else:
			var sz: float = maxf(0.02, float(rec["size_m"])) if rec.has("size_m") else 0.4 # нет данных
			basis = basis.scaled(Vector3(sz, sz, sz))
		mm.set_instance_transform(i, Transform3D(basis, pos))
		mm.set_instance_color(i, _record_color(rec))

	var mmi := MultiMeshInstance3D.new()
	mmi.multimesh = mm
	if not is_producer:
		mmi.material_override = _ensure_material()
	add_child(mmi)
	_multimesh_nodes.append(mmi)


func _resolve_world_pos(rec: Dictionary, cell_size_m: float, terrain_height_fn: Callable) -> Vector3:
	if rec.has("world_pos") and rec["world_pos"] is Array and (rec["world_pos"] as Array).size() >= 3:
		var wp: Array = rec["world_pos"]
		return Vector3(float(wp[0]), float(wp[1]), float(wp[2]))
	var pl: Array = rec.get("pos_local", [0.5, 0.5])
	var lx: float = float(pl[0]) * cell_size_m if pl.size() > 0 else cell_size_m * 0.5
	var lz: float = float(pl[1]) * cell_size_m if pl.size() > 1 else cell_size_m * 0.5
	var ly: float = 0.0
	if terrain_height_fn.is_valid():
		ly = float(terrain_height_fn.call(lx, lz))
	return Vector3(lx, ly, lz)


func _record_color(rec: Dictionary) -> Color:
	var rgb_v: Variant = rec.get("color_rgb", null)
	if rgb_v is Array:
		var rgb: Array = rgb_v as Array
		if rgb.size() >= 3:
			return Color(float(rgb[0]), float(rgb[1]), float(rgb[2]), 1.0)
	# нет данных о цвете в записи механизма — нейтральный серый
	return NEUTRAL_NO_DATA_COLOR


# ---------------------------------------------------------------------------
# Quantized Bucket Keys
# ---------------------------------------------------------------------------

func _producer_metrics(rec: Dictionary, unit_height: bool) -> Dictionary:
	var h: float = maxf(0.02, float(rec["height_m"])) if rec.has("height_m") else 1.0 # нет данных
	var inv_h: float = (1.0 / h) if unit_height else 1.0
	var stem_r: float = maxf(1e-4, float(rec["stem_radius_m"]) * inv_h) if rec.has("stem_radius_m") else (0.05 if unit_height else 0.05 * h) # нет данных
	var crown_r: float = maxf(1e-4, float(rec["crown_radius_m"]) * inv_h) if rec.has("crown_radius_m") else (0.25 if unit_height else 0.25 * h) # нет данных
	var br: int = maxi(0, int(rec["branching"])) if rec.has("branching") else 0 # нет данных
	return {"h": h, "stem_r": stem_r, "crown_r": crown_r, "br": br}


const MAX_CROWN_CLUSTERS: int = 12 # observer: лимит кластеров кроны для батчинга MultiMesh
static var _ico_cache: Dictionary = {} # subdivisions -> {"verts": Array[Vector3], "faces": Array[Vector3i]}


func _producer_bucket_key(rec: Dictionary) -> String:
	var pm := _producer_metrics(rec, true)
	var br: int = mini(int(pm["br"]), MAX_CROWN_CLUSTERS)
	var stem_ratio: float = float(pm["stem_r"])
	var crown_ratio: float = float(pm["crown_r"])
	var q_stem: int = int(round(stem_ratio * 25.0))
	var q_crown: int = int(round(crown_ratio * 10.0))
	return "p_%d_%d_%d" % [br, q_stem, q_crown]


func _mineral_bucket_key(rec: Dictionary) -> String:
	var cl: String = String(rec.get("cleavage", "cubic"))
	var axes: Array = rec.get("cleavage_axes", [1.0, 1.0, 1.0])
	var ax: int = int(round(float(axes[0]) * 4.0)) if axes.size() > 0 else 4
	var ay: int = int(round(float(axes[1]) * 4.0)) if axes.size() > 1 else 4
	var az: int = int(round(float(axes[2]) * 4.0)) if axes.size() > 2 else 4
	return "m_%s_%d_%d_%d" % [cl, ax, ay, az]


# ---------------------------------------------------------------------------
# Unit-Scaled Procedural Low-Poly Mesh Builders
# ---------------------------------------------------------------------------

func _get_or_build_producer_unit_mesh(bkey: String, sample: Dictionary) -> ArrayMesh:
	if _mesh_cache.has(bkey):
		return _mesh_cache[bkey] as ArrayMesh
	var mesh := build_producer_mesh(sample, true)
	_mesh_cache[bkey] = mesh
	return mesh


func _get_or_build_mineral_unit_mesh(mkey: String, sample: Dictionary) -> ArrayMesh:
	if _mesh_cache.has(mkey):
		return _mesh_cache[mkey] as ArrayMesh
	var mesh := build_mineral_mesh(sample, true)
	_mesh_cache[mkey] = mesh
	return mesh


func build_producer_mesh(rec: Dictionary, unit_height: bool = false) -> ArrayMesh:
	"""Build smooth-shaded tapered trunk + branches + crossed leaf-card canopy."""
	var pm := _producer_metrics(rec, unit_height)
	var h: float = float(pm["h"])
	var stem_r: float = float(pm["stem_r"])
	var crown_r: float = float(pm["crown_r"])
	var trunk_h: float = 1.0 if unit_height else h
	var br: int = int(pm["br"])

	var verts := PackedVector3Array()
	var norms := PackedVector3Array()
	var cols := PackedColorArray()

	var leaf_verts := PackedVector3Array()
	var leaf_norms := PackedVector3Array()
	var leaf_cols := PackedColorArray()
	var leaf_uvs := PackedVector2Array()

	# Stem color: from record if provided; otherwise darker same hue via neutral AO multiplier
	# multiplied by INSTANCE_COLOR (color_rgb).
	var trunk_base_col := Color(0.36, 0.36, 0.36, 1.0) # observer: AO затемнение у основания ствола
	var trunk_top_col := Color(0.50, 0.50, 0.50, 1.0) # observer: AO затемнение ствола (тот же оттенок)
	var stem_rgb_v: Variant = rec.get("stem_color_rgb", null)
	if stem_rgb_v is Array and (stem_rgb_v as Array).size() >= 3:
		var srgb: Array = stem_rgb_v as Array
		trunk_top_col = Color(float(srgb[0]), float(srgb[1]), float(srgb[2]), 1.0)
		trunk_base_col = trunk_top_col * 0.78
	var crown_col := Color(1.0, 1.0, 1.0, 1.0)

	if br == 0:
		# Low herb / shrub: tapered stem + leaf-card rosette
		var crown_center0 := Vector3(0.0, trunk_h * 0.58, 0.0)
		_append_smooth_tapered_cylinder(
			verts, norms, cols,
			Vector3.ZERO,
			Vector3(0.0, trunk_h * 0.68, 0.0),
			stem_r,
			stem_r * 0.42,
			10, # observer: разрешение ствола
			trunk_base_col,
			trunk_top_col
		)
		for fi in range(3):
			var fang: float = float(fi) * (TAU / 3.0) + 0.4
			var f_pos := Vector3(cos(fang) * crown_r * 0.36, trunk_h * 0.48, sin(fang) * crown_r * 0.36)
			_append_leaf_cluster(leaf_verts, leaf_norms, leaf_cols, leaf_uvs, f_pos, crown_center0, crown_r * 0.56, fang, crown_col)
		var apex_pos0 := Vector3(0.0, trunk_h * 0.72, 0.0)
		_append_leaf_cluster(leaf_verts, leaf_norms, leaf_cols, leaf_uvs, apex_pos0, crown_center0, crown_r * 0.68, 1.1, crown_col)
		return _finalize_producer_mesh(verts, norms, cols, leaf_verts, leaf_norms, leaf_cols, leaf_uvs)

	# Main tapered trunk cylinder: stem_radius at base, tapering toward apex
	_append_smooth_tapered_cylinder(
		verts, norms, cols,
		Vector3.ZERO,
		Vector3(0.0, trunk_h * 0.84, 0.0),
		stem_r,
		stem_r * 0.30,
		10, # observer: разрешение ствола
		trunk_base_col,
		trunk_top_col
	)

	# Branches (tapered cylinders) + leaf-card clusters (min(branching, MAX_CROWN_CLUSTERS))
	var crown_center := Vector3(0.0, trunk_h * 0.68, 0.0)
	var n_clusters: int = mini(br, MAX_CROWN_CLUSTERS)
	for bi in range(n_clusters):
		var t_h: float = 0.5 if n_clusters == 1 else float(bi) / float(n_clusters - 1)
		var frac: float = 0.36 + 0.44 * t_h
		var ang: float = float(bi) * 2.399963 # golden angle
		var b_start := Vector3(0.0, trunk_h * frac, 0.0)
		var reach: float = crown_r * (0.72 - 0.24 * t_h)
		var b_end := b_start + Vector3(cos(ang) * reach, reach * 0.36 + trunk_h * 0.07, sin(ang) * reach)
		_append_smooth_tapered_cylinder(
			verts, norms, cols,
			b_start, b_end,
			stem_r * (0.44 - 0.14 * t_h),
			stem_r * (0.14 - 0.04 * t_h),
			7, # observer: разрешение ветви
			trunk_top_col,
			trunk_top_col
		)
		var lobe_r: float = crown_r * (0.50 + 0.10 * sin(float(bi) * 1.9))
		_append_leaf_cluster(leaf_verts, leaf_norms, leaf_cols, leaf_uvs, b_end, crown_center, lobe_r, ang, crown_col)

	# Apex canopy leaf-card cluster
	var apex_pos := Vector3(0.0, trunk_h * 0.84 + crown_r * 0.10, 0.0)
	var apex_r: float = crown_r * 0.60
	_append_leaf_cluster(leaf_verts, leaf_norms, leaf_cols, leaf_uvs, apex_pos, crown_center, apex_r, 0.75, crown_col)

	return _finalize_producer_mesh(verts, norms, cols, leaf_verts, leaf_norms, leaf_cols, leaf_uvs)


func build_mineral_mesh(rec: Dictionary, unit_size: bool = false) -> ArrayMesh:
	"""Build smooth-shaded boulder icosphere with deterministic noise displacement along cleavage_axes."""
	var sz: float = 1.0 if unit_size else maxf(0.02, float(rec.get("size_m", 0.4)))
	var axes_arr: Array = rec.get("cleavage_axes", [1.0, 1.0, 1.0])
	var ax: float = float(axes_arr[0]) if axes_arr.size() > 0 else 1.0
	var ay: float = float(axes_arr[1]) if axes_arr.size() > 1 else 1.0
	var az: float = float(axes_arr[2]) if axes_arr.size() > 2 else 1.0
	var cl: String = String(rec.get("cleavage", "cubic"))

	var verts := PackedVector3Array()
	var norms := PackedVector3Array()
	var cols := PackedColorArray()

	var base_scale := Vector3(ax, ay, az) * (sz * 0.5)
	var col := Color(1.0, 1.0, 1.0, 1.0)
	_append_boulder_icosphere(verts, norms, cols, base_scale, cl, col)

	return _finalize_array_mesh(verts, norms, cols)


func build_body_node(rec: Dictionary) -> Node3D:
	"""Build an articulated low-poly capsule organism from `body_shape` (no spacesuit)."""
	var root := Node3D.new()
	var col := _record_color(rec)
	var torso_mat := StandardMaterial3D.new()
	torso_mat.albedo_color = col
	torso_mat.roughness = 0.72
	var head_mat := StandardMaterial3D.new()
	head_mat.albedo_color = col.lightened(0.16)
	head_mat.roughness = 0.65
	var limb_mat := StandardMaterial3D.new()
	limb_mat.albedo_color = col.darkened(0.18)
	limb_mat.roughness = 0.78
	var eye_mat := StandardMaterial3D.new()
	eye_mat.albedo_color = Color(0.08, 0.08, 0.08, 1.0)
	eye_mat.roughness = 0.3

	if not (rec.has("torso_radius_m") and rec.has("torso_height_m") and rec.has("limb_radius_m") and rec.has("limb_length_m") and rec.has("n_supports")):
		# нет данных о морфологии: нейтральная сфера вместо выдуманного гуманоида
		var fallback_mesh := SphereMesh.new()
		fallback_mesh.radius = 0.35
		fallback_mesh.height = 0.70
		fallback_mesh.radial_segments = 10
		fallback_mesh.rings = 5
		var fallback_inst := MeshInstance3D.new()
		fallback_inst.mesh = fallback_mesh
		fallback_inst.material_override = torso_mat
		fallback_inst.position = Vector3(0.0, 0.35, 0.0)
		root.add_child(fallback_inst)
		root.set_meta("limb_pivots", [] as Array[Node3D])
		root.set_meta("n_supports", 0)
		root.set_meta("limb_length_m", 0.0)
		root.set_meta("head_top_y", 0.70)
		return root

	var torso_r: float = maxf(0.04, float(rec["torso_radius_m"]))
	var torso_h: float = maxf(0.10, float(rec["torso_height_m"]))
	var limb_r: float = maxf(0.02, float(rec["limb_radius_m"]))
	var limb_l: float = maxf(0.08, float(rec["limb_length_m"]))
	var n_sup: int = clampi(int(rec["n_supports"]), 2, 6)

	var limb_pivots: Array[Node3D] = []
	var head_r: float = maxf(0.05, torso_r * 0.66)
	var head_h: float = head_r * 2.15
	var head_top_y: float = limb_l + torso_h + head_h

	var torso_mesh := CapsuleMesh.new()
	torso_mesh.radius = torso_r
	torso_mesh.height = torso_h + torso_r * 1.4
	torso_mesh.radial_segments = 10
	torso_mesh.rings = 2

	var head_mesh := CapsuleMesh.new()
	head_mesh.radius = head_r
	head_mesh.height = head_h
	head_mesh.radial_segments = 10
	head_mesh.rings = 2

	var eye_mesh := SphereMesh.new()
	eye_mesh.radius = maxf(0.015, head_r * 0.22)
	eye_mesh.height = eye_mesh.radius * 2.0
	eye_mesh.radial_segments = 6
	eye_mesh.rings = 3

	var limb_mesh := CapsuleMesh.new()
	limb_mesh.radius = limb_r
	limb_mesh.height = limb_l
	limb_mesh.radial_segments = 8
	limb_mesh.rings = 1

	var body_pivot := Node3D.new()
	body_pivot.name = "BodyPivot"
	root.add_child(body_pivot)

	if n_sup == 2:
		# Bipedal silhouette: upright torso, distinct head on top, 2 legs + 2 arms
		var torso_inst := MeshInstance3D.new()
		torso_inst.mesh = torso_mesh
		torso_inst.material_override = torso_mat
		torso_inst.position = Vector3(0.0, limb_l + torso_h * 0.5, 0.0)
		body_pivot.add_child(torso_inst)

		var head_y: float = limb_l + torso_h + torso_r * 0.85 + head_r * 0.95
		var head_inst := MeshInstance3D.new()
		head_inst.mesh = head_mesh
		head_inst.material_override = head_mat
		head_inst.position = Vector3(0.0, head_y, torso_r * 0.12)
		body_pivot.add_child(head_inst)
		head_top_y = head_y + head_h * 0.5

		for side: float in [-1.0, 1.0]:
			var eye_inst := MeshInstance3D.new()
			eye_inst.mesh = eye_mesh
			eye_inst.material_override = eye_mat
			eye_inst.position = Vector3(side * head_r * 0.42, head_y + head_r * 0.15, torso_r * 0.12 + head_r * 0.88)
			body_pivot.add_child(eye_inst)

		# 2 hip-pivoted support legs
		var leg_offset_x: float = torso_r * 0.68
		for i: int in range(2):
			var side: float = -1.0 if i == 0 else 1.0
			var lp := Node3D.new()
			lp.position = Vector3(side * leg_offset_x, limb_l, 0.0)
			var l_inst := MeshInstance3D.new()
			l_inst.mesh = limb_mesh
			l_inst.material_override = limb_mat
			l_inst.position = Vector3(0.0, -limb_l * 0.5, 0.0)
			lp.add_child(l_inst)
			body_pivot.add_child(lp)
			limb_pivots.append(lp)

		# 2 shoulder-pivoted upper manipulators (counter-swing with legs)
		var arm_l: float = limb_l * 0.72
		var arm_mesh := CapsuleMesh.new()
		arm_mesh.radius = limb_r * 0.78
		arm_mesh.height = arm_l
		arm_mesh.radial_segments = 6
		arm_mesh.rings = 1
		for i: int in range(2):
			var side: float = -1.0 if i == 0 else 1.0
			var ap := Node3D.new()
			ap.position = Vector3(side * (torso_r + limb_r * 1.15), limb_l + torso_h * 0.82, 0.0)
			var a_inst := MeshInstance3D.new()
			a_inst.mesh = arm_mesh
			a_inst.material_override = limb_mat
			a_inst.position = Vector3(0.0, -arm_l * 0.45, 0.0)
			ap.add_child(a_inst)
			body_pivot.add_child(ap)
			limb_pivots.append(ap)
	else:
		# Quadruped / hexapod silhouette: horizontal torso, forward head (+Z), paired legs along flanks
		var torso_inst := MeshInstance3D.new()
		torso_inst.mesh = torso_mesh
		torso_inst.material_override = torso_mat
		torso_inst.rotation.x = PI * 0.46
		torso_inst.position = Vector3(0.0, limb_l + torso_r * 0.65, 0.0)
		body_pivot.add_child(torso_inst)

		var head_z: float = torso_h * 0.55 + head_r * 0.75
		var head_y: float = limb_l + torso_r * 1.15 + head_r * 0.35
		var head_inst := MeshInstance3D.new()
		head_inst.mesh = head_mesh
		head_inst.material_override = head_mat
		head_inst.rotation.x = PI * 0.25
		head_inst.position = Vector3(0.0, head_y, head_z)
		body_pivot.add_child(head_inst)
		head_top_y = head_y + head_h * 0.5

		for side: float in [-1.0, 1.0]:
			var eye_inst := MeshInstance3D.new()
			eye_inst.mesh = eye_mesh
			eye_inst.material_override = eye_mat
			eye_inst.position = Vector3(side * head_r * 0.42, head_y + head_r * 0.20, head_z + head_r * 0.82)
			body_pivot.add_child(eye_inst)

		var pairs: int = maxi(2, n_sup / 2)
		var span_z: float = torso_h * 0.72
		for pi: int in range(pairs):
			var frac: float = 0.0 if pairs == 1 else (float(pi) / float(pairs - 1) - 0.5)
			var lz: float = -frac * span_z # front pair at +Z, rear at -Z
			for si: int in range(2):
				var side: float = -1.0 if si == 0 else 1.0
				var lp := Node3D.new()
				lp.position = Vector3(side * (torso_r * 0.95 + limb_r), limb_l, lz)
				var l_inst := MeshInstance3D.new()
				l_inst.mesh = limb_mesh
				l_inst.material_override = limb_mat
				l_inst.position = Vector3(0.0, -limb_l * 0.5, 0.0)
				lp.add_child(l_inst)
				body_pivot.add_child(lp)
				limb_pivots.append(lp)

	root.set_meta("body_pivot", body_pivot)
	root.set_meta("limb_pivots", limb_pivots)
	root.set_meta("n_supports", n_sup)
	root.set_meta("head_top_y", head_top_y)
	root.set_meta("limb_length_m", limb_l)

	# Soft ground contact shadow disc for readability on bright/varied terrain
	_ensure_shadow_resources()
	var shadow_inst := MeshInstance3D.new()
	shadow_inst.name = "ShadowDisc"
	shadow_inst.mesh = _shadow_mesh
	shadow_inst.material_override = _shadow_mat
	var sh_r: float = maxf(torso_r * 2.4, 0.34)
	shadow_inst.scale = Vector3(sh_r, sh_r, 1.0)
	shadow_inst.rotation.x = -PI * 0.5
	shadow_inst.position = Vector3(0.0, 0.025, 0.0)
	shadow_inst.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	root.add_child(shadow_inst)

	return root


func _ensure_shadow_resources() -> void:
	if _shadow_mesh == null:
		_shadow_mesh = QuadMesh.new()
		_shadow_mesh.size = Vector2(2.0, 2.0)
	if _shadow_mat == null:
		var res := 32
		var img := Image.create(res, res, false, Image.FORMAT_RGBA8)
		var half: float = float(res - 1) * 0.5
		for y in range(res):
			for x in range(res):
				var dx: float = (float(x) - half) / half
				var dy: float = (float(y) - half) / half
				var r: float = sqrt(dx * dx + dy * dy)
				var a: float = clampf(1.0 - smoothstep(0.15, 0.98, r), 0.0, 1.0)
				img.set_pixel(x, y, Color(0.04, 0.04, 0.04, a * 0.45))
		var tex := ImageTexture.create_from_image(img)
		_shadow_mat = StandardMaterial3D.new()
		_shadow_mat.albedo_texture = tex
		_shadow_mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
		_shadow_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
		_shadow_mat.no_depth_test = false
		_shadow_mat.cull_mode = BaseMaterial3D.CULL_DISABLED


# ---------------------------------------------------------------------------
# Low-Level Flat-Shaded Geometry Helpers
# ---------------------------------------------------------------------------

func _finalize_array_mesh(verts: PackedVector3Array, norms: PackedVector3Array, cols: PackedColorArray) -> ArrayMesh:
	var arr: Array = []
	arr.resize(Mesh.ARRAY_MAX)
	arr[Mesh.ARRAY_VERTEX] = verts
	arr[Mesh.ARRAY_NORMAL] = norms
	arr[Mesh.ARRAY_COLOR] = cols
	var mesh := ArrayMesh.new()
	if verts.size() > 0:
		mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arr)
	return mesh


func _finalize_producer_mesh(
	verts: PackedVector3Array,
	norms: PackedVector3Array,
	cols: PackedColorArray,
	leaf_verts: PackedVector3Array,
	leaf_norms: PackedVector3Array,
	leaf_cols: PackedColorArray,
	leaf_uvs: PackedVector2Array
) -> ArrayMesh:
	var mesh := ArrayMesh.new()
	if verts.size() > 0:
		var arr_wood: Array = []
		arr_wood.resize(Mesh.ARRAY_MAX)
		arr_wood[Mesh.ARRAY_VERTEX] = verts
		arr_wood[Mesh.ARRAY_NORMAL] = norms
		arr_wood[Mesh.ARRAY_COLOR] = cols
		mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arr_wood)
		mesh.surface_set_material(mesh.get_surface_count() - 1, _ensure_material())
	if leaf_verts.size() > 0:
		var arr_leaf: Array = []
		arr_leaf.resize(Mesh.ARRAY_MAX)
		arr_leaf[Mesh.ARRAY_VERTEX] = leaf_verts
		arr_leaf[Mesh.ARRAY_NORMAL] = leaf_norms
		arr_leaf[Mesh.ARRAY_COLOR] = leaf_cols
		arr_leaf[Mesh.ARRAY_TEX_UV] = leaf_uvs
		mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arr_leaf)
		mesh.surface_set_material(mesh.get_surface_count() - 1, _ensure_leaf_material())
	return mesh


func _append_leaf_cluster(
	verts: PackedVector3Array,
	norms: PackedVector3Array,
	cols: PackedColorArray,
	uvs: PackedVector2Array,
	cluster_center: Vector3,
	crown_center: Vector3,
	lobe_r: float,
	seed_ang: float,
	col: Color
) -> void:
	var hw: float = lobe_r * 1.05
	var hh: float = lobe_r * 0.92
	# 4 crossed quads at varied yaw/pitch so the foliage cluster has 3D volume from every angle
	var yaws: Array[float] = [seed_ang, seed_ang + PI * 0.5, seed_ang + PI * 0.25, seed_ang + PI * 0.75]
	var tilts: Array[float] = [0.16, -0.18, 0.64, -0.58]
	for qi in range(LEAF_CARDS_PER_CLUSTER):
		var rot := Basis(Vector3.UP, yaws[qi]) * Basis(Vector3.RIGHT, tilts[qi])
		var offset: Vector3 = rot.z * (lobe_r * 0.06 * (1.0 if (qi % 2) == 0 else -1.0))
		_append_leaf_quad(verts, norms, cols, uvs, cluster_center + offset, crown_center, cluster_center, rot, hw, hh, col)


func _append_leaf_quad(
	verts: PackedVector3Array,
	norms: PackedVector3Array,
	cols: PackedColorArray,
	uvs: PackedVector2Array,
	center: Vector3,
	crown_center: Vector3,
	cluster_center: Vector3,
	rot: Basis,
	hw: float,
	hh: float,
	col: Color
) -> void:
	var right: Vector3 = rot.x * hw
	var up: Vector3 = rot.y * hh
	# Quad corners: BL, BR, TR, TL (UV y=1 at bottom, y=0 at top of leaf sprig)
	var p0: Vector3 = center - right - up
	var p1: Vector3 = center + right - up
	var p2: Vector3 = center + right + up
	var p3: Vector3 = center - right + up
	var uv0 := Vector2(0.0, 1.0)
	var uv1 := Vector2(1.0, 1.0)
	var uv2 := Vector2(1.0, 0.0)
	var uv3 := Vector2(0.0, 0.0)

	var pts: Array[Vector3] = [p0, p1, p2, p3]
	var q_norms: Array[Vector3] = []
	var q_cols: Array[Color] = []
	q_norms.resize(4)
	q_cols.resize(4)
	var ref_span: float = maxf(hw, 1e-4)
	for i in range(4):
		var p: Vector3 = pts[i]
		# Outward normal from crown center (blended with cluster center) for soft volumetric lighting
		var out_v: Vector3 = (p - crown_center) * 0.65 + (p - cluster_center) * 0.35
		if out_v.length_squared() < 1e-8:
			out_v = Vector3.UP
		var n: Vector3 = out_v.normalized()
		q_norms[i] = n
		# Subtle neutral AO from vertical/outward position (preserves INSTANCE_COLOR hue)
		var ao: float = lerpf(0.78, 1.0, clampf(n.y * 0.5 + 0.5, 0.0, 1.0))
		ao *= lerpf(0.90, 1.0, clampf((p - cluster_center).length() / (ref_span * 1.4), 0.0, 1.0))
		q_cols[i] = Color(col.r * ao, col.g * ao, col.b * ao, col.a)

	# Triangle 1: p0, p1, p2
	verts.append(p0); verts.append(p1); verts.append(p2)
	norms.append(q_norms[0]); norms.append(q_norms[1]); norms.append(q_norms[2])
	cols.append(q_cols[0]); cols.append(q_cols[1]); cols.append(q_cols[2])
	uvs.append(uv0); uvs.append(uv1); uvs.append(uv2)
	# Triangle 2: p0, p2, p3
	verts.append(p0); verts.append(p2); verts.append(p3)
	norms.append(q_norms[0]); norms.append(q_norms[2]); norms.append(q_norms[3])
	cols.append(q_cols[0]); cols.append(q_cols[2]); cols.append(q_cols[3])
	uvs.append(uv0); uvs.append(uv2); uvs.append(uv3)


func _push_flat_tri(
	verts: PackedVector3Array,
	norms: PackedVector3Array,
	cols: PackedColorArray,
	a: Vector3,
	b: Vector3,
	c: Vector3,
	outward_hint: Vector3,
	col: Color
) -> void:
	# In Godot 4 (CW front-face), (c - a).cross(b - a) points outward.
	var n: Vector3 = (c - a).cross(b - a)
	if n.length_squared() < 1e-12:
		return
	if n.dot(outward_hint) < 0.0:
		var tmp: Vector3 = b
		b = c
		c = tmp
		n = -n
	n = n.normalized()
	verts.append(a)
	verts.append(b)
	verts.append(c)
	norms.append(n)
	norms.append(n)
	norms.append(n)
	cols.append(col)
	cols.append(col)
	cols.append(col)


func _append_smooth_tapered_cylinder(
	verts: PackedVector3Array,
	norms: PackedVector3Array,
	cols: PackedColorArray,
	p0: Vector3,
	p1: Vector3,
	r0: float,
	r1: float,
	sides: int,
	col_bot: Color,
	col_top: Color
) -> void:
	var axis: Vector3 = p1 - p0
	var length: float = axis.length()
	if length < 1e-6:
		return
	var dir: Vector3 = axis / length
	var ref: Vector3 = Vector3.RIGHT if absf(dir.y) > 0.9 else Vector3.UP
	var tangent: Vector3 = dir.cross(ref).normalized()
	var bitangent: Vector3 = dir.cross(tangent).normalized()
	var slope: float = (r0 - r1) / length

	for i in range(sides):
		var a0: float = (float(i) / float(sides)) * TAU
		var a1: float = (float(i + 1) / float(sides)) * TAU
		var d0: Vector3 = tangent * cos(a0) + bitangent * sin(a0)
		var d1: Vector3 = tangent * cos(a1) + bitangent * sin(a1)
		var b0: Vector3 = p0 + d0 * r0
		var b1: Vector3 = p0 + d1 * r0
		var t0: Vector3 = p1 + d0 * r1
		var t1: Vector3 = p1 + d1 * r1
		var n0: Vector3 = (d0 + dir * slope).normalized()
		var n1: Vector3 = (d1 + dir * slope).normalized()
		var out_dir: Vector3 = (d0 + d1) * 0.5
		_push_smooth_tri(verts, norms, cols, b0, t0, t1, n0, n0, n1, out_dir, col_bot, col_top, col_top)
		_push_smooth_tri(verts, norms, cols, b0, t1, b1, n0, n1, n1, out_dir, col_bot, col_top, col_bot)
		# Flat end caps
		_push_flat_tri(verts, norms, cols, p1, t1, t0, dir, col_top)
		_push_flat_tri(verts, norms, cols, p0, b0, b1, -dir, col_bot)


func _push_smooth_tri(
	verts: PackedVector3Array,
	norms: PackedVector3Array,
	cols: PackedColorArray,
	a: Vector3,
	b: Vector3,
	c: Vector3,
	na: Vector3,
	nb: Vector3,
	nc: Vector3,
	outward_hint: Vector3,
	ca: Color,
	cb: Color,
	cc: Color
) -> void:
	# In Godot 4 (CW front-face), (c - a).cross(b - a) points outward.
	var fn: Vector3 = (c - a).cross(b - a)
	if fn.length_squared() < 1e-12:
		return
	if fn.dot(outward_hint) < 0.0:
		verts.append(a)
		verts.append(c)
		verts.append(b)
		norms.append(na)
		norms.append(nc)
		norms.append(nb)
		cols.append(ca)
		cols.append(cc)
		cols.append(cb)
	else:
		verts.append(a)
		verts.append(b)
		verts.append(c)
		norms.append(na)
		norms.append(nb)
		norms.append(nc)
		cols.append(ca)
		cols.append(cb)
		cols.append(cc)


const _ICO_PHI: float = 1.61803398875
const _ICO_VERTS: Array[Vector3] = [
	Vector3(-1, _ICO_PHI, 0), Vector3(1, _ICO_PHI, 0), Vector3(-1, -_ICO_PHI, 0), Vector3(1, -_ICO_PHI, 0),
	Vector3(0, -1, _ICO_PHI), Vector3(0, 1, _ICO_PHI), Vector3(0, -1, -_ICO_PHI), Vector3(0, 1, -_ICO_PHI),
	Vector3(_ICO_PHI, 0, -1), Vector3(_ICO_PHI, 0, 1), Vector3(-_ICO_PHI, 0, -1), Vector3(-_ICO_PHI, 0, 1),
]
const _ICO_FACES: Array[Vector3i] = [
	Vector3i(0, 11, 5), Vector3i(0, 5, 1), Vector3i(0, 1, 7), Vector3i(0, 7, 10), Vector3i(0, 10, 11),
	Vector3i(1, 5, 9), Vector3i(5, 11, 4), Vector3i(11, 10, 2), Vector3i(10, 7, 6), Vector3i(7, 1, 8),
	Vector3i(3, 9, 4), Vector3i(3, 4, 2), Vector3i(3, 2, 6), Vector3i(3, 6, 8), Vector3i(3, 8, 9),
	Vector3i(4, 9, 5), Vector3i(2, 4, 11), Vector3i(6, 2, 10), Vector3i(8, 6, 7), Vector3i(9, 8, 1),
]


func _get_icosphere_data(subdivisions: int) -> Dictionary:
	if _ico_cache.has(subdivisions):
		return _ico_cache[subdivisions] as Dictionary
	var iverts: Array[Vector3] = []
	for v in _ICO_VERTS:
		iverts.append(v.normalized())
	var ifaces: Array[Vector3i] = []
	for f in _ICO_FACES:
		ifaces.append(f)

	for _s in range(subdivisions):
		var edge_mid: Dictionary = {}
		var next_faces: Array[Vector3i] = []
		for f in ifaces:
			var ab: int = _ico_midpoint(iverts, edge_mid, f.x, f.y)
			var bc: int = _ico_midpoint(iverts, edge_mid, f.y, f.z)
			var ca: int = _ico_midpoint(iverts, edge_mid, f.z, f.x)
			next_faces.append(Vector3i(f.x, ab, ca))
			next_faces.append(Vector3i(f.y, bc, ab))
			next_faces.append(Vector3i(f.z, ca, bc))
			next_faces.append(Vector3i(ab, bc, ca))
		ifaces = next_faces

	var data := {"verts": iverts, "faces": ifaces}
	_ico_cache[subdivisions] = data
	return data


func _ico_midpoint(iverts: Array[Vector3], edge_mid: Dictionary, i0: int, i1: int) -> int:
	var key := Vector2i(mini(i0, i1), maxi(i0, i1))
	if edge_mid.has(key):
		return int(edge_mid[key])
	var idx: int = iverts.size()
	iverts.append(((iverts[i0] + iverts[i1]) * 0.5).normalized())
	edge_mid[key] = idx
	return idx


func _emit_indexed_smooth_mesh(
	verts: PackedVector3Array,
	norms: PackedVector3Array,
	cols: PackedColorArray,
	pts: Array[Vector3],
	faces: Array[Vector3i],
	center: Vector3,
	vcols: Array[Color]
) -> void:
	var accum: Array[Vector3] = []
	accum.resize(pts.size())
	for i in range(pts.size()):
		accum[i] = Vector3.ZERO

	var oriented_faces: Array[Vector3i] = []
	oriented_faces.resize(faces.size())
	for fi in range(faces.size()):
		var f: Vector3i = faces[fi]
		var pa: Vector3 = pts[f.x]
		var pb: Vector3 = pts[f.y]
		var pc: Vector3 = pts[f.z]
		var fn: Vector3 = (pc - pa).cross(pb - pa)
		var out_hint: Vector3 = ((pa + pb + pc) / 3.0) - center
		if fn.dot(out_hint) < 0.0:
			f = Vector3i(f.x, f.z, f.y)
			fn = -fn
		oriented_faces[fi] = f
		accum[f.x] += fn
		accum[f.y] += fn
		accum[f.z] += fn

	for i in range(accum.size()):
		if accum[i].length_squared() > 1e-12:
			accum[i] = accum[i].normalized()
		else:
			accum[i] = Vector3.UP

	for f in oriented_faces:
		verts.append(pts[f.x])
		verts.append(pts[f.y])
		verts.append(pts[f.z])
		norms.append(accum[f.x])
		norms.append(accum[f.y])
		norms.append(accum[f.z])
		cols.append(vcols[f.x])
		cols.append(vcols[f.y])
		cols.append(vcols[f.z])


func _append_smooth_icosphere(
	verts: PackedVector3Array,
	norms: PackedVector3Array,
	cols: PackedColorArray,
	center: Vector3,
	scale_v: Vector3,
	subdivisions: int,
	col: Color,
	apply_ao: bool
) -> void:
	var data: Dictionary = _get_icosphere_data(subdivisions)
	var unit_verts: Array[Vector3] = data["verts"]
	var faces: Array[Vector3i] = data["faces"]
	var pts: Array[Vector3] = []
	var vcols: Array[Color] = []
	pts.resize(unit_verts.size())
	vcols.resize(unit_verts.size())
	for i in range(unit_verts.size()):
		var u: Vector3 = unit_verts[i]
		pts[i] = u * scale_v + center
		if apply_ao:
			# observer: нейтральное самозатенение нижней полусферы кроны (оттенок сохраняется)
			var ao: float = lerpf(0.80, 1.0, clampf(u.y * 0.5 + 0.5, 0.0, 1.0))
			vcols[i] = Color(col.r * ao, col.g * ao, col.b * ao, col.a)
		else:
			vcols[i] = col
	_emit_indexed_smooth_mesh(verts, norms, cols, pts, faces, center, vcols)


func _hash3(p: Vector3) -> float:
	var d: float = p.x * 127.1 + p.y * 311.7 + p.z * 74.7
	var s: float = sin(d) * 43758.5453123
	return s - floor(s)


func _noise3(p: Vector3) -> float:
	var i := Vector3(floor(p.x), floor(p.y), floor(p.z))
	var f: Vector3 = p - i
	var u: Vector3 = f * f * (Vector3.ONE * 3.0 - 2.0 * f)
	var n000 := _hash3(i + Vector3(0.0, 0.0, 0.0))
	var n100 := _hash3(i + Vector3(1.0, 0.0, 0.0))
	var n010 := _hash3(i + Vector3(0.0, 1.0, 0.0))
	var n110 := _hash3(i + Vector3(1.0, 1.0, 0.0))
	var n001 := _hash3(i + Vector3(0.0, 0.0, 1.0))
	var n101 := _hash3(i + Vector3(1.0, 0.0, 1.0))
	var n011 := _hash3(i + Vector3(0.0, 1.0, 1.0))
	var n111 := _hash3(i + Vector3(1.0, 1.0, 1.0))
	var nx00 := lerpf(n000, n100, u.x)
	var nx10 := lerpf(n010, n110, u.x)
	var nx01 := lerpf(n001, n101, u.x)
	var nx11 := lerpf(n011, n111, u.x)
	var nxy0 := lerpf(nx00, nx10, u.y)
	var nxy1 := lerpf(nx01, nx11, u.y)
	return lerpf(nxy0, nxy1, u.z)


func _append_boulder_icosphere(
	verts: PackedVector3Array,
	norms: PackedVector3Array,
	cols: PackedColorArray,
	scale_v: Vector3,
	cleavage: String,
	col: Color
) -> void:
	# observer: subdivisions=2 (320 треугольников) для плавного силуэта валуна
	var data: Dictionary = _get_icosphere_data(2)
	var unit_verts: Array[Vector3] = data["verts"]
	var faces: Array[Vector3i] = data["faces"]
	var pts: Array[Vector3] = []
	var vcols: Array[Color] = []
	pts.resize(unit_verts.size())
	vcols.resize(unit_verts.size())

	var min_y: float = INF
	for i in range(unit_verts.size()):
		var v: Vector3 = unit_verts[i]
		var disp: float = 1.0
		if cleavage == "granular":
			# Fine multi-octave surface roughness
			var n_macro: float = _noise3(v * 1.8 + Vector3(3.1, 1.7, 5.3)) * 2.0 - 1.0
			var n_fine: float = _noise3(v * 4.5 + Vector3(7.2, 2.9, 4.1)) * 2.0 - 1.0
			var n_micro: float = _noise3(v * 9.0 + Vector3(1.4, 8.6, 2.2)) * 2.0 - 1.0
			disp = 1.0 + 0.08 * n_macro + 0.10 * n_fine + 0.05 * n_micro
		elif cleavage == "tabular":
			v.y = clampf(v.y, -0.58, 0.58)
			var n_strata: float = _noise3(Vector3(v.x * 1.9, v.y * 4.8, v.z * 1.9) + Vector3(2.3, 4.1, 1.2)) * 2.0 - 1.0
			disp = 1.0 + 0.14 * n_strata
		elif cleavage == "cubic":
			v = Vector3(
				signf(v.x) * pow(absf(v.x), 0.78),
				signf(v.y) * pow(absf(v.y), 0.78),
				signf(v.z) * pow(absf(v.z), 0.78)
			)
			var n_block: float = _noise3(v * 2.1 + Vector3(5.5, 3.3, 1.9)) * 2.0 - 1.0
			disp = 1.0 + 0.11 * n_block
		elif cleavage == "prismatic":
			var ang: float = atan2(v.z, v.x)
			var hex: float = 0.90 + 0.10 * cos(ang * 6.0)
			var n_prism: float = _noise3(Vector3(v.x * 2.4, v.y * 1.3, v.z * 2.4) + Vector3(4.0, 6.2, 3.7)) * 2.0 - 1.0
			disp = hex * (1.0 + 0.10 * n_prism)
		else:
			# Conchoidal / default: smooth curved ridge displacement
			var ridge: float = 1.0 - absf(_noise3(v * 2.4 + Vector3(1.9, 5.1, 7.4)) * 2.0 - 1.0)
			disp = 0.88 + 0.24 * ridge

		var p: Vector3 = v * disp * scale_v
		pts[i] = p
		if p.y < min_y:
			min_y = p.y
		# observer: лёгкое AO в углублениях и у основания валуна (оттенок сохраняется)
		var ao: float = clampf(0.84 + 0.16 * clampf(disp, 0.75, 1.2), 0.78, 1.0)
		ao *= lerpf(0.84, 1.0, clampf(unit_verts[i].y * 0.5 + 0.5, 0.0, 1.0))
		vcols[i] = Color(col.r * ao, col.g * ao, col.b * ao, col.a)

	# Seat boulder onto ground plane (slight embed to avoid floating on slopes)
	var offset_y: float = -min_y * 0.92
	var center := Vector3(0.0, offset_y, 0.0)
	for i in range(pts.size()):
		pts[i].y += offset_y

	_emit_indexed_smooth_mesh(verts, norms, cols, pts, faces, center, vcols)
