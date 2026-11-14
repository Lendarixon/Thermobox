class_name ThemeHelper
extends RefCounted


static func make_panel_style(
	bg: Color = Color(0.06, 0.09, 0.145, 0.90),
	border: Color = Color(0.22, 0.36, 0.50, 0.72),
	radius: int = 8,
	pad_x: int = 10,
	pad_y: int = 8,
	border_w: int = 1
) -> StyleBoxFlat:
	var sb := StyleBoxFlat.new()
	sb.bg_color = bg
	sb.border_color = border
	sb.set_border_width_all(border_w)
	sb.set_corner_radius_all(radius)
	sb.content_margin_left = pad_x
	sb.content_margin_right = pad_x
	sb.content_margin_top = pad_y
	sb.content_margin_bottom = pad_y
	sb.shadow_color = Color(0.0, 0.0, 0.0, 0.35)
	sb.shadow_size = 4
	return sb


static func make_btn_style(bg: Color, border: Color, radius: int = 6) -> StyleBoxFlat:
	var sb := StyleBoxFlat.new()
	sb.bg_color = bg
	sb.border_color = border
	sb.set_border_width_all(1)
	sb.set_corner_radius_all(radius)
	sb.content_margin_left = 9
	sb.content_margin_right = 9
	sb.content_margin_top = 5
	sb.content_margin_bottom = 5
	return sb


static func style_button(btn: Button, accent: Color = Color("#243b55"), text_col: Color = Color("#e8f1f8")) -> void:
	var norm := make_btn_style(accent, accent.lightened(0.35))
	var hov := make_btn_style(accent.lightened(0.14), accent.lightened(0.55))
	var prs := make_btn_style(accent.darkened(0.18), Color("#63e6be"))
	var dis := make_btn_style(Color(0.10, 0.13, 0.18, 0.65), Color(0.20, 0.25, 0.32, 0.5))
	btn.add_theme_stylebox_override("normal", norm)
	btn.add_theme_stylebox_override("hover", hov)
	btn.add_theme_stylebox_override("pressed", prs)
	btn.add_theme_stylebox_override("focus", hov)
	btn.add_theme_stylebox_override("disabled", dis)
	btn.add_theme_color_override("font_color", text_col)
	btn.add_theme_color_override("font_hover_color", Color("#ffffff"))
	btn.add_theme_color_override("font_pressed_color", Color("#b2f2bb"))
	btn.add_theme_color_override("font_disabled_color", Color("#64748b"))


static func build_app_theme() -> Theme:
	var th := Theme.new()
	th.set_font_size("font_size", "Label", 12)
	th.set_font_size("font_size", "Button", 12)
	th.set_font_size("font_size", "TabBar", 12)
	th.set_font_size("font_size", "RichTextLabel", 12)

	th.set_color("font_color", "Label", Color("#dbe7f3"))
	th.set_color("default_color", "RichTextLabel", Color("#d3e1ef"))

	var norm := make_btn_style(Color("#1a2b40"), Color("#365578"))
	var hov := make_btn_style(Color("#253d59"), Color("#5686b8"))
	var prs := make_btn_style(Color("#122030"), Color("#4ecdc4"))
	var dis := make_btn_style(Color("#121822"), Color("#263244"))
	th.set_stylebox("normal", "Button", norm)
	th.set_stylebox("hover", "Button", hov)
	th.set_stylebox("pressed", "Button", prs)
	th.set_stylebox("focus", "Button", hov)
	th.set_stylebox("disabled", "Button", dis)
	th.set_color("font_color", "Button", Color("#e2ecf5"))
	th.set_color("font_hover_color", "Button", Color("#ffffff"))
	th.set_color("font_pressed_color", "Button", Color("#a5f3fc"))
	th.set_color("font_disabled_color", "Button", Color("#5b6b80"))

	var panel_sb := make_panel_style()
	th.set_stylebox("panel", "PanelContainer", panel_sb)
	th.set_stylebox("panel", "TabContainer", make_panel_style(Color(0.055, 0.08, 0.125, 0.94), Color(0.20, 0.34, 0.48, 0.8), 8, 8, 8))

	var tab_unsel := make_btn_style(Color("#101926"), Color("#273a52"), 6)
	var tab_sel := make_btn_style(Color("#1f3a56"), Color("#4dd0e1"), 6)
	var tab_hov := make_btn_style(Color("#18293d"), Color("#3e6690"), 6)
	th.set_stylebox("tab_unselected", "TabBar", tab_unsel)
	th.set_stylebox("tab_selected", "TabBar", tab_sel)
	th.set_stylebox("tab_hovered", "TabBar", tab_hov)
	th.set_stylebox("tab_unselected", "TabContainer", tab_unsel)
	th.set_stylebox("tab_selected", "TabContainer", tab_sel)
	th.set_stylebox("tab_hovered", "TabContainer", tab_hov)
	th.set_color("font_selected_color", "TabContainer", Color("#f8fafc"))
	th.set_color("font_unselected_color", "TabContainer", Color("#8ea4be"))

	var pb_bg := StyleBoxFlat.new()
	pb_bg.bg_color = Color("#0c131d")
	pb_bg.border_color = Color("#26384d")
	pb_bg.set_border_width_all(1)
	pb_bg.set_corner_radius_all(4)
	var pb_fg := StyleBoxFlat.new()
	pb_fg.bg_color = Color("#38bdf8")
	pb_fg.set_corner_radius_all(4)
	th.set_stylebox("background", "ProgressBar", pb_bg)
	th.set_stylebox("fill", "ProgressBar", pb_fg)
	return th


static func style_bar(bar: ProgressBar, fill_col: Color, min_h: int = 16) -> void:
	bar.custom_minimum_size = Vector2(0, min_h)
	bar.show_percentage = false
	var bg := StyleBoxFlat.new()
	bg.bg_color = Color("#0b121c")
	bg.border_color = Color("#24364a")
	bg.set_border_width_all(1)
	bg.set_corner_radius_all(4)
	var fg := StyleBoxFlat.new()
	fg.bg_color = fill_col
	fg.set_corner_radius_all(4)
	bar.add_theme_stylebox_override("background", bg)
	bar.add_theme_stylebox_override("fill", fg)


static func fmt_sci(v: float) -> String:
	var av := absf(v)
	if av < 1e-18:
		return "0.0e+00"
	var exp := int(floor(log(av) / log(10.0)))
	var mant := v / pow(10.0, float(exp))
	var sign_ch := "+" if exp >= 0 else "-"
	return "%.1fe%s%02d" % [mant, sign_ch, absi(exp)]
