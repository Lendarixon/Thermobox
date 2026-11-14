class_name DeathRecapModal
extends PanelContainer

signal succeed_requested
signal chronicle_requested

var _lbl_title: Label = Label.new()
var _lbl_cause: Label = Label.new()
var _lbl_summary: Label = Label.new()
var _btn_succeed: Button = Button.new()
var _btn_chronicle: Button = Button.new()


func _init() -> void:
	visible = false
	set_anchors_preset(Control.PRESET_CENTER)
	custom_minimum_size = Vector2(460, 280)
	offset_left = -230
	offset_top = -140
	offset_right = 230
	offset_bottom = 140
	add_theme_stylebox_override(
		"panel",
		ThemeHelper.make_panel_style(Color(0.09, 0.05, 0.07, 0.97), Color("#ef4444"), 12, 16, 14, 2)
	)

	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 10)
	add_child(v)

	_lbl_title.add_theme_font_size_override("font_size", 16)
	_lbl_title.add_theme_color_override("font_color", Color("#fca5a5"))
	v.add_child(_lbl_title)

	_lbl_cause.add_theme_font_size_override("font_size", 12)
	_lbl_cause.add_theme_color_override("font_color", Color("#fde68a"))
	v.add_child(_lbl_cause)

	_lbl_summary.add_theme_font_size_override("font_size", 11)
	_lbl_summary.add_theme_color_override("font_color", Color("#e2e8f0"))
	_lbl_summary.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_lbl_summary.size_flags_vertical = Control.SIZE_EXPAND_FILL
	v.add_child(_lbl_summary)

	var row := HBoxContainer.new()
	row.add_theme_constant_override("separation", 8)
	v.add_child(row)

	ThemeHelper.style_button(_btn_succeed, Color("#1b4332"))
	_btn_succeed.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_btn_succeed.pressed.connect(func() -> void: succeed_requested.emit())
	row.add_child(_btn_succeed)

	ThemeHelper.style_button(_btn_chronicle, Color("#243b55"))
	_btn_chronicle.pressed.connect(func() -> void: chronicle_requested.emit())
	row.add_child(_btn_chronicle)


func show_recap(player_data: Dictionary, cause_override: String = "") -> void:
	var lr: Dictionary = player_data.get("life_record", {})
	var pd: Dictionary = player_data.get("derived", {})
	var si: Dictionary = pd.get("si", {})
	var age_t: int = int(lr.get("age_ticks", si.get("age_ticks", 0)))
	var d: int = age_t / 24
	var h: int = age_t % 24
	var cause: String = cause_override
	if cause.is_empty():
		cause = String(lr.get("cause_of_death", lr.get("cause", "starvation / metabolic failure")))

	_lbl_title.text = Loc.t("death_title")
	_lbl_cause.text = Loc.t("death_cause", [cause])
	_lbl_summary.text = Loc.t("death_summary", [
		d, h, age_t,
		int(lr.get("max_gen", pd.get("generation", 0))),
		int(lr.get("children", 0)),
		int(player_data.get("lineage_score", 0)),
		int(lr.get("ate_count", lr.get("meals", 0))),
		int(lr.get("trades", 0)),
		int(lr.get("harvests", 0)),
	])
	_btn_succeed.text = Loc.t("death_btn_succeed")
	_btn_chronicle.text = Loc.t("death_btn_chronicle")
	visible = true
