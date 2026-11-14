extends SceneTree

## Showcase / screenshot script for MechanismRenderer.gd.
## Loads `docs/night_1114/W4_demo_records.json` (534 mechanism records:
## producers across gravities/stiffness/alien-chem, minerals across cleavage
## habits, capsule bodies with 2/4/6 supports, plus a 520-plant MultiMesh grove)
## and saves `docs/night_1114/W4_demo.png`.

const RECORDS_PATH := "C:/Users/ninja/Desktop/Thermobox/docs/night_1114/W4_demo_records.json"
const SHOT_PATH := "C:/Users/ninja/Desktop/Thermobox/docs/night_1114/W4_demo.png"
const MechanismRendererScript := preload("res://scripts/MechanismRenderer.gd")

var _frame: int = 0
var _is_headless: bool = false
var _renderer: Node3D = null


func _initialize() -> void:
	_is_headless = (DisplayServer.get_name() == "headless")

	var raw_text: String = FileAccess.get_file_as_string(RECORDS_PATH)
	if raw_text.is_empty():
		printerr("MECHANISM_DEMO_FAIL: cannot read " + RECORDS_PATH)
		quit(1)
		return

	var parsed: Variant = JSON.parse_string(raw_text)
	if not (parsed is Dictionary):
		printerr("MECHANISM_DEMO_FAIL: invalid JSON")
		quit(1)
		return

	var records: Array = (parsed as Dictionary).get("records", [])
	var scene_root := Node3D.new()
	scene_root.name = "DemoRoot"
	get_root().add_child(scene_root)

	# Ground plane
	var ground := MeshInstance3D.new()
	var plane := PlaneMesh.new()
	plane.size = Vector2(90.0, 90.0)
	ground.mesh = plane
	var g_mat := StandardMaterial3D.new()
	g_mat.albedo_color = Color(0.24, 0.27, 0.25)
	g_mat.roughness = 0.95
	ground.material_override = g_mat
	scene_root.add_child(ground)

	# Directional sunlight + ambient environment
	var sun := DirectionalLight3D.new()
	sun.rotation_degrees = Vector3(-42.0, 35.0, 0.0)
	sun.light_energy = 1.45
	sun.shadow_enabled = true
	scene_root.add_child(sun)

	var env := WorldEnvironment.new()
	var w_env := Environment.new()
	w_env.background_mode = Environment.BG_COLOR
	w_env.background_color = Color(0.56, 0.72, 0.86)
	w_env.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	w_env.ambient_light_color = Color(0.42, 0.46, 0.52)
	w_env.ambient_light_energy = 0.75
	w_env.fog_enabled = true
	w_env.fog_light_color = Color(0.62, 0.75, 0.85)
	w_env.fog_density = 0.012
	w_env.fog_sky_affect = 0.0
	env.environment = w_env
	scene_root.add_child(env)

	# Camera framing all 3 showcase rows + background grove
	var cam := Camera3D.new()
	cam.fov = 52.0
	scene_root.add_child(cam)
	cam.look_at_from_position(Vector3(1.5, 9.5, 22.0), Vector3(1.5, 2.2, -1.5), Vector3.UP)
	cam.current = true

	# Render all mechanism records via MechanismRenderer
	_renderer = MechanismRendererScript.new()
	scene_root.add_child(_renderer)
	_renderer.render_records(records, 16.0)

	var total_instances: int = 0
	for mm in _renderer._multimesh_nodes:
		total_instances += mm.multimesh.instance_count
	print("MECHANISM_RENDERED records=%d multimesh_buckets=%d multimesh_instances=%d bodies=%d" % [
		records.size(),
		_renderer._multimesh_nodes.size(),
		total_instances,
		_renderer._body_nodes.size(),
	])


func _process(_delta: float) -> bool:
	_frame += 1
	if _is_headless:
		if _frame >= 2:
			print("MECHANISM_DEMO_HEADLESS_OK")
			quit(0)
			return true
		return false

	if _frame >= 4:
		var tex: ViewportTexture = get_root().get_texture()
		if tex != null:
			var img: Image = tex.get_image()
			if img != null and not img.is_empty():
				var err: int = img.save_png(SHOT_PATH)
				print("MECHANISM_DEMO_SHOT=%s err=%d size=%dx%d" % [SHOT_PATH, err, img.get_width(), img.get_height()])
				quit(0 if err == OK else 1)
				return true
		printerr("MECHANISM_DEMO_FAIL: empty viewport image")
		quit(1)
		return true
	return false
