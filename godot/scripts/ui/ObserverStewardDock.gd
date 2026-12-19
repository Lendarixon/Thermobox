class_name ObserverStewardDock
extends PanelContainer

## Bottom-center Steward Tool Dock (5 tactile God-Sim actions).

signal tool_selected(tool_id: String)

const TOOLS: Array[Dictionary] = [
	{"id": "inspect", "key": "1", "cost": 0, "color": Color("#94a3b8")},
	{"id": "seed_nutrients", "key": "2", "cost": 25, "color": Color("#4ade80")},
	{"id": "thermal_pulse", "key": "3", "cost": 20, "color": Color("#fb923c")},
	{"id": "spawn_founder", "key": "4", "cost": 40, "color": Color("#38bdf8")},
	{"id": "reclaim", "key": "5", "cost": -20, "color": Color("#c084fc")},
]

var _hbox: HBoxContainer = HBoxContainer.new()
var _btns: Dictionary = {}
var _active_tool: String = "inspect"
var _energy: float = 100.0
var _sandbox: bool = false


func _init() -> void:
	set_anchors_preset(Control.PRESET_BOTTOM_WIDE)
	anchor_left = 0.5
	anchor_right = 0.5
	anchor_top = 1.0
	anchor_bottom = 1.0
	grow_horizontal = Control.GROW_DIRECTION_BOTH
	grow_vertical = Control.GROW_DIRECTION_BEGIN
	offset_left = -330
	offset_right = 330
	offset_top = -68
	offset_bottom = -12
	add_theme_stylebox_override(
		"panel",
		ThemeHelper.make_panel_style(Color(0.05, 0.08, 0.13, 0.88), Color(0.28, 0.45, 0.64, 0.65), 10, 10, 6)
	)

	_hbox.add_theme_constant_override("separation", 6)
	_hbox.alignment = BoxContainer.ALIGNMENT_CENTER
	add_child(_hbox)

	for t: Dictionary in TOOLS:
		var tid: String = String(t["id"])
		var btn := Button.new()
		btn.toggle_mode = true
		btn.custom_minimum_size = Vector2(118, 42)
		btn.add_theme_font_size_override("font_size", 11)
		btn.pressed.connect(func() -> void:
			set_active_tool(tid)
			tool_selected.emit(tid)
		)
		_hbox.add_child(btn)
		_btns[tid] = btn

	refresh_labels()
	_update_styles()


func set_active_tool(tool_id: String) -> void:
	_active_tool = tool_id
	_update_styles()


func active_tool() -> String:
	return _active_tool


func update_steward(steward: Dictionary) -> void:
	if steward.is_empty():
		return
	_energy = float(steward.get("energy", _energy))
	_sandbox = bool(steward.get("sandbox", _sandbox))
	refresh_labels()
	_update_styles()


func refresh_labels() -> void:
	for t: Dictionary in TOOLS:
		var tid: String = String(t["id"])
		var btn: Button = _btns.get(tid) as Button
		if btn == null:
			continue
		var cost: int = int(t["cost"])
		var name_str: String = Loc.t("tool_" + tid)
		var cost_str: String = ""
		if cost > 0:
			cost_str = Loc.t("tool_free") if _sandbox else ("%d SE" % cost)
		elif cost < 0:
			cost_str = Loc.t("tool_free") if _sandbox else ("+%d SE" % (-cost))
		else:
			cost_str = Loc.t("tool_select")
		btn.text = "[%s] %s\n%s" % [String(t["key"]), name_str, cost_str]
		btn.tooltip_text = Loc.t("tool_" + tid + "_tt")
		if cost > 0 and not _sandbox:
			btn.disabled = _energy + 1e-6 < float(cost)
		else:
			btn.disabled = false


func _update_styles() -> void:
	for t: Dictionary in TOOLS:
		var tid: String = String(t["id"])
		var btn: Button = _btns.get(tid) as Button
		if btn == null:
			continue
		var is_act: bool = (tid == _active_tool)
		btn.set_pressed_no_signal(is_act)
		var accent: Color = t["color"] as Color
		if is_act:
			ThemeHelper.style_button(btn, Color(accent.r * 0.25, accent.g * 0.25, accent.b * 0.25, 0.95), Color("#f8fafc"))
		else:
			ThemeHelper.style_button(btn, Color(0.08, 0.12, 0.19, 0.90), Color("#cbd5e1"))
