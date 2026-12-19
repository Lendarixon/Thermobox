class_name ObserverLoreModal
extends PanelContainer

## Modal displaying Neural Decide-Model world score, AI-generated genesis lore,
## and dynamic narrative quest/chapter with "Next Chapter" refresh.

signal close_requested
signal refresh_requested

var _lbl_title: Label = Label.new()
var _lbl_badge: Label = Label.new()
var _lbl_planet: Label = Label.new()
var _lbl_summary: RichTextLabel = RichTextLabel.new()
var _lbl_scores: Label = Label.new()
var _lbl_quest_hdr: Label = Label.new()
var _lbl_quest: RichTextLabel = RichTextLabel.new()
var _btn_next: Button = Button.new()
var _btn_close: Button = Button.new()
var _last_data: Dictionary = {}


func _init() -> void:
	visible = false
	set_anchors_preset(Control.PRESET_CENTER)
	anchor_left = 0.5
	anchor_top = 0.5
	anchor_right = 0.5
	anchor_bottom = 0.5
	offset_left = -280
	offset_top = -210
	offset_right = 280
	offset_bottom = 210
	custom_minimum_size = Vector2(560, 420)
	add_theme_stylebox_override(
		"panel",
		ThemeHelper.make_panel_style(Color(0.05, 0.08, 0.13, 0.96), Color("#7dd3fc"), 12, 16, 14)
	)

	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 10)
	add_child(v)

	var hdr := HBoxContainer.new()
	v.add_child(hdr)
	_lbl_title.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_lbl_title.add_theme_font_size_override("font_size", 16)
	_lbl_title.add_theme_color_override("font_color", Color("#e2e8f0"))
	hdr.add_child(_lbl_title)

	_lbl_badge.add_theme_font_size_override("font_size", 11)
	_lbl_badge.add_theme_color_override("font_color", Color("#93c5fd"))
	hdr.add_child(_lbl_badge)

	_btn_close.text = "X"
	_btn_close.pressed.connect(func() -> void:
		close()
		close_requested.emit()
	)
	hdr.add_child(_btn_close)

	_lbl_planet.add_theme_font_size_override("font_size", 14)
	_lbl_planet.add_theme_color_override("font_color", Color("#63e6be"))
	v.add_child(_lbl_planet)

	_lbl_scores.add_theme_font_size_override("font_size", 11)
	_lbl_scores.add_theme_color_override("font_color", Color("#fbbf24"))
	v.add_child(_lbl_scores)

	_lbl_summary.bbcode_enabled = true
	_lbl_summary.fit_content = true
	_lbl_summary.custom_minimum_size = Vector2(0, 90)
	v.add_child(_lbl_summary)

	_lbl_quest_hdr.add_theme_font_size_override("font_size", 12)
	_lbl_quest_hdr.add_theme_color_override("font_color", Color("#93c5fd"))
	v.add_child(_lbl_quest_hdr)

	_lbl_quest.bbcode_enabled = true
	_lbl_quest.fit_content = true
	_lbl_quest.size_flags_vertical = Control.SIZE_EXPAND_FILL
	v.add_child(_lbl_quest)

	var btns := HBoxContainer.new()
	btns.alignment = BoxContainer.ALIGNMENT_END
	btns.add_theme_constant_override("separation", 8)
	v.add_child(btns)

	ThemeHelper.style_button(_btn_next, Color("#1d4d4a"), Color("#ecfeff"))
	_btn_next.pressed.connect(func() -> void:
		_btn_next.disabled = true
		_lbl_quest.text = "[color=#94a3b8]%s[/color]" % Loc.t("lore_loading")
		refresh_requested.emit()
	)
	btns.add_child(_btn_next)

	refresh_labels()


func set_lore(data: Dictionary) -> void:
	_last_data = data
	_btn_next.disabled = false
	_rebuild()


func toggle() -> bool:
	visible = not visible
	return visible


func close() -> void:
	visible = false


func _rebuild() -> void:
	if _last_data.is_empty():
		_lbl_planet.text = Loc.t("lore_loading")
		return
	var pname: String = String(_last_data.get("planet_name", "Thermobox"))
	var era: String = String(_last_data.get("era_name", ""))
	_lbl_planet.text = "%s — %s" % [pname, era] if not era.is_empty() else pname
	_lbl_badge.text = "[%s]" % String(_last_data.get("source", "offline")).to_upper()

	var sc: Dictionary = _last_data.get("neural_score", {}) as Dictionary
	if not sc.is_empty():
		_lbl_scores.text = "%s: %s %.0f | %s %.0f | %s %.0f | %s %.0f" % [
			Loc.t("lore_score_hdr"),
			Loc.t("lore_overall"), float(sc.get("overall", 0)),
			Loc.t("lore_hab"), float(sc.get("habitability", 0)),
			Loc.t("lore_drama"), float(sc.get("drama", 0)),
			Loc.t("lore_econ"), float(sc.get("economy", 0)),
		]
	_lbl_summary.text = "[color=#e2e8f0]%s[/color]" % String(_last_data.get("summary", ""))
	_lbl_quest.text = "[b][color=#fde68a]%s[/color][/b]\n[color=#cbd5e1]%s[/color]" % [
		String(_last_data.get("quest_title", "")),
		String(_last_data.get("quest_desc", "")),
	]


func refresh_labels() -> void:
	_lbl_title.text = Loc.t("lore_title")
	_lbl_quest_hdr.text = Loc.t("lore_quest_hdr")
	_btn_next.text = Loc.t("lore_next")
	if not _last_data.is_empty():
		_rebuild()
