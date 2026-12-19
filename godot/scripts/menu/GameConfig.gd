extends Node

## GameConfig — autoload (W15). Launch parameters + persistent settings.
##
## One place that answers "what world do we start, and how does the client look":
##   * world selection  — seed / size / preset / load_path (written by MainMenu,
##                        read by BridgeClient when it spawns scripts/godot_server.py);
##   * presentation     — language, window mode, render scale, vsync, volume,
##                        camera sensitivity (written by SettingsPanel, applied here);
##   * persistence      — user://settings.cfg (ConfigFile).
##
## Nothing here decides anything about the simulation: seed/size/flags are passed
## through to the Python server verbatim. `size` is whatever `WorldSession.create`
## accepts; the menu only offers the sizes the server actually knows.

signal language_changed(code: String)

const SETTINGS_PATH := "user://settings.cfg"
const SAVES_DIR := "user://saves"
const SAVE_EXT := ".npz"

## World selection. `preset` names an entry of thermobox/presets.py ("" = none).
var seed: int = 1
var world_size: String = "small"
var preset: String = ""
var load_path: String = ""
var blocks_mode: bool = false
var sandbox_mode: bool = false
var play_mode: String = "steward" # steward | sandbox | rpg

## AI / LLM Director settings (persisted under [ai] in settings.cfg).
var ai_backend: String = "offline" # offline | api | gguf
var ai_api_url: String = "http://localhost:11434/v1"
var ai_api_key: String = ""
var ai_model: String = "llama3.2"
var ai_gguf_path: String = ""

## Presentation settings (defaults are the values the client ran with before W15).
var language: String = "en"
var fullscreen: bool = false
var window_width: int = 1360
var window_height: int = 800
var render_scale: float = 1.0
var vsync: bool = true
var volume: float = 0.8
var camera_sensitivity: float = 1.0

## Set by MainMenu before switching to Observer.tscn. The Observer picks it up
## in _ready() and (patch in W15_report.md) hands it to BridgeClient.
var pending_world: bool = false

## True when the client is running from an exported build (res:// is inside the
## .pck): the Python runtime and server then live next to the executable.
var is_release: bool = false


func _ready() -> void:
	is_release = OS.has_feature("template") and not OS.has_feature("editor")
	process_mode = Node.PROCESS_MODE_ALWAYS
	load_settings()
	apply_display()
	if OS.get_cmdline_user_args().has("--probe-paths"):
		_probe_paths()


## Build verification hook (scripts/build_release.py --verify): print where the
## client would start the Python server from, then quit. Runs in the exported
## build too, so it is the ground truth for "does dist find its own runtime".
func _probe_paths() -> void:
	var exe_dir := OS.get_executable_path().get_base_dir()
	var res_dir := ProjectSettings.globalize_path("res://").simplify_path().trim_suffix("/")
	print("DIST_PROBE exe_dir=", exe_dir)
	print("DIST_PROBE res_dir=", res_dir)
	print("DIST_PROBE release=", is_release)
	print("DIST_PROBE python=", python_exe_path(), " exists=", FileAccess.file_exists(python_exe_path()))
	print("DIST_PROBE server=", server_script_path(), " exists=", FileAccess.file_exists(server_script_path()))
	get_tree().quit(0)


## Python interpreter the bridge should spawn. Exported build: the bundled
## runtime next to the exe. Editor/dev run: the repo venv, else PATH `python`.
func python_exe_path() -> String:
	if is_release:
		return OS.get_executable_path().get_base_dir().path_join("runtime/python.exe")
	var repo := ProjectSettings.globalize_path("res://").simplify_path().trim_suffix("/").get_base_dir()
	var venv_py := repo.path_join("venv/Scripts/python.exe")
	return venv_py if FileAccess.file_exists(venv_py) else "python"


## scripts/godot_server.py the bridge should spawn (bundled copy in a release).
func server_script_path() -> String:
	if is_release:
		return OS.get_executable_path().get_base_dir().path_join("runtime/server/scripts/godot_server.py")
	var repo := ProjectSettings.globalize_path("res://").simplify_path().trim_suffix("/").get_base_dir()
	return repo.path_join("scripts/godot_server.py")


# ---------------------------------------------------------------- world args

func new_world(p_seed: int, p_size: String, p_preset: String = "", p_blocks: bool = false, p_sandbox: bool = false) -> void:
	seed = p_seed
	world_size = p_size
	preset = p_preset
	load_path = ""
	blocks_mode = p_blocks
	sandbox_mode = p_sandbox
	pending_world = true


func load_save(path: String) -> void:
	load_path = path
	preset = ""
	blocks_mode = false
	sandbox_mode = false
	pending_world = true


## Extra argv for scripts/godot_server.py (beyond --seed/--size/--mode/--host/--port
## which BridgeClient already passes). Empty when nothing special is selected.
##
## A preset is passed by NAME, not by its seed/size: the server resolves it from
## thermobox/presets.py (`--preset` overrides --seed/--size/--flags), so the
## preset's data lives in exactly one place. The seed/size the menu shows for a
## preset are only a label (see MainMenu._on_reference_world).
func server_extra_args() -> PackedStringArray:
	var out := PackedStringArray()
	out.append("--log")
	out.append(server_log_path())
	if not load_path.is_empty():
		out.append("--load")
		out.append(load_path)
	else:
		if not preset.is_empty():
			out.append("--preset")
			out.append(preset)
		if blocks_mode:
			out.append("--flags")
			out.append("matter_effects,modifiers,blocks")
		if sandbox_mode:
			out.append("--sandbox")
	return out


## Where the spawned Python server appends its stderr (absolute OS path).
func server_log_path() -> String:
	return ProjectSettings.globalize_path("user://logs/server.log")


func describe_world() -> String:
	if not load_path.is_empty():
		return "save: " + load_path.get_file()
	if not preset.is_empty():
		return "preset «%s» (seed %d, %s)" % [preset, seed, world_size]
	if blocks_mode:
		return "seed %d, %s, blocks" % [seed, world_size]
	return "seed %d, %s" % [seed, world_size]


# ---------------------------------------------------------------- saves list

## [{path, name, mtime, size, tick}] for user://saves/*.npz, newest first.
## `tick` is read from the bridge sidecar (<save>.bridge.json) when present —
## the .npz itself is a pickled state blob and is not opened here.
func list_saves() -> Array:
	var out: Array = []
	var dir := DirAccess.open(SAVES_DIR)
	if dir == null:
		return out
	for fname: String in dir.get_files():
		if not fname.ends_with(SAVE_EXT):
			continue
		var path := SAVES_DIR.path_join(fname)
		var tick := -1
		var side := path + ".bridge.json"
		if FileAccess.file_exists(side):
			var parsed: Variant = JSON.parse_string(FileAccess.get_file_as_string(side))
			if parsed is Dictionary:
				# The sidecar stores flags/seed; the tick lives in the npz only.
				tick = int((parsed as Dictionary).get("tick", -1))
		out.append({
			"path": path,
			"name": fname.trim_suffix(SAVE_EXT),
			"mtime": FileAccess.get_modified_time(path),
			"size": _file_size(path),
			"tick": tick,
		})
	out.sort_custom(func(a: Dictionary, b: Dictionary) -> bool: return int(a["mtime"]) > int(b["mtime"]))
	return out


func _file_size(path: String) -> int:
	var f := FileAccess.open(path, FileAccess.READ)
	if f == null:
		return 0
	var n := f.get_length()
	f.close()
	return n


## Default file name for a new save: world descriptor + wall clock.
func default_save_name() -> String:
	var d := Time.get_datetime_dict_from_system()
	var tag := "%04d%02d%02d_%02d%02d" % [d["year"], d["month"], d["day"], d["hour"], d["minute"]]
	var w := "seed%d" % seed if load_path.is_empty() else load_path.get_file().get_basename()
	return "%s_%s" % [w, tag]


# ---------------------------------------------------------------- settings

func load_settings() -> void:
	var cfg := ConfigFile.new()
	if cfg.load(SETTINGS_PATH) != OK:
		return
	language = String(cfg.get_value("ui", "language", language))
	fullscreen = bool(cfg.get_value("display", "fullscreen", fullscreen))
	window_width = int(cfg.get_value("display", "width", window_width))
	window_height = int(cfg.get_value("display", "height", window_height))
	render_scale = float(cfg.get_value("display", "render_scale", render_scale))
	vsync = bool(cfg.get_value("display", "vsync", vsync))
	volume = float(cfg.get_value("audio", "volume", volume))
	camera_sensitivity = float(cfg.get_value("input", "camera_sensitivity", camera_sensitivity))
	ai_backend = String(cfg.get_value("ai", "backend", ai_backend))
	ai_api_url = String(cfg.get_value("ai", "api_url", ai_api_url))
	ai_api_key = String(cfg.get_value("ai", "api_key", ai_api_key))
	ai_model = String(cfg.get_value("ai", "model", ai_model))
	ai_gguf_path = String(cfg.get_value("ai", "gguf_path", ai_gguf_path))
	_apply_language()


func save_settings() -> void:
	var cfg := ConfigFile.new()
	cfg.set_value("ui", "language", language)
	cfg.set_value("display", "fullscreen", fullscreen)
	cfg.set_value("display", "width", window_width)
	cfg.set_value("display", "height", window_height)
	cfg.set_value("display", "render_scale", render_scale)
	cfg.set_value("display", "vsync", vsync)
	cfg.set_value("audio", "volume", volume)
	cfg.set_value("input", "camera_sensitivity", camera_sensitivity)
	cfg.set_value("ai", "backend", ai_backend)
	cfg.set_value("ai", "api_url", ai_api_url)
	cfg.set_value("ai", "api_key", ai_api_key)
	cfg.set_value("ai", "model", ai_model)
	cfg.set_value("ai", "gguf_path", ai_gguf_path)
	cfg.save(SETTINGS_PATH)


func ai_config_dict() -> Dictionary:
	return {
		"backend": ai_backend,
		"api_url": ai_api_url,
		"api_key": ai_api_key,
		"model": ai_model,
		"gguf_path": ai_gguf_path,
		"lang": language,
	}


func set_language(code: String) -> void:
	language = code
	_apply_language()
	language_changed.emit(code)


func _apply_language() -> void:
	# Loc is a global class (godot/scripts/ui/Loc.gd) with a static `lang`.
	if Loc:
		Loc.set_lang(language)


func apply_display() -> void:
	var want_mode := DisplayServer.WINDOW_MODE_FULLSCREEN if fullscreen else DisplayServer.WINDOW_MODE_WINDOWED
	if DisplayServer.window_get_mode() != want_mode:
		if not fullscreen:
			DisplayServer.window_set_size(Vector2i(window_width, window_height))
		DisplayServer.window_set_mode(want_mode)
	DisplayServer.window_set_vsync_mode(
		DisplayServer.VSYNC_ENABLED if vsync else DisplayServer.VSYNC_DISABLED
	)
	# Render scale: the SubViewport in Observer.tscn renders at this fraction of
	# the window; the container stretches it back up (bilinear).
	var root := get_tree().root if get_tree() != null else null
	if root != null:
		root.content_scale_factor = 1.0
	apply_render_scale()


## Applies render_scale to the Observer's SubViewport when one is present.
func apply_render_scale() -> void:
	if get_tree() == null:
		return
	var vp := get_tree().get_first_node_in_group("render_viewport") as SubViewport
	if vp == null:
		return
	var s := clampf(render_scale, 0.35, 1.0)
	var parent_svc := vp.get_parent() as SubViewportContainer
	if parent_svc != null and parent_svc.stretch:
		vp.scaling_3d_scale = s
		return
	var win := DisplayServer.window_get_size()
	if win.x <= 0 or win.y <= 0:
		return
	vp.size = Vector2i(maxi(1, int(float(win.x) * s)), maxi(1, int(float(win.y) * s)))
