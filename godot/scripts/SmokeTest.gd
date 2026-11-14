extends SceneTree

# Headless Godot 4.7 E2E integration test verifying:
# - BridgeClient live JSON-RPC (compounds, overworld, player, chunk, matter_deposit, matter_pickup, voxel_react, step, save, load, autopilot)
# - VoxelCatalog dynamic chemistry loading & emergent properties
# - VoxelWorldManager 3x3 0.5m sub-voxel chunks + VoxelOrganism (zero .glb dependencies)
# - Break/place 0.5m voxels and deterministic conservation

var _client: BridgeClient = BridgeClient.new()
var _world: VoxelWorldManager = VoxelWorldManager.new()

var _done: bool = false
var _ok: bool = false
var _elapsed: float = 0.0

var _ov_data: Dictionary = {}
var _cx: int = 0
var _cy: int = 0
var _expected_chunks: int = 9
var _waiting_chunks: bool = false
var _chunk_wait_elapsed: float = 0.0
var _vit_text: String = ""
var _compound_count: int = 0
var _verts3d: int = 0
var _org_count: int = 0


func _fail(msg: String) -> void:
	printerr("GODOT_SMOKE_FAIL: " + msg)
	_ok = false
	_done = true


func _initialize() -> void:
	_client.port = 18921
	_client.world_seed = 1
	_client.world_size = "small"
	_client.auto_launch_server = true
	get_root().add_child(_client)
	get_root().add_child(_world)

	_client.rpc_error.connect(func(err: String) -> void: _fail(err))
	_client.connected.connect(_run_sequence)
	var pid: int = _client.start_bridge()
	if pid <= 0:
		_fail("failed to spawn python server")


func _run_sequence() -> void:
	if absf(VoxelChunk.VOXEL_SIZE - 0.5) > 1e-6 or VoxelChunk.CHUNK_W != 32 or VoxelChunk.CHUNK_H != 40 or VoxelChunk.CHUNK_D != 32:
		_fail("unexpected VoxelChunk dimensions for 0.5m sub-voxel grid")
		return

	_client.request("ping", {}, func(r_ping: Dictionary) -> void:
		if not bool(r_ping.get("ok", false)):
			_fail("ping failed")
			return
		_step_compounds()
	)


func _step_compounds() -> void:
	_client.request("compounds", {}, func(r_comp: Dictionary) -> void:
		if not bool(r_comp.get("ok", false)):
			_fail("compounds RPC failed")
			return
		var cdata: Dictionary = r_comp.get("data", {})
		var comp_arr: Array = cdata.get("compounds", [])
		if comp_arr.size() < 1:
			_fail("expected >= 1 compounds from bridge, got 0")
			return
		if not cdata.has("reactions"):
			_fail("compounds response missing 'reactions' key")
			return
		VoxelCatalog.load_from_bridge(cdata)
		var loaded_cids: Array[int] = VoxelCatalog.all_cids()
		_compound_count = loaded_cids.size()
		if _compound_count < 1:
			_fail("VoxelCatalog.all_cids() empty after load_from_bridge")
			return
		_step_overworld()
	)


func _step_overworld() -> void:
	_client.request("overworld", {}, func(r_ov: Dictionary) -> void:
		if not bool(r_ov.get("ok", false)):
			_fail("overworld RPC failed")
			return
		_ov_data = r_ov.get("data", {})
		if _ov_data.is_empty():
			_fail("empty overworld data")
			return
		_world.reset_for_new_world(_ov_data)
		_step_player()
	)


func _step_player() -> void:
	_client.request("player", {}, func(r_player: Dictionary) -> void:
		if not bool(r_player.get("ok", false)):
			_fail("player RPC failed")
			return
		var pd: Dictionary = r_player.get("data", {})
		var derived: Dictionary = pd.get("derived", {})
		var trpg: Dictionary = derived.get("trpg", {})
		var vit_d: Dictionary = trpg.get("VIT", {})
		_vit_text = String(vit_d.get("text", ""))
		if not _vit_text.contains("/128 # "):
			_fail("bad TRPG VIT format: " + _vit_text)
			return
		var goals: Array = pd.get("goals", [])
		if goals.size() != 5:
			_fail("expected 5 player objectives, got " + str(goals.size()))
			return
		_world.player.sync_from_player_data(pd)

		var pos: Array = derived.get("pos", [0, 0])
		_cx = int(pos[0])
		_cy = int(pos[1])
		_expected_chunks = _count_expected_3x3(_cx, _cy)
		_step_chunks()
	)


func _step_chunks() -> void:
	_client.request("chunk", {"cx": _cx, "cy": _cy, "grid_size": 16}, func(r_c1: Dictionary) -> void:
		var ch1: Dictionary = r_c1.get("data", {})
		if ch1.is_empty():
			_fail("empty chunk response")
			return
		for req_key: String in ["cell_temp_K", "element_stock", "matter_deposits", "matter_mults", "conservation"]:
			if not ch1.has(req_key):
				_fail("chunk snapshot missing required key: " + req_key)
				return
		if not _verify_conservation(ch1):
			return

		_client.request("chunk", {"cx": _cx, "cy": _cy, "grid_size": 16}, func(r_c2: Dictionary) -> void:
			var ch2: Dictionary = r_c2.get("data", {})
			if JSON.stringify(ch1) != JSON.stringify(ch2):
				_fail("chunk determinism failed across revisits")
				return

			# Verify standalone VoxelOrganism creation (zero .glb dependencies)
			var test_org: VoxelOrganism = AssetLibrary.make_voxel_organism({
				"id": 999,
				"health": 1.0,
				"energy": 80.0,
				"generation": 1,
			}, false)
			if test_org == null or test_org.get_child_count() <= 0 or _has_glb_dependency(test_org):
				if test_org != null:
					test_org.queue_free()
				_fail("AssetLibrary.make_voxel_organism failed or still uses .glb")
				return
			test_org.set_walk_phase(1.0, 0.8, "harvest")
			test_org.queue_free()

			# Spawn player & stream 3x3 0.5m sub-voxel chunks
			_world.spawn_player_at_cell(_cx, _cy, ch1, _client)
			_waiting_chunks = true
			_chunk_wait_elapsed = 0.0
		)
	)


func _on_3x3_chunks_ready() -> void:
	var chunks: Array[VoxelChunk] = _collect_chunks(_world)
	if chunks.size() < _expected_chunks:
		_fail("expected >= %d streamed chunks, got %d" % [_expected_chunks, chunks.size()])
		return

	var total_verts: int = 0
	for ch: VoxelChunk in chunks:
		total_verts += ch.get_opaque_vertex_count()
	_verts3d = total_verts
	if _verts3d <= 0:
		_fail("3x3 VoxelChunks produced zero opaque vertices")
		return

	var orgs: Array[VoxelOrganism] = _collect_organisms(_world)
	_org_count = orgs.size()
	if _org_count < 1:
		_fail("expected >= 1 VoxelOrganism instances in world")
		return
	for org_node: VoxelOrganism in orgs:
		if _has_glb_dependency(org_node):
			_fail("VoxelOrganism contains forbidden .glb/Skeleton3D node")
			return

	# Verify breaking and placing a real 0.5m cid voxel
	var all_cids: Array[int] = VoxelCatalog.all_cids()
	var place_cid: int = int(all_cids[0])
	var second_cid: int = int(all_cids[1]) if all_cids.size() > 1 else place_cid

	var p_pos: Vector3 = _world.player.position
	var solid_wpos: Vector3i = Vector3i.ZERO
	var found_solid: bool = false
	var base_probe: Vector3i = _world.world_pos_to_voxel(Vector3(p_pos.x, maxf(0.5, p_pos.y - 0.1), p_pos.z))
	for oz: int in range(-3, 4):
		for ox: int in range(-3, 4):
			for y_probe: int in range(VoxelChunk.CHUNK_H - 1, 0, -1):
				var cand: Vector3i = Vector3i(base_probe.x + ox, y_probe, base_probe.z + oz)
				var cid_at: int = _world.get_cid_at_world(cand)
				if cid_at != VoxelCatalog.AIR_CID and not VoxelCatalog.is_liquid_at(cid_at, _world.get_temp_at_world(cand)):
					solid_wpos = cand
					found_solid = true
					break
			if found_solid:
				break
		if found_solid:
			break
	if not found_solid:
		_fail("could not find solid 0.5m voxel near spawn surface")
		return

	var orig_cid: int = _world.get_cid_at_world(solid_wpos)
	var broken_cid: int = _world.break_voxel_at_world(solid_wpos)
	if broken_cid != orig_cid or _world.get_cid_at_world(solid_wpos) != VoxelCatalog.AIR_CID:
		_fail("break_voxel_at_world failed: broken=%d orig=%d" % [broken_cid, orig_cid])
		return

	var placed_ok: bool = _world.place_cid_at_world(solid_wpos, place_cid, 300.0)
	if not placed_ok or _world.get_cid_at_world(solid_wpos) != place_cid:
		_fail("place_cid_at_world failed for cid=%d" % place_cid)
		return

	# Verify spherical Astroneer terrain sculpting (dig, build, flatten)
	var sculpt_pt: Vector3 = _world.voxel_to_world_center(solid_wpos) + Vector3(0.4, 0.0, 0.4)
	var s_dig: Dictionary = _world.sculpt_sphere_at_world(sculpt_pt, 0.85, "dig")
	if not bool(s_dig.get("ok", false)):
		_fail("sculpt_sphere_at_world(dig) failed")
		return
	var s_bld: Dictionary = _world.sculpt_sphere_at_world(sculpt_pt + Vector3(0.0, 0.25, 0.0), 0.85, "build", place_cid, 305.0)
	if not bool(s_bld.get("ok", false)):
		_fail("sculpt_sphere_at_world(build) failed")
		return
	var s_flt: Dictionary = _world.sculpt_sphere_at_world(sculpt_pt, 1.05, "flatten", place_cid, 300.0, Vector3.UP)
	if not bool(s_flt.get("ok", false)):
		_fail("sculpt_sphere_at_world(flatten) failed")
		return

	# Invoke trigger_voxel_reaction_at + matter_deposit / matter_pickup / voxel_react RPCs
	_world.trigger_voxel_reaction_at(solid_wpos, _client)
	_step_matter_rpcs(place_cid, second_cid)


func _step_matter_rpcs(cid_a: int, cid_b: int) -> void:
	_client.request("matter_deposit", {
		"cx": _cx,
		"cy": _cy,
		"cid": cid_a,
		"qty": 1.5,
		"creative": true,
	}, func(r_dep: Dictionary) -> void:
		if not bool(r_dep.get("ok", false)):
			_fail("matter_deposit RPC failed")
			return
		_client.request("matter_pickup", {
			"cx": _cx,
			"cy": _cy,
			"cid": cid_a,
			"qty": 0.5,
			"creative": false,
		}, func(r_pick: Dictionary) -> void:
			if not bool(r_pick.get("ok", false)):
				_fail("matter_pickup RPC failed")
				return
			_client.request("voxel_react", {
				"cx": _cx,
				"cy": _cy,
				"cid_a": cid_a,
				"cid_b": cid_b,
				"temp_K": 360.0,
				"creative": true,
			}, func(r_rxn: Dictionary) -> void:
				if not bool(r_rxn.get("ok", false)):
					_fail("voxel_react RPC failed")
					return
				_step_ticks_save_load()
			)
		)
	)


func _step_ticks_save_load() -> void:
	_client.request("action", {"action": {"act": "rest"}, "auto_step": true}, func(r_act: Dictionary) -> void:
		var act_d: Dictionary = r_act.get("data", {})
		var st: Dictionary = act_d.get("step", {})
		if int(st.get("tick", 0)) < 1:
			_fail("action auto_step did not advance tick")
			return
		_client.request("step", {"ticks": 5}, func(r_step: Dictionary) -> void:
			var sd: Dictionary = r_step.get("data", {})
			if int(sd.get("tick", 0)) != 6:
				_fail("expected tick=6, got " + str(sd.get("tick", -1)))
				return
			var ckpt: String = "reports/godot_tmp/ckpt.npz"
			_client.request("save", {"path": ckpt}, func(r_save: Dictionary) -> void:
				if not bool(r_save.get("ok", false)):
					_fail("save failed")
					return
				_client.request("step", {"ticks": 3}, func(r_step2: Dictionary) -> void:
					var sd2: Dictionary = r_step2.get("data", {})
					if int(sd2.get("tick", 0)) != 9:
						_fail("expected tick=9")
						return
					_client.request("load", {"path": ckpt}, func(r_load: Dictionary) -> void:
						var ld: Dictionary = r_load.get("data", {})
						var lt: int = int(ld.get("tick", -1))
						if lt != 6:
							_fail("expected load tick=6, got " + str(lt))
							return
						_client.request("autopilot", {"enabled": false}, func(r_ap: Dictionary) -> void:
							if not bool(r_ap.get("ok", false)) or bool(r_ap.get("autopilot", true)):
								_fail("autopilot RPC toggle failed")
								return
							print(
								"GODOT_SMOKE_OK tick=", lt,
								" alive=", int(sd.get("alive", 0)),
								" compounds=", _compound_count,
								" chunks=", _expected_chunks,
								" verts3d=", _verts3d,
								" organisms=", _org_count,
								" vit=", _vit_text
							)
							_ok = true
							_done = true
						)
					)
				)
			)
		)
	)


func _verify_conservation(ch: Dictionary) -> bool:
	var cons: Dictionary = ch.get("conservation", {})
	var bio_err: float = absf(float(cons.get("bio_error", 0.0)))
	if bio_err > 1e-9:
		_fail("chunk conservation bio_error: " + str(bio_err))
		return false
	for k: Variant in cons.keys():
		var ks: String = String(k)
		if ks.ends_with("_error"):
			var val: Variant = cons[k]
			if val is float or val is int:
				var ferr: float = absf(float(val))
				if ferr > 1e-9:
					_fail("chunk conservation %s=%s" % [ks, str(ferr)])
					return false
	var cid_bal: Dictionary = cons.get("cid_balance_error", {})
	for ck: Variant in cid_bal.keys():
		var cerr: float = absf(float(cid_bal[ck]))
		if cerr > 1e-9:
			_fail("chunk cid_balance_error[%s]=%s" % [String(ck), str(cerr)])
			return false
	return true


func _count_expected_3x3(cx: int, cy: int) -> int:
	var w: int = maxi(1, int(_ov_data.get("width", 16)))
	var h: int = maxi(1, int(_ov_data.get("height", 16)))
	var cnt: int = 0
	for dy: int in range(-1, 2):
		for dx: int in range(-1, 2):
			var nx: int = cx + dx
			var ny: int = cy + dy
			if nx >= 0 and nx < w and ny >= 0 and ny < h:
				cnt += 1
	return cnt


func _collect_chunks(root_node: Node) -> Array[VoxelChunk]:
	var out: Array[VoxelChunk] = []
	if root_node is VoxelChunk:
		out.append(root_node as VoxelChunk)
	for child: Node in root_node.get_children():
		out.append_array(_collect_chunks(child))
	return out


func _collect_organisms(root_node: Node) -> Array[VoxelOrganism]:
	var out: Array[VoxelOrganism] = []
	if root_node is VoxelOrganism:
		out.append(root_node as VoxelOrganism)
	for child: Node in root_node.get_children():
		out.append_array(_collect_organisms(child))
	return out


func _has_glb_dependency(node: Node) -> bool:
	if node is Skeleton3D:
		return true
	var sfile: String = node.scene_file_path
	if sfile.to_lower().ends_with(".glb") or sfile.to_lower().ends_with(".gltf"):
		return true
	for child: Node in node.get_children():
		if _has_glb_dependency(child):
			return true
	return false


func _process(delta: float) -> bool:
	_elapsed += delta
	if _elapsed > 30.0 and not _done:
		_fail("timeout after 30s")

	_client.poll_once(delta)

	if _waiting_chunks and not _done:
		_chunk_wait_elapsed += delta
		var cur_chunks: Array[VoxelChunk] = _collect_chunks(_world)
		var total_v: int = 0
		for ch: VoxelChunk in cur_chunks:
			total_v += ch.get_opaque_vertex_count()
		if cur_chunks.size() >= _expected_chunks and total_v > 0:
			_waiting_chunks = false
			_on_3x3_chunks_ready()
		elif _chunk_wait_elapsed > 10.0:
			_waiting_chunks = false
			_fail("timed out waiting for 3x3 chunks (got %d/%d, verts=%d)" % [cur_chunks.size(), _expected_chunks, total_v])

	if _done:
		_client.close_bridge()
		if is_instance_valid(_world):
			_world.queue_free()
		quit(0 if _ok else 1)
		return true
	return false
