extends SceneTree

# Headless determinism & performance test for W1:
# 1. Build a chunk, hash sdfs+cids, delete it, build chunks in reverse order, rebuild -> identical hashes.
# 2. Measure single-chunk generation + WorkerThreadPool mesh time (ms) and max main-thread frame time across chunk border.

var _world: VoxelWorldManager = null


func _hash_floats(arr: PackedFloat32Array) -> int:
	var h: int = 2166136261
	for i: int in range(arr.size()):
		var q: int = int(round(arr[i] * 10000.0))
		h = ((h ^ q) * 16777619) & 0xFFFFFFFF
	return h


func _hash_ints(arr: PackedInt32Array) -> int:
	var h: int = 2166136261
	for i: int in range(arr.size()):
		h = ((h ^ arr[i]) * 16777619) & 0xFFFFFFFF
	return h


func _make_synthetic_overworld() -> Dictionary:
	var w: int = 8
	var h: int = 8
	var elev: Array = []
	var river: Array = []
	var rough: Array = []
	var temp: Array = []
	var moist: Array = []
	var bio: Array = []
	var water: Array = []
	for y: int in range(h):
		var er: Array = []; var rr: Array = []; var rgr: Array = []
		var tr: Array = []; var mr: Array = []; var br: Array = []; var wr: Array = []
		for x: int in range(w):
			var e: float = 0.20 + 0.55 * sin(float(x) * 0.6) * cos(float(y) * 0.5) * 0.5 + 0.25
			er.append(clampf(e, 0.05, 0.95))
			rr.append(0.35 if x == 3 else 0.0)
			rgr.append(0.25)
			tr.append(288.15 + float(x - y) * 2.0)
			mr.append(0.55)
			br.append(12.0)
			wr.append(e < 0.24)
		elev.append(er); river.append(rr); rough.append(rgr)
		temp.append(tr); moist.append(mr); bio.append(br); water.append(wr)
	return {
		"width": w,
		"height": h,
		"world_seed": 424242,
		"chem_hash": "test_det",
		"element_symbols": ["C", "H", "O", "N", "Si"],
		"terrain": {
			"elevation": elev,
			"river": river,
			"roughness": rough,
			"temperature_K": temp,
			"moisture": moist,
			"water": water,
		},
		"bio_total": bio,
		"planet": {"mean_T_K": 288.15},
	}


func _initialize() -> void:
	var ov: Dictionary = _make_synthetic_overworld()
	_world = VoxelWorldManager.new()
	get_root().add_child(_world)
	_world.reset_for_new_world(ov)
	var tf: TerrainField = _world.get_terrain_field()
	var cid_meta: Dictionary = _world.get_cid_meta_snapshot()

	# 1. Determinism test: forward order vs delete + reverse order
	var target_cc := Vector2i(218, 219)
	var ch_a := VoxelChunk.new()
	ch_a.set_world_manager(_world)
	var t_gen0: int = Time.get_ticks_usec()
	ch_a.build_from_data(target_cc, ov, {}, {}, 288.15, true, tf)
	var gen_us: int = Time.get_ticks_usec() - t_gen0
	var sdf_h1: int = _hash_floats(ch_a.sdfs)
	var cid_h1: int = _hash_ints(ch_a.cids)

	var t_mesh0: int = Time.get_ticks_usec()
	var snap: Dictionary = ch_a.make_mesh_snap(cid_meta)
	var mesh_res: Dictionary = MeshJob.build_mesh_arrays(snap)
	var mesh_us: int = Time.get_ticks_usec() - t_mesh0
	ch_a.queue_free()

	# Build other chunks in reverse order first
	for dz: int in range(2, -3, -1):
		for dx: int in range(2, -3, -1):
			var cc := Vector2i(target_cc.x + dx, target_cc.y + dz)
			if cc == target_cc:
				continue
			var tmp := VoxelChunk.new()
			tmp.set_world_manager(_world)
			tmp.build_from_data(cc, ov, {}, {}, 288.15, true, tf)
			tmp.queue_free()

	var ch_b := VoxelChunk.new()
	ch_b.set_world_manager(_world)
	ch_b.build_from_data(target_cc, ov, {}, {}, 288.15, true, tf)
	var sdf_h2: int = _hash_floats(ch_b.sdfs)
	var cid_h2: int = _hash_ints(ch_b.cids)
	ch_b.queue_free()

	if sdf_h1 != sdf_h2 or cid_h1 != cid_h2:
		printerr("DETERMINISM_FAIL sdf=%d/%d cid=%d/%d" % [sdf_h1, sdf_h2, cid_h1, cid_h2])
		quit(1)
		return

	# 2. Main-thread chunk-crossing frame time test
	var max_frame_us: int = 0
	var start_pos := Vector3(3500.0, tf.height_m(3500.0, 3500.0, 4) + 0.5, 3500.0)
	_world.player.position = start_pos
	_world.ensure_stream_around(3, 3, null)
	# Cross 16m voxel chunk boundary and step _process for 15 frames
	var next_pos := Vector3(3520.0, tf.height_m(3520.0, 3500.0, 4) + 0.5, 3500.0)
	_world.player.position = next_pos
	var f0: int = Time.get_ticks_usec()
	_world._on_player_voxel_chunk_crossed(Vector2i(218, 218), Vector2i(220, 218))
	var f_cross: int = Time.get_ticks_usec() - f0
	if f_cross > max_frame_us:
		max_frame_us = f_cross
	for _i: int in range(15):
		OS.delay_msec(2)
		var ft0: int = Time.get_ticks_usec()
		_world._process(0.016)
		var ft: int = Time.get_ticks_usec() - ft0
		if ft > max_frame_us:
			max_frame_us = ft

	print(
		"DETERMINISM_OK sdf_hash=", sdf_h1,
		" cid_hash=", cid_h1,
		" chunk_gen_ms=", snappedf(float(gen_us) / 1000.0, 0.01),
		" chunk_mesh_ms=", snappedf(float(mesh_us) / 1000.0, 0.01),
		" total_worker_ms=", snappedf(float(gen_us + mesh_us) / 1000.0, 0.01),
		" mesh_verts=", int(mesh_res.get("vert_count", 0)),
		" max_main_frame_ms=", snappedf(float(max_frame_us) / 1000.0, 0.01)
	)
	_world.queue_free()
	quit(0)
