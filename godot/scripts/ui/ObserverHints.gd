class_name ObserverHints
extends PanelContainer

## Contextual first-run hints for the Observer client (W24).
##
## One hint at a time, bottom-left, never modal, never blocking input. A hint is
## raised by the HUD only when the situation that makes it true happens
## (`trigger()` is called from the HUD's own state transitions), and each key is
## shown at most once per world. Nothing here decides anything about the
## simulation: the text is a description of what the client does with bridge
## data, and every key that has been shown is remembered in
## `user://settings.cfg` ([hints] shown="a,b,c") so a returning player is not
## taught the same thing twice.
##
## SIGNALS OUT (consumed by ObserverHUD):
##   dismissed()        one hint closed; the next one may follow
##   disabled()         "Don't show hints" pressed -> HUD turns hints off
##   shown_key(key)     a hint became visible (HUD persists it)

signal dismissed
signal disabled
signal shown_key(key: String)

const CFG_SECTION := "hints"
const CFG_KEY_SHOWN := "shown"
const CFG_KEY_ENABLED := "enabled"

## Hint order on screen is the order the HUD raises them; this list only fixes
## the persisted string order so the config file stays stable across runs.
const KEYS: Array[String] = ["click_agent", "speed", "feed", "legend", "follow", "death"]

## Hint keys whose text lives under a suffixed key (`hint_death_title_o`), used
## when the observer-scoped wording exists. Keeps Loc free of duplicate keys.
const KEY_SUFFIX: Dictionary = {"death": "_o"}

var hints_enabled: bool = true

var _shown_keys: Dictionary = {}
var _current: String = ""
var _queue: Array[String] = []

var _lbl_title: Label = Label.new()
var _lbl_body: Label = Label.new()
var _btn_dismiss: Button = Button.new()
var _btn_disable: Button = Button.new()


func _init() -> void:
	visible = false
	set_anchors_preset(Control.PRESET_BOTTOM_LEFT)
	offset_left = 12
	offset_top = -212
	offset_right = 352
	offset_bottom = -92
	mouse_filter = Control.MOUSE_FILTER_STOP
	add_theme_stylebox_override(
		"panel",
		ThemeHelper.make_panel_style(Color(0.06, 0.11, 0.17, 0.93), Color("#38bdf8"), 10, 12, 9, 2)
	)

	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 5)
	add_child(v)

	_lbl_title.add_theme_font_size_override("font_size", 12)
	_lbl_title.add_theme_color_override("font_color", Color("#7dd3fc"))
	_lbl_title.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	v.add_child(_lbl_title)

	_lbl_body.add_theme_font_size_override("font_size", 11)
	_lbl_body.add_theme_color_override("font_color", Color("#e2e8f0"))
	_lbl_body.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_lbl_body.size_flags_vertical = Control.SIZE_EXPAND_FILL
	v.add_child(_lbl_body)

	var row := HBoxContainer.new()
	row.add_theme_constant_override("separation", 6)
	v.add_child(row)

	_btn_dismiss.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_btn_dismiss.add_theme_font_size_override("font_size", 10)
	ThemeHelper.style_button(_btn_dismiss, Color("#1b4332"))
	_btn_dismiss.pressed.connect(func() -> void: _on_dismiss())
	row.add_child(_btn_dismiss)

	_btn_disable.add_theme_font_size_override("font_size", 10)
	ThemeHelper.style_button(_btn_disable, Color("#334155"))
	_btn_disable.pressed.connect(func() -> void:
		hints_enabled = false
		visible = false
		_current = ""
		_queue.clear()
		disabled.emit()
	)
	row.add_child(_btn_disable)

	refresh_labels()


# --- persistence -----------------------------------------------------------

## Load `[hints] shown` / `[hints] enabled` from user://settings.cfg.
## Missing file or missing keys leave the defaults (hints on, nothing shown).
func load_state(path: String) -> void:
	var cfg := ConfigFile.new()
	if cfg.load(path) != OK:
		return
	hints_enabled = bool(cfg.get_value(CFG_SECTION, CFG_KEY_ENABLED, hints_enabled))
	var raw: String = String(cfg.get_value(CFG_SECTION, CFG_KEY_SHOWN, ""))
	_shown_keys.clear()
	for part: String in raw.split(",", false):
		var k: String = part.strip_edges()
		if not k.is_empty():
			_shown_keys[k] = true


## Merge-write: only the [hints] section is touched, so display/audio settings
## written by GameConfig survive.
func save_state(path: String) -> void:
	var cfg := ConfigFile.new()
	cfg.load(path)  # keep every other section verbatim
	cfg.set_value(CFG_SECTION, CFG_KEY_ENABLED, hints_enabled)
	cfg.set_value(CFG_SECTION, CFG_KEY_SHOWN, _shown_csv())
	cfg.save(path)


func _shown_csv() -> String:
	var parts: Array[String] = []
	for k: String in KEYS:
		if _shown_keys.has(k):
			parts.append(k)
	# Unknown keys (from a newer build) are preserved at the end.
	for k_v: Variant in _shown_keys.keys():
		var k: String = String(k_v)
		if not parts.has(k):
			parts.append(k)
	return ",".join(parts)


# --- public API ------------------------------------------------------------

func set_enabled(on: bool) -> void:
	hints_enabled = on
	if not on:
		visible = false
		_current = ""
		_queue.clear()


func is_enabled() -> bool:
	return hints_enabled


func has_shown(key: String) -> bool:
	return _shown_keys.has(key)


func current_key() -> String:
	return _current


func shown_count() -> int:
	return _shown_keys.size()


## Raise hint `key` if hints are on and it has never been shown. Hints queue:
## a hint already on screen is finished first, so two never overlap.
func trigger(key: String) -> bool:
	if not hints_enabled or _shown_keys.has(key):
		return false
	if _current == key or _queue.has(key):
		return false
	if _current.is_empty():
		_show(key)
	else:
		_queue.append(key)
	return true


## Forget every shown key (used by the HUD's "reset hints" path and by tests).
func reset() -> void:
	_shown_keys.clear()
	_queue.clear()
	_current = ""
	visible = false


func refresh_labels() -> void:
	_btn_disable.text = Loc.t("hint_disable_btn")
	if _current.is_empty():
		_btn_dismiss.text = Loc.t("hint_ok")
		return
	_lbl_title.text = _text("title", _current)
	_lbl_body.text = _text("body", _current)
	_btn_dismiss.text = Loc.t("hint_ok")


## Loc key for one hint field, honouring KEY_SUFFIX for observer-scoped wording.
func _text(field: String, key: String) -> String:
	var suffix: String = String(KEY_SUFFIX.get(key, ""))
	var k: String = "hint_%s_%s%s" % [key, field, suffix]
	return Loc.t(k)


# --- internals -------------------------------------------------------------

func _show(key: String) -> void:
	_current = key
	_shown_keys[key] = true
	_lbl_title.text = _text("title", key)
	_lbl_body.text = _text("body", key)
	_btn_dismiss.text = Loc.t("hint_ok")
	_btn_disable.text = Loc.t("hint_disable_btn")
	visible = true
	shown_key.emit(key)


func _on_dismiss() -> void:
	visible = false
	_current = ""
	dismissed.emit()
	if _queue.is_empty() or not hints_enabled:
		return
	# Only one hint per dismissal: a hint that was raised while another was on
	# screen becomes visible now, and the player closes it in turn.
	var nxt: String = String(_queue.pop_front())
	if not _shown_keys.has(nxt):
		_show(nxt)
