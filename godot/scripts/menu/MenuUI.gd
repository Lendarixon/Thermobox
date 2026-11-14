class_name MenuUI
extends RefCounted

## Small shared builders for the W15 shell scenes (MainMenu / PauseMenu /
## SettingsPanel). Pure presentation: dark theme from ThemeHelper, no rules.

const ACCENT := Color("#4ecdc4")
const BG_TOP := Color(0.035, 0.055, 0.09, 1.0)
const BG_BOTTOM := Color(0.012, 0.02, 0.035, 1.0)


static func make_backdrop() -> TextureRect:
	# Vertical dark gradient drawn as a 1x256 gradient texture stretched over the
	# screen — no shader, no assets, works on GL Compatibility.
	var grad := Gradient.new()
	grad.set_color(0, BG_TOP)
	grad.set_color(1, BG_BOTTOM)
	var tex := GradientTexture2D.new()
	tex.gradient = grad
	tex.width = 4
	tex.height = 256
	tex.fill_from = Vector2(0.0, 0.0)
	tex.fill_to = Vector2(0.0, 1.0)
	var rect := TextureRect.new()
	rect.texture = tex
	rect.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	rect.stretch_mode = TextureRect.STRETCH_SCALE
	rect.set_anchors_preset(Control.PRESET_FULL_RECT)
	rect.mouse_filter = Control.MOUSE_FILTER_IGNORE
	return rect


static func make_title(text: String) -> Label:
	var l := Label.new()
	l.text = text
	l.add_theme_font_size_override("font_size", 44)
	l.add_theme_color_override("font_color", Color("#e6f4f8"))
	l.add_theme_color_override("font_shadow_color", Color(0.0, 0.0, 0.0, 0.6))
	l.add_theme_constant_override("shadow_offset_x", 2)
	l.add_theme_constant_override("shadow_offset_y", 2)
	return l


static func make_label(text: String, size: int = 13, col: Color = Color("#9fb3c8")) -> Label:
	var l := Label.new()
	l.text = text
	l.add_theme_font_size_override("font_size", size)
	l.add_theme_color_override("font_color", col)
	return l


static func make_button(text: String, min_w: float = 260.0, accent: Color = Color("#1a2b40")) -> Button:
	var b := Button.new()
	b.text = text
	b.custom_minimum_size = Vector2(min_w, 38)
	b.focus_mode = Control.FOCUS_ALL
	ThemeHelper.style_button(b, accent)
	return b


static func make_option_button(items: Array[String], min_w: float = 260.0, tooltip: String = "") -> OptionButton:
	var opt := OptionButton.new()
	opt.custom_minimum_size = Vector2(min_w, 34)
	opt.focus_mode = Control.FOCUS_ALL
	if not tooltip.is_empty():
		opt.tooltip_text = tooltip
	for item: String in items:
		opt.add_item(item)
	return opt


static func make_section(title: String) -> VBoxContainer:
	var box := VBoxContainer.new()
	box.add_theme_constant_override("separation", 6)
	var t := make_label(title, 14, Color("#cfe3f0"))
	box.add_child(t)
	return box


static func make_panel(min_w: float = 420.0) -> PanelContainer:
	var p := PanelContainer.new()
	p.custom_minimum_size = Vector2(min_w, 0)
	p.add_theme_stylebox_override("panel", ThemeHelper.make_panel_style(
		Color(0.055, 0.08, 0.125, 0.94), Color(0.20, 0.34, 0.48, 0.8), 10, 18, 16
	))
	return p


## Wraps `control` in a full-rect CenterContainer and returns the container.
## (The container is returned, not the control: a Control can only have one
## parent, so callers must add the returned container, never the control.)
static func center(control: Control) -> CenterContainer:
	var c := CenterContainer.new()
	c.set_anchors_preset(Control.PRESET_FULL_RECT)
	c.add_child(control)
	return c


## Modal dimmer + centered panel. Returns the dimmer ColorRect (add THAT one);
## the panel is at dim.get_child(0).get_child(0).
static func make_modal(panel: PanelContainer) -> ColorRect:
	var dim := ColorRect.new()
	dim.color = Color(0.0, 0.0, 0.0, 0.55)
	dim.set_anchors_preset(Control.PRESET_FULL_RECT)
	var holder := CenterContainer.new()
	holder.set_anchors_preset(Control.PRESET_FULL_RECT)
	holder.add_child(panel)
	dim.add_child(holder)
	return dim


static func fmt_bytes(n: int) -> String:
	if n >= 1048576:
		return "%.1f MB" % (float(n) / 1048576.0)
	if n >= 1024:
		return "%.0f KB" % (float(n) / 1024.0)
	return "%d B" % n


static func fmt_time(epoch: int) -> String:
	if epoch <= 0:
		return "—"
	var d := Time.get_datetime_dict_from_unix_time(epoch)
	return "%04d-%02d-%02d %02d:%02d" % [d["year"], d["month"], d["day"], d["hour"], d["minute"]]
