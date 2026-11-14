class_name ObserverErrorOverlay
extends PanelContainer

## "The simulator did not answer" screen for the Observer client (W24).
##
## Before this, a server that failed to start left the client on a black
## viewport with a `push_warning` nobody sees. This overlay states what failed,
## where the client expected the server to be, where to look for the log, and
## what to try next — and it stays until the bridge connects.
##
## It is a pure view: `show_failure()` takes the strings the scene measured
## (paths, port, error text). Nothing here probes the system or guesses a cause.

signal retry_requested
signal quit_requested

var _lbl_title: Label = Label.new()
var _lbl_body: RichTextLabel = RichTextLabel.new()
var _btn_retry: Button = Button.new()
var _btn_quit: Button = Button.new()

var _error: String = ""
var _server_path: String = ""
var _python_path: String = ""
var _port: int = 0
var _log_path: String = ""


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
	card.custom_minimum_size = Vector2(620, 0)
	card.add_theme_stylebox_override(
		"panel",
		ThemeHelper.make_panel_style(Color(0.07, 0.09, 0.13, 0.98), Color("#f87171"), 12, 18, 16, 2)
	)
	center.add_child(card)

	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 10)
	card.add_child(v)

	_lbl_title.add_theme_font_size_override("font_size", 17)
	_lbl_title.add_theme_color_override("font_color", Color("#fca5a5"))
	_lbl_title.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	v.add_child(_lbl_title)

	_lbl_body.bbcode_enabled = true
	_lbl_body.fit_content = true
	_lbl_body.scroll_active = false
	_lbl_body.add_theme_font_size_override("normal_font_size", 12)
	_lbl_body.custom_minimum_size = Vector2(580, 0)
	v.add_child(_lbl_body)

	var row := HBoxContainer.new()
	row.add_theme_constant_override("separation", 8)
	v.add_child(row)

	_btn_retry.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	ThemeHelper.style_button(_btn_retry, Color("#1b4332"))
	_btn_retry.pressed.connect(func() -> void: retry_requested.emit())
	row.add_child(_btn_retry)

	_btn_quit.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	ThemeHelper.style_button(_btn_quit, Color("#334155"))
	_btn_quit.pressed.connect(func() -> void: quit_requested.emit())
	row.add_child(_btn_quit)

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
	refresh_labels()


func hide_overlay() -> void:
	visible = false


func is_shown() -> bool:
	return visible


func error_text() -> String:
	return _error


func log_path() -> String:
	return _log_path


func refresh_labels() -> void:
	_lbl_title.text = Loc.t("obs_err_title")
	_btn_retry.text = Loc.t("obs_err_retry")
	_btn_quit.text = Loc.t("obs_err_quit")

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
