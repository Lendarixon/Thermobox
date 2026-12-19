extends Control

## Main menu — the project's main scene.
##
## New world (seed + size), Reference world (thermobox/presets.py, button hidden
## when the preset file is absent), Load (user://saves/*.npz), Settings, Credits,
## Quit. Choosing a world writes it into the GameConfig autoload and switches to
## Observer.tscn; the Observer starts the Python server with those parameters.

const OBSERVER_SCENE := "res://scenes/Observer.tscn"
const RPG_SCENE := "res://scenes/Main.tscn"
const SETTINGS_SCENE := "res://scenes/SettingsPanel.tscn"
const PRESETS_PY := "res://../thermobox/presets.py"
const CREDITS_TXT := "res://assets/CREDITS_CC0.txt"

## Sizes offered for a new world. These are the two values the server has been
## run with (docs/night_1114, scripts/godot_server.py default "small"); the menu
## does not invent a third.
const SIZES: Array[String] = ["small", "medium"]

var _seed_edit: LineEdit
var _size_opt: OptionButton
var _agents_opt: OptionButton
var _mode_opt: OptionButton
var _ref_btn: Button
var _load_btn: Button
var _saves_panel: PanelContainer
var _saves_list: VBoxContainer
var _credits_panel: PanelContainer
var _compass_panel: PanelContainer
var _compass_list: VBoxContainer
var _status: Label
var _busy: bool = false
var _shot_path: String = ""
var _rebuilding: bool = false


func _ready() -> void:
	theme = ThemeHelper.build_app_theme()
	set_anchors_preset(Control.PRESET_FULL_RECT)
	add_child(MenuUI.make_backdrop())
	_build()
	_parse_cmdline()
	_refresh_saves()
	_refresh_language()
	# A language change is applied by rebuilding the menu (see _on_settings_closed).
	GameConfig.language_changed.connect(_on_language_changed)
	# `--world`: switch to the Observer right away (with or without a shot;
	# build_release.py --verify and --perf-log use it). Deferred, so the scene
	# tree is ready for change_scene_to_file().
	if _has_world_arg():
		_start_world_from_args.call_deferred()
	elif not _shot_path.is_empty():
		_take_shot.call_deferred()


## True when the command line asks for a running world rather than a menu shot.
func _has_world_arg() -> bool:
	for arg: String in OS.get_cmdline_user_args():
		if arg == "--world" or arg.begins_with("--world="):
			return true
	return false


## `--world [--seed=N --size=S] [--preset=NAME]`: the same thing the menu buttons
## do, driven from the command line. The Observer keeps the rest of the
## screenshot arguments (--screenshot / --step-before-shot / --cam).
func _start_world_from_args() -> void:
	var p_seed := _read_seed()
	var p_size := SIZES[maxi(0, _size_opt.selected)]
	var p_preset := ""
	var p_blocks := _agents_opt.selected == 1
	var p_sandbox := _mode_opt.selected == 1
	for arg: String in OS.get_cmdline_user_args():
		if arg.begins_with("--seed=") and arg.substr(7).is_valid_int():
			p_seed = int(arg.substr(7))
		elif arg.begins_with("--size=") and arg.substr(7) in SIZES:
			p_size = arg.substr(7)
		elif arg.begins_with("--preset="):
			p_preset = arg.substr(9)
		elif arg.begins_with("--world="):
			p_preset = arg.substr(8)
		elif arg == "--blocks":
			p_blocks = true
		elif arg == "--sandbox":
			p_sandbox = true
	GameConfig.new_world(p_seed, p_size, p_preset, p_blocks, p_sandbox)
	_go()


func _parse_cmdline() -> void:
	# Same user-arg convention as Observer.gd: `-- --seed=N --size=small`.
	for arg: String in OS.get_cmdline_user_args():
		if arg.begins_with("--seed="):
			_seed_edit.text = arg.substr(7)
		elif arg.begins_with("--size="):
			var s := arg.substr(7)
			for i in SIZES.size():
				if SIZES[i] == s:
					_size_opt.select(i)
		elif arg == "--blocks":
			_agents_opt.select(1)
		elif arg == "--sandbox":
			_mode_opt.select(1)
		elif arg.begins_with("--screenshot="):
			_shot_path = arg.substr(13)


# ---------------------------------------------------------------- layout

func _build() -> void:
	var margin := MarginContainer.new()
	margin.set_anchors_preset(Control.PRESET_FULL_RECT)
	margin.add_theme_constant_override("margin_left", 72)
	margin.add_theme_constant_override("margin_top", 56)
	margin.add_theme_constant_override("margin_right", 72)
	margin.add_theme_constant_override("margin_bottom", 40)
	add_child(margin)

	var cols := HBoxContainer.new()
	cols.add_theme_constant_override("separation", 64)
	cols.alignment = BoxContainer.ALIGNMENT_CENTER
	margin.add_child(cols)

	# --- left: title + world selection
	var left := VBoxContainer.new()
	left.add_theme_constant_override("separation", 14)
	left.custom_minimum_size = Vector2(300, 0)
	left.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	cols.add_child(left)

	var title := MenuUI.make_title(MenuStrings.t("title"))
	left.add_child(title)
	var sub := MenuUI.make_label(MenuStrings.t("subtitle"), 14, Color("#8fb3c9"))
	left.add_child(sub)
	var spacer := Control.new()
	spacer.custom_minimum_size = Vector2(0, 18)
	left.add_child(spacer)

	# New world: seed row
	var seed_row := HBoxContainer.new()
	seed_row.add_theme_constant_override("separation", 8)
	seed_row.add_child(MenuUI.make_label(MenuStrings.t("seed"), 13, Color("#cfe3f0")))
	_seed_edit = LineEdit.new()
	_seed_edit.text = "1"
	_seed_edit.custom_minimum_size = Vector2(120, 34)
	_seed_edit.alignment = HORIZONTAL_ALIGNMENT_RIGHT
	seed_row.add_child(_seed_edit)
	var rnd := MenuUI.make_button(MenuStrings.t("random"), 110.0, Color("#1f3a56"))
	rnd.pressed.connect(_on_random_seed)
	seed_row.add_child(rnd)
	left.add_child(seed_row)

	# Size row
	var size_row := HBoxContainer.new()
	size_row.add_theme_constant_override("separation", 8)
	size_row.add_child(MenuUI.make_label(MenuStrings.t("size"), 13, Color("#cfe3f0")))
	_size_opt = OptionButton.new()
	_size_opt.custom_minimum_size = Vector2(140, 34)
	for s in SIZES:
		_size_opt.add_item(MenuStrings.t("size_" + s))
	left.add_child(size_row)
	size_row.add_child(_size_opt)

	# Agents mode row (fixed actions vs evolving blocks programs)
	var agents_box := VBoxContainer.new()
	agents_box.add_theme_constant_override("separation", 4)
	agents_box.add_child(MenuUI.make_label(MenuStrings.t("agents_mode"), 13, Color("#cfe3f0")))
	_agents_opt = MenuUI.make_option_button(
		[MenuStrings.t("agents_fixed"), MenuStrings.t("agents_blocks")],
		260.0,
		MenuStrings.t("agents_mode_tip")
	)
	agents_box.add_child(_agents_opt)
	left.add_child(agents_box)

	# Game mode row (Steward vs Sandbox vs RPG)
	var mode_box := VBoxContainer.new()
	mode_box.add_theme_constant_override("separation", 4)
	mode_box.add_child(MenuUI.make_label(MenuStrings.t("game_mode"), 13, Color("#cfe3f0")))
	_mode_opt = MenuUI.make_option_button(
		[MenuStrings.t("mode_steward"), MenuStrings.t("mode_sandbox"), MenuStrings.t("mode_rpg")],
		260.0,
		MenuStrings.t("game_mode_tip")
	)
	mode_box.add_child(_mode_opt)
	left.add_child(mode_box)

	var new_btn := MenuUI.make_button(MenuStrings.t("new_world"), 260.0, Color("#1d4d4a"))
	new_btn.pressed.connect(_on_new_world)
	left.add_child(new_btn)

	var curate_btn := MenuUI.make_button(MenuStrings.t("curate_world"), 260.0, Color("#1e3a5f"))
	curate_btn.tooltip_text = MenuStrings.t("curate_tip")
	curate_btn.pressed.connect(_on_curate_world)
	left.add_child(curate_btn)

	_ref_btn = MenuUI.make_button(MenuStrings.t("reference"), 260.0, Color("#23304a"))
	_ref_btn.tooltip_text = MenuStrings.t("reference_tip")
	_ref_btn.pressed.connect(_on_reference_world)
	# In a release the preset table travels inside the .pck (export_presets.cfg
	# include_filter), so a missing res://../thermobox/presets.py does not mean
	# the server lacks presets — it always ships thermobox/presets.py.
	_ref_btn.visible = GameConfig.is_release or FileAccess.file_exists(PRESETS_PY)
	left.add_child(_ref_btn)

	_load_btn = MenuUI.make_button(MenuStrings.t("load"), 260.0)
	_load_btn.pressed.connect(_toggle_saves)
	left.add_child(_load_btn)

	var settings_btn := MenuUI.make_button(MenuStrings.t("settings"), 260.0)
	settings_btn.pressed.connect(_open_settings)
	left.add_child(settings_btn)

	var credits_btn := MenuUI.make_button(MenuStrings.t("credits"), 260.0)
	credits_btn.pressed.connect(_toggle_credits)
	left.add_child(credits_btn)

	var quit_btn := MenuUI.make_button(MenuStrings.t("quit"), 260.0, Color("#3a2230"))
	quit_btn.pressed.connect(_on_quit)
	left.add_child(quit_btn)

	_status = MenuUI.make_label("", 12, Color("#fbbf24"))
	left.add_child(_status)

	# --- right: saves list (hidden until Load) / credits
	var right := VBoxContainer.new()
	right.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	right.add_theme_constant_override("separation", 12)
	cols.add_child(right)

	_saves_panel = MenuUI.make_panel(420.0)
	_saves_panel.visible = false
	_saves_panel.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	right.add_child(_saves_panel)
	var sv := VBoxContainer.new()
	sv.add_theme_constant_override("separation", 8)
	_saves_panel.add_child(sv)
	sv.add_child(MenuUI.make_label(MenuStrings.t("load"), 15, Color("#cfe3f0")))
	var scroll := ScrollContainer.new()
	scroll.custom_minimum_size = Vector2(400, 380)
	scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	sv.add_child(scroll)
	_saves_list = VBoxContainer.new()
	_saves_list.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_saves_list.add_theme_constant_override("separation", 6)
	scroll.add_child(_saves_list)

	_credits_panel = MenuUI.make_panel(420.0)
	_credits_panel.visible = false
	_credits_panel.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	right.add_child(_credits_panel)
	var cv := VBoxContainer.new()
	cv.add_theme_constant_override("separation", 10)
	_credits_panel.add_child(cv)
	cv.add_child(MenuUI.make_label(MenuStrings.t("credits_title"), 15, Color("#cfe3f0")))
	var credits := RichTextLabel.new()
	credits.bbcode_enabled = true
	credits.fit_content = true
	credits.custom_minimum_size = Vector2(390, 0)
	credits.text = _credits_text()
	cv.add_child(credits)

	_compass_panel = MenuUI.make_panel(440.0)
	_compass_panel.visible = false
	_compass_panel.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	right.add_child(_compass_panel)
	var cmv := VBoxContainer.new()
	cmv.add_theme_constant_override("separation", 8)
	_compass_panel.add_child(cmv)
	cmv.add_child(MenuUI.make_label(MenuStrings.t("compass_title"), 15, Color("#63e6be")))
	_compass_list = VBoxContainer.new()
	_compass_list.add_theme_constant_override("separation", 6)
	cmv.add_child(_compass_list)


func _credits_text() -> String:
	var lines: Array[String] = []
	lines.append("[b]" + MenuStrings.t("credits_assets") + "[/b]")
	lines.append("[color=#7f9ab3]https://quaternius.com/ — CC0 1.0 Universal[/color]")
	var raw := ""
	if FileAccess.file_exists(CREDITS_TXT):
		raw = FileAccess.get_file_as_string(CREDITS_TXT)
	if not raw.is_empty():
		lines.append("")
		lines.append("[color=#9fb3c8]" + raw.strip_edges().replace("\n", "\n") + "[/color]")
	lines.append("")
	lines.append(MenuStrings.t("credits_engine"))
	lines.append(MenuStrings.t("credits_sim"))
	lines.append(MenuStrings.t("credits_font"))
	lines.append("[color=#6b8199]Python runtime bundled with the Windows build (runtime/).[/color]")
	return "\n".join(lines)


func _refresh_language() -> void:
	# Titles are built once; a language change is applied by rebuilding the menu.
	pass


# ---------------------------------------------------------------- actions

func _on_random_seed() -> void:
	# A seed the user can type back in. Uses the OS RNG, not the sim's generator.
	_seed_edit.text = str(randi() % 1000000)


func _read_seed() -> int:
	var t := _seed_edit.text.strip_edges()
	if t.is_valid_int():
		return int(t)
	return 0


func _on_new_world() -> void:
	if _busy:
		return
	var m_idx := _mode_opt.selected
	GameConfig.play_mode = "rpg" if m_idx == 2 else ("sandbox" if m_idx == 1 else "steward")
	GameConfig.new_world(_read_seed(), SIZES[maxi(0, _size_opt.selected)], "", _agents_opt.selected == 1, m_idx == 1)
	_go()


func _on_curate_world() -> void:
	if _busy:
		return
	_status.text = MenuStrings.t("curating")
	var base_s := _read_seed()
	var sz := SIZES[maxi(0, _size_opt.selected)]
	var py := GameConfig.python_exe_path()
	var repo := ProjectSettings.globalize_path("res://").simplify_path().trim_suffix("/").get_base_dir()
	var code := "import sys, json; sys.path.insert(0, r'%s'); from thermobox.neural_curator import curate_best_seed; print(json.dumps(curate_best_seed(%d, 4, '%s')))" % [repo, base_s, sz]
	var out: Array = []
	var rc := OS.execute(py, ["-c", code], out, true)
	if rc == 0 and not out.is_empty():
		var raw_line := String(out[0]).strip_edges().split("\n")[-1].strip_edges()
		var parsed: Variant = JSON.parse_string(raw_line)
		if parsed is Dictionary:
			var cands: Array = (parsed as Dictionary).get("candidates", []) as Array
			if not cands.is_empty():
				_show_compass(cands)
				_status.text = ""
				return
	_on_new_world()


func _show_compass(cands: Array) -> void:
	_saves_panel.visible = false
	_credits_panel.visible = false
	_compass_panel.visible = true
	for c: Node in _compass_list.get_children():
		c.queue_free()
	for raw: Variant in cands:
		if not (raw is Dictionary):
			continue
		var cd: Dictionary = raw as Dictionary
		var sc: Dictionary = cd.get("score", {}) as Dictionary
		var s_id: int = int(cd.get("seed", 1))
		var b := Button.new()
		b.text = "Seed %d · Score %.0f/100 (%s)\nStar %d K · T %.1f K · %s · Life: %s" % [
			s_id,
			float(sc.get("overall", 0.0)),
			String(sc.get("verdict", "viable")),
			int(cd.get("star_T_eff_K", 5772)),
			float(cd.get("mean_T_K", 285.0)),
			String(cd.get("solvent", "H2O")),
			String(cd.get("life_element", "C")),
		]
		b.alignment = HORIZONTAL_ALIGNMENT_LEFT
		b.custom_minimum_size = Vector2(410, 52)
		ThemeHelper.style_button(b, Color("#162a3d"))
		b.pressed.connect(func() -> void:
			_seed_edit.text = str(s_id)
			_on_new_world()
		)
		_compass_list.add_child(b)


func _on_reference_world() -> void:
	if _busy:
		return
	var m_idx := _mode_opt.selected
	GameConfig.play_mode = "rpg" if m_idx == 2 else ("sandbox" if m_idx == 1 else "steward")
	# The preset's seed/size/flags live in thermobox/presets.py; the menu cannot
	# read Python, so it hands the preset NAME to GameConfig and the server
	# resolves it (`--preset`, which overrides --seed/--size/--flags). The seed
	# and size below are only the label shown by describe_world(); the server
	# ignores them for a preset world.
	GameConfig.new_world(2, "small", "reference", false, m_idx == 1)
	_go()


func _go() -> void:
	_busy = true
	_status.text = MenuStrings.t("starting")
	var target_scene := RPG_SCENE if GameConfig.play_mode == "rpg" else OBSERVER_SCENE
	get_tree().change_scene_to_file(target_scene)


func _toggle_saves() -> void:
	_saves_panel.visible = not _saves_panel.visible
	_credits_panel.visible = false
	_compass_panel.visible = false
	if _saves_panel.visible:
		_refresh_saves()


func _toggle_credits() -> void:
	_credits_panel.visible = not _credits_panel.visible
	_saves_panel.visible = false
	_compass_panel.visible = false


func _refresh_saves() -> void:
	for c: Node in _saves_list.get_children():
		c.queue_free()
	var saves: Array = GameConfig.list_saves()
	if saves.is_empty():
		_saves_list.add_child(MenuUI.make_label(MenuStrings.t("no_saves") % GameConfig.SAVES_DIR, 12, Color("#6b8199")))
		_load_btn.disabled = false
		return
	for s: Dictionary in saves:
		var b := Button.new()
		var tick_txt := ""
		if int(s["tick"]) >= 0:
			tick_txt = "  ·  %s %d" % [MenuStrings.t("tick"), int(s["tick"])]
		b.text = "%s\n%s  ·  %s%s" % [
			String(s["name"]),
			MenuUI.fmt_time(int(s["mtime"])),
			MenuUI.fmt_bytes(int(s["size"])),
			tick_txt,
		]
		b.alignment = HORIZONTAL_ALIGNMENT_LEFT
		b.custom_minimum_size = Vector2(390, 46)
		ThemeHelper.style_button(b, Color("#16233a"))
		var path := String(s["path"])
		b.pressed.connect(func() -> void: _on_load_save(path))
		_saves_list.add_child(b)


func _on_load_save(path: String) -> void:
	if _busy:
		return
	GameConfig.load_save(path)
	_go()


func _open_settings() -> void:
	var inst: Node = load(SETTINGS_SCENE).instantiate()
	add_child(inst)
	if inst.has_signal("closed"):
		inst.connect("closed", _on_settings_closed)


func _on_language_changed(_code: String) -> void:
	_on_settings_closed()


func _on_settings_closed() -> void:
	# Language may have changed: rebuild the menu labels in the new language.
	if _rebuilding:
		return
	_rebuilding = true
	for c: Node in get_children():
		if c is MarginContainer or c is TextureRect:
			c.queue_free()
	await get_tree().process_frame
	add_child(MenuUI.make_backdrop())
	_build()
	_refresh_saves()
	_rebuilding = false


func _on_quit() -> void:
	get_tree().quit(0)


## `-- --screenshot=<abs.png> [--panel=load|credits|settings] [--lang=ru]`:
## wait a few frames for layout, optionally open a panel, save the window, quit.
## Same convention as Observer.gd's screenshot automation.
##
## `-- --world [--seed=N --size=S] [--preset=NAME] --screenshot=<abs.png>`:
## instead of shooting the menu, start that world and let Observer.tscn take the
## screenshot (--step-before-shot / --cam are read by the Observer). This is how
## scripts/build_release.py --verify proves the exported exe runs its bundled
## server and renders a world.
func _take_shot() -> void:
	# Collect first: set_language() rebuilds this menu, which re-reads the args.
	var panel := ""
	var lang := ""
	for arg: String in OS.get_cmdline_user_args():
		if arg.begins_with("--panel="):
			panel = arg.substr(8)
		elif arg.begins_with("--lang="):
			lang = arg.substr(7)
	if not lang.is_empty() and lang != GameConfig.language:
		GameConfig.set_language(lang)
		await get_tree().process_frame
		await get_tree().process_frame
	if not panel.is_empty():
		if panel == "load":
			_toggle_saves()
		elif panel == "credits":
			_toggle_credits()
		elif panel == "settings":
			_open_settings()
	for i in 10:
		await get_tree().process_frame
	var img := get_viewport().get_texture().get_image()
	var err := img.save_png(_shot_path)
	print("MENU_SHOT=%s err=%d size=%dx%d" % [_shot_path, err, img.get_width(), img.get_height()])
	get_tree().quit(0)
