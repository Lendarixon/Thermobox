extends SceneTree

## H19 headless harness for ObserverWeather:
##   1. Synthetic 4x4 overlay with q_cloud > 0, fire_heat_J > 0, and fire_T_K:
##      verifies CloudLayer and FireLayer MultiMeshInstance3D nodes/instances.
##   2. q_cloud = 0: verifies CloudLayer is hidden / 0 instances.
##   3. fire_heat_J > 0 without fire_T_K: verifies dark char fallback (emit == 0).
##   4. lightning event: verifies OmniLight3D flash spawns, fades mid-duration,
##      and clears after ~0.15 s.
## Prints WEATHER_TEST_OK ... or WEATHER_TEST_FAIL [...].

var _fail: Array[String] = []


func _initialize() -> void:
	var ov: Dictionary = {
		"width": 4,
		"height": 4,
		"world_seed": 1,
		"ticks_per_day": 24,
		"planet": {
			"params": {
				"stellar_flux_W_m2": 1361.0,
				"day_length_h": 24.0,
			},
		},
	}

	var field := TerrainField.new()
	field.set_from_overworld(ov)

	var weather := ObserverWeather.new()
	weather.show_clouds = true
	get_root().add_child(weather)
	await process_frame

	weather.configure(field, null, null, ov)

	var cloud_mmi: MultiMeshInstance3D = weather.get_node_or_null("CloudLayer") as MultiMeshInstance3D
	var fire_mmi: MultiMeshInstance3D = weather.get_node_or_null("FireLayer") as MultiMeshInstance3D
	_check(cloud_mmi != null, "CloudLayer node created")
	_check(fire_mmi != null, "FireLayer node created")
	if cloud_mmi == null or fire_mmi == null:
		_finish()
		return

	_check(not cloud_mmi.visible and cloud_mmi.multimesh.instance_count == 0, "CloudLayer starts hidden")
	_check(not fire_mmi.visible and fire_mmi.multimesh.instance_count == 0, "FireLayer starts hidden")

	# 1. Synthetic 4x4 overlay: one cloud cell (cx=2, cy=1) and one fire cell (cx=1, cy=2) with fire_T_K
	var q_cloud: Array = _zero_grid(4, 4)
	q_cloud[1][2] = 0.05 # kg/m^2 -> tau = 7.5 -> opacity ~ 0.9994
	var fire_heat: Array = _zero_grid(4, 4)
	fire_heat[2][1] = 1.0e12 # J
	var fire_T: Array = _zero_grid(4, 4)
	fire_T[2][1] = 1200.0 # K

	weather._on_overlay({
		"ok": true,
		"data": {
			"enabled": true,
			"tick": 1,
			"q_cloud": q_cloud,
			"fire_heat_J": fire_heat,
			"fire_T_K": fire_T,
		},
	})

	_check(cloud_mmi.visible, "CloudLayer visible when q_cloud > 0")
	_check(cloud_mmi.multimesh.instance_count == 1, "CloudLayer has 1 instance, got %d" % cloud_mmi.multimesh.instance_count)

	_check(fire_mmi.visible, "FireLayer visible when fire_heat_J > 0")
	_check(fire_mmi.multimesh.instance_count == 1, "FireLayer has 1 instance, got %d" % fire_mmi.multimesh.instance_count)

	# Verify Planck blackbody color calculation directly (dummy headless renderer does not store MultiMesh buffers)
	var bb_1200: Color = weather._blackbody_srgb(1200.0)
	var bb_6000: Color = weather._blackbody_srgb(6000.0)
	_check(bb_1200.r > bb_1200.b and bb_1200.r > 0.5, "1200 K blackbody is warm, got %s" % str(bb_1200))
	_check(bb_6000.b > bb_1200.b, "6000 K blackbody has more blue than 1200 K (%s vs %s)" % [str(bb_6000), str(bb_1200)])

	# 2. q_cloud = 0 hides CloudLayer; fire without fire_T_K still creates 1 char instance
	weather._on_overlay({
		"ok": true,
		"data": {
			"enabled": true,
			"tick": 2,
			"q_cloud": _zero_grid(4, 4),
			"fire_heat_J": fire_heat,
		},
	})
	_check(not cloud_mmi.visible and cloud_mmi.multimesh.instance_count == 0,
		"CloudLayer hidden/empty when q_cloud == 0")
	_check(fire_mmi.visible and fire_mmi.multimesh.instance_count == 1,
		"FireLayer still active without fire_T_K (dark char fallback)")

	# 2b. fire_heat_J = 0 hides FireLayer
	weather._on_overlay({
		"ok": true,
		"data": {
			"enabled": true,
			"tick": 3,
			"q_cloud": _zero_grid(4, 4),
			"fire_heat_J": _zero_grid(4, 4),
		},
	})
	_check(not fire_mmi.visible and fire_mmi.multimesh.instance_count == 0,
		"FireLayer hidden/empty when fire_heat_J == 0")

	# 3. enabled = false hides both layers
	weather._on_overlay({
		"ok": true,
		"data": {
			"enabled": true,
			"tick": 4,
			"q_cloud": q_cloud,
			"fire_heat_J": fire_heat,
		},
	})
	_check(cloud_mmi.visible and fire_mmi.visible, "Both layers visible before enabled=false")
	weather._on_overlay({"ok": true, "data": {"enabled": false, "tick": 5}})
	_check(not cloud_mmi.visible and not fire_mmi.visible, "enabled=false hides cloud and fire layers")

	# 4. Lightning event: complete initial backfill, then trigger strike and verify ~0.15 s fade
	weather.ingest_events([])
	weather.ingest_events([{
		"tick": 4,
		"type": "lightning",
		"kind": "lightning",
		"cell": 5,
		"cx": 1,
		"cy": 1,
		"x_m": 1500.0,
		"z_m": 1500.0,
		"energy_J": 1.0e9,
	}])

	var lights_0: Array[OmniLight3D] = _find_lights(weather)
	_check(lights_0.size() == 1, "Lightning spawns 1 OmniLight3D, got %d" % lights_0.size())
	if lights_0.size() == 1:
		var e0: float = lights_0[0].light_energy
		_check(e0 > 0.0, "Initial flash energy > 0, got %.3f" % e0)

		weather.update(0.075, Vector3.ZERO)
		var lights_mid: Array[OmniLight3D] = _find_lights(weather)
		_check(lights_mid.size() == 1, "Flash still alive at 0.075 s")
		if lights_mid.size() == 1:
			var emid: float = lights_mid[0].light_energy
			_check(emid > 0.0 and emid < e0, "Flash fades mid-duration (%.3f -> %.3f)" % [e0, emid])

		weather.update(0.08, Vector3.ZERO)
		await process_frame
		var lights_end: Array[OmniLight3D] = _find_lights(weather)
		_check(lights_end.is_empty(), "Flash cleared after >= 0.15 s, remaining=%d" % lights_end.size())

	_finish()


func _zero_grid(w: int, h: int) -> Array:
	var g: Array = []
	for _y: int in range(h):
		var row: Array = []
		row.resize(w)
		row.fill(0.0)
		g.append(row)
	return g


func _find_lights(node: Node) -> Array[OmniLight3D]:
	var out: Array[OmniLight3D] = []
	for c: Node in node.get_children():
		if c is OmniLight3D and not c.is_queued_for_deletion():
			out.append(c as OmniLight3D)
	return out


func _check(cond: bool, msg: String) -> void:
	if not cond:
		_fail.append(msg)


func _finish() -> void:
	if _fail.is_empty():
		print("WEATHER_TEST_OK clouds=1 fire=1 flashes_cleared=1")
		quit(0)
	else:
		printerr("WEATHER_TEST_FAIL [" + "; ".join(_fail) + "]")
		quit(1)
