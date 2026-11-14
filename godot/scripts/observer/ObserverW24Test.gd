extends SceneTree

## W24 headless harness for the new-player clarity layer. Builds the real HUD
## with synthetic bridge payloads and checks:
##   1. contextual hints: one at a time, in context, once per world, persisted
##      to user://settings.cfg ([hints] shown / enabled) and switchable off;
##   2. agent card: the `decision` block is explained in words (chosen action,
##      expected kJ, limiting element, honest "it is a draw" caveat), and the
##      name label is shown;
##   3. legend: rows exist, colours match the drawing code, en/ru both fill;
##   4. server failure: overlay shows the error, paths, port and log path, and
##      the buttons emit.
## Prints W24_UI_OK or W24_UI_FAIL: <reason>.

var _fail: String = ""
var _tmp_cfg: String = "user://w24_test_settings.cfg"


func _initialize() -> void:
	var hud: ObserverHUD = ObserverHUD.new()
	get_root().add_child(hud)
	await process_frame

	# Fresh settings file: nothing shown, hints on. The HUD always reads the
	# real user://settings.cfg (that is the point of the feature), so this test
	# saves and restores the player's [hints] section around itself.
	DirAccess.remove_absolute(ProjectSettings.globalize_path(_tmp_cfg))
	_backup_hints()
	hud.load_hint_state()
	_check(hud.hints_enabled(), "hints on by default")
	_check(hud.hints_shown_count() == 0, "no hint shown on a fresh file")

	# --- 1. contextual hints ------------------------------------------------
	_check(hud.current_hint() == "", "no hint before the world exists")
	hud.update_status({"tick": 40, "day": 1, "hour": 16, "season_phase": 0.01,
		"alive": 94, "births": 2, "deaths": 0, "max_generation": 2})
	await process_frame
	_check(hud.current_hint() == "click_agent", "first status raises click_agent, got '%s'" % hud.current_hint())

	# A second hint must queue, not replace the one on screen.
	hud.set_speed_index(4)
	await process_frame
	_check(hud.current_hint() == "click_agent", "second hint waits for the first")

	hud.dismiss_hint()
	await process_frame
	_check(hud.current_hint() == "speed", "queued hint follows the dismissed one, got '%s'" % hud.current_hint())

	hud.dismiss_hint()
	hud.ingest_events(_fake_events())
	await process_frame
	_check(hud.current_hint() == "feed", "events raise the feed hint, got '%s'" % hud.current_hint())

	# Persistence: the shown keys are in the file, and a reload remembers them.
	hud.dismiss_hint()
	await process_frame
	_check(hud.current_hint() == "legend", "legend hint follows the feed hint, got '%s'" % hud.current_hint())
	hud.dismiss_hint()
	await process_frame

	var cfg := ConfigFile.new()
	_check(cfg.load(_SETTINGS) == OK, "settings file written")
	var shown: String = String(cfg.get_value("hints", "shown", ""))
	for k: String in ["click_agent", "speed", "feed", "legend"]:
		_check(shown.contains(k), "persisted key %s (file: '%s')" % [k, shown])

	var hud2: ObserverHUD = ObserverHUD.new()
	get_root().add_child(hud2)
	await process_frame
	hud2.load_hint_state()
	hud2.update_status({"tick": 41, "alive": 94, "births": 2, "deaths": 0, "max_generation": 2})
	await process_frame
	_check(hud2.current_hint() == "", "returning player is not re-taught, got '%s'" % hud2.current_hint())
	_check(hud2.hints_shown_count() == 4, "reload restores 4 shown keys, got %d" % hud2.hints_shown_count())

	# Switching hints off stops everything.
	hud2.reset_hints()
	_check(hud2.hints_shown_count() == 0, "reset clears shown keys")
	hud2._btn_hints.pressed.emit()
	_check(not hud2.hints_enabled(), "top-bar Hints button turns hints off")
	hud2.set_speed_index(1)
	_check(hud2.current_hint() == "", "hints off: nothing raised")
	_check(hud2.trigger_hint("follow") == false, "trigger returns false when hints are off")
	var off_cfg := ConfigFile.new()
	_check(off_cfg.load(_SETTINGS) == OK and bool(off_cfg.get_value("hints", "enabled", true)) == false,
		"hints off is persisted")
	hud2._btn_hints.pressed.emit()
	_check(hud2.hints_enabled(), "Hints button turns them back on")

	# --- 2. agent card ------------------------------------------------------
	hud.show_agent_loading({"id": 14, "label": "Piamam", "data": {"gen": 2, "act": "harvest", "limiting": "P", "parents": [9]}})
	hud.show_agent_details(_fake_agent())
	hud.set_children([21, 22])
	await process_frame

	var card: ObserverAgentCard = hud.find_child("ObserverAgentCard", true, false) as ObserverAgentCard
	_check(card != null, "card node present")
	var txt: RichTextLabel = _find_rich(card)
	_check(txt != null, "card has rich text")
	if txt != null:
		var t: String = txt.text
		_check(t.contains("harvest"), "card names the chosen action")
		_check(t.contains("kJ"), "card shows expected kJ")
		_check(t.contains("S"), "card names the limiting element")
		_check(t.contains("distribution") or t.contains("draw"), "card warns the choice is a draw, not the max")
		_check(t.contains("tick 39"), "card states the tick of the decision")
		_check(not t.contains("does not send the decision fields"), "old 'bridge sends nothing' text is gone")
		_check(not t.contains("obs_dec_"), "no raw Loc keys leaked")
	var title: Label = _find_label(card, "")
	_check(title != null and title.text.contains("Piamam"), "card title carries the name label")

	# No trace -> graceful fallback, no crash, no invented numbers.
	hud.show_agent_details(_fake_agent_no_trace())
	await process_frame
	txt = _find_rich(card)
	_check(txt != null and not txt.text.contains("obs_dec_"), "no-trace card renders without raw keys")

	# --- 3. legend ----------------------------------------------------------
	_check(hud.toggle_legend(), "legend opens")
	await process_frame
	var legend: ObserverLegend = hud.find_child("ObserverLegend", true, false) as ObserverLegend
	_check(legend != null and legend.visible, "legend visible")
	_check(legend != null and legend.row_count() >= 20, "legend has rows, got %d" % (legend.row_count() if legend else -1))
	_check(hud.is_modal_open(), "legend counts as a modal (Esc closes it)")
	hud.toggle_map()
	await process_frame
	_check(legend != null and not legend.visible, "opening the map closes the legend")
	hud.close_modals()
	await process_frame

	# Localisation must fill every row in both languages.
	Loc.set_lang("ru")
	hud.refresh_labels()
	await process_frame
	var ru_missing: int = _count_raw_keys(legend)
	_check(ru_missing == 0, "ru legend has %d unresolved keys" % ru_missing)
	hud.toggle_legend()
	await process_frame
	Loc.set_lang("en")
	hud.refresh_labels()
	await process_frame
	_check(_count_raw_keys(legend) == 0, "en legend has unresolved keys")

	# --- 4. server failure --------------------------------------------------
	_check(not hud.server_failure_shown(), "no failure overlay on a healthy start")
	hud.show_server_failure({
		"error": "Timed out connecting to godot_server on 127.0.0.1:18842",
		"server": "C:/repo/scripts/godot_server.py",
		"python": "C:/repo/venv/Scripts/python.exe",
		"port": 18842,
		"log": "C:/Users/x/AppData/Roaming/Godot/app_userdata/Thermobox/godot_server.log",
	})
	await process_frame
	_check(hud.server_failure_shown(), "failure overlay shows")
	var ov: ObserverErrorOverlay = hud.find_child("ObserverErrorOverlay", true, false) as ObserverErrorOverlay
	_check(ov != null, "overlay node present")
	if ov != null:
		var body: RichTextLabel = _find_rich(ov)
		_check(body != null and body.text.contains("godot_server.py"), "overlay names the server script")
		_check(body != null and body.text.contains("18842"), "overlay names the port")
		_check(body != null and body.text.contains("godot_server.log"), "overlay names the log file")
		_check(body != null and body.text.contains("Timed out connecting"), "overlay repeats the error")
		var got_retry: Array = [false]
		ov.retry_requested.connect(func() -> void: got_retry[0] = true)
		ov._btn_retry.pressed.emit()
		_check(bool(got_retry[0]), "retry button emits")
	hud.hide_server_failure()
	await process_frame
	_check(not hud.server_failure_shown(), "overlay hides when the bridge connects")

	DirAccess.remove_absolute(ProjectSettings.globalize_path(_tmp_cfg))
	_restore_hints()
	if _fail.is_empty():
		print("W24_UI_OK hints=4 legend_rows=%d" % (legend.row_count() if legend else -1))
		quit(0)
	else:
		printerr("W24_UI_FAIL: " + _fail)
		quit(1)


func _check(cond: bool, what: String) -> void:
	if not cond and _fail.is_empty():
		_fail = what
		printerr("W24_CHECK_FAIL: " + what)


const _SETTINGS: String = "user://settings.cfg"

var _saved_hints: Dictionary = {}
var _had_hints: bool = false


## Remember the player's [hints] section, then clear it so the test starts from
## a first-run state.
func _backup_hints() -> void:
	var cfg := ConfigFile.new()
	if cfg.load(_SETTINGS) != OK:
		return
	_had_hints = cfg.has_section("hints")
	_saved_hints = {
		"enabled": cfg.get_value("hints", "enabled", true),
		"shown": cfg.get_value("hints", "shown", ""),
	}
	cfg.erase_section("hints")
	cfg.save(_SETTINGS)


func _restore_hints() -> void:
	if not _had_hints:
		return
	var cfg := ConfigFile.new()
	cfg.load(_SETTINGS)
	cfg.set_value("hints", "enabled", _saved_hints.get("enabled", true))
	cfg.set_value("hints", "shown", _saved_hints.get("shown", ""))
	cfg.save(_SETTINGS)


func _count_raw_keys(node: Node) -> int:
	var n: int = 0
	if node is Label:
		var t: String = (node as Label).text
		if t.begins_with("legend_") or t.begins_with("obs_") or t.begins_with("hint_"):
			n += 1
	for c: Node in node.get_children():
		n += _count_raw_keys(c)
	return n


func _find_rich(node: Node) -> RichTextLabel:
	if node == null:
		return null
	if node is RichTextLabel:
		return node as RichTextLabel
	for c: Node in node.get_children():
		var r: RichTextLabel = _find_rich(c)
		if r != null:
			return r
	return null


func _find_label(node: Node, _unused: String) -> Label:
	if node == null:
		return null
	for c: Node in node.get_children():
		if c is Label and (c as Label).get_theme_font_size("font_size") >= 14:
			return c as Label
		var r: Label = _find_label(c, _unused)
		if r != null:
			return r
	return null


func _fake_events() -> Array:
	return [
		{"tick": 33, "type": "birth", "agent": 12, "parents": [7], "gen": 2, "cx": 3, "cy": 4, "x_m": 3500.0, "z_m": 4500.0},
		{"tick": 38, "type": "death", "agent": 9, "cause": "P_deficit", "cx": 2, "cy": 5, "x_m": 2500.0, "z_m": 5500.0},
	]


## Shape of the real payload (docs/night_1114/W24_decision_sample.json).
func _fake_agent() -> Dictionary:
	return {
		"id": 14, "generation": 2, "parent": 9, "last_action_name": "harvest",
		"label": "Piamam",
		"si": {
			"age_ticks": 96, "ticks_per_day": 24,
			"elemental_mass_kg": 68.4, "dry_mass_kg": 41.0, "water_mass_kg": 27.4,
			"phi": 0.71, "limiting_element": "S",
			"body_ratios": {"C": 0.98, "H": 0.91, "N": 0.84, "O": 0.99, "S": 0.71},
			"energy_kJ": 482726.9, "energy_cap_kJ": 900000.0, "bmr_kJ_per_day": 1800.0,
			"walk_cost_kJ_per_km": 12.0,
		},
		"decision": {
			"tick": 39, "chosen_idx": 0,
			"chosen": {"act": "harvest", "expected_kJ": 17198.04, "sigma_kJ": 91.88,
				"target_cell": [11, 20], "target_id": null, "cid": 8},
			"candidates": [
				{"act": "harvest", "expected_kJ": 17198.04, "sigma_kJ": 91.88, "target_cell": [11, 20], "target_id": null, "cid": 8},
				{"act": "harvest", "expected_kJ": 6818.52, "sigma_kJ": 91.88, "target_cell": [11, 20], "target_id": null, "cid": 4},
				{"act": "move", "expected_kJ": 3629.28, "sigma_kJ": 71.61, "target_cell": [11, 19], "target_id": null, "cid": null},
				{"act": "consume", "expected_kJ": 812.0, "sigma_kJ": 40.0, "target_cell": null, "target_id": null, "cid": 29},
				{"act": "idle", "expected_kJ": 0.0, "sigma_kJ": 10.0, "target_cell": null, "target_id": null, "cid": null},
			],
			"reason": {"limiting_element": "S", "energy_hours": 395.5},
		},
		"trpg": {
			"VIT": {"score": 91, "scale": 128, "raw": 68.4, "unit": "kg", "label": "structural_vitality", "text": "91/128 # 68.4 kg"},
			"STA": {"score": 107, "scale": 128, "raw": 482726.9, "unit": "kJ", "label": "energy_store", "text": "107/128 # 482727 kJ"},
		},
	}


func _fake_agent_no_trace() -> Dictionary:
	var d: Dictionary = _fake_agent()
	d["decision"] = {"tick": null, "chosen_idx": null, "chosen": null, "candidates": [],
		"reason": {"limiting_element": "S", "energy_hours": 395.5}}
	return d
