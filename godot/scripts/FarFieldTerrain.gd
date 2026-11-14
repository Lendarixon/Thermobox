class_name FarFieldTerrain
extends Node3D

const RING_STEPS: Array[float] = [4.0, 16.0, 48.0, 128.0]
const RING_EXTENTS: Array[float] = [160.0, 512.0, 1536.0, 4096.0]

var _field: TerrainField = null
var _ring_meshes: Array[MeshInstance3D] = []
var _ring_anchors: Array[Vector2] = []
var _ring_near_key: Rect2 = Rect2()
var _terrain_mat := StandardMaterial3D.new()

var _water_inst := MeshInstance3D.new()
var _water_mat := StandardMaterial3D.new()
var _water_anchor := Vector2(1e9, 1e9)
var _water_near_key := Rect2()


func _ensure_initialized() -> void:
	if not _ring_meshes.is_empty():
		return
	_terrain_mat.vertex_color_use_as_albedo = true
	_terrain_mat.roughness = 0.88
	_terrain_mat.metallic = 0.0
	_terrain_mat.cull_mode = BaseMaterial3D.CULL_BACK

	_water_mat.albedo_color = Color(0.12, 0.38, 0.58, 0.78)
	_water_mat.roughness = 0.14
	_water_mat.metallic = 0.06
	_water_mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	_water_mat.cull_mode = BaseMaterial3D.CULL_DISABLED

	for i: int in range(RING_STEPS.size()):
		var mi := MeshInstance3D.new()
		mi.name = "FarRing_%d" % i
		mi.material_override = _terrain_mat
		mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		add_child(mi)
		_ring_meshes.append(mi)
		_ring_anchors.append(Vector2(1e9, 1e9))

	_water_inst.name = "FarWaterPlane"
	_water_inst.material_override = _water_mat
	_water_inst.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(_water_inst)


func _ready() -> void:
	_ensure_initialized()


func set_terrain_field(field: TerrainField) -> void:
	_field = field
	for i: int in range(_ring_anchors.size()):
		_ring_anchors[i] = Vector2(1e9, 1e9)
	_water_anchor = Vector2(1e9, 1e9)


func update_around(player_pos_m: Vector3, near_bounds: Rect2) -> void:
	if _field == null:
		return
	_ensure_initialized()

	var prev_outer := near_bounds
	var near_changed: bool = (near_bounds != _ring_near_key)
	_ring_near_key = near_bounds

	for r: int in range(RING_STEPS.size()):
		var step_m: float = RING_STEPS[r]
		var ext_m: float = RING_EXTENTS[r]
		var snap_m: float = step_m * 4.0
		var ax: float = floor(player_pos_m.x / snap_m) * snap_m
		var az: float = floor(player_pos_m.z / snap_m) * snap_m
		var anchor := Vector2(ax, az)
		var outer := Rect2(ax - ext_m, az - ext_m, ext_m * 2.0, ext_m * 2.0)

		var must_rebuild: bool = (anchor != _ring_anchors[r]) or (r == 0 and near_changed) or (r > 0 and anchor != _ring_anchors[r - 1])
		if must_rebuild:
			_ring_anchors[r] = anchor
			_ring_meshes[r].mesh = _build_ring_mesh(outer, prev_outer, step_m, r)
		prev_outer = outer

	# Update far-field water plane with cutout for near-field
	var w_snap: float = 128.0
	var wx: float = floor(player_pos_m.x / w_snap) * w_snap
	var wz: float = floor(player_pos_m.z / w_snap) * w_snap
	var w_anchor := Vector2(wx, wz)
	if w_anchor != _water_anchor or near_bounds != _water_near_key:
		_water_anchor = w_anchor
		_water_near_key = near_bounds
		_water_inst.mesh = _build_far_water_mesh(
			Rect2(wx - 4096.0, wz - 4096.0, 8192.0, 8192.0),
			near_bounds
		)


func _build_ring_mesh(outer: Rect2, hole: Rect2, step_m: float, ring_idx: int) -> ArrayMesh:
	var nx: int = maxi(2, int(round(outer.size.x / step_m)))
	var nz: int = maxi(2, int(round(outer.size.y / step_m)))
	var vw: int = nx + 1
	var vh: int = nz + 1
	var vert_count: int = vw * vh

	var verts := PackedVector3Array()
	verts.resize(vert_count)
	var heights := PackedFloat32Array()
	heights.resize(vert_count)
	var cols := PackedColorArray()
	cols.resize(vert_count)
	var norms := PackedVector3Array()
	norms.resize(vert_count)

	var octaves: int = 4 if ring_idx == 0 else (3 if ring_idx == 1 else 2)
	var x0: float = outer.position.x
	var z0: float = outer.position.y

	for gz: int in range(vh):
		var wz: float = z0 + float(gz) * step_m
		var row_off: int = gz * vw
		for gx: int in range(vw):
			var wx: float = x0 + float(gx) * step_m
			var h_m: float = _field.height_m(wx, wz, octaves)
			var idx: int = row_off + gx
			heights[idx] = h_m
			verts[idx] = Vector3(wx, h_m, wz)

	# Compute smooth normals & field-driven vertex colors
	var inv_2step: float = 1.0 / (2.0 * step_m)
	for gz: int in range(vh):
		var wz: float = z0 + float(gz) * step_m
		var gz_m: int = maxi(0, gz - 1)
		var gz_p: int = mini(vh - 1, gz + 1)
		var row_off: int = gz * vw
		for gx: int in range(vw):
			var wx: float = x0 + float(gx) * step_m
			var gx_m: int = maxi(0, gx - 1)
			var gx_p: int = mini(vw - 1, gx + 1)
			var idx: int = row_off + gx

			var dhdx: float = (heights[row_off + gx_p] - heights[row_off + gx_m]) * inv_2step
			var dhdz: float = (heights[gz_p * vw + gx] - heights[gz_m * vw + gx]) * inv_2step
			var n := Vector3(-dhdx, 1.0, -dhdz).normalized()
			norms[idx] = n
			var slope: float = clampf(1.0 - n.y, 0.0, 1.0)
			cols[idx] = _field.surface_color(wx, wz, slope, heights[idx])

	var indices := PackedInt32Array()
	var hole_x0: float = hole.position.x
	var hole_x1: float = hole.position.x + hole.size.x
	var hole_z0: float = hole.position.y
	var hole_z1: float = hole.position.y + hole.size.y
	var has_hole: bool = hole.size.x > 0.5 and hole.size.y > 0.5

	for gz: int in range(nz):
		var cz: float = z0 + (float(gz) + 0.5) * step_m
		var row0: int = gz * vw
		var row1: int = (gz + 1) * vw
		for gx: int in range(nx):
			var cx: float = x0 + (float(gx) + 0.5) * step_m
			if has_hole and cx > hole_x0 and cx < hole_x1 and cz > hole_z0 and cz < hole_z1:
				continue
			var i00: int = row0 + gx
			var i10: int = row0 + gx + 1
			var i01: int = row1 + gx
			var i11: int = row1 + gx + 1
			indices.append(i00)
			indices.append(i10)
			indices.append(i11)
			indices.append(i00)
			indices.append(i11)
			indices.append(i01)

	var mesh := ArrayMesh.new()
	if indices.is_empty():
		return mesh
	var arr: Array = []
	arr.resize(Mesh.ARRAY_MAX)
	arr[Mesh.ARRAY_VERTEX] = verts
	arr[Mesh.ARRAY_NORMAL] = norms
	arr[Mesh.ARRAY_COLOR] = cols
	arr[Mesh.ARRAY_INDEX] = indices
	mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arr)
	return mesh


func _build_far_water_mesh(outer: Rect2, hole: Rect2) -> ArrayMesh:
	var y_w: float = TerrainField.WATER_SURFACE_M
	var x0: float = outer.position.x
	var x1: float = outer.position.x + outer.size.x
	var z0: float = outer.position.y
	var z1: float = outer.position.y + outer.size.y

	var hx0: float = clampf(hole.position.x, x0, x1)
	var hx1: float = clampf(hole.position.x + hole.size.x, x0, x1)
	var hz0: float = clampf(hole.position.y, z0, z1)
	var hz1: float = clampf(hole.position.y + hole.size.y, z0, z1)

	var verts := PackedVector3Array()
	var norms := PackedVector3Array()
	var indices := PackedInt32Array()

	# 4-strip frame around the near-field hole (no z-fighting with near-field water)
	var rects: Array[Rect2] = [
		Rect2(x0, z0, x1 - x0, hz0 - z0),
		Rect2(x0, hz1, x1 - x0, z1 - hz1),
		Rect2(x0, hz0, hx0 - x0, hz1 - hz0),
		Rect2(hx1, hz0, x1 - hx1, hz1 - hz0),
	]
	for r: Rect2 in rects:
		if r.size.x <= 0.1 or r.size.y <= 0.1:
			continue
		var base: int = verts.size()
		verts.append(Vector3(r.position.x, y_w, r.position.y))
		verts.append(Vector3(r.position.x + r.size.x, y_w, r.position.y))
		verts.append(Vector3(r.position.x + r.size.x, y_w, r.position.y + r.size.y))
		verts.append(Vector3(r.position.x, y_w, r.position.y + r.size.y))
		for _k: int in range(4):
			norms.append(Vector3.UP)
		indices.append(base)
		indices.append(base + 1)
		indices.append(base + 2)
		indices.append(base)
		indices.append(base + 2)
		indices.append(base + 3)

	var mesh := ArrayMesh.new()
	if indices.is_empty():
		return mesh
	var arr: Array = []
	arr.resize(Mesh.ARRAY_MAX)
	arr[Mesh.ARRAY_VERTEX] = verts
	arr[Mesh.ARRAY_NORMAL] = norms
	arr[Mesh.ARRAY_INDEX] = indices
	mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arr)
	return mesh
