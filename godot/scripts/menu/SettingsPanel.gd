extends Control

## Settings panel — language, window mode, render scale, vsync, volume, camera
## sensitivity. Writes straight into the GameConfig autoload and persists to
## user://settings.cfg. Used both by MainMenu (as a modal) and PauseMenu.

signal closed

var _lang_opt: OptionButton
var _fs_check: CheckBox
var _scale_slider: HSlider
var _scale_val: Label
var _vsync_check: CheckBox
var _vol_slider: HSlider
var _vol_val: Label
var _sens_slider: HSlider
var _sens_val: Label


func _ready() -> void:
	theme = ThemeHelper.build_app_theme()
	set_anchors_preset(Control.PRESET_FULL_RECT)
	_build()
	_refresh_from_config()


func _build() -> void:
	var panel := MenuUI.make_panel(460.0)
	panel.add_theme_stylebox_override("panel", ThemeHelper.make_panel_style(
		Color(0.055, 0.08, 0.125, 0.97), Color(0.20, 0.34, 0.48, 0.9), 10, 22, 18
	))
	add_child(MenuUI.make_modal(panel))

	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 12)
	panel.add_child(v)
	v.add_child(_hdr())

	var grid := GridContainer.new()
	grid.columns = 2
	grid.add_theme_constant_override("h_separation", 16)
	grid.add_theme_constant_override("v_separation", 10)
	v.add_child(grid)

	# Language
	grid.add_child(MenuUI.make_label(MenuStrings.t("language")))
	_lang_opt = OptionButton.new()
	_lang_opt.add_item("English", 0)
	_lang_opt.add_item("Русский", 1)
	_lang_opt.item_selected.connect(_on_lang_selected)
	grid.add_child(_lang_opt)

	# Fullscreen
	grid.add_child(MenuUI.make_label(MenuStrings.t("fullscreen")))
	_fs_check = CheckBox.new()
	_fs_check.toggled.connect(func(on: bool) -> void:
		GameConfig.fullscreen = on
		GameConfig.apply_display()
		GameConfig.save_settings()
	)
	grid.add_child(_fs_check)

	# Render scale
	grid.add_child(MenuUI.make_label(MenuStrings.t("render_scale")))
	var scale_row := HBoxContainer.new()
	_scale_slider = HSlider.new()
	_scale_slider.min_value = 0.35
	_scale_slider.max_value = 1.0
	_scale_slider.step = 0.05
	_scale_slider.custom_minimum_size = Vector2(180, 0)
	_scale_slider.value_changed.connect(_on_scale_changed)
	_scale_val = MenuUI.make_label("100%", 12)
	scale_row.add_child(_scale_slider)
	scale_row.add_child(_scale_val)
	grid.add_child(scale_row)

	# VSync
	grid.add_child(MenuUI.make_label(MenuStrings.t("vsync")))
	_vsync_check = CheckBox.new()
	_vsync_check.toggled.connect(func(on: bool) -> void:
		GameConfig.vsync = on
		GameConfig.apply_display()
		GameConfig.save_settings()
	)
	grid.add_child(_vsync_check)

	# Volume
	grid.add_child(MenuUI.make_label(MenuStrings.t("volume")))
	var vol_row := HBoxContainer.new()
	_vol_slider = HSlider.new()
	_vol_slider.min_value = 0.0
	_vol_slider.max_value = 1.0
	_vol_slider.step = 0.05
	_vol_slider.custom_minimum_size = Vector2(180, 0)
	_vol_slider.value_changed.connect(_on_volume_changed)
	_vol_val = MenuUI.make_label("80%", 12)
	vol_row.add_child(_vol_slider)
	vol_row.add_child(_vol_val)
	grid.add_child(vol_row)

	# Camera sensitivity
	grid.add_child(MenuUI.make_label(MenuStrings.t("cam_sens")))
	var sens_row := HBoxContainer.new()
	_sens_slider = HSlider.new()
	_sens_slider.min_value = 0.25
	_sens_slider.max_value = 3.0
	_sens_slider.step = 0.05
	_sens_slider.custom_minimum_size = Vector2(180, 0)
	_sens_slider.value_changed.connect(_on_sens_changed)
	_sens_val = MenuUI.make_label("1.00×", 12)
	sens_row.add_child(_sens_slider)
	sens_row.add_child(_sens_val)
	grid.add_child(sens_row)

	var note := MenuUI.make_label(MenuStrings.t("size_hint"), 11, Color("#6b8199"))
	note.visible = false
	v.add_child(note)

	var btns := HBoxContainer.new()
	btns.alignment = BoxContainer.ALIGNMENT_END
	btns.add_theme_constant_override("separation", 8)
	var reset_btn := MenuUI.make_button(MenuStrings.t("reset"), 130.0)
	reset_btn.pressed.connect(_on_reset)
	var back_btn := MenuUI.make_button(MenuStrings.t("back"), 130.0, Color("#243b55"))
	back_btn.pressed.connect(_close)
	btns.add_child(reset_btn)
	btns.add_child(back_btn)
	v.add_child(btns)


func _hdr() -> Label:
	var l := MenuUI.make_title(MenuStrings.t("settings"))
	l.add_theme_font_size_override("font_size", 24)
	return l


func _refresh_from_config() -> void:
	_lang_opt.select(1 if GameConfig.language == "ru" else 0)
	_fs_check.set_pressed_no_signal(GameConfig.fullscreen)
	_scale_slider.set_value_no_signal(GameConfig.render_scale)
	_scale_val.text = "%d%%" % int(round(GameConfig.render_scale * 100.0))
	_vsync_check.set_pressed_no_signal(GameConfig.vsync)
	_vol_slider.set_value_no_signal(GameConfig.volume)
	_vol_val.text = "%d%%" % int(round(GameConfig.volume * 100.0))
	_sens_slider.set_value_no_signal(GameConfig.camera_sensitivity)
	_sens_val.text = "%.2f×" % GameConfig.camera_sensitivity


func _on_lang_selected(idx: int) -> void:
	GameConfig.set_language("ru" if idx == 1 else "en")
	GameConfig.save_settings()
	# Rebuild so every label switches language immediately.
	for c: Node in get_children():
		c.queue_free()
	_build()
	_refresh_from_config()


func _on_scale_changed(v: float) -> void:
	GameConfig.render_scale = v
	_scale_val.text = "%d%%" % int(round(v * 100.0))
	GameConfig.apply_render_scale()
	GameConfig.save_settings()


func _on_volume_changed(v: float) -> void:
	GameConfig.volume = v
	_vol_val.text = "%d%%" % int(round(v * 100.0))
	# No audio buses exist yet; the value is persisted for when they do.
	AudioServer.set_bus_volume_db(0, linear_to_db(maxf(v, 0.0001)))
	GameConfig.save_settings()


func _on_sens_changed(v: float) -> void:
	GameConfig.camera_sensitivity = v
	_sens_val.text = "%.2f×" % v
	GameConfig.save_settings()


func _on_reset() -> void:
	GameConfig.set_language("en")
	GameConfig.fullscreen = false
	GameConfig.render_scale = 1.0
	GameConfig.vsync = true
	GameConfig.volume = 0.8
	GameConfig.camera_sensitivity = 1.0
	GameConfig.apply_display()
	GameConfig.save_settings()
	for c: Node in get_children():
		c.queue_free()
	_build()
	_refresh_from_config()


func _close() -> void:
	closed.emit()
	queue_free()


func _unhandled_input(event: InputEvent) -> void:
	if event is InputEventKey:
		var ke := event as InputEventKey
		if ke.pressed and not ke.echo and ke.keycode == KEY_ESCAPE:
			get_viewport().set_input_as_handled()
			_close()
