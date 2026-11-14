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
# W23: camera exposure (adapts to the rendered frame) and the climate layer.
var _exposure: ObserverExposure = ObserverExposure.new()
var _weather: ObserverWeather = ObserverWeather.new()
var _day_f: float = 1.0
var _exposure_tick: float = 0.0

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
var _stellar_flux_W_m2: float = 1361.0
var _star_T_eff_K: float = 5772.0
var _star_radius_m: float = 6.957e8
var _orbit_m: float = 1.496e11
var _events_cursor: int = 0
var _pause_menu: PauseMenu = null
var _server_failed: bool = false
var _server_log_path: String = ""

# CLI screenshot automation
var _screenshot_path: String = ""
var _step_before_shot: int = 0
var _cam_preset: String = "orbit"
var _shot_state: String = "none" # none | waiting_world | stepping | waiting_lod | capturing | done
var _shot_wait_frames: int = 0
var _shot_timeout: float = 0.0
## W24: `--shot-agent=<id>` opens that agent's card before the screenshot, so
## the card (decision explanation) can be reviewed like the rest of the HUD.
var _shot_agent_id: int = -1


func _ready() -> void:
	set_anchors_preset(Control.PRESET_FULL_RECT)
	theme = ThemeHelper.build_app_theme()
	add_to_group("observer")
	_parse_cmdline_args()

	bridge.port = 18800 + (Time.get_ticks_msec() % 300)
	add_child(bridge)
	bridge.connected.connect(_on_bridge_connected)
	bridge.rpc_error.connect(_on_bridge_error)
	bridge.disconnected.connect(_on_bridge_disconnected)

	_hud.speed_selected.connect(_on_speed_selected)
	_hud.follow_requested.connect(_on_follow_requested)
	_hud.retry_requested.connect(_on_retry_requested)
	_hud.quit_requested.connect(func() -> void: get_tree().quit(0))
	# W24: remembered hints ([hints] in user://settings.cfg).
	_hud.load_hint_state()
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
		else:
			bridge.world_seed = gc.seed
			bridge.world_size = gc.world_size
		gc.pending_world = false
	_server_log_path = _open_server_log()
	bridge.start_bridge()


## W24: the failure overlay names a log path. The bridge spawns the server with
## OS.create_process (inherited stdio), so nothing captures the server's own
## output yet: this function only reserves the path and clears it, and the log
## is written once BridgeClient routes the child's stdout/stderr into it. Until
## then the overlay says "no log file was written" and points at the client's
## own console output instead of naming an empty file.
func _open_server_log() -> String:
	var path: String = "user://godot_server.log"
	var f := FileAccess.open(path, FileAccess.WRITE)
	if f == null:
		return ""
	var abs_path: String = ProjectSettings.globalize_path(path)
	f.close()
	return abs_path


func _on_retry_requested() -> void:
	_server_failed = false
	_world_ready = false
	_hud.hide_server_failure()
	_server_log_path = _open_server_log()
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
		elif arg.begins_with("--shot-agent="):
			_shot_agent_id = int(arg.substr(13))


func _on_bridge_connected() -> void:
	# W24: the server answered, so the failure screen (if any) is stale.
	_server_failed = false
	_hud.hide_server_failure()
	# Chronicle backfill: the bridge keeps a ring of every birth/death/trade/
	# record, so the feed and the [L] history are populated from tick 0 even
	# when the client attaches to an already-running world.
	_request_events_since(0)
	bridge.request("overworld", {}, func(resp: Dictionary) -> void:
		if not bool(resp.get("ok", false)):
			return
		var ov: Dictionary = resp.get("data", {}) as Dictionary
		_init_world_from_overworld(ov)
		bridge.request("status", {}, func(st_resp: Dictionary) -> void:
			if bool(st_resp.get("ok", false)):
				var st_data: Dictionary = st_resp.get("data", {}) as Dictionary
				_hud.update_status(st_data)
				_update_sun_and_sky(st_data)
		)
	)


func _init_world_from_overworld(ov: Dictionary) -> void:
	_last_ov = ov
	_cache_star_params(ov)
	_hud.set_overworld(ov)
	field.set_from_overworld(ov)
	relief.configure(field, ov)
	_terrain.set_terrain_field(field, ov, relief)
	_camera.configure_planet(field, relief)
	_agents.configure(field, ov.get("element_symbols", []) as Array, relief)
	_agents.sync_agents(ov.get("agents", []) as Array, SPEED_INTERVALS[1], true)
	_mechanisms.configure(field, bridge, relief, _terrain)
	# W23: climate layer (optional RPC) + camera exposure.
	_weather.name = "ObserverWeather"
	$ViewportContainer/SubViewport/World3D.add_child(_weather)
	_weather.configure(field, bridge, relief)
	_exposure.reset()
	_update_sun_and_sky(ov)
	# First frame: expose the eye to the world before the player sees it.
	_measure_exposure()
	_exposure.snap()
	_update_sun_and_sky(ov)

	_apply_camera_preset(ov)
	_world_ready = true
	if _shot_agent_id >= 0:
		_select_agent(_shot_agent_id)
		# W24: `--shot-agent` must show the decision block, which only exists
		# after the server has recorded a choose_body call for this agent.
		if _shot_state == "waiting_world" and _step_before_shot <= 0:
			_step_before_shot = 20

	if _shot_state == "waiting_world":
		if _step_before_shot > 0:
			_shot_state = "stepping"
			_busy_step = true
			bridge.request("step", {"ticks": _step_before_shot}, func(sresp: Dictionary) -> void:
				_busy_step = false
				if bool(sresp.get("ok", false)):
					var sdata: Dictionary = sresp.get("data", {}) as Dictionary
					_hud.update_status(sdata)
					_update_sun_and_sky(sdata)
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

	var best_score: float = -1.0
	var best_id: int = fallback_land_id
	for ckey: Variant in cell_counts.keys():
		var ck: Vector2i = ckey as Vector2i
		var cnt: int = int(cell_counts[ck])
		var bio_bonus: float = minf(field._cell_bio(ck.x, ck.y), 500.0) * 0.01
		var score: float = float(cnt) + bio_bonus
		if score > best_score:
			best_score = score
			best_id = int(cell_first_id[ck])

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
	# W24: a bridge that never came up is not a warning, it is the whole screen.
	if msg.begins_with("Failed to launch") or msg.begins_with("Timed out connecting") \
			or msg.begins_with("Bridge not connected"):
		_show_server_failure(msg)


## Explain a dead server instead of leaving a black viewport. Paths come from
## GameConfig (the same ones BridgeClient spawns with), so the message names the
## files the client actually tried to use.
func _show_server_failure(msg: String) -> void:
	if _server_failed:
		return
	_server_failed = true
	var gc := _gc()
	# W24: the log path is only useful if it has content; see _open_server_log().
	var log_path: String = ""
	if FileAccess.file_exists("user://godot_server.log") \
			and FileAccess.get_file_as_bytes("user://godot_server.log").size() > 0:
		log_path = _server_log_path
	var info: Dictionary = {
		"error": msg,
		"port": bridge.port,
		"log": log_path,
	}
	if gc != null:
		info["server"] = String(gc.call("server_script_path"))
		info["python"] = String(gc.call("python_exe_path"))
	_hud.show_server_failure(info)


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
	_weather.update(delta, cam_pos)
	_update_exposure(delta)

	# 2. Screenshot automation state machine
	if _shot_state == "waiting_lod":
		_shot_timeout += delta
		if (_terrain.pending_job_count() == 0 and _terrain.active_lod_count() > 0) or _shot_timeout > 10.0:
			_shot_state = "capturing"
			_shot_wait_frames = 12
			# W23: let the eye settle on this framing before the shutter.
			for k: int in range(6):
				_measure_exposure()
				_exposure.update(1.0)
			_exposure.snap()
			_update_sun_and_sky(_last_ov)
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
			var sdata: Dictionary = resp.get("data", {}) as Dictionary
			_hud.update_status(sdata)
			_update_sun_and_sky(sdata)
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
	# The bridge sends the direction *toward* the star (sun_dir.y > 0 = day).
	# Lighting below uses this as the direction light arrives from, so the
	# DirectionalLight3D must point along -sun_dir. Never flip it a second time.
	sun_dir = sun_dir.normalized()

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
	# Night floor: what starlight + airglow + moonless sky leave on the ground.
	# Physical daylight is zero here; without a floor the surface is pure black
	# and no exposure can recover it (there is nothing to expose).
	var night_floor: float = 0.16
	var sun_ang_deg: float = clampf(rad_to_deg(atan2(_star_radius_m, maxf(_orbit_m, 1.0))) * 1.15, 0.28, 2.2)

	# Sun color from bridge if provided (W12), else neutral white
	var sun_col := Color(1.0, 0.98, 0.94, 1.0)
	if st.has("sun_rgb") and st["sun_rgb"] is Array and (st["sun_rgb"] as Array).size() >= 3:
		var sr: Array = st["sun_rgb"] as Array
		sun_col = Color(float(sr[0]), float(sr[1]), float(sr[2]), 1.0)

	if _sun != null:
		# Light travels from the star to the planet: the light node looks along
		# -sun_dir. sun_dir.y > 0 (star above the horizon) must mean lit ground.
		var light_dir: Vector3 = -sun_dir
		var up_v: Vector3 = Vector3.FORWARD if absf(light_dir.y) > 0.98 else Vector3.UP
		_sun.basis = Basis.looking_at(light_dir, up_v)
		_sun.light_color = sun_col
		# Sun: physical energy by day, starlight/airglow floor by night. The floor
		# is a fixed fraction of the star's own ground irradiance, so a dimmer
		# star gives a dimmer night.
		_sun.light_energy = lerpf(night_floor * eff_flux, day_sun_energy, day_f)
		_sun.visible = true
		print("SUNDBG3 dir=%s energy=%.2f day_f=%.2f exposure=%.2f" % [sun_dir, _sun.light_energy, day_f, _exposure.lighting_exposure(day_f)])
		_sun.light_specular = 0.0

	# Sky color from bridge if provided (W12), else neutral day/night modulation
	var day_horizon := Color(0.46, 0.68, 0.86, 1.0)
	if st.has("sky_rgb") and st["sky_rgb"] is Array and (st["sky_rgb"] as Array).size() >= 3:
		var skr: Array = st["sky_rgb"] as Array
		day_horizon = Color(float(skr[0]), float(skr[1]), float(skr[2]), 1.0)
	var day_top: Color = day_horizon.darkened(0.62)
	var night_horizon := Color(0.055, 0.088, 0.16, 1.0)
	var night_top := Color(0.020, 0.034, 0.070, 1.0)

	var cur_horizon: Color = night_horizon.lerp(day_horizon, day_f)
	var cur_top: Color = night_top.lerp(day_top, day_f)

	# W23: exposure is the camera's business. The sun/sky ramp above stays
	# physical; the eye (ObserverExposure) adapts to the frame it receives.
	var cam_exposure: float = _exposure.lighting_exposure(day_f)
	if _world_env != null and _world_env.environment != null:
		var env: Environment = _world_env.environment
		env.ambient_light_energy = lerpf(maxf(0.28, night_floor * 1.6), day_ambient, day_f)
		env.tonemap_exposure = cam_exposure
		env.fog_light_color = cur_horizon
		if env.sky != null and env.sky.sky_material is ProceduralSkyMaterial:
			var psm := env.sky.sky_material as ProceduralSkyMaterial
			psm.sky_top_color = cur_top
			psm.sky_horizon_color = cur_horizon
			psm.ground_horizon_color = cur_horizon.darkened(0.18)
			psm.ground_bottom_color = cur_top.darkened(0.35)
			psm.sun_angle_max = sun_ang_deg
			psm.sun_curve = 0.16
			psm.energy_multiplier = lerpf(0.32, day_sky_energy, day_f)
	_terrain.set_horizon_color(cur_horizon)
	_day_f = day_f
	print("EXPOSURE day_f=%.3f exposure=%.2f target=%.2f measured_log2=%.2f samples=%d sun_y=%.3f" % [
		day_f, _exposure.exposure(), _exposure.target(), _exposure.measured_log2(), _exposure.samples(), sun_dir.y])


## W23: read the rendered frame and let the eye adapt. The frame is sampled
## every EXPOSURE_SAMPLE_S seconds (a 32x20 grid, a few hundred pixels), and
## the Environment exposure follows the adapted value. The sun and sky keep
## their physical energies; only the camera changes.
const EXPOSURE_SAMPLE_S: float = 0.20

func _measure_exposure() -> void:
	if _subviewport == null:
		return
	var tex: ViewportTexture = _subviewport.get_texture()
	if tex == null:
		return
	var img: Image = tex.get_image()
	if img == null:
		return
	_exposure.sample_frame(img)


func _update_exposure(delta: float) -> void:
	_exposure_tick += delta
	if _exposure_tick >= EXPOSURE_SAMPLE_S:
		_exposure_tick = 0.0
		_measure_exposure()
	_exposure.update(delta)
	if _world_env != null and _world_env.environment != null:
		_world_env.environment.tonemap_exposure = _exposure.lighting_exposure(_day_f)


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
		print("OBSERVER_SHOT=%s err=%d size=%dx%d lod_nodes=%d agents=%d terrain=[%s] day_f=%.2f exposure=%.2f" % [
			_screenshot_path, err, out_img.get_width(), out_img.get_height(),
			_terrain.active_lod_count(), _agents.count(), _terrain.debug_state(),
			_day_f, _exposure.exposure()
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
			elif ke.keycode == KEY_M:
				_hud.toggle_map()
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


## W24: the bridge is a child node; its signals are connected in _ready().
## The server log path is exposed for the failure overlay and for tests.
func server_log_path() -> String:
	return _server_log_path
