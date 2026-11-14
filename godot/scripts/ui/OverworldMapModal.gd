class_name OverworldMapModal
extends PanelContainer

signal close_requested
signal cell_inspected(cx: int, cy: int)
signal walk_to_requested(cx: int, cy: int)
signal stop_walk_requested
signal agent_clicked(agent_idx: int)

var overworld_view: OverworldView = OverworldView.new()

var _lbl_title: Label = Label.new()
var _btn_close: Button = Button.new()
var _lens_btns: Dictionary = {}
var _lbl_legend: Label = Label.new()
var _lbl_cell_hdr: Label = Label.new()
var _lbl_cell_stats: Label = Label.new()
var _lbl_agents_hdr: Label = Label.new()
var _agents_box: VBoxContainer = VBoxContainer.new()
var _btn_go: Button = Button.new()
var _lbl_walk_status: Label = Label.new()

var _overworld_data: Dictionary = {}
var _selected_cell: Vector2i = Vector2i(0, 0)
var _limiting_elem: String = "C"
var _is_walking: bool = false
var _walk_target: Vector2i = Vector2i(-1, -1)


func _init() -> void:
	visible = false
	set_anchors_preset(Control.PRESET_CENTER)
	custom_minimum_size = Vector2(760, 490)
	offset_left = -380
	offset_top = -245
	offset_right = 380
	offset_bottom = 245
	add_theme_stylebox_override(
		"panel",
		ThemeHelper.make_panel_style(Color(0.05, 0.08, 0.13, 0.96), Color("#38bdf8"), 12, 14, 12, 2)
	)

	var root_v := VBoxContainer.new()
	root_v.add_theme_constant_override("separation", 8)
	add_child(root_v)

	# Header
	var hdr := HBoxContainer.new()
	root_v.add_child(hdr)
	_lbl_title.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_lbl_title.add_theme_font_size_override("font_size", 14)
	_lbl_title.add_theme_color_override("font_color", Color("#8fd8ea"))
	hdr.add_child(_lbl_title)
	_btn_close.pressed.connect(func() -> void: close_requested.emit())
	hdr.add_child(_btn_close)

	# Lens bar
	var lens_row := HBoxContainer.new()
	lens_row.add_theme_constant_override("separation", 4)
	root_v.add_child(lens_row)
	var lens_specs: Array = [
		[OverworldView.LENS_BIOMES, "map_lens_biomes"],
		[OverworldView.LENS_TEMP, "map_lens_temp"],
		[OverworldView.LENS_BIO, "map_lens_bio"],
		[OverworldView.LENS_AGENTS, "map_lens_agents"],
		[OverworldView.LENS_ELEM, "map_lens_elem"],
		[OverworldView.LENS_ELEV, "map_lens_elev"],
	]
	for spec: Array in lens_specs:
		var lid: String = String(spec[0])
		var lkey: String = String(spec[1])
		var btn := Button.new()
		btn.add_theme_font_size_override("font_size", 10)
		btn.pressed.connect(func() -> void: _select_lens(lid))
		lens_row.add_child(btn)
		_lens_btns[lid] = {"btn": btn, "key": lkey}

	# Body: Left = Map + Legend, Right = Cell Card
	var body := HBoxContainer.new()
	body.size_flags_vertical = Control.SIZE_EXPAND_FILL
	body.add_theme_constant_override("separation", 10)
	root_v.add_child(body)

	var left_v := VBoxContainer.new()
	left_v.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	left_v.size_flags_vertical = Control.SIZE_EXPAND_FILL
	left_v.add_theme_constant_override("separation", 6)
	body.add_child(left_v)

	overworld_view.custom_minimum_size = Vector2(390, 350)
	overworld_view.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	overworld_view.size_flags_vertical = Control.SIZE_EXPAND_FILL
	overworld_view.cell_selected.connect(func(cx: int, cy: int) -> void:
		_selected_cell = Vector2i(cx, cy)
		_refresh_cell_card()
		cell_inspected.emit(cx, cy)
	)
	left_v.add_child(overworld_view)

	_lbl_legend.add_theme_font_size_override("font_size", 10)
	_lbl_legend.add_theme_color_override("font_color", Color("#94a3b8"))
	_lbl_legend.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	left_v.add_child(_lbl_legend)

	# Right Cell Card
	var card := PanelContainer.new()
	card.custom_minimum_size = Vector2(280, 0)
	card.size_flags_vertical = Control.SIZE_EXPAND_FILL
	card.add_theme_stylebox_override(
		"panel",
		ThemeHelper.make_panel_style(Color(0.07, 0.11, 0.17, 0.95), Color("#2c4a6e"), 8, 10, 8)
	)
	body.add_child(card)

	var cv := VBoxContainer.new()
	cv.add_theme_constant_override("separation", 6)
	card.add_child(cv)

	_lbl_cell_hdr.add_theme_font_size_override("font_size", 13)
	_lbl_cell_hdr.add_theme_color_override("font_color", Color("#fde68a"))
	cv.add_child(_lbl_cell_hdr)

	_lbl_cell_stats.add_theme_font_size_override("font_size", 11)
	_lbl_cell_stats.add_theme_color_override("font_color", Color("#e2e8f0"))
	_lbl_cell_stats.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	cv.add_child(_lbl_cell_stats)

	_btn_go.add_theme_font_size_override("font_size", 11)
	ThemeHelper.style_button(_btn_go, Color("#1b4332"))
	_btn_go.pressed.connect(func() -> void:
		if _is_walking:
			stop_walk_requested.emit()
		else:
			walk_to_requested.emit(_selected_cell.x, _selected_cell.y)
	)
	cv.add_child(_btn_go)

	_lbl_walk_status.add_theme_font_size_override("font_size", 10)
	_lbl_walk_status.add_theme_color_override("font_color", Color("#86efac"))
	_lbl_walk_status.visible = false
	cv.add_child(_lbl_walk_status)

	_lbl_agents_hdr.add_theme_font_size_override("font_size", 11)
	_lbl_agents_hdr.add_theme_color_override("font_color", Color("#7dd3fc"))
	cv.add_child(_lbl_agents_hdr)

	var ascroll := ScrollContainer.new()
	ascroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
	cv.add_child(ascroll)

	_agents_box.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_agents_box.add_theme_constant_override("separation", 3)
	ascroll.add_child(_agents_box)

	refresh_labels()


func refresh_labels() -> void:
	_lbl_title.text = Loc.t("map_title")
	_btn_close.text = "%s [M]" % Loc.t("close")
	_lbl_agents_hdr.text = Loc.t("map_cell_agents")
	for lid: String in _lens_btns.keys():
		var info: Dictionary = _lens_btns[lid]
		var btn: Button = info["btn"]
		btn.text = Loc.t(String(info["key"]))
		var active: bool = overworld_view.active_lens == lid
		ThemeHelper.style_button(btn, Color("#1d4ed8") if active else Color("#1a2b40"))
	_update_legend()
	_refresh_cell_card()


func set_data(ow_data: Dictionary, focus_cell: Vector2i, limiting_elem: String = "C") -> void:
	_overworld_data = ow_data
	_limiting_elem = limiting_elem
	if focus_cell.x >= 0:
		_selected_cell = focus_cell
	overworld_view.focus_element = limiting_elem
	overworld_view.set_overworld(ow_data, _selected_cell)
	refresh_labels()


func set_walk_state(walking: bool, target: Vector2i, dist_km: int) -> void:
	_is_walking = walking
	_walk_target = target
	if walking:
		_btn_go.text = Loc.t("map_btn_stop_walk", [target.x, target.y])
		ThemeHelper.style_button(_btn_go, Color("#7c2d12"))
		_lbl_walk_status.text = Loc.t("map_walking_status", [target.x, target.y, dist_km])
		_lbl_walk_status.visible = true
	else:
		_btn_go.text = Loc.t("map_btn_go")
		ThemeHelper.style_button(_btn_go, Color("#1b4332"))
		_lbl_walk_status.visible = false


func _select_lens(lid: String) -> void:
	overworld_view.set_lens(lid, _limiting_elem)
	refresh_labels()


func _update_legend() -> void:
	var leg: String = ""
	match overworld_view.active_lens:
		OverworldView.LENS_TEMP:
			leg = Loc.t("map_leg_temp")
		OverworldView.LENS_BIO:
			leg = Loc.t("map_leg_bio", [ThemeHelper.fmt_sci(overworld_view.get_bio_max())])
		OverworldView.LENS_AGENTS:
			leg = Loc.t("map_leg_agents", [overworld_view.get_agent_max()])
		OverworldView.LENS_ELEM:
			leg = Loc.t("map_leg_elem", [_limiting_elem])
		OverworldView.LENS_ELEV:
			leg = Loc.t("map_leg_elev")
		_:
			leg = Loc.t("map_leg_biomes")
	_lbl_legend.text = "%s: %s" % [Loc.t("map_legend"), leg]


func _grid_f(grid: Array, x: int, y: int, def_v: float) -> float:
	if y >= 0 and y < grid.size() and grid[y] is Array:
		var r: Array = grid[y]
		if x >= 0 and x < r.size():
			return float(r[x])
	return def_v


func _grid_b(grid: Array, x: int, y: int, def_v: bool) -> bool:
	if y >= 0 and y < grid.size() and grid[y] is Array:
		var r: Array = grid[y]
		if x >= 0 and x < r.size():
			return bool(r[x])
	return def_v


func _grid_i(grid: Array, x: int, y: int, def_v: int) -> int:
	if y >= 0 and y < grid.size() and grid[y] is Array:
		var r: Array = grid[y]
		if x >= 0 and x < r.size():
			return int(r[x])
	return def_v


func _refresh_cell_card() -> void:
	if _overworld_data.is_empty():
		return
	var cx: int = _selected_cell.x
	var cy: int = _selected_cell.y
	var terrain: Dictionary = _overworld_data.get("terrain", {})
	var znames: Array = _overworld_data.get("zone_names", [])
	var zid: int = _grid_i(terrain.get("zone_label", []), cx, cy, 0)
	var zname: String = String(znames[zid]).capitalize() if zid >= 0 and zid < znames.size() else Loc.t("zone_default")
	var tk: float = _grid_f(terrain.get("temperature_K", []), cx, cy, 288.15)
	var el: float = _grid_f(terrain.get("elevation", []), cx, cy, 0.0)
	var is_w: bool = _grid_b(terrain.get("water", []), cx, cy, false)
	var rv: float = _grid_f(terrain.get("river", []), cx, cy, 0.0)
	var bio: float = _grid_f(_overworld_data.get("bio_total", []), cx, cy, 0.0)

	var cell_agents: Array[Dictionary] = []
	for raw_ag: Variant in _overworld_data.get("agents", []):
		if raw_ag is Dictionary:
			var ad: Dictionary = raw_ag as Dictionary
			if int(ad.get("x", -1)) == cx and int(ad.get("y", -1)) == cy:
				cell_agents.append(ad)

	_lbl_cell_hdr.text = Loc.t("map_cell_hdr", [cx, cy, zname])
	_lbl_cell_stats.text = Loc.t("map_cell_stats", [
		tk, tk - 273.15, el, Loc.t("yes") if is_w else Loc.t("no"), rv, ThemeHelper.fmt_sci(bio), cell_agents.size()
	])

	if not _is_walking:
		_btn_go.text = Loc.t("map_btn_go")

	for c: Node in _agents_box.get_children():
		c.queue_free()

	if cell_agents.is_empty():
		var nl := Label.new()
		nl.text = Loc.t("map_cell_no_agents")
		nl.add_theme_font_size_override("font_size", 10)
		nl.add_theme_color_override("font_color", Color("#64748b"))
		_agents_box.add_child(nl)
		return

	for ad: Dictionary in cell_agents:
		var aid: int = int(ad.get("id", -1))
		var aidx: int = int(ad.get("idx", -1))
		var gen: int = int(ad.get("generation", 0))
		var lim: String = String(ad.get("limiting", "?"))
		var phi: float = float(ad.get("phi", 1.0))
		var is_pl: bool = bool(ad.get("is_player", false))
		var b := Button.new()
		b.text = "%s#%d (G%d) %s φ=%.2f" % ["★ " if is_pl else "", aid, gen, lim, phi]
		b.alignment = HORIZONTAL_ALIGNMENT_LEFT
		b.add_theme_font_size_override("font_size", 10)
		ThemeHelper.style_button(b, Color("#243b55") if is_pl else Color("#162538"))
		b.pressed.connect(func() -> void: agent_clicked.emit(aidx))
		_agents_box.add_child(b)
