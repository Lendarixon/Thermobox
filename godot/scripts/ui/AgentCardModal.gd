class_name AgentCardModal
extends PanelContainer

signal close_requested
signal social_action_requested(act_name: String, target_id: int)
signal locate_on_map_requested(cx: int, cy: int)

var _lbl_title: Label = Label.new()
var _btn_close: Button = Button.new()
var _lbl_meta: Label = Label.new()
var _lbl_body_hdr: Label = Label.new()
var _lbl_body_mass: Label = Label.new()
var _bars_box: VBoxContainer = VBoxContainer.new()
var _lbl_stats_hdr: Label = Label.new()
var _txt_stats: RichTextLabel = RichTextLabel.new()
var _btn_offer: Button = Button.new()
var _btn_imitate: Button = Button.new()
var _btn_seize: Button = Button.new()
var _btn_map: Button = Button.new()

var _agent_data: Dictionary = {}
var _agent_id: int = -1
var _agent_pos: Vector2i = Vector2i(0, 0)


func _init() -> void:
	visible = false
	set_anchors_preset(Control.PRESET_CENTER)
	custom_minimum_size = Vector2(540, 440)
	offset_left = -270
	offset_top = -220
	offset_right = 270
	offset_bottom = 220
	add_theme_stylebox_override(
		"panel",
		ThemeHelper.make_panel_style(Color(0.05, 0.08, 0.13, 0.96), Color("#63e6be"), 12, 14, 12, 2)
	)

	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 7)
	add_child(v)

	var hdr := HBoxContainer.new()
	v.add_child(hdr)
	_lbl_title.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_lbl_title.add_theme_font_size_override("font_size", 14)
	_lbl_title.add_theme_color_override("font_color", Color("#99f6e4"))
	hdr.add_child(_lbl_title)
	_btn_close.pressed.connect(func() -> void: close_requested.emit())
	hdr.add_child(_btn_close)

	_lbl_meta.add_theme_font_size_override("font_size", 11)
	_lbl_meta.add_theme_color_override("font_color", Color("#e2e8f0"))
	_lbl_meta.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	v.add_child(_lbl_meta)

	_lbl_body_hdr.add_theme_font_size_override("font_size", 11)
	_lbl_body_hdr.add_theme_color_override("font_color", Color("#fde68a"))
	v.add_child(_lbl_body_hdr)

	_lbl_body_mass.add_theme_font_size_override("font_size", 11)
	_lbl_body_mass.add_theme_color_override("font_color", Color("#cbd5e1"))
	v.add_child(_lbl_body_mass)

	_bars_box.add_theme_constant_override("separation", 3)
	v.add_child(_bars_box)

	_lbl_stats_hdr.add_theme_font_size_override("font_size", 11)
	_lbl_stats_hdr.add_theme_color_override("font_color", Color("#7dd3fc"))
	v.add_child(_lbl_stats_hdr)

	_txt_stats.bbcode_enabled = true
	_txt_stats.size_flags_vertical = Control.SIZE_EXPAND_FILL
	v.add_child(_txt_stats)

	var act_row := HBoxContainer.new()
	act_row.add_theme_constant_override("separation", 6)
	v.add_child(act_row)

	ThemeHelper.style_button(_btn_offer, Color("#1b4332"))
	_btn_offer.pressed.connect(func() -> void: social_action_requested.emit("offer", _agent_id))
	act_row.add_child(_btn_offer)

	ThemeHelper.style_button(_btn_imitate, Color("#243b55"))
	_btn_imitate.pressed.connect(func() -> void: social_action_requested.emit("imitate", _agent_id))
	act_row.add_child(_btn_imitate)

	ThemeHelper.style_button(_btn_seize, Color("#7c2d12"))
	_btn_seize.pressed.connect(func() -> void: social_action_requested.emit("seize", _agent_id))
	act_row.add_child(_btn_seize)

	ThemeHelper.style_button(_btn_map, Color("#312e81"))
	_btn_map.pressed.connect(func() -> void: locate_on_map_requested.emit(_agent_pos.x, _agent_pos.y))
	act_row.add_child(_btn_map)

	refresh_labels()


func refresh_labels() -> void:
	_btn_close.text = Loc.t("close")
	_lbl_body_hdr.text = Loc.t("agent_body_hdr")
	_lbl_stats_hdr.text = Loc.t("agent_stats_hdr")
	_btn_offer.text = Loc.t("agent_btn_offer")
	_btn_imitate.text = Loc.t("agent_btn_imitate")
	_btn_seize.text = Loc.t("agent_btn_seize")
	_btn_map.text = Loc.t("agent_btn_map")
	if not _agent_data.is_empty():
		set_agent_data(_agent_data)


func show_loading(aid: int) -> void:
	_agent_id = aid
	_lbl_title.text = Loc.t("agent_title", [aid, 0])
	_lbl_meta.text = Loc.t("agent_loading", [aid])
	_lbl_body_mass.text = ""
	_txt_stats.text = ""
	for c: Node in _bars_box.get_children():
		c.queue_free()
	visible = true


func set_agent_data(data: Dictionary) -> void:
	_agent_data = data
	_agent_id = int(data.get("id", -1))
	var gen: int = int(data.get("generation", 0))
	var parent_id: String = str(data.get("parent", -1))
	var pos: Array = data.get("pos", [0, 0])
	_agent_pos = Vector2i(int(pos[0]) if pos.size() >= 2 else 0, int(pos[1]) if pos.size() >= 2 else 0)
	var si: Dictionary = data.get("si", {})
	var age_t: int = int(si.get("age_ticks", 0))
	var age_d: int = age_t / 24
	var age_h: int = age_t % 24
	var act_name: String = String(data.get("last_action_name", data.get("last_action", "idle")))
	var lim: String = String(si.get("limiting_element", "-"))
	var phi: float = float(si.get("phi", 1.0))

	_lbl_title.text = Loc.t("agent_title", [_agent_id, gen])
	_lbl_meta.text = Loc.t("agent_meta", [
		age_d, age_h, age_t, parent_id, _agent_pos.x, _agent_pos.y, act_name, lim, phi
	])

	var tot_kg: float = float(si.get("elemental_mass_kg", 0.0)) if si.get("elemental_mass_kg", null) != null else 0.0
	var dry_kg: float = float(si.get("dry_mass_kg", 0.0)) if si.get("dry_mass_kg", null) != null else 0.0
	var wat_kg: float = float(si.get("water_mass_kg", 0.0)) if si.get("water_mass_kg", null) != null else 0.0
	_lbl_body_mass.text = Loc.t("agent_body_mass", [tot_kg, dry_kg, wat_kg])

	for c: Node in _bars_box.get_children():
		c.queue_free()
	var ratios: Dictionary = si.get("body_ratios", {})
	for sym: Variant in ratios.keys():
		var rval: float = float(ratios[sym])
		var row := HBoxContainer.new()
		row.add_theme_constant_override("separation", 6)
		_bars_box.add_child(row)
		var sl := Label.new()
		sl.custom_minimum_size = Vector2(54, 0)
		sl.text = "%s %.2f" % [String(sym), rval]
		sl.add_theme_font_size_override("font_size", 10)
		sl.add_theme_color_override("font_color", Color("#fde68a") if String(sym) == lim else Color("#cbd5e1"))
		row.add_child(sl)
		var pb := ProgressBar.new()
		pb.max_value = 2.0
		pb.value = clampf(rval, 0.0, 2.0)
		pb.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		ThemeHelper.style_bar(pb, Color("#f59e0b") if String(sym) == lim else Color("#38bdf8"), 8)
		row.add_child(pb)

	var trpg: Dictionary = data.get("trpg", {})
	var order: Array[String] = ["VIT", "STA", "STR", "END", "DEX", "MET", "INT", "PER", "TRU", "AGG", "FEC", "LON"]
	var parts: Array[String] = []
	for k: String in order:
		if trpg.has(k):
			var entry: Dictionary = trpg[k]
			parts.append("[code]%s: %s[/code]" % [k, String(entry.get("text", "0/128 # 0"))])
	_txt_stats.text = "\n".join(parts)
