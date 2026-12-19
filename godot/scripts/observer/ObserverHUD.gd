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
##   legend_toggled(open)
##   retry_requested / quit_requested   server-failure overlay buttons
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
signal legend_toggled(open: bool)
signal retry_requested
signal quit_requested
signal map_toggled(open: bool)
signal chronicle_toggled(open: bool)
signal tool_selected(tool_id: String)
signal emergency_seed_requested
signal lore_refresh_requested
signal atlas_refresh_requested
signal orbit_requested

const SPEED_NAMES: Array[String] = ["||", "1x", "4x", "16x", "64x"]
const ObserverStewardDockScript := preload("res://scripts/ui/ObserverStewardDock.gd")
const ObserverGoalsPanelScript := preload("res://scripts/ui/ObserverGoalsPanel.gd")
const ObserverLoreModalScript := preload("res://scripts/ui/ObserverLoreModal.gd")
const ObserverAtlasModalScript := preload("res://scripts/ui/ObserverAtlasModal.gd")

var _top_bar: PanelContainer = PanelContainer.new()
var _top_hbox: HBoxContainer = HBoxContainer.new()
var _lbl_time: Label = Label.new()
var _lbl_pop: Label = Label.new()
var _lbl_follow: Label = Label.new()
var _speed_btns: Array[Button] = []
var _btn_lang: Button = Button.new()
var _btn_hints: Button = Button.new()
var _btn_legend: Button = Button.new()
var _btn_map: Button = Button.new()
var _btn_chron: Button = Button.new()
var _btn_lore: Button = Button.new()
var _btn_atlas: Button = Button.new()
var _btn_orbit: Button = Button.new()
var _season_ring: Control = null

var _hover_pill: PanelContainer = PanelContainer.new()
var _lbl_hover: Label = Label.new()

var _feed: ObserverEventFeed = ObserverEventFeed.new()
var _card: ObserverAgentCard = ObserverAgentCard.new()
var _chronicle: ObserverChronicle = ObserverChronicle.new()
var _map: ObserverMapModal = ObserverMapModal.new()
var _welcome: ObserverWelcome = ObserverWelcome.new()
var _hints: ObserverHints = ObserverHints.new()
var _legend: ObserverLegend = ObserverLegend.new()
var _error: ObserverErrorOverlay = ObserverErrorOverlay.new()
var _steward_dock: ObserverStewardDockScript = ObserverStewardDockScript.new()
var _goals_panel: ObserverGoalsPanelScript = ObserverGoalsPanelScript.new()
var _lore_modal: ObserverLoreModalScript = ObserverLoreModalScript.new()
var _atlas_modal: ObserverAtlasModalScript = ObserverAtlasModalScript.new()
var _btn_feed_toggle: Button = Button.new()
var _feed_collapsed: bool = false

var _last_status: Dictionary = {}
var _last_ov: Dictionary = {}
var _events: Array[Dictionary] = []
var _event_keys: Dictionary = {}
var _children_by_parent: Dictionary = {}
var _hints_enabled: bool = true
var _hints_loaded: bool = false
var _welcome_shown: bool = false
var _ticks_per_day: int = 24


func _ready() -> void:
	set_anchors_preset(Control.PRESET_FULL_RECT)
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	_build_top_bar()
	_build_hover_pill()
	_add_panels()
	_wire_panels()
	_layout_right_sidebar()
	set_speed_index(1)


func _notification(what: int) -> void:
	if what == NOTIFICATION_RESIZED and is_inside_tree():
		_layout_right_sidebar()


func _layout_right_sidebar() -> void:
	var vp_h: float = get_viewport_rect().size.y
	if vp_h <= 0.0:
		vp_h = 720.0
	if _card.visible:
		var card_top: float = 56.0
		var card_bottom: float = minf(470.0, maxf(260.0, vp_h * 0.56))
		_card.offset_top = card_top
		_card.offset_bottom = card_bottom
		var feed_top: float = card_bottom + 8.0
		var avail_h: float = vp_h - feed_top - 10.0
		if avail_h >= 120.0 and not _events.is_empty() and not _feed_collapsed:
			_feed.offset_top = feed_top
			_feed.offset_bottom = minf(feed_top + 250.0, vp_h - 80.0)
			_feed.visible = true
		else:
			_feed.visible = false
	else:
		_feed.offset_top = 56.0
		_feed.offset_bottom = minf(330.0, vp_h - 80.0)
		_feed.visible = (not _events.is_empty()) and (not _feed_collapsed)


func _tr(en: String, ru: String) -> String:
	return ru if Loc.lang == "ru" else en


func _add_panels() -> void:
	_feed.name = "ObserverEventFeed"
	_card.name = "ObserverAgentCard"
	_chronicle.name = "ObserverChronicle"
	_map.name = "ObserverMapModal"
	_welcome.name = "ObserverWelcome"
	_hints.name = "ObserverHints"
	_legend.name = "ObserverLegend"
	_error.name = "ObserverErrorOverlay"
	_goals_panel.name = "ObserverGoalsPanel"
	_steward_dock.name = "ObserverStewardDock"
	_lore_modal.name = "ObserverLoreModal"
	_atlas_modal.name = "ObserverAtlasModal"
	add_child(_goals_panel)
	add_child(_feed)
	add_child(_card)
	add_child(_steward_dock)
	add_child(_chronicle)
	add_child(_map)
	add_child(_lore_modal)
	add_child(_atlas_modal)
	add_child(_welcome)
	add_child(_hints)
	add_child(_legend)
	add_child(_error)


func _wire_panels() -> void:
	_feed.focus_world.connect(func(x_m: float, z_m: float) -> void: focus_world.emit(x_m, z_m))
	_feed.focus_agent.connect(func(aid: int) -> void: focus_agent.emit(aid))

	_card.follow_requested.connect(func(aid: int) -> void: follow_requested.emit(aid))
	_card.close_requested.connect(func() -> void:
		_layout_right_sidebar()
		card_closed.emit()
	)
	_card.focus_agent_requested.connect(func(aid: int) -> void: focus_agent.emit(aid))

	_chronicle.focus_world.connect(func(x_m: float, z_m: float) -> void: focus_world.emit(x_m, z_m))
	_chronicle.close_requested.connect(func() -> void: _chronicle.close())

	_map.focus_world.connect(func(x_m: float, z_m: float) -> void: focus_world.emit(x_m, z_m))
	_map.close_requested.connect(func() -> void: _map.close())
	_map.agent_clicked.connect(func(aid: int) -> void: agent_selected.emit(aid))

	_welcome.dismissed.connect(func() -> void: pass)
	_welcome.disabled.connect(func() -> void:
		_hints_enabled = false
		_hints.set_enabled(false)
		_refresh_hints_btn()
		hints_toggled.emit(false)
	)

	_hints.disabled.connect(func() -> void:
		_hints_enabled = false
		_refresh_hints_btn()
		hints_toggled.emit(false)
	)
	_hints.shown_key.connect(func(key: String) -> void: _persist_hints())

	_error.retry_requested.connect(func() -> void: retry_requested.emit())
	_error.quit_requested.connect(func() -> void: quit_requested.emit())
	_steward_dock.tool_selected.connect(func(tid: String) -> void: tool_selected.emit(tid))
	_goals_panel.emergency_seed_requested.connect(func() -> void: emergency_seed_requested.emit())
	_lore_modal.refresh_requested.connect(func() -> void: lore_refresh_requested.emit())
	_atlas_modal.refresh_requested.connect(func() -> void: atlas_refresh_requested.emit())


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

	_top_hbox.add_theme_constant_override("separation", 6)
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
	_btn_map.tooltip_text = Loc.t("obs_btn_map_tt")
	_btn_map.pressed.connect(func() -> void: toggle_map())
	_top_hbox.add_child(_btn_map)

	_btn_chron.text = Loc.t("obs_btn_chronicle")
	_btn_chron.add_theme_font_size_override("font_size", 11)
	_btn_chron.tooltip_text = Loc.t("obs_btn_chron_tt")
	_btn_chron.pressed.connect(func() -> void: toggle_chronicle())
	_top_hbox.add_child(_btn_chron)

	_btn_lore.text = Loc.t("obs_btn_lore")
	_btn_lore.add_theme_font_size_override("font_size", 11)
	_btn_lore.tooltip_text = Loc.t("obs_btn_lore_tt")
	_btn_lore.pressed.connect(func() -> void: toggle_lore())
	_top_hbox.add_child(_btn_lore)

	_btn_atlas.text = Loc.t("obs_btn_atlas")
	_btn_atlas.add_theme_font_size_override("font_size", 11)
	_btn_atlas.tooltip_text = Loc.t("obs_btn_atlas_tt")
	_btn_atlas.pressed.connect(func() -> void: toggle_atlas())
	_top_hbox.add_child(_btn_atlas)

	_btn_orbit.text = Loc.t("obs_btn_orbit")
	_btn_orbit.add_theme_font_size_override("font_size", 11)
	_btn_orbit.tooltip_text = Loc.t("obs_btn_orbit_tt")
	_btn_orbit.pressed.connect(func() -> void: orbit_requested.emit())
	_top_hbox.add_child(_btn_orbit)

	_btn_feed_toggle.text = Loc.t("obs_feed_collapse")
	_btn_feed_toggle.add_theme_font_size_override("font_size", 11)
	_btn_feed_toggle.pressed.connect(func() -> void:
		_feed_collapsed = not _feed_collapsed
		_btn_feed_toggle.text = Loc.t("obs_feed_expand") if _feed_collapsed else Loc.t("obs_feed_collapse")
		_layout_right_sidebar()
	)
	_top_hbox.add_child(_btn_feed_toggle)

	_btn_hints.add_theme_font_size_override("font_size", 11)
	_btn_hints.pressed.connect(func() -> void:
		_hints_enabled = not _hints_enabled
		_hints.set_enabled(_hints_enabled)
		_refresh_hints_btn()
		_persist_hints()
		if _hints_enabled and not _welcome_shown:
			_welcome.show_card()
		hints_toggled.emit(_hints_enabled)
	)
	_top_hbox.add_child(_btn_hints)
	_refresh_hints_btn()

	_btn_legend.add_theme_font_size_override("font_size", 11)
	_btn_legend.pressed.connect(func() -> void: toggle_legend())
	_top_hbox.add_child(_btn_legend)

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
	_btn_hints.tooltip_text = Loc.t("obs_hints_tt")
	_btn_legend.text = Loc.t("obs_btn_legend")
	_btn_legend.tooltip_text = Loc.t("obs_btn_legend_tt")
	_btn_map.tooltip_text = Loc.t("obs_btn_map_tt")
	_btn_chron.tooltip_text = Loc.t("obs_btn_chron_tt")


## Settings file shared with GameConfig (user://settings.cfg). Hints own only
## the [hints] section; ObserverHints.save_state() merge-writes it so display
## and language settings are left alone.
func _settings_path() -> String:
	return "user://settings.cfg"


func _persist_hints() -> void:
	_hints.save_state(_settings_path())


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
	# W24: 64x is the last button; explain the speed row the first time the
	# player actually uses it.
	if idx == _speed_btns.size() - 1:
		trigger_hint("speed")


func update_status(st: Dictionary) -> void:
	var first_status: bool = _last_status.is_empty()
	_last_status = st
	_ticks_per_day = maxi(1, int(st.get("ticks_per_day", _ticks_per_day)))
	_card.set_ticks_per_day(_ticks_per_day)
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
	_goals_panel.update_status(st)
	var steward: Dictionary = st.get("steward", {}) as Dictionary
	if not steward.is_empty():
		_steward_dock.update_steward(steward)
	# W24: the first status of a session is the moment the player can act, so
	# that is when the "click an agent" hint is worth raising.
	if first_status:
		trigger_hint("click_agent")
		if int(st.get("deaths", 0)) > 0:
			trigger_hint("death")


func set_overworld(ov: Dictionary) -> void:
	_last_ov = ov
	_map.set_overworld(ov)
	_legend.set_world_colors(ov)
	if _season_ring != null:
		_season_ring.queue_redraw()


func ingest_events(events: Array) -> void:
	if not events.is_empty():
		# W24: the feed is the first thing that moves on its own; explain it
		# once, when it first has something in it.
		trigger_hint("feed")
		trigger_hint("legend")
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
	_layout_right_sidebar()


func set_children(ids: Array) -> void:
	_card.set_children(ids)


func show_agent_loading(summary: Dictionary) -> void:
	_card.show_loading(summary)
	_layout_right_sidebar()


func show_agent_details(details: Dictionary) -> void:
	_card.set_details(details)
	_layout_right_sidebar()


func hide_agent_card() -> void:
	_card.hide_card()
	_layout_right_sidebar()


func set_following_agent(agent_id: int) -> void:
	_card.set_following(agent_id)
	if agent_id < 0:
		_lbl_follow.visible = false
	else:
		_lbl_follow.visible = true
		_lbl_follow.text = Loc.t("obs_following", [agent_id])
		# W24: following is the one thing a new player cannot guess.
		trigger_hint("follow")


func show_hover(screen_pos: Vector2, summary: Dictionary) -> void:
	if summary.is_empty():
		_hover_pill.visible = false
		return
	var ad: Dictionary = summary.get("data", {}) as Dictionary
	var aid: int = int(summary.get("id", -1))
	var act: String = String(ad.get("act", ad.get("last_action_name", "idle")))
	var lim: String = String(ad.get("limiting", "?"))
	var gen: int = int(ad.get("gen", ad.get("generation", 0)))
	_lbl_hover.text = "%s · G%d · %s · %s" % [
		String(ad.get("label", "#%d" % aid)), gen, act, lim
	]
	_hover_pill.visible = true
	_hover_pill.position = screen_pos + Vector2(14, -26)


func hide_hover() -> void:
	_hover_pill.visible = false


func toggle_map() -> bool:
	_chronicle.close()
	if _legend.visible:
		_legend.close()
		legend_toggled.emit(false)
	var open: bool = _map.toggle()
	map_toggled.emit(open)
	return open


func toggle_chronicle() -> bool:
	_map.close()
	if _legend.visible:
		_legend.close()
		legend_toggled.emit(false)
	var open: bool = _chronicle.toggle()
	chronicle_toggled.emit(open)
	return open


func is_modal_open() -> bool:
	return _map.visible or _chronicle.visible or _legend.visible or _lore_modal.visible or _atlas_modal.visible


func close_modals() -> void:
	_map.close()
	_chronicle.close()
	_lore_modal.close()
	_atlas_modal.close()
	if _legend.visible:
		_legend.close()
		legend_toggled.emit(false)


func toggle_lore() -> bool:
	_map.close()
	_chronicle.close()
	_atlas_modal.close()
	if _legend.visible:
		_legend.close()
		legend_toggled.emit(false)
	return _lore_modal.toggle()


func toggle_atlas() -> bool:
	_map.close()
	_chronicle.close()
	_lore_modal.close()
	if _legend.visible:
		_legend.close()
		legend_toggled.emit(false)
	var opened: bool = _atlas_modal.toggle()
	if opened:
		atlas_refresh_requested.emit()
	return opened


func set_atlas_data(ov: Dictionary, st: Dictionary, climate: Dictionary) -> void:
	_atlas_modal.set_data(ov, st, climate)


func set_lore(data: Dictionary) -> void:
	_lore_modal.set_lore(data)


func show_welcome_if_needed() -> void:
	if _hints_enabled and not _welcome_shown:
		_welcome_shown = true
		_welcome.show_card()


func hints_enabled() -> bool:
	return _hints_enabled


# --- W24: contextual hints, legend, failure overlay ------------------------

## Load the persisted hint state ([hints] in user://settings.cfg) and apply it
## to the top-bar toggle. Called once by the scene in _ready().
func load_hint_state() -> void:
	_hints.load_state(_settings_path())
	_hints_loaded = true
	_hints_enabled = _hints.is_enabled()
	_hints.set_enabled(_hints_enabled)
	_refresh_hints_btn()


## Raise one contextual hint. Returns true when it actually appeared (hints on
## and this key never shown). The HUD persists the shown key itself.
##
## Hints stay silent until the scene has called `load_hint_state()`: raising
## them before the saved state is known would teach a returning player again.
func trigger_hint(key: String) -> bool:
	if not _hints_enabled or not _hints_loaded:
		return false
	return _hints.trigger(key)


func hints_shown_count() -> int:
	return _hints.shown_count()


func current_hint() -> String:
	return _hints.current_key()


func dismiss_hint() -> void:
	_hints._on_dismiss()


func reset_hints() -> void:
	_hints.reset()
	_persist_hints()


func toggle_legend() -> bool:
	close_modals()
	var open: bool = _legend.toggle()
	legend_toggled.emit(open)
	return open


func legend_open() -> bool:
	return _legend.visible


## Server did not come up: replace the black viewport with an explanation.
## `info` = {error, server, python, port, log} (all optional).
func show_server_failure(info: Dictionary) -> void:
	_error.show_failure(info)


func hide_server_failure() -> void:
	_error.hide_overlay()


func server_failure_shown() -> bool:
	return _error.is_shown()


func refresh_labels() -> void:
	_btn_map.text = Loc.t("obs_btn_map")
	_btn_chron.text = Loc.t("obs_btn_chronicle")
	_btn_lore.text = Loc.t("obs_btn_lore")
	_btn_lore.tooltip_text = Loc.t("obs_btn_lore_tt")
	_btn_atlas.text = Loc.t("obs_btn_atlas")
	_btn_atlas.tooltip_text = Loc.t("obs_btn_atlas_tt")
	_btn_orbit.text = Loc.t("obs_btn_orbit")
	_btn_orbit.tooltip_text = Loc.t("obs_btn_orbit_tt")
	_btn_feed_toggle.text = Loc.t("obs_feed_expand") if _feed_collapsed else Loc.t("obs_feed_collapse")
	_refresh_hints_btn()
	_feed.refresh_labels()
	_card.refresh_labels()
	_chronicle.refresh_labels()
	_map.refresh_labels()
	_welcome.refresh_labels()
	_hints.refresh_labels()
	_legend.refresh_labels()
	_error.refresh_labels()
	_steward_dock.refresh_labels()
	_goals_panel.refresh_labels()
	_lore_modal.refresh_labels()
	_atlas_modal.refresh_labels()
	if not _last_status.is_empty():
		update_status(_last_status)


func set_active_tool(tool_id: String) -> void:
	_steward_dock.set_active_tool(tool_id)


func show_steward_feedback(msg: String, is_good: bool = true) -> void:
	_goals_panel.show_feedback(msg, is_good)


func get_top_bar_hbox() -> HBoxContainer:
	return _top_hbox
