extends SceneTree
var frames := 0
var mode := 0
var env: Environment
func _init() -> void:
	var w := Node3D.new(); root.add_child(w)
	var cam := Camera3D.new(); cam.position = Vector3(0, 0, 2); w.add_child(cam); cam.current = true
	var light := DirectionalLight3D.new(); light.light_energy = 1.0; w.add_child(light)  # shines along -Z onto the quad facing +Z
	var we := WorldEnvironment.new(); env = Environment.new(); env.background_mode = Environment.BG_COLOR; env.background_color = Color(0,0,0)
	env.ambient_light_source = Environment.AMBIENT_SOURCE_DISABLED; env.tonemap_exposure = 1.0; we.environment = env; w.add_child(we)
	var q := MeshInstance3D.new()
	var st := SurfaceTool.new(); st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var c := Color(0.953, 0.753, 0.423)
	for v in [Vector3(-2,-2,0), Vector3(2,2,0), Vector3(2,-2,0), Vector3(-2,-2,0), Vector3(-2,2,0), Vector3(2,2,0)]:
		st.set_color(c); st.set_normal(Vector3(0,0,1)); st.set_uv(Vector2(0.5,0.5)); st.add_vertex(v)
	q.mesh = st.commit()
	var m := ShaderMaterial.new(); m.shader = load("res://shaders/observer_terrain.gdshader")
	m.set_shader_parameter("u_cam_pos", Vector3(0, 0, 2)); m.set_shader_parameter("u_water_y", -100.0)
	var im := Image.create(2, 2, false, Image.FORMAT_RGBA8); im.fill(Color(0.5, 0.5, 0.5, 0.0)); m.set_shader_parameter("u_mineral_tex", ImageTexture.create_from_image(im)); m.set_shader_parameter("u_soil_tex", ImageTexture.create_from_image(im))
	q.material_override = m; w.add_child(q)
func _process(_d: float) -> bool:
	frames += 1
	if frames == 4:
		env.tonemap_mode = mode
	if frames == 8:
		var img := root.get_texture().get_image()
		print("PROBE tonemap=", mode, " px=", img.get_pixel(img.get_width() / 2, img.get_height() / 2))
		mode = 4 if mode == 0 else 99
		frames = 0
		if mode == 99:
			return true
	return false
