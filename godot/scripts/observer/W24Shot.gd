extends SceneTree

## W24 screenshot helper: builds the real Observer HUD with synthetic bridge
## payloads (no server) and saves one PNG per panel, so the legend and the
## server-failure screen can be reviewed without a black viewport behind them.
##
##   godot --path godot --script res://scripts/observer/W24Shot.gd -- --out=<dir>

var _out: String = "user://"


func _initialize() -> void:
	for arg: String in OS.get_cmdline_user_args():
		if arg.begins_with("--out="):
			_out = arg.substr(6)
	var hud: ObserverHUD = ObserverHUD.new()
	get_root().add_child(hud)
	hud.set_anchors_preset(Control.PRESET_FULL_RECT)
	await process_frame
	var bg := ColorRect.new()
	bg.color = Color(0.06, 0.09, 0.13)
	bg.set_anchors_preset(Control.PRESET_FULL_RECT)
	bg.mouse_filter = Control.MOUSE_FILTER_IGNORE
	get_root().add_child(bg)
	get_root().move_child(bg, 0)

	hud.update_status({"tick": 40, "day": 1, "hour": 16, "season_phase": 0.01,
		"alive": 94, "births": 2, "deaths": 9, "max_generation": 2})
	hud.toggle_legend()
	await process_frame
	await process_frame
	await process_frame
	_save("W24_legend.png")

	hud.toggle_legend()
	hud.show_server_failure({
		"error": "Timed out connecting to godot_server on 127.0.0.1:18842",
		"server": "C:/Users/ninja/Desktop/Thermobox/scripts/godot_server.py",
		"python": "C:/Users/ninja/Desktop/Thermobox/venv/Scripts/python.exe",
		"port": 18842,
		"log": "C:/Users/ninja/AppData/Roaming/Godot/app_userdata/Thermobox 3D Voxel Sandbox/godot_server.log",
	})
	await process_frame
	await process_frame
	await process_frame
	_save("W24_server_failure.png")
	quit(0)


func _save(name: String) -> void:
	var img: Image = get_root().get_texture().get_image()
	if img == null:
		printerr("no image")
		return
	var path: String = _out.path_join(name)
	print("W24_SHOT=%s err=%d size=%dx%d" % [path, img.save_png(path), img.get_width(), img.get_height()])
