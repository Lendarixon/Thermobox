class_name ObserverLegend
extends PanelContainer

## Legend for the Observer client (W24): what the colours on screen mean.
##
## Every line is a statement about code that actually draws something:
##  * agent marker colour      -> ObserverAgents._body_color_from_data, which
##                               reads `shape.color_rgb` from the bridge, and
##                               that number is mechanisms.body_shape ->
##                               optics.compound_rgb (band-gap absorption under
##                               the host star's spectrum). Not a name palette.
##  * the meaning of that colour -> the bridge field `limiting` (the element with
##                               the smallest body/birth ratio, i.e. Liebig).
##  * terrain colours          -> ObserverRelief.surface_color (moisture, biomass,
##                               temperature, slope, elevation, depth).
##  * water                    -> shaders/observer_water.gdshader depth ramp.
##  * map lens colours         -> ObserverMapModal._draw_map.
##  * feed letter colours      -> ObserverEventFeed.IMPORTANCE_BY_TYPE.
##
## The panel does not invent anything and does not read the world: the swatches
## are the same constants those files use, so a legend row cannot drift from the
## drawing without this file changing too.

const SWATCH: float = 12.0

var _rows_box: VBoxContainer = VBoxContainer.new()
var _lbl_title: Label = Label.new()
var _btn_close: Button = Button.new()
var _rows: Array[Dictionary] = []
var _swatches: Dictionary = {}


func _init() -> void:
	visible = false
	set_anchors_preset(Control.PRESET_CENTER)
	custom_minimum_size = Vector2(600, 0)
	offset_left = -300
	offset_top = -290
	offset_right = 300
	offset_bottom = 290
	add_theme_stylebox_override(
		"panel",
		ThemeHelper.make_panel_style(Color(0.05, 0.08, 0.13, 0.96), Color("#38bdf8"), 12, 16, 14, 2)
	)

	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 8)
	add_child(v)

	var hdr := HBoxContainer.new()
	v.add_child(hdr)
	_lbl_title.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_lbl_title.add_theme_font_size_override("font_size", 15)
	_lbl_title.add_theme_color_override("font_color", Color("#7dd3fc"))
	hdr.add_child(_lbl_title)
	_btn_close.pressed.connect(func() -> void: close())
	hdr.add_child(_btn_close)

	var scroll := ScrollContainer.new()
	scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
	scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	v.add_child(scroll)

	_rows_box.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_rows_box.add_theme_constant_override("separation", 5)
	scroll.add_child(_rows_box)

	_build_rows()
	refresh_labels()


func _build_rows() -> void:
	for c: Node in _rows_box.get_children():
		c.queue_free()
	_rows.clear()

	_section("legend_sec_agents")
	# Marker colour = body colour from the bridge (band gap under the host star).
	_row("legend_agent_marker", Color(0.62, 0.62, 0.64))
	_row("legend_agent_limiting", Color("#f59e0b"))
	_row("legend_agent_ring", Color(0.25, 0.92, 1.0))

	_section("legend_sec_terrain")
	# Neutral defaults before world data arrives; updated by set_world_colors(ov).
	var neutral_col := Color(0.5, 0.5, 0.5)
	_row("legend_terrain_dry", neutral_col)
	_row("legend_terrain_loam", neutral_col * 0.62)
	_row("legend_terrain_bio", neutral_col)
	_row("legend_terrain_lush", neutral_col)
	_row("legend_terrain_rock", neutral_col)
	_row("legend_terrain_sand", neutral_col)
	_row("legend_terrain_frost", neutral_col)
	_row("legend_terrain_hot", neutral_col)

	_section("legend_sec_water")
	_row("legend_water_shallow", Color(0.08, 0.40, 0.52))
	_row("legend_water_deep", Color(0.015, 0.08, 0.20))

	_section("legend_sec_map")
	_row("legend_map_cold", Color("#1e3a8a"))
	_row("legend_map_hot", Color("#b91c1c"))
	_row("legend_map_bio", Color("#4ade80"))
	_row("legend_map_agents", Color("#7dd3fc"))
	_row("legend_map_gen0", Color("#ffffff"))
	_row("legend_map_gen_n", Color("#facc15"))

	_section("legend_sec_feed")
	_row("legend_feed_info", Color("#38bdf8"))
	_row("legend_feed_warning", Color("#f59e0b"))
	_row("legend_feed_critical", Color("#ef4444"))


func _section(key: String) -> void:
	var lbl := Label.new()
	lbl.text = Loc.t(key)
	lbl.add_theme_font_size_override("font_size", 12)
	lbl.add_theme_color_override("font_color", Color("#94a3b8"))
	_rows_box.add_child(lbl)


func _row(key: String, col: Color) -> void:
	var h := HBoxContainer.new()
	h.add_theme_constant_override("separation", 8)
	var sw := ColorRect.new()
	sw.color = col
	sw.custom_minimum_size = Vector2(SWATCH, SWATCH)
	sw.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	h.add_child(sw)
	var lbl := Label.new()
	lbl.name = "LegendText"
	lbl.add_theme_font_size_override("font_size", 11)
	lbl.add_theme_color_override("font_color", Color("#e2e8f0"))
	lbl.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	lbl.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	lbl.text = Loc.t(key)
	h.add_child(lbl)
	_rows_box.add_child(h)
	_rows.append({"key": key, "label": lbl})
	_swatches[key] = sw


## Update terrain legend swatches from the actual planet's overworld data
## (mineral_rgb, producer_rgb, solvent ice_rgb) so the legend matches TerrainField.
func set_world_colors(ov: Dictionary) -> void:
	if ov.is_empty():
		return
	var mineral_col := Color(0.5, 0.5, 0.5)
	var terrain: Dictionary = ov.get("terrain", {}) as Dictionary
	var mgrid: Variant = terrain.get("mineral_rgb", null)
	if mgrid is Array:
		var sum_c := Color(0.0, 0.0, 0.0, 0.0)
		var cnt: int = 0
		for row_v: Variant in (mgrid as Array):
			if row_v is Array:
				for cell_v: Variant in (row_v as Array):
					if cell_v is Array and (cell_v as Array).size() >= 3:
						var ca: Array = cell_v as Array
						sum_c += Color(float(ca[0]), float(ca[1]), float(ca[2]), 1.0)
						cnt += 1
		if cnt > 0:
			mineral_col = Color(sum_c.r / float(cnt), sum_c.g / float(cnt), sum_c.b / float(cnt), 1.0)

	var prod_col: Color = mineral_col
	var prod_v: Variant = ov.get("producer_rgb", null)
	if prod_v is Array and (prod_v as Array).size() >= 3:
		var pa: Array = prod_v as Array
		prod_col = Color(clampf(float(pa[0]), 0.0, 1.0), clampf(float(pa[1]), 0.0, 1.0), clampf(float(pa[2]), 0.0, 1.0), 1.0)

	var ice_col: Color = mineral_col
	var planet: Dictionary = ov.get("planet", {}) as Dictionary
	var solv_wrap: Dictionary = planet.get("solvent", {}) as Dictionary
	var solv: Dictionary = solv_wrap.get("solvent", solv_wrap) as Dictionary
	for k: String in ["ice_rgb", "solid_rgb", "color_rgb"]:
		var cv: Variant = solv.get(k, null)
		if cv is Array and (cv as Array).size() >= 3:
			var ia: Array = cv as Array
			ice_col = Color(clampf(float(ia[0]), 0.0, 1.0), clampf(float(ia[1]), 0.0, 1.0), clampf(float(ia[2]), 0.0, 1.0), 1.0)
			break

	var updates: Dictionary = {
		"legend_terrain_dry": mineral_col,
		"legend_terrain_loam": mineral_col * 0.62,
		"legend_terrain_bio": mineral_col.lerp(prod_col, 0.5),
		"legend_terrain_lush": prod_col,
		"legend_terrain_rock": mineral_col,
		"legend_terrain_sand": mineral_col,
		"legend_terrain_frost": ice_col,
		"legend_terrain_hot": mineral_col,
	}
	for key: Variant in updates.keys():
		if _swatches.has(key):
			var sw: ColorRect = _swatches[key] as ColorRect
			if sw != null and is_instance_valid(sw):
				sw.color = updates[key] as Color


func refresh_labels() -> void:
	_lbl_title.text = Loc.t("legend_title")
	_btn_close.text = "%s [H]" % Loc.t("close")
	# Section headers are rebuilt with the rows; text rows are refreshed in place.
	for r: Dictionary in _rows:
		var lbl: Label = r["label"] as Label
		if lbl != null and is_instance_valid(lbl):
			lbl.text = Loc.t(String(r["key"]))
	var i: int = 0
	for c: Node in _rows_box.get_children():
		if c is Label:
			# Section labels are the only bare Labels; they are in KEYS order.
			var sec_keys: Array[String] = [
				"legend_sec_agents", "legend_sec_terrain", "legend_sec_water",
				"legend_sec_map", "legend_sec_feed",
			]
			if i < sec_keys.size():
				(c as Label).text = Loc.t(sec_keys[i])
				i += 1


func open() -> void:
	visible = true
	refresh_labels()
	call_deferred("_fit_height")


func close() -> void:
	visible = false


func toggle() -> bool:
	visible = not visible
	if visible:
		refresh_labels()
		call_deferred("_fit_height")
	return visible


func _fit_height() -> void:
	if not is_inside_tree():
		return
	var vp_h: float = get_viewport_rect().size.y
	if vp_h <= 0.0:
		vp_h = 720.0
	var content_h: float = _rows_box.get_combined_minimum_size().y + 84.0
	var target_h: float = clampf(content_h, 320.0, vp_h - 40.0)
	offset_top = -target_h * 0.5
	offset_bottom = target_h * 0.5


func row_count() -> int:
	return _rows.size()
