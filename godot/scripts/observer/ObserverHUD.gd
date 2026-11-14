class_name ObserverHUD
extends Control

## Observer HUD: top telemetry bar, event feed, body card, chronicle, world map,
## first-run card and hover badge.
##
## The HUD is a pure view. It never steps the simulation and never invents a
## number: everything shown comes from a bridge payload handed in by
## `Observer.gd` (status / overworld / events_since / agents_all / agent).
##
## SIGNALS OUT (consumed by Observer.gd):
##   speed_selected(idx)          speed buttons
##   follow_requested(agent_id)   "Follow" on the card
##   card_closed                  card closed by the user
##   focus_world(x_m, z_m)        feed / chronicle / map click -> camera flies
##   focus_agent(agent_id)        feed click on a single-agent event
##   agent_selected(agent_id)     map cell-card click -> scene opens the card
##   hints_toggled(enabled)
##   map_toggled(open) / chronicle_toggled(open)   (optional, for the scene)
##
## SIGNALS IN (called by Observer.gd):
##   update_status(st)            status RPC
##   set_overworld(ov)            overworld RPC (map + clock fallback)
##   ingest_events(events)        events_since payload
##   show_agent_loading(summary)  agents_all entry
##   show_agent_details(details)  agent RPC payload
##   set_children(ids)            children of the open agent
##   show_hover(pos, summary) / hide_hover()
##   set_following_agent(id)
##   toggle_map() / toggle_chronicle() / is_modal_open()

signal speed_selected(speed_idx: int)
signal follow_requested(agent_id: int)
signal card_closed
signal focus_world(x_m: float, z_m: float)
signal focus_agent(agent_id: int)
signal agent_selected(agent_id: int)
signal hints_toggled(enabled: bool)
signal map_toggled(open: bool)
signal chronicle_toggled(open: bool)

const SPEED_NAMES: Array[String] = ["||", "1x", "4x", "16x", "64x"]

var _top_bar: PanelContainer = PanelContainer.new()
var _top_hbox: HBoxContainer = HBoxContainer.new()
var _lbl_time: Label = Label.new()
var _lbl_pop: Label = Label.new()
var _lbl_follow: Label = Label.new()
var _speed_btns: Array[Button] = []
var _btn_lang: Button = Button.new()
var _btn_hints: Button = Button.new()
var _btn_map: Button = Button.new()
var _btn_chron: Button = Button.new()
var _season_ring: Control = null

var _hover_pill: PanelContainer = PanelContainer.new()
var _lbl_hover: Label = Label.new()

var _feed: ObserverEventFeed = ObserverEventFeed.new()
var _card: ObserverAgentCard = ObserverAgentCard.new()
var _chronicle: ObserverChronicle = ObserverChronicle.new()
var _map: ObserverMapModal = ObserverMapModal.new()
var _welcome: ObserverWelcome = ObserverWelcome.new()

var _last_status: Dictionary = {}
var _last_ov: Dictionary = {}
var _events: Array[Dictionary] = []
var _event_keys: Dictionary = {}
var _children_by_parent: Dictionary = {}
var _hints_enabled: bool = true
var _welcome_shown: bool = false
var _ticks_per_day: int = 24


func _ready() -> void:
	set_anchors_preset(Control.PRESET_FULL_RECT)
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	_build_top_bar()
	_build_hover_pill()
	_add_panels()
	_wire_panels()
	set_speed_index(1)


func _tr(en: String, ru: String) -> String:
	return ru if Loc.lang == "ru" else en


func _add_panels() -> void:
	_feed.name = "ObserverEventFeed"
	_card.name = "ObserverAgentCard"
	_chronicle.name = "ObserverChronicle"
	_map.name = "ObserverMapModal"
	_welcome.name = "ObserverWelcome"
	add_child(_feed)
	add_child(_card)
	add_child(_chronicle)
	add_child(_map)
	add_child(_welcome)


func _wire_panels() -> void:
	_feed.focus_world.connect(func(x_m: float, z_m: float) -> void: focus_world.emit(x_m, z_m))
	_feed.focus_agent.connect(func(aid: int) -> void: focus_agent.emit(aid))

	_card.follow_requested.connect(func(aid: int) -> void: follow_requested.emit(aid))
	_card.close_requested.connect(func() -> void: card_closed.emit())
	_card.focus_agent_requested.connect(func(aid: int) -> void: focus_agent.emit(aid))

	_chronicle.focus_world.connect(func(x_m: float, z_m: float) -> void: focus_world.emit(x_m, z_m))
	_chronicle.close_requested.connect(func() -> void: _chronicle.close())

	_map.focus_world.connect(func(x_m: float, z_m: float) -> void: focus_world.emit(x_m, z_m))
	_map.close_requested.connect(func() -> void: _map.close())
	_map.agent_clicked.connect(func(aid: int) -> void: agent_selected.emit(aid))

	_welcome.dismissed.connect(func() -> void: pass)
	_welcome.disabled.connect(func() -> void:
		_hints_enabled = false
		_refresh_hints_btn()
		hints_toggled.emit(false)
	)


# --- top bar ---------------------------------------------------------------

func _build_top_bar() -> void:
	_top_bar.set_anchors_preset(Control.PRESET_TOP_WIDE)
	_top_bar.offset_left = 10
	_top_bar.offset_top = 8
	_top_bar.offset_right = -10
	_top_bar.offset_bottom = 48
	_top_bar.add_theme_stylebox_override(
		"panel",
		ThemeHelper.make_panel_style(Color(0.05, 0.08, 0.13, 0.86), Color(0.28, 0.45, 0.64, 0.62), 8, 12, 6)
	)
	add_child(_top_bar)

	_top_hbox.add_theme_constant_override("separation", 10)
	_top_bar.add_child(_top_hbox)

	# Season ring: a small clock face drawn from the bridge's season_phase.
	_season_ring = Control.new()
	_season_ring.custom_minimum_size = Vector2(30, 30)
	_season_ring.mouse_filter = Control.MOUSE_FILTER_STOP
	_season_ring.draw.connect(_draw_season_ring)
	_top_hbox.add_child(_season_ring)

	_lbl_time.text = Loc.t("day_hour", [0, 0, 0])
	_lbl_time.add_theme_font_size_override("font_size", 12)
	_top_hbox.add_child(_lbl_time)
	_top_hbox.add_child(VSeparator.new())

	var speed_box := HBoxContainer.new()
	speed_box.add_theme_constant_override("separation", 3)
	_top_hbox.add_child(speed_box)
	for i: int in range(SPEED_NAMES.size()):
		var btn := Button.new()
		btn.text = SPEED_NAMES[i]
		btn.toggle_mode = true
		btn.add_theme_font_size_override("font_size", 11)
		var idx: int = i
		btn.pressed.connect(func() -> void:
			set_speed_index(idx)
			speed_selected.emit(idx)
		)
		speed_box.add_child(btn)
		_speed_btns.append(btn)

	_top_hbox.add_child(VSeparator.new())
	_lbl_pop.text = "%s  |  %s  |  %s  |  %s" % [
		Loc.t("obs_top_alive", [0]), Loc.t("obs_top_births", [0]),
		Loc.t("obs_top_deaths", [0]), Loc.t("obs_top_gen", [0]),
	]
	_lbl_pop.add_theme_font_size_override("font_size", 12)
	_top_hbox.add_child(_lbl_pop)

	var spacer := Control.new()
	spacer.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	spacer.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_top_hbox.add_child(spacer)

	_lbl_follow.visible = false
	_lbl_follow.add_theme_color_override("font_color", Color("#63e6be"))
	_lbl_follow.add_theme_font_size_override("font_size", 12)
	_top_hbox.add_child(_lbl_follow)

	_btn_map.text = Loc.t("obs_btn_map")
	_btn_map.add_theme_font_size_override("font_size", 11)
	_btn_map.pressed.connect(func() -> void: toggle_map())
	_top_hbox.add_child(_btn_map)

	_btn_chron.text = Loc.t("obs_btn_chronicle")
	_btn_chron.add_theme_font_size_override("font_size", 11)
	_btn_chron.pressed.connect(func() -> void: toggle_chronicle())
	_top_hbox.add_child(_btn_chron)

	_btn_hints.add_theme_font_size_override("font_size", 11)
	_btn_hints.pressed.connect(func() -> void:
		_hints_enabled = not _hints_enabled
		_refresh_hints_btn()
		if _hints_enabled and not _welcome_shown:
			_welcome.show_card()
		hints_toggled.emit(_hints_enabled)
	)
	_top_hbox.add_child(_btn_hints)
	_refresh_hints_btn()

	_btn_lang.text = Loc.lang.to_upper()
	_btn_lang.add_theme_font_size_override("font_size", 11)
	_btn_lang.pressed.connect(func() -> void:
		Loc.toggle_lang()
		_btn_lang.text = Loc.lang.to_upper()
		refresh_labels()
	)
	_top_hbox.add_child(_btn_lang)


func _refresh_hints_btn() -> void:
	_btn_hints.text = Loc.t("obs_hints_btn", [Loc.t("obs_on") if _hints_enabled else Loc.t("obs_off")])


func _draw_season_ring() -> void:
	if _season_ring == null:
		return
	var sz: Vector2 = _season_ring.size
	var c: float = minf(sz.x, sz.y) * 0.5
	var radius: float = minf(sz.x, sz.y) * 0.5 - 2.0
	_season_ring.draw_arc(Vector2(c, c), radius, 0.0, TAU, 28, Color(0.28, 0.45, 0.64, 0.9), 1.5)
	if not _last_status.has("season_phase") and not _last_ov.has("season_phase"):
		return
	var phase: float = float(_last_status.get("season_phase", _last_ov.get("season_phase", 0.0)))
	# Season phase runs 0..1 of the planetary year; the arc fills that share.
	_season_ring.draw_arc(Vector2(c, c), radius, -PI * 0.5, -PI * 0.5 + TAU * phase, 28, Color("#fbbf24"), 2.5)
	var hour: int = int(_last_status.get("hour", _last_ov.get("hour", 0)))
	var ang: float = deg_to_rad(ObserverFormat.world_hour_angle_deg(hour, _ticks_per_day)) - PI * 0.5
	var tip := Vector2(c, c) + Vector2(cos(ang), sin(ang)) * radius
	_season_ring.draw_line(Vector2(c, c), tip, Color("#7dd3fc"), 2.0)


# --- hover pill ------------------------------------------------------------

func _build_hover_pill() -> void:
	_hover_pill.visible = false
	_hover_pill.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_hover_pill.add_theme_stylebox_override(
		"panel",
		ThemeHelper.make_panel_style(Color(0.04, 0.06, 0.10, 0.90), Color(0.38, 0.62, 0.82, 0.72), 6, 8, 4)
	)
	add_child(_hover_pill)
	_lbl_hover.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_lbl_hover.add_theme_font_size_override("font_size", 11)
	_hover_pill.add_child(_lbl_hover)


# --- public API ------------------------------------------------------------

func set_speed_index(idx: int) -> void:
	for i: int in range(_speed_btns.size()):
		_speed_btns[i].set_pressed_no_signal(i == idx)


func update_status(st: Dictionary) -> void:
	_last_status = st
	_ticks_per_day = maxi(1, int(st.get("ticks_per_day", _ticks_per_day)))
	var tick: int = int(st.get("tick", 0))
	if st.has("day") and st.has("hour"):
		_lbl_time.text = "%s • %02d:00  (t=%d)" % [Loc.t("obs_top_day", [int(st["day"])]), int(st["hour"]), tick]
	else:
		_lbl_time.text = Loc.t("day_hour", [tick / _ticks_per_day, tick % _ticks_per_day, tick])
	if st.has("season_phase"):
		_lbl_time.tooltip_text = Loc.t("obs_top_season_tt", [float(st["season_phase"]), _ticks_per_day])
		_lbl_time.text += "  ·  " + Loc.t("obs_top_season", [ObserverFormat.season_pct(float(st["season_phase"]))])

	_lbl_pop.text = "%s  |  %s  |  %s  |  %s" % [
		Loc.t("obs_top_alive", [int(st.get("alive", 0))]),
		Loc.t("obs_top_births", [int(st.get("births", 0))]),
		Loc.t("obs_top_deaths", [int(st.get("deaths", 0))]),
		Loc.t("obs_top_gen", [int(st.get("max_generation", 0))]),
	]
	if _season_ring != null:
		_season_ring.queue_redraw()


func set_overworld(ov: Dictionary) -> void:
	_last_ov = ov
	_map.set_overworld(ov)
	if _season_ring != null:
		_season_ring.queue_redraw()


func ingest_events(events: Array) -> void:
	if not events.is_empty():
		_feed.visible = true
	_feed.set_ticks_per_day(_ticks_per_day)
	_feed.ingest_events(events)
	# Mirror the bridge's chronicle ring (4096 entries) so the modal opens
	# instantly. `events_since(tick)` is inclusive of `tick`, so the same event
	# can arrive twice across steps; de-duplicate on the bridge's own fields.
	for raw: Variant in events:
		if not (raw is Dictionary):
			continue
		var ev: Dictionary = raw as Dictionary
		var key: String = "%d|%s|%d|%s" % [
			int(ev.get("tick", 0)), String(ev.get("type", "")),
			int(ev.get("agent", -1)), str(ev.get("who", "")),
		]
		if _event_keys.has(key):
			continue
		_event_keys[key] = true
		_events.append(ev)
	while _events.size() > 4096:
		var dropped: Dictionary = _events.pop_front()
		_event_keys.erase("%d|%s|%d|%s" % [
			int(dropped.get("tick", 0)), String(dropped.get("type", "")),
			int(dropped.get("agent", -1)), str(dropped.get("who", "")),
		])
	_chronicle.set_ticks_per_day(_ticks_per_day)
	_chronicle.set_events(_events)


func set_children(ids: Array) -> void:
	_card.set_children(ids)


func show_agent_loading(summary: Dictionary) -> void:
	_card.show_loading(summary)


func show_agent_details(details: Dictionary) -> void:
	_card.set_details(details)


func hide_agent_card() -> void:
	_card.hide_card()


func set_following_agent(agent_id: int) -> void:
	_card.set_following(agent_id)
	if agent_id < 0:
		_lbl_follow.visible = false
	else:
		_lbl_follow.visible = true
		_lbl_follow.text = Loc.t("obs_following", [agent_id])


func show_hover(screen_pos: Vector2, summary: Dictionary) -> void:
	if summary.is_empty():
		_hover_pill.visible = false
		return
	var ad: Dictionary = summary.get("data", {}) as Dictionary
	var aid: int = int(summary.get("id", -1))
	var act: String = String(ad.get("act", ad.get("last_action_name", "idle")))
	var lim: String = String(ad.get("limiting", "?"))
	var gen: int = int(ad.get("gen", ad.get("generation", 0)))
	_lbl_hover.text = "#%d · G%d · %s · %s" % [aid, gen, act, lim]
	_hover_pill.visible = true
	_hover_pill.position = screen_pos + Vector2(14, -26)


func hide_hover() -> void:
	_hover_pill.visible = false


func toggle_map() -> bool:
	_chronicle.close()
	var open: bool = _map.toggle()
	map_toggled.emit(open)
	return open


func toggle_chronicle() -> bool:
	_map.close()
	var open: bool = _chronicle.toggle()
	chronicle_toggled.emit(open)
	return open


func is_modal_open() -> bool:
	return _map.visible or _chronicle.visible


func close_modals() -> void:
	_map.close()
	_chronicle.close()


func show_welcome_if_needed() -> void:
	if _hints_enabled and not _welcome_shown:
		_welcome_shown = true
		_welcome.show_card()


func hints_enabled() -> bool:
	return _hints_enabled


func refresh_labels() -> void:
	_btn_map.text = Loc.t("obs_btn_map")
	_btn_chron.text = Loc.t("obs_btn_chronicle")
	_refresh_hints_btn()
	_feed.refresh_labels()
	_card.refresh_labels()
	_chronicle.refresh_labels()
	_map.refresh_labels()
	_welcome.refresh_labels()
	if not _last_status.is_empty():
		update_status(_last_status)


func get_top_bar_hbox() -> HBoxContainer:
	return _top_hbox
