class_name ObserverAtlasModal
extends PanelContainer

## Planetary Atlas & Climate Compass [K]:
## Shows Star & Orbit, Solvent Matrix, Life-Basis Element Matrix,
## Live Climate Compass (T_air, precip, cloud, wind direction), and Ledger.

signal close_requested
signal refresh_requested

var _lbl_title: Label = Label.new()
var _btn_close: Button = Button.new()
var _btn_refresh: Button = Button.new()
var _txt: RichTextLabel = RichTextLabel.new()

var _ov: Dictionary = {}
var _st: Dictionary = {}
var _cl: Dictionary = {}


func _init() -> void:
	visible = false
	set_anchors_preset(Control.PRESET_CENTER)
	anchor_left = 0.5
	anchor_top = 0.5
	anchor_right = 0.5
	anchor_bottom = 0.5
	offset_left = -300
	offset_top = -245
	offset_right = 300
	offset_bottom = 245
	custom_minimum_size = Vector2(600, 490)
	add_theme_stylebox_override(
		"panel",
		ThemeHelper.make_panel_style(Color(0.05, 0.08, 0.13, 0.96), Color("#63e6be"), 12, 16, 14)
	)

	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 8)
	add_child(v)

	var hdr := HBoxContainer.new()
	v.add_child(hdr)
	_lbl_title.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_lbl_title.add_theme_font_size_override("font_size", 16)
	_lbl_title.add_theme_color_override("font_color", Color("#99f6e4"))
	hdr.add_child(_lbl_title)

	_btn_refresh.pressed.connect(func() -> void: refresh_requested.emit())
	hdr.add_child(_btn_refresh)

	_btn_close.text = "X"
	_btn_close.pressed.connect(func() -> void:
		close()
		close_requested.emit()
	)
	hdr.add_child(_btn_close)

	var sc := ScrollContainer.new()
	sc.size_flags_vertical = Control.SIZE_EXPAND_FILL
	sc.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	v.add_child(sc)

	_txt.bbcode_enabled = true
	_txt.fit_content = true
	_txt.scroll_active = false
	_txt.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	sc.add_child(_txt)

	refresh_labels()


func set_data(ov: Dictionary, st: Dictionary, climate: Dictionary) -> void:
	_ov = ov
	_st = st
	_cl = climate
	_rebuild()


func toggle() -> bool:
	visible = not visible
	if visible:
		_rebuild()
	return visible


func close() -> void:
	visible = false


func refresh_labels() -> void:
	_lbl_title.text = Loc.t("atlas_title")
	_btn_refresh.text = Loc.t("atlas_refresh")
	if visible:
		_rebuild()


func _cardinal_dir(u: float, v: float) -> String:
	var spd: float = sqrt(u * u + v * v)
	if spd < 1e-4:
		return "CALM"
	var ang: float = rad_to_deg(atan2(u, v))
	var dirs: Array[String] = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]
	var idx: int = int(round(ang / 45.0)) % 8
	if idx < 0:
		idx += 8
	return dirs[idx]


func _grid_stats(grid: Variant) -> Dictionary:
	if not (grid is Array) or (grid as Array).is_empty():
		return {"has": false, "mean": 0.0, "max": 0.0, "min": 0.0}
	var sum: float = 0.0
	var cnt: int = 0
	var mn: float = INF
	var mx: float = -INF
	for row_v: Variant in (grid as Array):
		if not (row_v is Array):
			continue
		for val_v: Variant in (row_v as Array):
			var x: float = float(val_v)
			sum += x
			cnt += 1
			if x < mn:
				mn = x
			if x > mx:
				mx = x
	if cnt == 0:
		return {"has": false, "mean": 0.0, "max": 0.0, "min": 0.0}
	return {"has": true, "mean": sum / float(cnt), "min": mn, "max": mx}


func _rebuild() -> void:
	var lines: Array[String] = []
	var pl: Dictionary = _ov.get("planet", {}) as Dictionary
	var star: Dictionary = pl.get("star", {}) as Dictionary
	var params: Dictionary = pl.get("params", {}) as Dictionary

	# 1. Star & Orbit
	lines.append("[b][color=#7dd3fc]%s[/color][/b]" % Loc.t("atlas_sec_orbit"))
	var t_eff: float = float(star.get("T_eff_K", params.get("star_T_eff_K", 5772.0)))
	var orbit_au: float = float(star.get("orbit_m", params.get("orbit_m", 1.496e11))) / 1.495978707e11
	var day_h: float = float(params.get("day_length_h", 24.0))
	var year_d: float = float(params.get("year_length_days", 365.24))
	var tilt: float = float(params.get("tilt_deg", 23.44))
	var grav: float = float(params.get("gravity_m_s2", 9.81))
	var gh: float = float(params.get("greenhouse_K", 0.0))
	var mean_t: float = float(pl.get("mean_T_K", 285.0))
	lines.append("[color=#e2e8f0]Star: %.0f K | Orbit: %.2f AU | Tilt: %.1f° | Gravity: %.2f m/s²[/color]" % [t_eff, orbit_au, tilt, grav])
	lines.append("[color=#e2e8f0]Day: %.1f h | Year: %.0f d | Mean T: %.1f K | Greenhouse: +%.1f K[/color]" % [day_h, year_d, mean_t, gh])
	lines.append("")

	# 2. Solvent & Life Matrix
	lines.append("[b][color=#63e6be]%s[/color][/b]" % Loc.t("atlas_sec_matrix"))
	var solv_outer: Dictionary = pl.get("solvent", {}) as Dictionary
	var solv_inner: Dictionary = solv_outer.get("solvent", solv_outer) as Dictionary
	var solv_f: String = String(solv_inner.get("formula", solv_inner.get("name", "H2O")))
	var liq_pct: float = float(solv_outer.get("liquid_area", 0.0)) * 100.0
	var cand_parts: Array[String] = []
	for c_v: Variant in (solv_outer.get("candidates", []) as Array):
		if c_v is Dictionary:
			var cd: Dictionary = c_v as Dictionary
			cand_parts.append("%s %.0f%%" % [String(cd.get("name", "?")), float(cd.get("liquid_area", 0.0)) * 100.0])
	lines.append("[color=#a7f3d0]Solvent: %s (%.1f%% liquid) — [%s][/color]" % [solv_f, liq_pct, ", ".join(cand_parts)])

	var life: Dictionary = pl.get("life", {}) as Dictionary
	var life_el: String = String(life.get("element", "C"))
	var scores: Dictionary = life.get("scores", {}) as Dictionary
	var el_parts: Array[String] = []
	for k: Variant in scores.keys():
		var sc_v: float = float(scores[k])
		if sc_v > 0.0:
			el_parts.append("%s: %.1f" % [String(k), sc_v])
	lines.append("[color=#fde68a]Life Basis: %s — Scores: [%s][/color]" % [life_el, ", ".join(el_parts)])
	lines.append("")

	# 3. Live Climate Compass
	lines.append("[b][color=#fbbf24]%s[/color][/b]" % Loc.t("atlas_sec_climate"))
	if bool(_cl.get("enabled", false)):
		var t_air: Dictionary = _grid_stats(_cl.get("T_air_K", null))
		var prc: Dictionary = _grid_stats(_cl.get("precip_mm", null))
		var cld: Dictionary = _grid_stats(_cl.get("q_cloud", null))
		var uw: Dictionary = _grid_stats(_cl.get("u_wind", null))
		var vw: Dictionary = _grid_stats(_cl.get("v_wind", null))
		var u_m: float = float(uw["mean"])
		var v_m: float = float(vw["mean"])
		var w_spd: float = sqrt(u_m * u_m + v_m * v_m)
		var w_dir: String = _cardinal_dir(u_m, v_m)
		lines.append("[color=#e2e8f0]Air T: %.1f..%.1f K (mean %.1f K) | Precip max: %.2f mm[/color]" % [
			float(t_air["min"]), float(t_air["max"]), float(t_air["mean"]), float(prc["max"])
		])
		lines.append("[color=#e2e8f0]Cloud LWP: %.3f | Wind Compass: %s (%.2f m/s)[/color]" % [
			float(cld["mean"]), w_dir, w_spd
		])
	else:
		lines.append("[color=#94a3b8]%s[/color]" % Loc.t("atlas_climate_off"))
	lines.append("")

	# 4. Conservation Ledger
	lines.append("[b][color=#93c5fd]%s[/color][/b]" % Loc.t("atlas_sec_ledger"))
	var led: Dictionary = _st.get("ledger", {}) as Dictionary
	if not led.is_empty():
		lines.append("[color=#cbd5e1]Mass drift: %.2e | Max elem err: %.2e | Energy err: %.2e[/color]" % [
			float(led.get("mass_drift", 0.0)),
			float(led.get("max_elem_rel_err", 0.0)),
			float(led.get("energy_balance_err", 0.0)),
		])

	_txt.text = "\n".join(lines)
