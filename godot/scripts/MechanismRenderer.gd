class_name MechanismRenderer
extends Node3D

## Constructivist low-poly flat-shaded renderer for physical mechanism records
## produced by `thermobox/mechanisms.py` (producers, minerals, bodies).
##
## Supports bucketed MultiMeshInstance3D batching so 500+ producers and
## minerals render in a handful of draw calls.

static var _shared_material: StandardMaterial3D = null
static var _shadow_mat: StandardMaterial3D = null
static var _shadow_mesh: QuadMesh = null
static var _mesh_cache: Dictionary = {}
const NEUTRAL_NO_DATA_COLOR := Color(0.5, 0.5, 0.5, 1.0) # нет данных (нейтральный серый)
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


func _producer_bucket_key(rec: Dictionary) -> String:
	var pm := _producer_metrics(rec, true)
	var br: int = int(pm["br"])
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
	"""Build flat-shaded low-poly trunk + branches + layered foliage petal/leaf clusters."""
	var pm := _producer_metrics(rec, unit_height)
	var h: float = float(pm["h"])
	var stem_r: float = float(pm["stem_r"])
	var crown_r: float = float(pm["crown_r"])
	var trunk_h: float = 1.0 if unit_height else h
	var br: int = int(pm["br"])

	var verts := PackedVector3Array()
	var norms := PackedVector3Array()
	var cols := PackedColorArray()

	# Stem color from record if provided; otherwise neutral grey (нет данных, multiplied by INSTANCE_COLOR)
	var trunk_col: Color = NEUTRAL_NO_DATA_COLOR # нет данных
	var stem_rgb_v: Variant = rec.get("stem_color_rgb", null)
	if stem_rgb_v is Array and (stem_rgb_v as Array).size() >= 3:
		var srgb: Array = stem_rgb_v as Array
		trunk_col = Color(float(srgb[0]), float(srgb[1]), float(srgb[2]), 1.0)
	var crown_col := Color(1.0, 1.0, 1.0, 1.0)

	if br == 0:
		# Low herb / rosette: central stem + layered leaf-petal fronds
		_append_tapered_cylinder(
			verts, norms, cols,
			Vector3.ZERO,
			Vector3(0.0, trunk_h * 0.72, 0.0),
			stem_r * 1.25,
			stem_r * 0.72,
			6,
			trunk_col
		)
		for fi in range(4):
			var fang: float = float(fi) * (TAU / 4.0) + 0.35
			var fdir := Vector3(cos(fang), 0.42, sin(fang)).normalized()
			var f_pos := Vector3(0.0, trunk_h * 0.46, 0.0) + fdir * (crown_r * 0.42)
			_append_foliage_cluster(verts, norms, cols, f_pos, crown_r * 0.56, fi * 13 + 3, crown_col)
		var apex_pos := Vector3(0.0, trunk_h * 0.78 + crown_r * 0.14, 0.0)
		_append_foliage_cluster(verts, norms, cols, apex_pos, crown_r * 0.78, 71, crown_col)
		return _finalize_array_mesh(verts, norms, cols)

	# Main tapered trunk cylinder (6 sides for crisp low-poly look)
	_append_tapered_cylinder(
		verts, norms, cols,
		Vector3.ZERO,
		Vector3(0.0, trunk_h * 0.82, 0.0),
		stem_r * 1.30,
		stem_r * 0.65,
		6,
		trunk_col
	)

	# Branches + clustered leaf/petal foliage
	for bi in range(br):
		var frac: float = 0.40 + 0.44 * (float(bi) / maxf(1.0, float(br)))
		var ang: float = float(bi) * 2.399963  # golden angle
		var b_start := Vector3(0.0, trunk_h * frac, 0.0)
		var b_len: float = crown_r * (0.65 + 0.25 * (1.0 - frac))
		var b_end := b_start + Vector3(cos(ang) * b_len, b_len * 0.45 + trunk_h * 0.08, sin(ang) * b_len)
		_append_tapered_cylinder(
			verts, norms, cols,
			b_start, b_end,
			stem_r * 0.58, stem_r * 0.28,
			5, trunk_col
		)
		_append_foliage_cluster(
			verts, norms, cols,
			b_end,
			crown_r * 0.68,
			bi * 17 + br,
			crown_col
		)

	# Primary apex canopy cluster
	var apex_pos := Vector3(0.0, trunk_h * 0.84 + crown_r * 0.22, 0.0)
	_append_foliage_cluster(verts, norms, cols, apex_pos, crown_r * 0.92, 101 + br, crown_col)

	return _finalize_array_mesh(verts, norms, cols)


func build_mineral_mesh(rec: Dictionary, unit_size: bool = false) -> ArrayMesh:
	"""Build flat-shaded deformed convex polyhedron matching cleavage habit."""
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
	var center := Vector3(0.0, base_scale.y * 0.65, 0.0)
	var col := Color(1.0, 1.0, 1.0, 1.0)

	# Deterministic facet perturbation based on cleavage habit
	if cl == "prismatic":
		_append_tapered_cylinder(
			verts, norms, cols,
			Vector3.ZERO, Vector3(0.0, base_scale.y * 2.0, 0.0),
			maxf(base_scale.x, base_scale.z),
			maxf(base_scale.x, base_scale.z) * 0.35,
			6, col
		)
	else:
		_append_deformed_icosahedron(verts, norms, cols, center, base_scale, cl, col)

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


func _append_tapered_cylinder(
	verts: PackedVector3Array,
	norms: PackedVector3Array,
	cols: PackedColorArray,
	p0: Vector3,
	p1: Vector3,
	r0: float,
	r1: float,
	sides: int,
	col: Color
) -> void:
	var axis: Vector3 = p1 - p0
	var length: float = axis.length()
	if length < 1e-6:
		return
	var dir: Vector3 = axis / length
	var ref: Vector3 = Vector3.RIGHT if absf(dir.y) > 0.9 else Vector3.UP
	var tangent: Vector3 = dir.cross(ref).normalized()
	var bitangent: Vector3 = dir.cross(tangent).normalized()
	var mid: Vector3 = (p0 + p1) * 0.5

	for i in range(sides):
		var a0: float = (float(i) / float(sides)) * TAU
		var a1: float = (float(i + 1) / float(sides)) * TAU
		var d0: Vector3 = tangent * cos(a0) + bitangent * sin(a0)
		var d1: Vector3 = tangent * cos(a1) + bitangent * sin(a1)
		var b0: Vector3 = p0 + d0 * r0
		var b1: Vector3 = p0 + d1 * r0
		var t0: Vector3 = p1 + d0 * r1
		var t1: Vector3 = p1 + d1 * r1
		var out_dir: Vector3 = (d0 + d1) * 0.5
		_push_flat_tri(verts, norms, cols, b0, t0, t1, out_dir, col)
		_push_flat_tri(verts, norms, cols, b0, t1, b1, out_dir, col)
		# Top cap
		_push_flat_tri(verts, norms, cols, p1, t1, t0, dir, col)
		# Bottom cap
		_push_flat_tri(verts, norms, cols, p0, b0, b1, -dir, col)
	var _unused := mid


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


func _append_foliage_cluster(
	verts: PackedVector3Array,
	norms: PackedVector3Array,
	cols: PackedColorArray,
	center: Vector3,
	radius: float,
	seed_i: int,
	col: Color
) -> void:
	# Cluster of 4 overlapping angled low-poly leaf-petal fronds (6 tris each)
	for fi in range(4):
		var ang: float = float(fi) * 1.570796 + float(seed_i % 7) * 0.45
		var tilt: float = 0.35 + 0.25 * float((fi + seed_i) % 3)
		var offset := Vector3(cos(ang) * radius * 0.34, (float(fi % 2) - 0.3) * radius * 0.24, sin(ang) * radius * 0.34)
		var c_pos: Vector3 = center + offset
		var dir := Vector3(cos(ang), tilt, sin(ang)).normalized()
		var side := dir.cross(Vector3.UP)
		if side.length_squared() < 1e-4:
			side = Vector3.RIGHT
		side = side.normalized()
		var up_n := side.cross(dir).normalized()
		var len_r: float = radius * (0.76 if fi < 3 else 0.90)
		var wid_r: float = radius * 0.56
		var thk_r: float = radius * 0.32

		var tip: Vector3 = c_pos + dir * len_r
		var base: Vector3 = c_pos - dir * (len_r * 0.55)
		var p_l: Vector3 = c_pos - side * wid_r
		var p_r: Vector3 = c_pos + side * wid_r
		var p_u: Vector3 = c_pos + up_n * thk_r
		var p_d: Vector3 = c_pos - up_n * thk_r

		var shade_top: Color = col
		var shade_bot: Color = col.darkened(0.14)
		_push_flat_tri(verts, norms, cols, tip, p_u, p_r, up_n + dir * 0.3, shade_top)
		_push_flat_tri(verts, norms, cols, tip, p_l, p_u, up_n + dir * 0.3, shade_top)
		_push_flat_tri(verts, norms, cols, base, p_r, p_u, up_n - dir * 0.3, shade_top)
		_push_flat_tri(verts, norms, cols, base, p_u, p_l, up_n - dir * 0.3, shade_top)
		_push_flat_tri(verts, norms, cols, tip, p_r, p_d, -up_n, shade_bot)
		_push_flat_tri(verts, norms, cols, tip, p_d, p_l, -up_n, shade_bot)
		_push_flat_tri(verts, norms, cols, base, p_d, p_r, -up_n, shade_bot)
		_push_flat_tri(verts, norms, cols, base, p_l, p_d, -up_n, shade_bot)


func _append_icosahedron(
	verts: PackedVector3Array,
	norms: PackedVector3Array,
	cols: PackedColorArray,
	center: Vector3,
	scale_v: Vector3,
	col: Color
) -> void:
	for f in _ICO_FACES:
		var va: Vector3 = _ICO_VERTS[f.x].normalized() * scale_v + center
		var vb: Vector3 = _ICO_VERTS[f.y].normalized() * scale_v + center
		var vc: Vector3 = _ICO_VERTS[f.z].normalized() * scale_v + center
		var out_dir: Vector3 = ((va + vb + vc) / 3.0) - center
		_push_flat_tri(verts, norms, cols, va, vb, vc, out_dir, col)


func _append_deformed_icosahedron(
	verts: PackedVector3Array,
	norms: PackedVector3Array,
	cols: PackedColorArray,
	center: Vector3,
	scale_v: Vector3,
	cleavage: String,
	col: Color
) -> void:
	var pts: Array[Vector3] = []
	for i in range(_ICO_VERTS.size()):
		var v: Vector3 = _ICO_VERTS[i].normalized()
		if cleavage == "tabular":
			v.y = clampf(v.y, -0.55, 0.55)
		elif cleavage == "cubic":
			v = Vector3(
				signf(v.x) * pow(absf(v.x), 0.7),
				signf(v.y) * pow(absf(v.y), 0.7),
				signf(v.z) * pow(absf(v.z), 0.7)
			)
		elif cleavage == "conchoidal":
			var ripple: float = 1.0 + 0.18 * sin(float(i) * 2.1)
			v *= ripple
		else:
			v *= 0.85 + 0.25 * float((i * 7) % 5) / 4.0
		pts.append(v * scale_v + center)

	for f in _ICO_FACES:
		var va: Vector3 = pts[f.x]
		var vb: Vector3 = pts[f.y]
		var vc: Vector3 = pts[f.z]
		var out_dir: Vector3 = ((va + vb + vc) / 3.0) - center
		_push_flat_tri(verts, norms, cols, va, vb, vc, out_dir, col)
