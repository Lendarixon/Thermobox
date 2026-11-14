extends SceneTree

## Headless Godot 4.7 integration smoke test for the Observer client:
## - Launches BridgeClient & scripts/godot_server.py
## - Fetches overworld, configures TerrainField + PlanetQuadtreeTerrain + ObserverAgents
## - Steps 20 simulation ticks and pumps WorkerThreadPool LOD uploads
## - Prints OBSERVER_SMOKE_OK agents=N lod_nodes=M max_frame_ms=X

var _bridge: BridgeClient = BridgeClient.new()
var _field: TerrainField = TerrainField.new()
var _relief: ObserverRelief = ObserverRelief.new()
var _terrain: PlanetQuadtreeTerrain = PlanetQuadtreeTerrain.new()
var _agents: ObserverAgents = ObserverAgents.new()
var _cam: ObserverCamera = ObserverCamera.new()

var _done: bool = false
var _ok: bool = false
var _elapsed: float = 0.0
var _lod_frames: int = 0
var _stepping: bool = false
var _lod_pumping: bool = false
var _max_frame_ms: float = 0.0


func _fail(msg: String) -> void:
	printerr("OBSERVER_SMOKE_FAIL: " + msg)
	_ok = false
	_done = true


func _initialize() -> void:
	_bridge.port = 18931
	_bridge.world_seed = 1
	_bridge.world_size = "small"
	_bridge.auto_launch_server = true

	get_root().add_child(_bridge)
	get_root().add_child(_terrain)
	get_root().add_child(_agents)
	get_root().add_child(_cam)

	_bridge.rpc_error.connect(func(err: String) -> void:
		if err.begins_with("agents_all failed:"):
			return
		_fail(err)
	)
	_bridge.connected.connect(_on_connected)
	var pid: int = _bridge.start_bridge()
	if pid <= 0:
		_fail("Failed to launch python server")


func _on_connected() -> void:
	_bridge.request("overworld", {}, func(resp: Dictionary) -> void:
		if not bool(resp.get("ok", false)):
			_fail("overworld RPC failed")
			return
		var ov: Dictionary = resp.get("data", {}) as Dictionary
		if ov.is_empty():
			_fail("empty overworld")
			return
		_field.set_from_overworld(ov)
		_relief.configure(_field, ov)
		_terrain.set_terrain_field(_field, ov, _relief)
		_cam.configure_planet(_field, _relief)
		_cam.set_orbit_preset()
		_agents.configure(_field, ov.get("element_symbols", []) as Array, _relief)
		_agents.sync_agents(ov.get("agents", []) as Array, 1.0)
		_run_20_ticks()
	)


func _run_20_ticks() -> void:
	_stepping = true
	_bridge.request("step", {"ticks": 20}, func(resp: Dictionary) -> void:
		if not bool(resp.get("ok", false)):
			_fail("step(20) failed")
			return
		_bridge.request("agents_all", {}, func(ar: Dictionary) -> void:
			if bool(ar.get("ok", false)):
				var d: Variant = ar.get("data", {})
				var arr: Array = (d as Dictionary).get("agents", []) if d is Dictionary else (d as Array)
				_agents.sync_agents(arr, 1.0)
				_start_lod_pump()
			else:
				_bridge.request("overworld", {}, func(or2: Dictionary) -> void:
					if not bool(or2.get("ok", false)):
						_fail("overworld fallback failed")
						return
					var ov2: Dictionary = or2.get("data", {}) as Dictionary
					_agents.sync_agents(ov2.get("agents", []) as Array, 1.0)
					_start_lod_pump()
				)
		)
	)


func _start_lod_pump() -> void:
	_stepping = false
	_lod_pumping = true
	# Move camera closer to first agent so quadtree subdivides multiple LOD levels
	var aid: int = _agents.get_first_agent_id()
	if aid >= 0:
		_cam.set_close_preset(_agents.get_agent_world_pos(aid))
	else:
		_cam.set_orbit_preset()


func _process(delta: float) -> bool:
	_elapsed += delta
	if _elapsed > 45.0 and not _done:
		_fail("timeout")

	if _lod_pumping and not _done:
		var t0: int = Time.get_ticks_usec()
		_terrain.update_lod(_cam.global_position, PlanetQuadtreeTerrain.MAX_MESH_UPLOADS_PER_FRAME)
		_agents.update_visuals(delta, _cam.global_position)
		var dt_ms: float = float(Time.get_ticks_usec() - t0) / 1000.0
		_max_frame_ms = maxf(_max_frame_ms, dt_ms)
		_lod_frames += 1

		if _lod_frames >= 25 and _terrain.pending_job_count() == 0 and _terrain.active_lod_count() > 0:
			var recs: Array[Dictionary] = _agents.get_all_agent_records()
			var n_check: int = mini(10, recs.size())
			var on_water_count: int = 0
			var bad_y_count: int = 0
			for i: int in range(n_check):
				var rec: Dictionary = recs[i]
				var ad: Dictionary = rec.get("data", {}) as Dictionary
				var cx: int = int(ad.get("cx", ad.get("x", 0)))
				var cy: int = int(ad.get("cy", ad.get("y", 0)))
				var pos: Vector3 = rec.get("cur_pos", Vector3.ZERO) as Vector3
				var cell_w: float = _field._cell_water(cx, cy)
				var tf_h: float = _field.height_m(pos.x, pos.z, 4)
				var rel_h: float = _relief.height_m(pos.x, pos.z, 4)
				if cell_w > 0.5 or rel_h < TerrainField.WATER_SURFACE_M:
					on_water_count += 1
				if absf(pos.y - rel_h) > 0.05:
					bad_y_count += 1
				print("AGENT_CHECK[%d] id=%d cell=(%d,%d) xz=(%.1f,%.1f) water=%.0f tf_h=%.2f rel_h=%.2f water_surf=%.3f" % [
					i, int(rec.get("id", -1)), cx, cy, pos.x, pos.z, cell_w, tf_h, rel_h, TerrainField.WATER_SURFACE_M
				])
			print("OBSERVER_SMOKE_OK agents=%d lod_nodes=%d max_frame_ms=%.2f on_water=%d bad_y=%d" % [
				_agents.count(),
				_terrain.active_lod_count(),
				_max_frame_ms,
				on_water_count,
				bad_y_count,
			])
			_ok = (bad_y_count == 0)
			_done = true

	if _done:
		_bridge.close_bridge()
		quit(0 if _ok else 1)
		return true
	return false
