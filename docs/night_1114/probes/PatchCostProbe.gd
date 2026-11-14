extends SceneTree
func _init() -> void:
	var d: Dictionary = JSON.parse_string(FileAccess.get_file_as_string("res://patch_probe.json"))
	var recs: Array = []
	recs.append_array(d["producers"])
	var t0 := Time.get_ticks_usec()
	var mr := MechanismRenderer.new(); root.add_child(mr)
	mr.render_records(recs, 125.0)
	var t1 := Time.get_ticks_usec()
	var nmmi := 0; var verts := 0
	for c in mr.get_children():
		if c is MultiMeshInstance3D:
			nmmi += 1
			var m: Mesh = (c as MultiMeshInstance3D).multimesh.mesh
			verts += (m.surface_get_arrays(0)[Mesh.ARRAY_VERTEX] as PackedVector3Array).size() * (c as MultiMeshInstance3D).multimesh.instance_count
	var mr2 := MechanismRenderer.new(); root.add_child(mr2)
	var t2 := Time.get_ticks_usec(); mr2.render_records(recs, 125.0); var t3 := Time.get_ticks_usec()
	print("PROBE recs=", recs.size(), " first_ms=", (t1-t0)/1000.0, " cached_ms=", (t3-t2)/1000.0, " multimesh_nodes=", nmmi, " total_verts=", verts)
	quit()
