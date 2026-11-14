class_name ObserverChronicle
extends PanelContainer

## Scrollable world history for the Observer client, opened with [L].
##
## Source: the full `events_since(0)` payload (thermobox.events.v1), which is
## the simulator's own chronicle ring buffer (capped at 4096 entries in
## `WorldSession.chronicle`). Nothing is generated client-side: every line is
## one bridge event, timestamped with the simulator tick.
##
## Filters are by event `type` (the bridge's own vocabulary), not by any
## invented category. Clicking a line emits `focus_world(x_m, z_m)`.

signal focus_world(x_m: float, z_m: float)
signal close_requested

const FILTERS: Array[String] = ["all", "birth", "death", "trade", "gen_record"]

var _lbl_title: Label = Label.new()
var _btn_close: Button = Button.new()
var _lbl_count: Label = Label.new()
var _filter_btns: Dictionary = {}
var _scroll: ScrollContainer = ScrollContainer.new()
var _list: VBoxContainer = VBoxContainer.new()
var _lbl_hint: Label = Label.new()

var _events: Array[Dictionary] = []
var _active: String = "all"
var _ticks_per_day: int = 24


func _init() -> void:
	visible = false
	set_anchors_preset(Control.PRESET_CENTER)
	custom_minimum_size = Vector2(680, 460)
	offset_left = -340
	offset_top = -230
	offset_right = 340
	offset_bottom = 230
	add_theme_stylebox_override(
		"panel",
		ThemeHelper.make_panel_style(Color(0.05, 0.08, 0.13, 0.97), Color("#a78bfa"), 12, 14, 12, 2)
	)

	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 8)
	add_child(v)

	var hdr := HBoxContainer.new()
	v.add_child(hdr)
	_lbl_title.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_lbl_title.add_theme_font_size_override("font_size", 15)
	_lbl_title.add_theme_color_override("font_color", Color("#d0bfff"))
	hdr.add_child(_lbl_title)
	_btn_close.pressed.connect(func() -> void: close_requested.emit())
	hdr.add_child(_btn_close)

	var frow := HBoxContainer.new()
	frow.add_theme_constant_override("separation", 4)
	v.add_child(frow)
	for fid: String in FILTERS:
		var b := Button.new()
		b.add_theme_font_size_override("font_size", 10)
		var captured: String = fid
		b.pressed.connect(func() -> void:
			_active = captured
			_rebuild()
		)
		frow.add_child(b)
		_filter_btns[fid] = b

	_lbl_count.add_theme_font_size_override("font_size", 10)
	_lbl_count.add_theme_color_override("font_color", Color("#94a3b8"))
	v.add_child(_lbl_count)

	_scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
	_scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	v.add_child(_scroll)
	_list.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_list.add_theme_constant_override("separation", 2)
	_scroll.add_child(_list)

	_lbl_hint.add_theme_font_size_override("font_size", 9)
	_lbl_hint.add_theme_color_override("font_color", Color("#5f7a94"))
	v.add_child(_lbl_hint)


func set_ticks_per_day(tpd: int) -> void:
	_ticks_per_day = maxi(1, tpd)


## Replace the history with a full `events_since` payload.
func set_events(events: Array) -> void:
	_events.clear()
	for raw: Variant in events:
		if raw is Dictionary:
			_events.append(raw as Dictionary)
	_rebuild()


func open() -> void:
	visible = true
	_rebuild()


func close() -> void:
	visible = false


func toggle() -> bool:
	if visible:
		close()
	else:
		open()
	return visible


func event_count() -> int:
	return _events.size()


func _rebuild() -> void:
	refresh_labels()
	for c: Node in _list.get_children():
		c.queue_free()

	var shown: int = 0
	# Newest first: the chronicle arrives oldest-first from the bridge.
	for i: int in range(_events.size() - 1, -1, -1):
		var ev: Dictionary = _events[i]
		var typ: String = String(ev.get("type", ""))
		if _active != "all" and typ != _active:
			continue
		shown += 1
		_list.add_child(_make_row(ev))

	_lbl_count.text = Loc.t("obs_chron_count", [shown, _events.size()])
	if shown == 0:
		var empty_l := Label.new()
		empty_l.text = Loc.t("obs_chron_empty")
		empty_l.add_theme_font_size_override("font_size", 11)
		empty_l.add_theme_color_override("font_color", Color("#64748b"))
		_list.add_child(empty_l)


func _make_row(ev: Dictionary) -> Control:
	var typ: String = String(ev.get("type", ""))
	var cols: Dictionary = ObserverEventFeed.COLORS.get(
		String(ObserverEventFeed.IMPORTANCE_BY_TYPE.get(typ, "info")), ObserverEventFeed.COLORS["info"]
	) as Dictionary
	var row := HBoxContainer.new()
	row.add_theme_constant_override("separation", 6)

	var ts := Label.new()
	ts.text = ObserverFormat.clock(int(ev.get("tick", 0)), _ticks_per_day)
	ts.custom_minimum_size = Vector2(74, 0)
	ts.add_theme_font_size_override("font_size", 10)
	ts.add_theme_color_override("font_color", Color("#8ea4be"))
	row.add_child(ts)

	var btn := Button.new()
	btn.text = _line_text(ev)
	btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	btn.alignment = HORIZONTAL_ALIGNMENT_LEFT
	btn.clip_text = true
	btn.add_theme_font_size_override("font_size", 11)
	ThemeHelper.style_button(btn, (cols["bg"] as Color).darkened(0.25), cols["fg"] as Color)
	var x_m: float = float(ev.get("x_m", 0.0))
	var z_m: float = float(ev.get("z_m", 0.0))
	btn.pressed.connect(func() -> void: focus_world.emit(x_m, z_m))
	row.add_child(btn)
	return row


func _line_text(ev: Dictionary) -> String:
	var typ: String = String(ev.get("type", ""))
	var agent: int = int(ev.get("agent", -1))
	match typ:
		"birth":
			var parents: Array = ev.get("parents", []) as Array
			var ids: Array[String] = []
			for p: Variant in parents:
				ids.append("#%d" % int(p))
			var ptxt: String = ", ".join(ids) if not ids.is_empty() else Loc.t("obs_agent_none")
			return Loc.t("obs_feed_birth", [agent, int(ev.get("gen", 0)), ptxt])
		"death":
			return Loc.t("obs_feed_death", [agent, String(ev.get("cause", Loc.t("unknown")))])
		"trade":
			var who: Array[String] = []
			for w: Variant in (ev.get("who", []) as Array):
				who.append("#%d" % int(w))
			var parts: Array[String] = []
			var formulas: Array = ev.get("formulas", []) as Array
			var qty: Array = ev.get("how_much", []) as Array
			for i: int in range(formulas.size()):
				parts.append("%s %s" % [ObserverFormat.num(float(qty[i])) if i < qty.size() else "?", String(formulas[i])])
			return Loc.t("obs_feed_trade", [
				", ".join(who) if not who.is_empty() else Loc.t("obs_agent_none"),
				", ".join(parts) if not parts.is_empty() else Loc.t("obs_agent_nodata"),
			])
		"gen_record":
			return Loc.t("obs_feed_gen_record", [int(ev.get("gen", 0)), agent])
	return "%s #%d" % [typ, agent]


func refresh_labels() -> void:
	_lbl_title.text = Loc.t("obs_chron_title")
	_btn_close.text = "%s [L]" % Loc.t("close")
	_lbl_hint.text = Loc.t("obs_chron_click_hint")
	for fid: String in _filter_btns.keys():
		var b: Button = _filter_btns[fid] as Button
		b.text = Loc.t("obs_chron_filter_%s" % fid)
		ThemeHelper.style_button(b, Color("#4c285e") if _active == fid else Color("#1a2b40"))
