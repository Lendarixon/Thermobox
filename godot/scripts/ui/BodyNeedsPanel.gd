class_name BodyNeedsPanel
extends PanelContainer

signal harvest_requested
signal consume_requested
signal focus_map_cell(cx: int, cy: int)

var _lbl_title: Label = Label.new()
var _lbl_limiting: Label = Label.new()
var _bar_phi: ProgressBar = ProgressBar.new()
var _lbl_fission: Label = Label.new()
var _lbl_energy: Label = Label.new()
var _lbl_compass: Label = Label.new()
var _btn_harvest: Button = Button.new()
var _btn_consume: Button = Button.new()
var _btn_map: Button = Button.new()

var _target_cell: Vector2i = Vector2i(-1, -1)


func _init() -> void:
	set_anchors_preset(Control.PRESET_TOP_LEFT)
	offset_left = 10
	offset_top = 82
	custom_minimum_size = Vector2(236, 0)
	add_theme_stylebox_override(
		"panel",
		ThemeHelper.make_panel_style(Color(0.05, 0.08, 0.13, 0.78), Color(0.28, 0.45, 0.64, 0.62), 9, 9, 7)
	)

	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 4)
	add_child(v)

	_lbl_title.add_theme_font_size_override("font_size", 11)
	_lbl_title.add_theme_color_override("font_color", Color("#99f6e4"))
	v.add_child(_lbl_title)

	_lbl_limiting.add_theme_font_size_override("font_size", 11)
	_lbl_limiting.add_theme_color_override("font_color", Color("#fde68a"))
	v.add_child(_lbl_limiting)

	_bar_phi.max_value = 2.0
	_bar_phi.value = 1.0
	ThemeHelper.style_bar(_bar_phi, Color("#38bdf8"), 8)
	v.add_child(_bar_phi)

	_lbl_fission.add_theme_font_size_override("font_size", 10)
	_lbl_fission.add_theme_color_override("font_color", Color("#cbd5e1"))
	v.add_child(_lbl_fission)

	_lbl_energy.add_theme_font_size_override("font_size", 10)
	_lbl_energy.add_theme_color_override("font_color", Color("#a5f3fc"))
	v.add_child(_lbl_energy)

	_lbl_compass.add_theme_font_size_override("font_size", 10)
	_lbl_compass.add_theme_color_override("font_color", Color("#86efac"))
	_lbl_compass.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	v.add_child(_lbl_compass)

	var row := HBoxContainer.new()
	row.add_theme_constant_override("separation", 4)
	v.add_child(row)

	_btn_harvest.add_theme_font_size_override("font_size", 10)
	_btn_harvest.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	ThemeHelper.style_button(_btn_harvest, Color("#1b4332"))
	_btn_harvest.pressed.connect(func() -> void: harvest_requested.emit())
	row.add_child(_btn_harvest)

	_btn_consume.add_theme_font_size_override("font_size", 10)
	_btn_consume.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	ThemeHelper.style_button(_btn_consume, Color("#243b55"))
	_btn_consume.pressed.connect(func() -> void: consume_requested.emit())
	row.add_child(_btn_consume)

	_btn_map.add_theme_font_size_override("font_size", 10)
	ThemeHelper.style_button(_btn_map, Color("#312e81"))
	_btn_map.pressed.connect(func() -> void:
		if _target_cell.x >= 0:
			focus_map_cell.emit(_target_cell.x, _target_cell.y)
	)
	row.add_child(_btn_map)

	refresh_labels()


func refresh_labels() -> void:
	_lbl_title.text = Loc.t("needs_title")
	_btn_consume.text = Loc.t("needs_btn_consume")
	_btn_map.text = Loc.t("needs_btn_map")


func update_from_sim(player_data: Dictionary, overworld_data: Dictionary) -> void:
	refresh_labels()
	var pd: Dictionary = player_data.get("derived", {})
	if pd.is_empty():
		return
	var si: Dictionary = pd.get("si", {})
	var lim: String = String(si.get("limiting_element", "C"))
	var phi: float = float(si.get("phi", 1.0))
	var ratios: Dictionary = si.get("body_ratios", {})
	var lim_ratio: float = float(ratios.get(lim, phi))

	_lbl_limiting.text = Loc.t("needs_limiting", [lim, phi])
	_bar_phi.value = clampf(lim_ratio, 0.0, 2.0)
	var bar_col := Color("#4ade80") if lim_ratio >= 1.0 else (Color("#facc15") if lim_ratio >= 0.65 else Color("#f87171"))
	ThemeHelper.style_bar(_bar_phi, bar_col, 8)

	if lim_ratio < 1.0:
		_lbl_fission.text = Loc.t("needs_to_phi1", [maxf(0.0, (1.0 - lim_ratio) * 100.0), lim])
	elif lim_ratio < 2.0:
		_lbl_fission.text = Loc.t("needs_to_fission", [maxf(0.0, (2.0 - lim_ratio) * 100.0), lim])
	else:
		_lbl_fission.text = Loc.t("needs_fission_ready")

	var en_kj: float = float(si.get("energy_kJ", 0.0)) if si.get("energy_kJ", null) != null else 0.0
	var bmr_day: float = float(si.get("bmr_kJ_per_day", 0.0)) if si.get("bmr_kJ_per_day", null) != null else 0.0
	var bmr_h: float = bmr_day / 24.0
	var hrs_left: float = (en_kj / bmr_h) if bmr_h > 1e-6 else 999.0
	if hrs_left < 8.0:
		_lbl_energy.text = Loc.t("needs_energy_low", [hrs_left])
		_lbl_energy.add_theme_color_override("font_color", Color("#ff8787"))
	else:
		_lbl_energy.text = Loc.t("needs_energy_hrs", [hrs_left, en_kj])
		_lbl_energy.add_theme_color_override("font_color", Color("#a5f3fc"))

	_btn_harvest.text = Loc.t("needs_btn_harvest", [lim])

	var pos: Array = pd.get("pos", [0, 0])
	var px: int = int(pos[0]) if pos.size() >= 2 else 0
	var py: int = int(pos[1]) if pos.size() >= 2 else 0
	_update_compass(px, py, lim, overworld_data)


func _update_compass(px: int, py: int, lim: String, overworld_data: Dictionary) -> void:
	var w: int = int(overworld_data.get("width", 0))
	var h: int = int(overworld_data.get("height", 0))
	var bio: Array = overworld_data.get("bio_total", [])
	var terrain: Dictionary = overworld_data.get("terrain", {})
	var water: Array = terrain.get("water", [])
	if w <= 0 or h <= 0 or bio.is_empty():
		_target_cell = Vector2i(px, py)
		_lbl_compass.text = Loc.t("needs_compass_here")
		return

	var best_score: float = -1.0
	var best_pos := Vector2i(px, py)
	var best_dist: int = 0
	for y in range(h):
		if y >= bio.size() or not (bio[y] is Array):
			continue
		var brow: Array = bio[y]
		for x in range(w):
			if x >= brow.size():
				continue
			var is_w: bool = false
			if y < water.size() and water[y] is Array and x < (water[y] as Array).size():
				is_w = bool((water[y] as Array)[x])
			if is_w:
				continue
			var bval: float = float(brow[x])
			if bval <= 0.0:
				continue
			var dist: int = absi(x - px) + absi(y - py)
			var score: float = log(1.0 + bval) / float(1 + dist)
			if score > best_score:
				best_score = score
				best_pos = Vector2i(x, y)
				best_dist = dist

	_target_cell = best_pos
	if best_dist == 0:
		_lbl_compass.text = Loc.t("needs_compass_here")
	else:
		var dir_str := _cardinal_dir(best_pos.x - px, best_pos.y - py)
		_lbl_compass.text = Loc.t("needs_compass", [lim, dir_str, best_dist])


func _cardinal_dir(dx: int, dy: int) -> String:
	var ns: String = "S" if dy > 0 else ("N" if dy < 0 else "")
	var ew: String = "E" if dx > 0 else ("W" if dx < 0 else "")
	if Loc.lang == "ru":
		ns = "Ю" if dy > 0 else ("С" if dy < 0 else "")
		ew = "В" if dx > 0 else ("З" if dx < 0 else "")
	return ns + ew if not (ns.is_empty() and ew.is_empty()) else "•"
