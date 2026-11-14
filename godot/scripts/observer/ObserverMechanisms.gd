class_name ObserverMechanisms
extends Node3D

## Streams 62.5 m x 62.5 m mechanism patches (producers & minerals) within
## ~250 m of the camera using `mechanisms_patch` RPC and `MechanismRenderer`.
## Degrades silently if the server does not yet expose `mechanisms_patch`.

const PATCH_SIZE_M: float = 62.5
const PATCHES_PER_SIM_CELL: int = 16 # 1000.0 / 62.5
const ACTIVE_RADIUS_M: float = 250.0
const UNLOAD_RADIUS_M: float = 340.0
const MAX_ALTITUDE_M: float = 420.0
const MAX_CACHED_PATCHES: int = 80
const MAX_INFLIGHT_RPCS: int = 4

var _field: TerrainField = null
var _relief: ObserverRelief = null
var _terrain: PlanetQuadtreeTerrain = null
var _bridge: BridgeClient = null
var _rpc_supported: bool = true

var _patch_cache: Dictionary = {} # Vector2i(px, pz) -> Array[Dictionary]
var _patch_nodes: Dictionary = {} # Vector2i(px, pz) -> MechanismRenderer
var _inflight: Dictionary = {} # Vector2i(px, pz) -> bool
var _lru_tick: Dictionary = {} # Vector2i(px, pz) -> int
var _frame: int = 0


func configure(field: TerrainField, bridge: BridgeClient, relief: ObserverRelief = null, terrain: PlanetQuadtreeTerrain = null) -> void:
	_field = field
	_relief = relief
	_terrain = terrain
	_bridge = bridge
	_rpc_supported = true
	clear_all()


func clear_all() -> void:
	for k: Variant in _patch_nodes.keys():
		var mr: MechanismRenderer = _patch_nodes[k] as MechanismRenderer
		if mr != null and is_instance_valid(mr):
			mr.queue_free()
	_patch_nodes.clear()
	_patch_cache.clear()
	_inflight.clear()
	_lru_tick.clear()


func update_around(cam_pos: Vector3) -> void:
	if _field == null or _bridge == null or not _bridge.is_bridge_ready():
		return
	_frame += 1

	var cam_ground: float = _relief.height_m(cam_pos.x, cam_pos.z, 2) if _relief != null else _field.height_m(cam_pos.x, cam_pos.z, 2)
	if (cam_pos.y - cam_ground) > MAX_ALTITUDE_M:
		# High altitude / orbit: hide near-field patches (terrain biomass color represents flora)
		for k: Variant in _patch_nodes.keys():
			var mr: MechanismRenderer = _patch_nodes[k] as MechanismRenderer
			if mr != null and is_instance_valid(mr):
				mr.visible = false
		return

	var max_px: int = _field.world_w * PATCHES_PER_SIM_CELL - 1
	var max_pz: int = _field.world_h * PATCHES_PER_SIM_CELL - 1

	var c_px: int = floori(cam_pos.x / PATCH_SIZE_M)
	var c_pz: int = floori(cam_pos.z / PATCH_SIZE_M)
	var r_patches: int = ceili(ACTIVE_RADIUS_M / PATCH_SIZE_M)

	var desired: Array[Dictionary] = []
	for dz: int in range(-r_patches, r_patches + 1):
		for dx: int in range(-r_patches, r_patches + 1):
			var px: int = c_px + dx
			var pz: int = c_pz + dz
			if px < 0 or px > max_px or pz < 0 or pz > max_pz:
				continue
			var center_x: float = (float(px) + 0.5) * PATCH_SIZE_M
			var center_z: float = (float(pz) + 0.5) * PATCH_SIZE_M
			var dist_xz: float = Vector2(center_x - cam_pos.x, center_z - cam_pos.z).length()
			if dist_xz <= ACTIVE_RADIUS_M:
				desired.append({"key": Vector2i(px, pz), "dist": dist_xz})

	# Unload distant patch nodes
	var to_unload: Array[Vector2i] = []
	for k: Variant in _patch_nodes.keys():
		var pk: Vector2i = k as Vector2i
		var center_x: float = (float(pk.x) + 0.5) * PATCH_SIZE_M
		var center_z: float = (float(pk.y) + 0.5) * PATCH_SIZE_M
		var dist_xz: float = Vector2(center_x - cam_pos.x, center_z - cam_pos.z).length()
		var mr: MechanismRenderer = _patch_nodes[pk] as MechanismRenderer
		if dist_xz > UNLOAD_RADIUS_M:
			to_unload.append(pk)
		elif mr != null and is_instance_valid(mr):
			mr.visible = true
	for pk: Vector2i in to_unload:
		var mr: MechanismRenderer = _patch_nodes[pk] as MechanismRenderer
		if mr != null and is_instance_valid(mr):
			mr.queue_free()
		_patch_nodes.erase(pk)

	# Sort desired closest-first
	desired.sort_custom(func(a: Dictionary, b: Dictionary) -> bool:
		return float(a["dist"]) < float(b["dist"])
	)

	for item: Dictionary in desired:
		var pk: Vector2i = item["key"]
		_lru_tick[pk] = _frame
		if _patch_nodes.has(pk):
			continue
		if _patch_cache.has(pk):
			_spawn_patch_node(pk, _patch_cache[pk] as Array)
		elif _rpc_supported and not _inflight.has(pk) and _inflight.size() < MAX_INFLIGHT_RPCS:
			_request_patch(pk)


func _request_patch(pk: Vector2i) -> void:
	_inflight[pk] = true
	var params := {
		"x0_m": float(pk.x) * PATCH_SIZE_M,
		"z0_m": float(pk.y) * PATCH_SIZE_M,
		"size_m": PATCH_SIZE_M,
	}
	_bridge.request("mechanisms_patch", params, func(resp: Dictionary) -> void:
		_inflight.erase(pk)
		if not bool(resp.get("ok", false)):
			var err: String = String(resp.get("error", ""))
			if err.contains("unknown RPC command") or err.contains("ValueError"):
				_rpc_supported = false
			return
		var data: Dictionary = resp.get("data", {}) as Dictionary
		# Minerals represent soil/substrate composition, not surface boulders:
		# mix their color_rgb by mass_kg into the terrain ground tint texture.
		if data.has("minerals") and data["minerals"] is Array and _relief != null:
			_apply_mineral_ground_tint(data["minerals"] as Array)
		var recs: Array = []
		if data.has("producers") and data["producers"] is Array:
			recs.append_array(data["producers"] as Array)
		if data.has("minerals") and data["minerals"] is Array:
			recs.append_array(data["minerals"] as Array)
		if not data.has("producers") and not data.has("minerals"):
			recs = data.get("records", data.get("mechanisms", data.get("props", []))) as Array
		_patch_cache[pk] = recs
		_lru_tick[pk] = _frame
		_trim_cache()
		if not _patch_nodes.has(pk):
			_spawn_patch_node(pk, recs)
	)


func _apply_mineral_ground_tint(minerals: Array) -> void:
	var cell_rgb: Dictionary = {} # Vector2i -> Vector3
	var cell_mass: Dictionary = {} # Vector2i -> float
	for item: Variant in minerals:
		if not (item is Dictionary):
			continue
		var m: Dictionary = item as Dictionary
		if not m.has("color_rgb") or not (m["color_rgb"] is Array):
			continue
		var rgb: Array = m["color_rgb"] as Array
		if rgb.size() < 3:
			continue
		var mass_kg: float = maxf(0.0, float(m.get("mass_kg", 0.0)))
		if mass_kg <= 0.0:
			continue
		var cx: int = int(m.get("cx", -1))
		var cy: int = int(m.get("cy", -1))
		if cx < 0 or cy < 0:
			continue
		var ck := Vector2i(cx, cy)
		var col_v := Vector3(float(rgb[0]), float(rgb[1]), float(rgb[2]))
		cell_rgb[ck] = (cell_rgb.get(ck, Vector3.ZERO) as Vector3) + col_v * mass_kg
		cell_mass[ck] = float(cell_mass.get(ck, 0.0)) + mass_kg
	var changed: bool = false
	for ck_v: Variant in cell_mass.keys():
		var ck: Vector2i = ck_v as Vector2i
		var total_m: float = float(cell_mass[ck])
		if total_m > 0.0:
			var avg: Vector3 = (cell_rgb[ck] as Vector3) / total_m
			_relief.set_cell_mineral_color(ck.x, ck.y, Color(avg.x, avg.y, avg.z, 1.0))
			changed = true
	if changed and _terrain != null:
		_terrain.refresh_mineral_texture()


func _spawn_patch_node(pk: Vector2i, records: Array) -> void:
	if records.is_empty():
		# Still record empty node so we don't re-spawn every frame
		var empty_mr := MechanismRenderer.new()
		empty_mr.name = "Patch_%d_%d" % [pk.x, pk.y]
		add_child(empty_mr)
		_patch_nodes[pk] = empty_mr
		return

	var origin_x: float = float(pk.x) * PATCH_SIZE_M
	var origin_z: float = float(pk.y) * PATCH_SIZE_M
	var local_recs: Array = []
	for item: Variant in records:
		if not (item is Dictionary):
			continue
		var r: Dictionary = (item as Dictionary).duplicate()
		if r.has("x_m") and r.has("z_m"):
			r["pos_local"] = [
				(float(r["x_m"]) - origin_x) / PATCH_SIZE_M,
				(float(r["z_m"]) - origin_z) / PATCH_SIZE_M,
			]
		local_recs.append(r)

	var mr := MechanismRenderer.new()
	mr.name = "Patch_%d_%d" % [pk.x, pk.y]
	mr.position = Vector3(origin_x, 0.0, origin_z)
	add_child(mr)
	mr.render_records(local_recs, PATCH_SIZE_M, func(lx: float, lz: float) -> float:
		if _relief != null:
			return _relief.height_m(origin_x + lx, origin_z + lz, 4)
		return _field.height_m(origin_x + lx, origin_z + lz, 4)
	)
	_patch_nodes[pk] = mr


func _trim_cache() -> void:
	if _patch_cache.size() <= MAX_CACHED_PATCHES:
		return
	var keys: Array = _patch_cache.keys()
	keys.sort_custom(func(a: Variant, b: Variant) -> bool:
		return int(_lru_tick.get(a, 0)) < int(_lru_tick.get(b, 0))
	)
	var remove_n: int = _patch_cache.size() - MAX_CACHED_PATCHES
	for i: int in range(mini(remove_n, keys.size())):
		var pk: Variant = keys[i]
		if not _patch_nodes.has(pk):
			_patch_cache.erase(pk)
			_lru_tick.erase(pk)


func is_rpc_supported() -> bool:
	return _rpc_supported
