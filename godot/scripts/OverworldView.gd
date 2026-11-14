class_name OverworldView
extends Control

signal cell_selected(cx: int, cy: int)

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


func set_overworld(data: Dictionary, focus_cell: Vector2i = Vector2i(-1, -1)) -> void:
	overworld = data
	if focus_cell.x >= 0:
		selected_cell = focus_cell
	_find_player_cell()
	queue_redraw()


func set_selected_cell(cell: Vector2i) -> void:
	selected_cell = cell
	queue_redraw()


func _find_player_cell() -> void:
	player_cell = Vector2i(-1, -1)
	var agents: Array = overworld.get("agents", [])
	for ag in agents:
		if bool(ag.get("is_player", false)):
			player_cell = Vector2i(int(ag.get("x", 0)), int(ag.get("y", 0)))
			return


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
	var bio: Array = overworld.get("bio_total", [])

	for y in range(h):
		for x in range(w):
			var z := int(zones[y][x]) if y < zones.size() and x < zones[y].size() else 5
			var col := ZONE_COLORS[z] if z >= 0 and z < ZONE_COLORS.size() else Color("#4a5568")
			var is_w := bool(water[y][x]) if y < water.size() and x < water[y].size() else false
			if is_w:
				col = ZONE_COLORS[0]
			elif y < elev.size() and x < elev[y].size():
				var shade := clampf(0.82 + 0.32 * float(elev[y][x]), 0.72, 1.15)
				col = col * Color(shade, shade, shade, 1.0)
			var cell_rect := Rect2(rect.position.x + x * cw, rect.position.y + y * ch, cw, ch)
			draw_rect(cell_rect, col)
			if not is_w and y < river.size() and x < river[y].size() and float(river[y][x]) > 0.25:
				draw_rect(Rect2(cell_rect.position.x + cw * 0.35, cell_rect.position.y, maxf(1.5, cw * 0.3), ch), Color(0.31, 0.64, 0.85, 0.78))
			if not is_w and y < bio.size() and x < bio[y].size() and float(bio[y][x]) > 0.0:
				var op := minf(0.45, 0.08 * log(1.0 + float(bio[y][x])))
				draw_rect(cell_rect, Color(0.48, 0.95, 0.62, op))

	# Draw living organisms color-coded by lineage generation
	for ag in overworld.get("agents", []):
		var ax := int(ag.get("x", 0))
		var ay := int(ag.get("y", 0))
		var center := Vector2(rect.position.x + (ax + 0.5) * cw, rect.position.y + (ay + 0.5) * ch)
		var is_player := bool(ag.get("is_player", false))
		var gen := int(ag.get("generation", 0))
		if is_player:
			draw_circle(center, maxf(3.5, cw * 0.42), Color("#ffd84d"))
			draw_arc(center, maxf(4.5, cw * 0.55), 0.0, TAU, 16, Color("#111111"), 1.5)
		else:
			var dot_col := Color("#4ee1ff") if gen > 0 else Color("#f4f6f8")
			draw_circle(center, maxf(1.8, cw * 0.22), dot_col)

	# Focus reticle for inspected chunk
	if selected_cell.x >= 0 and selected_cell.x < w and selected_cell.y >= 0 and selected_cell.y < h:
		var sel_rect := Rect2(rect.position.x + selected_cell.x * cw, rect.position.y + selected_cell.y * ch, cw, ch)
		draw_rect(sel_rect, Color("#ff6b6b"), false, 2.0)
