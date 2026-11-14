extends SceneTree
var frames := 0
func _init() -> void:
	var w := Node3D.new(); root.add_child(w)
	var cam := Camera3D.new(); cam.position = Vector3(0, 2.5, 9); w.add_child(cam); cam.look_at_from_position(cam.position, Vector3(0, 2.0, 0)); cam.current = true
	var light := DirectionalLight3D.new(); light.light_energy = 1.0; w.add_child(light); light.look_at_from_position(Vector3.ZERO, Vector3(0, -0.3, -1))
	var we := WorldEnvironment.new(); var env := Environment.new(); env.background_mode = Environment.BG_COLOR; env.background_color = Color(0,0,0)
	env.ambient_light_source = Environment.AMBIENT_SOURCE_DISABLED; env.tonemap_mode = 0; we.environment = env; w.add_child(we)
	var mr := MechanismRenderer.new(); w.add_child(mr)
	var rec := {"id":"p","kind":"producer","mass_kg":854.0,"height_m":3.88,"stem_radius_m":0.1275,"branching":14,"crown_radius_m":2.24,"color_rgb":[0.4233,0.8223,0.7591],"pos_local":[0.0,0.0],"label":"tree"}
	mr.render_records([rec], 1.0)
func _process(_d: float) -> bool:
	frames += 1
	if frames == 6:
		var img := root.get_texture().get_image()
		var best := Color(0,0,0); var bl := 0.0
		for y in range(0, img.get_height(), 4):
			for x in range(0, img.get_width(), 4):
				var c := img.get_pixel(x, y)
				if c.get_luminance() > bl: bl = c.get_luminance(); best = c
		print("PROBE brightest=", best)
		return true
	return false
