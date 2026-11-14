class_name PauseMenu
extends CanvasLayer

## Pause menu (W15). Added by Observer.gd on Esc (patch in W15_report.md).
##
## Resume / Save / Load / Settings / Main menu. Save and Load go through the
## bridge RPC `save` / `load` (thermobox/godot_bridge.py), so the simulation
## state is written by Python, never by GDScript. The scene is built in code so
## it has no layout coupling to Observer.tscn.

signal resumed
signal main_menu_requested

const SETTINGS_SCENE := "res://scenes/SettingsPanel.tscn"

var bridge: BridgeClient = null

var _root: Control
var _status: Label
var _save_name: LineEdit
var _saves_list: VBoxContainer
var _saves_box: VBoxContainer
var _busy: bool = false


func _ready() -> void:
	layer = 40
	process_mode = Node.PROCESS_MODE_ALWAYS
	_root = Control.new()
	_root.theme = ThemeHelper.build_app_theme()
	_root.set_anchors_preset(Control.PRESET_FULL_RECT)
	add_child(_root)

	var dim := ColorRect.new()
	dim.color = Color(0.0, 0.0, 0.0, 0.62)
	dim.set_anchors_preset(Control.PRESET_FULL_RECT)
	_root.add_child(dim)

	var panel := MenuUI.make_panel(440.0)
	panel.add_theme_stylebox_override("panel", ThemeHelper.make_panel_style(
		Color(0.055, 0.08, 0.125, 0.97), Color(0.20, 0.34, 0.48, 0.9), 10, 22, 18
	))
	_root.add_child(MenuUI.center(panel))  # center() returns the container

	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 10)
	panel.add_child(v)

	var hdr := MenuUI.make_title(MenuStrings.t("pause_title"))
	hdr.add_theme_font_size_override("font_size", 26)
	v.add_child(hdr)

	var resume_btn := MenuUI.make_button(MenuStrings.t("resume"), 380.0, Color("#1d4d4a"))
	resume_btn.pressed.connect(_resume)
	v.add_child(resume_btn)

	# --- save row
	var save_row := HBoxContainer.new()
	save_row.add_theme_constant_override("separation", 6)
	_save_name = LineEdit.new()
	_save_name.text = GameConfig.default_save_name()
	_save_name.custom_minimum_size = Vector2(250, 34)
	save_row.add_child(_save_name)
	var save_btn := MenuUI.make_button(MenuStrings.t("save"), 120.0)
	save_btn.pressed.connect(_on_save)
	save_row.add_child(save_btn)
	v.add_child(save_row)

	# --- load list (collapsible)
	var load_btn := MenuUI.make_button(MenuStrings.t("load_game"), 380.0)
	load_btn.pressed.connect(_toggle_load)
	v.add_child(load_btn)

	_saves_box = VBoxContainer.new()
	_saves_box.visible = false
	v.add_child(_saves_box)
	var scroll := ScrollContainer.new()
	scroll.custom_minimum_size = Vector2(380, 180)
	scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	_saves_box.add_child(scroll)
	_saves_list = VBoxContainer.new()
	_saves_list.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	scroll.add_child(_saves_list)

	var settings_btn := MenuUI.make_button(MenuStrings.t("settings"), 380.0)
	settings_btn.pressed.connect(_open_settings)
	v.add_child(settings_btn)

	var menu_btn := MenuUI.make_button(MenuStrings.t("main_menu"), 380.0, Color("#3a2230"))
	menu_btn.pressed.connect(_on_main_menu)
	v.add_child(menu_btn)

	_status = MenuUI.make_label("", 12, Color("#fbbf24"))
	_status.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_status.custom_minimum_size = Vector2(380, 0)
	v.add_child(_status)

	if bridge == null or not bridge.is_bridge_ready():
		_set_status(MenuStrings.t("bridge_offline"))
		save_btn.disabled = true
		load_btn.disabled = true


func _set_status(txt: String, col: Color = Color("#fbbf24")) -> void:
	_status.text = txt
	_status.add_theme_color_override("font_color", col)


# ---------------------------------------------------------------- actions

func _resume() -> void:
	resumed.emit()
	queue_free()


func _on_save() -> void:
	if _busy or bridge == null or not bridge.is_bridge_ready():
		return
	var name := _save_name.text.strip_edges()
	if name.is_empty():
		name = GameConfig.default_save_name()
	if name.ends_with(GameConfig.SAVE_EXT):
		name = name.trim_suffix(GameConfig.SAVE_EXT)
	var abs_path := ProjectSettings.globalize_path(GameConfig.SAVES_DIR.path_join(name + GameConfig.SAVE_EXT))
	_busy = true
	_set_status("…")
	bridge.request("save", {"path": abs_path}, func(resp: Dictionary) -> void:
		_busy = false
		if bool(resp.get("ok", false)):
			var saved := String(resp.get("path", abs_path))
			_set_status(MenuStrings.t("saved_to") % saved.get_file(), Color("#7ee2b8"))
		else:
			_set_status(MenuStrings.t("save_failed") % String(resp.get("error", "?")), Color("#f87171"))
	)


func _toggle_load() -> void:
	_saves_box.visible = not _saves_box.visible
	if _saves_box.visible:
		_refresh_saves()


func _refresh_saves() -> void:
	for c: Node in _saves_list.get_children():
		c.queue_free()
	var saves: Array = GameConfig.list_saves()
	if saves.is_empty():
		_saves_list.add_child(MenuUI.make_label(MenuStrings.t("no_saves") % GameConfig.SAVES_DIR, 12, Color("#6b8199")))
		return
	for s: Dictionary in saves:
		var b := Button.new()
		b.text = "%s  ·  %s  ·  %s" % [String(s["name"]), MenuUI.fmt_time(int(s["mtime"])), MenuUI.fmt_bytes(int(s["size"]))]
		b.alignment = HORIZONTAL_ALIGNMENT_LEFT
		b.custom_minimum_size = Vector2(370, 34)
		ThemeHelper.style_button(b, Color("#16233a"))
		var path := String(s["path"])
		b.pressed.connect(func() -> void: _on_load(path))
		_saves_list.add_child(b)


func _on_load(path: String) -> void:
	if _busy or bridge == null or not bridge.is_bridge_ready():
		return
	var abs_path := ProjectSettings.globalize_path(path)
	_busy = true
	_set_status("…")
	bridge.request("load", {"path": abs_path}, func(resp: Dictionary) -> void:
		_busy = false
		if bool(resp.get("ok", false)):
			_set_status(MenuStrings.t("loaded") % path.get_file(), Color("#7ee2b8"))
			# The Observer re-reads the world on `world_reloaded` (patch in the report).
			if is_inside_tree():
				get_tree().call_group("observer", "reload_world_from_bridge")
		else:
			_set_status(MenuStrings.t("load_failed") % String(resp.get("error", "?")), Color("#f87171"))
	)


func _open_settings() -> void:
	var inst: Node = load(SETTINGS_SCENE).instantiate()
	_root.add_child(inst)


func _on_main_menu() -> void:
	main_menu_requested.emit()
	if bridge != null:
		bridge.close_bridge()
	get_tree().paused = false
	get_tree().change_scene_to_file("res://scenes/MainMenu.tscn")


func _unhandled_input(event: InputEvent) -> void:
	if event is InputEventKey:
		var ke := event as InputEventKey
		if ke.pressed and not ke.echo and ke.keycode == KEY_ESCAPE:
			get_viewport().set_input_as_handled()
			_resume()
