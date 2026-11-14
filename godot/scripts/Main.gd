extends Control

const PROP_KEYS: Array[String] = [
	"energy_yield", "toxicity", "nutrition", "density", "hardness",
	"stability", "threshold", "retention", "power", "defense",
]
const ROLE_KEYS: Array[String] = ["move", "carry", "harvest", "store", "react", "defend"]
const SPEED_INTERVALS: Array[float] = [0.50, 0.14, 0.04]
const SPEED_LABELS: Array[String] = ["1×", "4×", "16×"]

var bridge: BridgeClient = BridgeClient.new()
var world: VoxelWorldManager = VoxelWorldManager.new()

var _viewport_container: SubViewportContainer = SubViewportContainer.new()
var _subviewport: SubViewport = SubViewport.new()

var _auto_play: bool = false
var _auto_accum: float = 0.0
var _speed_idx: int = 0
var _busy_step: bool = false
var _world_spawned: bool = false
var _world_reset_done: bool = false
var _player_was_alive: bool = false

var _walking_to_cell: bool = false
var _walk_target: Vector2i = Vector2i(-1, -1)
var _walk_accum: float = 0.0

var _screenshot_path: String = ""
var _step_before_shot: int = 0
var _open_ui_arg: String = ""
var _shot_pending: bool = false

var _status_data: Dictionary = {}
var _overworld_data: Dictionary = {}
var _player_data: Dictionary = {}
var _current_chunk_data: Dictionary = {}
var _viewed_cell: Vector2i = Vector2i(0, 0)

# Dynamic 9-slot real chemical compound hotbar
var _hotbar_cids: Array[int] = [-1, -1, -1, -1, -1, -1, -1, -1, -1]
var _hotbar_pinned: Array[bool] = [false, false, false, false, false, false, false, false, false]
var _hotbar_idx: int = 0
var _optimistic_inv_delta: Dictionary = {}

# Current aim & interaction target
var _aim_hit: Dictionary = {}
var _aim_wpos: Vector3i = Vector3i(-999999, -999999, -999999)
var _aim_cid: int = VoxelCatalog.AIR_CID
var _aim_temp_k: float = 288.15
var _selected_actor_data: Dictionary = {}
var _selected_target_id: int = -1

# Minimal corner HUD widgets (>88% open 3D viewport)
var _crosshair: Control = Control.new()
var _lbl_zone_meta: Label = Label.new()
var _lbl_clock_sub: Label = Label.new()
var _btn_mode: Button = Button.new()
var _btn_play: Button = Button.new()
var _btn_speed: Button = Button.new()
var _btn_time: Button = Button.new()

var _lbl_aim: Label = Label.new()

var _trpg_stat_labels: Dictionary = {}
var _lbl_telemetry_sub: Label = Label.new()
var _lbl_goal_pill: Label = Label.new()
var _btn_autopilot: Button = Button.new()
var _btn_lang: Button = Button.new()
var _btn_hints_toggle: Button = Button.new()

var _needs_panel: BodyNeedsPanel = BodyNeedsPanel.new()
var _event_feed: EventFeedPanel = EventFeedPanel.new()
var _hints_panel: ContextualHints = ContextualHints.new()

var _hotbar_panel: PanelContainer = PanelContainer.new()
var _hotbar_btns: Array[Button] = []
var _hotbar_slot_views: Array[Dictionary] = []

var _toast_card: PanelContainer = PanelContainer.new()
var _toast_box: RichTextLabel = RichTextLabel.new()
var _toast_lines: Array[String] = []
var _toast_ttl: float = 0.0

# On-demand modals
var _catalog_modal: PanelContainer = PanelContainer.new()
var _lbl_catalog_title: Label = Label.new()
var _catalog_grid: GridContainer = GridContainer.new()

var _science_modal: PanelContainer = PanelContainer.new()
var _txt_science: RichTextLabel = RichTextLabel.new()

var _matter_modal: PanelContainer = PanelContainer.new()
var _lbl_matter_title: Label = Label.new()
var _matter_body: VBoxContainer = VBoxContainer.new()

var _map_modal: OverworldMapModal = OverworldMapModal.new()
var _chronicle_modal: ChronicleModal = ChronicleModal.new()
var _agent_modal: AgentCardModal = AgentCardModal.new()
var _death_modal: DeathRecapModal = DeathRecapModal.new()

var _settings_modal: PanelContainer = PanelContainer.new()
var _help_modal: PanelContainer = PanelContainer.new()
var _htxt_help: RichTextLabel = RichTextLabel.new()
var _new_world_modal: PanelContainer = PanelContainer.new()
var _spin_seed: SpinBox = SpinBox.new()
var _opt_size: OptionButton = OptionButton.new()


func _ready() -> void:
	set_anchors_preset(Control.PRESET_FULL_RECT)
	theme = ThemeHelper.build_app_theme()
	_parse_screenshot_args()
	VoxelCatalog.ensure_defaults(["C", "H", "N", "O", "P", "S"])

	bridge.port = 18765 + (Time.get_ticks_msec() % 400)
	add_child(bridge)
	bridge.connected.connect(_on_bridge_connected)
	bridge.rpc_error.connect(_on_bridge_error)
	bridge.disconnected.connect(_on_bridge_disconnected)

	world.voxel_harvested.connect(_on_voxel_harvested)
	world.chemistry_event.connect(_on_chemistry_event)
	world.player.chunk_crossed.connect(_on_player_chunk_crossed)
	world.player.voxel_break_requested.connect(_on_voxel_break_requested)
	world.player.voxel_place_requested.connect(_on_voxel_place_requested)
	world.player.voxel_react_requested.connect(_on_voxel_react_requested)
	world.player.voxel_aim_changed.connect(_on_voxel_aim_changed)
	world.player.terrain_sculpt_requested.connect(_on_terrain_sculpt_requested)

	_build_ui()
	_rebuild_hotbar_from_sim()
	_refresh_hotbar_ui()
	_toast(Loc.t("msg_bridge_start", [bridge.port]), "#74c0fc")
	bridge.start_bridge()


func _exit_tree() -> void:
	Input.set_mouse_mode(Input.MOUSE_MODE_VISIBLE)
	bridge.close_bridge()


func _parse_screenshot_args() -> void:
	for arg: String in OS.get_cmdline_user_args():
		if arg.begins_with("--screenshot="):
			_screenshot_path = arg.substr(13)
		elif arg.begins_with("--step-before-shot="):
			_step_before_shot = int(arg.substr(19))
		elif arg.begins_with("--open-ui="):
			_open_ui_arg = arg.substr(10).strip_edges().to_lower()


func _save_dir_path() -> String:
	var godot_dir: String = ProjectSettings.globalize_path("res://").simplify_path().trim_suffix("/")
	return godot_dir.path_join("saves/quicksave.npz")


func _build_ui() -> void:
	_viewport_container.set_anchors_preset(Control.PRESET_FULL_RECT)
	_viewport_container.stretch = true
	_viewport_container.mouse_filter = Control.MOUSE_FILTER_PASS
	_viewport_container.gui_input.connect(_on_viewport_gui_input)
	add_child(_viewport_container)

	_subviewport.own_world_3d = true
	_subviewport.msaa_3d = Viewport.MSAA_2X
	_subviewport.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	_subviewport.physics_object_picking = false
	_viewport_container.add_child(_subviewport)
	_subviewport.add_child(world)

	var hud := Control.new()
	hud.set_anchors_preset(Control.PRESET_FULL_RECT)
	hud.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(hud)

	_crosshair.set_anchors_preset(Control.PRESET_CENTER)
	_crosshair.custom_minimum_size = Vector2(18, 18)
	_crosshair.offset_left = -9
	_crosshair.offset_top = -9
	_crosshair.offset_right = 9
	_crosshair.offset_bottom = 9
	_crosshair.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_crosshair.draw.connect(_draw_crosshair)
	hud.add_child(_crosshair)

	_build_top_left_badge(hud)
	_build_top_center_aim_pill(hud)
	_build_top_right_pill(hud)
	_build_side_panels(hud)
	_build_hotbar_hud(hud)
	_build_toast_feed(hud)
	_build_modals(hud)


func _draw_crosshair() -> void:
	var c := Vector2(9.0, 9.0)
	var col := Color(0.95, 0.98, 1.0, 0.80)
	_crosshair.draw_line(c + Vector2(-5, 0), c + Vector2(-2, 0), col, 1.5)
	_crosshair.draw_line(c + Vector2(2, 0), c + Vector2(5, 0), col, 1.5)
	_crosshair.draw_line(c + Vector2(0, -5), c + Vector2(0, -2), col, 1.5)
	_crosshair.draw_line(c + Vector2(0, 2), c + Vector2(0, 5), col, 1.5)


func _build_top_left_badge(parent: Control) -> void:
	var card := PanelContainer.new()
	card.set_anchors_preset(Control.PRESET_TOP_LEFT)
	card.offset_left = 10
	card.offset_top = 10
	card.add_theme_stylebox_override(
		"panel",
		ThemeHelper.make_panel_style(Color(0.05, 0.08, 0.13, 0.78), Color(0.28, 0.45, 0.64, 0.62), 9, 9, 6)
	)
	parent.add_child(card)

	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 3)
	card.add_child(v)

	_lbl_zone_meta.text = "Plain • (0,0) • 288.2K"
	_lbl_zone_meta.add_theme_font_size_override("font_size", 11)
	_lbl_zone_meta.add_theme_color_override("font_color", Color("#dbeafe"))
	v.add_child(_lbl_zone_meta)

	_lbl_clock_sub.text = "Day 1 • 00:00 (t=0) • 1 tick = 1 hour"
	_lbl_clock_sub.add_theme_font_size_override("font_size", 10)
	_lbl_clock_sub.add_theme_color_override("font_color", Color("#93c5fd"))
	v.add_child(_lbl_clock_sub)

	var row := HBoxContainer.new()
	row.add_theme_constant_override("separation", 4)
	v.add_child(row)

	_btn_mode.text = Loc.t("mode_surv")
	_btn_mode.add_theme_font_size_override("font_size", 10)
	ThemeHelper.style_button(_btn_mode, Color("#1b4332"))
	_btn_mode.pressed.connect(_toggle_game_mode)
	row.add_child(_btn_mode)

	_btn_play.text = Loc.t("play")
	_btn_play.add_theme_font_size_override("font_size", 10)
	ThemeHelper.style_button(_btn_play, Color("#184e43"))
	_btn_play.pressed.connect(_toggle_autoplay)
	row.add_child(_btn_play)

	_btn_speed.text = SPEED_LABELS[_speed_idx]
	_btn_speed.tooltip_text = Loc.t("tick_hour_note")
	_btn_speed.add_theme_font_size_override("font_size", 10)
	_btn_speed.pressed.connect(_cycle_speed)
	row.add_child(_btn_speed)

	_btn_time.text = Loc.t("tod_day")
	_btn_time.add_theme_font_size_override("font_size", 10)
	ThemeHelper.style_button(_btn_time, Color("#243b55"))
	_btn_time.pressed.connect(_cycle_time_of_day)
	row.add_child(_btn_time)


func _build_top_center_aim_pill(parent: Control) -> void:
	var wrap := CenterContainer.new()
	wrap.set_anchors_preset(Control.PRESET_TOP_WIDE)
	wrap.offset_top = 10
	wrap.offset_left = 290
	wrap.offset_right = -390
	wrap.mouse_filter = Control.MOUSE_FILTER_IGNORE
	parent.add_child(wrap)

	var pill := PanelContainer.new()
	pill.mouse_filter = Control.MOUSE_FILTER_IGNORE
	pill.add_theme_stylebox_override(
		"panel",
		ThemeHelper.make_panel_style(Color(0.04, 0.07, 0.12, 0.74), Color(0.30, 0.50, 0.70, 0.58), 9, 10, 4)
	)
	wrap.add_child(pill)

	_lbl_aim.text = Loc.t("aim_default")
	_lbl_aim.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_lbl_aim.add_theme_font_size_override("font_size", 11)
	_lbl_aim.add_theme_color_override("font_color", Color("#e2e8f0"))
	pill.add_child(_lbl_aim)


func _build_top_right_pill(parent: Control) -> void:
	var card := PanelContainer.new()
	card.set_anchors_preset(Control.PRESET_TOP_RIGHT)
	card.grow_horizontal = Control.GROW_DIRECTION_BEGIN
	card.offset_left = -430
	card.offset_top = 10
	card.offset_right = -10
	card.add_theme_stylebox_override(
		"panel",
		ThemeHelper.make_panel_style(Color(0.05, 0.08, 0.13, 0.78), Color(0.28, 0.45, 0.64, 0.62), 9, 9, 6)
	)
	parent.add_child(card)

	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 4)
	card.add_child(v)

	# Reverse-TRPG x/128 # y sensor badges (hover for causal SI breakdown)
	var trpg_row := HBoxContainer.new()
	trpg_row.alignment = BoxContainer.ALIGNMENT_END
	trpg_row.add_theme_constant_override("separation", 6)
	v.add_child(trpg_row)

	_trpg_stat_labels.clear()
	for abbr: String in ["VIT", "STA", "STR", "MET"]:
		var pill := PanelContainer.new()
		pill.mouse_filter = Control.MOUSE_FILTER_PASS
		pill.add_theme_stylebox_override(
			"panel",
			ThemeHelper.make_panel_style(Color(0.08, 0.13, 0.21, 0.90), Color(0.30, 0.50, 0.72, 0.70), 6, 6, 2)
		)
		trpg_row.add_child(pill)

		var lbl := Label.new()
		lbl.text = "%s --/128" % abbr
		lbl.mouse_filter = Control.MOUSE_FILTER_PASS
		lbl.add_theme_font_size_override("font_size", 10)
		lbl.add_theme_color_override("font_color", Color("#a5f3fc") if abbr in ["VIT", "STA"] else Color("#cbd5e1"))
		pill.add_child(lbl)
		_trpg_stat_labels[abbr] = {"pill": pill, "label": lbl}

	_lbl_telemetry_sub.text = "Lim:— • φ=1.00 • —"
	_lbl_telemetry_sub.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	_lbl_telemetry_sub.add_theme_font_size_override("font_size", 10)
	_lbl_telemetry_sub.add_theme_color_override("font_color", Color("#fde68a"))
	v.add_child(_lbl_telemetry_sub)

	_lbl_goal_pill.text = Loc.t("goals_fmt", [0, 5, "—"])
	_lbl_goal_pill.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	_lbl_goal_pill.clip_text = true
	_lbl_goal_pill.add_theme_font_size_override("font_size", 10)
	_lbl_goal_pill.add_theme_color_override("font_color", Color("#99f6e4"))
	v.add_child(_lbl_goal_pill)

	var row := HBoxContainer.new()
	row.alignment = BoxContainer.ALIGNMENT_END
	row.add_theme_constant_override("separation", 4)
	row.name = "TopNavRow"
	v.add_child(row)

	var b_map := Button.new()
	b_map.name = "BtnMap"
	b_map.text = Loc.t("btn_map")
	b_map.add_theme_font_size_override("font_size", 10)
	b_map.pressed.connect(_toggle_map_modal)
	row.add_child(b_map)

	var b_chr := Button.new()
	b_chr.name = "BtnChron"
	b_chr.text = Loc.t("btn_chronicle")
	b_chr.add_theme_font_size_override("font_size", 10)
	b_chr.pressed.connect(_toggle_chronicle_modal)
	row.add_child(b_chr)

	var b_cat := Button.new()
	b_cat.name = "BtnCat"
	b_cat.text = Loc.t("btn_catalog")
	b_cat.add_theme_font_size_override("font_size", 10)
	ThemeHelper.style_button(b_cat, Color("#3b2d54"))
	b_cat.pressed.connect(_toggle_catalog_modal)
	row.add_child(b_cat)

	var b_sci := Button.new()
	b_sci.name = "BtnSci"
	b_sci.text = Loc.t("btn_science")
	b_sci.add_theme_font_size_override("font_size", 10)
	b_sci.pressed.connect(_toggle_science_modal)
	row.add_child(b_sci)

	var b_lab := Button.new()
	b_lab.name = "BtnLab"
	b_lab.text = Loc.t("btn_lab")
	b_lab.add_theme_font_size_override("font_size", 10)
	ThemeHelper.style_button(b_lab, Color("#4c285e"))
	b_lab.pressed.connect(_toggle_matter_modal)
	row.add_child(b_lab)

	var b_esc := Button.new()
	b_esc.name = "BtnMenu"
	b_esc.text = Loc.t("btn_menu")
	b_esc.add_theme_font_size_override("font_size", 10)
	ThemeHelper.style_button(b_esc, Color("#243b55"))
	b_esc.pressed.connect(_toggle_settings_modal)
	row.add_child(b_esc)


func _build_side_panels(parent: Control) -> void:
	_needs_panel.harvest_requested.connect(_harvest_limiting_element)
	_needs_panel.consume_requested.connect(_consume_best_food)
	_needs_panel.focus_map_cell.connect(_open_map_at_cell)
	parent.add_child(_needs_panel)

	_event_feed.event_clicked.connect(_open_map_at_cell)
	parent.add_child(_event_feed)

	parent.add_child(_hints_panel)


func _build_hotbar_hud(parent: Control) -> void:
	var hb_wrap := CenterContainer.new()
	hb_wrap.set_anchors_preset(Control.PRESET_BOTTOM_WIDE)
	hb_wrap.offset_top = -66
	hb_wrap.offset_bottom = -8
	hb_wrap.mouse_filter = Control.MOUSE_FILTER_IGNORE
	parent.add_child(hb_wrap)

	_hotbar_panel.add_theme_stylebox_override(
		"panel",
		ThemeHelper.make_panel_style(Color(0.05, 0.08, 0.13, 0.84), Color(0.32, 0.52, 0.72, 0.72), 10, 6, 4)
	)
	hb_wrap.add_child(_hotbar_panel)

	var hb := HBoxContainer.new()
	hb.add_theme_constant_override("separation", 4)
	_hotbar_panel.add_child(hb)

	_hotbar_btns.clear()
	_hotbar_slot_views.clear()
	for i: int in range(9):
		var btn := Button.new()
		btn.custom_minimum_size = Vector2(84, 48)
		btn.clip_text = true
		var slot: int = i
		btn.pressed.connect(func() -> void:
			_hotbar_idx = slot
			_refresh_hotbar_ui()
			_update_aim_banner()
		)
		hb.add_child(btn)
		_hotbar_btns.append(btn)

		var inner := VBoxContainer.new()
		inner.set_anchors_preset(Control.PRESET_FULL_RECT)
		inner.offset_left = 5
		inner.offset_top = 4
		inner.offset_right = -5
		inner.offset_bottom = -4
		inner.mouse_filter = Control.MOUSE_FILTER_IGNORE
		inner.add_theme_constant_override("separation", 2)
		btn.add_child(inner)

		var top_r := HBoxContainer.new()
		top_r.mouse_filter = Control.MOUSE_FILTER_IGNORE
		top_r.add_theme_constant_override("separation", 4)
		inner.add_child(top_r)

		var idx_lbl := Label.new()
		idx_lbl.text = str(i + 1)
		idx_lbl.mouse_filter = Control.MOUSE_FILTER_IGNORE
		idx_lbl.add_theme_font_size_override("font_size", 9)
		idx_lbl.add_theme_color_override("font_color", Color("#94a3b8"))
		top_r.add_child(idx_lbl)

		var swatch := ColorRect.new()
		swatch.custom_minimum_size = Vector2(10, 10)
		swatch.size_flags_vertical = Control.SIZE_SHRINK_CENTER
		swatch.mouse_filter = Control.MOUSE_FILTER_IGNORE
		swatch.color = Color("#64748b")
		top_r.add_child(swatch)

		var form_lbl := Label.new()
		form_lbl.text = "—"
		form_lbl.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		form_lbl.clip_text = true
		form_lbl.mouse_filter = Control.MOUSE_FILTER_IGNORE
		form_lbl.add_theme_font_size_override("font_size", 11)
		form_lbl.add_theme_color_override("font_color", Color("#f8fafc"))
		top_r.add_child(form_lbl)

		var bot_r := HBoxContainer.new()
		bot_r.mouse_filter = Control.MOUSE_FILTER_IGNORE
		bot_r.add_theme_constant_override("separation", 3)
		inner.add_child(bot_r)

		var role_lbl := Label.new()
		role_lbl.text = "—"
		role_lbl.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		role_lbl.clip_text = true
		role_lbl.mouse_filter = Control.MOUSE_FILTER_IGNORE
		role_lbl.add_theme_font_size_override("font_size", 9)
		role_lbl.add_theme_color_override("font_color", Color("#7dd3fc"))
		bot_r.add_child(role_lbl)

		var qty_lbl := Label.new()
		qty_lbl.text = "0.0"
		qty_lbl.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
		qty_lbl.mouse_filter = Control.MOUSE_FILTER_IGNORE
		qty_lbl.add_theme_font_size_override("font_size", 9)
		qty_lbl.add_theme_color_override("font_color", Color("#fde68a"))
		bot_r.add_child(qty_lbl)

		_hotbar_slot_views.append({
			"swatch": swatch,
			"formula": form_lbl,
			"role": role_lbl,
			"qty": qty_lbl,
		})


func _build_toast_feed(parent: Control) -> void:
	_toast_card.set_anchors_preset(Control.PRESET_BOTTOM_RIGHT)
	_toast_card.offset_left = -280
	_toast_card.offset_top = -142
	_toast_card.offset_right = -10
	_toast_card.offset_bottom = -72
	_toast_card.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_toast_card.visible = false
	_toast_card.add_theme_stylebox_override(
		"panel",
		ThemeHelper.make_panel_style(Color(0.04, 0.07, 0.12, 0.68), Color(0.24, 0.39, 0.55, 0.42), 8, 8, 5)
	)
	parent.add_child(_toast_card)

	_toast_box.bbcode_enabled = true
	_toast_box.scroll_following = true
	_toast_box.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_toast_box.add_theme_font_size_override("normal_font_size", 10)
	_toast_card.add_child(_toast_box)


func _configure_center_modal(modal: PanelContainer, w: float, h: float, border_col: Color) -> void:
	modal.visible = false
	modal.set_anchors_preset(Control.PRESET_CENTER)
	modal.custom_minimum_size = Vector2(w, h)
	modal.offset_left = -w * 0.5
	modal.offset_top = -h * 0.5
	modal.offset_right = w * 0.5
	modal.offset_bottom = h * 0.5
	modal.add_theme_stylebox_override(
		"panel",
		ThemeHelper.make_panel_style(Color(0.05, 0.08, 0.13, 0.96), border_col, 12, 14, 12, 2)
	)


func _build_modals(parent: Control) -> void:
	# 1. [B] Compound & Property Catalog
	_configure_center_modal(_catalog_modal, 780.0, 480.0, Color("#63e6be"))
	parent.add_child(_catalog_modal)

	var cv := VBoxContainer.new()
	cv.add_theme_constant_override("separation", 8)
	_catalog_modal.add_child(cv)

	var chdr := HBoxContainer.new()
	cv.add_child(chdr)
	_lbl_catalog_title.text = "Каталог соединений Sim.chem и свойств (слот [1])"
	_lbl_catalog_title.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_lbl_catalog_title.add_theme_font_size_override("font_size", 14)
	_lbl_catalog_title.add_theme_color_override("font_color", Color("#99f6e4"))
	chdr.add_child(_lbl_catalog_title)
	var b_cc := Button.new()
	b_cc.text = "Закрыть [B / Esc]"
	b_cc.pressed.connect(_close_all_modals)
	chdr.add_child(b_cc)

	var cscroll := ScrollContainer.new()
	cscroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
	cv.add_child(cscroll)

	_catalog_grid.columns = 3
	_catalog_grid.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_catalog_grid.add_theme_constant_override("h_separation", 8)
	_catalog_grid.add_theme_constant_override("v_separation", 8)
	cscroll.add_child(_catalog_grid)

	# 2. [Tab] Science / SI / TRPG / Life Goals
	_configure_center_modal(_science_modal, 680.0, 460.0, Color("#4dd0e1"))
	parent.add_child(_science_modal)

	var sv := VBoxContainer.new()
	sv.add_theme_constant_override("separation", 8)
	_science_modal.add_child(sv)
	var shdr := HBoxContainer.new()
	sv.add_child(shdr)
	var st := Label.new()
	st.text = "Наука: Термодинамика (СИ), Статы TRPG и Цели Жизни"
	st.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	st.add_theme_font_size_override("font_size", 14)
	st.add_theme_color_override("font_color", Color("#7dd3fc"))
	shdr.add_child(st)
	var b_sc := Button.new()
	b_sc.text = "Закрыть [Tab]"
	b_sc.pressed.connect(_close_all_modals)
	shdr.add_child(b_sc)

	_txt_science.bbcode_enabled = true
	_txt_science.size_flags_vertical = Control.SIZE_EXPAND_FILL
	sv.add_child(_txt_science)

	# 3. [E] Matter, Reactions & Organism Lab
	_configure_center_modal(_matter_modal, 720.0, 500.0, Color("#ffd43b"))
	parent.add_child(_matter_modal)

	var mv := VBoxContainer.new()
	mv.add_theme_constant_override("separation", 8)
	_matter_modal.add_child(mv)
	var mhdr := HBoxContainer.new()
	mv.add_child(mhdr)
	_lbl_matter_title.text = "Лаборатория материи, реакций и организма [E]"
	_lbl_matter_title.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_lbl_matter_title.add_theme_font_size_override("font_size", 14)
	_lbl_matter_title.add_theme_color_override("font_color", Color("#ffe066"))
	mhdr.add_child(_lbl_matter_title)
	var b_mc := Button.new()
	b_mc.text = "Закрыть [E / Esc]"
	b_mc.pressed.connect(_close_all_modals)
	mhdr.add_child(b_mc)

	var mscroll := ScrollContainer.new()
	mscroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
	mv.add_child(mscroll)
	_matter_body.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_matter_body.add_theme_constant_override("separation", 8)
	mscroll.add_child(_matter_body)

	# 4. [M] Overworld Map Modal (lenses, cell card, walk-to)
	_map_modal.close_requested.connect(_close_all_modals)
	_map_modal.cell_inspected.connect(_on_overworld_cell_selected)
	_map_modal.walk_to_requested.connect(_start_walk_to_cell)
	_map_modal.stop_walk_requested.connect(_stop_walk_to_cell)
	_map_modal.agent_clicked.connect(_open_agent_card_by_idx)
	parent.add_child(_map_modal)

	# 5. [L / N] World Chronicle Modal
	_chronicle_modal.close_requested.connect(_close_all_modals)
	parent.add_child(_chronicle_modal)

	# 5b. Agent Card Modal
	_agent_modal.close_requested.connect(_close_all_modals)
	_agent_modal.social_action_requested.connect(func(act_n: String, tid: int) -> void:
		_selected_target_id = tid
		_send_social_action(act_n)
	)
	_agent_modal.locate_on_map_requested.connect(_open_map_at_cell)
	parent.add_child(_agent_modal)

	# 5c. Death & Succession Modal
	_death_modal.succeed_requested.connect(_request_succeed_player)
	_death_modal.chronicle_requested.connect(_toggle_chronicle_modal)
	parent.add_child(_death_modal)

	# 6. [Esc] Settings & Pause Modal
	_configure_center_modal(_settings_modal, 420.0, 380.0, Color("#74c0fc"))
	parent.add_child(_settings_modal)

	var setv := VBoxContainer.new()
	setv.add_theme_constant_override("separation", 8)
	_settings_modal.add_child(setv)
	var sett := Label.new()
	sett.text = "Меню и Настройки симуляции"
	sett.add_theme_font_size_override("font_size", 15)
	sett.add_theme_color_override("font_color", Color("#93c5fd"))
	setv.add_child(sett)

	var b_resume := Button.new()
	b_resume.text = "Продолжить [Esc]"
	ThemeHelper.style_button(b_resume, Color("#1b4332"))
	b_resume.pressed.connect(_close_all_modals)
	setv.add_child(b_resume)

	_btn_autopilot.text = "ИИ-Автопилот: ВКЛ [P]"
	ThemeHelper.style_button(_btn_autopilot, Color("#1d3557"))
	_btn_autopilot.pressed.connect(_toggle_autopilot_ai)
	setv.add_child(_btn_autopilot)

	var b_view := Button.new()
	b_view.text = "Вид 1-е / 3-е лицо [V]"
	b_view.pressed.connect(func() -> void:
		world.player.toggle_view_mode()
		_toast("Вид: %s" % ("1-е лицо" if world.player.first_person else "3-е лицо"), "#bae6fd")
	)
	setv.add_child(b_view)

	var b_cap := Button.new()
	b_cap.text = "Захват мыши [L]"
	b_cap.pressed.connect(func() -> void:
		_close_all_modals()
		world.player.set_mouse_capture(not world.player.mouse_captured)
	)
	setv.add_child(b_cap)

	var sr_row := HBoxContainer.new()
	sr_row.add_theme_constant_override("separation", 8)
	setv.add_child(sr_row)
	var b_save := Button.new()
	b_save.text = "Сохранить [F5]"
	b_save.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	b_save.pressed.connect(_save_checkpoint)
	sr_row.add_child(b_save)
	var b_load := Button.new()
	b_load.text = "Загрузить [F9]"
	b_load.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	b_load.pressed.connect(_load_checkpoint)
	sr_row.add_child(b_load)

	var b_new := Button.new()
	b_new.text = "Создать новый мир..."
	b_new.pressed.connect(func() -> void:
		_close_all_modals()
		_new_world_modal.visible = true
		_sync_modal_input_lock()
	)
	setv.add_child(b_new)

	_btn_lang.text = Loc.t("set_lang")
	ThemeHelper.style_button(_btn_lang, Color("#1e3a5f"))
	_btn_lang.pressed.connect(func() -> void:
		Loc.toggle_lang()
		_refresh_all_ui_language()
	)
	setv.add_child(_btn_lang)

	_btn_hints_toggle.text = Loc.t("set_hints", [Loc.t("set_on") if _hints_panel.hints_enabled else Loc.t("set_off")])
	_btn_hints_toggle.pressed.connect(func() -> void:
		_hints_panel.hints_enabled = not _hints_panel.hints_enabled
		if not _hints_panel.hints_enabled:
			_hints_panel.visible = false
		_btn_hints_toggle.text = Loc.t("set_hints", [Loc.t("set_on") if _hints_panel.hints_enabled else Loc.t("set_off")])
	)
	setv.add_child(_btn_hints_toggle)

	var b_help_open := Button.new()
	b_help_open.text = Loc.t("set_help")
	b_help_open.pressed.connect(func() -> void:
		_close_all_modals()
		_htxt_help.text = Loc.t("help_body")
		_help_modal.visible = true
		_sync_modal_input_lock()
	)
	setv.add_child(b_help_open)

	# 7. [F1] Help Modal
	_configure_center_modal(_help_modal, 560.0, 350.0, Color("#4dd0e1"))
	parent.add_child(_help_modal)

	var hv := VBoxContainer.new()
	hv.add_theme_constant_override("separation", 8)
	_help_modal.add_child(hv)
	_htxt_help.bbcode_enabled = true
	_htxt_help.size_flags_vertical = Control.SIZE_EXPAND_FILL
	_htxt_help.text = Loc.t("help_body")
	hv.add_child(_htxt_help)
	var b_hc := Button.new()
	b_hc.text = Loc.t("help_ok")
	b_hc.pressed.connect(_close_all_modals)
	hv.add_child(b_hc)

	# 8. New World Modal
	_configure_center_modal(_new_world_modal, 360.0, 210.0, Color("#63e6be"))
	parent.add_child(_new_world_modal)

	var nv := VBoxContainer.new()
	nv.add_theme_constant_override("separation", 10)
	_new_world_modal.add_child(nv)
	var nt := Label.new()
	nt.text = "Создать новый процедурный мир"
	nt.add_theme_font_size_override("font_size", 14)
	nt.add_theme_color_override("font_color", Color("#99f6e4"))
	nv.add_child(nt)

	var sr := HBoxContainer.new()
	nv.add_child(sr)
	var sl := Label.new()
	sl.text = "Сид (Seed):"
	sl.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	sr.add_child(sl)
	_spin_seed.min_value = 0
	_spin_seed.max_value = 999999
	_spin_seed.value = 7
	sr.add_child(_spin_seed)

	var szr := HBoxContainer.new()
	nv.add_child(szr)
	var szl := Label.new()
	szl.text = "Размер:"
	szl.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	szr.add_child(szl)
	for sname: String in ["small", "medium", "large"]:
		_opt_size.add_item(sname)
	szr.add_child(_opt_size)

	var nbtns := HBoxContainer.new()
	nbtns.add_theme_constant_override("separation", 8)
	nv.add_child(nbtns)
	var b_gen := Button.new()
	b_gen.text = "Создать мир"
	b_gen.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	ThemeHelper.style_button(b_gen, Color("#1b4332"))
	b_gen.pressed.connect(_generate_new_world)
	nbtns.add_child(b_gen)
	var b_nc := Button.new()
	b_nc.text = "Отмена"
	b_nc.pressed.connect(_close_all_modals)
	nbtns.add_child(b_nc)


func _any_modal_open() -> bool:
	return (
		_catalog_modal.visible
		or _science_modal.visible
		or _matter_modal.visible
		or _map_modal.visible
		or _chronicle_modal.visible
		or _agent_modal.visible
		or _death_modal.visible
		or _settings_modal.visible
		or _help_modal.visible
		or _new_world_modal.visible
	)


func _close_all_modals() -> void:
	_catalog_modal.visible = false
	_science_modal.visible = false
	_matter_modal.visible = false
	_map_modal.visible = false
	_chronicle_modal.visible = false
	_agent_modal.visible = false
	_death_modal.visible = false
	_settings_modal.visible = false
	_help_modal.visible = false
	_new_world_modal.visible = false
	_sync_modal_input_lock()


func _sync_modal_input_lock() -> void:
	var any_open: bool = _any_modal_open()
	world.player.input_enabled = not any_open
	if any_open and world.player.mouse_captured:
		world.player.set_mouse_capture(false)


func _process(delta: float) -> void:
	if _toast_ttl > 0.0:
		_toast_ttl -= delta
		if _toast_ttl <= 0.0:
			_toast_card.visible = false

	if _auto_play and not _busy_step and bridge.is_bridge_ready():
		_auto_accum += delta
		if _auto_accum >= SPEED_INTERVALS[_speed_idx]:
			_auto_accum = 0.0
			_step_ticks(1)

	if _walking_to_cell and not _busy_step and bridge.is_bridge_ready():
		_walk_accum += delta
		if _walk_accum >= 0.25:
			_walk_accum = 0.0
			_step_walk_to_target()

	if _world_spawned and world.player.input_enabled:
		var use_center: bool = world.player.mouse_captured or world.player.first_person
		var mpos: Vector2 = _subviewport.get_mouse_position()
		_aim_hit = world.player.raycast_aim(mpos, use_center, PlayerBody3D.VOXEL_REACH_M)
		_update_aim_banner()


func _unhandled_input(event: InputEvent) -> void:
	if event is InputEventKey:
		var ke: InputEventKey = event as InputEventKey
		if ke.pressed and not ke.echo:
			if ke.keycode == KEY_ESCAPE:
				if _any_modal_open():
					_close_all_modals()
				elif world.player.mouse_captured:
					world.player.set_mouse_capture(false)
				else:
					_toggle_settings_modal()
				return
			elif ke.keycode == KEY_F1:
				var was_open: bool = _help_modal.visible
				_close_all_modals()
				_help_modal.visible = not was_open
				_sync_modal_input_lock()
				return
			elif ke.keycode == KEY_TAB:
				_toggle_science_modal()
				get_viewport().set_input_as_handled()
				return
			elif ke.keycode == KEY_B:
				_toggle_catalog_modal()
				return
			elif ke.keycode == KEY_M:
				_toggle_map_modal()
				return
			elif ke.keycode == KEY_N:
				_toggle_chronicle_modal()
				return
			elif ke.keycode == KEY_L and not ke.ctrl_pressed:
				_toggle_chronicle_modal()
				return
			elif ke.keycode == KEY_E:
				_toggle_matter_modal()
				return

			if not world.player.input_enabled:
				return

			match ke.keycode:
				KEY_SPACE:
					world.player.handle_jump_double_tap()
				KEY_F2:
					_toggle_game_mode()
				KEY_F:
					if world.player.creative_mode:
						world.player.toggle_fly()
						_toast("Полёт: %s" % ("ВКЛ" if world.player.flying else "ВЫКЛ"), "#a5f3fc")
					else:
						_toast("Полёт доступен в Креативе [F2]", "#ffa94d")
				KEY_V:
					world.player.toggle_view_mode()
					_toast("Вид: %s" % ("1-е лицо" if world.player.first_person else "3-е лицо"), "#bae6fd")
				KEY_L:
					if ke.ctrl_pressed:
						world.player.set_mouse_capture(not world.player.mouse_captured)
						_toast("Mouse capture: %s (Esc)" % ("ON" if world.player.mouse_captured else "OFF"), "#bae6fd")
				KEY_T:
					_cycle_time_of_day()
				KEY_G:
					world.player.request_break_aimed()
				KEY_X:
					var m_now: String = world.player.cycle_sculpt_mode()
					_toast("Инструмент рельефа: %s [ЛКМ]" % ("Выравнивание" if m_now == "flatten" else "Сферический бур"), "#ffd43b" if m_now == "flatten" else "#74c0fc")
					_update_aim_banner()
				KEY_BRACKETLEFT:
					var nr_dn: float = world.player.adjust_sculpt_radius(-0.15)
					_toast("Радиус бура: %.2f м" % nr_dn, "#a5f3fc")
				KEY_BRACKETRIGHT:
					var nr_up: float = world.player.adjust_sculpt_radius(0.15)
					_toast("Радиус бура: %.2f м" % nr_up, "#a5f3fc")
				KEY_R:
					if not world.player.request_react_aimed():
						_trigger_react_or_explore()
				KEY_C:
					_consume_best_food()
				KEY_P:
					_toggle_autopilot_ai()
				KEY_ENTER, KEY_KP_ENTER:
					_toggle_autoplay()
				KEY_F5:
					_save_checkpoint()
				KEY_F9:
					_load_checkpoint()
				KEY_1, KEY_2, KEY_3, KEY_4, KEY_5, KEY_6, KEY_7, KEY_8, KEY_9:
					_hotbar_idx = int(ke.keycode - KEY_1)
					_refresh_hotbar_ui()
					_update_aim_banner()

	if world.player.input_enabled and (event is InputEventMouseMotion or (event is InputEventMouseButton and world.player.mouse_captured)):
		world.player.handle_input_event(event, _subviewport.get_mouse_position())
		if world.player.mouse_captured and event is InputEventMouseButton:
			var mb: InputEventMouseButton = event as InputEventMouseButton
			if mb.pressed and mb.button_index == MOUSE_BUTTON_LEFT:
				_handle_nonvoxel_primary_click()


func _on_viewport_gui_input(event: InputEvent) -> void:
	if not world.player.input_enabled:
		return
	world.player.handle_input_event(event, _subviewport.get_mouse_position())
	if world.player.mouse_captured:
		return
	if event is InputEventMouseButton:
		var mb: InputEventMouseButton = event as InputEventMouseButton
		if mb.pressed and mb.button_index == MOUSE_BUTTON_LEFT:
			_handle_nonvoxel_primary_click()


func _handle_nonvoxel_primary_click() -> void:
	var use_center: bool = world.player.mouse_captured or world.player.first_person
	var hit: Dictionary = world.player.raycast_aim(_subviewport.get_mouse_position(), use_center, PlayerBody3D.VOXEL_REACH_M)
	if hit.is_empty():
		return
	var kind: String = String(hit.get("kind", ""))
	if kind == "flora" or kind == "rock" or kind == "waste_drop" or kind == "player_drop":
		_harvest_picked_prop(hit)
	elif kind == "actor":
		_open_agent_card(hit)


# --- PlayerBody3D & VoxelWorldManager signals ---

func _on_voxel_aim_changed(wpos: Vector3i, cid: int, temp_k: float) -> void:
	_aim_wpos = wpos
	_aim_cid = cid
	_aim_temp_k = temp_k
	_update_aim_banner()


func _on_terrain_sculpt_requested(mode: String, hit_pos: Vector3, hit_normal: Vector3, radius_m: float, wpos: Vector3i) -> void:
	var cell_t: float = _current_cell_temp_k()
	if mode == "build":
		var active_cid: int = _active_cid()
		if active_cid < 0 or not VoxelCatalog.has_cid(active_cid):
			_toast("В активном слоте нет химического соединения", "#ffa94d")
			return
		var inv_qty: float = _player_inv_qty(active_cid)
		if not world.player.creative_mode and inv_qty < 1.0:
			_toast(
				"Недостаточно молей %s в трюме (нужно >= 1.0, есть %.2f). Добывайте [ЛКМ] или Креатив [F2]." % [VoxelCatalog.formula(active_cid), inv_qty],
				"#ffa94d"
			)
			return
		var build_center: Vector3 = hit_pos + hit_normal * (radius_m * 0.25)
		var b_res: Dictionary = world.sculpt_sphere_at_world(build_center, radius_m, "build", active_cid, cell_t, hit_normal)
		if bool(b_res.get("ok", false)):
			var cc: Vector2i = _wpos_to_chunk_coord(wpos)
			if not world.player.creative_mode:
				_optimistic_inv_delta[active_cid] = float(_optimistic_inv_delta.get(active_cid, 0.0)) - 1.0
				_refresh_hotbar_ui()
			if bridge.is_bridge_ready():
				var deposit_cid: int = active_cid
				bridge.request("matter_deposit", {
					"cx": cc.x,
					"cy": cc.y,
					"cid": deposit_cid,
					"qty": 1.0,
					"creative": world.player.creative_mode,
				}, func(res: Dictionary) -> void:
					if not world.player.creative_mode:
						_optimistic_inv_delta[deposit_cid] = float(_optimistic_inv_delta.get(deposit_cid, 0.0)) + 1.0
						if not bool(res.get("ok", false)):
							_refresh_hotbar_ui()
					_handle_matter_rpc_response(res)
				)
	else:
		world.sculpt_sphere_at_world(hit_pos, radius_m, mode, _active_cid(), cell_t, hit_normal)


func _on_voxel_break_requested(wpos: Vector3i) -> void:
	world.break_voxel_at_world(wpos)


func _on_voxel_place_requested(wpos: Vector3i, normal_dir: Vector3i) -> void:
	var place_wpos: Vector3i = wpos + normal_dir
	var active_cid: int = _active_cid()
	if active_cid < 0 or not VoxelCatalog.has_cid(active_cid):
		_toast("В активном слоте нет химического соединения", "#ffa94d")
		return

	var inv_qty: float = _player_inv_qty(active_cid)
	if not world.player.creative_mode and inv_qty < 1.0:
		_toast(
			"Недостаточно молей %s в трюме (нужно >= 1.0, есть %.2f). Добывайте [ЛКМ] или Креатив [F2]." % [VoxelCatalog.formula(active_cid), inv_qty],
			"#ffa94d"
		)
		return

	var cell_t: float = _current_cell_temp_k()
	if world.place_cid_at_world(place_wpos, active_cid, cell_t):
		var cc: Vector2i = _wpos_to_chunk_coord(place_wpos)
		if not world.player.creative_mode:
			_optimistic_inv_delta[active_cid] = float(_optimistic_inv_delta.get(active_cid, 0.0)) - 1.0
			_refresh_hotbar_ui()
		if bridge.is_bridge_ready():
			var deposit_cid: int = active_cid
			bridge.request("matter_deposit", {
				"cx": cc.x,
				"cy": cc.y,
				"cid": deposit_cid,
				"qty": 1.0,
				"creative": world.player.creative_mode,
			}, func(res: Dictionary) -> void:
				if not world.player.creative_mode:
					_optimistic_inv_delta[deposit_cid] = float(_optimistic_inv_delta.get(deposit_cid, 0.0)) + 1.0
					if not bool(res.get("ok", false)):
						_refresh_hotbar_ui()
				_handle_matter_rpc_response(res)
			)
		_toast("Размещено: %s (%.1f K)" % [VoxelCatalog.formula(active_cid), cell_t], "#a5f3fc")


func _on_voxel_react_requested(wpos: Vector3i) -> void:
	if not bridge.is_bridge_ready():
		return
	world.trigger_voxel_reaction_at(wpos, bridge)
	# Sync compound catalog & player state after reaction attempt
	bridge.request("compounds", {}, func(r_comp: Dictionary) -> void:
		var comp_d: Dictionary = r_comp.get("data", {})
		if not comp_d.is_empty():
			VoxelCatalog.load_from_bridge(comp_d)
		_refresh_player_only()
	)


func _on_voxel_harvested(cid: int, wpos: Vector3i, moles: float) -> void:
	if cid < 0 or not VoxelCatalog.has_cid(cid):
		return
	var take_qty: float = maxf(0.1, moles)
	var cc: Vector2i = _wpos_to_chunk_coord(wpos)
	var form: String = VoxelCatalog.formula(cid)
	if not world.player.creative_mode:
		if bridge.is_bridge_ready():
			_optimistic_inv_delta[cid] = float(_optimistic_inv_delta.get(cid, 0.0)) + take_qty
			_refresh_hotbar_ui()
			var picked_cid: int = cid
			var picked_qty: float = take_qty
			bridge.request("matter_pickup", {
				"cx": cc.x,
				"cy": cc.y,
				"cid": picked_cid,
				"qty": picked_qty,
				"creative": false,
			}, func(res: Dictionary) -> void:
				_optimistic_inv_delta[picked_cid] = float(_optimistic_inv_delta.get(picked_cid, 0.0)) - picked_qty
				if not bool(res.get("ok", false)):
					_refresh_hotbar_ui()
				_handle_matter_rpc_response(res)
			)
		_toast("Добыто: +%.2f моль %s" % [take_qty, form], "#8ce99a")
	else:
		_toast("Снят воксель: %s (Креатив)" % form, "#99f6e4")


func _on_chemistry_event(message: String, exothermic: bool) -> void:
	_toast(message, "#ff922b" if exothermic else "#74c0fc")


func _on_player_chunk_crossed(_old_chunk: Vector2i, new_chunk: Vector2i) -> void:
	_viewed_cell = new_chunk
	_map_modal.overworld_view.set_selected_cell(new_chunk)
	world.ensure_stream_around(new_chunk.x, new_chunk.y, bridge)
	_update_zone_badge()


func _handle_matter_rpc_response(res: Dictionary) -> void:
	var data: Dictionary = res.get("data", {})
	if data.has("chunk") and data["chunk"] is Dictionary:
		var ch: Dictionary = data["chunk"]
		_apply_chunk_snapshot(ch)
	elif data.has("matter_deposits") or data.has("cell_temp_K"):
		_apply_chunk_snapshot(data)

	if data.has("player") and data["player"] is Dictionary:
		var pd: Dictionary = data["player"]
		_apply_player_response(pd, false)
	else:
		_refresh_player_only()


func _harvest_picked_prop(hit: Dictionary) -> void:
	var k: String = String(hit.get("kind", ""))
	var p: Dictionary = hit.get("data", {})
	var cc: Vector2i = hit.get("chunk_coord", _viewed_cell)
	var pid: String = String(p.get("prop_id", ""))
	if k == "flora" and not pid.is_empty():
		bridge.request("delta", {"cx": cc.x, "cy": cc.y, "delta": {"op": "harvest_flora", "prop_id": pid, "qty": 0.35}}, func(_r: Dictionary) -> void:
			_send_player_action({"act": "harvest", "target": ["bio", 0], "qty": 4.0})
		)
		_toast("Собрана биомасса флоры", "#8ce99a")
	elif k == "rock":
		_harvest_limiting_element()
	elif (k == "waste_drop" or k == "player_drop") and not pid.is_empty():
		bridge.request("delta", {"cx": cc.x, "cy": cc.y, "delta": {"op": "take_drop", "prop_id": pid, "qty": 0.5}}, func(r_d: Dictionary) -> void:
			var ch_d: Dictionary = r_d.get("data", {})
			if not ch_d.is_empty():
				_apply_chunk_snapshot(ch_d)
			_refresh_player_only()
		)
		_toast("Подобран предмет: %s" % pid, "#74c0fc")


# --- Hotbar & Catalog Logic ---

func _active_cid() -> int:
	if _hotbar_idx >= 0 and _hotbar_idx < _hotbar_cids.size():
		return int(_hotbar_cids[_hotbar_idx])
	return -1


func _player_inv_qty(cid: int) -> float:
	if cid < 0:
		return 0.0
	var pv: Dictionary = _player_data.get("view", {})
	var inv_d: Dictionary = pv.get("inv", {})
	var raw_q: Variant = inv_d.get(str(cid), inv_d.get(cid, 0.0))
	var base_q: float = float(raw_q) if raw_q != null else 0.0
	var delta_q: float = float(_optimistic_inv_delta.get(cid, 0.0))
	return maxf(0.0, base_q + delta_q)


func _rebuild_hotbar_from_sim() -> void:
	var all_ids: Array[int] = VoxelCatalog.all_cids()
	if all_ids.is_empty():
		return

	# 1. Real compounds currently held in player Sim cargo (inv), sorted by mass (moles * molar_mass) desc
	var pv: Dictionary = _player_data.get("view", {})
	var inv_d: Dictionary = pv.get("inv", {})
	var held_entries: Array[Dictionary] = []
	var seen: Dictionary = {}
	for raw_k: Variant in inv_d.keys():
		var ks: String = String(raw_k)
		if not ks.is_valid_int():
			continue
		var cid_val: int = int(ks)
		var qty_val: float = float(inv_d[raw_k])
		if qty_val > 0.001 and VoxelCatalog.has_cid(cid_val) and not seen.has(cid_val):
			var mm: float = maxf(1.0, float(VoxelCatalog.compound_info(cid_val).get("molar_mass", 18.0)))
			held_entries.append({"cid": cid_val, "mass": qty_val * mm})
			seen[cid_val] = true

	held_entries.sort_custom(func(a: Dictionary, b: Dictionary) -> bool:
		return float(a["mass"]) > float(b["mass"])
	)

	var ordered: Array[int] = []
	for item: Dictionary in held_entries:
		ordered.append(int(item["cid"]))

	# In Creative mode only, pad remaining slots from catalog so builders have all compounds handy
	if world.player.creative_mode:
		for cid_val: int in all_ids:
			if not seen.has(cid_val):
				ordered.append(cid_val)
				seen[cid_val] = true

	# Preserve pinned slots, fill unpinned slots from ordered inventory
	var used_in_bar: Dictionary = {}
	for i: int in range(9):
		if _hotbar_pinned[i] and VoxelCatalog.has_cid(_hotbar_cids[i]):
			used_in_bar[_hotbar_cids[i]] = true

	var fill_cursor: int = 0
	for i: int in range(9):
		if _hotbar_pinned[i] and VoxelCatalog.has_cid(_hotbar_cids[i]):
			continue
		while fill_cursor < ordered.size() and used_in_bar.has(ordered[fill_cursor]):
			fill_cursor += 1
		if fill_cursor < ordered.size():
			var chosen: int = ordered[fill_cursor]
			_hotbar_cids[i] = chosen
			used_in_bar[chosen] = true
			fill_cursor += 1
		else:
			_hotbar_cids[i] = -1


func _refresh_hotbar_ui() -> void:
	for i: int in range(mini(9, _hotbar_btns.size())):
		var btn: Button = _hotbar_btns[i]
		var view_d: Dictionary = _hotbar_slot_views[i]
		var swatch: ColorRect = view_d["swatch"]
		var form_lbl: Label = view_d["formula"]
		var role_lbl: Label = view_d["role"]
		var qty_lbl: Label = view_d["qty"]

		var cid: int = int(_hotbar_cids[i])
		var col := Color("#162538")
		if cid >= 0 and VoxelCatalog.has_cid(cid):
			var base_c: Color = VoxelCatalog.base_color(cid)
			swatch.color = base_c
			form_lbl.text = VoxelCatalog.formula(cid)
			role_lbl.text = Loc.role_tag(VoxelCatalog.emergent_role_label(cid))
			if world.player.creative_mode:
				qty_lbl.text = "INF"
			else:
				var q: float = _player_inv_qty(cid)
				qty_lbl.text = "%.1f" % q if q >= 10.0 else ("%.2f" % q)
			col = base_c.darkened(0.68)
		else:
			swatch.color = Color("#334155")
			form_lbl.text = "—"
			role_lbl.text = Loc.t("empty")
			qty_lbl.text = "0"

		if i == _hotbar_idx:
			ThemeHelper.style_button(btn, col.lightened(0.24), Color("#ffe066"))
		else:
			ThemeHelper.style_button(btn, col, Color("#cbd5e1"))


func _populate_catalog_grid() -> void:
	_lbl_catalog_title.text = Loc.t("cat_title", [_hotbar_idx + 1])
	for child: Node in _catalog_grid.get_children():
		child.queue_free()

	var cids: Array[int] = VoxelCatalog.all_cids()
	for cid: int in cids:
		var card := PanelContainer.new()
		card.custom_minimum_size = Vector2(236, 126)
		var base_c: Color = VoxelCatalog.base_color(cid)
		card.add_theme_stylebox_override(
			"panel",
			ThemeHelper.make_panel_style(base_c.darkened(0.80), base_c.lightened(0.15), 8, 8, 6, 1)
		)
		_catalog_grid.add_child(card)

		var cv := VBoxContainer.new()
		cv.add_theme_constant_override("separation", 3)
		card.add_child(cv)

		var top := HBoxContainer.new()
		top.add_theme_constant_override("separation", 6)
		cv.add_child(top)

		var sw := ColorRect.new()
		sw.custom_minimum_size = Vector2(14, 14)
		sw.size_flags_vertical = Control.SIZE_SHRINK_CENTER
		sw.color = base_c
		top.add_child(sw)

		var title_l := Label.new()
		title_l.text = "[%d] %s" % [cid, VoxelCatalog.formula(cid)]
		title_l.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		title_l.clip_text = true
		title_l.add_theme_font_size_override("font_size", 12)
		title_l.add_theme_color_override("font_color", Color("#f8fafc"))
		top.add_child(title_l)

		var melt_l := Label.new()
		melt_l.text = "Tпл %.0fK" % VoxelCatalog.melt_point_K(cid)
		melt_l.add_theme_font_size_override("font_size", 10)
		melt_l.add_theme_color_override("font_color", Color("#fde68a"))
		top.add_child(melt_l)

		var sub_l := Label.new()
		var dom_role: String = VoxelCatalog.emergent_role_label(cid)
		sub_l.text = "%s • Роль: %s (×%.2f)" % [
			VoxelCatalog.short_name(cid),
			_ru_role_tag(dom_role),
			VoxelCatalog.role_mult(cid, dom_role),
		]
		sub_l.clip_text = true
		sub_l.add_theme_font_size_override("font_size", 10)
		sub_l.add_theme_color_override("font_color", Color("#7dd3fc"))
		cv.add_child(sub_l)

		var prop_l := Label.new()
		prop_l.text = "E:%.2f Пит:%.2f Токс:%.2f Пл:%.2f Тв:%.2f\nСт:%.2f Пор:%.2f Уд:%.2f Мощ:%.2f Защ:%.2f" % [
			VoxelCatalog.prop(cid, "energy_yield"),
			VoxelCatalog.prop(cid, "nutrition"),
			VoxelCatalog.prop(cid, "toxicity"),
			VoxelCatalog.prop(cid, "density"),
			VoxelCatalog.prop(cid, "hardness"),
			VoxelCatalog.prop(cid, "stability"),
			VoxelCatalog.prop(cid, "threshold"),
			VoxelCatalog.prop(cid, "retention"),
			VoxelCatalog.prop(cid, "power"),
			VoxelCatalog.prop(cid, "defense"),
		]
		prop_l.add_theme_font_size_override("font_size", 9)
		prop_l.add_theme_color_override("font_color", Color("#cbd5e1"))
		cv.add_child(prop_l)

		var mult_l := Label.new()
		mult_l.text = "x: move %.2f | stor %.2f | reac %.2f | def %.2f" % [
			VoxelCatalog.role_mult(cid, "move"),
			VoxelCatalog.role_mult(cid, "store"),
			VoxelCatalog.role_mult(cid, "react"),
			VoxelCatalog.role_mult(cid, "defend"),
		]
		mult_l.clip_text = true
		mult_l.add_theme_font_size_override("font_size", 9)
		mult_l.add_theme_color_override("font_color", Color("#a7f3d0"))
		cv.add_child(mult_l)

		var pick_btn := Button.new()
		pick_btn.text = "Выбрать в слот [%d]" % (_hotbar_idx + 1)
		pick_btn.add_theme_font_size_override("font_size", 10)
		ThemeHelper.style_button(pick_btn, base_c.darkened(0.45))
		var target_cid: int = cid
		pick_btn.pressed.connect(func() -> void:
			_hotbar_cids[_hotbar_idx] = target_cid
			_hotbar_pinned[_hotbar_idx] = true
			_close_all_modals()
			_refresh_hotbar_ui()
			_update_aim_banner()
			_toast("В слот [%d] назначено: %s" % [_hotbar_idx + 1, VoxelCatalog.formula(target_cid)], "#99f6e4")
		)
		cv.add_child(pick_btn)


# --- [E] Matter, Reactions & Organism Lab ---

func _open_matter_modal_for_actor(hit: Dictionary) -> void:
	_selected_actor_data = hit.get("data", {})
	_selected_target_id = int(_selected_actor_data.get("id", -1))
	_close_all_modals()
	_matter_modal.visible = true
	_sync_modal_input_lock()
	_refresh_matter_modal()


func _refresh_matter_modal() -> void:
	for child: Node in _matter_body.get_children():
		child.queue_free()

	var cc: Vector2i = _viewed_cell
	var cell_temp_k: float = _current_cell_temp_k()
	var cell_temp_c: float = cell_temp_k - 273.15
	_lbl_matter_title.text = "%s — (%d, %d) • %.1f K (%.1f°C)" % [Loc.t("lab_title"), cc.x, cc.y, cell_temp_k, cell_temp_c]

	# 0a. Aimed 0.5m voxel compound inspection (if aiming at solid voxel)
	if _aim_cid >= 0 and VoxelCatalog.has_cid(_aim_cid):
		var vox_card := _make_lab_section(
			"Прицельный воксель %s (%s) • T=%.1f K (Tпл %.0f K)" % [
				VoxelCatalog.formula(_aim_cid),
				VoxelCatalog.short_name(_aim_cid),
				_aim_temp_k,
				VoxelCatalog.melt_point_K(_aim_cid),
			],
			Color("#1b3146")
		)
		var v_role: String = VoxelCatalog.emergent_role_label(_aim_cid)
		var v_lbl := Label.new()
		v_lbl.text = "Коорд: %s | Доминирующая роль: %s (×%.2f) | Плотн:%.2f Тв:%.2f Мощ:%.2f" % [
			str(_aim_wpos),
			_ru_role_tag(v_role),
			VoxelCatalog.role_mult(_aim_cid, v_role),
			VoxelCatalog.prop(_aim_cid, "density"),
			VoxelCatalog.prop(_aim_cid, "hardness"),
			VoxelCatalog.prop(_aim_cid, "power"),
		]
		v_lbl.add_theme_font_size_override("font_size", 11)
		vox_card.add_child(v_lbl)
		var b_vr := Button.new()
		b_vr.text = "Реакция в вокселе (Sim.chem.react) [R]"
		ThemeHelper.style_button(b_vr, Color("#4c285e"))
		var target_wpos: Vector3i = _aim_wpos
		b_vr.pressed.connect(func() -> void:
			_on_voxel_react_requested(target_wpos)
		)
		vox_card.add_child(b_vr)

	# 0b. Aimed organism / NPC social panel (if selected)
	if not _selected_actor_data.is_empty():
		var aid: int = int(_selected_actor_data.get("id", -1))
		var gen: int = int(_selected_actor_data.get("generation", 0))
		var act_card := _make_lab_section("Организм #%d (Поколение %d)" % [aid, gen], Color("#2e1f3d"))
		var info_l := Label.new()
		info_l.text = "HP: %.0f%% | Энергия: %.2f | Последнее действие: %s" % [
			float(_selected_actor_data.get("health", 1.0)) * 100.0,
			float(_selected_actor_data.get("energy", 0.0)),
			String(_selected_actor_data.get("last_action", "idle")),
		]
		info_l.add_theme_font_size_override("font_size", 11)
		act_card.add_child(info_l)

		var s_row := HBoxContainer.new()
		s_row.add_theme_constant_override("separation", 6)
		act_card.add_child(s_row)
		var social_specs: Array = [
			["Обмен+", "offer", "#1b4332"],
			["Принять", "accept", "#2b4c7e"],
			["Потомство", "reproduce", "#5b2c6f"],
			["Учиться", "imitate", "#243b55"],
			["Атака", "attack", "#7c2d12"],
		]
		for pair_raw: Variant in social_specs:
			if not (pair_raw is Array):
				continue
			var pair: Array = pair_raw
			var btn := Button.new()
			btn.text = String(pair[0])
			ThemeHelper.style_button(btn, Color(String(pair[2])))
			var act_n: String = String(pair[1])
			btn.pressed.connect(func() -> void:
				_send_social_action(act_n)
			)
			s_row.add_child(btn)

	# 1. Cell element_stock & matter_mults
	var env_card := _make_lab_section("1. Элементный состав клетки (element_stock) и множители matter_effects", Color("#16283b"))
	var syms: Array = _player_data.get("element_symbols", ["C", "H", "N", "O", "P", "S"])
	var stock_txt: String = _format_element_stock(_current_chunk_data.get("element_stock", {}), syms)
	var mults_d: Dictionary = _current_chunk_data.get("matter_mults", {})
	var mults_parts: Array[String] = []
	for rk: String in ROLE_KEYS:
		var mv: float = float(mults_d.get(rk, 1.0))
		mults_parts.append("%s: ×%.2f" % [_ru_role_tag(rk), mv])
	var env_l := Label.new()
	env_l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	env_l.text = "Элементы: %s\nЭффекты материи: %s" % [stock_txt, " | ".join(mults_parts)]
	env_l.add_theme_font_size_override("font_size", 11)
	env_l.add_theme_color_override("font_color", Color("#dbeafe"))
	env_card.add_child(env_l)

	# 2. Cell matter_deposits (Deposit / Pickup)
	var dep_card := _make_lab_section("2. Отложения материи в клетке (matter_deposits)", Color("#162e29"))
	var active_c: int = _active_cid()
	var dep_hdr_row := HBoxContainer.new()
	dep_hdr_row.add_theme_constant_override("separation", 8)
	dep_card.add_child(dep_hdr_row)

	var b_dep := Button.new()
	var active_form: String = VoxelCatalog.formula(active_c) if active_c >= 0 else "—"
	b_dep.text = "Положить в клетку (%s, +1.0 моль)" % active_form
	b_dep.disabled = active_c < 0
	ThemeHelper.style_button(b_dep, Color("#1b4332"))
	b_dep.pressed.connect(func() -> void:
		_lab_deposit_cid(active_c, 1.0)
	)
	dep_hdr_row.add_child(b_dep)

	var deposits: Array[Dictionary] = _parse_matter_deposits(_current_chunk_data.get("matter_deposits", []))
	if deposits.is_empty():
		var empty_l := Label.new()
		empty_l.text = "В этой клетке пока нет отложений соединений (используйте ПКМ или кнопку выше)."
		empty_l.add_theme_font_size_override("font_size", 11)
		empty_l.add_theme_color_override("font_color", Color("#94a3b8"))
		dep_card.add_child(empty_l)
	else:
		for dep_d: Dictionary in deposits:
			var d_cid: int = int(dep_d.get("cid", -1))
			var d_qty: float = float(dep_d.get("qty", 0.0))
			if d_cid < 0 or d_qty <= 0.0001:
				continue
			var dr := HBoxContainer.new()
			dr.add_theme_constant_override("separation", 6)
			dep_card.add_child(dr)

			var sw := ColorRect.new()
			sw.custom_minimum_size = Vector2(12, 12)
			sw.size_flags_vertical = Control.SIZE_SHRINK_CENTER
			sw.color = VoxelCatalog.base_color(d_cid)
			dr.add_child(sw)

			var dl := Label.new()
			dl.size_flags_horizontal = Control.SIZE_EXPAND_FILL
			dl.text = "[%d] %s — %.2f моль (роль: %s)" % [
				d_cid,
				VoxelCatalog.formula(d_cid),
				d_qty,
				_ru_role_tag(VoxelCatalog.emergent_role_label(d_cid)),
			]
			dl.add_theme_font_size_override("font_size", 11)
			dr.add_child(dl)

			var take_q: float = minf(1.0, d_qty)
			var b_take := Button.new()
			b_take.text = "Забрать (-%.2f)" % take_q
			b_take.add_theme_font_size_override("font_size", 10)
			ThemeHelper.style_button(b_take, Color("#243b55"))
			var cap_cid: int = d_cid
			var cap_q: float = take_q
			b_take.pressed.connect(func() -> void:
				_lab_pickup_cid(cap_cid, cap_q)
			)
			dr.add_child(b_take)

	# 3. Sim.chem Reactions
	var react_card := _make_lab_section("3. Реакции Sim.chem (катализ через voxel_react)", Color("#2a1d3d"))
	if _aim_cid >= 0 and active_c >= 0:
		var q_btn := Button.new()
		q_btn.text = "Катализировать цель (%s) + активное (%s) при %.1f K [R]" % [
			VoxelCatalog.formula(_aim_cid),
			VoxelCatalog.formula(active_c),
			_aim_temp_k,
		]
		ThemeHelper.style_button(q_btn, Color("#5b2c6f"))
		var ca: int = _aim_cid
		var cb: int = active_c
		var tk: float = _aim_temp_k
		q_btn.pressed.connect(func() -> void:
			_lab_catalyze_react(ca, cb, tk)
		)
		react_card.add_child(q_btn)

	var reactions: Array[Dictionary] = VoxelCatalog.all_reactions()
	if reactions.is_empty():
		var nr_l := Label.new()
		nr_l.text = "В памяти/таблице ещё нет открытых реакций — нажмите «Поиск (Explore)» ниже."
		nr_l.add_theme_font_size_override("font_size", 11)
		nr_l.add_theme_color_override("font_color", Color("#cbd5e1"))
		react_card.add_child(nr_l)
	else:
		var shown: int = 0
		for rxn: Dictionary in reactions:
			if shown >= 16:
				break
			shown += 1
			var pair_cids: Array[int] = _extract_reaction_pair(rxn)
			var cid_a: int = pair_cids[0]
			var cid_b: int = pair_cids[1]
			var r_row := HBoxContainer.new()
			r_row.add_theme_constant_override("separation", 6)
			react_card.add_child(r_row)

			var r_lbl := Label.new()
			r_lbl.size_flags_horizontal = Control.SIZE_EXPAND_FILL
			r_lbl.clip_text = true
			r_lbl.text = _format_reaction_line(rxn, cid_a, cid_b)
			r_lbl.add_theme_font_size_override("font_size", 11)
			r_row.add_child(r_lbl)

			var b_cat_rxn := Button.new()
			b_cat_rxn.text = "Катализ [R]"
			b_cat_rxn.add_theme_font_size_override("font_size", 10)
			ThemeHelper.style_button(b_cat_rxn, Color("#4c285e"))
			var ra: int = cid_a
			var rb: int = cid_b
			b_cat_rxn.pressed.connect(func() -> void:
				_lab_catalyze_react(ra, rb, cell_temp_k)
			)
			r_row.add_child(b_cat_rxn)

	# 4. Organism CHNOPS / TRPG & Direct Sim Actions
	var org_card := _make_lab_section("4. Организм (TRPG / CHNOPS) и прямые действия Sim", Color("#172336"))
	var pd: Dictionary = _player_data.get("derived", {})
	var si: Dictionary = pd.get("si", {})
	var trpg: Dictionary = pd.get("trpg", {})
	var ratios: Dictionary = si.get("body_ratios", {})
	var r_parts: Array[String] = []
	for raw_sym: Variant in ratios.keys():
		var sym_s: String = String(raw_sym)
		r_parts.append("%s:%.2f" % [sym_s, float(ratios[raw_sym])])
	var trpg_parts: Array[String] = []
	for tk_name: String in ["VIT", "STA", "STR", "DEX", "INT", "PER", "MET", "CAR"]:
		var td: Dictionary = trpg.get(tk_name, {})
		trpg_parts.append("%s:%d" % [tk_name, int(td.get("score", 0))])
	var en_val: float = float(si.get("energy_kJ", 0.0)) if si.get("energy_kJ", null) != null else 0.0
	var mass_val: float = float(si.get("elemental_mass_kg", 0.0)) if si.get("elemental_mass_kg", null) != null else 0.0
	var org_l := Label.new()
	org_l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	org_l.text = "HP: %.0f%% | Энергия: %.1f кДж | Масса: %.2f кг | Лимит: %s\nCHNOPS: %s\nTRPG (/128): %s" % [
		float(pd.get("health", 1.0)) * 100.0,
		en_val,
		mass_val,
		String(si.get("limiting_element", "-")),
		"  ".join(r_parts) if not r_parts.is_empty() else "—",
		"  ".join(trpg_parts),
	]
	org_l.add_theme_font_size_override("font_size", 11)
	org_card.add_child(org_l)

	var act_row := HBoxContainer.new()
	act_row.add_theme_constant_override("separation", 6)
	org_card.add_child(act_row)

	var b_s1 := Button.new()
	b_s1.text = "Шаг +1"
	b_s1.pressed.connect(func() -> void: _step_ticks(1))
	act_row.add_child(b_s1)

	var b_s10 := Button.new()
	b_s10.text = "Шаг +10"
	b_s10.pressed.connect(func() -> void: _step_ticks(10))
	act_row.add_child(b_s10)

	var b_eat := Button.new()
	b_eat.text = "Съесть [C]"
	ThemeHelper.style_button(b_eat, Color("#1f4d3a"))
	b_eat.pressed.connect(_consume_best_food)
	act_row.add_child(b_eat)

	var b_rest := Button.new()
	b_rest.text = "Отдых (Rest)"
	ThemeHelper.style_button(b_rest, Color("#1d3557"))
	b_rest.pressed.connect(func() -> void: _send_player_action({"act": "rest"}))
	act_row.add_child(b_rest)

	var b_exp := Button.new()
	b_exp.text = "Поиск (Explore)"
	ThemeHelper.style_button(b_exp, Color("#3b2d54"))
	b_exp.pressed.connect(func() -> void: _send_player_action({"act": "explore"}))
	act_row.add_child(b_exp)


func _make_lab_section(title_txt: String, bg_col: Color) -> VBoxContainer:
	var pc := PanelContainer.new()
	pc.add_theme_stylebox_override(
		"panel",
		ThemeHelper.make_panel_style(bg_col.darkened(0.25), bg_col.lightened(0.35), 8, 10, 8, 1)
	)
	_matter_body.add_child(pc)
	var vb := VBoxContainer.new()
	vb.add_theme_constant_override("separation", 5)
	pc.add_child(vb)
	var lbl := Label.new()
	lbl.text = title_txt
	lbl.add_theme_font_size_override("font_size", 12)
	lbl.add_theme_color_override("font_color", Color("#ffe066"))
	vb.add_child(lbl)
	return vb


func _lab_deposit_cid(cid: int, qty: float) -> void:
	if cid < 0 or not bridge.is_bridge_ready():
		return
	var inv_q: float = _player_inv_qty(cid)
	if not world.player.creative_mode and inv_q < qty:
		_toast("Недостаточно %s (есть %.2f, нужно %.2f)" % [VoxelCatalog.formula(cid), inv_q, qty], "#ffa94d")
		return
	bridge.request("matter_deposit", {
		"cx": _viewed_cell.x,
		"cy": _viewed_cell.y,
		"cid": cid,
		"qty": qty,
		"creative": world.player.creative_mode,
	}, func(res: Dictionary) -> void:
		_handle_matter_rpc_response(res)
		_toast("Внесено в клетку: %.2f моль %s" % [qty, VoxelCatalog.formula(cid)], "#8ce99a")
	)


func _lab_pickup_cid(cid: int, qty: float) -> void:
	if cid < 0 or not bridge.is_bridge_ready():
		return
	bridge.request("matter_pickup", {
		"cx": _viewed_cell.x,
		"cy": _viewed_cell.y,
		"cid": cid,
		"qty": qty,
		"creative": world.player.creative_mode,
	}, func(res: Dictionary) -> void:
		_handle_matter_rpc_response(res)
		_toast("Забрано из клетки: %.2f моль %s" % [qty, VoxelCatalog.formula(cid)], "#74c0fc")
	)


func _lab_catalyze_react(cid_a: int, cid_b: int, temp_k: float) -> void:
	if not bridge.is_bridge_ready():
		return
	bridge.request("voxel_react", {
		"cx": _viewed_cell.x,
		"cy": _viewed_cell.y,
		"cid_a": cid_a,
		"cid_b": cid_b,
		"temp_K": temp_k,
		"creative": world.player.creative_mode,
	}, func(res: Dictionary) -> void:
		var ok_flag: bool = bool(res.get("ok", false))
		var data: Dictionary = res.get("data", {})
		if ok_flag:
			var msg: String = String(data.get("message", "Реакция %s + %s выполнена" % [VoxelCatalog.formula(cid_a), VoxelCatalog.formula(cid_b)]))
			_toast(msg, "#d0bfff")
		bridge.request("compounds", {}, func(r_comp: Dictionary) -> void:
			var comp_d: Dictionary = r_comp.get("data", {})
			if not comp_d.is_empty():
				VoxelCatalog.load_from_bridge(comp_d)
			_handle_matter_rpc_response(res)
		)
	)


# --- Modal Toggles ---

func _toggle_game_mode() -> void:
	var next_c: bool = not world.player.creative_mode
	world.player.set_creative(next_c)
	_btn_mode.text = Loc.t("mode_crea") if next_c else Loc.t("mode_surv")
	ThemeHelper.style_button(_btn_mode, Color("#5b2c6f") if next_c else Color("#1b4332"))
	_rebuild_hotbar_from_sim()
	_refresh_hotbar_ui()
	_update_aim_banner()
	_toast("CREATIVE (∞ moles, [F]/2xSpace fly)" if next_c else "SURVIVAL (strict mass conservation)", "#e9d8fd" if next_c else "#b2f2bb")


func _cycle_time_of_day() -> void:
	var tod_label: String = world.cycle_day_night()
	var parts: PackedStringArray = tod_label.split(" ")
	_btn_time.text = "%s [T]" % (parts[0] if parts.size() > 0 else "Day")
	_toast("%s" % tod_label, "#ffe066")


func _toggle_catalog_modal() -> void:
	var next_vis: bool = not _catalog_modal.visible
	_close_all_modals()
	_catalog_modal.visible = next_vis
	_sync_modal_input_lock()
	if next_vis:
		_populate_catalog_grid()


func _toggle_science_modal() -> void:
	var next_vis: bool = not _science_modal.visible
	_close_all_modals()
	_science_modal.visible = next_vis
	_sync_modal_input_lock()
	if next_vis:
		_update_science_modal()


func _toggle_matter_modal() -> void:
	var next_vis: bool = not _matter_modal.visible
	_close_all_modals()
	if next_vis:
		if String(_aim_hit.get("kind", "")) == "actor":
			_selected_actor_data = _aim_hit.get("data", {})
			_selected_target_id = int(_selected_actor_data.get("id", -1))
		else:
			_selected_actor_data = {}
			_selected_target_id = -1
		_matter_modal.visible = true
		_refresh_matter_modal()
	_sync_modal_input_lock()


func _toggle_map_modal() -> void:
	var next_vis: bool = not _map_modal.visible
	_close_all_modals()
	_map_modal.visible = next_vis
	_sync_modal_input_lock()
	if next_vis:
		var pd: Dictionary = _player_data.get("derived", {})
		var si: Dictionary = pd.get("si", {})
		_map_modal.set_data(_overworld_data, _viewed_cell, String(si.get("limiting_element", "C")))
		_update_zone_badge()


func _toggle_chronicle_modal() -> void:
	var next_vis: bool = not _chronicle_modal.visible
	_close_all_modals()
	_chronicle_modal.visible = next_vis
	_sync_modal_input_lock()
	if next_vis:
		_update_chronicle_modal()


func _toggle_settings_modal() -> void:
	var next_vis: bool = not _settings_modal.visible
	_close_all_modals()
	_settings_modal.visible = next_vis
	_sync_modal_input_lock()


func _toggle_autoplay() -> void:
	_auto_play = not _auto_play
	_btn_play.text = Loc.t("pause") if _auto_play else Loc.t("play")
	ThemeHelper.style_button(_btn_play, Color("#7c2d12") if _auto_play else Color("#184e43"))


func _cycle_speed() -> void:
	_speed_idx = (_speed_idx + 1) % SPEED_INTERVALS.size()
	_btn_speed.text = SPEED_LABELS[_speed_idx]


func _toggle_autopilot_ai() -> void:
	if not bridge.is_bridge_ready():
		return
	var next_val: bool = not bool(_player_data.get("autopilot", true))
	bridge.request("autopilot", {"enabled": next_val}, func(res: Dictionary) -> void:
		var on: bool = bool(res.get("autopilot", next_val))
		_update_autopilot_button(on)
		_toast(Loc.t("set_autopilot", [Loc.t("set_on") if on else Loc.t("set_off")]), "#a5f3fc")
		_refresh_player_only()
	)


func _update_autopilot_button(on: bool) -> void:
	_btn_autopilot.text = Loc.t("set_autopilot", [Loc.t("set_on") if on else Loc.t("set_off")])
	ThemeHelper.style_button(_btn_autopilot, Color("#1d3557") if on else Color("#5c3a16"))


# --- Bridge Lifecycle & Refresh ---

func _on_bridge_connected() -> void:
	_toast(Loc.t("msg_bridge_ok"), "#69db7c")
	bridge.request("compounds", {}, func(r_comp: Dictionary) -> void:
		var comp_d: Dictionary = r_comp.get("data", {})
		if not comp_d.is_empty():
			VoxelCatalog.load_from_bridge(comp_d)
		else:
			VoxelCatalog.ensure_defaults(["C", "H", "N", "O", "P", "S"])
		_rebuild_hotbar_from_sim()
		_refresh_hotbar_ui()

		if _step_before_shot > 0:
			bridge.request("step", {"ticks": _step_before_shot}, func(_r_st: Dictionary) -> void:
				_refresh_all(true)
				_schedule_screenshot_if_needed()
			)
		else:
			_refresh_all(true)
			_schedule_screenshot_if_needed()
	)


func _schedule_screenshot_if_needed() -> void:
	if not _screenshot_path.is_empty():
		_shot_pending = true
		if not _open_ui_arg.is_empty():
			get_tree().create_timer(0.45).timeout.connect(_open_ui_for_screenshot)
		get_tree().create_timer(0.95).timeout.connect(_capture_and_quit)


func _open_ui_for_screenshot() -> void:
	match _open_ui_arg:
		"map":
			if not _map_modal.visible:
				_toggle_map_modal()
		"chronicle":
			if not _chronicle_modal.visible:
				_toggle_chronicle_modal()
		"agent":
			var pidx: Variant = _player_data.get("player_idx", 0)
			if pidx != null:
				_open_agent_card_by_idx(int(pidx))
		"death":
			_close_all_modals()
			_death_modal.show_recap(_player_data, "starvation (demo)")
			_sync_modal_input_lock()


func _capture_and_quit() -> void:
	if not _shot_pending:
		return
	_shot_pending = false
	await RenderingServer.frame_post_draw
	var img: Image = get_viewport().get_texture().get_image()
	if img != null:
		DirAccess.make_dir_recursive_absolute(_screenshot_path.get_base_dir())
		var err: int = img.save_png(_screenshot_path)
		print("SCREENSHOT_SAVED=", _screenshot_path, " err=", err)
	get_tree().quit()


func _on_bridge_error(msg: String) -> void:
	_busy_step = false
	_toast("Ошибка RPC: %s" % msg, "#ff8787")


func _on_bridge_disconnected() -> void:
	_auto_play = false
	_btn_play.text = "Пуск [Enter]"
	_toast("Мост симуляции отключён", "#ffa94d")


func _generate_new_world() -> void:
	if not bridge.is_bridge_ready():
		return
	var sd: int = int(_spin_seed.value)
	var sz: String = _opt_size.get_item_text(_opt_size.selected)
	_close_all_modals()
	_auto_play = false
	_btn_play.text = "Пуск [Enter]"
	_world_spawned = false
	_world_reset_done = false
	_hotbar_pinned = [false, false, false, false, false, false, false, false, false]
	_optimistic_inv_delta.clear()
	_toast("Генерация мира '%s' (seed=%d)..." % [sz, sd], "#74c0fc")
	bridge.request("new_world", {"seed": sd, "size": sz}, func(_res: Dictionary) -> void:
		bridge.request("compounds", {}, func(r_comp: Dictionary) -> void:
			var comp_d: Dictionary = r_comp.get("data", {})
			if not comp_d.is_empty():
				VoxelCatalog.load_from_bridge(comp_d)
			_refresh_all(true)
		)
	)


func _step_ticks(n: int) -> void:
	if not bridge.is_bridge_ready() or _busy_step:
		return
	_busy_step = true
	bridge.request("step", {"ticks": n}, func(_res: Dictionary) -> void:
		_busy_step = false
		_refresh_all(false)
	)


func _refresh_player_only() -> void:
	if not bridge.is_bridge_ready():
		return
	bridge.request("player", {}, func(r_p: Dictionary) -> void:
		var pd: Dictionary = r_p.get("data", {})
		_apply_player_response(pd, false)
	)


func _refresh_all(force_respawn: bool = false) -> void:
	if not bridge.is_bridge_ready():
		return
	bridge.request("status", {}, func(r_st: Dictionary) -> void:
		_status_data = r_st.get("data", {})
		_update_zone_badge()
		_event_feed.ingest_state(_player_data, _status_data)
	)
	bridge.request("overworld", {}, func(r_ov: Dictionary) -> void:
		_overworld_data = r_ov.get("data", {})
		if force_respawn or not _world_reset_done:
			_world_reset_done = true
			world.reset_for_new_world(_overworld_data)
			_world_spawned = false
			if force_respawn:
				_event_feed.reset_feed()
				_hints_panel.reset_hints()
		var pd_cur: Dictionary = _player_data.get("derived", {})
		var si_cur: Dictionary = pd_cur.get("si", {})
		_map_modal.set_data(_overworld_data, _viewed_cell, String(si_cur.get("limiting_element", "C")))
		bridge.request("player", {}, func(r_p: Dictionary) -> void:
			var pd: Dictionary = r_p.get("data", {})
			_apply_player_response(pd, force_respawn)
		)
	)


func _apply_chunk_snapshot(ch_data: Dictionary) -> void:
	if ch_data.is_empty():
		return
	var coords: Array = ch_data.get("coords", [_viewed_cell.x, _viewed_cell.y])
	var cx: int = int(coords[0]) if coords.size() >= 2 else _viewed_cell.x
	var cy: int = int(coords[1]) if coords.size() >= 2 else _viewed_cell.y
	if cx == _viewed_cell.x and cy == _viewed_cell.y:
		_current_chunk_data = ch_data
	world.update_cached_chunk(cx, cy, ch_data)
	_update_zone_badge()
	_update_aim_banner()
	if _matter_modal.visible:
		_refresh_matter_modal()


func _apply_player_response(pdata: Dictionary, force_respawn: bool) -> void:
	if pdata.is_empty():
		return
	_player_data = pdata
	world.player.sync_from_player_data(_player_data)
	_update_autopilot_button(bool(_player_data.get("autopilot", true)))

	var pd: Dictionary = _player_data.get("derived", {})
	var pos: Array = pd.get("pos", [0, 0])
	var ch: Dictionary = _player_data.get("chunk", {})
	if not pd.is_empty() and pos.size() >= 2:
		var px: int = int(pos[0])
		var py: int = int(pos[1])
		if not _world_spawned or force_respawn:
			_world_spawned = true
			_viewed_cell = Vector2i(px, py)
			_map_modal.overworld_view.set_selected_cell(_viewed_cell)
			if not ch.is_empty():
				_current_chunk_data = ch
			world.spawn_player_at_cell(px, py, ch, bridge)
		elif not ch.is_empty():
			if px == _viewed_cell.x and py == _viewed_cell.y:
				_current_chunk_data = ch
			world.update_cached_chunk(px, py, ch)

	_rebuild_hotbar_from_sim()
	_refresh_hotbar_ui()
	_update_zone_badge()
	_update_telemetry_pill()
	_update_aim_banner()
	_needs_panel.update_from_sim(_player_data, _overworld_data)
	_event_feed.ingest_state(_player_data, _status_data)
	_hints_panel.evaluate_state(_player_data, _status_data)

	var is_alive_now: bool = (not pd.is_empty()) and bool(pd.get("alive", true)) and (_player_data.get("player_idx", null) != null)
	if is_alive_now:
		_player_was_alive = true
	elif _player_was_alive and not _death_modal.visible:
		_player_was_alive = false
		_auto_play = false
		_stop_walk_to_cell()
		_death_modal.show_recap(_player_data)
		_sync_modal_input_lock()

	if _science_modal.visible:
		_update_science_modal()
	if _matter_modal.visible:
		_refresh_matter_modal()
	if _chronicle_modal.visible:
		_update_chronicle_modal()
	if _catalog_modal.visible:
		_populate_catalog_grid()


func _on_overworld_cell_selected(cx: int, cy: int) -> void:
	_viewed_cell = Vector2i(cx, cy)
	_map_modal.overworld_view.set_selected_cell(_viewed_cell)
	bridge.request("chunk", {"cx": cx, "cy": cy, "grid_size": 16, "apply_deltas": true}, func(r_ch: Dictionary) -> void:
		var cdata: Dictionary = r_ch.get("data", {})
		_current_chunk_data = cdata
		world.spawn_player_at_cell(cx, cy, cdata, bridge)
		_toast(Loc.t("msg_chunk_jump", [cx, cy]), "#74c0fc")
		_update_zone_badge()
		_update_aim_banner()
		if _matter_modal.visible:
			_refresh_matter_modal()
	)


# --- Direct Sim Actions ---

func _harvest_limiting_element() -> void:
	var pd: Dictionary = _player_data.get("derived", {})
	var si: Dictionary = pd.get("si", {})
	var lim: String = String(si.get("limiting_element", "C"))
	var syms: Array = _player_data.get("element_symbols", ["C", "H", "N", "O", "P", "S"])
	var elem_idx: int = maxi(0, syms.find(lim))
	_send_player_action({"act": "harvest", "target": ["elem", elem_idx], "qty": 3.0})


func _consume_best_food() -> void:
	var food_cid: int = int(_player_data.get("food_cid", VoxelCatalog.find_cid_by_formula("C2H6O", 0)))
	var pv: Dictionary = _player_data.get("view", {})
	var inv_d: Dictionary = pv.get("inv", {})
	var cid_to_eat: int = food_cid
	var raw_fq: Variant = inv_d.get(str(food_cid), inv_d.get(food_cid, 0.0))
	var best_q: float = float(raw_fq) if raw_fq != null else 0.0
	if best_q <= 0.05:
		for k: Variant in inv_d.keys():
			var ks: String = String(k)
			if not ks.is_valid_int():
				continue
			var q: float = float(inv_d[k])
			if q > best_q:
				best_q = q
				cid_to_eat = int(ks)
	if best_q <= 0.02:
		_toast("В трюме нет топлива! Добывайте воксели [ЛКМ].", "#ffa94d")
		return
	_send_player_action({"act": "consume", "cid": cid_to_eat, "qty": minf(8.0, best_q)})
	_toast("Потреблено: %s (+кДж)" % VoxelCatalog.formula(cid_to_eat), "#8ce99a")


func _trigger_react_or_explore() -> void:
	var pv: Dictionary = _player_data.get("view", {})
	var know: Array = pv.get("knowledge", [])
	for raw_m: Variant in know:
		if raw_m is Dictionary:
			var m: Dictionary = raw_m
			if String(m.get("kind", "")) == "recipe":
				var vals: Array = m.get("value", [])
				if vals.size() > 0:
					_send_player_action({"act": "react", "reaction": int(vals[0])})
					_toast("Запущена реакция #%d" % int(vals[0]), "#d0bfff")
					return
	_send_player_action({"act": "explore"})
	_toast("Поиск нового химического рецепта (Explore)...", "#a5f3fc")


func _send_social_action(act_name: String) -> void:
	var act: Dictionary = {"act": act_name}
	if _selected_target_id > 0:
		act["target_id"] = _selected_target_id
	if act_name == "offer" or act_name == "accept":
		var pv: Dictionary = _player_data.get("view", {})
		var inv_d: Dictionary = pv.get("inv", {})
		var food_cid: int = int(_player_data.get("food_cid", 0))
		var give_cid: int = -1
		var give_q: float = 0.0
		for k: Variant in inv_d.keys():
			var ks: String = String(k)
			if not ks.is_valid_int():
				continue
			var q: float = float(inv_d[k])
			var c: int = int(ks)
			if q > 0.1 and c != food_cid:
				give_cid = c
				give_q = minf(1.0, q * 0.5)
				break
		if give_cid < 0:
			for k: Variant in inv_d.keys():
				var ks: String = String(k)
				if not ks.is_valid_int():
					continue
				var q: float = float(inv_d[k])
				if q > give_q:
					give_q = q
					give_cid = int(ks)
			give_q = minf(1.0, give_q * 0.5)
		if give_cid < 0 or give_q <= 0.02:
			_toast("Нет ресурсов в трюме для обмена!", "#ffa94d")
			return
		var want_cid: int = food_cid
		if give_cid == food_cid:
			var syms: Array = _player_data.get("element_symbols", ["C", "H", "N", "O", "P", "S"])
			var pd: Dictionary = _player_data.get("derived", {})
			var si: Dictionary = pd.get("si", {})
			var lim: String = String(si.get("limiting_element", "N"))
			want_cid = maxi(0, syms.find(lim))
			if want_cid == give_cid:
				want_cid = (give_cid + 1) % maxi(2, syms.size())
		act["give_cid"] = give_cid
		act["give_qty"] = maxf(0.1, give_q)
		act["want_cid"] = want_cid
		act["want_qty"] = 0.5
	_send_player_action(act)


func _send_player_action(act: Dictionary) -> void:
	if not bridge.is_bridge_ready() or _busy_step:
		return
	_busy_step = true
	bridge.request("action", {"action": act, "auto_step": true, "until_turn": true}, func(res: Dictionary) -> void:
		_busy_step = false
		var data: Dictionary = res.get("data", {})
		var pdata: Dictionary = data.get("player", {})
		if not pdata.is_empty():
			_apply_player_response(pdata, false)
		bridge.request("status", {}, func(r_st: Dictionary) -> void:
			_status_data = r_st.get("data", {})
			_update_zone_badge()
		)
	)


# --- Save & Load Checkpoints ---

func _save_checkpoint() -> void:
	if not bridge.is_bridge_ready():
		return
	var ckpt: String = _save_dir_path()
	bridge.request("save", {"path": ckpt}, func(res: Dictionary) -> void:
		if bool(res.get("ok", false)):
			var f: FileAccess = FileAccess.open(ckpt + ".voxel.json", FileAccess.WRITE)
			if f != null:
				f.store_string(JSON.stringify(world.export_state()))
				f.close()
			_toast("Сохранено: %s" % ckpt.get_file(), "#69db7c")
	)


func _load_checkpoint() -> void:
	if not bridge.is_bridge_ready():
		return
	var ckpt: String = _save_dir_path()
	if not FileAccess.file_exists(ckpt):
		_toast("Нет сохранения (нажмите F5)", "#ffa94d")
		return
	bridge.request("load", {"path": ckpt}, func(res: Dictionary) -> void:
		if bool(res.get("ok", false)):
			_toast("Загружено сохранение мира!", "#69db7c")
			bridge.request("compounds", {}, func(r_comp: Dictionary) -> void:
				var comp_d: Dictionary = r_comp.get("data", {})
				if not comp_d.is_empty():
					VoxelCatalog.load_from_bridge(comp_d)
				bridge.request("status", {}, func(r_st: Dictionary) -> void:
					_status_data = r_st.get("data", {})
					_update_zone_badge()
				)
				bridge.request("overworld", {}, func(r_ov: Dictionary) -> void:
					_overworld_data = r_ov.get("data", {})
					_world_reset_done = true
					world.reset_for_new_world(_overworld_data)
					_world_spawned = true
					var vpath: String = ckpt + ".voxel.json"
					if FileAccess.file_exists(vpath):
						var f: FileAccess = FileAccess.open(vpath, FileAccess.READ)
						if f != null:
							var parsed: Variant = JSON.parse_string(f.get_as_text())
							f.close()
							if parsed is Dictionary:
								world.import_state(parsed as Dictionary)
					_map_modal.overworld_view.set_overworld(_overworld_data, _viewed_cell)
					bridge.request("player", {}, func(r_p: Dictionary) -> void:
						_apply_player_response(r_p.get("data", {}), false)
					)
				)
			)
	)


# --- HUD & Modal Text Rendering ---

func _current_cell_temp_k() -> float:
	if not _current_chunk_data.is_empty():
		return float(_current_chunk_data.get("cell_temp_K", _current_chunk_data.get("temperature_K", 288.15)))
	return 288.15


func _current_zone_name(cc: Vector2i) -> String:
	var zname: String = "Равнина"
	var terrain: Dictionary = _overworld_data.get("terrain", {})
	var zgrid: Array = terrain.get("zone_label", [])
	var znames: Array = _overworld_data.get("zone_names", [])
	if cc.y >= 0 and cc.y < zgrid.size() and zgrid[cc.y] is Array:
		var row_arr: Array = zgrid[cc.y]
		if cc.x >= 0 and cc.x < row_arr.size():
			var zid: int = int(row_arr[cc.x])
			if zid >= 0 and zid < znames.size():
				zname = String(znames[zid]).capitalize()
	elif _current_chunk_data.has("zone_name"):
		zname = String(_current_chunk_data.get("zone_name", "Равнина")).capitalize()
	return zname


func _update_zone_badge() -> void:
	var cc: Vector2i = world.player.get_current_chunk()
	var zname: String = _current_zone_name(cc)
	var temp_k: float = _current_cell_temp_k()
	var t_tick: int = int(_status_data.get("tick", _player_data.get("tick", 0)))
	var alive_n: int = int(_status_data.get("alive", 0))
	var day: int = (t_tick / 24) + 1
	var hour: int = t_tick % 24
	_lbl_zone_meta.text = "%s • (%d,%d) • %.1fK (%.1f°C) • %s" % [
		zname, cc.x, cc.y, temp_k, temp_k - 273.15, Loc.t("alive_short", [alive_n])
	]
	_lbl_clock_sub.text = "%s • %s" % [Loc.t("day_hour", [day, hour, t_tick]), Loc.t("tick_hour_note")]


func _update_telemetry_pill() -> void:
	var pd: Dictionary = _player_data.get("derived", {})
	if pd.is_empty():
		return
	var si: Dictionary = pd.get("si", {})
	var trpg: Dictionary = pd.get("trpg", {})
	var en_kj: float = float(si.get("energy_kJ", 0.0)) if si.get("energy_kJ", null) != null else 0.0
	var cap_v: Variant = si.get("energy_cap_kJ", null)
	var cap_str: String = ("%.1f" % float(cap_v)) if cap_v != null else "∞"
	var mass_kg: float = float(si.get("elemental_mass_kg", 0.0)) if si.get("elemental_mass_kg", null) != null else 0.0
	var dry_kg: float = float(si.get("dry_mass_kg", 0.0)) if si.get("dry_mass_kg", null) != null else 0.0
	var wat_kg: float = float(si.get("water_mass_kg", 0.0)) if si.get("water_mass_kg", null) != null else 0.0
	var bmr_d: float = float(si.get("bmr_kJ_per_day", 0.0)) if si.get("bmr_kJ_per_day", null) != null else 0.0
	var bmr_h: float = bmr_d / 24.0
	var walk_k: float = float(si.get("walk_cost_kJ_per_km", 0.0)) if si.get("walk_cost_kJ_per_km", null) != null else 0.0
	var phi: float = float(si.get("phi", 1.0))
	var lim: String = String(si.get("limiting_element", "-"))
	var hrs_left: float = (en_kj / bmr_h) if bmr_h > 1e-6 else 999.0

	var ratios: Dictionary = si.get("body_ratios", {})
	var ratio_parts: Array[String] = []
	for sym: Variant in ratios.keys():
		ratio_parts.append("%s:%.2f" % [String(sym), float(ratios[sym])])
	var ratios_str: String = " ".join(ratio_parts) if not ratio_parts.is_empty() else "—"

	for abbr: String in _trpg_stat_labels.keys():
		var slot: Dictionary = _trpg_stat_labels[abbr]
		var lbl: Label = slot["label"]
		var pill: PanelContainer = slot["pill"]
		var entry: Dictionary = trpg.get(abbr, {})
		var score: int = int(entry.get("score", 0))
		var raw_val: float = float(entry.get("value", 0.0))
		var txt: String = String(entry.get("text", "%d/128 # %.2f" % [score, raw_val]))
		lbl.text = "%s %s" % [abbr, txt]
		var tt: String = ""
		if abbr == "VIT":
			tt = Loc.t("tt_vit", [score, mass_kg, dry_kg, wat_kg, lim, phi, ratios_str])
		elif abbr == "STA":
			tt = Loc.t("tt_sta", [score, en_kj, en_kj, cap_str, bmr_d, bmr_h, hrs_left, walk_k])
		else:
			tt = Loc.t("tt_axis", [abbr, score, raw_val, mass_kg, bmr_d, walk_k])
		lbl.tooltip_text = tt
		pill.tooltip_text = tt

	_lbl_telemetry_sub.text = "%s • %s • %s" % [
		Loc.t("hud_lim", [lim]),
		Loc.t("hud_phi", [phi]),
		Loc.t("hud_bmr_h", [hrs_left]),
	]

	var goals: Array = _player_data.get("goals", [])
	var done_cnt: int = 0
	var next_title: String = Loc.t("goals_all_done")
	var next_prog: String = ""
	for raw_g: Variant in goals:
		if raw_g is Dictionary:
			var g: Dictionary = raw_g
			if bool(g.get("done", false)):
				done_cnt += 1
			elif next_title == Loc.t("goals_all_done"):
				next_title = String(g.get("label", ""))
				next_prog = String(g.get("progress", ""))
	if next_prog.is_empty():
		_lbl_goal_pill.text = Loc.t("goals_fmt", [done_cnt, goals.size(), next_title])
	else:
		_lbl_goal_pill.text = Loc.t("goals_fmt", [done_cnt, goals.size(), "%s (%s)" % [next_title, next_prog]])


func _update_aim_banner() -> void:
	var active_c: int = _active_cid()
	var hold_form: String = VoxelCatalog.formula(active_c) if active_c >= 0 else "—"
	var kind: String = String(_aim_hit.get("kind", ""))

	var tool_tag: String = Loc.t("tool_flatten") if world.player.sculpt_mode == "flatten" else Loc.t("tool_dig")
	if kind == "voxel" and _aim_cid >= 0 and VoxelCatalog.has_cid(_aim_cid):
		var form: String = VoxelCatalog.formula(_aim_cid)
		var role_key: String = VoxelCatalog.emergent_role_label(_aim_cid)
		var role_tag: String = Loc.role_tag(role_key)
		var role_m: float = VoxelCatalog.role_mult(_aim_cid, role_key)
		_lbl_aim.text = Loc.t("aim_voxel", [form, _aim_temp_k, role_tag, role_m, tool_tag, hold_form])
	elif kind == "actor":
		var d: Dictionary = _aim_hit.get("data", {})
		_lbl_aim.text = Loc.t("aim_actor", [int(d.get("id", -1)), int(d.get("generation", 0))])
	elif kind == "flora" or kind == "rock" or kind == "waste_drop" or kind == "player_drop":
		var d_prop: Dictionary = _aim_hit.get("data", {})
		var pcid: int = int(d_prop.get("cid", -1))
		var p_label: String = VoxelCatalog.formula(pcid) if pcid >= 0 else (Loc.t("flora_lbl") if kind == "flora" else Loc.t("mineral_lbl"))
		_lbl_aim.text = Loc.t("aim_prop", [p_label, tool_tag, hold_form])
	else:
		var role_h: String = Loc.role_tag(VoxelCatalog.emergent_role_label(active_c)) if active_c >= 0 else "—"
		var cell_t: float = _current_cell_temp_k()
		_lbl_aim.text = Loc.t("aim_free", [tool_tag, hold_form, role_h, cell_t])


func _update_science_modal() -> void:
	var pd: Dictionary = _player_data.get("derived", {})
	var si: Dictionary = pd.get("si", {})
	var goals: Array = _player_data.get("goals", [])
	var lr: Dictionary = _player_data.get("life_record", {})
	var lscore: int = int(_player_data.get("lineage_score", 0))
	var trpg: Dictionary = pd.get("trpg", {})
	var pv: Dictionary = _player_data.get("view", {})

	var s: String = "[b]Династия:[/b] Пок.%d | Потомков: %d | Lineage Score: %d\n\n" % [
		int(lr.get("max_gen", pd.get("generation", 0))),
		int(lr.get("children", 0)),
		lscore,
	]
	s += "[b]1. Цели Жизни (Thermobox Objectives):[/b]\n"
	for raw_g: Variant in goals:
		if raw_g is Dictionary:
			var g: Dictionary = raw_g
			var done: bool = bool(g.get("done", false))
			var mark: String = "[color=#69db7c][OK][/color]" if done else "[color=#ffd43b][..][/color]"
			s += " %s [b]%s[/b] — %s\n" % [mark, String(g.get("label", "")), String(g.get("progress", ""))]

	var mass_kg: float = float(si.get("elemental_mass_kg", 0.0)) if si.get("elemental_mass_kg", null) != null else 0.0
	var dry_kg: float = float(si.get("dry_mass_kg", 0.0)) if si.get("dry_mass_kg", null) != null else 0.0
	var wat_kg: float = float(si.get("water_mass_kg", 0.0)) if si.get("water_mass_kg", null) != null else 0.0
	var en_kj: float = float(si.get("energy_kJ", 0.0)) if si.get("energy_kJ", null) != null else 0.0
	var bmr_d: float = float(si.get("bmr_kJ_per_day", 0.0)) if si.get("bmr_kJ_per_day", null) != null else 0.0
	var walk_k: float = float(si.get("walk_cost_kJ_per_km", 0.0)) if si.get("walk_cost_kJ_per_km", null) != null else 0.0
	s += "\n[b]2. Физика, Термодинамика (СИ) и Баланс Чанка:[/b]\n"
	s += " Масса: %.2f кг (сухая %.2f кг, вода %.2f кг) | Энергия: %.1f кДж\n" % [mass_kg, dry_kg, wat_kg, en_kj]
	s += " BMR: %.1f кДж/сут | Шаг: %.1f кДж/км | φ: %.3f | Лимит: %s | Память: %d\n" % [
		bmr_d, walk_k, float(si.get("phi", 1.0)), String(si.get("limiting_element", "-")), (pv.get("knowledge", []) as Array).size()
	]

	var cons: Dictionary = _current_chunk_data.get("conservation", {})
	if not cons.is_empty():
		var bio_err: float = float(cons.get("bio_error", 0.0))
		s += " Баланс чанка: T=%.1f K | bio_err=%s | matter_mults=%s\n" % [
			_current_cell_temp_k(),
			ThemeHelper.fmt_sci(bio_err),
			JSON.stringify(_current_chunk_data.get("matter_mults", {})),
		]

	s += "\n[b]3. Профиль Reverse-TRPG (18 характеристик, /128):[/b]\n"
	var order: Array[String] = [
		"VIT", "STA", "STR", "END", "DEX", "INT",
		"PER", "WIS", "CHA", "TRU", "AGG", "RSK",
		"MET", "ASM", "MEM", "FEC", "CAR", "LON",
	]
	var col_i: int = 0
	for k: String in order:
		var item: Dictionary = trpg.get(k, {})
		var score: int = int(item.get("score", 0))
		s += " [code]%s:%03d[/code]  " % [k, score]
		col_i += 1
		if col_i % 6 == 0:
			s += "\n"
	_txt_science.text = s


func _update_chronicle_modal() -> void:
	_chronicle_modal.update_content(_player_data)


func _open_agent_card(hit: Dictionary) -> void:
	var d: Dictionary = hit.get("data", {})
	var aid: int = int(d.get("id", -1))
	var aidx: int = int(d.get("idx", -1))
	_selected_actor_data = d
	_selected_target_id = aid
	if aidx >= 0:
		_open_agent_card_by_idx(aidx)
	else:
		_close_all_modals()
		_agent_modal.set_agent_data(d)
		_agent_modal.visible = true
		_sync_modal_input_lock()


func _open_agent_card_by_idx(agent_idx: int) -> void:
	_close_all_modals()
	_agent_modal.show_loading(agent_idx)
	_sync_modal_input_lock()
	if not bridge.is_bridge_ready():
		return
	bridge.request("agent", {"agent_idx": agent_idx}, func(res: Dictionary) -> void:
		if not bool(res.get("ok", false)):
			return
		var ad: Dictionary = res.get("data", {})
		if not ad.is_empty():
			_selected_actor_data = ad
			_selected_target_id = int(ad.get("id", -1))
			_agent_modal.set_agent_data(ad)
	)


func _open_map_at_cell(cx: int, cy: int) -> void:
	_viewed_cell = Vector2i(cx, cy)
	_close_all_modals()
	var pd: Dictionary = _player_data.get("derived", {})
	var si: Dictionary = pd.get("si", {})
	_map_modal.set_data(_overworld_data, _viewed_cell, String(si.get("limiting_element", "C")))
	_map_modal.visible = true
	_sync_modal_input_lock()


func _start_walk_to_cell(cx: int, cy: int) -> void:
	_walk_target = Vector2i(cx, cy)
	_walking_to_cell = true
	_walk_accum = 0.25
	var pd: Dictionary = _player_data.get("derived", {})
	var pos: Array = pd.get("pos", [0, 0])
	var dist: int = absi(cx - int(pos[0])) + absi(cy - int(pos[1]))
	_map_modal.set_walk_state(true, _walk_target, dist)


func _stop_walk_to_cell() -> void:
	_walking_to_cell = false
	_walk_target = Vector2i(-1, -1)
	_map_modal.set_walk_state(false, _walk_target, 0)


func _step_walk_to_target() -> void:
	var pd: Dictionary = _player_data.get("derived", {})
	var pos: Array = pd.get("pos", [0, 0])
	if pos.size() < 2:
		_stop_walk_to_cell()
		return
	var px: int = int(pos[0])
	var py: int = int(pos[1])
	var dx: int = _walk_target.x - px
	var dy: int = _walk_target.y - py
	if dx == 0 and dy == 0:
		_stop_walk_to_cell()
		_toast(Loc.t("map_arrived", [px, py]), "#86efac")
		return
	var step_dx: int = 0
	var step_dy: int = 0
	if absi(dx) >= absi(dy):
		step_dx = 1 if dx > 0 else -1
	else:
		step_dy = 1 if dy > 0 else -1
	_map_modal.set_walk_state(true, _walk_target, absi(dx) + absi(dy))
	_send_player_action({"act": "move", "dx": step_dx, "dy": step_dy})


func _request_succeed_player() -> void:
	if not bridge.is_bridge_ready():
		return
	_death_modal.visible = false
	_sync_modal_input_lock()
	bridge.request("succeed_player", {}, func(res: Dictionary) -> void:
		if bool(res.get("ok", false)):
			_toast(Loc.t("death_succeeded"), "#86efac")
			_refresh_all(true)
		else:
			bridge.request("action", {"action": {"act": "rest"}, "auto_step": false}, func(_r2: Dictionary) -> void:
				_toast(Loc.t("death_succeeded"), "#86efac")
				_refresh_all(true)
			)
	)


func _refresh_all_ui_language() -> void:
	_btn_mode.text = Loc.t("mode_crea") if world.player.creative_mode else Loc.t("mode_surv")
	_btn_play.text = Loc.t("pause") if _auto_play else Loc.t("play")
	_btn_speed.tooltip_text = Loc.t("tick_hour_note")
	_btn_lang.text = Loc.t("set_lang")
	_btn_hints_toggle.text = Loc.t("set_hints", [Loc.t("set_on") if _hints_panel.hints_enabled else Loc.t("set_off")])
	_htxt_help.text = Loc.t("help_body")
	_update_autopilot_button(bool(_player_data.get("autopilot", true)))

	var top_nav := get_node_or_null("Control/TopNavRow")
	if top_nav == null:
		for c: Node in get_children():
			var found := c.find_child("TopNavRow", true, false)
			if found != null:
				top_nav = found
				break
	if top_nav != null:
		var map_b := top_nav.get_node_or_null("BtnMap") as Button
		if map_b != null: map_b.text = Loc.t("btn_map")
		var chr_b := top_nav.get_node_or_null("BtnChron") as Button
		if chr_b != null: chr_b.text = Loc.t("btn_chronicle")
		var cat_b := top_nav.get_node_or_null("BtnCat") as Button
		if cat_b != null: cat_b.text = Loc.t("btn_catalog")
		var sci_b := top_nav.get_node_or_null("BtnSci") as Button
		if sci_b != null: sci_b.text = Loc.t("btn_science")
		var lab_b := top_nav.get_node_or_null("BtnLab") as Button
		if lab_b != null: lab_b.text = Loc.t("btn_lab")
		var esc_b := top_nav.get_node_or_null("BtnMenu") as Button
		if esc_b != null: esc_b.text = Loc.t("btn_menu")

	_update_zone_badge()
	_update_telemetry_pill()
	_update_aim_banner()
	_refresh_hotbar_ui()
	_needs_panel.update_from_sim(_player_data, _overworld_data)
	_event_feed.ingest_state(_player_data, _status_data)
	_map_modal.refresh_labels()
	_chronicle_modal.refresh_labels()
	_agent_modal.refresh_labels()


# --- Helpers ---

func _wpos_to_chunk_coord(wpos: Vector3i) -> Vector2i:
	return Vector2i(
		floori(float(wpos.x) / float(VoxelChunk.CHUNK_W)),
		floori(float(wpos.z) / float(VoxelChunk.CHUNK_D))
	)


func _ru_role_tag(role_key: String) -> String:
	match role_key:
		"store":
			return "store/склад"
		"defend":
			return "defend/щит"
		"move":
			return "move/путь"
		"react":
			return "react/катал"
		"harvest":
			return "harvest/добыча"
		"carry":
			return "carry/груз"
	return role_key


func _format_element_stock(raw_stock: Variant, syms: Array) -> String:
	var parts: Array[String] = []
	if raw_stock is Dictionary:
		var sd: Dictionary = raw_stock
		for k: Variant in sd.keys():
			parts.append("%s:%.1f" % [String(k), float(sd[k])])
	elif raw_stock is Array:
		var sa: Array = raw_stock
		for i: int in range(sa.size()):
			var sym: String = String(syms[i]) if i < syms.size() else ("E%d" % i)
			parts.append("%s:%.1f" % [sym, float(sa[i])])
	return "  ".join(parts) if not parts.is_empty() else "—"


func _parse_matter_deposits(raw_dep: Variant) -> Array[Dictionary]:
	var out: Array[Dictionary] = []
	if raw_dep is Array:
		var arr: Array = raw_dep
		for item: Variant in arr:
			if item is Dictionary:
				var d: Dictionary = item
				out.append({"cid": int(d.get("cid", -1)), "qty": float(d.get("qty", 0.0))})
			elif item is Array:
				var pair: Array = item
				if pair.size() >= 2:
					out.append({"cid": int(pair[0]), "qty": float(pair[1])})
	elif raw_dep is Dictionary:
		var dm: Dictionary = raw_dep
		for k: Variant in dm.keys():
			out.append({"cid": int(k), "qty": float(dm[k])})
	return out


func _rxn_entry_cid(entry: Variant) -> int:
	if entry is Dictionary:
		var ed: Dictionary = entry
		return int(ed.get("cid", ed.get("id", -1)))
	if entry is int or entry is float:
		return int(entry)
	if entry is String:
		var s: String = entry
		if s.is_valid_int():
			return int(s)
		return VoxelCatalog.find_cid_by_formula(s, -1)
	return -1


func _extract_reaction_pair(rxn: Dictionary) -> Array[int]:
	var cid_a: int = int(rxn.get("cid_a", rxn.get("a", -1)))
	var cid_b: int = int(rxn.get("cid_b", rxn.get("b", -1)))
	if cid_a < 0 or cid_b < 0:
		var r_arr: Array = rxn.get("reactants", rxn.get("in", []))
		if r_arr.size() >= 1:
			cid_a = _rxn_entry_cid(r_arr[0])
		if r_arr.size() >= 2:
			cid_b = _rxn_entry_cid(r_arr[1])
		elif cid_a >= 0:
			cid_b = cid_a
	if cid_a < 0:
		cid_a = maxi(0, _active_cid())
	if cid_b < 0:
		cid_b = cid_a
	return [cid_a, cid_b]


func _format_reaction_line(rxn: Dictionary, cid_a: int, cid_b: int) -> String:
	var eq: String = String(rxn.get("equation", ""))
	if not eq.is_empty():
		return eq
	var p_arr: Array = rxn.get("products", rxn.get("out", []))
	var prod_parts: Array[String] = []
	for p_raw: Variant in p_arr:
		var pcid: int = _rxn_entry_cid(p_raw)
		if pcid >= 0:
			prod_parts.append(VoxelCatalog.formula(pcid))
	var prod_s: String = " + ".join(prod_parts) if not prod_parts.is_empty() else "?"
	var dg: float = float(rxn.get("dG", rxn.get("delta_g", rxn.get("dH", 0.0))))
	return "%s + %s -> %s (ΔG %.2f)" % [
		VoxelCatalog.formula(cid_a),
		VoxelCatalog.formula(cid_b),
		prod_s,
		dg,
	]


func _toast(msg: String, hex_col: String = "#dbe7f3") -> void:
	_toast_lines.append("[color=%s]%s[/color]" % [hex_col, msg])
	if _toast_lines.size() > 4:
		_toast_lines.remove_at(0)
	_toast_box.text = "\n".join(_toast_lines)
	_toast_card.visible = true
	_toast_ttl = 5.5
