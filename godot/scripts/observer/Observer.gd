extends Control

## Thermobox Observer Client (No Voxel Chunks)
## Seamless whole-planet CDLOD terrain, god camera, interpolated agents,
## near-camera mechanism patches, and minimal telemetry HUD.

signal agent_selected(agent_id: int)

const SPEED_INTERVALS: Array[float] = [0.0, 2.0, 0.5, 0.125, 0.125]
const SPEED_TICKS: Array[int] = [0, 1, 1, 1, 4]

var bridge: BridgeClient = BridgeClient.new()
var field: TerrainField = TerrainField.new()
var relief: ObserverRelief = ObserverRelief.new()

@onready var _subviewport: SubViewport = $ViewportContainer/SubViewport
@onready var _world_env: WorldEnvironment = $ViewportContainer/SubViewport/World3D/WorldEnvironment
@onready var _sun: DirectionalLight3D = $ViewportContainer/SubViewport/World3D/DirectionalLight3D
@onready var _terrain: PlanetQuadtreeTerrain = $ViewportContainer/SubViewport/World3D/PlanetTerrain
@onready var _agents: ObserverAgents = $ViewportContainer/SubViewport/World3D/ObserverAgents
@onready var _mechanisms: ObserverMechanisms = $ViewportContainer/SubViewport/World3D/ObserverMechanisms
@onready var _camera: ObserverCamera = $ViewportContainer/SubViewport/World3D/ObserverCamera
@onready var _hud: ObserverHUD = $ObserverHUD

var _world_ready: bool = false
var _speed_idx: int = 1
var _step_accum: float = 0.0
var _busy_step: bool = false
var _supports_agents_all: bool = true

var _selected_agent_id: int = -1
var _follow_agent_id: int = -1
var _last_ov: Dictionary = {}

# CLI screenshot automation
var _screenshot_path: String = ""
var _step_before_shot: int = 0
var _cam_preset: String = "orbit"
var _shot_state: String = "none" # none | waiting_world | stepping | waiting_lod | capturing | done
var _shot_wait_frames: int = 0
var _shot_timeout: float = 0.0


func _ready() -> void:
	set_anchors_preset(Control.PRESET_FULL_RECT)
	theme = ThemeHelper.build_app_theme()
	_parse_cmdline_args()

	bridge.port = 18800 + (Time.get_ticks_msec() % 300)
	add_child(bridge)
	bridge.connected.connect(_on_bridge_connected)
	bridge.rpc_error.connect(_on_bridge_error)
	bridge.disconnected.connect(_on_bridge_disconnected)

	_hud.speed_selected.connect(_on_speed_selected)
	_hud.follow_requested.connect(_on_follow_requested)
	_hud.card_closed.connect(func() -> void: _selected_agent_id = -1)
	_camera.follow_released.connect(func() -> void:
		_follow_agent_id = -1
		_hud.set_following_agent(-1)
	)

	var vp_container: SubViewportContainer = $ViewportContainer
	vp_container.gui_input.connect(_on_viewport_gui_input)

	if not _screenshot_path.is_empty():
		_shot_state = "waiting_world"
		_camera.edge_pan_enabled = false

	bridge.start_bridge()


func _exit_tree() -> void:
	bridge.close_bridge()


func _parse_cmdline_args() -> void:
	for arg: String in OS.get_cmdline_user_args():
		if arg.begins_with("--screenshot="):
			_screenshot_path = arg.substr(13)
		elif arg.begins_with("--step-before-shot="):
			_step_before_shot = int(arg.substr(19))
		elif arg.begins_with("--cam="):
			_cam_preset = arg.substr(6).strip_edges().to_lower()


func _on_bridge_connected() -> void:
	bridge.request("overworld", {}, func(resp: Dictionary) -> void:
		if not bool(resp.get("ok", false)):
			return
		var ov: Dictionary = resp.get("data", {}) as Dictionary
		_init_world_from_overworld(ov)
		bridge.request("status", {}, func(st_resp: Dictionary) -> void:
			if bool(st_resp.get("ok", false)):
				_hud.update_status(st_resp.get("data", {}) as Dictionary)
		)
	)


func _init_world_from_overworld(ov: Dictionary) -> void:
	_last_ov = ov
	field.set_from_overworld(ov)
	relief.configure(field, ov)
	_terrain.set_terrain_field(field, ov, relief)
	_camera.configure_planet(field, relief)
	_agents.configure(field, ov.get("element_symbols", []) as Array, relief)
	_agents.sync_agents(ov.get("agents", []) as Array, SPEED_INTERVALS[1], true)
	_mechanisms.configure(field, bridge, relief)

	_apply_camera_preset(ov)
	_world_ready = true

	if _shot_state == "waiting_world":
		if _step_before_shot > 0:
			_shot_state = "stepping"
			_busy_step = true
			bridge.request("step", {"ticks": _step_before_shot}, func(sresp: Dictionary) -> void:
				_busy_step = false
				if bool(sresp.get("ok", false)):
					_hud.update_status(sresp.get("data", {}) as Dictionary)
				_refresh_agents_after_step(func() -> void:
					_apply_camera_preset_after_step()
					_shot_state = "waiting_lod"
					_shot_timeout = 0.0
				, SPEED_INTERVALS[1], true)
			)
		else:
			_shot_state = "waiting_lod"
			_shot_timeout = 0.0


func _apply_camera_preset(ov: Dictionary) -> void:
	if _cam_preset == "orbit":
		_camera.set_orbit_preset()
	elif _cam_preset == "close":
		var target_pos: Vector3 = _pick_interesting_close_pos(ov)
		_camera.set_close_preset(target_pos)
	elif _cam_preset == "follow":
		var aid: int = _pick_best_land_agent_id(ov)
		if aid >= 0:
			_follow_agent_id = aid
			_selected_agent_id = aid
			_hud.set_following_agent(aid)
			_camera.start_follow(_agents.get_agent_world_pos(aid))
			_camera.snap_now()
		else:
			_camera.set_close_preset(_pick_interesting_close_pos(ov))
	else:
		_camera.set_orbit_preset()


func _apply_camera_preset_after_step() -> void:
	if _cam_preset == "follow":
		var aid: int = _follow_agent_id if (_follow_agent_id >= 0 and _agents.has_agent(_follow_agent_id)) else _pick_best_land_agent_id(_last_ov)
		if aid >= 0:
			_follow_agent_id = aid
			_selected_agent_id = aid
			_hud.set_following_agent(aid)
			_camera.start_follow(_agents.get_agent_world_pos(aid))
			_camera.snap_now()
	elif _cam_preset == "close":
		_camera.set_close_preset(_pick_interesting_close_pos(_last_ov))


func _pick_best_land_agent_id(ov: Dictionary) -> int:
	var recs: Array[Dictionary] = _agents.get_all_agent_records()
	if recs.is_empty():
		return -1

	var cell_counts: Dictionary = {}
	var cell_first_id: Dictionary = {}
	var fallback_land_id: int = -1

	for rec: Dictionary in recs:
		var aid: int = int(rec.get("id", -1))
		var ad: Dictionary = rec.get("data", {}) as Dictionary
		var cx: int = int(ad.get("cx", ad.get("x", 0)))
		var cy: int = int(ad.get("cy", ad.get("y", 0)))
		if field._cell_water(cx, cy) > 0.5:
			continue
		if fallback_land_id < 0:
			fallback_land_id = aid
		var ckey := Vector2i(cx, cy)
		cell_counts[ckey] = int(cell_counts.get(ckey, 0)) + 1
		if not cell_first_id.has(ckey):
			cell_first_id[ckey] = aid

	var best_count: int = -1
	var best_id: int = fallback_land_id
	for ckey: Variant in cell_counts.keys():
		var cnt: int = int(cell_counts[ckey])
		if cnt > best_count:
			best_count = cnt
			best_id = int(cell_first_id[ckey])

	if best_id >= 0:
		return best_id
	return _agents.get_first_agent_id()


func _pick_interesting_close_pos(ov: Dictionary) -> Vector3:
	var aid: int = _pick_best_land_agent_id(ov)
	if aid >= 0:
		return _agents.get_agent_world_pos(aid)
	# Otherwise pick highest-biomass land cell
	var bio_grid: Variant = ov.get("bio_total", [])
	var best_x: int = field.world_w / 2
	var best_y: int = field.world_h / 2
	var best_bio: float = -1.0
	if bio_grid is Array:
		var rows: Array = bio_grid as Array
		for y: int in range(rows.size()):
			if rows[y] is Array:
				var row: Array = rows[y] as Array
				for x: int in range(row.size()):
					if field._cell_water(x, y) > 0.5:
						continue
					var b: float = float(row[x])
					if b > best_bio:
						best_bio = b
						best_x = x
						best_y = y
	var wx: float = (float(best_x) + 0.5) * TerrainField.CELL_SIZE_M
	var wz: float = (float(best_y) + 0.5) * TerrainField.CELL_SIZE_M
	return Vector3(wx, relief.height_m(wx, wz, 4), wz)


func _on_bridge_error(msg: String) -> void:
	# Silently degrade when optional W2 RPCs are not yet present on the server
	if msg.begins_with("agents_all failed:") or msg.begins_with("mechanisms_patch failed:"):
		return
	push_warning("Observer Bridge Error: " + msg)


func _on_bridge_disconnected() -> void:
	_world_ready = false


func _on_speed_selected(idx: int) -> void:
	_speed_idx = clampi(idx, 0, SPEED_INTERVALS.size() - 1)
	_step_accum = 0.0


func _on_follow_requested(agent_id: int) -> void:
	if not _agents.has_agent(agent_id):
		return
	_follow_agent_id = agent_id
	_hud.set_following_agent(agent_id)
	_camera.start_follow(_agents.get_agent_world_pos(agent_id))


func _process(delta: float) -> void:
	if not _world_ready:
		return

	# 1. Update follow target & visuals
	if _follow_agent_id >= 0:
		if _agents.has_agent(_follow_agent_id):
			_camera.update_follow_pos(_agents.get_agent_world_pos(_follow_agent_id))
		else:
			_follow_agent_id = -1
			_hud.set_following_agent(-1)
			_camera.stop_follow()

	var cam_pos: Vector3 = _camera.global_position
	_update_atmosphere_for_altitude(cam_pos)
	_terrain.update_lod(cam_pos, PlanetQuadtreeTerrain.MAX_MESH_UPLOADS_PER_FRAME)
	_agents.update_visuals(delta, cam_pos)
	_mechanisms.update_around(cam_pos)

	# 2. Screenshot automation state machine
	if _shot_state == "waiting_lod":
		_shot_timeout += delta
		if (_terrain.pending_job_count() == 0 and _terrain.active_lod_count() > 0) or _shot_timeout > 10.0:
			_shot_state = "capturing"
			_shot_wait_frames = 12
		return
	elif _shot_state == "capturing":
		_shot_wait_frames -= 1
		if _shot_wait_frames <= 0:
			_capture_and_quit()
		return
	elif _shot_state != "none":
		return

	# 3. Simulation step loop
	var interval: float = SPEED_INTERVALS[_speed_idx]
	if interval > 0.0 and not _busy_step and bridge.is_bridge_ready():
		_step_accum += delta
		if _step_accum >= interval:
			_step_accum = 0.0
			_do_sim_step(SPEED_TICKS[_speed_idx], interval)


func _do_sim_step(ticks: int, interval_s: float) -> void:
	_busy_step = true
	bridge.request("step", {"ticks": ticks}, func(resp: Dictionary) -> void:
		if bool(resp.get("ok", false)):
			_hud.update_status(resp.get("data", {}) as Dictionary)
		_refresh_agents_after_step(func() -> void:
			_busy_step = false
		, interval_s)
	)


func _refresh_agents_after_step(done_cb: Callable = Callable(), interval_s: float = 2.0, snap: bool = false) -> void:
	if _supports_agents_all:
		bridge.request("agents_all", {}, func(resp: Dictionary) -> void:
			if bool(resp.get("ok", false)):
				var data: Variant = resp.get("data", {})
				var arr: Array = []
				if data is Dictionary:
					arr = (data as Dictionary).get("agents", []) as Array
				elif data is Array:
					arr = data as Array
				_agents.sync_agents(arr, interval_s, snap)
				if done_cb.is_valid():
					done_cb.call()
			else:
				var err: String = String(resp.get("error", ""))
				if err.contains("unknown RPC command") or err.contains("ValueError"):
					_supports_agents_all = false
				_fallback_agents_from_overworld(done_cb, interval_s, snap)
		)
	else:
		_fallback_agents_from_overworld(done_cb, interval_s, snap)


func _fallback_agents_from_overworld(done_cb: Callable, interval_s: float, snap: bool = false) -> void:
	bridge.request("overworld", {}, func(resp: Dictionary) -> void:
		if bool(resp.get("ok", false)):
			var ov: Dictionary = resp.get("data", {}) as Dictionary
			_agents.sync_agents(ov.get("agents", []) as Array, interval_s, snap)
		if done_cb.is_valid():
			done_cb.call()
	)


func _update_atmosphere_for_altitude(cam_pos: Vector3) -> void:
	var ground_y: float = maxf(relief.height_m(cam_pos.x, cam_pos.z, 2), TerrainField.WATER_SURFACE_M)
	var alt: float = maxf(5.0, cam_pos.y - ground_y)
	if _world_env != null and _world_env.environment != null:
		# Distance fog: keep foreground/planet crisp, blend distant 260 km ocean into sky horizon
		_world_env.environment.fog_depth_begin = clampf(alt * 1.6, 900.0, 22000.0)
		_world_env.environment.fog_depth_end = clampf(maxf(alt * 4.8, 32000.0), 32000.0, 95000.0)
	if _sun != null:
		_sun.directional_shadow_max_distance = clampf(alt * 2.4, 220.0, 38000.0)


func _capture_and_quit() -> void:
	_shot_state = "done"
	var img: Image = _subviewport.get_texture().get_image()
	if img != null:
		var root_img: Image = get_viewport().get_texture().get_image()
		var out_img: Image = root_img if root_img != null else img
		var err: int = out_img.save_png(_screenshot_path)
		print("OBSERVER_SHOT=%s err=%d size=%dx%d lod_nodes=%d agents=%d" % [
			_screenshot_path, err, out_img.get_width(), out_img.get_height(),
			_terrain.active_lod_count(), _agents.count()
		])
	bridge.close_bridge()
	get_tree().quit(0)


func _unhandled_input(event: InputEvent) -> void:
	if event is InputEventKey:
		var ke := event as InputEventKey
		if ke.pressed and not ke.echo:
			if ke.keycode == KEY_ESCAPE:
				if _camera.is_following():
					_camera.stop_follow()
				else:
					_hud.hide_agent_card()
					_selected_agent_id = -1
			elif ke.keycode == KEY_F:
				var target_id: int = _selected_agent_id if _selected_agent_id >= 0 else _agents.get_first_agent_id()
				if target_id >= 0:
					_on_follow_requested(target_id)
			elif ke.keycode == KEY_SPACE:
				var next_idx: int = 1 if _speed_idx == 0 else 0
				_hud.set_speed_index(next_idx)
				_on_speed_selected(next_idx)


func _on_viewport_gui_input(event: InputEvent) -> void:
	if _camera.handle_input(event):
		return
	if event is InputEventMouseMotion:
		var mm := event as InputEventMouseMotion
		var aid: int = _agents.pick_agent_at_screen_pos(_camera, mm.position, 26.0)
		if aid >= 0:
			_hud.show_hover(mm.position, _agents.get_agent_data(aid))
		else:
			_hud.hide_hover()
	elif event is InputEventMouseButton:
		var mb := event as InputEventMouseButton
		if mb.pressed and mb.button_index == MOUSE_BUTTON_LEFT:
			var aid: int = _agents.pick_agent_at_screen_pos(_camera, mb.position, 28.0)
			if aid >= 0:
				_select_agent(aid)


func _select_agent(agent_id: int) -> void:
	_selected_agent_id = agent_id
	agent_selected.emit(agent_id)
	var summary: Dictionary = _agents.get_agent_data(agent_id)
	_hud.show_agent_loading(summary)
	var idx: int = int(summary.get("idx", -1))
	if idx >= 0 and bridge.is_bridge_ready():
		bridge.request("agent", {"agent_idx": idx}, func(resp: Dictionary) -> void:
			if bool(resp.get("ok", false)):
				_hud.show_agent_details(resp.get("data", {}) as Dictionary)
		)
