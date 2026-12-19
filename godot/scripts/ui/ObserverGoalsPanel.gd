class_name ObserverGoalsPanel
extends Control

## Top-left Steward Energy, Biosphere Limiting Element & 6-Milestone Tracker,
## plus non-blocking Milestone Toast and Collapse Recovery banner.

signal emergency_seed_requested

var _panel: PanelContainer = PanelContainer.new()
var _lbl_energy: Label = Label.new()
var _bar_energy: ProgressBar = ProgressBar.new()
var _lbl_limiting: Label = Label.new()
var _btn_expand: Button = Button.new()
var _lbl_goal_hdr: Label = Label.new()
var _bar_goal: ProgressBar = ProgressBar.new()
var _goals_list: VBoxContainer = VBoxContainer.new()

var _toast: PanelContainer = PanelContainer.new()
var _lbl_toast: Label = Label.new()
var _toast_timer: float = 0.0

var _collapse_banner: PanelContainer = PanelContainer.new()
var _lbl_collapse: Label = Label.new()
var _btn_recover: Button = Button.new()

var _expanded: bool = false
var _last_steward: Dictionary = {}
var _seen_done: Dictionary = {}


func _init() -> void:
	set_anchors_preset(Control.PRESET_FULL_RECT)
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	_build_main_panel()
	_build_toast()
	_build_collapse_banner()
	refresh_labels()


func _build_main_panel() -> void:
	_panel.set_anchors_preset(Control.PRESET_TOP_LEFT)
	_panel.offset_left = 10
	_panel.offset_top = 56
	_panel.offset_right = 285
	_panel.custom_minimum_size = Vector2(275, 0)
	_panel.add_theme_stylebox_override(
		"panel",
		ThemeHelper.make_panel_style(Color(0.05, 0.08, 0.13, 0.84), Color(0.28, 0.45, 0.64, 0.62), 9, 10, 8)
	)
	add_child(_panel)

	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 5)
	_panel.add_child(v)

	var hdr := HBoxContainer.new()
	hdr.add_theme_constant_override("separation", 6)
	v.add_child(hdr)

	_lbl_energy.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_lbl_energy.add_theme_font_size_override("font_size", 12)
	_lbl_energy.add_theme_color_override("font_color", Color("#7dd3fc"))
	hdr.add_child(_lbl_energy)

	_lbl_limiting.add_theme_font_size_override("font_size", 11)
	_lbl_limiting.add_theme_color_override("font_color", Color("#fbbf24"))
	hdr.add_child(_lbl_limiting)

	_bar_energy.min_value = 0.0
	_bar_energy.max_value = 200.0
	_bar_energy.value = 100.0
	_bar_energy.show_percentage = false
	_bar_energy.custom_minimum_size = Vector2(0, 7)
	v.add_child(_bar_energy)

	var goal_row := HBoxContainer.new()
	goal_row.add_theme_constant_override("separation", 4)
	v.add_child(goal_row)

	_lbl_goal_hdr.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_lbl_goal_hdr.add_theme_font_size_override("font_size", 11)
	_lbl_goal_hdr.add_theme_color_override("font_color", Color("#e2e8f0"))
	_lbl_goal_hdr.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	goal_row.add_child(_lbl_goal_hdr)

	_btn_expand.text = "+"
	_btn_expand.custom_minimum_size = Vector2(24, 22)
	_btn_expand.add_theme_font_size_override("font_size", 11)
	_btn_expand.pressed.connect(func() -> void:
		_expanded = not _expanded
		_btn_expand.text = "-" if _expanded else "+"
		_goals_list.visible = _expanded
	)
	goal_row.add_child(_btn_expand)

	_bar_goal.min_value = 0.0
	_bar_goal.max_value = 100.0
	_bar_goal.value = 0.0
	_bar_goal.show_percentage = false
	_bar_goal.custom_minimum_size = Vector2(0, 5)
	v.add_child(_bar_goal)

	_goals_list.visible = false
	_goals_list.add_theme_constant_override("separation", 3)
	v.add_child(_goals_list)


func _build_toast() -> void:
	_toast.visible = false
	_toast.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_toast.set_anchors_preset(Control.PRESET_TOP_WIDE)
	_toast.anchor_left = 0.5
	_toast.anchor_right = 0.5
	_toast.offset_left = -190
	_toast.offset_right = 190
	_toast.offset_top = 56
	_toast.offset_bottom = 94
	_toast.add_theme_stylebox_override(
		"panel",
		ThemeHelper.make_panel_style(Color(0.06, 0.16, 0.14, 0.94), Color("#34d399"), 10, 14, 8)
	)
	add_child(_toast)

	_lbl_toast.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_lbl_toast.add_theme_font_size_override("font_size", 13)
	_lbl_toast.add_theme_color_override("font_color", Color("#a7f3d0"))
	_toast.add_child(_lbl_toast)


func _build_collapse_banner() -> void:
	_collapse_banner.visible = false
	_collapse_banner.set_anchors_preset(Control.PRESET_TOP_WIDE)
	_collapse_banner.anchor_left = 0.5
	_collapse_banner.anchor_right = 0.5
	_collapse_banner.offset_left = -220
	_collapse_banner.offset_right = 220
	_collapse_banner.offset_top = 104
	_collapse_banner.offset_bottom = 166
	_collapse_banner.add_theme_stylebox_override(
		"panel",
		ThemeHelper.make_panel_style(Color(0.22, 0.06, 0.08, 0.94), Color("#f87171"), 10, 14, 8)
	)
	add_child(_collapse_banner)

	var h := HBoxContainer.new()
	h.add_theme_constant_override("separation", 10)
	_collapse_banner.add_child(h)

	_lbl_collapse.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_lbl_collapse.add_theme_font_size_override("font_size", 12)
	_lbl_collapse.add_theme_color_override("font_color", Color("#fecaca"))
	_lbl_collapse.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	h.add_child(_lbl_collapse)

	ThemeHelper.style_button(_btn_recover, Color("#155e75"), Color("#ecfeff"))
	_btn_recover.pressed.connect(func() -> void: emergency_seed_requested.emit())
	h.add_child(_btn_recover)


func _process(delta: float) -> void:
	if _toast.visible:
		_toast_timer -= delta
		if _toast_timer <= 0.0:
			_toast.visible = false


func show_feedback(msg: String, is_good: bool = true) -> void:
	_lbl_toast.text = msg
	_lbl_toast.add_theme_color_override("font_color", Color("#a7f3d0") if is_good else Color("#fecaca"))
	_toast.visible = true
	_toast_timer = 3.5


func update_status(st: Dictionary) -> void:
	var alive_n: int = int(st.get("alive", 1))
	_collapse_banner.visible = (alive_n <= 0)
	var steward: Dictionary = st.get("steward", {}) as Dictionary
	if steward.is_empty():
		return
	_last_steward = steward
	_rebuild()


func _rebuild() -> void:
	if _last_steward.is_empty():
		return
	var sandbox: bool = bool(_last_steward.get("sandbox", false))
	var energy: float = float(_last_steward.get("energy", 0.0))
	var max_e: float = maxf(1.0, float(_last_steward.get("max_energy", 200.0)))
	if sandbox:
		_lbl_energy.text = Loc.t("steward_energy_sandbox")
		_bar_energy.max_value = 100.0
		_bar_energy.value = 100.0
	else:
		_lbl_energy.text = Loc.t("steward_energy_fmt", [int(round(energy)), int(round(max_e))])
		_bar_energy.max_value = max_e
		_bar_energy.value = clampf(energy, 0.0, max_e)

	var lim: String = String(_last_steward.get("limiting_element", ""))
	if lim.is_empty():
		_lbl_limiting.text = Loc.t("steward_lim_ok")
		_lbl_limiting.add_theme_color_override("font_color", Color("#86efac"))
	else:
		_lbl_limiting.text = Loc.t("steward_lim_fmt", [lim])
		_lbl_limiting.add_theme_color_override("font_color", Color("#fbbf24"))

	var ms_arr: Array = _last_steward.get("milestones", []) as Array
	var done_cnt: int = int(_last_steward.get("completed_count", 0))
	var tot_cnt: int = int(_last_steward.get("total_count", ms_arr.size()))

	var active_ms: Dictionary = {}
	for raw: Variant in ms_arr:
		if not (raw is Dictionary):
			continue
		var m: Dictionary = raw as Dictionary
		var mid: String = String(m.get("id", ""))
		var is_done: bool = bool(m.get("done", false))
		if is_done and not _seen_done.has(mid):
			_seen_done[mid] = true
			show_feedback(Loc.t("ms_toast", [Loc.t("ms_" + mid), int(m.get("reward", 0))]), true)
		if not is_done and active_ms.is_empty():
			active_ms = m

	if active_ms.is_empty() and tot_cnt > 0:
		_lbl_goal_hdr.text = Loc.t("ms_all_done", [done_cnt, tot_cnt])
		_bar_goal.max_value = 1.0
		_bar_goal.value = 1.0
	elif not active_ms.is_empty():
		var amid: String = String(active_ms.get("id", ""))
		var prog: int = int(active_ms.get("progress", 0))
		var targ: int = maxi(1, int(active_ms.get("target", 1)))
		_lbl_goal_hdr.text = "%s (%d/%d) — %s %d/%d" % [
			Loc.t("ms_hdr"), done_cnt, tot_cnt, Loc.t("ms_" + amid), prog, targ
		]
		_bar_goal.max_value = float(targ)
		_bar_goal.value = float(mini(prog, targ))

	for c: Node in _goals_list.get_children():
		c.queue_free()
	for raw2: Variant in ms_arr:
		if not (raw2 is Dictionary):
			continue
		var m2: Dictionary = raw2 as Dictionary
		var mid2: String = String(m2.get("id", ""))
		var done2: bool = bool(m2.get("done", false))
		var l := Label.new()
		l.add_theme_font_size_override("font_size", 10)
		l.text = "%s %s (%d/%d)" % [
			"[x]" if done2 else "[ ]",
			Loc.t("ms_" + mid2),
			int(m2.get("progress", 0)),
			int(m2.get("target", 1)),
		]
		l.add_theme_color_override("font_color", Color("#86efac") if done2 else Color("#cbd5e1"))
		_goals_list.add_child(l)


func refresh_labels() -> void:
	_lbl_collapse.text = Loc.t("steward_collapse_msg")
	_btn_recover.text = Loc.t("steward_collapse_btn")
	_rebuild()
