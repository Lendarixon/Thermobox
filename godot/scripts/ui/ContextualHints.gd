class_name ContextualHints
extends PanelContainer

var hints_enabled: bool = true
var _shown_keys: Dictionary = {}

var _lbl_title: Label = Label.new()
var _lbl_body: Label = Label.new()
var _btn_dismiss: Button = Button.new()
var _btn_disable: Button = Button.new()


func _init() -> void:
	visible = false
	set_anchors_preset(Control.PRESET_BOTTOM_LEFT)
	offset_left = 10
	offset_top = -175
	offset_right = 330
	offset_bottom = -74
	add_theme_stylebox_override(
		"panel",
		ThemeHelper.make_panel_style(Color(0.06, 0.11, 0.17, 0.92), Color("#38bdf8"), 10, 10, 8, 2)
	)

	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 5)
	add_child(v)

	_lbl_title.add_theme_font_size_override("font_size", 12)
	_lbl_title.add_theme_color_override("font_color", Color("#7dd3fc"))
	v.add_child(_lbl_title)

	_lbl_body.add_theme_font_size_override("font_size", 10)
	_lbl_body.add_theme_color_override("font_color", Color("#e2e8f0"))
	_lbl_body.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_lbl_body.size_flags_vertical = Control.SIZE_EXPAND_FILL
	v.add_child(_lbl_body)

	var row := HBoxContainer.new()
	row.add_theme_constant_override("separation", 6)
	v.add_child(row)

	_btn_dismiss.add_theme_font_size_override("font_size", 10)
	ThemeHelper.style_button(_btn_dismiss, Color("#1b4332"))
	_btn_dismiss.pressed.connect(func() -> void: visible = false)
	row.add_child(_btn_dismiss)

	_btn_disable.add_theme_font_size_override("font_size", 10)
	ThemeHelper.style_button(_btn_disable, Color("#334155"))
	_btn_disable.pressed.connect(func() -> void:
		hints_enabled = false
		visible = false
	)
	row.add_child(_btn_disable)


func reset_hints() -> void:
	_shown_keys.clear()
	visible = false


func trigger(hint_key: String) -> void:
	if not hints_enabled or _shown_keys.has(hint_key):
		return
	_shown_keys[hint_key] = true
	_lbl_title.text = Loc.t("hint_%s_title" % hint_key)
	_lbl_body.text = Loc.t("hint_%s_body" % hint_key)
	_btn_dismiss.text = Loc.t("dismiss")
	_btn_disable.text = Loc.t("disable_hints")
	visible = true


func evaluate_state(player_data: Dictionary, status_data: Dictionary) -> void:
	if not hints_enabled:
		return
	if not _shown_keys.has("welcome"):
		trigger("welcome")
		return

	var pd: Dictionary = player_data.get("derived", {})
	var si: Dictionary = pd.get("si", {})
	var phi: float = float(si.get("phi", 1.0))
	var en_kj: float = float(si.get("energy_kJ", 999.0)) if si.get("energy_kJ", null) != null else 999.0
	var bmr_h: float = (float(si.get("bmr_kJ_per_day", 0.0)) / 24.0) if si.get("bmr_kJ_per_day", null) != null else 0.0
	var hrs: float = (en_kj / bmr_h) if bmr_h > 1e-6 else 999.0

	if not _shown_keys.has("hunger") and (phi < 0.85 or hrs < 12.0):
		trigger("hunger")
		return

	var miles: Array = player_data.get("milestones", [])
	for raw_m: Variant in miles:
		if raw_m is Dictionary:
			var typ: String = String((raw_m as Dictionary).get("type", ""))
			if not _shown_keys.has("trade") and typ == "body_trade":
				trigger("trade")
				return
			if not _shown_keys.has("death") and typ == "death":
				trigger("death")
				return

	if not _shown_keys.has("death") and int(status_data.get("deaths", 0)) > 0:
		trigger("death")
