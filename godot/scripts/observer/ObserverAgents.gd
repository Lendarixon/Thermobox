class_name ObserverAgents
extends Node3D

## Manages all observed agents with smooth inter-tick interpolation,
## terrain-following walk, <300m MechanismRenderer 3D bodies, and >=300m
## MultiMesh element-colored badges.

const BODY_LOD_DIST_M: float = 220.0
const BADGE_MIN_DIST_M: float = 12.0
const MAX_3D_BODIES: int = 64
const NEUTRAL_BODY_COLOR := Color(0.28, 0.86, 0.78, 1.0)
const MASS_SCALE_MIN: float = 0.72
const MASS_SCALE_MAX: float = 1.38
const MARKER_SCREEN_FRAC: float = 0.0115
const BEACON_HEIGHT_UNITS: float = 1.8

var _ref_mass_kg: float = 1.0

var _field: TerrainField = null
var _relief: ObserverRelief = null
var _mech_renderer: MechanismRenderer = MechanismRenderer.new()
var _element_symbols: Array[String] = []

# id -> Dictionary{id, idx, cell_x, cell_y, prev_xz, target_xz, cur_xz, cur_pos, yaw, data, body_node, color}
var _agents: Dictionary = {}
var _interp_t: float = 1.0
var _interp_duration: float = 2.0

var _badge_mmi: MultiMeshInstance3D = null
var _badge_mm: MultiMesh = null
var _badge_mat: StandardMaterial3D = null

var _selected_id: int = -1
var _hovered_id: int = -1
var _ring_mesh: TorusMesh = null
var _ring_mat: StandardMaterial3D = null


func set_selected_agent(aid: int) -> void:
	_selected_id = aid


func set_hovered_agent(aid: int) -> void:
	_hovered_id = aid


func _ready() -> void:
	_ensure_initialized()


func _ensure_initialized() -> void:
	if _badge_mmi != null and is_instance_valid(_badge_mmi):
		return
	add_child(_mech_renderer)

	_badge_mm = MultiMesh.new()
	_badge_mm.transform_format = MultiMesh.TRANSFORM_3D
	_badge_mm.use_colors = true
	var orb := SphereMesh.new()
	orb.radius = 0.55
	orb.height = 1.1
	orb.radial_segments = 12
	orb.rings = 6
	_badge_mm.mesh = orb
	_badge_mm.instance_count = 0

	_badge_mat = StandardMaterial3D.new()
	_badge_mat.vertex_color_use_as_albedo = true
	_badge_mat.vertex_color_is_srgb = true
	_badge_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	_badge_mat.cull_mode = BaseMaterial3D.CULL_BACK

	_badge_mmi = MultiMeshInstance3D.new()
	_badge_mmi.name = "AgentBadges"
	_badge_mmi.multimesh = _badge_mm
	_badge_mmi.material_override = _badge_mat
	_badge_mmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(_badge_mmi)


func _build_beacon_mesh() -> ArrayMesh:
	# Crisp 6-vertex octahedron beacon
	var top := Vector3(0.0, 1.4, 0.0)
	var bot := Vector3(0.0, -0.4, 0.0)
	var r: float = 0.65
	var ring: Array[Vector3] = [
		Vector3(r, 0.5, 0.0),
		Vector3(0.0, 0.5, r),
		Vector3(-r, 0.5, 0.0),
		Vector3(0.0, 0.5, -r),
	]
	var verts := PackedVector3Array()
	var norms := PackedVector3Array()
	for i: int in range(4):
		var a: Vector3 = ring[i]
		var b: Vector3 = ring[(i + 1) % 4]
		# Top faces (CW from outside)
		var nt: Vector3 = (b - top).cross(a - top).normalized()
		verts.append(top); verts.append(b); verts.append(a)
		norms.append(nt); norms.append(nt); norms.append(nt)
		# Bottom faces
		var nb: Vector3 = (a - bot).cross(b - bot).normalized()
		verts.append(bot); verts.append(a); verts.append(b)
		norms.append(nb); norms.append(nb); norms.append(nb)

	var arr: Array = []
	arr.resize(Mesh.ARRAY_MAX)
	arr[Mesh.ARRAY_VERTEX] = verts
	arr[Mesh.ARRAY_NORMAL] = norms
	var mesh := ArrayMesh.new()
	mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arr)
	return mesh


func configure(field: TerrainField, element_symbols: Array, relief: ObserverRelief = null) -> void:
	_ensure_initialized()
	_field = field
	_relief = relief
	_element_symbols.clear()
	for s: Variant in element_symbols:
		_element_symbols.append(String(s))
	clear_agents()


func clear_agents() -> void:
	for aid: Variant in _agents.keys():
		var rec: Dictionary = _agents[aid]
		var bn: Node3D = rec.get("body_node", null) as Node3D
		if bn != null and is_instance_valid(bn):
			bn.queue_free()
	_agents.clear()
	if _badge_mm != null:
		_badge_mm.instance_count = 0


func _body_color_from_data(ad: Dictionary) -> Color:
	var shape_v: Variant = ad.get("shape", ad.get("body_shape", null))
	if shape_v is Dictionary:
		var sdict: Dictionary = shape_v as Dictionary
		if sdict.has("color_rgb") and sdict["color_rgb"] is Array:
			var ca: Array = sdict["color_rgb"] as Array
			if ca.size() >= 3:
				return Color(float(ca[0]), float(ca[1]), float(ca[2]), 1.0)
	if ad.has("color_rgb") and ad["color_rgb"] is Array:
		var ca2: Array = ad["color_rgb"] as Array
		if ca2.size() >= 3:
			return Color(float(ca2[0]), float(ca2[1]), float(ca2[2]), 1.0)
	return NEUTRAL_BODY_COLOR


func _marker_color_from_data(ad: Dictionary, base_col: Color) -> Color:
	# Modulate marker brightness and saturation by body energy reserve `energy_frac` (0..1).
	var e_frac: float = clampf(float(ad.get("energy_frac", 1.0)), 0.0, 1.0)
	var luma: float = base_col.r * 0.2126 + base_col.g * 0.7152 + base_col.b * 0.0722
	var desat := Color(luma, luma, luma, 1.0)
	var sat_col: Color = desat.lerp(base_col, lerpf(0.35, 1.0, e_frac))
	var val_scale: float = lerpf(0.40, 1.18, sqrt(e_frac))
	return Color(sat_col.r * val_scale, sat_col.g * val_scale, sat_col.b * val_scale, 1.0)


## Physical size scaling from body mass: for roughly uniform tissue density
## rho (~1000 kg/m^3), body volume V = m / rho, so characteristic linear size
## L ~ V^(1/3) ~ m^(1/3). Normalized to REF_MASS_KG and clamped to a narrow
## readable range [MASS_SCALE_MIN, MASS_SCALE_MAX].
func _marker_mass_scale(ad: Dictionary) -> float:
	var m_kg: float = float(ad.get("mass_kg", 0.0))
	if m_kg <= 0.0 or _ref_mass_kg <= 0.0:
		return 1.0
	return clampf(pow(m_kg / _ref_mass_kg, 1.0 / 3.0), MASS_SCALE_MIN, MASS_SCALE_MAX)


func _agent_target_xz(ad: Dictionary) -> Vector2:
	if ad.has("x_m") and ad.has("z_m"):
		return Vector2(float(ad["x_m"]), float(ad["z_m"]))
	if ad.has("wx") and ad.has("wz"):
		return Vector2(float(ad["wx"]), float(ad["wz"]))
	var cx: int = int(ad.get("cx", ad.get("x", 0)))
	var cy: int = int(ad.get("cy", ad.get("y", 0)))
	var aid: int = int(ad.get("id", 0))
	var seed_val: int = _field.world_seed if _field != null else 1
	var jx: float = TerrainField._hash_signed(aid, 17, seed_val) * 180.0
	var jz: float = TerrainField._hash_signed(aid, 53, seed_val) * 180.0
	return Vector2(
		(float(cx) + 0.5) * TerrainField.CELL_SIZE_M + jx,
		(float(cy) + 0.5) * TerrainField.CELL_SIZE_M + jz
	)


func _sample_ground_pos(xz: Vector2) -> Vector3:
	if _relief != null:
		return _relief.sphere_pos(xz.x, xz.y, 4)
	return Vector3(xz.x, TerrainField.WATER_SURFACE_M, xz.y)


func sync_agents(agents_list: Array, tick_duration_s: float, snap: bool = false) -> void:
	_ensure_initialized()
	_interp_duration = clampf(tick_duration_s, 0.08, 3.0)
	_interp_t = 1.0 if snap else 0.0

	var masses: Array[float] = []
	for item_m: Variant in agents_list:
		if item_m is Dictionary:
			var mk: float = float((item_m as Dictionary).get("mass_kg", 0.0))
			if mk > 0.0:
				masses.append(mk)
	if not masses.is_empty():
		masses.sort()
		_ref_mass_kg = masses[masses.size() / 2]

	var seen: Dictionary = {}
	for item: Variant in agents_list:
		if not (item is Dictionary):
			continue
		var ad: Dictionary = item as Dictionary
		var aid: int = int(ad.get("id", -1))
		if aid < 0:
			continue
		seen[aid] = true

		var target_xz: Vector2 = _agent_target_xz(ad)
		var col: Color = _body_color_from_data(ad)

		if _agents.has(aid):
			var rec: Dictionary = _agents[aid]
			var prev_xz: Vector2 = target_xz if snap else (rec["cur_xz"] as Vector2)
			rec["prev_xz"] = prev_xz
			rec["target_xz"] = target_xz
			if snap:
				rec["cur_xz"] = target_xz
				rec["last_xz"] = target_xz
				rec["cur_pos"] = _sample_ground_pos(target_xz)
			var delta_xz: Vector2 = target_xz - prev_xz
			if delta_xz.length_squared() > 0.04:
				var new_yaw: float = atan2(delta_xz.x, delta_xz.y)
				rec["yaw"] = new_yaw
				if snap:
					rec["cur_yaw"] = new_yaw
			rec["data"] = ad
			rec["idx"] = int(ad.get("idx", rec.get("idx", 0)))
			rec["color"] = col
		else:
			var init_pos: Vector3 = _sample_ground_pos(target_xz)
			var init_yaw: float = float(absi(aid * 97) % 628) * 0.01
			_agents[aid] = {
				"id": aid,
				"idx": int(ad.get("idx", 0)),
				"prev_xz": target_xz,
				"target_xz": target_xz,
				"cur_xz": target_xz,
				"last_xz": target_xz,
				"cur_pos": init_pos,
				"yaw": init_yaw,
				"cur_yaw": init_yaw,
				"data": ad,
				"body_node": null,
				"color": col,
			}

	# Remove dead/missing agents
	var to_remove: Array[int] = []
	for aid_v: Variant in _agents.keys():
		var aid: int = int(aid_v)
		if not seen.has(aid):
			to_remove.append(aid)
	for aid: int in to_remove:
		var rec: Dictionary = _agents[aid]
		var bn: Node3D = rec.get("body_node", null) as Node3D
		if bn != null and is_instance_valid(bn):
			bn.queue_free()
		_agents.erase(aid)


func update_visuals(delta: float, cam_pos: Vector3, cam_fov_deg: float = 70.0, env_exposure: float = 1.0) -> void:
	_ensure_initialized()
	if _agents.is_empty():
		_badge_mm.instance_count = 0
		return

	# Keep unshaded marker colors readable across day/night exposure adaptation
	# without washing out tissue hues or energy contrast to pure white.
	var exp_comp: float = clampf(lerpf(1.0, 1.0 / maxf(env_exposure, 1.0), 0.78), 0.22, 1.0)
	_badge_mat.albedo_color = Color(exp_comp, exp_comp, exp_comp, 1.0)

	var tan_half_fov: float = tan(deg_to_rad(clampf(cam_fov_deg, 15.0, 120.0)) * 0.5)
	var base_screen_k: float = (2.0 * tan_half_fov * MARKER_SCREEN_FRAC) / BEACON_HEIGHT_UNITS

	_interp_t = minf(1.0, _interp_t + delta / _interp_duration)
	var badge_items: Array[Dictionary] = []
	var active_3d: int = 0

	for aid_v: Variant in _agents.keys():
		var rec: Dictionary = _agents[aid_v]
		var prev_xz: Vector2 = rec["prev_xz"]
		var target_xz: Vector2 = rec["target_xz"]
		var cur_xz: Vector2 = prev_xz.lerp(target_xz, _interp_t)
		var last_xz: Vector2 = rec.get("last_xz", cur_xz) as Vector2
		var step_dist: float = cur_xz.distance_to(last_xz)
		rec["last_xz"] = cur_xz
		var pos: Vector3 = rec.get("cur_pos", Vector3.ZERO) as Vector3
		if step_dist > 0.05 or pos.length_squared() < 1.0:
			pos = _sample_ground_pos(cur_xz)
		rec["cur_xz"] = cur_xz
		rec["cur_pos"] = pos
		var up_dir: Vector3 = pos.normalized() if pos.length_squared() > 1.0 else Vector3.UP

		var cur_yaw: float = lerp_angle(float(rec.get("cur_yaw", rec["yaw"])), float(rec["yaw"]), clampf(delta * 10.0, 0.0, 1.0))
		rec["cur_yaw"] = cur_yaw

		var dist: float = cam_pos.distance_to(pos)
		var bn: Node3D = rec.get("body_node", null) as Node3D

		if dist < BODY_LOD_DIST_M and active_3d < MAX_3D_BODIES:
			if bn == null or not is_instance_valid(bn):
				bn = _create_agent_body_node(rec)
				add_child(bn)
				rec["body_node"] = bn
			bn.visible = true
			bn.position = pos
			var ref_v: Vector3 = Vector3.FORWARD if absf(up_dir.y) > 0.96 else Vector3.UP
			var east_v: Vector3 = ref_v.cross(up_dir).normalized()
			var north_v: Vector3 = up_dir.cross(east_v).normalized()
			bn.basis = Basis(east_v, up_dir, north_v).rotated(up_dir, cur_yaw)
			_animate_agent_body(rec, bn, delta, step_dist)
			_update_agent_overlays(rec, bn, int(aid_v), dist)
			active_3d += 1
		else:
			if bn != null and is_instance_valid(bn):
				bn.visible = false

		if dist >= BADGE_MIN_DIST_M:
			var ad_b: Dictionary = rec.get("data", {}) as Dictionary
			var head_y: float = float(bn.get_meta("head_top_y", 1.7)) if (bn != null and is_instance_valid(bn)) else 1.7
			badge_items.append({
				"pos": pos,
				"dist": dist,
				"color": _marker_color_from_data(ad_b, rec["color"] as Color),
				"mass_scale": _marker_mass_scale(ad_b),
				"above_body": dist < BODY_LOD_DIST_M,
				"head_y": head_y,
			})

	_badge_mm.instance_count = badge_items.size()
	for i: int in range(badge_items.size()):
		var bi: Dictionary = badge_items[i]
		var d: float = float(bi["dist"])
		var above: bool = bool(bi.get("above_body", false))
		var m_scale: float = float(bi.get("mass_scale", 1.0))
		var s: float = maxf(d * base_screen_k, 0.28 if above else 0.65) * m_scale
		var y_off: float = (float(bi.get("head_y", 1.7)) + 1.45 + s * 0.65) if above else (s * 0.85)
		var base_p: Vector3 = bi["pos"] as Vector3
		var r_up: Vector3 = base_p.normalized() if base_p.length_squared() > 1.0 else Vector3.UP
		var p: Vector3 = base_p + r_up * y_off
		var xform := Transform3D(Basis.from_scale(Vector3(s, s, s)), p)
		_badge_mm.set_instance_transform(i, xform)
		_badge_mm.set_instance_color(i, bi["color"] as Color)


func _create_agent_body_node(rec: Dictionary) -> Node3D:
	var ad: Dictionary = rec["data"]
	var shape: Dictionary = {}
	if ad.has("shape") and ad["shape"] is Dictionary:
		shape = (ad["shape"] as Dictionary).duplicate()
	elif ad.has("body_shape") and ad["body_shape"] is Dictionary:
		shape = (ad["body_shape"] as Dictionary).duplicate()
	else:
		# нет данных (`agents_all` / `body_shape` не переданы мостом) — нейтральный маркер без выдуманной анатомии
		var col: Color = rec["color"] as Color
		shape = {
			"kind": "body",
			"color_rgb": [col.r, col.g, col.b],
		}
	if not shape.has("color_rgb"):
		var c: Color = rec["color"] as Color
		shape["color_rgb"] = [c.r, c.g, c.b]
	var bn: Node3D = _mech_renderer.build_body_node(shape)

	# Selection ring around feet
	if _ring_mesh == null:
		_ring_mesh = TorusMesh.new()
		_ring_mesh.inner_radius = 0.42
		_ring_mesh.outer_radius = 0.56
		_ring_mesh.rings = 16
		_ring_mesh.ring_segments = 6
	if _ring_mat == null:
		_ring_mat = StandardMaterial3D.new()
		_ring_mat.albedo_color = Color(0.25, 0.92, 1.0, 1.0)
		_ring_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
		_ring_mat.cull_mode = BaseMaterial3D.CULL_DISABLED
	var ring_inst := MeshInstance3D.new()
	ring_inst.name = "SelectRing"
	ring_inst.mesh = _ring_mesh
	ring_inst.material_override = _ring_mat
	ring_inst.position = Vector3(0.0, 0.06, 0.0)
	ring_inst.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	ring_inst.visible = false
	bn.add_child(ring_inst)

	# Overhead action/id label with dark readable backdrop
	var head_top_y: float = float(bn.get_meta("head_top_y", 1.7))
	var label_y: float = head_top_y + 0.55

	var bg_mesh := QuadMesh.new()
	bg_mesh.size = Vector2(2.4, 0.54)
	var bg_mat := StandardMaterial3D.new()
	bg_mat.albedo_color = Color(0.05, 0.07, 0.11, 0.78)
	bg_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	bg_mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	bg_mat.billboard_mode = BaseMaterial3D.BILLBOARD_ENABLED
	bg_mat.no_depth_test = true
	bg_mat.render_priority = 2
	var bg_inst := MeshInstance3D.new()
	bg_inst.name = "OverheadBackdrop"
	bg_inst.mesh = bg_mesh
	bg_inst.material_override = bg_mat
	bg_inst.position = Vector3(0.0, label_y, 0.0)
	bg_inst.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	bg_inst.visible = false
	bn.add_child(bg_inst)

	var lbl := Label3D.new()
	lbl.name = "OverheadLabel"
	lbl.position = Vector3(0.0, label_y, 0.0)
	lbl.billboard = BaseMaterial3D.BILLBOARD_ENABLED
	lbl.no_depth_test = true
	lbl.render_priority = 3
	lbl.font_size = 48
	lbl.pixel_size = 0.011
	lbl.outline_size = 10
	lbl.outline_modulate = Color(0.03, 0.04, 0.07, 0.95)
	lbl.modulate = Color(0.96, 0.98, 1.0, 1.0)
	lbl.visible = false
	bn.add_child(lbl)

	return bn


func _animate_agent_body(rec: Dictionary, bn: Node3D, delta: float, step_dist: float = 0.0) -> void:
	var prev_xz: Vector2 = rec["prev_xz"]
	var target_xz: Vector2 = rec["target_xz"]
	var moving: bool = step_dist > 0.002 or (prev_xz.distance_squared_to(target_xz) > 0.25 and _interp_t < 0.98)
	var pivots_v: Variant = bn.get_meta("limb_pivots", [])
	var body_pivot: Node3D = (bn.get_meta("body_pivot") as Node3D) if bn.has_meta("body_pivot") else null
	if not (pivots_v is Array):
		return
	var pivots: Array = pivots_v as Array
	var n_sup: int = int(bn.get_meta("n_supports", 2))

	if moving:
		var limb_l: float = maxf(0.25, float(bn.get_meta("limb_length_m", 0.65)))
		var stride_m: float = maxf(0.35, limb_l * 1.5)
		var d_phase: float = (step_dist / stride_m) * TAU if step_dist > 0.002 else (delta * 8.0)
		var phase: float = float(rec.get("walk_phase", 0.0)) + d_phase
		rec["walk_phase"] = phase
		var amp: float = 0.56
		if n_sup == 2 and pivots.size() >= 4:
			# 0,1 = legs; 2,3 = arms (counter-swing)
			(pivots[0] as Node3D).rotation.x = sin(phase) * amp
			(pivots[1] as Node3D).rotation.x = -sin(phase) * amp
			(pivots[2] as Node3D).rotation.x = -sin(phase) * (amp * 0.65)
			(pivots[3] as Node3D).rotation.x = sin(phase) * (amp * 0.65)
		else:
			for i: int in range(pivots.size()):
				var lp: Node3D = pivots[i] as Node3D
				var sign_p: float = 1.0 if ((i % 2) ^ ((i / 2) % 2)) == 0 else -1.0
				lp.rotation.x = sin(phase) * (amp * 0.85) * sign_p
		if body_pivot != null:
			body_pivot.position.y = absf(sin(phase)) * 0.045
	else:
		var decay: float = clampf(delta * 12.0, 0.0, 1.0)
		for p_v: Variant in pivots:
			var lp: Node3D = p_v as Node3D
			lp.rotation.x = lerpf(lp.rotation.x, 0.0, decay)
		if body_pivot != null:
			body_pivot.position.y = lerpf(body_pivot.position.y, 0.0, decay)


func _update_agent_overlays(rec: Dictionary, bn: Node3D, aid: int, dist: float = 100.0) -> void:
	var is_sel: bool = (aid == _selected_id)
	var is_hov: bool = (aid == _hovered_id)
	var marker_scale: float = clampf(dist / 20.0, 0.85, 2.6)
	var ring: Node3D = bn.get_node_or_null("SelectRing") as Node3D
	if ring != null:
		ring.visible = is_sel
		if is_sel:
			ring.scale = Vector3(marker_scale, 1.0, marker_scale)
	var show_lbl: bool = is_sel or is_hov or dist < 55.0
	var lbl: Label3D = bn.get_node_or_null("OverheadLabel") as Label3D
	var bg: MeshInstance3D = bn.get_node_or_null("OverheadBackdrop") as MeshInstance3D
	if lbl != null:
		lbl.visible = show_lbl
		if show_lbl:
			var ad: Dictionary = rec.get("data", {}) as Dictionary
			var act: String = String(ad.get("act", "idle"))
			var nm: String = String(ad.get("label", ""))
			lbl.text = ("%s · %s" % [nm, act]) if not nm.is_empty() else ("#%d · %s" % [aid, act])
			lbl.pixel_size = 0.011 * marker_scale
			var head_top_y: float = float(bn.get_meta("head_top_y", 1.7))
			var lbl_y: float = head_top_y + 0.45 + 0.35 * marker_scale
			lbl.position.y = lbl_y
			if bg != null and bg.mesh is QuadMesh:
				var qm := bg.mesh as QuadMesh
				qm.size = Vector2(maxf(1.4, float(lbl.text.length()) * 0.25 + 0.4) * marker_scale, 0.58 * marker_scale)
				bg.position.y = lbl_y
				bg.visible = true
		elif bg != null:
			bg.visible = false


func pick_agent_at_screen_pos(cam: Camera3D, screen_pos: Vector2, max_px: float = 28.0) -> int:
	if cam == null:
		return -1
	var best_id: int = -1
	var best_d2: float = max_px * max_px
	for aid_v: Variant in _agents.keys():
		var rec: Dictionary = _agents[aid_v]
		var pos: Vector3 = rec["cur_pos"]
		if cam.is_position_behind(pos):
			continue
		var sp: Vector2 = cam.unproject_position(pos + Vector3(0.0, 1.0, 0.0))
		var d2: float = sp.distance_squared_to(screen_pos)
		if d2 < best_d2:
			best_d2 = d2
			best_id = int(aid_v)
	return best_id


func has_agent(agent_id: int) -> bool:
	return _agents.has(agent_id)


func get_agent_world_pos(agent_id: int) -> Vector3:
	if _agents.has(agent_id):
		return _agents[agent_id]["cur_pos"] as Vector3
	return Vector3.ZERO


func get_agent_data(agent_id: int) -> Dictionary:
	if _agents.has(agent_id):
		return _agents[agent_id] as Dictionary
	return {}


func get_first_agent_id() -> int:
	if _agents.is_empty():
		return -1
	var keys: Array = _agents.keys()
	keys.sort()
	return int(keys[0])


func get_all_agent_records() -> Array[Dictionary]:
	var out: Array[Dictionary] = []
	for aid_v: Variant in _agents.keys():
		out.append(_agents[aid_v] as Dictionary)
	return out


func count() -> int:
	return _agents.size()
