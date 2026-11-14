class_name OverworldView
extends Control

signal cell_selected(cx: int, cy: int)

const LENS_BIOMES: String = "biomes"
const LENS_TEMP: String = "temperature"
const LENS_BIO: String = "biomass"
const LENS_AGENTS: String = "agents"
const LENS_ELEM: String = "element"
const LENS_ELEV: String = "elevation"

const ZONE_COLORS: Array[Color] = [
	Color("#183a5a"), # ocean
	Color("#dce8f2"), # ice
	Color("#8da095"), # tundra
	Color("#2f5b43"), # taiga
	Color("#3c7a47"), # temperate_forest
	Color("#7ca84b"), # grassland
	Color("#c9ad68"), # desert
	Color("#a89b44"), # savanna
	Color("#1b5e34"), # rainforest
	Color("#47786f"), # wetland
	Color("#7e7f88"), # alpine
]

var overworld: Dictionary = {}
var selected_cell := Vector2i(0, 0)
var player_cell := Vector2i(-1, -1)
var active_lens: String = LENS_BIOMES
var focus_element: String = "C"

var _bio_max: float = 1.0
var _agent_max: int = 1


func set_overworld(data: Dictionary, focus_cell: Vector2i = Vector2i(-1, -1)) -> void:
	overworld = data
	if focus_cell.x >= 0:
		selected_cell = focus_cell
	_find_player_cell()
	_compute_ranges()
	queue_redraw()


func set_selected_cell(cell: Vector2i) -> void:
	selected_cell = cell
	queue_redraw()


func set_lens(lens_id: String, elem_sym: String = "") -> void:
	active_lens = lens_id
	if not elem_sym.is_empty():
		focus_element = elem_sym
	queue_redraw()


func get_bio_max() -> float:
	return _bio_max


func get_agent_max() -> int:
	return _agent_max


func _find_player_cell() -> void:
	player_cell = Vector2i(-1, -1)
	var agents: Array = overworld.get("agents", [])
	for ag: Variant in agents:
		if ag is Dictionary and bool((ag as Dictionary).get("is_player", false)):
			var ad: Dictionary = ag as Dictionary
			player_cell = Vector2i(int(ad.get("x", 0)), int(ad.get("y", 0)))
			return


func _compute_ranges() -> void:
	_bio_max = 1.0
	var bio: Array = overworld.get("bio_total", [])
	for row: Variant in bio:
		if row is Array:
			for v: Variant in (row as Array):
				_bio_max = maxf(_bio_max, float(v))
	_agent_max = 1
	var dens: Array = overworld.get("agent_density", [])
	for row: Variant in dens:
		if row is Array:
			for v: Variant in (row as Array):
				_agent_max = maxi(_agent_max, int(v))


func _grid_rect() -> Rect2:
	var w := maxi(1, int(overworld.get("width", 1)))
	var h := maxi(1, int(overworld.get("height", 1)))
	var pad := 6.0
	var avail_w := maxf(16.0, size.x - pad * 2.0)
	var avail_h := maxf(16.0, size.y - pad * 2.0)
	var cell_px := floorf(minf(avail_w / float(w), avail_h / float(h)))
	cell_px = maxf(2.0, cell_px)
	var total_w := cell_px * float(w)
	var total_h := cell_px * float(h)
	var ox := floorf((size.x - total_w) * 0.5)
	var oy := floorf((size.y - total_h) * 0.5)
	return Rect2(ox, oy, total_w, total_h)


func _gui_input(event: InputEvent) -> void:
	if overworld.is_empty():
		return
	if event is InputEventMouseButton and event.pressed and event.button_index == MOUSE_BUTTON_LEFT:
		var rect := _grid_rect()
		if not rect.has_point(event.position):
			return
		var w := int(overworld.get("width", 1))
		var h := int(overworld.get("height", 1))
		var cx := clampi(int((event.position.x - rect.position.x) * float(w) / rect.size.x), 0, w - 1)
		var cy := clampi(int((event.position.y - rect.position.y) * float(h) / rect.size.y), 0, h - 1)
		selected_cell = Vector2i(cx, cy)
		queue_redraw()
		cell_selected.emit(cx, cy)


func _grid_val_f(grid: Array, x: int, y: int, fallback: float) -> float:
	if y >= 0 and y < grid.size() and grid[y] is Array:
		var r: Array = grid[y]
		if x >= 0 and x < r.size():
			return float(r[x])
	return fallback


func _grid_val_b(grid: Array, x: int, y: int, fallback: bool) -> bool:
	if y >= 0 and y < grid.size() and grid[y] is Array:
		var r: Array = grid[y]
		if x >= 0 and x < r.size():
			return bool(r[x])
	return fallback


func _grid_val_i(grid: Array, x: int, y: int, fallback: int) -> int:
	if y >= 0 and y < grid.size() and grid[y] is Array:
		var r: Array = grid[y]
		if x >= 0 and x < r.size():
			return int(r[x])
	return fallback


func _temp_color(tk: float) -> Color:
	# 240 K (deep blue) -> 295 K (green) -> 360 K (red/orange)
	if tk <= 295.0:
		var t: float = clampf((tk - 240.0) / 55.0, 0.0, 1.0)
		return Color("#1e40af").lerp(Color("#22c55e"), t)
	var t2: float = clampf((tk - 295.0) / 65.0, 0.0, 1.0)
	return Color("#22c55e").lerp(Color("#ef4444"), t2)


func _draw() -> void:
	draw_rect(Rect2(Vector2.ZERO, size), Color("#0b111a"))
	if overworld.is_empty():
		return
	var w := int(overworld.get("width", 0))
	var h := int(overworld.get("height", 0))
	if w <= 0 or h <= 0:
		return

	var rect := _grid_rect()
	var cw := rect.size.x / float(w)
	var ch := rect.size.y / float(h)
	var terrain: Dictionary = overworld.get("terrain", {})
	var zones: Array = terrain.get("zone_label", [])
	var water: Array = terrain.get("water", [])
	var river: Array = terrain.get("river", [])
	var elev: Array = terrain.get("elevation", [])
	var temps: Array = terrain.get("temperature_K", [])
	var bio: Array = overworld.get("bio_total", [])
	var dens: Array = overworld.get("agent_density", [])

	for y in range(h):
		for x in range(w):
			var is_w := _grid_val_b(water, x, y, false)
			var rv := _grid_val_f(river, x, y, 0.0)
			var el := _grid_val_f(elev, x, y, 0.3)
			var tk := _grid_val_f(temps, x, y, 288.15)
			var bval := _grid_val_f(bio, x, y, 0.0)
			var aval := _grid_val_i(dens, x, y, 0)
			var col := Color("#0f172a")

			match active_lens:
				LENS_TEMP:
					col = _temp_color(tk)
					if is_w:
						col = col.darkened(0.25)
				LENS_BIO:
					if is_w:
						col = Color("#0f2537")
					else:
						var frac: float = clampf(log(1.0 + bval) / maxf(0.01, log(1.0 + _bio_max)), 0.0, 1.0)
						col = Color("#141e29").lerp(Color("#4ade80"), frac)
				LENS_AGENTS:
					if is_w:
						col = Color("#0f2537")
					elif aval <= 0:
						col = Color("#131c28")
					else:
						var afrac: float = clampf(float(aval) / float(maxi(1, _agent_max)), 0.0, 1.0)
						col = Color("#1d4ed8").lerp(Color("#facc15"), afrac)
				LENS_ELEM:
					if is_w:
						col = Color("#13314d")
					else:
						var b_f: float = clampf(log(1.0 + bval) / maxf(0.01, log(1.0 + _bio_max)), 0.0, 1.0)
						var t_f: float = 1.0 - clampf(absf(tk - 295.0) / 80.0, 0.0, 1.0)
						var score: float = clampf(0.65 * b_f + 0.35 * t_f + (0.15 if rv > 0.25 else 0.0), 0.0, 1.0)
						col = Color("#1c1917").lerp(Color("#38bdf8"), score)
				LENS_ELEV:
					if is_w:
						col = Color("#164e63")
					else:
						var efrac: float = clampf(el, 0.0, 1.0)
						col = Color("#1e293b").lerp(Color("#e2e8f0"), efrac)
				_:
					var z := _grid_val_i(zones, x, y, 5)
					col = ZONE_COLORS[z] if z >= 0 and z < ZONE_COLORS.size() else Color("#4a5568")
					if is_w:
						col = ZONE_COLORS[0]
					else:
						var shade := clampf(0.82 + 0.32 * el, 0.72, 1.15)
						col = col * Color(shade, shade, shade, 1.0)

			var cell_rect := Rect2(rect.position.x + x * cw, rect.position.y + y * ch, cw, ch)
			draw_rect(cell_rect, col)
			if active_lens == LENS_BIOMES:
				if not is_w and rv > 0.25:
					draw_rect(Rect2(cell_rect.position.x + cw * 0.35, cell_rect.position.y, maxf(1.5, cw * 0.3), ch), Color(0.31, 0.64, 0.85, 0.78))
				if not is_w and bval > 0.0:
					var op := minf(0.45, 0.08 * log(1.0 + bval))
					draw_rect(cell_rect, Color(0.48, 0.95, 0.62, op))

	# Draw living organisms color-coded by lineage generation
	for ag: Variant in overworld.get("agents", []):
		if not (ag is Dictionary):
			continue
		var ad: Dictionary = ag as Dictionary
		var ax := int(ad.get("x", 0))
		var ay := int(ad.get("y", 0))
		var center := Vector2(rect.position.x + (ax + 0.5) * cw, rect.position.y + (ay + 0.5) * ch)
		var is_player := bool(ad.get("is_player", false))
		var gen := int(ad.get("generation", 0))
		if is_player:
			draw_circle(center, maxf(4.0, cw * 0.45), Color("#ffd84d"))
			draw_arc(center, maxf(5.5, cw * 0.62), 0.0, TAU, 16, Color("#111111"), 1.8)
		elif active_lens != LENS_AGENTS:
			var dot_col := Color("#4ee1ff") if gen > 0 else Color("#f4f6f8")
			draw_circle(center, maxf(1.6, cw * 0.18), dot_col)

	# Focus reticle for inspected chunk
	if selected_cell.x >= 0 and selected_cell.x < w and selected_cell.y >= 0 and selected_cell.y < h:
		var sel_rect := Rect2(rect.position.x + selected_cell.x * cw, rect.position.y + selected_cell.y * ch, cw, ch)
		draw_rect(sel_rect, Color("#ff6b6b"), false, 2.0)
