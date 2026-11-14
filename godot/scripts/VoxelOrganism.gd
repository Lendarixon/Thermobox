class_name VoxelOrganism
extends Node3D

## Procedural sculpted xenobiological exosuit / organism driven directly by
## Thermobox simulation physics (SI mass, CHNOPS elemental ratios, reverse-TRPG
## traits, health, energy_kJ, and active action tags). Zero .glb dependencies.

const _ACTION_ID_NAMES: Dictionary = {
	0: "IDLE",
	1: "MOVE",
	2: "HARVEST",
	3: "REACT",
	4: "OFFER",
	5: "ACCEPT",
	6: "STORE",
	7: "CONSUME",
	8: "INVEST",
	9: "EXPLORE",
	10: "SEIZE",
	11: "IMITATE",
	12: "REST",
	13: "MATE",
	14: "TELL",
}

var creature_height_m: float = 1.65
var base_color: Color = Color(0.35, 0.65, 0.68)

var root_pivot: Node3D = null
var upper_pivot: Node3D = null
var torso: MeshInstance3D = null
var core_glow: MeshInstance3D = null
var backpack_or_organ: MeshInstance3D = null
var head_pivot: Node3D = null
var arm_l_pivot: Node3D = null
var arm_r_pivot: Node3D = null
var leg_l_pivot: Node3D = null
var leg_r_pivot: Node3D = null
var tool_cube: MeshInstance3D = null

var _body_mat: StandardMaterial3D = null
var _chitin_mat: StandardMaterial3D = null
var _trim_mat: StandardMaterial3D = null
var _core_mat: StandardMaterial3D = null
var _eye_mat: StandardMaterial3D = null
var _tool_mat: StandardMaterial3D = null
var _visor_mat: StandardMaterial3D = null
var _canister_glass_mat: StandardMaterial3D = null

var _alive: bool = true
var _health: float = 1.0
var _energy_norm: float = 0.65
var _base_core_energy: float = 1.2
var _base_eye_energy: float = 1.1
var _leg_len: float = 0.66
var _torso_w: float = 0.44
var _mass_scale: float = 1.0
var _initial_action: String = ""


func build_from_agent(ag: Dictionary, is_player: bool = false) -> void:
	_clear_anatomy()

	var derived: Dictionary = _extract_subdict(ag, "derived")
	var has_derived: bool = not derived.is_empty()
	var stat_src: Dictionary = derived if has_derived else ag
	var si: Dictionary = _extract_subdict(stat_src, "si")
	if si.is_empty():
		si = _extract_subdict(ag, "si")
	var trpg: Dictionary = _extract_subdict(stat_src, "trpg")
	if trpg.is_empty():
		trpg = _extract_subdict(ag, "trpg")
	var ratios: Dictionary = _extract_subdict(si, "body_ratios")
	var genes: Array[float] = _extract_genes(ag, derived)

	var aid: int = _get_int(stat_src, "id", _get_int(ag, "id", 0))
	_alive = _get_bool(stat_src, "alive", _get_bool(ag, "alive", true))
	var player_flag: bool = is_player or _get_bool(stat_src, "is_player", _get_bool(ag, "is_player", false))
	_health = clampf(_get_float(stat_src, "health", _get_float(ag, "health", 1.0)), 0.0, 1.0)
	var phi: float = clampf(_get_float(si, "phi", _get_float(ag, "phi", 1.0)), 0.2, 1.2)
	var vitality: float = clampf(_health * minf(1.0, phi), 0.0, 1.0)
	if not _alive:
		vitality = 0.1

	_energy_norm = _compute_energy_norm(ag, stat_src, si, trpg)

	var str_t: float = _read_trait(trpg, ["STR"], genes, 0, _hash01(aid, 11))
	var con_t: float = _read_trait(trpg, ["CON", "END", "VIT"], genes, 1, _hash01(aid, 23))
	var dex_t: float = _read_trait(trpg, ["DEX", "speed"], genes, 2, _hash01(aid, 37))
	var int_t: float = _read_trait(trpg, ["INT", "MEM"], genes, 3, _hash01(aid, 47))
	var wis_t: float = _read_trait(trpg, ["WIS", "PER", "perception"], genes, 4, _hash01(aid, 59))
	var cha_t: float = _read_trait(trpg, ["CHA"], genes, 6, _hash01(aid, 71))

	var age_ticks: float = _get_float(ag, "age", _get_float(si, "age_ticks", 48.0))
	var age_norm: float = clampf(age_ticks / 160.0, 0.0, 1.0)

	var mass_kg: float = _get_float(si, "mass_kg", -1.0)
	if mass_kg <= 0.0:
		mass_kg = _get_float(si, "elemental_mass_kg", -1.0)
	if mass_kg <= 0.0:
		mass_kg = _get_float(ag, "mass_kg", -1.0)
	if mass_kg <= 0.0:
		if player_flag:
			mass_kg = 68.72
		else:
			mass_kg = 68.72 * lerpf(0.62, 1.48, _hash01(aid, 83))

	var mass_ratio: float = maxf(0.15, mass_kg / 68.72)
	_mass_scale = clampf(pow(mass_ratio, 1.0 / 3.0), 0.78, 1.35)
	var ms: float = _mass_scale

	_build_materials(aid, player_flag, vitality, _energy_norm, ratios, str_t, con_t, int_t, cha_t)

	# Structural proportions driven by mass, DEX (limb length), STR (shoulder width), CON (bulk)
	_leg_len = 0.66 * lerpf(0.86, 1.18, dex_t) * ms
	var torso_h: float = 0.58 * lerpf(0.90, 1.12, 0.5 * con_t + 0.5 * str_t) * ms
	_torso_w = 0.43 * lerpf(0.82, 1.28, str_t) * ms
	var torso_d: float = 0.27 * lerpf(0.84, 1.24, con_t) * ms

	root_pivot = Node3D.new()
	root_pivot.name = "root_pivot"
	add_child(root_pivot)

	upper_pivot = Node3D.new()
	upper_pivot.name = "upper_pivot"
	upper_pivot.position = Vector3(0.0, _leg_len, 0.0)
	root_pivot.add_child(upper_pivot)

	# Tapered conical waist & rounded pelvis bridge
	var pelvis_h: float = torso_h * 0.28
	var pelvis_w: float = _torso_w * 0.80
	var pelvis_d: float = torso_d * 0.86
	_add_cylinder(
		upper_pivot,
		pelvis_w * 0.40,
		pelvis_w * 0.46,
		pelvis_h,
		Vector3(0.0, pelvis_h * 0.5 - 0.02 * ms, 0.0),
		_chitin_mat,
		Vector3(1.0, 1.0, pelvis_d / maxf(0.05, pelvis_w * 0.92))
	)
	_add_torus(
		upper_pivot,
		pelvis_w * 0.36,
		pelvis_w * 0.46,
		Vector3(0.0, pelvis_h * 0.88, 0.0),
		_trim_mat,
		Vector3.ZERO,
		Vector3(1.0, 0.85, pelvis_d / maxf(0.05, pelvis_w * 0.90))
	)

	# Sculpted rounded exosuit chest carapace
	var chest_h: float = torso_h * 0.74
	var chest_center_y: float = pelvis_h * 0.88 + chest_h * 0.5
	var chest_top_y: float = pelvis_h * 0.88 + chest_h
	torso = _add_capsule(
		upper_pivot,
		torso_d * 0.52,
		maxf(chest_h, torso_d * 1.08),
		Vector3(0.0, chest_center_y, 0.0),
		_body_mat,
		Vector3(_torso_w / maxf(0.05, torso_d * 1.04), 1.0, 1.0)
	)
	torso.name = "torso"

	# Sculpted collar ring wrapping upper chest
	_add_torus(
		upper_pivot,
		_torso_w * 0.24,
		_torso_w * 0.35,
		Vector3(0.0, chest_top_y - 0.015 * ms, 0.0),
		_chitin_mat,
		Vector3.ZERO,
		Vector3(1.0, 1.2, torso_d / maxf(0.05, _torso_w * 0.72))
	)

	# Articulated rounded shoulder pauldrons driven by STR
	var pauldron_w: float = _torso_w * lerpf(0.20, 0.36, str_t)
	var pauldron_h: float = chest_h * lerpf(0.26, 0.42, str_t)
	var pauldron_d: float = torso_d * 1.06
	var pauldron_y: float = chest_top_y - pauldron_h * 0.34
	var pauldron_x: float = _torso_w * 0.5 + pauldron_w * 0.14
	var pauldron_l: MeshInstance3D = _add_sphere(
		upper_pivot,
		0.5,
		Vector3(pauldron_x, pauldron_y, 0.0),
		_trim_mat,
		Vector3(pauldron_w * 1.15, pauldron_h * 1.12, pauldron_d * 0.96)
	)
	pauldron_l.rotation.z = -0.22
	var pauldron_r: MeshInstance3D = _add_sphere(
		upper_pivot,
		0.5,
		Vector3(-pauldron_x, pauldron_y, 0.0),
		_trim_mat,
		Vector3(pauldron_w * 1.15, pauldron_h * 1.12, pauldron_d * 0.96)
	)
	pauldron_r.rotation.z = 0.22

	# Curved glowing chest bio-cell surrounded by sculpted ribs & collar ring (+Z front)
	var core_y: float = chest_center_y + 0.02 * ms
	var core_z: float = torso_d * 0.49
	var bezel_r: float = minf(_torso_w * 0.22, chest_h * 0.24)
	_add_torus(
		upper_pivot,
		bezel_r * 0.66,
		bezel_r * 1.08,
		Vector3(0.0, core_y, core_z),
		_chitin_mat,
		Vector3(PI * 0.5, 0.0, 0.0)
	)
	core_glow = _add_sphere(
		upper_pivot,
		0.5,
		Vector3(0.0, core_y, core_z + 0.012 * ms),
		_core_mat,
		Vector3(_torso_w * 0.28, chest_h * 0.28, 0.09 * ms),
		GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	)
	core_glow.name = "core_glow"

	# Sculpted lateral rib plates embracing chest core
	for rib_idx: int in range(2):
		var rib_y: float = chest_center_y + (0.045 - float(rib_idx) * 0.075) * ms
		for side_sign: float in [-1.0, 1.0]:
			var rib_mi: MeshInstance3D = _add_capsule(
				upper_pivot,
				0.022 * ms,
				_torso_w * 0.34,
				Vector3(side_sign * _torso_w * 0.29, rib_y, torso_d * 0.36),
				_chitin_mat
			)
			rib_mi.rotation = Vector3(0.28, side_sign * 0.35, side_sign * 1.28)

	# Pressurized chemical canister pack (-Z back) with transparent-look glossy ring collar
	var pack_w: float = _torso_w * lerpf(0.56, 0.78, con_t)
	var pack_h: float = chest_h * lerpf(0.66, 0.90, con_t)
	var pack_d: float = torso_d * lerpf(0.44, 0.74, con_t)
	var pack_r: float = minf(pack_w, pack_d) * 0.46
	var pack_y: float = chest_center_y + 0.02 * ms
	var pack_z: float = -torso_d * 0.48 - pack_r * 0.88

	backpack_or_organ = _add_capsule(
		upper_pivot,
		pack_r,
		maxf(pack_h, pack_r * 2.2),
		Vector3(0.0, pack_y, pack_z),
		_chitin_mat,
		Vector3(pack_w / maxf(0.05, pack_r * 2.0), 1.0, pack_d / maxf(0.05, pack_r * 2.0))
	)
	backpack_or_organ.name = "backpack_or_organ"

	# Inner glowing bio-fluid canister + glossy translucent sleeve + metallic collar rings proud on -Z spine
	var gauge_z: float = pack_z - pack_d * 0.36
	_add_capsule(
		upper_pivot,
		pack_r * 0.44,
		maxf(pack_h * 0.72, pack_r * 1.1),
		Vector3(0.0, pack_y, gauge_z),
		_core_mat,
		Vector3(1.0, 1.0, 0.9),
		GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	)
	_add_cylinder(
		upper_pivot,
		pack_r * 0.62,
		pack_r * 0.62,
		pack_h * 0.58,
		Vector3(0.0, pack_y, gauge_z),
		_canister_glass_mat,
		Vector3.ONE,
		GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	)
	_add_torus(
		upper_pivot,
		pack_r * 0.48,
		pack_r * 0.72,
		Vector3(0.0, pack_y + pack_h * 0.27, gauge_z),
		_trim_mat
	)
	_add_torus(
		upper_pivot,
		pack_r * 0.48,
		pack_r * 0.72,
		Vector3(0.0, pack_y - pack_h * 0.27, gauge_z),
		_trim_mat
	)

	# Head pivot + dome helmet + curved dark-reflective glass visor dome + sensory antennae
	var neck_h: float = 0.06 * ms
	head_pivot = Node3D.new()
	head_pivot.name = "head_pivot"
	head_pivot.position = Vector3(0.0, chest_top_y + 0.02 * ms, 0.0)
	upper_pivot.add_child(head_pivot)

	_add_cylinder(
		head_pivot,
		_torso_w * 0.16,
		_torso_w * 0.20,
		neck_h + 0.04 * ms,
		Vector3(0.0, neck_h * 0.45, 0.0),
		_chitin_mat
	)

	var head_scale_juv: float = lerpf(1.06, 0.96, age_norm)
	var head_w: float = 0.32 * lerpf(0.92, 1.14, int_t * 0.6 + con_t * 0.4) * ms * head_scale_juv
	var head_h: float = 0.31 * lerpf(0.92, 1.15, int_t) * ms * head_scale_juv
	var head_d: float = 0.33 * lerpf(0.92, 1.12, con_t * 0.5 + int_t * 0.5) * ms * head_scale_juv
	var head_base_y: float = neck_h * 0.75
	var head_cy: float = head_base_y + head_h * 0.5
	var head_cz: float = 0.01 * ms

	# Dome helmet shell
	_add_sphere(
		head_pivot,
		0.5,
		Vector3(0.0, head_cy, head_cz),
		_body_mat,
		Vector3(head_w, head_h, head_d)
	)

	# Curved dark-reflective glass visor dome positioned forward inside golden/trim rim
	var visor_rim_mat: StandardMaterial3D = _make_player_accent_mat(vitality) if player_flag else _trim_mat
	var visor_y: float = head_base_y + head_h * 0.52
	var visor_z: float = head_cz + head_d * 0.21
	_add_sphere(
		head_pivot,
		0.5,
		Vector3(0.0, visor_y, visor_z),
		_visor_mat,
		Vector3(head_w * 0.89, head_h * 0.65, head_d * 0.74),
		GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	)
	_add_torus(
		head_pivot,
		head_w * 0.39,
		head_w * 0.46,
		Vector3(0.0, visor_y, head_cz + head_d * 0.25),
		visor_rim_mat,
		Vector3(PI * 0.46, 0.0, 0.0),
		Vector3(1.0, 1.0, head_h * 0.82 / maxf(0.05, head_w))
	)

	# Sensory eye cluster (sleek luminous optics along forward visor arc)
	var eye_r: float = 0.025 * ms
	var eye_z: float = head_cz + head_d * 0.55
	var eye_y: float = head_base_y + head_h * 0.52
	_add_sphere(
		head_pivot,
		eye_r,
		Vector3(head_w * 0.19, eye_y, eye_z),
		_eye_mat,
		Vector3(1.20, 0.80, 0.50),
		GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	)
	_add_sphere(
		head_pivot,
		eye_r,
		Vector3(-head_w * 0.19, eye_y, eye_z),
		_eye_mat,
		Vector3(1.20, 0.80, 0.50),
		GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	)
	if wis_t > 0.56:
		_add_sphere(
			head_pivot,
			eye_r * 0.84,
			Vector3(0.0, head_base_y + head_h * 0.65, eye_z + 0.004 * ms),
			_eye_mat,
			Vector3(1.0, 0.88, 0.50),
			GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		)

	# Sleek rounded sensory antennae stalks driven by WIS/PER & age
	var ant_h: float = lerpf(0.07, 0.24, clampf(wis_t * 0.82 + age_norm * 0.18, 0.0, 1.0)) * ms
	var ant_x: float = head_w * 0.30
	var ant_top_y: float = head_base_y + head_h * 0.88
	var ant_z: float = head_cz - head_d * 0.06
	var ant_l: MeshInstance3D = _add_cylinder(
		head_pivot,
		0.009 * ms,
		0.018 * ms,
		ant_h,
		Vector3(ant_x, ant_top_y + ant_h * 0.45, ant_z),
		_trim_mat
	)
	ant_l.rotation.z = -0.24
	var ant_r: MeshInstance3D = _add_cylinder(
		head_pivot,
		0.009 * ms,
		0.018 * ms,
		ant_h,
		Vector3(-ant_x, ant_top_y + ant_h * 0.45, ant_z),
		_trim_mat
	)
	ant_r.rotation.z = 0.24
	var tip_out: float = sin(0.24) * ant_h * 0.48
	_add_sphere(
		head_pivot,
		0.025 * ms,
		Vector3(ant_x + tip_out, ant_top_y + ant_h * 0.94, ant_z),
		_eye_mat,
		Vector3.ONE,
		GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	)
	_add_sphere(
		head_pivot,
		0.025 * ms,
		Vector3(-ant_x - tip_out, ant_top_y + ant_h * 0.94, ant_z),
		_eye_mat,
		Vector3.ONE,
		GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	)
	if wis_t > 0.68:
		var crest_fin: MeshInstance3D = _add_capsule(
			head_pivot,
			0.022 * ms,
			head_d * 0.66,
			Vector3(0.0, head_base_y + head_h * 1.02, head_cz - head_d * 0.12),
			_trim_mat
		)
		crest_fin.rotation.x = 1.32

	# Player distinguishing golden/amber scarf collar + sculpted crown diadem accent
	if player_flag:
		var player_mat: StandardMaterial3D = _make_player_accent_mat(vitality)
		_add_torus(
			upper_pivot,
			_torso_w * 0.22,
			_torso_w * 0.36,
			Vector3(0.0, chest_top_y + 0.012 * ms, 0.01 * ms),
			player_mat,
			Vector3(0.08, 0.0, 0.0),
			Vector3(1.0, 1.35, torso_d * 1.05 / maxf(0.05, _torso_w * 0.74))
		)
		var front_lapel: MeshInstance3D = _add_capsule(
			upper_pivot,
			0.036 * ms,
			0.17 * ms,
			Vector3(_torso_w * 0.21, chest_top_y - 0.055 * ms, torso_d * 0.49),
			player_mat,
			Vector3(1.25, 1.0, 0.55)
		)
		front_lapel.rotation.z = 0.22
		var tail_strip: MeshInstance3D = _add_cylinder(
			upper_pivot,
			0.038 * ms,
			0.022 * ms,
			0.24 * ms,
			Vector3(-_torso_w * 0.18, chest_top_y - 0.06 * ms, -torso_d * 0.52),
			player_mat,
			Vector3(1.25, 1.0, 0.45)
		)
		tail_strip.rotation = Vector3(0.28, 0.0, -0.14)
		_add_torus(
			head_pivot,
			head_w * 0.30,
			head_w * 0.36,
			Vector3(0.0, head_base_y + head_h * 0.84, head_cz),
			player_mat,
			Vector3(-0.14, 0.0, 0.0),
			Vector3(1.0, 1.0, head_d / maxf(0.05, head_w))
		)
		_add_sphere(
			head_pivot,
			0.026 * ms,
			Vector3(0.0, head_base_y + head_h * 0.86, head_cz + head_d * 0.38),
			player_mat,
			Vector3(1.1, 1.35, 0.65)
		)

	# Articulated sculpted arms + 3-part manipulator hand & emitter tool_cube
	var arm_len: float = 0.50 * lerpf(0.84, 1.20, dex_t) * ms
	var arm_w: float = 0.115 * lerpf(0.84, 1.24, str_t) * ms
	var arm_y: float = chest_top_y - 0.06 * ms
	var arm_x: float = _torso_w * 0.5 + arm_w * 0.64

	arm_l_pivot = Node3D.new()
	arm_l_pivot.name = "arm_l_pivot"
	arm_l_pivot.position = Vector3(arm_x, arm_y, 0.0)
	upper_pivot.add_child(arm_l_pivot)
	_populate_arm_meshes(arm_l_pivot, arm_len, arm_w, ms)

	arm_r_pivot = Node3D.new()
	arm_r_pivot.name = "arm_r_pivot"
	arm_r_pivot.position = Vector3(-arm_x, arm_y, 0.0)
	upper_pivot.add_child(arm_r_pivot)
	_populate_arm_meshes(arm_r_pivot, arm_len, arm_w, ms)

	# Sculpted 3-part emitter nozzle on right manipulator hand (orb core + barrel + focusing coil)
	tool_cube = _add_sphere(
		arm_r_pivot,
		0.054 * ms,
		Vector3(0.0, -arm_len * 0.98, arm_w * 0.95),
		_tool_mat,
		Vector3(1.0, 1.0, 1.15),
		GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	)
	tool_cube.name = "tool_cube"
	var emitter_barrel: MeshInstance3D = _add_cylinder(
		tool_cube,
		0.036 * ms,
		0.022 * ms,
		0.11 * ms,
		Vector3(0.0, 0.0, 0.065 * ms),
		_trim_mat
	)
	emitter_barrel.rotation.x = PI * 0.5
	_add_torus(
		tool_cube,
		0.026 * ms,
		0.044 * ms,
		Vector3(0.0, 0.0, 0.105 * ms),
		_tool_mat,
		Vector3(PI * 0.5, 0.0, 0.0),
		Vector3.ONE,
		GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	)
	tool_cube.visible = false

	# Legs sitting cleanly with boot soles strictly flush at local y = 0.0
	var leg_w: float = 0.135 * lerpf(0.84, 1.22, con_t * 0.5 + str_t * 0.5) * ms
	var hip_x: float = _torso_w * 0.27

	leg_l_pivot = Node3D.new()
	leg_l_pivot.name = "leg_l_pivot"
	leg_l_pivot.position = Vector3(hip_x, _leg_len, 0.0)
	root_pivot.add_child(leg_l_pivot)
	_populate_leg_meshes(leg_l_pivot, _leg_len, leg_w, ms)

	leg_r_pivot = Node3D.new()
	leg_r_pivot.name = "leg_r_pivot"
	leg_r_pivot.position = Vector3(-hip_x, _leg_len, 0.0)
	root_pivot.add_child(leg_r_pivot)
	_populate_leg_meshes(leg_r_pivot, _leg_len, leg_w, ms)

	creature_height_m = _leg_len + chest_top_y + head_base_y + head_h
	_initial_action = _resolve_action_tag(ag, stat_src)
	set_walk_phase(0.0, 0.0, _initial_action)


func set_walk_phase(phase: float, speed_norm: float, acting_tag: String = "") -> void:
	if root_pivot == null or upper_pivot == null:
		return

	if not _alive:
		root_pivot.position = Vector3(0.0, _torso_w * 0.34, 0.0)
		root_pivot.rotation = Vector3(0.0, 0.0, PI * 0.47)
		upper_pivot.position = Vector3(0.0, _leg_len, 0.0)
		upper_pivot.rotation = Vector3.ZERO
		if head_pivot != null:
			head_pivot.rotation = Vector3(0.18, 0.0, 0.0)
		if arm_l_pivot != null:
			arm_l_pivot.rotation = Vector3(0.15, 0.0, 0.22)
		if arm_r_pivot != null:
			arm_r_pivot.rotation = Vector3(-0.12, 0.0, -0.18)
		if leg_l_pivot != null:
			leg_l_pivot.rotation = Vector3(0.08, 0.0, 0.06)
		if leg_r_pivot != null:
			leg_r_pivot.rotation = Vector3(-0.08, 0.0, -0.06)
		if tool_cube != null:
			tool_cube.visible = false
		if _core_mat != null:
			_core_mat.emission_energy_multiplier = 0.05
		if _eye_mat != null:
			_eye_mat.emission_energy_multiplier = 0.05
		if _tool_mat != null:
			_tool_mat.emission_energy_multiplier = 0.05
		return

	var spd: float = clampf(speed_norm, 0.0, 1.0)
	var hurt: float = 1.0 - clampf(_health, 0.0, 1.0)
	var leg_swing: float = sin(phase) * 0.62 * spd
	var arm_swing: float = sin(phase) * 0.55 * spd
	var stride_bob: float = absf(sin(phase)) * 0.038 * spd
	var idle_breath: float = sin(phase * 0.5) * 0.015
	var lean_fwd: float = 0.11 * spd + hurt * 0.30
	var crouch_offset: float = -hurt * 0.08 * _leg_len
	var yaw_twist: float = sin(phase) * 0.08 * spd

	root_pivot.rotation = Vector3.ZERO
	root_pivot.position = Vector3(0.0, stride_bob, 0.0)
	upper_pivot.position = Vector3(0.0, _leg_len + crouch_offset, 0.0)
	upper_pivot.rotation = Vector3(lean_fwd + idle_breath * 0.5, yaw_twist, 0.0)

	if leg_l_pivot != null:
		leg_l_pivot.rotation = Vector3(-leg_swing, 0.0, 0.0)
	if leg_r_pivot != null:
		leg_r_pivot.rotation = Vector3(leg_swing, 0.0, 0.0)

	var arm_l_rot: Vector3 = Vector3(arm_swing - hurt * 0.18, 0.0, 0.06 + hurt * 0.12)
	var arm_r_rot: Vector3 = Vector3(-arm_swing - hurt * 0.18, 0.0, -0.06 - hurt * 0.12)
	var head_rot: Vector3 = Vector3(-lean_fwd * 0.45 + hurt * 0.22 + idle_breath, -yaw_twist * 0.6, 0.0)

	var tag_u: String = acting_tag.to_upper()
	var show_tool: bool = false
	var pulse_boost: float = 0.0

	if tag_u.contains("HARVEST"):
		var chop: float = sin(phase * 2.2)
		arm_r_rot = Vector3(-1.25 + chop * 0.65, 0.0, -0.18)
		arm_l_rot = Vector3(-0.65 - chop * 0.20, 0.0, 0.14)
		upper_pivot.rotation.x += 0.18 + maxf(0.0, -chop) * 0.12
		upper_pivot.rotation.y += -0.16 + chop * 0.14
		show_tool = true
		pulse_boost = 0.65 + 0.55 * absf(chop)
	elif tag_u.contains("STORE"):
		var place_w: float = sin(phase * 1.4) * 0.18
		arm_l_rot = Vector3(-1.05 + place_w, 0.0, -0.16)
		arm_r_rot = Vector3(-1.05 + place_w, 0.0, 0.16)
		upper_pivot.rotation.x += 0.14
		show_tool = true
		pulse_boost = 0.45 + 0.35 * absf(sin(phase * 1.4))
	elif tag_u.contains("REACT"):
		var stir_a: float = sin(phase * 2.4)
		var stir_b: float = cos(phase * 2.4)
		arm_l_rot = Vector3(-1.15 + stir_a * 0.26, 0.0, -0.14 + stir_b * 0.16)
		arm_r_rot = Vector3(-1.15 - stir_a * 0.26, 0.0, 0.14 + stir_b * 0.16)
		head_rot.x += 0.16
		show_tool = true
		pulse_boost = 1.15 + 0.75 * (0.5 + 0.5 * sin(phase * 3.0))
	elif tag_u.contains("EAT") or tag_u.contains("CONSUME"):
		var chew: float = sin(phase * 2.6)
		arm_r_rot = Vector3(-1.55 + chew * 0.22, 0.0, 0.26)
		arm_l_rot = Vector3(-0.72, 0.0, 0.08)
		head_rot.x += 0.16 + chew * 0.08
		pulse_boost = 0.70 + 0.40 * absf(chew)
	elif tag_u.contains("DEFEND") or tag_u.contains("SEIZE"):
		root_pivot.position.y += _leg_len * (1.0 - cos(0.24)) + 0.015
		upper_pivot.position.y -= 0.07 * _leg_len
		upper_pivot.rotation.x += 0.16
		if leg_l_pivot != null:
			leg_l_pivot.rotation.x = -0.24
		if leg_r_pivot != null:
			leg_r_pivot.rotation.x = 0.22
		arm_l_rot = Vector3(-1.24, 0.0, -0.28)
		arm_r_rot = Vector3(-1.12, 0.0, 0.24)
		pulse_boost = 0.85 + 0.35 * absf(sin(phase * 2.0))

	if arm_l_pivot != null:
		arm_l_pivot.rotation = arm_l_rot
	if arm_r_pivot != null:
		arm_r_pivot.rotation = arm_r_rot
	if head_pivot != null:
		head_pivot.rotation = head_rot
	if tool_cube != null:
		tool_cube.visible = show_tool

	if _core_mat != null:
		var pulse: float = 0.22 * (0.5 + 0.5 * sin(phase * 1.8)) * _energy_norm
		_core_mat.emission_energy_multiplier = _base_core_energy + pulse + pulse_boost
	if _eye_mat != null:
		_eye_mat.emission_energy_multiplier = _base_eye_energy + pulse_boost * 0.45
	if _tool_mat != null:
		if show_tool:
			_tool_mat.emission_energy_multiplier = 1.25 + pulse_boost * 1.10
		else:
			_tool_mat.emission_energy_multiplier = 0.65


func _clear_anatomy() -> void:
	for child: Node in get_children():
		remove_child(child)
		child.queue_free()
	root_pivot = null
	upper_pivot = null
	torso = null
	core_glow = null
	backpack_or_organ = null
	head_pivot = null
	arm_l_pivot = null
	arm_r_pivot = null
	leg_l_pivot = null
	leg_r_pivot = null
	tool_cube = null


func _populate_arm_meshes(arm_pivot: Node3D, arm_len: float, arm_w: float, ms: float) -> void:
	var upper_h: float = arm_len * 0.46
	var lower_h: float = arm_len * 0.44
	var hand_h: float = arm_len * 0.14

	# Shoulder ball joint
	_add_sphere(arm_pivot, arm_w * 0.56, Vector3.ZERO, _chitin_mat)

	# Upper arm capsule
	_add_capsule(
		arm_pivot,
		arm_w * 0.48,
		maxf(upper_h, arm_w * 1.02),
		Vector3(0.0, -upper_h * 0.5, 0.0),
		_body_mat
	)

	# Elbow ball joint
	_add_sphere(arm_pivot, arm_w * 0.48, Vector3(0.0, -upper_h * 0.96, 0.005 * ms), _trim_mat)

	# Tapered rounded forearm + wrist cuff ring
	_add_cylinder(
		arm_pivot,
		arm_w * 0.46,
		arm_w * 0.35,
		lower_h,
		Vector3(0.0, -upper_h * 0.94 - lower_h * 0.5, 0.01 * ms),
		_chitin_mat
	)
	_add_torus(
		arm_pivot,
		arm_w * 0.28,
		arm_w * 0.42,
		Vector3(0.0, -arm_len + hand_h * 0.95, 0.016 * ms),
		_trim_mat
	)

	# Sculpted 3-part manipulator hand (palm orb + dual pincer digits)
	var hand_y: float = -arm_len + hand_h * 0.45
	var hand_z: float = 0.02 * ms
	_add_sphere(
		arm_pivot,
		arm_w * 0.40,
		Vector3(0.0, hand_y, hand_z),
		_trim_mat,
		Vector3(0.95, 0.88, 1.18)
	)
	var digit_l: MeshInstance3D = _add_capsule(
		arm_pivot,
		arm_w * 0.16,
		hand_h * 1.05,
		Vector3(arm_w * 0.26, hand_y - hand_h * 0.28, hand_z + arm_w * 0.28),
		_chitin_mat
	)
	digit_l.rotation = Vector3(-0.32, 0.0, -0.18)
	var digit_r: MeshInstance3D = _add_capsule(
		arm_pivot,
		arm_w * 0.16,
		hand_h * 1.05,
		Vector3(-arm_w * 0.26, hand_y - hand_h * 0.28, hand_z + arm_w * 0.28),
		_chitin_mat
	)
	digit_r.rotation = Vector3(-0.32, 0.0, 0.18)


func _populate_leg_meshes(leg_pivot: Node3D, leg_len: float, leg_w: float, ms: float) -> void:
	var thigh_h: float = leg_len * 0.48
	var shin_h: float = leg_len * 0.42
	var foot_h: float = leg_len * 0.14

	# Hip joint sphere
	_add_sphere(leg_pivot, leg_w * 0.56, Vector3.ZERO, _chitin_mat)

	# Tapered sculpted thigh
	_add_cylinder(
		leg_pivot,
		leg_w * 0.54,
		leg_w * 0.42,
		thigh_h,
		Vector3(0.0, -thigh_h * 0.5, 0.0),
		_body_mat
	)

	# Knee joint sphere + curved armored kneecap
	_add_sphere(
		leg_pivot,
		leg_w * 0.48,
		Vector3(0.0, -thigh_h, 0.01 * ms),
		_trim_mat,
		Vector3(1.02, 0.96, 1.12)
	)

	# Tapered shin + ankle joint ball
	_add_cylinder(
		leg_pivot,
		leg_w * 0.43,
		leg_w * 0.34,
		shin_h,
		Vector3(0.0, -leg_len + foot_h * 0.85 + shin_h * 0.5, -0.01 * ms),
		_chitin_mat
	)
	_add_sphere(
		leg_pivot,
		leg_w * 0.38,
		Vector3(0.0, -leg_len + foot_h * 0.88, 0.0),
		_trim_mat
	)

	# Boot upper capsule + flat sole cylinder resting strictly flush at local y = 0.0 (-leg_len)
	var sole_h: float = foot_h * 0.46
	var boot_sole: MeshInstance3D = _add_cylinder(
		leg_pivot,
		leg_w * 0.54,
		leg_w * 0.58,
		sole_h,
		Vector3(0.0, -leg_len + sole_h * 0.5, leg_w * 0.22),
		_chitin_mat,
		Vector3(1.0, 1.0, 1.38)
	)
	boot_sole.name = "boot_sole"
	var boot_upper: MeshInstance3D = _add_capsule(
		leg_pivot,
		foot_h * 0.44,
		maxf(leg_w * 1.46, foot_h * 0.95),
		Vector3(0.0, -leg_len + foot_h * 0.54, leg_w * 0.22),
		_chitin_mat,
		Vector3(leg_w * 1.06 / maxf(0.05, foot_h * 0.88), 1.0, 1.0)
	)
	boot_upper.rotation.x = PI * 0.5


func _add_capsule(
	parent: Node3D,
	rad: float,
	h: float,
	part_pos: Vector3,
	mat: Material,
	part_scale: Vector3 = Vector3.ONE,
	shadow_mode: GeometryInstance3D.ShadowCastingSetting = GeometryInstance3D.SHADOW_CASTING_SETTING_ON
) -> MeshInstance3D:
	var mi: MeshInstance3D = MeshInstance3D.new()
	var cm: CapsuleMesh = CapsuleMesh.new()
	var safe_r: float = maxf(0.005, rad)
	cm.radius = safe_r
	cm.height = maxf(h, safe_r * 2.02)
	cm.radial_segments = 16
	cm.rings = 6
	mi.mesh = cm
	mi.material_override = mat
	mi.position = part_pos
	mi.scale = part_scale
	mi.cast_shadow = shadow_mode
	parent.add_child(mi)
	return mi


func _add_sphere(
	parent: Node3D,
	rad: float,
	part_pos: Vector3,
	mat: Material,
	part_scale: Vector3 = Vector3.ONE,
	shadow_mode: GeometryInstance3D.ShadowCastingSetting = GeometryInstance3D.SHADOW_CASTING_SETTING_ON
) -> MeshInstance3D:
	var mi: MeshInstance3D = MeshInstance3D.new()
	var sm: SphereMesh = SphereMesh.new()
	var safe_r: float = maxf(0.005, rad)
	sm.radius = safe_r
	sm.height = safe_r * 2.0
	sm.radial_segments = 18
	sm.rings = 10
	mi.mesh = sm
	mi.material_override = mat
	mi.position = part_pos
	mi.scale = part_scale
	mi.cast_shadow = shadow_mode
	parent.add_child(mi)
	return mi


func _add_cylinder(
	parent: Node3D,
	top_r: float,
	bot_r: float,
	h: float,
	part_pos: Vector3,
	mat: Material,
	part_scale: Vector3 = Vector3.ONE,
	shadow_mode: GeometryInstance3D.ShadowCastingSetting = GeometryInstance3D.SHADOW_CASTING_SETTING_ON
) -> MeshInstance3D:
	var mi: MeshInstance3D = MeshInstance3D.new()
	var cym: CylinderMesh = CylinderMesh.new()
	cym.top_radius = maxf(0.004, top_r)
	cym.bottom_radius = maxf(0.004, bot_r)
	cym.height = maxf(0.008, h)
	cym.radial_segments = 18
	cym.rings = 2
	mi.mesh = cym
	mi.material_override = mat
	mi.position = part_pos
	mi.scale = part_scale
	mi.cast_shadow = shadow_mode
	parent.add_child(mi)
	return mi


func _add_torus(
	parent: Node3D,
	inner_r: float,
	outer_r: float,
	part_pos: Vector3,
	mat: Material,
	part_rot: Vector3 = Vector3.ZERO,
	part_scale: Vector3 = Vector3.ONE,
	shadow_mode: GeometryInstance3D.ShadowCastingSetting = GeometryInstance3D.SHADOW_CASTING_SETTING_ON
) -> MeshInstance3D:
	var mi: MeshInstance3D = MeshInstance3D.new()
	var tm: TorusMesh = TorusMesh.new()
	var safe_in: float = maxf(0.004, inner_r)
	var safe_out: float = maxf(safe_in + 0.005, outer_r)
	tm.inner_radius = safe_in
	tm.outer_radius = safe_out
	tm.rings = 18
	tm.ring_segments = 10
	mi.mesh = tm
	mi.material_override = mat
	mi.position = part_pos
	mi.rotation = part_rot
	mi.scale = part_scale
	mi.cast_shadow = shadow_mode
	parent.add_child(mi)
	return mi


func _build_materials(
	aid: int,
	player_flag: bool,
	vitality: float,
	energy_norm: float,
	ratios: Dictionary,
	str_t: float,
	con_t: float,
	int_t: float,
	cha_t: float
) -> void:
	var c_rat: float = clampf(_get_float(ratios, "C", 1.0), 0.1, 2.5)
	var h_rat: float = clampf(_get_float(ratios, "H", 1.0), 0.1, 2.5)
	var n_rat: float = clampf(_get_float(ratios, "N", 1.0), 0.1, 2.5)
	var o_rat: float = clampf(_get_float(ratios, "O", 1.0), 0.1, 2.5)
	var p_rat: float = clampf(_get_float(ratios, "P", 1.0), 0.1, 2.5)
	var s_rat: float = clampf(_get_float(ratios, "S", 1.0), 0.1, 2.5)

	var shell_col: Color
	if player_flag:
		shell_col = Color.from_hsv(0.54, 0.50, 0.62)
	else:
		var hue_seed: float = fposmod(float(aid) * 0.61803398875 + int_t * 0.13 + str_t * 0.07, 1.0)
		var sat_seed: float = lerpf(0.34, 0.60, cha_t)
		var val_seed: float = lerpf(0.46, 0.70, 0.5 + 0.3 * con_t)
		shell_col = Color.from_hsv(hue_seed, sat_seed, val_seed)

	# Blend CHNOPS elemental signature into shell & trim colors
	var w_c: float = maxf(0.05, c_rat)
	var w_h: float = maxf(0.05, h_rat)
	var w_n: float = maxf(0.05, n_rat)
	var w_o: float = maxf(0.05, o_rat)
	var w_p: float = maxf(0.05, p_rat)
	var w_s: float = maxf(0.05, s_rat)
	var w_sum: float = w_c + w_h + w_n + w_o + w_p + w_s

	var col_c: Color = Color(0.20, 0.23, 0.28)
	var col_h: Color = Color(0.32, 0.74, 0.88)
	var col_n: Color = Color(0.22, 0.72, 0.54)
	var col_o: Color = Color(0.84, 0.38, 0.32)
	var col_p: Color = Color(0.76, 0.46, 0.92)
	var col_s: Color = Color(0.86, 0.70, 0.24)

	var chnops_mix: Color = (
		col_c * w_c
		+ col_h * w_h
		+ col_n * w_n
		+ col_o * w_o
		+ col_p * w_p
		+ col_s * w_s
	) / w_sum

	var chnops_weight: float = 0.28 if ratios.is_empty() else 0.52
	shell_col = shell_col.lerp(chnops_mix, chnops_weight)

	var ash: Color = Color(0.36, 0.38, 0.41)
	shell_col = ash.lerp(shell_col, lerpf(0.32, 1.0, vitality))
	base_color = shell_col

	var chitin_col: Color = shell_col.darkened(0.38).lerp(col_c, 0.32)
	var trim_tint: Color = (col_s * w_s + col_n * w_n + col_o * w_o) / (w_s + w_n + w_o)
	var trim_col: Color = shell_col.lightened(0.22).lerp(trim_tint, 0.42)
	trim_col = ash.lerp(trim_col, lerpf(0.38, 1.0, vitality))

	var core_tint: Color = (col_p * w_p + col_h * w_h + col_o * w_o * 0.6) / (w_p + w_h + w_o * 0.6)
	if player_flag:
		core_tint = core_tint.lerp(Color(0.35, 0.92, 1.0), 0.55)
	var core_col: Color = Color(0.45, 0.35, 0.25).lerp(core_tint, lerpf(0.35, 1.0, energy_norm))
	core_col = ash.lerp(core_col, lerpf(0.25, 1.0, vitality))

	var eye_col: Color = Color(0.98, 0.80, 0.30) if player_flag else core_tint.lightened(0.25)
	eye_col = ash.lerp(eye_col, lerpf(0.25, 1.0, vitality))

	_base_core_energy = lerpf(0.25, 2.35, energy_norm) * lerpf(0.3, 1.0, vitality)
	_base_eye_energy = lerpf(0.45, 1.75, energy_norm) * lerpf(0.25, 1.0, vitality)

	_body_mat = StandardMaterial3D.new()
	_body_mat.albedo_color = shell_col
	_body_mat.roughness = 0.46
	_body_mat.metallic = 0.14

	_chitin_mat = StandardMaterial3D.new()
	_chitin_mat.albedo_color = chitin_col
	_chitin_mat.roughness = 0.58
	_chitin_mat.metallic = 0.22

	_trim_mat = StandardMaterial3D.new()
	_trim_mat.albedo_color = trim_col
	_trim_mat.roughness = 0.36
	_trim_mat.metallic = 0.32

	_core_mat = StandardMaterial3D.new()
	_core_mat.albedo_color = core_col
	_core_mat.roughness = 0.18
	_core_mat.emission_enabled = true
	_core_mat.emission = core_col
	_core_mat.emission_energy_multiplier = _base_core_energy

	_eye_mat = StandardMaterial3D.new()
	_eye_mat.albedo_color = eye_col
	_eye_mat.roughness = 0.14
	_eye_mat.emission_enabled = true
	_eye_mat.emission = eye_col
	_eye_mat.emission_energy_multiplier = _base_eye_energy

	_tool_mat = StandardMaterial3D.new()
	_tool_mat.albedo_color = Color(0.94, 0.74, 0.26).lerp(core_col, 0.4)
	_tool_mat.roughness = 0.24
	_tool_mat.metallic = 0.34
	_tool_mat.emission_enabled = true
	_tool_mat.emission = _tool_mat.albedo_color
	_tool_mat.emission_energy_multiplier = 0.85

	_visor_mat = StandardMaterial3D.new()
	_visor_mat.albedo_color = Color(0.04, 0.08, 0.14)
	_visor_mat.roughness = 0.04
	_visor_mat.metallic = 0.82
	_visor_mat.emission_enabled = true
	_visor_mat.emission = Color(0.04, 0.10, 0.18).lerp(eye_col, 0.14)
	_visor_mat.emission_energy_multiplier = 0.24 * vitality

	_canister_glass_mat = StandardMaterial3D.new()
	_canister_glass_mat.albedo_color = Color(0.76, 0.90, 0.96, 0.36)
	_canister_glass_mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	_canister_glass_mat.roughness = 0.08
	_canister_glass_mat.metallic = 0.25


func _make_player_accent_mat(vitality: float) -> StandardMaterial3D:
	var gold: Color = Color(0.95, 0.74, 0.22)
	var ash: Color = Color(0.50, 0.46, 0.36)
	var col: Color = ash.lerp(gold, lerpf(0.45, 1.0, vitality))
	var mat: StandardMaterial3D = StandardMaterial3D.new()
	mat.albedo_color = col
	mat.roughness = 0.32
	mat.metallic = 0.44
	mat.emission_enabled = true
	mat.emission = col
	mat.emission_energy_multiplier = 0.24 * vitality
	return mat


static func _extract_subdict(src: Dictionary, key: String) -> Dictionary:
	if not src.has(key):
		return {}
	var raw: Variant = src[key]
	if raw is Dictionary:
		return raw as Dictionary
	return {}


static func _extract_genes(ag: Dictionary, derived: Dictionary) -> Array[float]:
	var out: Array[float] = []
	var raw: Variant = ag.get("genes", null)
	if raw == null:
		raw = derived.get("genes", null)
	if not (raw is Array):
		return out
	var arr: Array = raw as Array
	for item: Variant in arr:
		if item is float or item is int:
			var f: float = float(item)
			if f > 1.5:
				f = f / 255.0
			out.append(clampf(f, 0.0, 1.0))
	return out


static func _read_trait(
	trpg: Dictionary,
	keys: Array[String],
	genes: Array[float],
	gene_idx: int,
	fallback: float
) -> float:
	for k: String in keys:
		if not trpg.has(k):
			continue
		var entry: Variant = trpg[k]
		if entry is Dictionary:
			var ed: Dictionary = entry as Dictionary
			if ed.has("score") and ed["score"] != null:
				var sc: float = _get_float(ed, "score", 64.0)
				var scale_v: float = maxf(1.0, _get_float(ed, "scale", 128.0))
				return clampf(sc / scale_v, 0.0, 1.0)
			if ed.has("raw") and ed["raw"] != null:
				return clampf(_get_float(ed, "raw", 0.5), 0.0, 1.0)
		elif entry is int or entry is float:
			var num: float = float(entry)
			if k == "speed":
				if num <= 1.0:
					return clampf(num, 0.0, 1.0)
				return clampf(num / 2.5, 0.0, 1.0)
			if num <= 1.0:
				return clampf(num, 0.0, 1.0)
			return clampf(num / 128.0, 0.0, 1.0)
	if gene_idx >= 0 and gene_idx < genes.size():
		return genes[gene_idx]
	return clampf(fallback, 0.0, 1.0)


static func _compute_energy_norm(ag: Dictionary, stat_src: Dictionary, si: Dictionary, trpg: Dictionary) -> float:
	var e_kj: float = _get_float(si, "energy_kJ", -1.0)
	var cap_kj: float = _get_float(si, "energy_cap_kJ", -1.0)
	if e_kj >= 0.0 and cap_kj > 0.0:
		return clampf(e_kj / cap_kj, 0.0, 1.0)
	if trpg.has("STA"):
		return _read_trait(trpg, ["STA"], [], -1, 0.65)
	if e_kj >= 0.0:
		return clampf(e_kj / 4500.0, 0.05, 1.0)
	var e_raw: float = _get_float(si, "energy_engine", _get_float(stat_src, "energy", _get_float(ag, "energy", -1.0)))
	if e_raw >= 0.0:
		return clampf(e_raw / 150.0, 0.05, 1.0)
	return 0.65


static func _resolve_action_tag(ag: Dictionary, stat_src: Dictionary) -> String:
	var name_str: String = _get_str(stat_src, "last_action_name", _get_str(ag, "last_action_name", ""))
	if not name_str.is_empty() and name_str != "unknown":
		return name_str.to_upper()
	var raw_act: Variant = stat_src.get("last_action", ag.get("last_action", null))
	if raw_act is String:
		return (raw_act as String).to_upper()
	if raw_act is int or raw_act is float:
		var aid_code: int = int(raw_act)
		if _ACTION_ID_NAMES.has(aid_code):
			return String(_ACTION_ID_NAMES[aid_code])
	return ""


static func _hash01(aid: int, salt: int) -> float:
	var h: int = absi(hash(aid * 1103515245 + salt * 2654435761))
	return float(h % 10000) / 10000.0


static func _get_float(d: Dictionary, key: String, fallback: float) -> float:
	if not d.has(key):
		return fallback
	var raw: Variant = d[key]
	if raw == null:
		return fallback
	if raw is float or raw is int:
		return float(raw)
	if raw is String:
		var s: String = raw as String
		if s.is_valid_float():
			return float(s)
	return fallback


static func _get_int(d: Dictionary, key: String, fallback: int) -> int:
	if not d.has(key):
		return fallback
	var raw: Variant = d[key]
	if raw == null:
		return fallback
	if raw is int or raw is float:
		return int(raw)
	if raw is String:
		var s: String = raw as String
		if s.is_valid_int():
			return int(s)
	return fallback


static func _get_bool(d: Dictionary, key: String, fallback: bool) -> bool:
	if not d.has(key):
		return fallback
	var raw: Variant = d[key]
	if raw == null:
		return fallback
	if raw is bool:
		return raw as bool
	if raw is int or raw is float:
		return float(raw) != 0.0
	return fallback


static func _get_str(d: Dictionary, key: String, fallback: String) -> String:
	if not d.has(key):
		return fallback
	var raw: Variant = d[key]
	if raw == null:
		return fallback
	if raw is String:
		return raw as String
	return str(raw)
