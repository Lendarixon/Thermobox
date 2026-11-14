class_name ObserverEventFeed
extends PanelContainer

## RimWorld-style letter feed for the Observer client.
##
## Data source: `events_since` (thermobox.events.v1). Each event carries
## `type` in {birth, death, trade, gen_record} plus `tick`, `cx`, `cy`,
## `x_m`, `z_m`, `parents`, `gen`, `who`, `what`, `formulas`, `how_much`.
##
## IMPORTANCE — this is VISUAL emphasis only, never gameplay:
##   critical (red)   : death, gen_record
##   warning  (amber) : trade
##   info     (blue)  : birth
## The mapping is `IMPORTANCE_BY_TYPE` below and is purely a colour/ordering
## choice for the letter column. Nothing in the simulation reads it.
##
## Clicking a letter emits `focus_world(x_m, z_m)` (camera flies there) and,
## for single-agent events, `focus_agent(agent_id)`.

signal focus_world(x_m: float, z_m: float)
signal focus_agent(agent_id: int)

const MAX_LETTERS: int = 7

const IMPORTANCE_BY_TYPE: Dictionary = {
	"death": "critical",
	"gen_record": "critical",
	"trade": "warning",
	"birth": "info",
}

const COLORS: Dictionary = {
	"critical": {"bg": Color("#4c161b"), "fg": Color("#fecaca"), "bar": Color("#ef4444")},
	"warning": {"bg": Color("#452b12"), "fg": Color("#fde68a"), "bar": Color("#f59e0b")},
	"info": {"bg": Color("#162336"), "fg": Color("#cbd5e1"), "bar": Color("#38bdf8")},
}

var _lbl_hdr: Label = Label.new()
var _list: VBoxContainer = VBoxContainer.new()
var _lbl_hint: Label = Label.new()
var _lbl_more: Label = Label.new()

var _letters: Array[Dictionary] = []
var _seen: Dictionary = {}
var _ticks_per_day: int = 24


func _init() -> void:
	visible = false
	set_anchors_preset(Control.PRESET_TOP_RIGHT)
	grow_horizontal = Control.GROW_DIRECTION_BEGIN
	offset_left = -300
	offset_top = 56
	offset_right = -10
	offset_bottom = 330
	custom_minimum_size = Vector2(290, 0)
	add_theme_stylebox_override(
		"panel",
		ThemeHelper.make_panel_style(Color(0.05, 0.08, 0.13, 0.80), Color(0.24, 0.39, 0.55, 0.55), 9, 8, 6)
	)

	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 4)
	add_child(v)

	_lbl_hdr.add_theme_font_size_override("font_size", 12)
	_lbl_hdr.add_theme_color_override("font_color", Color("#cbd5e1"))
	v.add_child(_lbl_hdr)

	_list.add_theme_constant_override("separation", 3)
	v.add_child(_list)

	_lbl_more.add_theme_font_size_override("font_size", 10)
	_lbl_more.add_theme_color_override("font_color", Color("#64748b"))
	_lbl_more.visible = false
	v.add_child(_lbl_more)

	_lbl_hint.add_theme_font_size_override("font_size", 9)
	_lbl_hint.add_theme_color_override("font_color", Color("#5f7a94"))
	_lbl_hint.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	v.add_child(_lbl_hint)

	refresh_labels()


func set_ticks_per_day(tpd: int) -> void:
	_ticks_per_day = maxi(1, tpd)


## Ingest one `events_since` payload. Idempotent: events already shown are
## skipped, so the same payload may be replayed safely.
func ingest_events(events: Array) -> int:
	var added: int = 0
	for raw: Variant in events:
		if not (raw is Dictionary):
			continue
		if _push_event(raw as Dictionary):
			added += 1
	if added > 0:
		_rebuild()
	return added


func clear_feed() -> void:
	_letters.clear()
	_seen.clear()
	_rebuild()


func _push_event(ev: Dictionary) -> bool:
	var typ: String = String(ev.get("type", ""))
	var tick: int = int(ev.get("tick", 0))
	var agent: int = int(ev.get("agent", -1))
	var key: String = "%d|%s|%d|%s" % [tick, typ, agent, str(ev.get("who", ""))]
	if _seen.has(key):
		return false
	_seen[key] = true

	var text: String = _event_text(ev)
	if text.is_empty():
		return false

	_letters.push_front({
		"key": key,
		"type": typ,
		"importance": String(IMPORTANCE_BY_TYPE.get(typ, "info")),
		"text": text,
		"tick": tick,
		"agent": agent,
		"x_m": float(ev.get("x_m", 0.0)),
		"z_m": float(ev.get("z_m", 0.0)),
	})
	while _letters.size() > MAX_LETTERS:
		_letters.pop_back()
	return true


func _event_text(ev: Dictionary) -> String:
	var typ: String = String(ev.get("type", ""))
	var agent: int = int(ev.get("agent", -1))
	match typ:
		"birth":
			var parents: Array = ev.get("parents", []) as Array
			var gen: int = int(ev.get("gen", 0))
			if parents.is_empty():
				return Loc.t("obs_feed_birth_noparent", [agent, gen])
			return Loc.t("obs_feed_birth", [agent, gen, _ids(parents)])
		"death":
			return Loc.t("obs_feed_death", [agent, String(ev.get("cause", Loc.t("unknown")))])
		"trade":
			var who: Array = ev.get("who", []) as Array
			var formulas: Array = ev.get("formulas", []) as Array
			var qty: Array = ev.get("how_much", []) as Array
			var parts: Array[String] = []
			for i: int in range(formulas.size()):
				var q: String = ObserverFormat.num(float(qty[i])) if i < qty.size() else "?"
				parts.append("%s %s" % [q, String(formulas[i])])
			var body: String = ", ".join(parts) if not parts.is_empty() else Loc.t("obs_agent_nodata")
			return Loc.t("obs_feed_trade", [_ids(who), body])
		"gen_record":
			return Loc.t("obs_feed_gen_record", [int(ev.get("gen", 0)), agent])
	return ""


func _ids(arr: Array) -> String:
	var out: Array[String] = []
	for v: Variant in arr:
		out.append("#%d" % int(v))
	return ", ".join(out) if not out.is_empty() else Loc.t("obs_agent_none")


func _rebuild() -> void:
	refresh_labels()
	for c: Node in _list.get_children():
		c.queue_free()

	if _letters.is_empty():
		var empty_l := Label.new()
		empty_l.text = Loc.t("obs_feed_empty")
		empty_l.add_theme_font_size_override("font_size", 10)
		empty_l.add_theme_color_override("font_color", Color("#64748b"))
		empty_l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		_list.add_child(empty_l)
		_lbl_more.visible = false
		return

	for item: Dictionary in _letters:
		var imp: String = String(item.get("importance", "info"))
		var cols: Dictionary = COLORS.get(imp, COLORS["info"]) as Dictionary
		var row := HBoxContainer.new()
		row.add_theme_constant_override("separation", 4)
		_list.add_child(row)

		var bar := ColorRect.new()
		bar.color = cols["bar"] as Color
		bar.custom_minimum_size = Vector2(3, 0)
		row.add_child(bar)

		var btn := Button.new()
		btn.text = "%s  %s" % [ObserverFormat.clock(int(item.get("tick", 0)), _ticks_per_day), String(item.get("text", ""))]
		btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		btn.clip_text = true
		btn.alignment = HORIZONTAL_ALIGNMENT_LEFT
		btn.add_theme_font_size_override("font_size", 10)
		ThemeHelper.style_button(btn, cols["bg"] as Color, cols["fg"] as Color)
		var x_m: float = float(item.get("x_m", 0.0))
		var z_m: float = float(item.get("z_m", 0.0))
		var aid: int = int(item.get("agent", -1))
		btn.pressed.connect(func() -> void:
			focus_world.emit(x_m, z_m)
			if aid >= 0:
				focus_agent.emit(aid)
		)
		row.add_child(btn)

	_lbl_more.visible = false


func refresh_labels() -> void:
	_lbl_hdr.text = Loc.t("obs_feed_title")
	_lbl_hint.text = Loc.t("obs_feed_click_hint")
	_lbl_more.text = Loc.t("obs_feed_more", [_letters.size()]) if _letters.size() >= MAX_LETTERS else ""
	_lbl_more.visible = _letters.size() >= MAX_LETTERS


func letter_count() -> int:
	return _letters.size()
