extends SceneTree

## W15 shell self-test (headless): `godot --headless --path godot --script res://scripts/menu/MenuSmoke.gd`
## Checks that the menu scenes instantiate, the settings round-trip through
## user://settings.cfg, and the pause menu builds with a live (fake) bridge.
## Prints MENU_SMOKE_OK at the end; exits non-zero on the first failure.

var _fails: Array[String] = []


func _check(cond: bool, what: String) -> void:
	if cond:
		print("  ok   ", what)
	else:
		_fails.append(what)
		print("  FAIL ", what)


func _initialize() -> void:
	_run.call_deferred()


func _run() -> void:
	print("MENU_SMOKE start")
	# Children are added by _ready(); let one frame run so it has happened.
	await process_frame
	var cfg: Node = root.get_node_or_null("GameConfig")
	_check(cfg != null, "GameConfig autoload present")

	# Settings round-trip
	var before: String = String(cfg.language)
	cfg.set_language("ru")
	cfg.camera_sensitivity = 1.75
	cfg.render_scale = 0.65
	cfg.save_settings()
	cfg.camera_sensitivity = 1.0
	cfg.render_scale = 1.0
	cfg.load_settings()
	_check(cfg.language == "ru", "language persisted")
	_check(absf(cfg.camera_sensitivity - 1.75) < 1e-6, "camera sensitivity persisted")
	_check(absf(cfg.render_scale - 0.65) < 1e-6, "render scale persisted")
	cfg.set_language(before)
	cfg.camera_sensitivity = 1.0
	cfg.render_scale = 1.0
	cfg.save_settings()

	# Main menu scene
	var menu: Node = load("res://scenes/MainMenu.tscn").instantiate()
	root.add_child(menu)
	await process_frame
	_check(menu.get_child_count() > 0, "MainMenu builds children")
	var ref_btn := _find_button(menu, "reference")
	_check(ref_btn == null or ref_btn.visible == FileAccess.file_exists("res://../thermobox/presets.py"),
		"Reference world button visibility follows presets.py")
	_check(cfg.list_saves() is Array, "save list enumerates")

	# Settings panel scene
	var sp: Node = load("res://scenes/SettingsPanel.tscn").instantiate()
	root.add_child(sp)
	await process_frame
	_check(sp.get_child_count() > 0, "SettingsPanel builds children")
	sp.queue_free()

	# Pause menu scene with an offline bridge
	var pm: Node = load("res://scenes/PauseMenu.tscn").instantiate()
	root.add_child(pm)
	await process_frame
	_check(pm.get_child_count() > 0, "PauseMenu builds children")
	pm.queue_free()
	menu.queue_free()

	# World selection -> server args
	cfg.new_world(7, "medium")
	_check(cfg.seed == 7 and cfg.world_size == "medium" and cfg.load_path.is_empty(), "new_world sets seed/size")
	cfg.load_save("user://saves/x.npz")
	_check(cfg.server_extra_args() == PackedStringArray(["--log", cfg.server_log_path(), "--load", "user://saves/x.npz"]), "load_save -> --load arg")
	# A preset goes to the server by NAME (--preset), never as a copied seed/size:
	# thermobox/presets.py is the single source of the preset's data.
	cfg.new_world(2, "small", "reference")
	_check(cfg.server_extra_args() == PackedStringArray(["--log", cfg.server_log_path(), "--preset", "reference"]), "preset -> --preset arg")
	cfg.new_world(7, "small")
	_check(cfg.server_extra_args() == PackedStringArray(["--log", cfg.server_log_path()]), "plain world -> no extra args")

	if _fails.is_empty():
		print("MENU_SMOKE_OK")
		quit(0)
	else:
		print("MENU_SMOKE_FAIL ", _fails)
		quit(1)


func _find_button(n: Node, text: String) -> Button:
	if n is Button and String((n as Button).text).to_lower().contains(text):
		return n as Button
	for c: Node in n.get_children():
		var r := _find_button(c, text)
		if r != null:
			return r
	return null
