class_name ObserverMapModal
extends PanelContainer

## World map with physical lenses for the Observer client, opened with [M].
##
## Every colour is a linear ramp over the ACTUAL min/max of the displayed field
## as sent by `overworld` (thermobox.overworld.v1). No fixed temperature bands,
## no biome palette: the legend prints the measured range with its unit, so the
## reader always knows what "bright" means for this world.
##
## Lenses: temperature (terrain.temperature_K, K), biomass (bio_total, kg per
## 1 km cell), agent density (agent_density, agents per cell), elevation
## (terrain.elevation, normalized 0..1 as the simulator sends it).
##
## Click a cell -> `focus_world(x_m, z_m)`; the scene flies the camera there.

signal focus_world(x_m: float, z_m: float)
signal close_requested
signal agent_clicked(agent_id: int)

const LENS_TEMP: String = "temperature"
const LENS_BIO: String = "biomass"
const LENS_DENSITY: String = "density"
const LENS_ELEV: String = "elevation"

const LENSES: Array[String] = [LENS_TEMP, LENS_BIO, LENS_DENSITY, LENS_ELEV]
const LENS_UNITS: Dictionary = {
	LENS_TEMP: "K",
	LENS_BIO: "kg",
	LENS_DENSITY: "",
	LENS_ELEV: "",
}

const MAP_SIZE: float = 380.0

var _lbl_title: Label = Label.new()
var _btn_close: Button = Button.new()
var _lens_btns: Dictionary = {}
var _map: Control = null
var _lbl_legend: Label = Label.new()
var _lbl_cell: Label = Label.new()
var _lbl_cell_stats: Label = Label.new()
var _lbl_agents_hdr: Label = Label.new()
var _agents_box: VBoxContainer = VBoxContainer.new()
var _lbl_hint: Label = Label.new()

var _ov: Dictionary = {}
var _lens: String = LENS_TEMP
var _selected: Vector2i = Vector2i(-1, -1)
var _field_min: Dictionary = {}
var _field_max: Dictionary = {}


func _init() -> void:
	visible = false
	set_anchors_preset(Control.PRESET_CENTER)
	custom_minimum_size = Vector2(820, 520)
	offset_left = -410
	offset_top = -260
	offset_right = 410
	offset_bottom = 260
	add_theme_stylebox_override(
		"panel",
		ThemeHelper.make_panel_style(Color(0.05, 0.08, 0.13, 0.97), Color("#38bdf8"), 12, 14, 12, 2)
	)

	var root_v := VBoxContainer.new()
	root_v.add_theme_constant_override("separation", 8)
	add_child(root_v)

	var hdr := HBoxContainer.new()
	root_v.add_child(hdr)
	_lbl_title.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_lbl_title.add_theme_font_size_override("font_size", 15)
	_lbl_title.add_theme_color_override("font_color", Color("#8fd8ea"))
	hdr.add_child(_lbl_title)
	_btn_close.pressed.connect(func() -> void: close_requested.emit())
	hdr.add_child(_btn_close)

	var lens_row := HBoxContainer.new()
	lens_row.add_theme_constant_override("separation", 4)
	root_v.add_child(lens_row)
	for lid: String in LENSES:
		var b := Button.new()
		b.add_theme_font_size_override("font_size", 10)
		var captured: String = lid
		b.pressed.connect(func() -> void: set_lens(captured))
		lens_row.add_child(b)
		_lens_btns[lid] = b

	var body := HBoxContainer.new()
	body.size_flags_vertical = Control.SIZE_EXPAND_FILL
	body.add_theme_constant_override("separation", 10)
	root_v.add_child(body)

	var left_v := VBoxContainer.new()
	left_v.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	left_v.size_flags_vertical = Control.SIZE_EXPAND_FILL
	left_v.add_theme_constant_override("separation", 6)
	body.add_child(left_v)

	_map = Control.new()
	_map.custom_minimum_size = Vector2(MAP_SIZE, MAP_SIZE)
	_map.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_map.size_flags_vertical = Control.SIZE_EXPAND_FILL
	_map.mouse_filter = Control.MOUSE_FILTER_STOP
	_map.draw.connect(_draw_map)
	_map.gui_input.connect(_on_map_input)
	left_v.add_child(_map)

	_lbl_legend.add_theme_font_size_override("font_size", 10)
	_lbl_legend.add_theme_color_override("font_color", Color("#94a3b8"))
	_lbl_legend.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	left_v.add_child(_lbl_legend)

	_lbl_hint.add_theme_font_size_override("font_size", 9)
	_lbl_hint.add_theme_color_override("font_color", Color("#5f7a94"))
	left_v.add_child(_lbl_hint)

	var card := PanelContainer.new()
	card.custom_minimum_size = Vector2(270, 0)
	card.size_flags_vertical = Control.SIZE_EXPAND_FILL
	card.add_theme_stylebox_override(
		"panel",
		ThemeHelper.make_panel_style(Color(0.07, 0.11, 0.17, 0.95), Color("#2c4a6e"), 8, 10, 8)
	)
	body.add_child(card)

	var cv := VBoxContainer.new()
	cv.add_theme_constant_override("separation", 6)
	card.add_child(cv)

	_lbl_cell.add_theme_font_size_override("font_size", 13)
	_lbl_cell.add_theme_color_override("font_color", Color("#fde68a"))
	cv.add_child(_lbl_cell)

	_lbl_cell_stats.add_theme_font_size_override("font_size", 11)
	_lbl_cell_stats.add_theme_color_override("font_color", Color("#e2e8f0"))
	_lbl_cell_stats.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	cv.add_child(_lbl_cell_stats)

	_lbl_agents_hdr.add_theme_font_size_override("font_size", 11)
	_lbl_agents_hdr.add_theme_color_override("font_color", Color("#7dd3fc"))
	cv.add_child(_lbl_agents_hdr)

	var ascroll := ScrollContainer.new()
	ascroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
	ascroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	cv.add_child(ascroll)
	_agents_box.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_agents_box.add_theme_constant_override("separation", 3)
	ascroll.add_child(_agents_box)

	refresh_labels()


func set_overworld(ov: Dictionary) -> void:
	_ov = ov
	_compute_ranges()
	if _selected.x < 0:
		_selected = Vector2i(int(ov.get("width", 0)) / 2, int(ov.get("height", 0)) / 2)
	_refresh_cell_card()
	if _map != null:
		_map.queue_redraw()


func set_lens(lens_id: String) -> void:
	_lens = lens_id
	refresh_labels()
	if _map != null:
		_map.queue_redraw()


func set_selected_cell(cell: Vector2i) -> void:
	_selected = cell
	_refresh_cell_card()
	if _map != null:
		_map.queue_redraw()


func open() -> void:
	visible = true
	refresh_labels()
	if _map != null:
		_map.queue_redraw()


func close() -> void:
	visible = false


func toggle() -> bool:
	if visible:
		close()
	else:
		open()
	return visible


func get_lens() -> String:
	return _lens


# --- data ------------------------------------------------------------------

func _grid(field: String) -> Array:
	match field:
		LENS_TEMP:
			return (_ov.get("terrain", {}) as Dictionary).get("temperature_K", []) as Array
		LENS_BIO:
			return _ov.get("bio_total", []) as Array
		LENS_DENSITY:
			return _ov.get("agent_density", []) as Array
		LENS_ELEV:
			return (_ov.get("terrain", {}) as Dictionary).get("elevation", []) as Array
	return []


## Exact min/max of the displayed field (measured, never assumed).
func _compute_ranges() -> void:
	_field_min.clear()
	_field_max.clear()
	for lens: String in LENSES:
		var g: Array = _grid(lens)
		var lo: float = INF
		var hi: float = -INF
		for row: Variant in g:
			if not (row is Array):
				continue
			for v: Variant in (row as Array):
				var f: float = float(v)
				if not is_finite(f):
					continue
				lo = minf(lo, f)
				hi = maxf(hi, f)
		if lo == INF:
			continue
		_field_min[lens] = lo
		_field_max[lens] = hi


func _cell_value(lens: String, cx: int, cy: int) -> float:
	var g: Array = _grid(lens)
	if cy < 0 or cy >= g.size() or not (g[cy] is Array):
		return 0.0
	var row: Array = g[cy] as Array
	if cx < 0 or cx >= row.size():
		return 0.0
	return float(row[cx])


func _norm(lens: String, v: float) -> float:
	if not _field_min.has(lens) or not _field_max.has(lens):
		return 0.0
	var lo: float = float(_field_min[lens])
	var hi: float = float(_field_max[lens])
	if hi <= lo:
		return 0.0
	return clampf((v - lo) / (hi - lo), 0.0, 1.0)


# --- drawing ---------------------------------------------------------------

func _draw_map() -> void:
	if _map == null:
		return
	var rect: Rect2 = _map.get_rect()
	var w: int = int(_ov.get("width", 0))
	var h: int = int(_ov.get("height", 0))
	if w <= 0 or h <= 0:
		_map.draw_string(ThemeDB.fallback_font, Vector2(8, 20), Loc.t("obs_agent_nodata"), HORIZONTAL_ALIGNMENT_LEFT, -1, 12, Color("#64748b"))
		return
	var cw: float = rect.size.x / float(w)
	var ch: float = rect.size.y / float(h)

	for y: int in range(h):
		for x: int in range(w):
			var t: float = _norm(_lens, _cell_value(_lens, x, y))
			var col: Color
			if _lens == LENS_TEMP:
				# Cold -> hot: deep blue through neutral to deep red.
				if t < 0.5:
					col = Color("#1e3a8a").lerp(Color("#f8fafc"), t * 2.0)
				else:
					col = Color("#f8fafc").lerp(Color("#b91c1c"), (t - 0.5) * 2.0)
			elif _lens == LENS_DENSITY:
				col = Color("#0f1a26").lerp(Color("#7dd3fc"), t)
			else:
				col = Color("#0f1a26").lerp(Color("#4ade80"), t)
			_map.draw_rect(Rect2(x * cw, y * ch, cw, ch), col)

	# Living agents as dots (independent of the lens).
	var agents: Array = _ov.get("agents", []) as Array
	for raw: Variant in agents:
		if not (raw is Dictionary):
			continue
		var ad: Dictionary = raw as Dictionary
		var ax: int = int(ad.get("x", -1))
		var ay: int = int(ad.get("y", -1))
		if ax < 0 or ay < 0 or ax >= w or ay >= h:
			continue
		var center := Vector2((ax + 0.5) * cw, (ay + 0.5) * ch)
		var gen: int = int(ad.get("generation", 0))
		_map.draw_circle(center, maxf(1.6, minf(cw, ch) * 0.18), Color("#ffffff") if gen == 0 else Color("#facc15"))

	if _selected.x >= 0:
		_map.draw_rect(Rect2(_selected.x * cw, _selected.y * ch, cw, ch), Color("#ff6b6b"), false, 2.0)


func _on_map_input(event: InputEvent) -> void:
	if not (event is InputEventMouseButton):
		return
	var mb := event as InputEventMouseButton
	if not (mb.pressed and mb.button_index == MOUSE_BUTTON_LEFT):
		return
	var w: int = int(_ov.get("width", 0))
	var h: int = int(_ov.get("height", 0))
	if w <= 0 or h <= 0:
		return
	var rect: Rect2 = _map.get_rect()
	var cx: int = clampi(int(mb.position.x / (rect.size.x / float(w))), 0, w - 1)
	var cy: int = clampi(int(mb.position.y / (rect.size.y / float(h))), 0, h - 1)
	set_selected_cell(Vector2i(cx, cy))
	focus_world.emit((float(cx) + 0.5) * TerrainField.CELL_SIZE_M, (float(cy) + 0.5) * TerrainField.CELL_SIZE_M)


# --- side card -------------------------------------------------------------

func _refresh_cell_card() -> void:
	for c: Node in _agents_box.get_children():
		c.queue_free()
	if _ov.is_empty() or _selected.x < 0:
		_lbl_cell.text = ""
		_lbl_cell_stats.text = ""
		return

	var cx: int = _selected.x
	var cy: int = _selected.y
	var terrain: Dictionary = _ov.get("terrain", {}) as Dictionary
	var znames: Array = _ov.get("zone_names", []) as Array
	var zid: int = 0
	var zone_grid: Array = terrain.get("zone_label", []) as Array
	if cy < zone_grid.size() and zone_grid[cy] is Array:
		var zrow: Array = zone_grid[cy] as Array
		if cx < zrow.size():
			zid = int(zrow[cx])
	var zname: String = String(znames[zid]).capitalize() if zid >= 0 and zid < znames.size() else Loc.t("zone_default")

	_lbl_cell.text = Loc.t("obs_map_cell", [cx, cy, zname])
	_lbl_cell_stats.text = Loc.t("obs_map_cell_lines", [
		ObserverFormat.num_unit(_cell_value(LENS_TEMP, cx, cy), "K"),
		ObserverFormat.num_unit(_cell_value(LENS_BIO, cx, cy), "kg"),
		int(_cell_value(LENS_DENSITY, cx, cy)),
		ObserverFormat.num(_cell_value(LENS_ELEV, cx, cy)),
	])
	_lbl_agents_hdr.text = Loc.t("obs_map_agents_here")

	var count: int = 0
	for raw: Variant in (_ov.get("agents", []) as Array):
		if not (raw is Dictionary):
			continue
		var ad: Dictionary = raw as Dictionary
		if int(ad.get("x", -1)) != cx or int(ad.get("y", -1)) != cy:
			continue
		count += 1
		var aid: int = int(ad.get("id", -1))
		var b := Button.new()
		b.text = "#%d (G%d) %s φ=%.2f" % [aid, int(ad.get("generation", 0)), String(ad.get("limiting", "?")), float(ad.get("phi", 1.0))]
		b.alignment = HORIZONTAL_ALIGNMENT_LEFT
		b.add_theme_font_size_override("font_size", 10)
		ThemeHelper.style_button(b, Color("#162538"))
		b.pressed.connect(func() -> void: agent_clicked.emit(aid))
		_agents_box.add_child(b)

	if count == 0:
		var nl := Label.new()
		nl.text = Loc.t("obs_map_no_agents")
		nl.add_theme_font_size_override("font_size", 10)
		nl.add_theme_color_override("font_color", Color("#64748b"))
		_agents_box.add_child(nl)


func refresh_labels() -> void:
	_lbl_title.text = Loc.t("obs_map_title")
	_btn_close.text = "%s [M]" % Loc.t("close")
	_lbl_hint.text = Loc.t("obs_map_click_hint")
	for lid: String in _lens_btns.keys():
		var b: Button = _lens_btns[lid] as Button
		b.text = Loc.t("obs_map_lens_%s" % lid)
		ThemeHelper.style_button(b, Color("#1d4ed8") if _lens == lid else Color("#1a2b40"))

	var unit: String = String(LENS_UNITS.get(_lens, ""))
	var leg: String = Loc.t("obs_map_leg_%s" % _lens)
	if _field_min.has(_lens) and _field_max.has(_lens):
		leg += "\n" + Loc.t("obs_map_leg_range", [
			ObserverFormat.num(float(_field_min[_lens])),
			ObserverFormat.num(float(_field_max[_lens])),
			unit,
		])
	else:
		leg += "\n" + Loc.t("obs_agent_nodata")
	_lbl_legend.text = leg
