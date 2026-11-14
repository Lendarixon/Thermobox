class_name ObserverWelcome
extends PanelContainer

## First-run card for the Observer client: what the player is looking at and
## how to move the camera. Shown once per session until dismissed, and can be
## switched off entirely from the top bar ("Hints: on/off").
##
## Text lives in Loc ("obs_welcome_title" / "obs_welcome_body"); nothing here
## describes a mechanic the simulator does not have.

signal dismissed
signal disabled

var _lbl_title: Label = Label.new()
var _lbl_body: Label = Label.new()
var _btn_ok: Button = Button.new()
var _btn_off: Button = Button.new()


func _init() -> void:
	visible = false
	set_anchors_preset(Control.PRESET_CENTER)
	custom_minimum_size = Vector2(520, 0)
	offset_left = -260
	offset_top = -150
	offset_right = 260
	offset_bottom = 150
	add_theme_stylebox_override(
		"panel",
		ThemeHelper.make_panel_style(Color(0.05, 0.08, 0.13, 0.96), Color("#38bdf8"), 12, 16, 14, 2)
	)

	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 10)
	add_child(v)

	_lbl_title.add_theme_font_size_override("font_size", 16)
	_lbl_title.add_theme_color_override("font_color", Color("#7dd3fc"))
	_lbl_title.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	v.add_child(_lbl_title)

	_lbl_body.add_theme_font_size_override("font_size", 12)
	_lbl_body.add_theme_color_override("font_color", Color("#e2e8f0"))
	_lbl_body.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_lbl_body.size_flags_vertical = Control.SIZE_EXPAND_FILL
	v.add_child(_lbl_body)

	var row := HBoxContainer.new()
	row.add_theme_constant_override("separation", 8)
	v.add_child(row)

	_btn_ok.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	ThemeHelper.style_button(_btn_ok, Color("#1b4332"))
	_btn_ok.pressed.connect(func() -> void:
		visible = false
		dismissed.emit()
	)
	row.add_child(_btn_ok)

	ThemeHelper.style_button(_btn_off, Color("#334155"))
	_btn_off.pressed.connect(func() -> void:
		visible = false
		disabled.emit()
	)
	row.add_child(_btn_off)

	refresh_labels()


func show_card() -> void:
	refresh_labels()
	visible = true


func refresh_labels() -> void:
	_lbl_title.text = Loc.t("obs_welcome_title")
	_lbl_body.text = Loc.t("obs_welcome_body")
	_btn_ok.text = Loc.t("obs_welcome_ok")
	_btn_off.text = Loc.t("obs_welcome_off")
