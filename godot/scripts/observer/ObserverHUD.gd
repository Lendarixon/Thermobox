class_name ObserverHUD
extends Control

## Minimal Observer HUD with top telemetry/speed bar, hover action badge,
## and clickable Agent Card. Exposes hooks for downstream UI expansion.

signal speed_selected(speed_idx: int)
signal follow_requested(agent_id: int)
signal card_closed

const SPEED_NAMES: Array[String] = ["||", "1x", "4x", "16x", "64x"]

var _top_bar: PanelContainer = PanelContainer.new()
var _top_hbox: HBoxContainer = HBoxContainer.new()
var _lbl_time: Label = Label.new()
var _lbl_pop: Label = Label.new()
var _lbl_follow: Label = Label.new()
var _speed_btns: Array[Button] = []
var _btn_lang: Button = Button.new()

var _hover_pill: PanelContainer = PanelContainer.new()
var _lbl_hover: Label = Label.new()

var _agent_card: PanelContainer = PanelContainer.new()
var _lbl_card_title: Label = Label.new()
var _lbl_card_body: RichTextLabel = RichTextLabel.new()
var _btn_follow: Button = Button.new()
var _btn_card_close: Button = Button.new()
var _card_agent_id: int = -1

var _last_status: Dictionary = {}


func _ready() -> void:
	set_anchors_preset(Control.PRESET_FULL_RECT)
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	_build_top_bar()
	_build_hover_pill()
	_build_agent_card()
	set_speed_index(1)


func _tr(en: String, ru: String) -> String:
	return ru if Loc.lang == "ru" else en


func _build_top_bar() -> void:
	_top_bar.set_anchors_preset(Control.PRESET_TOP_WIDE)
	_top_bar.offset_left = 10
	_top_bar.offset_top = 8
	_top_bar.offset_right = -10
	_top_bar.offset_bottom = 46
	_top_bar.add_theme_stylebox_override(
		"panel",
		ThemeHelper.make_panel_style(Color(0.05, 0.08, 0.13, 0.84), Color(0.28, 0.45, 0.64, 0.62), 8, 12, 6)
	)
	add_child(_top_bar)

	_top_hbox.add_theme_constant_override("separation", 12)
	_top_bar.add_child(_top_hbox)

	_lbl_time.text = Loc.t("day_hour", [0, 0, 0])
	_top_hbox.add_child(_lbl_time)

	var sep1 := VSeparator.new()
	_top_hbox.add_child(sep1)

	var speed_box := HBoxContainer.new()
	speed_box.add_theme_constant_override("separation", 4)
	_top_hbox.add_child(speed_box)
	for i: int in range(SPEED_NAMES.size()):
		var btn := Button.new()
		btn.text = SPEED_NAMES[i]
		btn.toggle_mode = true
		var idx: int = i
		btn.pressed.connect(func() -> void:
			set_speed_index(idx)
			speed_selected.emit(idx)
		)
		speed_box.add_child(btn)
		_speed_btns.append(btn)

	var sep2 := VSeparator.new()
	_top_hbox.add_child(sep2)

	_lbl_pop.text = "Alive: 0  |  Births: 0  |  Deaths: 0"
	_top_hbox.add_child(_lbl_pop)

	var spacer := Control.new()
	spacer.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	spacer.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_top_hbox.add_child(spacer)

	_lbl_follow.visible = false
	_lbl_follow.add_theme_color_override("font_color", Color("#63e6be"))
	_top_hbox.add_child(_lbl_follow)

	_btn_lang.text = Loc.lang.to_upper()
	_btn_lang.pressed.connect(func() -> void:
		Loc.toggle_lang()
		_btn_lang.text = Loc.lang.to_upper()
		if not _last_status.is_empty():
			update_status(_last_status)
	)
	_top_hbox.add_child(_btn_lang)


func _build_hover_pill() -> void:
	_hover_pill.visible = false
	_hover_pill.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_hover_pill.add_theme_stylebox_override(
		"panel",
		ThemeHelper.make_panel_style(Color(0.04, 0.06, 0.10, 0.88), Color(0.38, 0.62, 0.82, 0.72), 6, 8, 4)
	)
	add_child(_hover_pill)
	_lbl_hover.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_hover_pill.add_child(_lbl_hover)


func _build_agent_card() -> void:
	_agent_card.visible = false
	_agent_card.set_anchors_preset(Control.PRESET_TOP_RIGHT)
	_agent_card.offset_left = -330
	_agent_card.offset_top = 56
	_agent_card.offset_right = -10
	_agent_card.offset_bottom = 320
	_agent_card.add_theme_stylebox_override(
		"panel",
		ThemeHelper.make_panel_style(Color(0.05, 0.08, 0.13, 0.92), Color(0.32, 0.52, 0.72, 0.78), 8, 12, 10)
	)
	add_child(_agent_card)

	var vbox := VBoxContainer.new()
	vbox.add_theme_constant_override("separation", 8)
	_agent_card.add_child(vbox)

	var hdr := HBoxContainer.new()
	vbox.add_child(hdr)
	_lbl_card_title.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_lbl_card_title.add_theme_font_size_override("font_size", 14)
	hdr.add_child(_lbl_card_title)

	_btn_card_close.text = "X"
	_btn_card_close.pressed.connect(func() -> void:
		hide_agent_card()
		card_closed.emit()
	)
	hdr.add_child(_btn_card_close)

	_lbl_card_body.bbcode_enabled = true
	_lbl_card_body.fit_content = false
	_lbl_card_body.size_flags_vertical = Control.SIZE_EXPAND_FILL
	vbox.add_child(_lbl_card_body)

	var btn_row := HBoxContainer.new()
	btn_row.add_theme_constant_override("separation", 8)
	vbox.add_child(btn_row)

	_btn_follow.text = _tr("Follow [F]", "Следить [F]")
	_btn_follow.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_btn_follow.pressed.connect(func() -> void:
		if _card_agent_id >= 0:
			follow_requested.emit(_card_agent_id)
	)
	btn_row.add_child(_btn_follow)


func set_speed_index(idx: int) -> void:
	for i: int in range(_speed_btns.size()):
		_speed_btns[i].set_pressed_no_signal(i == idx)


func update_status(st: Dictionary) -> void:
	_last_status = st
	var tick: int = int(st.get("tick", 0))
	var day: int = tick / 24
	var hour: int = tick % 24
	_lbl_time.text = Loc.t("day_hour", [day, hour, tick])

	var alive: int = int(st.get("alive", 0))
	var births: int = int(st.get("births", 0))
	var deaths: int = int(st.get("deaths", 0))
	_lbl_pop.text = _tr(
		"Alive: %d  |  Births: %d  |  Deaths: %d",
		"Живых: %d  |  Рождений: %d  |  Смертей: %d"
	) % [alive, births, deaths]


func set_following_agent(agent_id: int) -> void:
	if agent_id < 0:
		_lbl_follow.visible = false
	else:
		_lbl_follow.visible = true
		_lbl_follow.text = _tr("Follow #%d [Esc]", "Слежение #%d [Esc]") % agent_id


func show_hover(screen_pos: Vector2, summary: Dictionary) -> void:
	if summary.is_empty():
		_hover_pill.visible = false
		return
	var ad: Dictionary = summary.get("data", {}) as Dictionary
	var aid: int = int(summary.get("id", -1))
	var act: String = String(ad.get("last_action_name", ad.get("action", "idle")))
	var lim: String = String(ad.get("limiting", "?"))
	_lbl_hover.text = "#%d • %s • %s" % [aid, act, lim]
	_hover_pill.visible = true
	_hover_pill.position = screen_pos + Vector2(14, -26)


func hide_hover() -> void:
	_hover_pill.visible = false


func show_agent_loading(summary: Dictionary) -> void:
	var ad: Dictionary = summary.get("data", {}) as Dictionary
	_card_agent_id = int(summary.get("id", -1))
	var gen: int = int(ad.get("generation", 0))
	_lbl_card_title.text = Loc.t("agent_title", [_card_agent_id, gen])
	_lbl_card_body.text = Loc.t("agent_loading", [_card_agent_id])
	_btn_follow.text = _tr("Follow [F]", "Следить [F]")
	_agent_card.visible = true


func show_agent_details(agent_data: Dictionary) -> void:
	var aid: int = int(agent_data.get("id", _card_agent_id))
	var gen: int = int(agent_data.get("generation", 0))
	_card_agent_id = aid
	_lbl_card_title.text = Loc.t("agent_title", [aid, gen])

	var derived: Dictionary = agent_data.get("derived", agent_data) as Dictionary
	var age: int = int(derived.get("age", agent_data.get("age", 0)))
	var pos: Array = derived.get("pos", [0, 0]) as Array
	var act: String = String(derived.get("last_action_name", derived.get("action", "idle")))
	var lim: String = String(derived.get("limiting", "?"))
	var phi: float = float(derived.get("phi", 1.0))
	var mass: float = float(derived.get("mass_kg", derived.get("body_mass_kg", 0.0)))

	var trpg: Dictionary = derived.get("trpg", {}) as Dictionary
	var vit_txt: String = String((trpg.get("VIT", {}) as Dictionary).get("text", "—"))
	var sta_txt: String = String((trpg.get("STA", {}) as Dictionary).get("text", "—"))

	var lines: Array[String] = [
		_tr("Age: %dh  |  Cell: (%s, %s)", "Возраст: %dч  |  Клетка: (%s, %s)") % [age, str(pos[0]) if pos.size() > 0 else "0", str(pos[1]) if pos.size() > 1 else "0"],
		_tr("Action: %s", "Действие: %s") % act,
		_tr("Limiting: %s (phi=%.3f)", "Лимит: %s (phi=%.3f)") % [lim, phi],
		_tr("Body mass: %.2f kg", "Масса тела: %.2f кг") % mass,
		"VIT: " + vit_txt,
		"STA: " + sta_txt,
	]
	_lbl_card_body.text = "\n".join(lines)
	_agent_card.visible = true


func hide_agent_card() -> void:
	_agent_card.visible = false
	_card_agent_id = -1


func get_top_bar_hbox() -> HBoxContainer:
	return _top_hbox
