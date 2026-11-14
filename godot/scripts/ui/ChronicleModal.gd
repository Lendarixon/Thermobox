class_name ChronicleModal
extends PanelContainer

signal close_requested

var _lbl_title: Label = Label.new()
var _btn_close: Button = Button.new()
var _txt: RichTextLabel = RichTextLabel.new()
var _filter_btns: Dictionary = {}
var _active_filter: String = "all"
var _last_player_data: Dictionary = {}


func _init() -> void:
	visible = false
	set_anchors_preset(Control.PRESET_CENTER)
	custom_minimum_size = Vector2(620, 420)
	offset_left = -310
	offset_top = -210
	offset_right = 310
	offset_bottom = 210
	add_theme_stylebox_override(
		"panel",
		ThemeHelper.make_panel_style(Color(0.05, 0.08, 0.13, 0.96), Color("#a78bfa"), 12, 14, 12, 2)
	)

	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 8)
	add_child(v)

	var hdr := HBoxContainer.new()
	v.add_child(hdr)
	_lbl_title.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_lbl_title.add_theme_font_size_override("font_size", 14)
	_lbl_title.add_theme_color_override("font_color", Color("#d0bfff"))
	hdr.add_child(_lbl_title)
	_btn_close.pressed.connect(func() -> void: close_requested.emit())
	hdr.add_child(_btn_close)

	var frow := HBoxContainer.new()
	frow.add_theme_constant_override("separation", 4)
	v.add_child(frow)
	for pair: Array in [
		["all", "chron_filter_all"],
		["birth", "chron_filter_births"],
		["death", "chron_filter_deaths"],
		["body_trade", "chron_filter_trades"],
		["notes", "chron_filter_notes"],
	]:
		var fid: String = String(pair[0])
		var fkey: String = String(pair[1])
		var b := Button.new()
		b.add_theme_font_size_override("font_size", 10)
		b.pressed.connect(func() -> void:
			_active_filter = fid
			update_content(_last_player_data)
		)
		frow.add_child(b)
		_filter_btns[fid] = {"btn": b, "key": fkey}

	_txt.bbcode_enabled = true
	_txt.size_flags_vertical = Control.SIZE_EXPAND_FILL
	_txt.scroll_following = true
	v.add_child(_txt)

	refresh_labels()


func refresh_labels() -> void:
	_lbl_title.text = Loc.t("chron_title")
	_btn_close.text = "%s [L]" % Loc.t("close")
	for fid: String in _filter_btns.keys():
		var info: Dictionary = _filter_btns[fid]
		var b: Button = info["btn"]
		b.text = Loc.t(String(info["key"]))
		ThemeHelper.style_button(b, Color("#4c285e") if _active_filter == fid else Color("#1a2b40"))


func update_content(player_data: Dictionary) -> void:
	_last_player_data = player_data
	refresh_labels()

	var notes: Array = player_data.get("notes", [])
	var miles: Array = player_data.get("milestones", [])
	var lines: Array[String] = []

	if _active_filter == "all" or _active_filter == "notes":
		for n_raw: Variant in notes:
			lines.append("[color=#cbd5e1]• %s[/color]" % String(n_raw))

	if _active_filter != "notes":
		for m_raw: Variant in miles:
			if not (m_raw is Dictionary):
				continue
			var md: Dictionary = m_raw as Dictionary
			var typ: String = String(md.get("type", "event"))
			if _active_filter != "all" and typ != _active_filter:
				continue
			var t_val: int = int(md.get("tick", 0))
			var day: int = (t_val / 24) + 1
			var hour: int = t_val % 24
			var ag: int = int(md.get("agent", -1))
			var detail: Variant = md.get("detail", {})
			var dd: Dictionary = detail if detail is Dictionary else {}
			var col: String = "#93c5fd"
			var extra: String = ""
			if typ == "birth":
				col = "#86efac"
				extra = "Gen %d" % int(dd.get("generation", 1))
			elif typ == "death":
				col = "#fca5a5"
				extra = String(dd.get("cause", "starve"))
			elif typ == "body_trade":
				col = "#fde68a"
				extra = "↔ #%s" % str(dd.get("partner", dd.get("other", "?")))
			elif typ == "player_succession":
				col = "#d8b4fe"
			var ts: String = "D%d %02d:00 (t=%d)" % [day, hour, t_val]
			lines.append("[color=%s][%s] [%s] #%d %s[/color]" % [col, ts, typ, ag, extra])

	if lines.is_empty():
		_txt.text = Loc.t("chron_empty")
	else:
		_txt.text = "\n".join(lines)
