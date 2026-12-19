extends Control

## Thermobox Observer Client (No Voxel Chunks)
## Seamless whole-planet CDLOD terrain, god camera, interpolated agents,
## near-camera mechanism patches, and minimal telemetry HUD.

signal agent_selected(agent_id: int)

const SPEED_INTERVALS: Array[float] = [0.0, 2.0, 0.5, 0.125, 0.125]
const SPEED_TICKS: Array[int] = [0, 1, 1, 1, 4]
const DAWN_STEP_TICKS: int = 4
const DEFAULT_DAY_TICKS: int = 24

const ObserverExposureScript := preload("res://scripts/observer/ObserverExposure.gd")
const ObserverDawnOverlayScript := preload("res://scripts/ui/ObserverDawnOverlay.gd")
const ObserverWeatherScript := preload("res://scripts/observer/ObserverWeather.gd")
const ObserverDepositsScript := preload("res://scripts/observer/ObserverDeposits.gd")
const ObserverStewardFXScript := preload("res://scripts/observer/ObserverStewardFX.gd")

const TOOL_COLORS: Dictionary = {
	"inspect": Color("#94a3b8"),
	"seed_nutrients": Color("#4ade80"),
	"thermal_pulse": Color("#fb923c"),
	"spawn_founder": Color("#38bdf8"),
	"reclaim": Color("#c084fc"),
}

var bridge: BridgeClient = BridgeClient.new()
var field: TerrainField = TerrainField.new()
var relief: ObserverRelief = ObserverRelief.new()
var _exposure: ObserverExposureScript = ObserverExposureScript.new()
var _weather: ObserverWeatherScript = null
var _deposits: ObserverDepositsScript = null
var _steward_fx: ObserverStewardFXScript = null
var _active_tool: String = "inspect"
var _last_sky_col: Color = Color(0.46, 0.68, 0.86, 1.0)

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
var _last_st: Dictionary = {}
var _stellar_flux_W_m2: float = 1361.0
var _star_T_eff_K: float = 5772.0
var _last_sun_dir: Vector3 = Vector3.ZERO
## --perf-log=<s>: frame-time profile of a live session (diagnostics, then quit).
var _perf_secs: float = 0.0
var _perf_t: float = 0.0
var _perf: Dictionary = {}
var _perf_frames: int = 0
var _perf_hitch: int = 0
var _perf_worst: float = 0.0
var _perf_t_launch: int = Time.get_ticks_msec()
var _perf_ready_ms: int = -1
var _perf_steps: int = 0
var _star_radius_m: float = 6.957e8
var _orbit_m: float = 1.496e11
var _events_cursor: int = 0
var _pause_menu: PauseMenu = null
var _dawn_overlay: ObserverDawnOverlayScript = null
var _is_new_world: bool = true
var _seeking_dawn: bool = false
var _dawn_elapsed_ticks: int = 0
var _dawn_prev_sun_y: float = -2.0
var _dawn_max_ticks: int = DEFAULT_DAY_TICKS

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
	add_to_group("observer")
	_parse_cmdline_args()
	_exposure.configure_camera(_camera)
	_weather = ObserverWeatherScript.new()
	$ViewportContainer/SubViewport/World3D.add_child(_weather)
	_deposits = ObserverDepositsScript.new()
	$ViewportContainer/SubViewport/World3D.add_child(_deposits)
	_steward_fx = ObserverStewardFXScript.new()
	$ViewportContainer/SubViewport/World3D.add_child(_steward_fx)

	bridge.port = 18800 + (Time.get_ticks_msec() % 300)
	add_child(bridge)
	bridge.connected.connect(_on_bridge_connected)
	bridge.rpc_error.connect(_on_bridge_error)
	bridge.disconnected.connect(_on_bridge_disconnected)

	_hud.load_hint_state()
	_hud.speed_selected.connect(_on_speed_selected)
	_hud.follow_requested.connect(_on_follow_requested)
	_hud.focus_world.connect(func(x_m: float, z_m: float) -> void:
		_follow_agent_id = -1
		_hud.set_following_agent(-1)
		_camera.stop_follow()
		_camera.jump_to(relief.sphere_pos(x_m, z_m, 2), 260.0)
	)
	_hud.focus_agent.connect(func(aid: int) -> void:
		if _agents.has_agent(aid):
			_select_agent(aid)
	)
	_hud.agent_selected.connect(func(aid: int) -> void:
		if _agents.has_agent(aid):
			_select_agent(aid)
	)
	_hud.retry_requested.connect(func() -> void:
		_hud.hide_server_failure()
		bridge.start_bridge()
	)
	_hud.quit_requested.connect(func() -> void:
		bridge.close_bridge()
		get_tree().change_scene_to_file("res://scenes/MainMenu.tscn")
	)
	_hud.tool_selected.connect(func(tool_id: String) -> void:
		_set_active_tool(tool_id)
	)
	_hud.emergency_seed_requested.connect(_on_emergency_seed)
	_hud.lore_refresh_requested.connect(func() -> void: _request_ai_lore(true))
	_hud.atlas_refresh_requested.connect(_request_atlas_data)
	_hud.orbit_requested.connect(_toggle_globe_view)
	_hud.card_closed.connect(func() -> void:
		_selected_agent_id = -1
		_agents.set_selected_agent(-1)
	)
	_camera.follow_released.connect(func() -> void:
		_follow_agent_id = -1
		_hud.set_following_agent(-1)
	)

	var vp_container: SubViewportContainer = $ViewportContainer
	vp_container.gui_input.connect(_on_viewport_gui_input)
	_subviewport.add_to_group("render_viewport")
	var gc := _gc()
	if gc != null:
		gc.apply_render_scale()

	if not _screenshot_path.is_empty():
		_shot_state = "waiting_world"
		_camera.edge_pan_enabled = false

	if gc != null and gc.pending_world:
		if not gc.load_path.is_empty():
			bridge.auto_launch_server = true
			_is_new_world = false
		else:
			bridge.world_seed = gc.seed
			bridge.world_size = gc.world_size
			_is_new_world = true
		gc.pending_world = false

	_dawn_overlay = ObserverDawnOverlayScript.new()
	add_child(_dawn_overlay)
	bridge.start_bridge()


func _open_pause() -> void:
	if _pause_menu != null:
		return
	_speed_idx = 0  # pause = stop stepping the simulation
	_pause_menu = load("res://scenes/PauseMenu.tscn").instantiate() as PauseMenu
	_pause_menu.bridge = bridge
	_pause_menu.resumed.connect(_on_pause_resumed)
	add_child(_pause_menu)


func _on_pause_resumed() -> void:
	_pause_menu = null
	_speed_idx = 1


func reload_world_from_bridge() -> void:
	# After the `load` RPC the server has replaced its session: re-read the
	# world exactly as on first connect.
	_world_ready = false
	_is_new_world = false
	_seeking_dawn = false
	if _dawn_overlay != null:
		_dawn_overlay.hide_overlay()
	_events_cursor = 0
	_on_bridge_connected()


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
		elif arg.begins_with("--perf-log="):
			_perf_secs = float(arg.substr(11))
			bridge.perf_log = true


func _on_bridge_connected() -> void:
	if _perf_secs > 0.0:
		print("PERF bridge_connected_ms=%d" % (Time.get_ticks_msec() - _perf_t_launch))
	# Chronicle backfill: the bridge keeps a ring of every birth/death/trade/
	# record, so the feed and the [L] history are populated from tick 0 even
	# when the client attaches to an already-running world.
	_request_events_since(0)
	var gc := _gc()
	if gc != null:
		bridge.request("ai_configure", gc.ai_config_dict(), func(_r: Dictionary) -> void:
			_request_ai_lore(false)
		)
	else:
		_request_ai_lore(false)
	bridge.request("overworld", {}, func(resp: Dictionary) -> void:
		if not bool(resp.get("ok", false)):
			return
		var ov: Dictionary = resp.get("data", {}) as Dictionary
		_init_world_from_overworld(ov)
		bridge.request("status", {}, func(st_resp: Dictionary) -> void:
			var st_data: Dictionary = {}
			if bool(st_resp.get("ok", false)):
				st_data = st_resp.get("data", {}) as Dictionary
				_last_st = st_data
				_hud.update_status(st_data)
				_update_sun_and_sky(st_data)
				_exposure.snap()
				if _world_env != null and _world_env.environment != null:
					_world_env.environment.tonemap_exposure = _exposure.exposure()
			var tick_now: int = int(st_data.get("tick", ov.get("tick", 0)))
			var sun_y: float = _extract_sun_y(st_data) if not st_data.is_empty() else _extract_sun_y(ov)
			if _is_new_world and tick_now == 0 and sun_y <= 0.0:
				_dawn_max_ticks = _extract_dawn_max_ticks(ov, st_data)
				_begin_dawn_seek(st_data)
			else:
				_is_new_world = false
				if _screenshot_path.is_empty() and _perf_secs <= 0.0:
					_hud.show_welcome_if_needed()
				_start_screenshot_if_needed()
		)
	)


func _init_world_from_overworld(ov: Dictionary) -> void:
	var pq: Array = [Time.get_ticks_msec()]
	_last_ov = ov
	_cache_star_params(ov)
	_hud.set_overworld(ov)
	pq.append(Time.get_ticks_msec())
	field.set_from_overworld(ov)
	pq.append(Time.get_ticks_msec())
	relief.configure(field, ov)
	pq.append(Time.get_ticks_msec())
	_terrain.set_terrain_field(field, ov, relief)
	pq.append(Time.get_ticks_msec())
	_camera.configure_planet(field, relief)
	_agents.configure(field, ov.get("element_symbols", []) as Array, relief)
	_agents.sync_agents(ov.get("agents", []) as Array, SPEED_INTERVALS[1], true)
	pq.append(Time.get_ticks_msec())
	_mechanisms.configure(field, bridge, relief, _terrain)
	if _perf_secs > 0.0:
		print("PERF init hud=%d field=%d relief=%d terrain=%d agents=%d (ms); ov_arrived_at=%d" % [pq[1]-pq[0], pq[2]-pq[1], pq[3]-pq[2], pq[4]-pq[3], pq[5]-pq[4], pq[0] - _perf_t_launch])
	if _weather != null:
		_weather.configure(field, bridge, relief, ov)
	if _deposits != null:
		_deposits.configure(field, bridge, relief, ov)
	if _weather != null:
		_weather.visible = false
	if _deposits != null:
		_deposits.visible = false
	_exposure.reset()
	_update_sun_and_sky(ov)
	_exposure.snap()
	if _world_env != null and _world_env.environment != null:
		_world_env.environment.tonemap_exposure = _exposure.exposure()

	_apply_camera_preset(ov)
	_world_ready = true
	if _perf_secs > 0.0:
		print("PERF world_ready_ms=%d" % (Time.get_ticks_msec() - _perf_t_launch))


func _start_screenshot_if_needed() -> void:
	if _shot_state != "waiting_world":
		return
	if _step_before_shot > 0:
		_shot_state = "stepping"
		_busy_step = true
		bridge.request("step", {"ticks": _step_before_shot}, func(sresp: Dictionary) -> void:
			_busy_step = false
			if bool(sresp.get("ok", false)):
				var sdata: Dictionary = sresp.get("data", {}) as Dictionary
				_hud.update_status(sdata)
				_update_sun_and_sky(sdata)
				_exposure.snap()
				if _world_env != null and _world_env.environment != null:
					_world_env.environment.tonemap_exposure = _exposure.exposure()
			_refresh_agents_after_step(func() -> void:
				_apply_camera_preset_after_step()
				_shot_state = "waiting_lod"
				_shot_timeout = 0.0
			, SPEED_INTERVALS[1], true)
		)
	else:
		_apply_camera_preset_after_step()
		_shot_state = "waiting_lod"
		_shot_timeout = 0.0


func _begin_dawn_seek(st_data: Dictionary) -> void:
	if _perf_secs > 0.0:
		print("PERF dawn_start_ms=%d" % (Time.get_ticks_msec() - _perf_t_launch))
	_seeking_dawn = true
	_dawn_elapsed_ticks = 0
	_dawn_prev_sun_y = -2.0
	if _dawn_overlay != null:
		_dawn_overlay.show_seeking(st_data, 0, _dawn_max_ticks)
	_step_toward_dawn()


func _step_toward_dawn() -> void:
	if not _seeking_dawn or not _world_ready or not bridge.is_bridge_ready():
		return
	var step_n: int = mini(DAWN_STEP_TICKS, maxi(1, _dawn_max_ticks - _dawn_elapsed_ticks))
	_busy_step = true
	var t_req: int = Time.get_ticks_msec()
	bridge.request("step", {"ticks": step_n}, func(sresp: Dictionary) -> void:
		_busy_step = false
		if _perf_secs > 0.0:
			print("PERF dawn_step rtt_ms=%d" % (Time.get_ticks_msec() - t_req))
		if not _seeking_dawn:
			return
		if not bool(sresp.get("ok", false)):
			_finish_dawn_seek(false)
			return
		_dawn_elapsed_ticks += step_n
		var sdata: Dictionary = sresp.get("data", {}) as Dictionary
		_hud.update_status(sdata)
		_update_sun_and_sky(sdata)
		_exposure.snap()
		if _world_env != null and _world_env.environment != null:
			_world_env.environment.tonemap_exposure = _exposure.exposure()
		if _dawn_overlay != null:
			_dawn_overlay.update_progress(sdata, _dawn_elapsed_ticks, _dawn_max_ticks)
		var sun_y: float = _extract_sun_y(sdata)
		# Open at local culmination: keep turning while the star is still rising
		# over the camera point; stop on the first step where its elevation no
		# longer increases (the day's highest sun). No threshold is chosen.
		var past_culmination: bool = sun_y > 0.0 and sun_y <= _dawn_prev_sun_y
		_dawn_prev_sun_y = sun_y
		if past_culmination:
			_refresh_agents_after_step(func() -> void:
				_finish_dawn_seek(true)
			, SPEED_INTERVALS[1], true)
		elif _dawn_elapsed_ticks >= _dawn_max_ticks:
			_refresh_agents_after_step(func() -> void:
				_finish_dawn_seek(false)
			, SPEED_INTERVALS[1], true)
		else:
			await get_tree().process_frame
			_step_toward_dawn()
	)


func _finish_dawn_seek(found_sunrise: bool) -> void:
	if _perf_secs > 0.0:
		print("PERF dawn_done_ms=%d ticks=%d" % [Time.get_ticks_msec() - _perf_t_launch, _dawn_elapsed_ticks])
	_seeking_dawn = false
	_is_new_world = false
	_step_accum = 0.0
	if _dawn_overlay != null:
		if found_sunrise:
			_dawn_overlay.hide_overlay()
		else:
			_dawn_overlay.show_eternal_night()
	_apply_camera_preset_after_step()
	if _screenshot_path.is_empty() and _perf_secs <= 0.0:
		_hud.show_welcome_if_needed()
	_start_screenshot_if_needed()


func _extract_sun_y(st: Dictionary) -> float:
	var sd_raw: Variant = st.get("sun_dir", null)
	if sd_raw is Array and (sd_raw as Array).size() >= 2:
		return float((sd_raw as Array)[1])
	return 1.0


func _extract_dawn_max_ticks(ov: Dictionary, st: Dictionary) -> int:
	var pl: Dictionary = ov.get("planet", {}) as Dictionary
	var params: Dictionary = pl.get("params", {}) as Dictionary
	var day_h: float = float(params.get("day_length_h", st.get("ticks_per_day", DEFAULT_DAY_TICKS)))
	return maxi(DEFAULT_DAY_TICKS, int(ceil(day_h)))


func _apply_camera_preset(ov: Dictionary) -> void:
	if _cam_preset == "orbit":
		_camera.set_orbit_preset()
	elif _cam_preset == "regional":
		_camera.set_regional_preset()
	elif _cam_preset == "globe":
		_camera.set_globe_preset()
	elif _cam_preset == "close":
		var target_pos: Vector3 = _pick_interesting_close_pos(ov)
		_camera.set_close_preset(target_pos, _last_sun_dir)
	elif _cam_preset == "flora":
		_camera.set_close_preset(_pick_flora_pos(ov), _last_sun_dir, 8.0)
	elif _cam_preset == "follow":
		var aid: int = _pick_best_land_agent_id(ov)
		if aid >= 0:
			_follow_agent_id = aid
			_selected_agent_id = aid
			_agents.set_selected_agent(aid)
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
			_agents.set_selected_agent(aid)
			_hud.set_following_agent(aid)
			_camera.start_follow(_agents.get_agent_world_pos(aid))
			_camera.snap_now()
	elif _cam_preset == "close":
		_camera.set_close_preset(_pick_interesting_close_pos(_last_ov), _last_sun_dir)
	elif _cam_preset == "flora":
		_camera.set_close_preset(_pick_flora_pos(_last_ov), _last_sun_dir, 8.0)
	elif _cam_preset == "regional":
		_camera.set_regional_preset()
	elif _cam_preset == "globe":
		_camera.set_globe_preset()


## Visibly dry land cell with the most producer biomass (sim `bio_kg`).
func _pick_flora_pos(ov: Dictionary) -> Vector3:
	var best := Vector3.ZERO
	var best_bio: float = -1.0
	var grid: Variant = ov.get("bio_kg", null)
	if not (grid is Array):
		return _pick_interesting_close_pos(ov)
	var rows: Array = grid as Array
	for y: int in range(rows.size()):
		var row: Array = rows[y] as Array
		for x: int in range(row.size()):
			if _ov_cell_is_water(ov, x, y):
				continue
			var wx: float = (float(x) + 0.5) * TerrainField.CELL_SIZE_M
			var wz: float = (float(y) + 0.5) * TerrainField.CELL_SIZE_M
			if relief.height_m(wx, wz, 1) <= TerrainField.WATER_SURFACE_M:
				continue
			var b: float = float(row[x])
			if b > best_bio:
				best_bio = b
				best = Vector3(wx, relief.height_m(wx, wz, 4), wz)
	return best if best_bio >= 0.0 else _pick_interesting_close_pos(ov)


func _ov_grid_value(grid: Variant, x: int, y: int) -> Variant:
	if grid is Array:
		var rows: Array = grid as Array
		if y >= 0 and y < rows.size() and rows[y] is Array:
			var row: Array = rows[y] as Array
			if x >= 0 and x < row.size():
				return row[x]
	return null


func _ov_cell_is_water(ov: Dictionary, cx: int, cy: int) -> bool:
	var terrain: Dictionary = ov.get("terrain", {}) as Dictionary
	var val: Variant = _ov_grid_value(terrain.get("water", null), cx, cy)
	if val != null:
		return bool(val)
	return field._cell_water(cx, cy) > 0.5


func _ov_cell_bio_kg(ov: Dictionary, cx: int, cy: int) -> float:
	var val: Variant = _ov_grid_value(ov.get("bio_kg", null), cx, cy)
	if val != null:
		return float(val)
	var tot: Variant = _ov_grid_value(ov.get("bio_total", null), cx, cy)
	if tot != null:
		return float(tot)
	return field._cell_bio(cx, cy)


func _pick_best_land_cell(ov: Dictionary) -> Dictionary:
	var recs: Array[Dictionary] = _agents.get_all_agent_records()
	var cell_agents: Dictionary = {}
	for rec: Dictionary in recs:
		var ad: Dictionary = rec.get("data", {}) as Dictionary
		if ad.has("alive") and not bool(ad["alive"]):
			continue
		var cx: int = int(ad.get("cx", ad.get("x", 0)))
		var cy: int = int(ad.get("cy", ad.get("y", 0)))
		if _ov_cell_is_water(ov, cx, cy):
			continue
		var ckey := Vector2i(cx, cy)
		if not cell_agents.has(ckey):
			cell_agents[ckey] = []
		(cell_agents[ckey] as Array).append(rec)

	if cell_agents.is_empty():
		return {}

	var best_ck := Vector2i(-1, -1)
	var best_cnt: int = -1
	var best_bio: float = -1.0
	for ckey: Variant in cell_agents.keys():
		var ck: Vector2i = ckey as Vector2i
		var cnt: int = (cell_agents[ck] as Array).size()
		var bio: float = _ov_cell_bio_kg(ov, ck.x, ck.y)
		if cnt > best_cnt or (cnt == best_cnt and bio > best_bio):
			best_cnt = cnt
			best_bio = bio
			best_ck = ck

	return {"cell": best_ck, "agents": cell_agents[best_ck] as Array}


func _pick_best_land_agent_id(ov: Dictionary) -> int:
	var picked: Dictionary = _pick_best_land_cell(ov)
	if not picked.is_empty():
		var arr: Array = picked["agents"] as Array
		if not arr.is_empty():
			return int((arr[0] as Dictionary).get("id", -1))
	return _agents.get_first_agent_id()


func _pick_interesting_close_pos(ov: Dictionary) -> Vector3:
	var picked: Dictionary = _pick_best_land_cell(ov)
	if not picked.is_empty():
		var arr: Array = picked["agents"] as Array
		var sum_pos := Vector3.ZERO
		var sum_mass: float = 0.0
		for rec_v: Variant in arr:
			var rec: Dictionary = rec_v as Dictionary
			var ad: Dictionary = rec.get("data", {}) as Dictionary
			# Bridge coordinates: cur_pos is not set until the first visual update.
			if not (ad.has("x_m") and ad.has("z_m")):
				continue
			var pos := Vector3(float(ad["x_m"]), 0.0, float(ad["z_m"]))
			var m: float = float(ad.get("mass_kg", 1.0))
			if m <= 0.0 or not is_finite(m):
				m = 1.0
			sum_pos += pos * m
			sum_mass += m
		if sum_mass > 0.0:
			var com: Vector3 = sum_pos / sum_mass
			# Frame a real body, not the empty centroid of a 1 km cell: the agent of
			# this cell nearest to the mass centre.
			var best_d: float = INF
			for rec_v2: Variant in arr:
				var ad2: Dictionary = (rec_v2 as Dictionary).get("data", {}) as Dictionary
				if not (ad2.has("x_m") and ad2.has("z_m")):
					continue
				var p2 := Vector3(float(ad2["x_m"]), 0.0, float(ad2["z_m"]))
				var d2: float = p2.distance_squared_to(com)
				if d2 < best_d and relief.height_m(p2.x, p2.z, 4) > TerrainField.WATER_SURFACE_M:
					best_d = d2
					com = p2
			com.y = relief.height_m(com.x, com.z, 4)
			if com.y > TerrainField.WATER_SURFACE_M:
				return relief.sphere_pos(com.x, com.z, 4)

	# Otherwise pick land cell with highest agent_density, tie-broken by bio_kg
	var best_x: int = -1
	var best_y: int = -1
	var best_dens: int = -1
	var best_bio: float = -1.0
	for y: int in range(field.world_h):
		for x: int in range(field.world_w):
			if _ov_cell_is_water(ov, x, y):
				continue
			# The rendered shoreline follows the relief, which can put a coastal
			# land cell under the water plane; only frame visibly dry ground.
			var cwx: float = (float(x) + 0.5) * TerrainField.CELL_SIZE_M
			var cwz: float = (float(y) + 0.5) * TerrainField.CELL_SIZE_M
			if relief.height_m(cwx, cwz, 1) <= TerrainField.WATER_SURFACE_M:
				continue
			var d_val: Variant = _ov_grid_value(ov.get("agent_density", null), x, y)
			var dens: int = int(d_val) if d_val != null else 0
			var bio: float = _ov_cell_bio_kg(ov, x, y)
			if dens > best_dens or (dens == best_dens and bio > best_bio):
				best_dens = dens
				best_bio = bio
				best_x = x
				best_y = y

	if best_x >= 0 and best_y >= 0:
		var wx: float = (float(best_x) + 0.5) * TerrainField.CELL_SIZE_M
		var wz: float = (float(best_y) + 0.5) * TerrainField.CELL_SIZE_M
		return relief.sphere_pos(wx, wz, 4)

	# No land at all: fall back to previous behavior
	var aid: int = _agents.get_first_agent_id()
	if aid >= 0:
		return _agents.get_agent_world_pos(aid)
	var fx: float = (float(field.world_w / 2) + 0.5) * TerrainField.CELL_SIZE_M
	var fz: float = (float(field.world_h / 2) + 0.5) * TerrainField.CELL_SIZE_M
	return relief.sphere_pos(fx, fz, 4)


func _on_bridge_error(msg: String) -> void:
	# Silently degrade when optional RPCs are not yet present on the server
	if msg.begins_with("agents_all failed:") or msg.begins_with("mechanisms_patch failed:") or msg.begins_with("climate_overlay failed:") or msg.begins_with("deposits failed:") or msg.begins_with("bio_grid failed:"):
		return
	push_warning("Observer Bridge Error: " + msg)
	if not _world_ready and (msg.contains("Timed out") or msg.contains("Failed to launch")):
		var gc := _gc()
		_hud.show_server_failure({
			"error": msg,
			"server": gc.server_script_path() if gc != null else "",
			"python": gc.python_exe_path() if gc != null else "",
			"port": bridge.port,
			"log": gc.server_log_path() if gc != null else "",
		})


func _on_bridge_disconnected() -> void:
	var was_ready := _world_ready
	_world_ready = false
	_seeking_dawn = false
	if _dawn_overlay != null:
		_dawn_overlay.hide_overlay()
	if was_ready and _screenshot_path.is_empty() and _perf_secs <= 0.0:
		var gc := _gc()
		_hud.show_server_failure({
			"error": Loc.t("msg_bridge_disc"),
			"server": gc.server_script_path() if gc != null else "",
			"python": gc.python_exe_path() if gc != null else "",
			"port": bridge.port,
			"log": gc.server_log_path() if gc != null else "",
		})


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
	var cur_exp: float = _exposure.update(delta)
	if _world_env != null and _world_env.environment != null:
		_world_env.environment.tonemap_exposure = cur_exp
	_update_atmosphere_for_altitude(cam_pos)

	var space_factor: float = clampf((_camera.get_cur_dist() - 2500.0) / 8000.0, 0.0, 1.0)
	_terrain.visible = true
	_agents.visible = true
	if _world_env != null and _world_env.environment != null and _world_env.environment.sky != null and _world_env.environment.sky.sky_material is ShaderMaterial:
		(_world_env.environment.sky.sky_material as ShaderMaterial).set_shader_parameter("u_space_factor", space_factor)

	var pt0: int = Time.get_ticks_usec()
	_terrain.update_lod(cam_pos, PlanetQuadtreeTerrain.MAX_MESH_UPLOADS_PER_FRAME)
	var pt1: int = Time.get_ticks_usec()
	_agents.update_visuals(delta, cam_pos, _camera.fov, cur_exp)
	var pt2: int = Time.get_ticks_usec()
	var pt3: int = Time.get_ticks_usec()
	if _weather != null:
		_weather.update(delta, cam_pos)
	var pt4: int = Time.get_ticks_usec()
	if _perf_secs > 0.0 and not _seeking_dawn:
		_perf_sample(delta, {"terrain": pt1 - pt0, "agents": pt2 - pt1, "mechanisms": pt3 - pt2, "weather": pt4 - pt3})

	if _seeking_dawn:
		return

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


func _perf_sample(delta: float, parts: Dictionary) -> void:
	if _perf_ready_ms < 0:
		_perf_ready_ms = Time.get_ticks_msec() - _perf_t_launch
	_perf_t += delta
	_perf_frames += 1
	if delta > 0.05:
		_perf_hitch += 1
		print("PERF hitch t=%.1fs %dms parts=%s" % [_perf_t, int(delta * 1000.0), str(parts)])
	_perf_worst = maxf(_perf_worst, delta)
	for k: String in parts.keys():
		var e: Array = _perf.get(k, [0.0, 0.0]) as Array
		e[0] = float(e[0]) + float(parts[k]) / 1000.0
		e[1] = maxf(float(e[1]), float(parts[k]) / 1000.0)
		_perf[k] = e
	if _perf_t >= _perf_secs:
		var line := "PERF ready_ms=%d secs=%.1f frames=%d fps=%.1f hitches>50ms=%d worst_ms=%.0f" % [_perf_ready_ms, _perf_t, _perf_frames, _perf_frames / _perf_t, _perf_hitch, _perf_worst * 1000.0]
		for k: String in _perf.keys():
			var e: Array = _perf[k] as Array
			line += " %s(avg=%.2fms max=%.0fms)" % [k, float(e[0]) / _perf_frames, float(e[1])]
		print(line)
		print("PERF nodes=%d ticks_stepped=%d agents=%d" % [get_tree().get_node_count(), _perf_steps, _agents.count()])
		bridge.close_bridge()
		get_tree().quit(0)


func _last_tick_seen() -> int:
	return int((_last_ov as Dictionary).get("tick", -1)) if _last_ov is Dictionary else -1


func _do_sim_step(ticks: int, interval_s: float) -> void:
	_busy_step = true
	_perf_steps += ticks
	bridge.request("step", {"ticks": ticks}, func(resp: Dictionary) -> void:
		if bool(resp.get("ok", false)):
			var sdata: Dictionary = resp.get("data", {}) as Dictionary
			_last_st = sdata
			_hud.update_status(sdata)
			_update_sun_and_sky(sdata)
			if _deposits != null:
				_deposits.on_sim_tick(int(sdata.get("tick", 0)))
		_refresh_agents_after_step(func() -> void:
			_busy_step = false
		, interval_s)
	)


## Pull the chronicle tail. `events_since` is inclusive of the given tick, so
## the last served tick is re-requested; the HUD de-duplicates on the bridge's
## own (tick, type, agent, who) fields. Called from the agents-refresh
## completion callback so it stays inside the step loop.


func _request_events_since(since_tick: int) -> void:
	if not bridge.is_bridge_ready():
		return
	bridge.request("events_since", {"tick": since_tick}, _on_events_since)


func _on_events_since(resp: Dictionary) -> void:
	if not bool(resp.get("ok", false)):
		return
	var data: Dictionary = resp.get("data", {}) as Dictionary
	var evs: Array = data.get("events", []) as Array
	_hud.ingest_events(evs)
	if _weather != null:
		_weather.ingest_events(evs)
	_events_cursor = int(data.get("tick", _events_cursor))
	_hud.set_children(_collect_children())


## id -> children, built from the `parents` field of `agents_all`
## (parents are not part of any single-agent RPC).
func _collect_children() -> Array:
	var out: Array = []
	if _selected_agent_id < 0:
		return out
	for rec: Dictionary in _agents.get_all_agent_records():
		var ad: Dictionary = rec.get("data", {}) as Dictionary
		var parents: Array = ad.get("parents", []) as Array
		for p: Variant in parents:
			if int(p) == _selected_agent_id:
				out.append(int(rec.get("id", -1)))
				break
	return out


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
				_request_events_since(_events_cursor)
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


func _cache_star_params(ov: Dictionary) -> void:
	var planet: Dictionary = ov.get("planet", {}) as Dictionary
	var params: Dictionary = planet.get("params", {}) as Dictionary
	var star: Dictionary = planet.get("star", ov.get("star", {})) as Dictionary
	_stellar_flux_W_m2 = float(params.get("stellar_flux_W_m2", 1361.0))
	_star_T_eff_K = float(star.get("T_eff_K", params.get("star_T_eff_K", 5772.0)))
	_star_radius_m = float(star.get("radius_m", params.get("star_radius_m", 6.957e8)))
	_orbit_m = float(params.get("orbit_m", 1.496e11))


func _update_sun_and_sky(st: Dictionary) -> void:
	if st.has("star") and st["star"] is Dictionary:
		var st_star: Dictionary = st["star"] as Dictionary
		if st_star.has("T_eff_K"):
			_star_T_eff_K = float(st_star["T_eff_K"])
	var sd_raw: Variant = st.get("sun_dir", null)
	if not (sd_raw is Array) or (sd_raw as Array).size() < 3:
		return
	var sda: Array = sd_raw as Array
	var sun_dir := Vector3(float(sda[0]), float(sda[1]), float(sda[2]))
	if sun_dir.length_squared() < 1e-6:
		sun_dir = Vector3(0.0, 1.0, 0.0)
	sun_dir = sun_dir.normalized()
	_last_sun_dir = sun_dir

	var t_day: float = clampf((sun_dir.y + 0.08) / 0.30, 0.0, 1.0)
	var day_f: float = t_day * t_day * (3.0 - 2.0 * t_day)

	# Derive lighting & exposure physically from host star flux (Earth S0 = 1361 W/m^2)
	# and visible-band luminous efficacy from T_eff_K (cooler stars emit more IR).
	var flux_rel: float = clampf(_stellar_flux_W_m2 / 1361.0, 0.05, 8.0)
	var vis_eff: float = clampf(pow(minf(_star_T_eff_K, 6800.0) / 5772.0, 1.35), 0.22, 1.15)
	var eff_flux: float = flux_rel * vis_eff
	var day_sun_energy: float = clampf(0.82 * eff_flux, 0.22, 1.55)
	var day_sky_energy: float = clampf(0.54 * eff_flux, 0.16, 0.92)
	var day_ambient: float = clampf(0.16 * sqrt(maxf(eff_flux, 0.25)), 0.10, 0.26)
	var day_exposure: float = clampf(0.76 / pow(maxf(eff_flux, 0.20), 0.28), 0.52, 1.15)
	var sun_ang_deg: float = clampf(rad_to_deg(atan2(_star_radius_m, maxf(_orbit_m, 1.0))) * 1.15, 0.28, 2.2)

	# Sun color from bridge if provided (W12), else neutral white
	var sun_col := Color(1.0, 0.98, 0.94, 1.0)
	if st.has("sun_rgb") and st["sun_rgb"] is Array and (st["sun_rgb"] as Array).size() >= 3:
		var sr: Array = st["sun_rgb"] as Array
		sun_col = Color(float(sr[0]), float(sr[1]), float(sr[2]), 1.0)

	if _sun != null:
		var light_dir: Vector3 = -sun_dir
		var up_v: Vector3 = Vector3.FORWARD if absf(light_dir.y) > 0.98 else Vector3.UP
		_sun.basis = Basis.looking_at(light_dir, up_v)
		_sun.light_color = sun_col
		_sun.light_energy = lerpf(0.0, day_sun_energy, day_f)
		_sun.visible = (sun_dir.y > -0.04)

	# Sky color from bridge if provided (W12). Night sky scatter is derived strictly
	# from `sky_rgb` × scattering fraction; if absent, night sky ambient is 0.
	var has_sky_data: bool = st.has("sky_rgb") and st["sky_rgb"] is Array and (st["sky_rgb"] as Array).size() >= 3
	var day_horizon := Color(0.46, 0.68, 0.86, 1.0)
	var night_horizon := Color(0.06, 0.10, 0.18, 1.0)
	if has_sky_data:
		var skr: Array = st["sky_rgb"] as Array
		day_horizon = Color(float(skr[0]), float(skr[1]), float(skr[2]), 1.0)
		night_horizon = (day_horizon * 0.28).lerp(Color(0.08, 0.13, 0.22, 1.0), 0.5)
	var day_top: Color = day_horizon.darkened(0.62)
	var night_top: Color = night_horizon.darkened(0.62)

	var cur_horizon: Color = night_horizon.lerp(day_horizon, day_f)
	_last_sky_col = day_horizon
	var cur_top: Color = night_top.lerp(day_top, day_f)
	var night_ambient: float = 0.55 if has_sky_data else 0.18
	var night_sky_energy: float = (0.30 * eff_flux) if has_sky_data else 0.12
	var cur_ambient: float = lerpf(night_ambient, day_ambient, day_f)
	var cur_sky_energy: float = lerpf(night_sky_energy, day_sky_energy, day_f)

	var sun_energy: float = _sun.light_energy if _sun != null else 0.0
	var sun_vis: bool = _sun != null and _sun.visible
	_exposure.update_target(sun_dir, sun_energy, sun_vis, cur_sky_energy, cur_ambient, cur_horizon, day_f)

	if _world_env != null and _world_env.environment != null:
		var env: Environment = _world_env.environment
		env.ambient_light_sky_contribution = 1.0
		env.ambient_light_energy = cur_ambient
		env.tonemap_exposure = _exposure.exposure()
		env.fog_light_color = cur_horizon
		if env.sky != null and env.sky.sky_material is ShaderMaterial:
			var sm := env.sky.sky_material as ShaderMaterial
			sm.set_shader_parameter("u_top_color", cur_top)
			sm.set_shader_parameter("u_horizon_color", cur_horizon)
			sm.set_shader_parameter("u_ground_color", cur_top.darkened(0.45))
			sm.set_shader_parameter("u_day_factor", day_f)
			sm.set_shader_parameter("u_sky_energy", maxf(cur_sky_energy, 0.35))
		elif env.sky != null and env.sky.sky_material is ProceduralSkyMaterial:
			var psm := env.sky.sky_material as ProceduralSkyMaterial
			psm.sky_top_color = cur_top
			psm.sky_horizon_color = cur_horizon
			psm.ground_horizon_color = cur_horizon.darkened(0.18)
			psm.ground_bottom_color = cur_top.darkened(0.35)
			psm.sun_angle_max = sun_ang_deg
			psm.sun_curve = 0.16
			psm.energy_multiplier = cur_sky_energy
	_terrain.set_horizon_color(cur_horizon)
	_terrain.set_sun_dir(sun_dir)


func _update_atmosphere_for_altitude(cam_pos: Vector3) -> void:
	var alt: float = maxf(5.0, cam_pos.length() - ObserverRelief.PLANET_RADIUS_M)
	if _world_env != null and _world_env.environment != null:
		_world_env.environment.fog_depth_begin = clampf(alt * 1.8, 1200.0, 32000.0)
		_world_env.environment.fog_depth_end = clampf(maxf(alt * 6.0, 45000.0), 45000.0, 140000.0)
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
				if _pause_menu != null:
					_pause_menu.queue_free()
					_pause_menu = null
					_speed_idx = 1
				elif _camera.is_following():
					_camera.stop_follow()
				elif _hud.is_modal_open():
					_hud.hide_agent_card()
					_selected_agent_id = -1
					_agents.set_selected_agent(-1)
				else:
					_open_pause()
			elif ke.keycode == KEY_H:
				_hud.toggle_legend()
			elif ke.keycode == KEY_L:
				_hud.toggle_chronicle()
			elif ke.keycode == KEY_J:
				_hud.toggle_lore()
			elif ke.keycode == KEY_K:
				_hud.toggle_atlas()
			elif ke.keycode == KEY_O:
				_toggle_globe_view()
			elif ke.keycode == KEY_M:
				_hud.toggle_map()
			elif ke.keycode == KEY_C and _weather != null:
				# Observer instrument: the cloud sheet is physically opaque (tau ~ 10
				# at 0.07 kg/m^2), so the observer chooses whether to look through it.
				_weather.show_clouds = not _weather.show_clouds
			elif ke.keycode == KEY_F:
				var target_id: int = _selected_agent_id if _selected_agent_id >= 0 else _agents.get_first_agent_id()
				if target_id >= 0:
					_on_follow_requested(target_id)
			elif ke.keycode == KEY_SPACE:
				var next_idx: int = 1 if _speed_idx == 0 else 0
				_hud.set_speed_index(next_idx)
				_on_speed_selected(next_idx)
			elif ke.keycode == KEY_1:
				_set_active_tool("inspect")
			elif ke.keycode == KEY_2:
				_set_active_tool("seed_nutrients")
			elif ke.keycode == KEY_3:
				_set_active_tool("thermal_pulse")
			elif ke.keycode == KEY_4:
				_set_active_tool("spawn_founder")
			elif ke.keycode == KEY_5:
				_set_active_tool("reclaim")


func _set_active_tool(tool_id: String) -> void:
	_active_tool = tool_id
	_hud.set_active_tool(tool_id)
	if tool_id == "inspect" and _steward_fx != null:
		_steward_fx.hide_cursor()


func _raycast_terrain(screen_pos: Vector2) -> Dictionary:
	if _camera == null or field == null:
		return {"hit": false}
	var ro: Vector3 = _camera.project_ray_origin(screen_pos)
	var rd: Vector3 = _camera.project_ray_normal(screen_pos)
	var r_sphere: float = ObserverRelief.PLANET_RADIUS_M
	var b: float = ro.dot(rd)
	var c: float = ro.dot(ro) - r_sphere * r_sphere
	var disc: float = b * b - c
	if disc < 0.0:
		return {"hit": false}
	var t_hit: float = -b - sqrt(disc)
	if t_hit <= 0.0:
		return {"hit": false}
	var hp: Vector3 = ro + rd * t_hit
	var dir: Vector3 = hp.normalized()
	var h_land: float = relief.sphere_height_m(dir, 3)
	var final_pos: Vector3 = dir * (ObserverRelief.PLANET_RADIUS_M + maxf(h_land, 0.0))
	var xz: Vector2 = relief.unit_dir_to_xz(dir)
	var cx: int = clampi(int(xz.x / TerrainField.CELL_SIZE_M), 0, maxi(0, field.world_w - 1))
	var cy: int = clampi(int(xz.y / TerrainField.CELL_SIZE_M), 0, maxi(0, field.world_h - 1))
	return {
		"hit": true,
		"pos": final_pos,
		"valid": h_land > 0.0,
		"cx": cx,
		"cy": cy,
		"x_m": xz.x,
		"z_m": xz.y,
	}


func _execute_steward_tool(tool_id: String, world_pos: Vector3) -> void:
	if not bridge.is_bridge_ready():
		return
	var gc := _gc()
	var is_sb: bool = gc.sandbox_mode if gc != null else false
	var col: Color = TOOL_COLORS.get(tool_id, Color("#38bdf8")) as Color
	var dir: Vector3 = world_pos.normalized() if world_pos.length_squared() > 1.0 else Vector3.UP
	var xz: Vector2 = relief.unit_dir_to_xz(dir)
	bridge.request("steward_action", {
		"tool": tool_id,
		"x_m": xz.x,
		"z_m": xz.y,
		"sandbox": is_sb,
	}, func(resp: Dictionary) -> void:
		if not bool(resp.get("ok", false)):
			return
		var d: Dictionary = resp.get("data", {}) as Dictionary
		var st: Dictionary = d.get("status", {}) as Dictionary
		if not st.is_empty():
			_hud.update_status(st)
		var applied: bool = bool(d.get("applied", false))
		var reason: String = String(d.get("reason", ""))
		if applied:
			if _steward_fx != null:
				_steward_fx.spawn_pulse(world_pos, col)
			_hud.show_steward_feedback(Loc.t("steward_ok_" + tool_id, [int(d.get("cx", 0)), int(d.get("cy", 0))]), true)
			if tool_id == "spawn_founder":
				_refresh_agents_after_step(Callable(), SPEED_INTERVALS[_speed_idx], true)
			elif tool_id == "seed_nutrients" or tool_id == "reclaim":
				_request_events_since(_events_cursor)
		else:
			var err_key := "steward_err_water"
			if reason == "insufficient_energy":
				err_key = "steward_err_energy"
			elif reason == "nothing_to_reclaim":
				err_key = "steward_err_empty"
			elif reason == "population_cap":
				err_key = "steward_err_cap"
			_hud.show_steward_feedback(Loc.t(err_key), false)
	)


func _toggle_globe_view() -> void:
	if _camera.get_cur_dist() > 25000.0:
		_camera.set_orbit_preset()
	else:
		_camera.set_globe_preset()


func _request_atlas_data() -> void:
	if not bridge.is_bridge_ready():
		return
	bridge.request("climate_overlay", {}, func(resp: Dictionary) -> void:
		var cl: Dictionary = resp.get("data", {}) as Dictionary if bool(resp.get("ok", false)) else {}
		_hud.set_atlas_data(_last_ov, _last_st, cl)
	)


func _request_ai_lore(refresh: bool = false) -> void:
	if not bridge.is_bridge_ready():
		return
	var gc := _gc()
	var mode: String = gc.play_mode if gc != null else "steward"
	bridge.request("ai_lore", {"refresh": refresh, "mode": mode}, func(resp: Dictionary) -> void:
		if bool(resp.get("ok", false)):
			_hud.set_lore(resp.get("data", {}) as Dictionary)
	)


func _on_emergency_seed() -> void:
	var target: Vector3 = _pick_interesting_close_pos(_last_ov)
	_execute_steward_tool("spawn_founder", target)


func _on_viewport_gui_input(event: InputEvent) -> void:
	if _camera.handle_input(event):
		if _active_tool != "inspect" and event is InputEventMouseButton:
			var mb_c := event as InputEventMouseButton
			if mb_c.pressed and mb_c.button_index == MOUSE_BUTTON_RIGHT:
				_set_active_tool("inspect")
		return
	if _active_tool != "inspect":
		if event is InputEventMouseMotion:
			var mm2 := event as InputEventMouseMotion
			var hit: Dictionary = _raycast_terrain(mm2.position)
			if bool(hit.get("hit", false)) and _steward_fx != null:
				var tcol: Color = TOOL_COLORS.get(_active_tool, Color("#38bdf8")) as Color
				_steward_fx.set_cursor(hit["pos"] as Vector3, bool(hit.get("valid", false)), tcol)
			elif _steward_fx != null:
				_steward_fx.hide_cursor()
			return
		elif event is InputEventMouseButton:
			var mb2 := event as InputEventMouseButton
			if mb2.pressed and mb2.button_index == MOUSE_BUTTON_LEFT:
				var hit2: Dictionary = _raycast_terrain(mb2.position)
				if bool(hit2.get("hit", false)):
					if bool(hit2.get("valid", false)):
						_execute_steward_tool(_active_tool, hit2["pos"] as Vector3)
					else:
						_hud.show_steward_feedback(Loc.t("steward_err_water"), false)
				return
	if event is InputEventMouseMotion:
		var mm := event as InputEventMouseMotion
		var aid: int = _agents.pick_agent_at_screen_pos(_camera, mm.position, 26.0)
		_agents.set_hovered_agent(aid)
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
	_agents.set_selected_agent(agent_id)
	_on_follow_requested(agent_id)
	agent_selected.emit(agent_id)
	var summary: Dictionary = _agents.get_agent_data(agent_id)
	_hud.show_agent_loading(summary)
	var idx: int = int(summary.get("idx", -1))
	if idx >= 0 and bridge.is_bridge_ready():
		bridge.request("agent", {"agent_idx": idx}, func(resp: Dictionary) -> void:
			if bool(resp.get("ok", false)):
				_hud.show_agent_details(resp.get("data", {}) as Dictionary)
		)


## Autoload lookup at run time: headless `--script` runs have no autoloads,
## so the GameConfig identifier must not be referenced at compile time.
func _gc() -> Node:
	var ml := Engine.get_main_loop() as SceneTree
	return ml.root.get_node_or_null("GameConfig") if ml != null else null
