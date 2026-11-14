class_name ObserverDawnOverlay
extends Control

## Fullscreen overlay shown while a newly created world fast-forwards from
## midnight (tick 0) to local sunrise (`sun_dir.y > 0`).
##
## If a full planetary day elapses without sunrise (e.g. tidal lock / polar
## night), the backdrop opens immediately and a non-blocking notice informs
## the user that this side faces away from the star.

var _bg: ColorRect = ColorRect.new()
var _card: PanelContainer = PanelContainer.new()
var _lbl_status: Label = Label.new()
var _progress: ProgressBar = ProgressBar.new()
var _hide_timer: Timer = Timer.new()


func _init() -> void:
	visible = false
	z_index = 90
	set_anchors_preset(Control.PRESET_FULL_RECT)
	mouse_filter = Control.MOUSE_FILTER_STOP

	_bg.color = Color(0.02, 0.03, 0.06, 0.96)
	_bg.set_anchors_preset(Control.PRESET_FULL_RECT)
	_bg.mouse_filter = Control.MOUSE_FILTER_STOP
	add_child(_bg)

	var center := CenterContainer.new()
	center.set_anchors_preset(Control.PRESET_FULL_RECT)
	center.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(center)

	_card.custom_minimum_size = Vector2(440, 0)
	_card.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_card.add_theme_stylebox_override(
		"panel",
		ThemeHelper.make_panel_style(Color(0.06, 0.09, 0.14, 0.96), Color("#4a6fa5"), 12, 24, 18, 1)
	)
	center.add_child(_card)

	var vbox := VBoxContainer.new()
	vbox.add_theme_constant_override("separation", 12)
	vbox.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_card.add_child(vbox)

	_lbl_status.add_theme_font_size_override("font_size", 15)
	_lbl_status.add_theme_color_override("font_color", Color("#e2e8f0"))
	_lbl_status.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_lbl_status.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	vbox.add_child(_lbl_status)

	_progress.custom_minimum_size = Vector2(360, 6)
	_progress.min_value = 0.0
	_progress.max_value = 24.0
	_progress.value = 0.0
	_progress.show_percentage = false
	_progress.mouse_filter = Control.MOUSE_FILTER_IGNORE
	vbox.add_child(_progress)

	_hide_timer.one_shot = true
	_hide_timer.timeout.connect(hide_overlay)
	add_child(_hide_timer)


func show_seeking(status_data: Dictionary, elapsed_ticks: int, max_ticks: int) -> void:
	_hide_timer.stop()
	visible = true
	_bg.visible = true
	_progress.visible = true
	mouse_filter = Control.MOUSE_FILTER_STOP
	update_progress(status_data, elapsed_ticks, max_ticks)


func update_progress(status_data: Dictionary, elapsed_ticks: int, max_ticks: int) -> void:
	var eta_h: int = estimate_sunrise_hours(status_data)
	if eta_h > 0:
		_lbl_status.text = Loc.t("dawn_turning_eta", [eta_h])
	else:
		_lbl_status.text = Loc.t("dawn_turning_elapsed", [elapsed_ticks])
	var cap: float = float(maxi(1, max_ticks))
	_progress.max_value = cap
	_progress.value = clampf(float(elapsed_ticks), 0.0, cap)


func show_eternal_night(auto_hide_s: float = 4.0) -> void:
	_hide_timer.stop()
	visible = true
	_bg.visible = false
	_progress.visible = false
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	_lbl_status.text = Loc.t("dawn_eternal_night")
	if auto_hide_s > 0.0:
		_hide_timer.start(auto_hide_s)


func hide_overlay() -> void:
	_hide_timer.stop()
	visible = false


## Estimate remaining hours until sunrise from `status.sun_dir` and day length
## in `status`, or -1 when `status` does not expose day length.
static func estimate_sunrise_hours(status_data: Dictionary) -> int:
	var day_len_h: float = _extract_day_length_h(status_data)
	if day_len_h <= 0.0:
		return -1
	var sd_raw: Variant = status_data.get("sun_dir", null)
	if not (sd_raw is Array) or (sd_raw as Array).size() < 2:
		return -1
	var sda: Array = sd_raw as Array
	var sx: float = float(sda[0])
	var sy: float = float(sda[1])
	if absf(sx) < 1e-6 and absf(sy) < 1e-6:
		return -1
	if sy > 0.0:
		return 0
	var omega: float = atan2(-sx, sy)
	var sunrise_omega: float = -PI * 0.5
	var rem_rad: float = sunrise_omega - omega if omega <= sunrise_omega else (sunrise_omega + TAU) - omega
	var frac: float = clampf(rem_rad / TAU, 0.0, 1.0)
	return maxi(1, int(round(frac * day_len_h)))


static func _extract_day_length_h(status_data: Dictionary) -> float:
	if status_data.has("day_length_h"):
		return float(status_data.get("day_length_h", 0.0))
	if status_data.has("planet") and status_data["planet"] is Dictionary:
		var pl: Dictionary = status_data["planet"] as Dictionary
		if pl.has("params") and pl["params"] is Dictionary:
			var params: Dictionary = pl["params"] as Dictionary
			if params.has("day_length_h"):
				return float(params.get("day_length_h", 0.0))
	if status_data.has("ticks_per_day"):
		return float(status_data.get("ticks_per_day", 0.0))
	return 0.0
