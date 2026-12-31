extends SceneTree
func _init() -> void:
	for p in OS.get_cmdline_user_args():
		var r: Node = load("res://assets/models/%s.glb" % p).instantiate(); print("=== ", p)
		var out := []
		_walk(r, r, out, 0); print("\n".join(out)); r.free()
	quit()
func _walk(n: Node, r: Node, out: Array, d: int) -> void:
	for c in n.get_children():
		if c is Node3D:
			var t: Transform3D = c.transform; var s := "%s%s%s (%.2f %.2f %.2f)" % ["  ".repeat(d), "#" if c is MeshInstance3D else "", c.name, t.origin.x, t.origin.y, t.origin.z]
			if c is MeshInstance3D: var a: AABB = c.get_aabb(); s += " box[%.2f %.2f %.2f | %.2f %.2f %.2f]" % [a.position.x, a.position.y, a.position.z, a.end.x, a.end.y, a.end.z]
			elif t.basis.get_euler().length() > 0.02: var e := t.basis.get_euler() * 57.3; s += " rot(%.0f %.0f %.0f)" % [e.x, e.y, e.z]
			out.append(s); _walk(c, r, out, d + 1)
