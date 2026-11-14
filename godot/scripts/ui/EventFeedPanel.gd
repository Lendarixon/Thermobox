class_name EventFeedPanel
extends PanelContainer

signal event_clicked(cx: int, cy: int)

const MAX_LETTERS: int = 6

var _lbl_hdr: Label = Label.new()
var _list: VBoxContainer = VBoxContainer.new()
var _letters: Array[Dictionary] = []
var _seen_keys: Dictionary = {}
var _last_gen: int = -1
var _shortage_warned: bool = false
var _energy_warned: bool = false


func _init() -> void:
	set_anchors_preset(Control.PRESET_TOP_RIGHT)
	grow_horizontal = Control.GROW_DIRECTION_BEGIN
	offset_left = -255
	offset_top = 116
	offset_right = -10
	custom_minimum_size = Vector2(245, 0)
	add_theme_stylebox_override(
		"panel",
		ThemeHelper.make_panel_style(Color(0.05, 0.08, 0.13, 0.72), Color(0.24, 0.39, 0.55, 0.55), 9, 8, 6)
	)

	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 4)
	add_child(v)

	_lbl_hdr.add_theme_font_size_override("font_size", 11)
	_lbl_hdr.add_theme_color_override("font_color", Color("#cbd5e1"))
	v.add_child(_lbl_hdr)

	_list.add_theme_constant_override("separation", 3)
	v.add_child(_list)

	_rebuild_ui()


func reset_feed() -> void:
	_letters.clear()
	_seen_keys.clear()
	_last_gen = -1
	_shortage_warned = false
	_energy_warned = false
	_rebuild_ui()


func ingest_state(player_data: Dictionary, status_data: Dictionary) -> void:
	var pd: Dictionary = player_data.get("derived", {})
	var pos: Array = pd.get("pos", [0, 0])
	var px: int = int(pos[0]) if pos.size() >= 2 else 0
	var py: int = int(pos[1]) if pos.size() >= 2 else 0

	# 1. Generation change
	var gen: int = int(pd.get("generation", 0))
	if _last_gen >= 0 and gen > _last_gen:
		_push_letter("gen_%d" % gen, 1, Loc.t("ev_gen", [gen]), px, py)
	_last_gen = gen

	# 2. Limiting element / low energy warnings
	var si: Dictionary = pd.get("si", {})
	var phi: float = float(si.get("phi", 1.0))
	var lim: String = String(si.get("limiting_element", ""))
	if phi < 0.78 and not _shortage_warned and not lim.is_empty():
		_shortage_warned = true
		_push_letter("short_%s_%d" % [lim, int(player_data.get("tick", 0))], 2, Loc.t("ev_shortage", [lim, phi]), px, py)
	elif phi >= 0.88:
		_shortage_warned = false

	var en_kj: float = float(si.get("energy_kJ", 0.0)) if si.get("energy_kJ", null) != null else 0.0
	var bmr_h: float = (float(si.get("bmr_kJ_per_day", 0.0)) / 24.0) if si.get("bmr_kJ_per_day", null) != null else 0.0
	if bmr_h > 1e-6:
		var hrs: float = en_kj / bmr_h
		if hrs < 6.0 and not _energy_warned:
			_energy_warned = true
			_push_letter("low_en_%d" % int(player_data.get("tick", 0)), 3, Loc.t("ev_low_energy", [hrs]), px, py)
		elif hrs >= 10.0:
			_energy_warned = false

	# 3. Milestones from player_data & status_data
	var miles: Array = []
	for m: Variant in player_data.get("milestones", []):
		miles.append(m)
	for m2: Variant in status_data.get("recent_milestones", []):
		miles.append(m2)

	for raw_m: Variant in miles:
		if not (raw_m is Dictionary):
			continue
		var md: Dictionary = raw_m as Dictionary
		var t_val: int = int(md.get("tick", 0))
		var typ: String = String(md.get("type", ""))
		var ag: int = int(md.get("agent", -1))
		var detail: Variant = md.get("detail", {})
		var dd: Dictionary = detail if detail is Dictionary else {}
		var cx: int = int(dd.get("x", px))
		var cy: int = int(dd.get("y", py))
		var key: String = "%d_%s_%d" % [t_val, typ, ag]
		if _seen_keys.has(key):
			continue
		match typ:
			"birth":
				var g_b: int = int(dd.get("generation", 1))
				_push_letter(key, 1, Loc.t("ev_birth", [ag, g_b]), cx, cy)
			"death":
				var cause: String = String(dd.get("cause", "starve"))
				var is_pl: bool = ag == int(pd.get("id", -999))
				_push_letter(key, 3 if is_pl else 2, Loc.t("ev_death", [ag, cause]), cx, cy)
			"body_trade":
				var partner: int = int(dd.get("partner", dd.get("other", dd.get("target", -1))))
				var t_txt: String = Loc.t("ev_trade", [ag, partner]) if partner >= 0 else ("Trade: #%d" % ag if Loc.lang == "en" else "Обмен: #%d" % ag)
				_push_letter(key, 1, t_txt, cx, cy)
			"player_succession":
				_push_letter(key, 2, Loc.t("death_succeeded"), cx, cy)

	_rebuild_ui()


func _push_letter(key: String, level: int, text: String, cx: int, cy: int) -> void:
	if _seen_keys.has(key):
		return
	_seen_keys[key] = true
	_letters.push_front({
		"key": key,
		"level": level,
		"text": text,
		"x": cx,
		"y": cy,
	})
	while _letters.size() > MAX_LETTERS:
		_letters.pop_back()


func _rebuild_ui() -> void:
	_lbl_hdr.text = Loc.t("feed_title")
	for c: Node in _list.get_children():
		c.queue_free()

	if _letters.is_empty():
		var empty_l := Label.new()
		empty_l.text = Loc.t("feed_empty")
		empty_l.add_theme_font_size_override("font_size", 10)
		empty_l.add_theme_color_override("font_color", Color("#64748b"))
		_list.add_child(empty_l)
		return

	for i: int in range(_letters.size()):
		var item: Dictionary = _letters[i]
		var lvl: int = int(item.get("level", 1))
		var bg := Color("#162336")
		var fg := Color("#cbd5e1")
		if lvl == 2:
			bg = Color("#452b12")
			fg = Color("#fde68a")
		elif lvl >= 3:
			bg = Color("#4c161b")
			fg = Color("#fecaca")

		var row := HBoxContainer.new()
		row.add_theme_constant_override("separation", 3)
		_list.add_child(row)

		var btn := Button.new()
		btn.text = String(item.get("text", ""))
		btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		btn.clip_text = true
		btn.alignment = HORIZONTAL_ALIGNMENT_LEFT
		btn.add_theme_font_size_override("font_size", 10)
		ThemeHelper.style_button(btn, bg, fg)
		var tx: int = int(item.get("x", 0))
		var ty: int = int(item.get("y", 0))
		btn.pressed.connect(func() -> void: event_clicked.emit(tx, ty))
		row.add_child(btn)

		var xbtn := Button.new()
		xbtn.text = "×"
		xbtn.custom_minimum_size = Vector2(20, 0)
		xbtn.add_theme_font_size_override("font_size", 10)
		ThemeHelper.style_button(xbtn, bg.darkened(0.2), fg)
		var rm_idx: int = i
		xbtn.pressed.connect(func() -> void:
			if rm_idx < _letters.size():
				_letters.remove_at(rm_idx)
				_rebuild_ui()
		)
		row.add_child(xbtn)
