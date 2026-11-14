class_name AssetLibrary
extends RefCounted

## Pure procedural sculpted xenobiological character and mineral debris factory.
## 100% procedural PrimitiveMesh / ArrayMesh / StandardMaterial3D with zero external scenes.

const _VoxelOrganism := preload("res://scripts/VoxelOrganism.gd")
const _NUGGET_VARIANTS: int = 6
static var _nugget_cache: Array[ArrayMesh] = []


static func make_voxel_organism(ag: Dictionary, is_player: bool = false) -> _VoxelOrganism:
	var org: _VoxelOrganism = _VoxelOrganism.new()
	org.build_from_agent(ag, is_player)
	return org


static func make_debris_mesh(col: Color, size_m: float = 0.22) -> MeshInstance3D:
	var mi: MeshInstance3D = MeshInstance3D.new()
	var s: float = maxf(0.02, size_m)
	var variant_idx: int = absi(randi()) % _NUGGET_VARIANTS
	mi.mesh = _get_nugget_mesh(variant_idx)

	var mat: StandardMaterial3D = StandardMaterial3D.new()
	var tint_shift: float = randf_range(0.88, 1.12)
	mat.albedo_color = Color(
		clampf(col.r * tint_shift, 0.0, 1.0),
		clampf(col.g * tint_shift, 0.0, 1.0),
		clampf(col.b * tint_shift, 0.0, 1.0),
		col.a
	)
	mat.roughness = randf_range(0.74, 0.88)
	mat.metallic = randf_range(0.06, 0.18)

	mi.material_override = mat
	mi.scale = Vector3(
		s * randf_range(0.84, 1.18),
		s * randf_range(0.70, 1.04),
		s * randf_range(0.84, 1.18)
	)
	mi.rotation = Vector3(
		randf_range(0.0, TAU),
		randf_range(0.0, TAU),
		randf_range(0.0, TAU)
	)
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_ON
	return mi


static func _get_nugget_mesh(variant_idx: int) -> ArrayMesh:
	if _nugget_cache.is_empty():
		for i: int in range(_NUGGET_VARIANTS):
			_nugget_cache.append(_build_icosphere_nugget(i))
	var idx: int = clampi(variant_idx, 0, _nugget_cache.size() - 1)
	return _nugget_cache[idx]


static func _build_icosphere_nugget(seed_idx: int) -> ArrayMesh:
	var phi: float = (1.0 + sqrt(5.0)) * 0.5
	var base_pts: Array[Vector3] = [
		Vector3(-1.0, phi, 0.0).normalized(),
		Vector3(1.0, phi, 0.0).normalized(),
		Vector3(-1.0, -phi, 0.0).normalized(),
		Vector3(1.0, -phi, 0.0).normalized(),
		Vector3(0.0, -1.0, phi).normalized(),
		Vector3(0.0, 1.0, phi).normalized(),
		Vector3(0.0, -1.0, -phi).normalized(),
		Vector3(0.0, 1.0, -phi).normalized(),
		Vector3(phi, 0.0, -1.0).normalized(),
		Vector3(phi, 0.0, 1.0).normalized(),
		Vector3(-phi, 0.0, -1.0).normalized(),
		Vector3(-phi, 0.0, 1.0).normalized(),
	]

	var base_tris: Array[int] = [
		0, 11, 5, 0, 5, 1, 0, 1, 7, 0, 7, 10, 0, 10, 11,
		1, 5, 9, 5, 11, 4, 11, 10, 2, 10, 7, 6, 7, 1, 8,
		3, 9, 4, 3, 4, 2, 3, 2, 6, 3, 6, 8, 3, 8, 9,
		4, 9, 5, 2, 4, 11, 6, 2, 10, 8, 6, 7, 9, 8, 1,
	]

	# One subdivision -> 42 vertices, 80 crisp geological facets
	var sub_tris: Array[Vector3] = []
	var tri_count: int = base_tris.size() / 3
	for t: int in range(tri_count):
		var a: Vector3 = base_pts[base_tris[t * 3]]
		var b: Vector3 = base_pts[base_tris[t * 3 + 1]]
		var c: Vector3 = base_pts[base_tris[t * 3 + 2]]
		var ab: Vector3 = ((a + b) * 0.5).normalized()
		var bc: Vector3 = ((b + c) * 0.5).normalized()
		var ca: Vector3 = ((c + a) * 0.5).normalized()
		sub_tris.append_array([a, ab, ca])
		sub_tris.append_array([b, bc, ab])
		sub_tris.append_array([c, ca, bc])
		sub_tris.append_array([ab, bc, ca])

	var verts := PackedVector3Array()
	var norms := PackedVector3Array()
	var idx_arr := PackedInt32Array()

	var phase: float = float(seed_idx) * 1.73205
	var sub_count: int = sub_tris.size() / 3
	for t: int in range(sub_count):
		var p0: Vector3 = _sculpt_nugget_vertex(sub_tris[t * 3], phase)
		var p1: Vector3 = _sculpt_nugget_vertex(sub_tris[t * 3 + 1], phase)
		var p2: Vector3 = _sculpt_nugget_vertex(sub_tris[t * 3 + 2], phase)

		# Godot 4 front-face winding is CW from outside: (p2 - p0) x (p1 - p0) points outward
		var centroid: Vector3 = (p0 + p1 + p2) / 3.0
		var n: Vector3 = (p2 - p0).cross(p1 - p0).normalized()
		if n.dot(centroid) < 0.0:
			var tmp: Vector3 = p1
			p1 = p2
			p2 = tmp
			n = -n

		var base_i: int = verts.size()
		verts.append(p0)
		verts.append(p1)
		verts.append(p2)
		norms.append(n)
		norms.append(n)
		norms.append(n)
		idx_arr.append(base_i)
		idx_arr.append(base_i + 1)
		idx_arr.append(base_i + 2)

	var arrays: Array = []
	arrays.resize(Mesh.ARRAY_MAX)
	arrays[Mesh.ARRAY_VERTEX] = verts
	arrays[Mesh.ARRAY_NORMAL] = norms
	arrays[Mesh.ARRAY_INDEX] = idx_arr

	var am := ArrayMesh.new()
	am.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrays)
	return am


static func _sculpt_nugget_vertex(unit_dir: Vector3, phase: float) -> Vector3:
	var w1: float = sin(unit_dir.x * 3.1 + phase) * cos(unit_dir.y * 2.7 - phase * 0.6)
	var w2: float = sin(unit_dir.z * 4.3 + phase * 1.3) * cos(unit_dir.x * 3.7 + unit_dir.y * 2.1)
	var radial: float = 0.48 * (1.0 + 0.17 * w1 + 0.10 * w2)
	return unit_dir * radial
