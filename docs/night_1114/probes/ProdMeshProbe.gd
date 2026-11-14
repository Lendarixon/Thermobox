extends SceneTree
func _init() -> void:
	var mr := MechanismRenderer.new()
	root.add_child(mr)
	var rec := {"id":"p","kind":"producer","mass_kg":854.0,"height_m":5.4,"stem_radius_m":0.104,"branching":7,"crown_radius_m":1.63,"color_rgb":[0.677,0.6222,0.8743],"pos_local":[0.5,0.5],"label":"tree","x_m":10.0,"z_m":10.0}
	var rec2 := rec.duplicate(); rec2["id"]="s"; rec2["height_m"]=1.2; rec2["stem_radius_m"]=0.01; rec2["branching"]=2; rec2["crown_radius_m"]=0.2; rec2["label"]="shrub"
	mr.render_records([rec, rec2], 16.0)
	for c in mr.get_children():
		if c is MultiMeshInstance3D:
			var mm: MultiMesh = (c as MultiMeshInstance3D).multimesh
			var m: Mesh = mm.mesh
			var nv := 0
			for s in m.get_surface_count():
				nv += (m.surface_get_arrays(s)[Mesh.ARRAY_VERTEX] as PackedVector3Array).size()
			print("PROBE mmi count=", mm.instance_count, " surfaces=", m.get_surface_count(), " verts=", nv, " aabb=", m.get_aabb())
	quit()
