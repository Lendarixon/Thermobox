class_name ObserverErrorOverlay
extends PanelContainer

## Friendly "Simulation server did not start" screen for the Observer client (W24 / W28).
##
## Shows a clean title, one-line reason, Retry (with up to 3 automatic retries
## with a pause) and Quit buttons. Technical details (server script, python
## path, port, command, log path) and "Open log folder" live under a
## collapsible "Details" section.
##
## Pure view: `show_failure()` takes the strings the scene measured. Nothing
## here probes the system or guesses a cause.

signal retry_requested
signal quit_requested

const MAX_AUTO_RETRIES: int = 3
const AUTO_RETRY_DELAY_S: float = 2.0

var _lbl_title: Label = Label.new()
var _lbl_reason: Label = Label.new()
var _lbl_retry_status: Label = Label.new()
var _btn_retry: Button = Button.new()
var _btn_quit: Button = Button.new()
var _btn_details: Button = Button.new()
var _details_box: VBoxContainer = VBoxContainer.new()
var _lbl_body: RichTextLabel = RichTextLabel.new()
var _btn_open_log: Button = Button.new()
var _retry_timer: Timer = Timer.new()

var _error: String = ""
var _server_path: String = ""
var _python_path: String = ""
var _port: int = 0
var _log_path: String = ""
var _auto_retry_count: int = 0


func _init() -> void:
	visible = false
	set_anchors_preset(Control.PRESET_FULL_RECT)
	mouse_filter = Control.MOUSE_FILTER_STOP
	var bg := ColorRect.new()
	bg.color = Color(0.02, 0.03, 0.05, 0.985)
	bg.set_anchors_preset(Control.PRESET_FULL_RECT)
	bg.mouse_filter = Control.MOUSE_FILTER_STOP
	add_child(bg)
	move_child(bg, 0)

	var center := CenterContainer.new()
	center.set_anchors_preset(Control.PRESET_FULL_RECT)
	add_child(center)

	var card := PanelContainer.new()
	card.custom_minimum_size = Vector2(540, 0)
	card.add_theme_stylebox_override(
		"panel",
		ThemeHelper.make_panel_style(Color(0.07, 0.09, 0.13, 0.98), Color("#f87171"), 12, 20, 18, 2)
	)
	center.add_child(card)

	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 10)
	card.add_child(v)

	_lbl_title.add_theme_font_size_override("font_size", 18)
	_lbl_title.add_theme_color_override("font_color", Color("#fca5a5"))
	_lbl_title.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	v.add_child(_lbl_title)

	_lbl_reason.add_theme_font_size_override("font_size", 13)
	_lbl_reason.add_theme_color_override("font_color", Color("#e2e8f0"))
	_lbl_reason.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	v.add_child(_lbl_reason)

	_lbl_retry_status.add_theme_font_size_override("font_size", 11)
	_lbl_retry_status.add_theme_color_override("font_color", Color("#94a3b8"))
	_lbl_retry_status.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	v.add_child(_lbl_retry_status)

	var row := HBoxContainer.new()
	row.add_theme_constant_override("separation", 8)
	v.add_child(row)

	_btn_retry.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	ThemeHelper.style_button(_btn_retry, Color("#1b4332"))
	_btn_retry.pressed.connect(func() -> void:
		_retry_timer.stop()
		retry_requested.emit()
	)
	row.add_child(_btn_retry)

	_btn_details.toggle_mode = true
	_btn_details.button_pressed = false
	ThemeHelper.style_button(_btn_details, Color("#1e293b"))
	_btn_details.toggled.connect(func(on: bool) -> void:
		_details_box.visible = on
	)
	row.add_child(_btn_details)

	_btn_quit.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	ThemeHelper.style_button(_btn_quit, Color("#334155"))
	_btn_quit.pressed.connect(func() -> void:
		_retry_timer.stop()
		quit_requested.emit()
	)
	row.add_child(_btn_quit)

	_details_box.visible = false
	_details_box.add_theme_constant_override("separation", 8)
	v.add_child(_details_box)

	_lbl_body.bbcode_enabled = true
	_lbl_body.fit_content = true
	_lbl_body.scroll_active = false
	_lbl_body.add_theme_font_size_override("normal_font_size", 11)
	_lbl_body.custom_minimum_size = Vector2(500, 0)
	_details_box.add_child(_lbl_body)

	ThemeHelper.style_button(_btn_open_log, Color("#1e3a5f"))
	_btn_open_log.pressed.connect(_on_open_log_folder)
	_details_box.add_child(_btn_open_log)

	_retry_timer.one_shot = true
	_retry_timer.wait_time = AUTO_RETRY_DELAY_S
	_retry_timer.timeout.connect(_on_auto_retry_timeout)
	add_child(_retry_timer)

	refresh_labels()


## `info` keys: error (String), server (String, path), python (String, path),
## port (int), log (String, path). Missing keys are simply not printed.
func show_failure(info: Dictionary) -> void:
	_error = String(info.get("error", ""))
	_server_path = String(info.get("server", ""))
	_python_path = String(info.get("python", ""))
	_port = int(info.get("port", 0))
	_log_path = String(info.get("log", ""))
	visible = true
	if _auto_retry_count < MAX_AUTO_RETRIES:
		_auto_retry_count += 1
		_retry_timer.start(AUTO_RETRY_DELAY_S)
	refresh_labels()


func hide_overlay() -> void:
	_retry_timer.stop()
	_auto_retry_count = 0
	visible = false


func is_shown() -> bool:
	return visible


func error_text() -> String:
	return _error


func log_path() -> String:
	return _log_path


func auto_retry_count() -> int:
	return _auto_retry_count


func _on_auto_retry_timeout() -> void:
	if visible:
		retry_requested.emit()


func _resolved_log_folder() -> String:
	if not _log_path.is_empty():
		return _log_path.get_base_dir()
	var gc: Node = get_node_or_null("/root/GameConfig")
	if gc != null and gc.has_method("server_log_path"):
		var p: String = String(gc.call("server_log_path"))
		if not p.is_empty():
			return p.get_base_dir()
	return ProjectSettings.globalize_path("user://logs")


func _on_open_log_folder() -> void:
	var folder: String = _resolved_log_folder()
	if not folder.is_empty():
		OS.shell_open(folder)


func _one_line_reason() -> String:
	var s: String = _error.strip_edges()
	if s.is_empty():
		return Loc.t("obs_err_reason_fallback")
	var nl: int = s.find("\n")
	if nl >= 0:
		s = s.substr(0, nl).strip_edges()
	return s


func refresh_labels() -> void:
	_lbl_title.text = Loc.t("obs_err_title")
	_lbl_reason.text = _one_line_reason()
	if not _retry_timer.is_stopped():
		_lbl_retry_status.text = Loc.t("obs_err_retrying", [_auto_retry_count])
		_lbl_retry_status.visible = true
	elif _auto_retry_count >= MAX_AUTO_RETRIES:
		_lbl_retry_status.text = Loc.t("obs_err_retries_done")
		_lbl_retry_status.visible = true
	else:
		_lbl_retry_status.visible = false

	_btn_retry.text = Loc.t("obs_err_retry")
	_btn_quit.text = Loc.t("obs_err_quit")
	_btn_details.text = Loc.t("obs_err_details")
	_btn_open_log.text = Loc.t("obs_err_open_log")

	var lines: Array[String] = []
	lines.append("[color=#e2e8f0]%s[/color]" % Loc.t("obs_err_what"))
	if not _error.is_empty():
		lines.append("[color=#fca5a5]  %s[/color]" % _bb(_error))
	if not _server_path.is_empty():
		lines.append("[color=#94a3b8]%s[/color]" % _bb(Loc.t("obs_err_server", [_server_path])))
	if not _python_path.is_empty():
		lines.append("[color=#94a3b8]%s[/color]" % _bb(Loc.t("obs_err_python", [_python_path])))
	if _port > 0:
		lines.append("[color=#94a3b8]%s[/color]" % _bb(Loc.t("obs_err_port", [_port])))
	if not _python_path.is_empty() and not _server_path.is_empty():
		var cmd: String = "\"%s\" \"%s\"" % [_python_path, _server_path]
		if _port > 0:
			cmd += " --port %d" % _port
		lines.append("[color=#94a3b8]%s[/color]" % _bb(Loc.t("obs_err_cmd", [cmd])))
	lines.append("")
	lines.append("[color=#e2e8f0]%s[/color]" % Loc.t("obs_err_log_hdr"))
	if not _log_path.is_empty():
		lines.append("[color=#fde68a]  %s[/color]" % _bb(_log_path))
	else:
		lines.append("[color=#94a3b8]  %s[/color]" % _bb(Loc.t("obs_err_log_unknown")))
	lines.append("")
	lines.append("[color=#94a3b8]%s[/color]" % Loc.t("obs_err_try"))
	_lbl_body.text = "\n".join(lines)


## RichTextLabel treats `[` as a tag opener; file paths and Python tracebacks
## contain it, so escape it before the text reaches the label.
func _bb(s: String) -> String:
	return s.replace("[", "[lb]")
