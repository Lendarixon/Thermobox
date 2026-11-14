class_name ObserverAgentCard
extends PanelContainer

## Body card for one organism in the Observer client.
##
## Two payloads feed it:
##  1. `summary` — one entry of `agents_all` (id, gen, parents, mass_kg,
##     energy_frac, limiting, act, target_cx/cy, shape).
##  2. `details` — the `agent` RPC (`derive_agent_stats`): si (phi, limiting
##     element, elemental/dry/water kg, body_ratios, energy kJ, BMR, walk cost,
##     age_ticks), trpg (x/128 # y entries with raw values).
##
## Every line is a bridge field or an exact ratio of two bridge fields
## (see ObserverFormat). When a field is missing the card says "no data"
## instead of guessing.
##
## SIGNALS the scene must wire (ObserverHUD forwards them):
##   follow_requested(agent_id), focus_agent_requested(agent_id),
##   close_requested

signal follow_requested(agent_id: int)
signal focus_agent_requested(agent_id: int)
signal close_requested

var _lbl_title: Label = Label.new()
var _btn_close: Button = Button.new()
var _txt: RichTextLabel = RichTextLabel.new()
var _btn_follow: Button = Button.new()

var _agent_id: int = -1
var _summary: Dictionary = {}
var _details: Dictionary = {}
var _children: Array[int] = []
var _following: bool = false


func _init() -> void:
	visible = false
	set_anchors_preset(Control.PRESET_TOP_RIGHT)
	grow_horizontal = Control.GROW_DIRECTION_BEGIN
	offset_left = -350
	offset_top = 56
	offset_right = -10
	offset_bottom = 470
	custom_minimum_size = Vector2(340, 0)
	add_theme_stylebox_override(
		"panel",
		ThemeHelper.make_panel_style(Color(0.05, 0.08, 0.13, 0.94), Color("#63e6be"), 10, 12, 10)
	)

	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 6)
	add_child(v)

	var hdr := HBoxContainer.new()
	v.add_child(hdr)
	_lbl_title.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_lbl_title.add_theme_font_size_override("font_size", 14)
	_lbl_title.add_theme_color_override("font_color", Color("#99f6e4"))
	hdr.add_child(_lbl_title)
	_btn_close.pressed.connect(func() -> void:
		visible = false
		close_requested.emit()
	)
	hdr.add_child(_btn_close)

	_txt.bbcode_enabled = true
	_txt.scroll_active = true
	_txt.size_flags_vertical = Control.SIZE_EXPAND_FILL
	_txt.meta_clicked.connect(_on_meta_clicked)
	v.add_child(_txt)

	_btn_follow.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	ThemeHelper.style_button(_btn_follow, Color("#1b4332"))
	_btn_follow.pressed.connect(func() -> void:
		if _agent_id >= 0:
			follow_requested.emit(_agent_id)
	)
	v.add_child(_btn_follow)

	refresh_labels()


func show_loading(summary: Dictionary) -> void:
	_summary = summary
	_details = {}
	_children = []
	_agent_id = int(summary.get("id", -1))
	visible = true
	refresh_labels()
	_txt.text = Loc.t("obs_agent_loading", [_agent_id])


func set_details(details: Dictionary) -> void:
	_details = details
	if details.has("id"):
		_agent_id = int(details.get("id", _agent_id))
	visible = true
	refresh_labels()
	_rebuild()


## Children are not part of any single-agent RPC; the scene supplies them from
## the `agents_all` parents field (id -> parents).
func set_children(ids: Array) -> void:
	_children.clear()
	for v: Variant in ids:
		_children.append(int(v))
	_rebuild()


func set_following(agent_id: int) -> void:
	_following = agent_id >= 0 and agent_id == _agent_id
	refresh_labels()


func agent_id() -> int:
	return _agent_id


func hide_card() -> void:
	visible = false
	_agent_id = -1


func refresh_labels() -> void:
	var gen: int = int(_details.get("generation", _summary.get("gen", 0)))
	var label: String = String(_details.get("label", _summary.get("label", "")))
	if label.is_empty():
		_lbl_title.text = Loc.t("agent_title", [_agent_id, gen])
	else:
		_lbl_title.text = Loc.t("agent_title_named", [label, _agent_id, gen])
	_btn_close.text = "X"
	_btn_follow.text = Loc.t("obs_agent_following") if _following else Loc.t("obs_agent_follow")
	if _details.is_empty():
		return
	_rebuild()


func _rebuild() -> void:
	if _details.is_empty():
		return
	var si: Dictionary = _details.get("si", {}) as Dictionary
	var lines: Array[String] = []

	# W24: the decision is what a new player opens the card for, so it goes
	# first — above the identity, body ratios and TRPG list that need scrolling.
	# Bracket colour tags only: the RichTextLabel's theme font size is small, and
	# `[i]`/`[b]` are not used anywhere else in this card.
	var decision: Dictionary = _details.get("decision", {}) as Dictionary
	var dec_block: String = ObserverDecision.to_bbcode(decision)
	if not dec_block.is_empty():
		lines.append(dec_block)
		lines.append("")

	# --- identity -----------------------------------------------------------
	var age_ticks: int = int(si.get("age_ticks", 0))
	var tpd: int = maxi(1, int(si.get("ticks_per_day", 24)))
	lines.append("[color=#e2e8f0]%s[/color]" % Loc.t("obs_agent_age", [age_ticks, float(age_ticks) / float(tpd)]))
	lines.append("[color=#e2e8f0]%s[/color]" % Loc.t("obs_agent_gen", [int(_details.get("generation", 0))]))

	var parents: Array = _summary.get("parents", []) as Array
	if parents.is_empty():
		parents = [int(_details.get("parent", -1))] if int(_details.get("parent", -1)) >= 0 else []
	lines.append(_link_line("obs_agent_parents", parents))
	lines.append(_link_line("obs_agent_children", _children))

	# --- body ---------------------------------------------------------------
	var tot: Variant = si.get("elemental_mass_kg", null)
	if tot != null:
		lines.append("")
		lines.append("[color=#fde68a]%s[/color]" % Loc.t("obs_agent_body", [
			ObserverFormat.num_unit(float(tot), "kg"),
			ObserverFormat.num_unit(float(si.get("dry_mass_kg", 0.0)), "kg"),
			ObserverFormat.num_unit(float(si.get("water_mass_kg", 0.0)), "kg"),
		]))
		var rows: Array[Dictionary] = ObserverFormat.body_rows(_details)
		var lim: String = String(si.get("limiting_element", ""))
		for r: Dictionary in rows:
			var sym: String = String(r["sym"])
			var ratio: float = float(r["ratio"])
			var col: String = "#f59e0b" if sym == lim else "#94a3b8"
			var mark: String = " ◀" if sym == lim else ""
			lines.append("[color=%s]  %s body/birth = %s%s[/color]" % [col, sym, ObserverFormat.num(ratio), mark])
	else:
		lines.append("[color=#94a3b8]%s[/color]" % Loc.t("obs_agent_body_nomass"))

	lines.append("[color=#fca5a5]%s[/color]" % Loc.t("obs_agent_limiting", [
		String(si.get("limiting_element", Loc.t("obs_agent_nodata"))), float(si.get("phi", 1.0))
	]))
	var hrs: Variant = ObserverFormat.reserve_hours(si)
	if hrs != null:
		lines.append("[color=#86efac]%s[/color]" % Loc.t("obs_agent_reserve", [float(hrs)]))

	# --- action + why -------------------------------------------------------
	lines.append("")
	var act: String = String(_summary.get("act", _details.get("last_action_name", "idle")))
	lines.append("[color=#7dd3fc]%s[/color]" % Loc.t("obs_agent_action", [act]))
	if _summary.has("target_cx") and _summary.has("target_cy"):
		lines.append("[color=#7dd3fc]%s[/color]" % Loc.t("obs_agent_target", [
			int(_summary.get("target_cx", 0)), int(_summary.get("target_cy", 0))
		]))

	# Falls back to the old one-line "why" when the server sends no trace
	# (older build, or the agent has not chosen yet).
	if dec_block.is_empty():
		var why: Array[String] = []
		var shape: Dictionary = _summary.get("shape", {}) as Dictionary
		if shape.has("height_m"):
			why.append(Loc.t("obs_agent_why_shape", [
				ObserverFormat.num(float(shape.get("height_m", 0.0))),
				ObserverFormat.num(float(shape.get("width_m", 0.0))),
				int(shape.get("n_supports", 0)),
			]))
		var e_txt: String = Loc.t("obs_agent_nodata")
		if si.get("energy_kJ", null) != null:
			e_txt = ObserverFormat.num_unit(float(si.get("energy_kJ", 0.0)), "kJ")
		why.append(Loc.t("obs_agent_why_act", [
			float(si.get("phi", 1.0)), String(si.get("limiting_element", "?")), e_txt
		]))
		for w: String in why:
			lines.append("[color=#94a3b8][i]%s[/i][/color]" % w)

	# --- reverse-TRPG readout with causal tooltips --------------------------
	lines.append("")
	lines.append("[color=#7dd3fc]%s[/color]" % Loc.t("obs_agent_stats"))
	var trpg: Dictionary = _details.get("trpg", {}) as Dictionary
	var tips: Dictionary = ObserverFormat.trpg_tooltips(_details)
	var row: Array[String] = []
	for abbr: String in ObserverFormat.TRPG_ORDER:
		if not trpg.has(abbr):
			continue
		var entry: Dictionary = trpg[abbr] as Dictionary
		var tip: String = String(tips.get(abbr, ""))
		var cell: String = "[url=%s]%s %s[/url]" % [abbr, abbr, String(entry.get("text", "—"))]
		if tip.is_empty():
			cell = "[color=#64748b]%s[/color]" % cell
		row.append(cell)
		# Two stats per line keeps the card narrow.
		if row.size() == 2:
			lines.append("  ".join(row))
			row.clear()
	if not row.is_empty():
		lines.append("  ".join(row))

	_txt.text = "\n".join(lines)


func _link_line(key: String, ids: Array) -> String:
	if ids.is_empty():
		return "[color=#e2e8f0]%s[/color]" % Loc.t(key, [Loc.t("obs_agent_none")])
	var parts: Array[String] = []
	for v: Variant in ids:
		parts.append("[url=agent:%d]#%d[/url]" % [int(v), int(v)])
	return "[color=#e2e8f0]%s[/color]" % Loc.t(key, [", ".join(parts)])


func _on_meta_clicked(meta: Variant) -> void:
	var s: String = String(meta)
	if s.begins_with("agent:"):
		focus_agent_requested.emit(int(s.substr(6)))
	elif s in ObserverFormat.TRPG_ORDER:
		# Tooltip text is already on the stat; clicking re-opens it as a hint
		# line is not needed — keep the click inert for stats.
		pass
